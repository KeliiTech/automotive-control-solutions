"""ACS OBD library v2 — Build 1 (Read Baseline).

Layered per ACS-PLAN section 1:
  transport   : a TCP socket to the interchangeable bridge (dash.py owns
                the endpoint config; this module owns the session).
  protocol    : J1979 modes + UDS 0x22 reads, headers-on (ATH1) so every
                response is attributed to its source module BEFORE any
                parsing. (v1 bug fixed by construction: v1 glued two
                modules' "43 00" no-code replies into a phantom P0043.)
  definitions : the PID decoder table below is data-shaped; the DTC
                library lives in dtc-library.json, never in code.

READ-ONLY by construction: the only vehicle services this module can
emit are J1979 Modes 01/02/03/06/07/09/0A and UDS 0x22, plus ELM AT
configuration commands. There is no code path here that can send Mode
04, UDS 0x10, 0x27, 0x2E, 0x31 or any write/clear service.
"""
from __future__ import annotations

import datetime
import re
import socket
import threading
import time

# --------------------------------------------------------------------------
# Bus activity log (who spoke, when, what — from our own session traffic)
# --------------------------------------------------------------------------
BUS_MAX = 500
_bus = []
_bus_lock = threading.Lock()


def bus_log(tx, label, frames, raw, summaries):
    """frames: list of (src_id:int, payload:bytes). summaries: list[str]."""
    entry = {
        "ts": datetime.datetime.now().isoformat(timespec="seconds"),
        "epoch": time.time(),
        "tx": tx,
        "label": label or tx,
        "modules": sorted({s for s, _ in frames}),
        "summaries": summaries,
        "raw": raw[:1200],
    }
    with _bus_lock:
        _bus.append(entry)
        del _bus[:-BUS_MAX]


def bus_recent(n=120):
    with _bus_lock:
        return list(_bus[-n:])


MODULE_ROLES = {0x7E8: "ECM", 0x7E9: "TCM", 0x768: "ABS/DSC",
                0x73F: "RCM (airbag)", 0x728: "IPC (cluster)",
                0x72E: "BCM", 0x738: "SASM (steering)"}


def module_name(src):
    return MODULE_ROLES.get(src, "Module %03X" % src)


# --------------------------------------------------------------------------
# ELM session with headers-on frame parsing
# --------------------------------------------------------------------------
class ElmError(RuntimeError):
    pass


_FRAME_RE = re.compile(
    r"^([0-9A-Fa-f]{3,8})\s+([0-9A-Fa-f]{2}(?:\s+[0-9A-Fa-f]{2})*)\s*$")


