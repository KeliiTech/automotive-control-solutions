"""Live OBD-II read path over an ELM327-class adapter (socket transport).

Added 2026-12-25 at Justin's order. Read-only by construction: Modes 01
(live data), 03 (stored DTCs) and 09 (VIN) only. No service writes, no
clearing, no programming. The adapter link is a TCP socket: a Wi-Fi
ELM327 natively, or a Bluetooth adapter bridged to a localhost socket
by an Android bridge app -- the code path is identical.

The E98 bench scaffold in transport.py is untouched; this module is the
generic vehicle-data path, separate from the bench guard's scope (that
guard governs E98 flash sessions, not legislated OBD-II reads).
"""
from __future__ import annotations

import socket


class ElmError(RuntimeError):
    pass


class Elm327:
    """One ELM327 session over a connected socket."""

    def __init__(self, sock: socket.socket):
        self.s = sock
        self.buf = b""

    @classmethod
    def connect(cls, host: str, port: int, timeout: float = 20.0) -> "Elm327":
        sock = socket.create_connection((host, port), timeout=timeout)
        dev = cls(sock)
        dev.cmd("ATZ", wait=2.0)          # reset; banner reply
        dev.cmd("ATE0")                    # echo off
        dev.cmd("ATL0")                    # linefeeds off
        dev.cmd("ATH0")                    # headers off
        dev.cmd("ATSP0")                   # automatic protocol
        return dev

    def _read_to_prompt(self) -> str:
        while b">" not in self.buf:
            chunk = self.s.recv(4096)
            if not chunk:
                raise ElmError("adapter closed the connection")
            self.buf += chunk
        raw, self.buf = self.buf.split(b">", 1)
        return raw.decode(errors="replace")

    def cmd(self, c: str, wait: float = 0.0) -> str:
        self.s.sendall((c + "\r").encode())
        out = self._read_to_prompt()
        lines = [ln.strip() for ln in out.replace("\r", "\n").split("\n")]
        lines = [ln for ln in lines if ln and ln.upper() != c.upper()
                 and "SEARCHING" not in ln.upper()]
        return "\n".join(lines)

    def request(self, mode_pid: str) -> list[int]:
        """Send a mode/PID request, return the payload bytes after the
        positive-response echo of mode+0x40 and the PID byte(s)."""
        out = self.cmd(mode_pid)
        if not out or "NO DATA" in out.upper() or out.strip() == "?":
            return []
        hexes = []
        for ln in out.split("\n"):
            ln = ln.strip().replace(" ", "")
            if ln and all(ch in "0123456789abcdefABCDEF" for ch in ln):
                hexes.append(ln)
        if not hexes:
            return []
        data = bytes.fromhex("".join(hexes))
        mode = int(mode_pid[:2], 16)
        pid_len = 1 if len(mode_pid) <= 4 else 2
        expect = bytes([mode + 0x40]) + bytes.fromhex(mode_pid[2:2 + pid_len * 2])
        idx = data.find(expect)
        if idx < 0:
            return []
        return list(data[idx + len(expect):])

    def pid(self, pid: str) -> list[int]:
        return self.request("01" + pid)

    def vin(self) -> str:
        out = self.cmd("0902")
        data = bytearray()
        for ln in out.split("\n"):
            ln = ln.strip()
            # ELM clones return Mode 09 multi-frame replies as ISO-TP
            # frame lines ("0: 49 02 01 ...", "1: ..."); drop the
            # frame-index prefix. A bare leading length line ("014")
            # is skipped too.
            if ":" in ln:
                ln = ln.split(":", 1)[1]
            ln = ln.replace(" ", "")
            if not ln or not all(ch in "0123456789abcdefABCDEF"
                                 for ch in ln):
                continue
            if not data and len(ln) <= 4:
                continue
            try:
                data += bytes.fromhex(ln)
            except ValueError:
                continue
        idx = bytes(data).find(bytes([0x49, 0x02]))
        if idx < 0:
            return ""
        body = data[idx + 3:]  # skip 49 02 + message-count byte
        chars = [b for b in body if 32 <= b < 127]
        return bytes(chars).decode(errors="replace")[:17]

    def dtcs(self) -> list[str]:
        payload = self.request("03")
        codes = []
        table = "PCBU"
        for i in range(0, len(payload) - 1, 2):
            a, b = payload[i], payload[i + 1]
            if a == 0 and b == 0:
                continue
            codes.append(f"{table[(a >> 6) & 3]}{(a >> 4) & 3}{a & 0xF}{b >> 4:X}{b & 0xF:X}")
        return codes

    def snapshot(self) -> dict:
        def one(pid, fn):
            v = self.pid(pid)
            return fn(v) if v else None
        return {
            "rpm": one("0C", lambda v: (v[0] * 256 + v[1]) / 4),
            "speed_kmh": one("0D", lambda v: v[0]),
            "coolant_c": one("05", lambda v: v[0] - 40),
            "throttle_pct": one("11", lambda v: round(v[0] * 100 / 255, 1)),
            "load_pct": one("04", lambda v: round(v[0] * 100 / 255, 1)),
            "fuel_pct": one("2F", lambda v: round(v[0] * 100 / 255, 1)),
        }
