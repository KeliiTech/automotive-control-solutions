"""Read-only VCX-NANO adapter for ACS' existing OBD scan engine.

Transport/control setup comes from /root/vcx/vcx_session.py. Vehicle
requests are deliberately limited to legislated J1979 reads and UDS
ReadDataByIdentifier / ReadDTCInformation. No diagnostic-session control,
clear, security-access, reset, erase, or programming service is emitted.
"""
from __future__ import annotations

import socket
import struct
import sys
import threading
import time
from pathlib import Path

VCX_DIR = str(Path(__file__).resolve().parent.parent / "vcx")
if VCX_DIR not in sys.path:
    sys.path.insert(0, VCX_DIR)

ACS_SRC = str(Path(__file__).resolve().parent.parent / "acs-src" / "src")
if ACS_SRC not in sys.path and Path(ACS_SRC).is_dir():
    sys.path.insert(0, ACS_SRC)

from vcx_session import (  # noqa: E402
    ENGINE_ISO15765, OP_ADDFILT, OP_MSG, VcxClient, VcxError, frame_build,
)
from vcx_capture import DiagnosticCapture
import obdlib  # noqa: E402

try:  # No adapter-side upload path is available if ACS core is absent.
    from acs_tuner.firmware_acquisition import FirmwareReadPermit
except ImportError:  # fail closed
    FirmwareReadPermit = None


READ_MODES = {0x01, 0x02, 0x03, 0x06, 0x07, 0x09, 0x0A}
RESPONSE_IDS = (0x7E8, 0x7E9, 0x768, 0x73F, 0x728, 0x72E, 0x738)


class _SocketTransport:
    def __init__(self, sock: socket.socket):
        self.sock = sock

    def write(self, data: bytes) -> None:
        self.sock.sendall(data)

    def read_some(self, timeout_s: float) -> bytes:
        self.sock.settimeout(max(0.05, timeout_s))
        try:
            return self.sock.recv(4096)
        except socket.timeout:
            return b""

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