class ElmSession:
    """One ELM327 session, headers ON, CAN (ATSP0 auto by default).

    Every vehicle response is returned as {src_id: payload_bytes} with
    ISO-TP single/multi-frame reassembly done per source module, so
    interleaved multi-module traffic can never contaminate a parse.
    """

    def __init__(self, sock):
        self.s = sock
        self.buf = b""
        self.header = None  # last ATSH value set
        # One request on the wire at a time: the poller and the scan
        # engine share this session, and every request carries its own
        # ATSH header, so atomic requests make sharing safe. (v2's
        # first scan run died of exactly this: two readers splitting
        # one reply stream into a timeout.)
        self._io = threading.Lock()

    @classmethod
    def connect(cls, host, port, timeout=12.0):
        sock = socket.create_connection((host, port), timeout=timeout)
        dev = cls(sock)
        dev.at("ATZ", wait=2.0)
        dev.at("ATE0")
        dev.at("ATL0")
        dev.at("ATH1")   # headers on: module attribution
        dev.at("ATSP0")  # automatic protocol (v1-proven on this car)
        return dev

    def close(self):
        try:
            self.s.close()
        except Exception:
            pass

    # -- raw plumbing ------------------------------------------------------
    def _read_to_prompt(self):
        while b">" not in self.buf:
            chunk = self.s.recv(4096)
            if not chunk:
                raise ElmError("adapter closed the connection")
            self.buf += chunk
        raw, self.buf = self.buf.split(b">", 1)
        return raw.decode(errors="replace")

    def at(self, c, wait=0.0):
        """Send an AT command (or any command) and return raw text."""
        with self._io:
            return self._at_locked(c, wait)

    def _at_locked(self, c, wait=0.0):
        self.s.sendall((c + "\r").encode())
        if wait:
            time.sleep(wait)
        out = self._read_to_prompt()
        lines = [ln.strip() for ln in out.replace("\r", "\n").split("\n")]
        lines = [ln for ln in lines if ln and ln.upper() != c.upper()]
        return "\n".join(lines)

    def set_header(self, header):
        if self.header != header:
            self.at("ATSH" + header)
            self.header = header

    # -- frame parsing ------------------------------------------------------
    @staticmethod
    def parse_frames(text):
        """Parse ATH1 output -> (frames, notes).

        frames: list of (src_id, payload_bytes) fully reassembled.
        notes:  non-frame lines (NO DATA, ?, CAN ERROR, SEARCHING...).
        """
        done = []
        pending = {}  # src -> [total_len, bytearray, next_seq]
        notes = []
        for ln in text.split("\n"):
            ln = ln.strip()
            if not ln:
                continue
            m = _FRAME_RE.match(ln)
            if not m:
                notes.append(ln)
                continue
            src = int(m.group(1), 16)
            data = bytes(int(b, 16) for b in m.group(2).split())
            if not data:
                continue
            pci = data[0]
            ftype = pci >> 4
            if ftype == 0:  # single frame
                ln_len = pci & 0x0F
                payload = data[1:1 + ln_len] if ln_len else data[1:]
                done.append((src, payload))
            elif ftype == 1:  # first frame
                if len(data) < 2:
                    continue
                total = ((pci & 0x0F) << 8) | data[1]
                body = bytearray(data[2:])
                if len(body) >= total:
                    done.append((src, bytes(body[:total])))
                else:
                    pending[src] = [total, body, 1]
            elif ftype == 2:  # consecutive frame
                st = pending.get(src)
                if st is None:
                    continue
                total, body, seq = st
                if (pci & 0x0F) != (seq & 0x0F):
                    pending.pop(src, None)
                    continue
                body += data[1:]
                if len(body) >= total:
                    done.append((src, bytes(body[:total])))
                    pending.pop(src, None)
                else:
                    st[2] = seq + 1
            # ftype 3 = flow control: never displayed toward tester
        return done, notes

    # -- vehicle requests ---------------------------------------------------
    def request(self, cmdstr, label=None, header=None,
                pending_timeout=0.0, keepalive=False):
        """Send a vehicle request; return ({src: payload}, raw_text).

        Payloads are the full reassembled message (starting with the
        service response byte, e.g. 0x41 / 0x49 / 0x62 / 0x7F).
        """
        if header:
            self.set_header(header)
        raw = self.at(cmdstr)
        frames, notes = self.parse_frames(raw)
        by_src = {}
        for src, payload in frames:
            by_src.setdefault(src, payload)
        summaries = []
        for src in sorted(by_src):
            summaries.append("%s answered (%d bytes)"
                             % (module_name(src), len(by_src[src])))
        if not by_src and notes:
            summaries.append("no answer: " + ", ".join(notes[:2]))
        bus_log(cmdstr, label, frames, raw, summaries)
        if pending_timeout:
            by_src = self._ride_pending(cmdstr, by_src, label,
                                        pending_timeout, keepalive)
        return by_src, raw

    def _read_more(self, timeout_s):
        """Read one more prompt-terminated block, waiting at most
        timeout_s. Returns '' when nothing arrived in time; bytes
        already in the buffer are kept for the next read."""
        old = self.s.gettimeout()
        self.s.settimeout(max(0.2, timeout_s))
        try:
            return self._read_to_prompt()
        except (socket.timeout, TimeoutError):
            return ""
        finally:
            try:
                self.s.settimeout(old)
            except Exception:
                pass

    def _ride_pending(self, cmdstr, by_src, label, timeout_s, keepalive):
        """NRC 0x78 (responsePending) is a WAIT, not a verdict: the
        module is still working (e.g. mid-erase on a 0x14 clear) and
        its final response is still coming. Keep reading for it,
        bounded by timeout_s, and swap each pending module's 7F..78
        for its final payload. With keepalive set, TesterPresent
        (3E 80, positive response suppressed) is sent between waits
        so an open extended session cannot time out mid-wait."""
        pending = {src: p for src, p in by_src.items()
                   if len(p) >= 3 and p[0] == 0x7F and p[2] == 0x78}
        if not pending:
            return by_src
        deadline = time.time() + timeout_s
        last_tp = 0.0
        with self._io:
            while pending and time.time() < deadline:
                if keepalive and time.time() - last_tp >= 2.0:
                    try:
                        self.s.sendall(b"3E80\r")
                    except Exception:
                        break
                    last_tp = time.time()
                try:
                    block = self._read_more(
                        min(2.5, max(0.2, deadline - time.time())))
                except Exception:
                    break
                if not block:
                    continue
                frames, _notes = self.parse_frames(block)
                if not frames:
                    continue
                for src, payload in frames:
                    if src not in pending:
                        continue
                    if (len(payload) >= 3 and payload[0] == 0x7F
                            and payload[2] == 0x78):
                        continue  # still working - keep waiting
                    by_src[src] = payload
                    pending.pop(src, None)
                bus_log(cmdstr + " (pending)", label, frames, block,
                        ["final response collected"
                         if not pending else "still pending"])
        return by_src

    def j1979(self, mode, pid=None, header="7DF", label=None):
        """J1979 request. Returns {src: data_bytes_after_prefix} for
        positive responses only; modules that did not answer positively
        are simply absent. Prefix = (mode+0x40[, pid])."""
        cmdstr = "%02X" % mode + (pid or "")
        expect = bytes([mode + 0x40]) + (bytes.fromhex(pid) if pid else b"")
        by_src, raw = self.request(cmdstr, label=label, header=header)
        out = {}
        for src, payload in by_src.items():
            if payload[:len(expect)] == expect:
                out[src] = payload[len(expect):]
        return out, raw

    def uds_read(self, did, header="7E0", label=None):
        """UDS ReadDataByIdentifier (0x22) — the only UDS service this
        build can emit. Returns {src: ('pos', bytes) | ('neg', nrc)}."""
        cmdstr = "22" + did
        by_src, raw = self.request(cmdstr, label=label, header=header)
        out = {}
        didb = bytes.fromhex(did)
        for src, payload in by_src.items():
            if payload[:1] == b"\x7f" and len(payload) >= 3:
                out[src] = ("neg", payload[2])
            elif payload[:3] == b"\x62" + didb:
                out[src] = ("pos", payload[3:])
            elif payload:
                out[src] = ("other", payload)
        return out, raw


