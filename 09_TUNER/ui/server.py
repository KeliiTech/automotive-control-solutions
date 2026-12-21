"""ACS Tuner Console — local web front end for the 09_TUNER backend.

Dependency-free (Python standard library only), following the ACS
Firmware School server.py pattern. Wraps the real acs_tuner backend:
identity, checksum verify/fixup, definitions packs, simulated transport,
plus an experimental READ-ONLY ELM327 probe behind the bench guard.

Safety posture is the backend's own, unchanged:
  * Originals are read-only. Edits happen only on a working copy.
  * ME7Sum rule: a change whose safety numbers do not verify is refused
    and the candidate is thrown away — the same rule as the CLI.
  * Real transports stay locked. The ELM327 probe can only ask questions
    (AT info commands + OBD Mode 01 reads from a fixed list). There is
    no write or flash function anywhere in this app.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import socket
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

UI_DIR = Path(__file__).resolve().parent
TUNER_DIR = UI_DIR.parent
SRC_DIR = TUNER_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from acs_tuner.dump import Dump  # noqa: E402
from acs_tuner.identity import extract_identifiers  # noqa: E402
from acs_tuner.checksum import verify_image, fixup_e98  # noqa: E402
from acs_tuner import engines  # noqa: E402
from acs_tuner.plugins import auto_identify  # noqa: E402
from acs_tuner.transport import (  # noqa: E402
    BenchGuard, BenchGuardError, E98ReadSession, open_device,
)

WEB_DIR = UI_DIR / "web"
WORK_DIR = TUNER_DIR / "work" / "ui"
UPLOAD_DIR = WORK_DIR / "uploads"
WORKING_COPY = WORK_DIR / "working_copy.bin"
REPO_PACK = TUNER_DIR / "packs" / "e98_55543455" / "pack.json"
FULL_PACK_CANDIDATES = [
    TUNER_DIR / "work" / "packs_local" / "e98_55543455_full" / "pack.json",
    TUNER_DIR / "work" / "packs_local" / "e98_55543455_full" / "acs_e98_definitions.json",
]
SAMPLE_DIRS = [TUNER_DIR / "work" / "dump"]
MAX_UPLOAD = 64 * 1024 * 1024


class _MemImage:
    """In-memory image with the Dump interface the backend expects."""

    def __init__(self, data: bytes):
        self.data = data
        self.size = len(data)
        self.sha256 = hashlib.sha256(data).hexdigest()

    def slice(self, a, b):
        return self.data[a:b]

    def byte_at(self, o):
        return self.data[o]


def load_pack() -> dict:
    """Best definitions pack available: the full 853-setting pack when it
    is present on this computer (local only, never shipped), otherwise
    the region pack that ships in the repo."""
    for cand in FULL_PACK_CANDIDATES:
        try:
            d = json.loads(cand.read_text())
            if d.get("addresses"):
                return {"source": "full", "path": str(cand),
                        "label": "Full list — every named setting (853) found on this computer",
                        "regions": d.get("regions", []),
                        "addresses": d.get("addresses", []),
                        "claimed_total": d.get("claimed_addresses_total", 853)}
        except Exception:
            continue
    d = json.loads(REPO_PACK.read_text())
    return {"source": "region", "path": str(REPO_PACK),
            "label": "Area list — settings grouped into 4 areas (the full named list is not on this computer)",
            "regions": d.get("regions", []),
            "addresses": d.get("addresses", []),
            "claimed_total": d.get("claimed_addresses_total", 853)}


def validate_bytes(data: bytes):
    """(status, detail, segments, plugin) — same verdict path as the CLI."""
    img = _MemImage(data)
    plugin = auto_identify(img)
    if plugin is not None:
        status, detail = plugin.validate(img)
    else:
        status, detail = verify_image(img)
    segments = None
    if plugin is not None and plugin.spec:
        try:
            res = engines.validate_with_spec(data, engines.load_spec(plugin.spec))
            if res.get("applicable"):
                segments = [
                    {"name": n, "sum_ok": s["sum_ok"], "cvn_ok": s["cvn_ok"],
                     "ok": bool(s["sum_ok"] and s["cvn_ok"])}
                    for n, s in res["segments"].items()]
        except Exception:
            segments = None
    return status, detail, segments, plugin


def value_count(size_str: str) -> int:
    m = re.match(r"\s*(\d+)\s*x\s*(\d+)", size_str or "")
    if m:
        return max(1, min(int(m.group(1)) * int(m.group(2)), 512))
    return 1


def read_values(data: bytes, address: int, count: int):
    out = []
    for i in range(count):
        o = address + 2 * i
        if o + 2 > len(data):
            break
        out.append(int.from_bytes(data[o:o + 2], "big"))
    return out


class AppState:
    def __init__(self):
        self.lock = threading.Lock()
        self.pack = load_pack()
        self.original_path = None
        self.original_name = None
        self.original = None  # bytes

    # -- file handling ---------------------------------------------------
    def load_file(self, path: Path, display_name: str = None):
        d = Dump(Path(path))
        with self.lock:
            self.original_path = str(path)
            self.original_name = display_name or Path(path).name
            self.original = d.data
            self.clear_working_copy()
        return d

    def load_bytes(self, name: str, data: bytes):
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", name) or "uploaded.bin"
        dest = UPLOAD_DIR / safe
        dest.write_bytes(data)
        return self.load_file(dest, safe)

    def working_bytes(self):
        if WORKING_COPY.exists():
            return WORKING_COPY.read_bytes()
        return None

    def effective_bytes(self):
        w = self.working_bytes()
        return w if w is not None else self.original

    def clear_working_copy(self):
        try:
            WORKING_COPY.unlink()
        except FileNotFoundError:
            pass


# --------------------------------------------------------------------------
# ELM327 probe — EXPERIMENTAL, READ-ONLY. Only AT info commands and OBD
# Mode 01 reads from a fixed list ever leave this process. Bench-guarded.
# --------------------------------------------------------------------------

class ElmUnavailable(RuntimeError):
    pass


def _clean_elm(raw: str) -> str:
    lines = []
    for ln in raw.replace("\r", "\n").split("\n"):
        ln = ln.strip()
        if ln and ln != ">":
            lines.append(ln)
    return "\n".join(lines)


class _TcpChannel:
    def __init__(self, host, port, timeout=5.0):
        self.sock = socket.create_connection((host, int(port)), timeout=timeout)
        self.sock.settimeout(timeout)

    def command(self, cmd, timeout=5.0):
        self.sock.settimeout(timeout)
        self.sock.sendall((cmd + "\r").encode())
        buf = b""
        end = time.time() + timeout
        while time.time() < end and b">" not in buf:
            try:
                chunk = self.sock.recv(4096)
            except socket.timeout:
                break
            if not chunk:
                break
            buf += chunk
        return _clean_elm(buf.decode("ascii", "replace"))

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class _SerialChannel:
    def __init__(self, device, baud, timeout=5.0):
        try:
            import serial  # pyserial — optional, only for serial plugs
        except ImportError:
            raise ElmUnavailable(
                "Bluetooth/serial plugs need the pyserial library on this "
                "computer, and it is not installed. A WiFi ELM327 plug "
                "works without it.")
        self.ser = serial.Serial(device, int(baud), timeout=timeout)

    def command(self, cmd, timeout=5.0):
        self.ser.timeout = timeout
        self.ser.write((cmd + "\r").encode())
        buf = b""
        end = time.time() + timeout
        while time.time() < end and b">" not in buf:
            chunk = self.ser.read(4096)
            if chunk:
                buf += chunk
            elif time.time() >= end:
                break
        return _clean_elm(buf.decode("ascii", "replace"))

    def close(self):
        try:
            self.ser.close()
        except Exception:
            pass


def _hex_bytes(text: str):
    toks = re.findall(r"\b[0-9A-Fa-f]{2}\b", text)
    return [int(t, 16) for t in toks]


def decode_pid_read(pid: int, resp: str) -> str:
    bs = _hex_bytes(resp)
    # find the "41 <pid>" answer frame
    data = None
    for i in range(len(bs) - 1):
        if bs[i] == 0x41 and bs[i + 1] == pid:
            data = bs[i + 2:]
            break
    if data is None or not data:
        return "No answer from the vehicle for this reading."
    a = data[0]
    b = data[1] if len(data) > 1 else 0
    if pid == 0x0C:
        return f"Engine speed: {((a << 8) + b) / 4:g} rpm"
    if pid == 0x0D:
        return f"Vehicle speed: {a} km/h"
    if pid == 0x05:
        return f"Coolant temperature: {a - 40} °C"
    if pid == 0x0F:
        return f"Intake air temperature: {a - 40} °C"
    if pid == 0x0B:
        return f"Intake manifold pressure: {a} kPa"
    if pid == 0x11:
        return f"Throttle position: {a * 100 / 255:.0f}%"
    if pid == 0x10:
        return f"Air flow (MAF): {((a << 8) + b) / 100:g} g/s"
    return "Answer bytes: " + " ".join(f"{x:02X}" for x in data)


def decode_supported(resp: str):
    bs = _hex_bytes(resp)
    for i in range(len(bs) - 5):
        if bs[i] == 0x41 and bs[i + 1] == 0x00:
            mask = bs[i + 2:i + 6]
            return [p + 1 for p in range(32)
                    if mask[p // 8] & (0x80 >> (p % 8))]
    return []


def run_elm_probe(body: dict) -> dict:
    checks = body.get("checks") or {}
    guard = BenchGuard(
        bench_power_supply=bool(checks.get("power_safe")),
        spare_ecu=bool(checks.get("my_vehicle_or_spare")),
        operator_present=bool(checks.get("present")))
    try:
        guard.require()
    except BenchGuardError:
        missing = []
        if not guard.bench_power_supply:
            missing.append("power is safe (bench supply, or vehicle parked safely)")
        if not guard.spare_ecu:
            missing.append("this is a spare/test controller or your own vehicle")
        if not guard.operator_present:
            missing.append("you are present and watching")
        return {"locked": True,
                "plain": "The probe stays locked until every safety box is ticked.",
                "missing": missing}

    pids = []
    for p in (body.get("pids") or []):
        m = re.fullmatch(r"01([0-9A-Fa-f]{2})", str(p).strip())
        if m:
            pid = int(m.group(1), 16)
            if pid != 0x00 and pid not in pids:
                pids.append(pid)
    pids = pids[:4]

    mode = (body.get("mode") or "wifi").lower()
    try:
        if mode == "serial":
            ch = _SerialChannel(body.get("device") or "/dev/rfcomm0",
                                body.get("baud") or 38400)
            target = body.get("device") or "/dev/rfcomm0"
        else:
            host = body.get("host") or "192.168.0.10"
            port = int(body.get("port") or 35000)
            ch = _TcpChannel(host, port)
            target = f"{host}:{port}"
    except ElmUnavailable as e:
        return {"locked": False, "connected": False, "plain": str(e)}
    except (OSError, ValueError) as e:
        return {"locked": False, "connected": False,
                "plain": f"Could not reach the plug at {target if 'target' in dir() else ''}. "
                         f"Check it is plugged in, the ignition is on, and the address is right. ({e})"}

    lines = []
    try:
        r = ch.command("ATZ", timeout=6.0)
        lines.append({"label": "Plug reset", "plain": r or "No answer."})
        r = ch.command("ATI")
        lines.append({"label": "Plug identity", "plain": r or "No answer."})
        ch.command("ATE0")
        ch.command("ATSP0")
        r = ch.command("0100", timeout=8.0)
        sup = decode_supported(r)
        lines.append({"label": "Readings this vehicle offers",
                      "plain": ("Supported reading codes: " +
                                ", ".join(f"{p:02X}" for p in sup)) if sup
                               else "The vehicle did not list its readings."})
        for pid in pids:
            r = ch.command(f"01{pid:02X}", timeout=8.0)
            lines.append({"label": f"Reading {pid:02X}",
                          "plain": decode_pid_read(pid, r)})
    except OSError as e:
        return {"locked": False, "connected": False,
                "plain": f"The connection dropped while probing. ({e})"}
    finally:
        ch.close()
    return {"locked": False, "connected": True, "target": target,
            "plain": "Probe finished. Everything above was read-only — nothing was written to the vehicle.",
            "lines": lines}


# --------------------------------------------------------------------------
# HTTP layer
# --------------------------------------------------------------------------

def _plain_status(status: str) -> str:
    return ("All safety numbers check out." if status == "VERIFIED"
            else "Safety numbers do NOT check out.")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    # -- plumbing ---------------------------------------------------------
    @property
    def state(self) -> AppState:
        return self.server.app_state

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _send(self, code, body: bytes, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj).encode(), "application/json")

    def _body(self) -> bytes:
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _body_json(self) -> dict:
        try:
            return json.loads(self._body() or b"{}")
        except json.JSONDecodeError:
            return {}

    # -- GET ---------------------------------------------------------------
    def do_GET(self):
        u = urlsplit(self.path)
        path, qs = u.path, parse_qs(u.query)
        try:
            if path == "/" or path == "/index.html":
                return self._send(200, (WEB_DIR / "index.html").read_bytes(),
                                  "text/html; charset=utf-8")
            if path == "/style.css":
                return self._send(200, (WEB_DIR / "style.css").read_bytes(),
                                  "text/css; charset=utf-8")
            if path == "/app.js":
                return self._send(200, (WEB_DIR / "app.js").read_bytes(),
                                  "text/javascript; charset=utf-8")
            if path == "/api/state":
                return self._json(200, self.api_state())
            if path == "/api/samples":
                return self._json(200, {"samples": self.api_samples()})
            if path == "/api/definitions":
                return self._json(200, self.api_definitions(qs))
            if path == "/api/entry":
                return self._json(200, self.api_entry(qs))
            if path == "/api/tune/state":
                return self._json(200, self.api_tune_state())
            if path == "/api/transport/status":
                return self._json(200, self.api_transport_status())
            return self._json(404, {"error": "not found"})
        except Exception as e:  # never hang the UI on a backend error
            return self._json(500, {"error": f"something went wrong: {e}"})

    # -- POST --------------------------------------------------------------
    def do_POST(self):
        path = urlsplit(self.path).path
        try:
            if path == "/api/open":
                return self._json(200, self.api_open(self._body_json()))
            if path == "/api/upload":
                return self._json(200, self.api_upload())
            if path == "/api/identify":
                self._body()
                return self._json(200, self.api_identify())
            if path == "/api/tune/apply":
                return self._json(200, self.api_tune_apply(self._body_json()))
            if path == "/api/tune/reset":
                self._body()
                with self.state.lock:
                    self.state.clear_working_copy()
                return self._json(200, {"ok": True,
                                        "plain": "Working copy thrown away. You are back to the original file."})
            if path == "/api/transport/sim-demo":
                self._body()
                return self._json(200, self.api_sim_demo())
            if path == "/api/transport/elm-probe":
                return self._json(200, run_elm_probe(self._body_json()))
            return self._json(404, {"error": "not found"})
        except Exception as e:
            return self._json(500, {"error": f"something went wrong: {e}"})

    # -- API implementations -------------------------------------------------
    def api_state(self):
        st = self.state
        out = {"loaded": st.original is not None,
               "pack": {"label": st.pack["label"], "source": st.pack["source"],
                        "settings": len(st.pack["addresses"]),
                        "areas": len(st.pack["regions"]),
                        "claimed_total": st.pack["claimed_total"]}}
        if st.original is not None:
            out.update({"file_name": st.original_name,
                        "size": len(st.original),
                        "sha256": hashlib.sha256(st.original).hexdigest(),
                        "has_working_copy": WORKING_COPY.exists()})
        return out

    def api_samples(self):
        out = []
        for d in SAMPLE_DIRS:
            if d.exists():
                for f in sorted(d.glob("*.bin")):
                    out.append({"name": f.name, "path": str(f),
                                "size": f.stat().st_size})
        return out

    def api_open(self, body):
        p = Path(str(body.get("path") or "")).expanduser()
        if not p.is_file():
            return {"ok": False, "plain": f"No file found at that location: {p}"}
        d = self.state.load_file(p)
        return {"ok": True, "file_name": self.state.original_name,
                "size": d.size, "sha256": d.sha256,
                "plain": "File opened. It is only being read — it will never be changed."}

    def api_upload(self):
        ctype = self.headers.get("Content-Type") or ""
        body = self._body()
        if len(body) > MAX_UPLOAD:
            return {"ok": False, "plain": "That file is too large for this app."}
        name, data = _parse_multipart(body, ctype)
        if data is None:
            return {"ok": False, "plain": "No file was received."}
        d = self.state.load_bytes(name, data)
        return {"ok": True, "file_name": self.state.original_name,
                "size": d.size, "sha256": d.sha256,
                "plain": "File received and opened. The copy you sent stays untouched."}

    def api_identify(self):
        st = self.state
        if st.original is None:
            return {"ok": False, "plain": "Open a controller file first."}
        img = _MemImage(st.original)
        rep = extract_identifiers(img)
        ident = rep.to_dict()
        status, detail, segments, plugin = validate_bytes(st.original)
        v = ident.get("verdict") or {}
        return {
            "ok": True,
            "file_name": st.original_name,
            "size": len(st.original),
            "controller": {
                "name": plugin.name if plugin else "Not recognised",
                "support": ({"FULL": "Fully supported", "PARTIAL": "Partly supported",
                             "STUB": "Not fully supported yet"}.get(plugin.status)
                            if plugin else "Not recognised"),
            },
            "identity": {
                "family": v.get("controller_family", ""),
                "confidence": v.get("confidence", ""),
                "vehicle": v.get("application", ""),
                "maker": v.get("manufacturer", ""),
                "chip": v.get("mcu", ""),
                "os_ids": [o["value"] for o in ident.get("os_ids", [])],
                "part_numbers": sorted({d["part_number"]
                                        for d in ident.get("descriptors", [])}),
            },
            "checksum": {"status": status, "plain": _plain_status(status),
                         "detail": detail},
            "segments": segments,
        }

    def api_definitions(self, qs):
        st = self.state
        q = (qs.get("q", [""])[0] or "").strip().lower()
        offset = int(qs.get("offset", ["0"])[0] or 0)
        limit = max(1, min(int(qs.get("limit", ["100"])[0] or 100), 500))

        def addr_match(a):
            return (not q or q in a["name"].lower()
                    or q in f"{a['address']:x}" or q in str(a["address"])
                    or q == f"{a['address']:06x}")

        entries = []
        for r in st.pack["regions"]:
            if not q or q in r["display_name"].lower():
                entries.append({
                    "type": "area", "name": r["display_name"],
                    "start": r["start"], "start_hex": f"0x{r['start']:X}",
                    "end_hex": f"0x{r['end']:X}", "count": r["count"],
                    "note": "A whole area of settings. The named settings inside "
                            "it are listed when the full list is on this computer."})
        for a in st.pack["addresses"]:
            if addr_match(a):
                entries.append({
                    "type": "setting", "name": a["name"],
                    "address": a["address"],
                    "address_hex": f"0x{a['address']:X}",
                    "size": a.get("size", "")})
        total = len(entries)
        return {"pack": {"label": st.pack["label"], "source": st.pack["source"],
                         "settings_total": len(st.pack["addresses"]),
                         "areas_total": len(st.pack["regions"]),
                         "claimed_total": st.pack["claimed_total"]},
                "total": total, "offset": offset,
                "entries": entries[offset:offset + limit]}

    def _find_entry(self, address: int):
        for a in self.state.pack["addresses"]:
            if a["address"] == address:
                return {"type": "setting", "name": a["name"],
                        "address": address, "size": a.get("size", "")}
        for r in self.state.pack["regions"]:
            if r["start"] <= address <= r["end"]:
                return {"type": "area", "name": r["display_name"],
                        "address": address, "size": ""}
        return {"type": "raw", "name": "Position in the file",
                "address": address, "size": ""}

    def api_entry(self, qs):
        st = self.state
        address = int(qs.get("address", ["0"])[0], 0)
        entry = self._find_entry(address)
        out = {"entry": {**entry, "address_hex": f"0x{address:X}"},
               "loaded": st.original is not None}
        if st.original is not None:
            count = value_count(entry.get("size", ""))
            cur = st.effective_bytes()
            out["count"] = count
            out["values_current"] = read_values(cur, address, count)
            out["values_original"] = read_values(st.original, address, count)
            out["using_working_copy"] = WORKING_COPY.exists()
        return out

    def api_tune_state(self):
        st = self.state
        out = {"loaded": st.original is not None,
               "has_working_copy": WORKING_COPY.exists()}
        if st.original is not None and WORKING_COPY.exists():
            w = WORKING_COPY.read_bytes()
            diff = sum(1 for a, b in zip(w, st.original) if a != b)
            status, _, segments, _ = validate_bytes(w)
            out.update({"changed_positions": diff,
                        "checksum": {"status": status,
                                     "plain": _plain_status(status)},
                        "segments": segments})
        return out

    def api_tune_apply(self, body):
        st = self.state
        if st.original is None:
            return {"ok": False, "plain": "Open a controller file first."}
        try:
            address = int(str(body.get("address")), 0)
            index = int(body.get("index") or 0)
            value = int(str(body.get("value")), 0)
        except (TypeError, ValueError):
            return {"ok": False, "plain": "That position or value does not look right."}
        fix_safety = bool(body.get("fix_safety", True))
        offset = address + 2 * index
        with st.lock:
            base = st.effective_bytes()
            if not (0 <= value <= 0xFFFF) or offset < 0 or offset + 2 > len(base):
                return {"ok": False,
                        "plain": "That change falls outside the file. Nothing was changed."}
            b_status, _, b_segments, plugin = validate_bytes(base)
            cand = bytearray(base)
            old_value = int.from_bytes(cand[offset:offset + 2], "big")
            cand[offset:offset + 2] = value.to_bytes(2, "big")
            fixed = []
            fix_error = None
            if fix_safety:
                try:
                    if plugin is not None:
                        fixed = plugin.fixup(cand, offset, offset + 2)
                    else:
                        fixed = fixup_e98(cand, offset, offset + 2)
                except Exception as e:
                    fix_error = str(e)
            a_status, a_detail, a_segments, _ = validate_bytes(bytes(cand))
            result = {
                "ok": True, "address_hex": f"0x{address:X}", "index": index,
                "old_value": old_value, "new_value": value,
                "fix_safety": fix_safety, "fixed_areas": fixed,
                "before": {"status": b_status, "segments": b_segments},
                "after": {"status": a_status, "segments": a_segments},
            }
            if a_status != "VERIFIED":
                # ME7Sum rule — identical to the CLI refusing (exit 3):
                # the candidate is thrown away, the working copy is untouched.
                result.update({
                    "refused": True,
                    "plain": "CHANGE REFUSED AND THROWN AWAY. After this change "
                             "the safety numbers did not check out, so the changed "
                             "copy was deleted. Your working copy and your original "
                             "file are unchanged."})
                return result
            WORK_DIR.mkdir(parents=True, exist_ok=True)
            WORKING_COPY.write_bytes(bytes(cand))
            result.update({
                "refused": False,
                "plain": "Change saved to your working copy and the safety "
                         "numbers check out. Your original file was not touched."})
            if fix_error:
                result["plain"] += f" (Note: safety-number fix reported: {fix_error})"
            return result

    def api_transport_status(self):
        return {"transports": [
            {"id": "simulator", "name": "Practice device (simulator)",
             "state": "ready",
             "note": "Pretends to be a controller, using the file you opened. "
                     "Read-only practice — nothing real is connected."},
            {"id": "elm327", "name": "ELM327 plug (Bluetooth / WiFi) — EXPERIMENTAL, READ-ONLY",
             "state": "locked",
             "note": "Ask-only probe: it can read basic live readings (engine "
                     "speed, vehicle speed, temperatures). It cannot write "
                     "anything. Locked until the safety boxes are ticked."},
            {"id": "j2534", "name": "Workshop cable (J2534)",
             "state": "locked",
             "note": "Locked in this version. Real controller connections are "
                     "bench work and are not part of this app yet."},
            {"id": "rp1210", "name": "Truck adapter (RP1210 / J1939)",
             "state": "locked",
             "note": "Locked in this version."},
            {"id": "xcp", "name": "Engineering link (XCP)",
             "state": "locked",
             "note": "Locked in this version."},
        ]}

    def api_sim_demo(self):
        st = self.state
        if st.original is None:
            return {"ok": False, "plain": "Open a controller file first — the "
                                           "practice device reads from it."}
        try:
            guard = BenchGuard(bench_power_supply=True, spare_ecu=True,
                               operator_present=True)
            dev = open_device("simulated", image=st.original)
            sess = E98ReadSession(dev, guard)
            os_id = sess.identify()
            block = sess.read_range(0x40000, 0x100)
            ok = block == st.original[0x40000:0x40100]
        except Exception as e:
            return {"ok": False, "mode": "SIMULATOR",
                    "plain": f"The practice run could not finish: {e}"}
        return {"ok": ok, "mode": "SIMULATOR",
                "plain": "This was a SIMULATOR run — a pretend controller made "
                         "from your file. Nothing real was connected.",
                "controller_said": os_id,
                "readback_matches": ok,
                "steps": sess.log}


def _parse_multipart(body: bytes, content_type: str):
    m = re.search(r"boundary=(.+)$", content_type or "")
    if not m:
        return None, None
    boundary = m.group(1).strip().strip('"').encode()
    for part in body.split(b"--" + boundary):
        if b"\r\n\r\n" not in part:
            continue
        head, data = part.split(b"\r\n\r\n", 1)
        if b'name="file"' not in head:
            continue
        fn = re.search(rb'filename="([^"]*)"', head)
        if data.endswith(b"\r\n"):
            data = data[:-2]
        name = fn.group(1).decode("utf-8", "replace") if fn else "uploaded.bin"
        return name, data
    return None, None


def make_server(host="127.0.0.1", port=8770) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.app_state = AppState()
    return httpd


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="acs-console",
                                description="ACS Tuner Console — local web front end")
    p.add_argument("--host", default=os.environ.get("ACS_HOST", "127.0.0.1"))
    p.add_argument("--port", type=int,
                   default=int(os.environ.get("ACS_PORT", "8770")))
    p.add_argument("--open", action="store_true",
                   help="open the console in your browser once it is running")
    args = p.parse_args(argv)
    httpd = make_server(args.host, args.port)
    url = f"http://{args.host}:{args.port}/"
    print("ACS Tuner Console is running.")
    print(f"Open this address in your browser:  {url}")
    print("Leave this window open while you use it. Close it to stop.")
    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