class VcxElmSession:
    """Small compatibility surface for dash.py's read-only scan engine."""

    supports_clear = False

    def __init__(self, transport: _SocketTransport, client: VcxClient,
                 response_timeout: float = 0.8, *, capture: DiagnosticCapture | None = None):
        self.transport = transport
        self.client = client
        self._capture = capture
        self.response_timeout = response_timeout
        self.header = "7DF"
        self._io = threading.Lock()
        self._channel_open = True
        self._closed = False

    @classmethod
    def connect(cls, host: str, port: int, timeout: float = 5.0,
                response_timeout: float = 0.8, *, capture: DiagnosticCapture | None = None) -> "VcxElmSession":
        sock = socket.create_connection((host, int(port)), timeout=timeout)
        transport = _SocketTransport(sock)
        client = VcxClient(transport)
        dev = cls(transport, client, response_timeout=response_timeout, capture=capture)
        try:
            client.get_info()
            client.license_unlock()
            client.open_channel(0, ENGINE_ISO15765, 500000)
            dev._add_flow_control_filters()
            return dev
        except Exception:
            try:
                if client.session_ok:
                    client.close_channel(0)
            except Exception:
                pass
            transport.close()
            raise

    def _add_flow_control_filters(self) -> None:
        # VCX ADDFILT payloads carry a slot byte after the count. Use one
        # distinct slot for each known response ID; repeating slot zero
        # replaces the previous route and starves the other modules.
        for slot, response_id in enumerate(RESPONSE_IDS):
            tx_id = response_id - 8
            record = (bytes((1, slot, 2, 2, 4))
                      + struct.pack(">I", response_id)
                      + struct.pack(">I", 0xFFFFFFFF)
                      + struct.pack(">I", tx_id))
            status, _ = self.client.xact(OP_ADDFILT, 0, record)
            if status != 0:
                raise VcxError("ADDFILT slot %d for 0x%03X status 0x%02X"
                               % (slot, response_id, status))

    def set_header(self, header: str) -> None:
        try:
            can_id = int(str(header), 16)
        except ValueError as exc:
            raise VcxError("invalid CAN header") from exc
        if not 0 <= can_id <= 0x7FF:
            raise VcxError("only standard 11-bit CAN IDs are enabled")
        self.header = "%03X" % can_id

    @staticmethod
    def _validate_pdu(pdu: bytes) -> None:
        if not pdu:
            raise VcxError("empty vehicle request refused")
        service = pdu[0]
        if service in READ_MODES:
            if len(pdu) > 7:
                raise VcxError("oversize J1979 request refused")
            return
        if service == 0x22 and len(pdu) == 3:
            return
        if service == 0x19 and len(pdu) == 3 and pdu[1] == 0x02:
            return
        raise VcxError("vehicle service 0x%02X is outside the read-only allowlist"
                       % service)

    def _decode_message(self, content: bytes):
        # VcxClient's parser returns the validated frame content including
        # the trailing checksum. The bridge's ISO15765 engine reassembles
        # multi-frame vehicle replies before wrapping them here.
        if (len(content) < 11 or content[0] != 0x80
                or content[1] not in (0, 1) or content[2] != OP_MSG):
            return None
        body_len = struct.unpack_from(">H", content, 8)[0]
        body_end = 10 + body_len
        if body_end > len(content) - 1 or body_len < 5:
            return None
        body = content[10:body_end]
        can_id = struct.unpack_from(">I", body, 0)[0] & 0x7FF
        return can_id, body[4:]

    def _collect(self, tx: str, label: str | None, header: str | None):
        if header:
            self.set_header(header)
        tx_id = int(self.header, 16)
        pdu = bytes.fromhex(tx)
        self._validate_pdu(pdu)
        body = (struct.pack(">I", 0) + struct.pack(">H", len(pdu) + 4)
                + struct.pack(">I", tx_id) + pdu)
        wire = frame_build(0x01, OP_MSG, 0, body)
        by_src = {}
        raw_lines = ["TX %03X:%s" % (tx_id, pdu.hex().upper())]
        last_rx = None
        deadline = time.monotonic() + self.response_timeout

        with self._io:
            # Vehicle frames observed while a control transaction completed
            # are retained by VcxClient; drain them before waiting on this PDU.
            queued = list(self.client.rx_messages)
            self.client.rx_messages.clear()
            for content in queued:
                decoded = self._decode_message(content)
                if decoded:
                    src, payload = decoded
                    by_src.setdefault(src, payload)
                    raw_lines.append("RX %03X:%s" % (src, payload.hex().upper()))
                    last_rx = time.monotonic()

            capture = self._capture
            if capture is not None:
                replies = []
                sent = time.time_ns()
            self.transport.write(wire)
            while time.monotonic() < deadline:
                now = time.monotonic()
                if last_rx is not None and now - last_rx >= 0.12:
                    break
                remaining = deadline - now
                chunk = self.transport.read_some(min(0.15, remaining))
                if not chunk:
                    continue
                for content in self.client.parser.feed(chunk):
                    decoded = self._decode_message(content)
                    if not decoded:
                        self.client.stray_frames.append(content)
                        continue
                    src, payload = decoded
                    # Exclude queued messages, extended IDs and trailing data.
                    if (capture is not None and content[3] == 0
                            and len(content) == 15 + len(payload)
                            and struct.unpack_from('>I', content, 10)[0] == src):
                        replies.append((time.time_ns(), src, payload))
                    by_src.setdefault(src, payload)
                    raw_lines.append("RX %03X:%s" % (src, payload.hex().upper()))
                    last_rx = time.monotonic()

        # Disk latency must not hold the transport lock.
        if capture is not None:
            capture._save(sent, tx_id, pdu, replies, RESPONSE_IDS)

        raw = "\n".join(raw_lines)
        frames = [(src, payload) for src, payload in sorted(by_src.items())]
        summaries = ["%s answered (%d bytes)" % (obdlib.module_name(src),
                                                   len(payload))
                     for src, payload in frames]
        if not frames:
            summaries.append("no answer")
        obdlib.bus_log(tx, label, frames, raw, summaries)
        return by_src, raw

    def request(self, cmdstr: str, label=None, header=None,
                pending_timeout=0.0, keepalive=False):
        # pending_timeout/keepalive are intentionally not honored: this
        # adapter never sends TesterPresent (0x3E) to maintain ECU sessions.
        try:
            bytes.fromhex(cmdstr)
        except ValueError as exc:
            raise VcxError("request is not hex") from exc
        return self._collect(cmdstr, label, header)

    def j1979(self, mode, pid=None, header="7DF", label=None):
        pid_bytes = bytes.fromhex(pid) if pid else b""
        request = bytes((int(mode),)) + pid_bytes
        by_src, raw = self.request(request.hex(), label=label, header=header)
        expect = bytes((int(mode) + 0x40,)) + pid_bytes
        out = {src: payload[len(expect):] for src, payload in by_src.items()
               if payload.startswith(expect)}
        return out, raw

    def uds_read(self, did, header="7E0", label=None):
        try:
            did_bytes = bytes.fromhex(did)
        except ValueError as exc:
            raise VcxError("DID is not hex") from exc
        if len(did_bytes) != 2:
            raise VcxError("DID must be exactly two bytes")
        by_src, raw = self.request((b"\x22" + did_bytes).hex(),
                                   label=label, header=header)
        out = {}
        for src, payload in by_src.items():
            if payload[:1] == b"\x7F" and len(payload) >= 3:
                out[src] = ("neg", payload[2])
            elif payload[:3] == b"\x62" + did_bytes:
                out[src] = ("pos", payload[3:])
            elif payload:
                out[src] = ("other", payload)
        return out, raw

    def firmware_read_exchange(self, request: bytes, *, permit,
                               timeout_s: float) -> list[bytes]:
        """Permit-gated UDS upload exchange over the existing binary VCX link.

        This is separate from `request()` and the normal diagnostic allowlist.
        Only a real ACS FirmwareReadPermit for the exact profiled region and
        already-proven access state can reach the link. This method does not
        open a session or perform SecurityAccess; it never emits download,
        erase, reset, or programming services.
        """
        if FirmwareReadPermit is None or not isinstance(permit, FirmwareReadPermit):
            raise VcxError("firmware reads require an ACS FirmwareReadPermit")
        if self._closed or not self._channel_open:
            raise VcxError("VCX channel is not open")
        if permit.profile.source_kind != "live_ecu":
            raise VcxError("synthetic profile cannot use the physical VCX link")
        pdu = bytes(request)
        if not pdu:
            raise VcxError("empty firmware-read PDU refused")
        if (not isinstance(timeout_s, (int, float)) or timeout_s <= 0
                or timeout_s > 300
                or timeout_s != permit.p2_star_timeout_s):
            raise VcxError("firmware-read timeout must match authorized-session P2*")
        tx_id = permit.request_can_id
        rx_id = permit.response_can_id
        if tx_id is None or rx_id is None:
            raise VcxError("firmware permit lacks CAN addressing")
        try:
            permit.authorize_request(pdu, tx_id, rx_id)
        except Exception as exc:
            raise VcxError(f"firmware-read permit refused request: {exc}") from exc

        body = (struct.pack(">I", 0) + struct.pack(">H", len(pdu) + 4)
                + struct.pack(">I", tx_id) + pdu)
        wire = frame_build(0x01, OP_MSG, 0, body)
        responses = []
        final_seen = False
        last_rx = None
        deadline = time.monotonic() + float(timeout_s)
        with self._io:
            # Do not let queued/stale diagnostic frames satisfy this request.
            self.client.rx_messages.clear()
            self.transport.write(wire)
            while time.monotonic() < deadline:
                now = time.monotonic()
                if final_seen and last_rx is not None and now - last_rx >= 0.12:
                    break
                remaining = deadline - now
                chunk = self.transport.read_some(min(0.15, remaining))
                if not chunk:
                    continue
                for content in self.client.parser.feed(chunk):
                    decoded = self._decode_message(content)
                    if not decoded:
                        self.client.stray_frames.append(content)
                        continue
                    src, payload = decoded
                    if src != rx_id:
                        continue
                    responses.append(payload)
                    last_rx = time.monotonic()
                    is_pending = (len(payload) >= 3 and payload[0] == 0x7F
                                  and payload[1] == pdu[0]
                                  and payload[2] == 0x78)
                    if not is_pending:
                        final_seen = True
        if not responses:
            raise VcxError("firmware-read exchange received no ECU response")
        return responses

    def at(self, command: str, wait: float = 0.0) -> str:
        cmd = command.strip().upper()
        if cmd in ("ATSP0", "ATSP6"):
            # VCX channel configuration is fixed to ISO15765/CAN 500 kbit/s.
            return "OK"
        if cmd.startswith("ATRV"):
            raise VcxError("adapter voltage is unavailable via VCX session")
        raise VcxError("ELM command %s is unavailable on VCX backend" % cmd)

    def recover(self) -> None:
        """Re-open the adapter channel only; never reset the device or ECU."""
        with self._io:
            try:
                if self._channel_open:
                    self.client.close_channel(0)
            except Exception:
                pass
            self.client.open_channel(0, ENGINE_ISO15765, 500000)
            self._add_flow_control_filters()
            self._channel_open = True

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self._channel_open:
                try:
                    self.client.close_channel(0)
                except Exception:
                    pass
        finally:
            self._channel_open = False
            self.transport.close()