# --------------------------------------------------------------------------
# Shared decoders
# --------------------------------------------------------------------------
def fmt_dtc(a, b):
    table = "PCBU"
    return "%s%d%d%X%X" % (table[(a >> 6) & 3], (a >> 4) & 3, a & 0xF,
                           (b >> 4) & 0xF, b & 0xF)


def parse_dtcs(data):
    """Mode 03/07/0A payload (after the mode byte) -> list of DTCs.
    A payload of a single 0x00 byte (or empty) means no codes — this is
    the exact case v1 misread when two modules' replies were glued."""
    if not data or data == b"\x00":
        return []
    codes = []
    for i in range(0, len(data) - 1, 2):
        a, b = data[i], data[i + 1]
        if a == 0 and b == 0:
            continue
        codes.append(fmt_dtc(a, b))
    return codes


def support_bits(data, base_pid):
    """4-byte support mask -> sorted list of supported PIDs (ints)."""
    pids = []
    for i in range(4):
        for bit in range(8):
            if data[i] & (0x80 >> bit):
                pids.append(base_pid + i * 8 + bit + 1)
    return pids


def ascii_clean(data):
    chars = [b for b in data if 32 <= b < 127]
    return bytes(chars).decode(errors="replace").strip("\x00 ")


def parse_mode09(infotype, data):
    """Mode 09 payload after (0x49, infotype): first byte is a count /
    message-count on most types. Returns decoded dict; raw kept by the
    caller regardless."""
    if not data:
        return {}
    body = data[1:] if len(data) > 1 else b""
    if infotype == 0x02:  # VIN
        return {"vin": ascii_clean(body)[:17]}
    if infotype == 0x04:  # Calibration ID(s), 16-byte fields
        ids = []
        for i in range(0, len(body) - 15, 16):
            t = ascii_clean(body[i:i + 16])
            if t:
                ids.append(t)
        return {"cal_ids": ids}
    if infotype == 0x06:  # CVN(s), 4-byte values
        cvns = []
        for i in range(0, len(body) - 3, 4):
            cvns.append(body[i:i + 4].hex().upper())
        return {"cvns": cvns}
    if infotype == 0x0A:  # ECU name, 20-byte field
        return {"ecu_name": ascii_clean(body[:20])}
    return {"ascii": ascii_clean(body)}


NRC_NAMES = {
    0x10: "generalReject", 0x11: "serviceNotSupported",
    0x12: "subFunctionNotSupported", 0x13: "incorrectMessageLength",
    0x14: "responseTooLong", 0x22: "conditionsNotCorrect",
    0x31: "requestOutOfRange", 0x33: "securityAccessDenied",
    0x35: "invalidKey", 0x36: "exceedNumberOfAttempts",
    0x37: "requiredTimeDelayNotExpired", 0x78: "responsePending",
    0x7E: "subFunctionNotSupportedInActiveSession",
    0x7F: "serviceNotSupportedInActiveSession",
}

# --------------------------------------------------------------------------
# Mode 01 decoder table (SAE J1979 standard formulas).
# pid -> (key, name, unit, category, decoder)
# decoder(bytes) -> {"value": primary, ...named sub-values...}
# A supported PID with no standard formula keeps its raw bytes in the
# scan record (raw is data, never dropped) and shows as raw-only here.
# --------------------------------------------------------------------------
def _pct(a):
    return round(a * 100 / 255, 1)


def _trim(a):
    return round((a - 128) * 100 / 128, 1)


def _u16(v):
    return v[0] * 256 + v[1]


def _s16(v):
    x = v[0] * 256 + v[1]
    return x - 65536 if x >= 32768 else x


def _temp(v):
    return v[0] - 40


def _o2_pair(v):
    out = {"value": round(v[0] / 200, 3)}
    if len(v) >= 2 and v[1] != 0xFF:
        out["trim_pct"] = _trim(v[1])
    return out


def _lambda_v(v):
    if len(v) < 4:
        return {"value": None}
    return {"value": round(_u16(v) / 32768, 3),
            "voltage_v": round(_u16(v[2:]) * 0.000122, 3)}


def _lambda_ma(v):
    if len(v) < 4:
        return {"value": None}
    return {"value": round(_u16(v) / 32768, 3),
            "current_ma": round(_s16(v[2:]) / 256, 2)}


def _cat_temp(v):
    return {"value": round(_u16(v) / 10 - 40, 1)}


def _mask(v, base):
    return {"value": None, "supported": support_bits(v, base)}


def _monitor_status(v):
    if len(v) < 4:
        return {"value": None}
    return {"value": v[0] & 0x7F,
            "mil_on": bool(v[0] & 0x80),
            "dtc_count": v[0] & 0x7F,
            "raw": v.hex()}


_FUEL_SYS = {0: "open loop (warm-up)", 1: "closed loop",
             2: "open loop (load)", 4: "open loop (fault)",
             8: "closed loop (O2 fault)"}


def _fuel_sys(v):
    a = v[0]
    return {"value": None,
            "bank1": _FUEL_SYS.get(a & 0x0F, "state %d" % (a & 0x0F)),
            "bank2": _FUEL_SYS.get(a >> 4, "state %d" % (a >> 4))}


PID_INFO = {
    0x01: ("monitor_status", "Monitor status / DTC count", "", "Engine",
           _monitor_status),
    0x02: ("ff_dtc", "Freeze-frame DTC", "", "Engine",
           lambda v: {"value": None,
                      "dtc": fmt_dtc(v[0], v[1]) if len(v) >= 2
                      and (v[0] or v[1]) else None}),
    0x03: ("fuel_system", "Fuel system status", "", "Fuel Trim", _fuel_sys),
    0x04: ("load_pct", "Calculated engine load", "%", "Engine",
           lambda v: {"value": _pct(v[0])}),
    0x05: ("coolant_c", "Engine coolant temperature", "°C", "Temperatures",
           lambda v: {"value": _temp(v)}),
    0x06: ("stft_b1", "Short-term fuel trim B1", "%", "Fuel Trim",
           lambda v: {"value": _trim(v[0])}),
    0x07: ("ltft_b1", "Long-term fuel trim B1", "%", "Fuel Trim",
           lambda v: {"value": _trim(v[0])}),
    0x08: ("stft_b2", "Short-term fuel trim B2", "%", "Fuel Trim",
           lambda v: {"value": _trim(v[0])}),
    0x09: ("ltft_b2", "Long-term fuel trim B2", "%", "Fuel Trim",
           lambda v: {"value": _trim(v[0])}),
    0x0A: ("fuel_pressure_kpa", "Fuel pressure (gauge)", "kPa", "Pressures",
           lambda v: {"value": v[0] * 3}),
    0x0B: ("intake_map_kpa", "Intake manifold pressure", "kPa", "Pressures",
           lambda v: {"value": v[0]}),
    0x0C: ("rpm", "Engine RPM", "rpm", "Engine",
           lambda v: {"value": _u16(v) / 4}),
    0x0D: ("speed_kmh", "Vehicle speed", "km/h", "Speed & Load",
           lambda v: {"value": v[0]}),
    0x0E: ("timing_adv", "Timing advance", "°", "Ignition & Timing",
           lambda v: {"value": v[0] / 2 - 64}),
    0x0F: ("intake_c", "Intake air temperature", "°C", "Temperatures",
           lambda v: {"value": _temp(v)}),
    0x10: ("maf_gs", "MAF air flow rate", "g/s", "Engine",
           lambda v: {"value": round(_u16(v) / 100, 2)}),
    0x11: ("throttle_pct", "Throttle position", "%", "Engine",
           lambda v: {"value": _pct(v[0])}),
    0x12: ("sec_air", "Commanded secondary air", "", "Emissions & O2",
           lambda v: {"value": None, "raw": v.hex()}),
    0x13: ("o2_present_13", "O2 sensors present (PID 13)", "", "Emissions & O2",
           lambda v: {"value": None, "raw": v.hex()}),
    0x14: ("o2_b1s1_v", "O2 voltage B1S1", "V", "Emissions & O2", _o2_pair),
    0x15: ("o2_b1s2_v", "O2 voltage B1S2", "V", "Emissions & O2", _o2_pair),
    0x16: ("o2_b1s3_v", "O2 voltage B1S3", "V", "Emissions & O2", _o2_pair),
    0x17: ("o2_b1s4_v", "O2 voltage B1S4", "V", "Emissions & O2", _o2_pair),
    0x18: ("o2_b2s1_v", "O2 voltage B2S1", "V", "Emissions & O2", _o2_pair),
    0x19: ("o2_b2s2_v", "O2 voltage B2S2", "V", "Emissions & O2", _o2_pair),
    0x1A: ("o2_b2s3_v", "O2 voltage B2S3", "V", "Emissions & O2", _o2_pair),
    0x1B: ("o2_b2s4_v", "O2 voltage B2S4", "V", "Emissions & O2", _o2_pair),
    0x1C: ("obd_standard", "OBD standard", "", "Other",
           lambda v: {"value": v[0]}),
    0x1D: ("o2_present_1d", "O2 sensors present (PID 1D)", "", "Emissions & O2",
           lambda v: {"value": None, "raw": v.hex()}),
    0x1E: ("aux_input", "Auxiliary input status (PTO)", "", "Other",
           lambda v: {"value": None, "pto_on": bool(v[0] & 0x01)}),
    0x1F: ("runtime_s", "Run time since engine start", "s", "Engine",
           lambda v: {"value": _u16(v)}),
    0x20: ("support_20", "Supported PIDs 21–40", "", "Other",
           lambda v: _mask(v, 0x20)),
    0x21: ("dist_mil_km", "Distance with MIL on", "km", "Emissions & O2",
           lambda v: {"value": _u16(v)}),
    0x22: ("frp_rel_kpa", "Fuel rail pressure (rel. manifold)", "kPa",
           "Pressures", lambda v: {"value": round(_u16(v) * 0.079, 1)}),
    0x23: ("frp_gauge_kpa", "Fuel rail pressure (gauge)", "kPa", "Pressures",
           lambda v: {"value": _u16(v) * 10}),
    0x24: ("o2_w1", "O2 wideband 1 (lambda / V)", "", "Emissions & O2",
           _lambda_v),
    0x25: ("o2_w2", "O2 wideband 2 (lambda / V)", "", "Emissions & O2",
           _lambda_v),
    0x26: ("o2_w3", "O2 wideband 3 (lambda / V)", "", "Emissions & O2",
           _lambda_v),
    0x27: ("o2_w4", "O2 wideband 4 (lambda / V)", "", "Emissions & O2",
           _lambda_v),
    0x28: ("o2_w5", "O2 wideband 5 (lambda / V)", "", "Emissions & O2",
           _lambda_v),
    0x29: ("o2_w6", "O2 wideband 6 (lambda / V)", "", "Emissions & O2",
           _lambda_v),
    0x2A: ("o2_w7", "O2 wideband 7 (lambda / V)", "", "Emissions & O2",
           _lambda_v),
    0x2B: ("o2_w8", "O2 wideband 8 (lambda / V)", "", "Emissions & O2",
           _lambda_v),
    0x2C: ("egr_pct", "Commanded EGR", "%", "Emissions & O2",
           lambda v: {"value": _pct(v[0])}),
    0x2D: ("egr_error_pct", "EGR error", "%", "Emissions & O2",
           lambda v: {"value": _trim(v[0])}),
    0x2E: ("evap_purge_pct", "Commanded EVAP purge", "%", "Emissions & O2",
           lambda v: {"value": _pct(v[0])}),
    0x2F: ("fuel_pct", "Fuel tank level", "%", "Engine",
           lambda v: {"value": _pct(v[0])}),
    0x30: ("warmups", "Warm-ups since codes cleared", "", "Emissions & O2",
           lambda v: {"value": v[0]}),
    0x31: ("dist_clear_km", "Distance since codes cleared", "km",
           "Emissions & O2", lambda v: {"value": _u16(v)}),
    0x32: ("evap_vp_pa", "EVAP system vapor pressure", "Pa", "Pressures",
           lambda v: {"value": round(_s16(v) / 4, 1)}),
    0x33: ("baro_kpa", "Barometric pressure", "kPa", "Pressures",
           lambda v: {"value": v[0]}),
    0x34: ("o2_c1", "O2 wideband 1 (lambda / mA)", "", "Emissions & O2",
           _lambda_ma),
    0x35: ("o2_c2", "O2 wideband 2 (lambda / mA)", "", "Emissions & O2",
           _lambda_ma),
    0x36: ("o2_c3", "O2 wideband 3 (lambda / mA)", "", "Emissions & O2",
           _lambda_ma),
    0x37: ("o2_c4", "O2 wideband 4 (lambda / mA)", "", "Emissions & O2",
           _lambda_ma),
    0x38: ("o2_c5", "O2 wideband 5 (lambda / mA)", "", "Emissions & O2",
           _lambda_ma),
    0x39: ("o2_c6", "O2 wideband 6 (lambda / mA)", "", "Emissions & O2",
           _lambda_ma),
    0x3A: ("o2_c7", "O2 wideband 7 (lambda / mA)", "", "Emissions & O2",
           _lambda_ma),
    0x3B: ("o2_c8", "O2 wideband 8 (lambda / mA)", "", "Emissions & O2",
           _lambda_ma),
    0x3C: ("cat_b1s1_c", "Catalyst temperature B1S1", "°C", "Temperatures",
           _cat_temp),
    0x3D: ("cat_b2s1_c", "Catalyst temperature B2S1", "°C", "Temperatures",
           _cat_temp),
    0x3E: ("cat_b1s2_c", "Catalyst temperature B1S2", "°C", "Temperatures",
           _cat_temp),
    0x3F: ("cat_b2s2_c", "Catalyst temperature B2S2", "°C", "Temperatures",
           _cat_temp),
    0x40: ("support_40", "Supported PIDs 41–60", "", "Other",
           lambda v: _mask(v, 0x40)),
    0x41: ("monitor_cycle", "Monitors status this drive cycle", "",
           "Emissions & O2",
           lambda v: {"value": None, "raw": v.hex()}),
    0x42: ("module_voltage", "Control module voltage", "V", "Electrical",
           lambda v: {"value": round(_u16(v) / 1000, 2)}),
    0x43: ("abs_load_pct", "Absolute load value", "%", "Speed & Load",
           lambda v: {"value": round(_u16(v) * 100 / 255, 1)}),
    0x44: ("cmd_lambda", "Commanded equivalence ratio", "", "Fuel Trim",
           lambda v: {"value": round(_u16(v) / 32768, 3)}),
    0x45: ("rel_throttle_pct", "Relative throttle position", "%", "Engine",
           lambda v: {"value": _pct(v[0])}),
    0x46: ("ambient_c", "Ambient air temperature", "°C", "Temperatures",
           lambda v: {"value": _temp(v)}),
    0x47: ("abs_throttle_b_pct", "Absolute throttle position B", "%",
           "Engine", lambda v: {"value": _pct(v[0])}),
    0x48: ("abs_throttle_c_pct", "Absolute throttle position C", "%",
           "Engine", lambda v: {"value": _pct(v[0])}),
    0x49: ("accel_d_pct", "Accelerator pedal position D", "%", "Engine",
           lambda v: {"value": _pct(v[0])}),
    0x4A: ("accel_e_pct", "Accelerator pedal position E", "%", "Engine",
           lambda v: {"value": _pct(v[0])}),
    0x4B: ("accel_f_pct", "Accelerator pedal position F", "%", "Engine",
           lambda v: {"value": _pct(v[0])}),
    0x4C: ("cmd_throttle_pct", "Commanded throttle actuator", "%", "Engine",
           lambda v: {"value": _pct(v[0])}),
    0x4D: ("time_mil_min", "Time run with MIL on", "min", "Emissions & O2",
           lambda v: {"value": _u16(v)}),
    0x4E: ("time_clear_min", "Time since codes cleared", "min",
           "Emissions & O2", lambda v: {"value": _u16(v)}),
    0x4F: ("max_values", "Maximum values (equiv/O2/MAF/MAP)", "", "Other",
           lambda v: {"value": None, "raw": v.hex()}),
    0x50: ("max_maf_gs", "Max air flow rate from MAF", "g/s", "Engine",
           lambda v: {"value": v[0] * 10}),
    0x51: ("fuel_type", "Fuel type", "", "Other",
           lambda v: {"value": v[0]}),
    0x52: ("ethanol_pct", "Ethanol fuel %", "%", "Fuel Trim",
           lambda v: {"value": _pct(v[0])}),
    0x53: ("evap_abs_kpa", "Absolute EVAP vapor pressure", "kPa",
           "Pressures", lambda v: {"value": round(_u16(v) / 200, 2)}),
    0x54: ("evap_vp2_pa", "EVAP vapor pressure (alt)", "Pa", "Pressures",
           lambda v: {"value": _s16(v)}),
    0x55: ("o2_stft_sec_b1", "Secondary O2 STFT B1", "%", "Fuel Trim",
           lambda v: {"value": _trim(v[0]),
                      "b3_pct": _trim(v[1]) if len(v) > 1 else None}),
    0x56: ("o2_ltft_sec_b1", "Secondary O2 LTFT B1", "%", "Fuel Trim",
           lambda v: {"value": _trim(v[0]),
                      "b3_pct": _trim(v[1]) if len(v) > 1 else None}),
    0x57: ("o2_stft_sec_b2", "Secondary O2 STFT B2", "%", "Fuel Trim",
           lambda v: {"value": _trim(v[0]),
                      "b4_pct": _trim(v[1]) if len(v) > 1 else None}),
    0x58: ("o2_ltft_sec_b2", "Secondary O2 LTFT B2", "%", "Fuel Trim",
           lambda v: {"value": _trim(v[0]),
                      "b4_pct": _trim(v[1]) if len(v) > 1 else None}),
    0x59: ("frp_abs_kpa", "Fuel rail absolute pressure", "kPa", "Pressures",
           lambda v: {"value": _u16(v) * 10}),
    0x5A: ("rel_accel_pct", "Relative accelerator pedal", "%", "Engine",
           lambda v: {"value": _pct(v[0])}),
    0x5B: ("hybrid_batt_pct", "Hybrid battery remaining life", "%",
           "Electrical", lambda v: {"value": _pct(v[0])}),
    0x5C: ("oil_temp_c", "Engine oil temperature", "°C", "Temperatures",
           lambda v: {"value": _temp(v)}),
    0x5D: ("inj_timing", "Fuel injection timing", "°", "Ignition & Timing",
           lambda v: {"value": round(_u16(v) / 128 - 210, 2)}),
    0x5E: ("fuel_rate_lh", "Engine fuel rate", "L/h", "Engine",
           lambda v: {"value": round(_u16(v) / 20, 2)}),
    0x5F: ("emission_req", "Emission requirements", "", "Other",
           lambda v: {"value": v[0]}),
    0x60: ("support_60", "Supported PIDs 61–80", "", "Other",
           lambda v: _mask(v, 0x60)),
    0x61: ("demand_torque_pct", "Driver demand engine torque", "%",
           "Speed & Load", lambda v: {"value": v[0] - 125}),
    0x62: ("actual_torque_pct", "Actual engine torque", "%", "Speed & Load",
           lambda v: {"value": v[0] - 125}),
    0x63: ("ref_torque_nm", "Engine reference torque", "Nm", "Speed & Load",
           lambda v: {"value": _u16(v)}),
    0x64: ("torque_data", "Engine percent torque data", "%", "Speed & Load",
           lambda v: {"value": None, "raw": v.hex()}),
    0x65: ("aux_io", "Auxiliary input/output", "", "Other",
           lambda v: {"value": None, "raw": v.hex()}),
    0x66: ("maf_sensor", "Mass air flow sensor", "g/s", "Engine",
           lambda v: {"value": round(_u16(v[1:]) / 32, 2)}
           if len(v) >= 3 else {"value": None, "raw": v.hex()}),
    0x67: ("coolant_sensor", "Engine coolant temperature (sensor)", "°C",
           "Temperatures",
           lambda v: {"value": v[1] - 40} if len(v) >= 2
           else {"value": None, "raw": v.hex()}),
    0x68: ("intake_sensor", "Intake air temperature sensor", "°C",
           "Temperatures",
           lambda v: {"value": v[1] - 40} if len(v) >= 2
           else {"value": None, "raw": v.hex()}),
    0x77: ("cac_temp_c", "Charge air cooler temperature", "°C",
           "Temperatures",
           lambda v: {"value": v[1] - 40} if len(v) >= 2
           else {"value": None, "raw": v.hex()}),
    0x78: ("egt_b1", "Exhaust gas temperature B1", "°C", "Temperatures",
           lambda v: {"value": round(_u16(v[1:]) / 10 - 40, 1)}
           if len(v) >= 3 else {"value": None, "raw": v.hex()}),
    0x79: ("egt_b2", "Exhaust gas temperature B2", "°C", "Temperatures",
           lambda v: {"value": round(_u16(v[1:]) / 10 - 40, 1)}
           if len(v) >= 3 else {"value": None, "raw": v.hex()}),
    0x7D: ("nox_nte", "NOx NTE control area status", "", "Emissions & O2",
           lambda v: {"value": None, "raw": v.hex()}),
    0x80: ("support_80", "Supported PIDs 81–A0", "", "Other",
           lambda v: _mask(v, 0x80)),
    0x8D: ("throttle_g_pct", "Throttle position G", "%", "Engine",
           lambda v: {"value": _pct(v[0])}),
    0x8E: ("friction_torque_pct", "Engine friction torque", "%",
           "Speed & Load", lambda v: {"value": v[0] - 125}),
    0xA0: ("support_A0", "Supported PIDs A1–C0", "", "Other",
           lambda v: _mask(v, 0xA0)),
    0xA2: ("cyl_fuel_rate", "Cylinder fuel rate", "mg/stroke", "Engine",
           lambda v: {"value": round(_u16(v) / 32, 2)}),
    0xA6: ("odometer_km", "Odometer", "km", "Speed & Load",
           lambda v: {"value": round(
               (v[0] * 16777216 + v[1] * 65536 + v[2] * 256 + v[3]) / 10, 1)}
           if len(v) >= 4 else {"value": None}),
}


def decode_pid(pid, data):
    """Decode one Mode 01 PID payload. Returns dict with at least
    {"value": ...}; unknown PIDs return {"value": None} and the caller
    keeps the raw hex."""
    info = PID_INFO.get(pid)
    if info is None or not data:
        return {"value": None}
    try:
        out = info[4](bytes(data))
        return out if isinstance(out, dict) else {"value": out}
    except Exception:
        return {"value": None}


def pid_meta(pid):
    info = PID_INFO.get(pid)
    if info is None:
        return {"key": "pid_%02x" % pid, "name": "PID %02X" % pid,
                "unit": "", "category": "Other"}
    return {"key": info[0], "name": info[1], "unit": info[2],
            "category": info[3]}


# --------------------------------------------------------------------------
# Mode 06 (on-board monitor results) — CAN format: after 0x46, records of
# TID(1) CID(1) USID(1) value(2) min(2) max(2). Decoded where the USID
# scaling is standard; raw integers always kept.
# --------------------------------------------------------------------------
USID_SCALE = {
    0x01: (0.1, "%"), 0x02: (0.01, "ratio"), 0x03: (1, "counts"),
    0x04: (0.00390625, "V"), 0x05: (1, "s"), 0x06: (0.1, "°C"),
    0x07: (0.01, "g/s"), 0x08: (0.25, "kPa"), 0x09: (0.01, "V"),
    0x0A: (0.01, "A"), 0x80: (1, "counts"), 0x81: (0.1, "%"),
}


def parse_mode06(data):
    records = []
    i = 0
    while i + 9 <= len(data):
        tid, cid, usid = data[i], data[i + 1], data[i + 2]
        val = _s16(data[i + 3:i + 5])
        lo = _s16(data[i + 5:i + 7])
        # max follows in the next 2 bytes when present
        hi = _s16(data[i + 7:i + 9]) if i + 9 <= len(data) else None
        rec = {"tid": "%02X" % tid, "cid": "%02X" % cid,
               "usid": "%02X" % usid, "value_raw": val, "min_raw": lo,
               "max_raw": hi}
        if usid in USID_SCALE:
            f, unit = USID_SCALE[usid]
            rec["value"] = round(val * f, 3)
            rec["unit"] = unit
        records.append(rec)
        i += 9
    return records


# --------------------------------------------------------------------------
# VIN decode (profile: year / make, best-effort, labelled as decoded)
# --------------------------------------------------------------------------
_YEAR_CODES = {}
for _i, _c in enumerate("ABCDEFGHJKLMNPRSTVWXY"):
    _YEAR_CODES[_c] = 2010 + _i
for _i, _c in enumerate("123456789"):
    _YEAR_CODES[_c] = 2001 + _i

_WMI_MAKES = {
    "1HG": "Honda", "1FA": "Ford", "1G1": "Chevrolet", "1GC": "Chevrolet",
    "1GT": "GMC", "2T1": "Toyota", "JT": "Toyota", "4T1": "Toyota",
    "5YJ": "Tesla", "3KP": "Kia", "KMH": "Hyundai", "KNA": "Kia",
    "KNM": "Kia", "5NP": "Hyundai", "5XX": "Kia", "KND": "Kia",
    "1N4": "Nissan", "JN1": "Nissan", "3N1": "Nissan", "1C4": "Jeep",
    "1C6": "Ram", "3C6": "Ram", "1B7": "Dodge", "2B3": "Dodge",
    "WBA": "BMW", "WDD": "Mercedes-Benz", "WAU": "Audi", "WVW": "Volkswagen",
    "19X": "Honda", "2HG": "Honda", "JHM": "Honda", "JF1": "Subaru",
    "JF2": "Subaru", "4S3": "Subaru", "JM1": "Mazda", "JM3": "Mazda",
    "1FT": "Ford", "1FM": "Ford", "3FA": "Ford", "WP0": "Porsche",
    "ZFF": "Ferrari", "SAL": "Land Rover", "1GK": "GMC", "3GN": "Chevrolet",
    "5TD": "Toyota", "2HK": "Honda", "1VW": "Volkswagen",
}


def decode_vin(vin):
    out = {"vin": vin}
    if vin and len(vin) >= 10:
        out["year"] = _YEAR_CODES.get(vin[9])
        out["make"] = _WMI_MAKES.get(vin[:3]) or _WMI_MAKES.get(vin[:2])
    return out
