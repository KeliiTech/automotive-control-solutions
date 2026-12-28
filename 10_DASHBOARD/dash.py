#!/usr/bin/env python3
"""ACS OBD Dashboard v2 — Build 1 (Read Baseline), per ACS-PLAN.

One service, four layers kept separate (plan section 1):
  transport   : interchangeable bridge endpoint (config.json) — the
                dashboard talks to a TCP endpoint, never a device.
  protocol    : obdlib.ElmSession — J1979 + UDS 0x22 reads only,
                headers-on so every reply is attributed to its module.
  engine      : the poller + the Full Scan in this file.
  definitions : obdlib.PID_INFO (data table) + dtc-library.json +
                per-vehicle records under vehicles/<VIN>/.

READ-ONLY scope fence (Build 1): no Mode 04, no UDS 0x10/0x27, no
writes, no clears — there is no code path here that can emit them.

Logging rule (Justin): the session log records EVERYTHING the car
supports, always; the Options screen only chooses what the Live Data
tab displays. Display selection != logging selection.
"""
import datetime
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import obdlib
from obdlib import (ElmSession, decode_pid, parse_dtcs, parse_mode06,
                    parse_mode09, pid_meta, support_bits, module_name,
                    decode_vin, NRC_NAMES, bus_recent)

BASE = "/root/obd-dash"
SERVE = ("0.0.0.0", 8765)
CONFIG_PATH = "/root/acs-dash/config.json"
VEHICLES_DIR = os.path.join(BASE, "vehicles")
LIBRARY_PATH = os.path.join(BASE, "dtc-library.json")
QUEUE_DIR = os.path.join(BASE, "research-queue")

# --------------------------------------------------------------------------
# Bridge config (transport layer) — same contract as v1
# --------------------------------------------------------------------------
PRESETS = {
    "included": {"label": "Included bridge — Veepeak BLE (this tablet, port 35000)",
                 "host": "127.0.0.1", "port": 35000},
    "wifi": {"label": "Wi-Fi ELM327 adapter", "host": "", "port": 35000},
    "j2534": {"label": "Pass-thru \u2014 J2534 (via the Linux)",
              "host": "100.103.60.15", "port": 35001},
    "custom": {"label": "Custom bridge", "host": "", "port": 35000},
    "vxdiag": {"label": "VXDIAG NANO \u2014 USB bridge (this tablet, port 35002)",
               "host": "127.0.0.1", "port": 35002},
}
cfg_lock = threading.Lock()
cfg = {"preset": "included", "host": "127.0.0.1", "port": 35000,
       "label": PRESETS["included"]["label"]}
cfg_gen = 0


def load_config():
    global cfg
    try:
        with open(CONFIG_PATH) as f:
            saved = json.load(f)
        with cfg_lock:
            cfg = {"preset": saved.get("preset", "included"),
                   "host": str(saved.get("host", "127.0.0.1")),
                   "port": int(saved.get("port", 35000)),
                   "label": str(saved.get("label",
                                          PRESETS["included"]["label"]))}
    except Exception:
        pass


def save_config(new):
    global cfg, cfg_gen
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with cfg_lock:
        cfg = new
        cfg_gen += 1
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(new, f)
    os.replace(tmp, CONFIG_PATH)


def get_cfg():
    with cfg_lock:
        return dict(cfg), cfg_gen


# --------------------------------------------------------------------------
# DTC library (definitions layer — a data file, edited not coded)
# --------------------------------------------------------------------------
def load_library():
    try:
        with open(LIBRARY_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


LIBRARY = load_library()

# --------------------------------------------------------------------------
# Per-vehicle data layer: vehicles/<VIN>/{profile.json,scans,sessions,
# modules,research,prefs.json}. Nothing mixes between cars.
# --------------------------------------------------------------------------
def vehicle_dir(vin):
    return os.path.join(VEHICLES_DIR, vin)


def ensure_vehicle(vin):
    d = vehicle_dir(vin)
    for sub in ("scans", "sessions", "modules", "research"):
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    prof_path = os.path.join(d, "profile.json")
    now = datetime.datetime.now().isoformat(timespec="seconds")
    prof = {}
    if os.path.exists(prof_path):
        try:
            with open(prof_path) as f:
                prof = json.load(f)
        except Exception:
            prof = {}
    if not prof:
        prof = decode_vin(vin)
        prof["first_seen"] = now
    prof["vin"] = vin
    prof["last_seen"] = now
    with open(prof_path, "w") as f:
        json.dump(prof, f, indent=1)
    return prof


def update_profile(vin, **kw):
    d = vehicle_dir(vin)
    prof_path = os.path.join(d, "profile.json")
    prof = {}
    if os.path.exists(prof_path):
        try:
            with open(prof_path) as f:
                prof = json.load(f)
        except Exception:
            prof = {}
    prof.update(kw)
    prof["last_seen"] = datetime.datetime.now().isoformat(timespec="seconds")
    with open(prof_path, "w") as f:
        json.dump(prof, f, indent=1)
    return prof


def list_vehicles():
    out = []
    if os.path.isdir(VEHICLES_DIR):
        for name in sorted(os.listdir(VEHICLES_DIR)):
            d = os.path.join(VEHICLES_DIR, name)
            if not os.path.isdir(d) or name.startswith("_"):
                continue
            prof = {}
            try:
                with open(os.path.join(d, "profile.json")) as f:
                    prof = json.load(f)
            except Exception:
                pass
            def _count(sub):
                p = os.path.join(d, sub)
                return len(os.listdir(p)) if os.path.isdir(p) else 0
            out.append({"vin": name, "profile": prof,
                        "scans": _count("scans") // 2,
                        "sessions": _count("sessions"),
                        "research": _count("research")})
    return out


def car_history(vin):
    """One car's record across visits (Build 2): profile, history events
    (scans, codes seen, corrections, research conclusions) and its filed
    research entries - all read from the car's own folder."""
    vin = "".join(c for c in str(vin or "") if c.isalnum())
    out = {"vin": vin, "profile": {}, "events": [], "research": []}
    if not vin:
        return out
    d = vehicle_dir(vin)
    try:
        with open(os.path.join(d, "profile.json")) as f:
            out["profile"] = json.load(f)
    except Exception:
        pass
    try:
        with open(os.path.join(d, "history.json")) as f:
            out["events"] = json.load(f).get("events", [])
    except Exception:
        pass
    rdir = os.path.join(d, "research")
    try:
        for name in sorted(os.listdir(rdir)):
            if name.startswith("research-") and name.endswith(".json"):
                with open(os.path.join(rdir, name)) as f:
                    e = json.load(f)
                out["research"].append({
                    "file": name,
                    "code": e.get("code") or e.get("pid"),
                    "title": e.get("title") or e.get("name"),
                    "completed_ts": e.get("completed_ts"),
                    "notes": e.get("car_specific_notes", [])})
    except Exception:
        pass
    files = {}
    for sub in ("scans", "research", "sessions"):
        try:
            files[sub] = sorted(
                n for n in os.listdir(os.path.join(d, sub))
                if not n.startswith("."))
        except Exception:
            files[sub] = []
    out["files"] = files
    sync = {}
    for sub, names in files.items():
        for n in names:
            sync["%s/%s" % (sub, n)] = sync_state_for(vin, sub, n)
    out["sync"] = sync
    return out


# --------------------------------------------------------------------------
# Sync home (tablet -> the Linux, Tailscale). The manifest written by
# sync_home.py is the record of what is home; a file counts as sent
# only when its current size + hash still match the manifest entry.
# --------------------------------------------------------------------------
SYNC_MANIFEST = os.path.join(BASE, "sync-manifest.json")
_sync_cache = {"mtime": None, "data": {}}
_hash_cache = {}


def _sync_manifest():
    try:
        m = os.path.getmtime(SYNC_MANIFEST)
    except Exception:
        return {}
    if _sync_cache["mtime"] != m:
        try:
            with open(SYNC_MANIFEST) as f:
                _sync_cache["data"] = json.load(f)
        except Exception:
            _sync_cache["data"] = {}
        _sync_cache["mtime"] = m
    return _sync_cache["data"]


def _file_sha(path):
    st = os.stat(path)
    key = (st.st_size, st.st_mtime_ns)
    hit = _hash_cache.get(path)
    if hit and hit[0] == key:
        return hit[1]
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    digest = h.hexdigest()
    _hash_cache[path] = (key, digest)
    return digest


def sync_state_for(vin, sub, name):
    ent = _sync_manifest().get("%s/%s/%s" % (vin, sub, name))
    if not ent:
        return {"sent": False}
    p = os.path.join(vehicle_dir(vin), sub, name)
    try:
        if os.path.getsize(p) != ent.get("size") \
                or _file_sha(p) != ent.get("sha256"):
            return {"sent": False, "sent_ts": ent.get("sent_ts")}
    except Exception:
        return {"sent": False}
    return {"sent": True, "sent_ts": ent.get("sent_ts")}


def fire_sync():
    """Fire one detached sync pass (same pattern as the research
    worker). Failures are silent here — the pass logs itself, and
    the periodic pass retries whatever is queued."""
    try:
        _lf = open(os.path.join(BASE, "sync.log"), "a")
        subprocess.Popen([sys.executable,
                          os.path.join(BASE, "sync_home.py")],
                         stdout=_lf, stderr=_lf, start_new_session=True)
    except Exception:
        pass


def sync_loop():
    """Periodic catch-up while the service runs: a pass about a
    minute after start, then every ~5 minutes. Runs only while the
    dashboard service runs — not boot-persistent (the standing
    limit for the tablet's services)."""
    time.sleep(60)
    while True:
        try:
            subprocess.run([sys.executable,
                            os.path.join(BASE, "sync_home.py")],
                           timeout=1200)
        except Exception:
            pass
        time.sleep(300)


# --------------------------------------------------------------------------
# Session logging — everything the car supports, always. Files into the
# connected car's sessions/ folder; _pending until the VIN is read.
# --------------------------------------------------------------------------
class SessionLog:
    def __init__(self):
        self.lock = threading.Lock()
        self.count = 0
        self.vin = None
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.filename = "session-%s.jsonl" % stamp
        self.dir = os.path.join(VEHICLES_DIR, "_pending", "sessions")
        os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, self.filename)
        self.closed = False
        self.bytes = 0
        self.f = open(self.path, "a", buffering=1)

    def retarget(self, vin):
        """Move this session's file into the vehicle's folder."""
        with self.lock:
            if self.vin == vin:
                return
            self.vin = vin
            ensure_vehicle(vin)
            new_dir = os.path.join(vehicle_dir(vin), "sessions")
            new_path = os.path.join(new_dir, self.filename)
            try:
                self.f.close()
                os.replace(self.path, new_path)
                self.dir, self.path = new_dir, new_path
                self.f = open(self.path, "a", buffering=1)
            except Exception:
                try:
                    self.f = open(self.path, "a", buffering=1)
                except Exception:
                    pass

    MAX_ROWS = 200000
    MAX_BYTES = 100 * 1024 * 1024

    def write(self, rec):
        try:
            with self.lock:
                if self.closed:
                    return
                line = json.dumps(rec) + "\n"
                self.f.write(line)
                self.count += 1
                self.bytes += len(line)
                if self.count >= self.MAX_ROWS or self.bytes >= self.MAX_BYTES:
                    self.closed = True
                    self.f.write(json.dumps({
                        "ts": datetime.datetime.now()
                            .isoformat(timespec="seconds"),
                        "event": "session_capped",
                        "reason": "row/byte cap reached - log killed",
                        "rows": self.count}) + "\n")
                    self.f.close()
        except Exception:
            pass

    def close(self, reason):
        try:
            with self.lock:
                if self.closed:
                    return
                self.closed = True
                self.f.write(json.dumps({
                    "ts": datetime.datetime.now()
                        .isoformat(timespec="seconds"),
                    "event": "session_closed", "reason": reason,
                    "rows": self.count}) + "\n")
                self.f.close()
        except Exception:
            pass

    def info(self):
        return {"file": self.filename, "lines": self.count,
                "vin": self.vin}


LOG = SessionLog()

# --------------------------------------------------------------------------
# Shared live state
# --------------------------------------------------------------------------
DEFAULT_DISPLAY = ["rpm", "speed_kmh", "coolant_c", "throttle_pct",
                   "load_pct", "fuel_pct", "intake_c", "voltage",
                   "stft_b1", "ltft_b1", "stft_b2", "ltft_b2", "maf_gs",
                   "timing_adv", "fuel_pressure_kpa", "o2_b1s1_v",
                   "o2_b1s2_v", "o2_b1s3_v", "runtime_s", "module_voltage"]

state = {
    "status": "WAITING",
    "detail": "waiting for adapter",
    "vin": None,
    "values": {},          # key -> current value (primary module)
    "supported": {},       # pid hex -> meta (primary module)
    "modules": {},         # src int -> module record (light)
    "dtcs": {},            # src int -> {stored,pending,permanent}
    "display": list(DEFAULT_DISPLAY),
    "last_update": None,
    "connected_since": None,
}
lock = threading.Lock()
history = {}               # key -> deque[(epoch, value)]
HIST_MAX = 1500
scan_state = {"running": False, "step": "", "lines": [], "counts": {},
              "done": False, "file": None, "started": None, "stop": False}
scan_lock = threading.Lock()
clear_state = {"running": False, "done": False, "lines": [],
               "result": None, "module": None, "started": None}
clear_lock = threading.Lock()
elm_holder = {"dev": None}
# Set by the worker when it has finished its current poll cycle and is
# parked because a scan owns the session. The scan waits for this
# before its first request — a cycle in flight when a scan started is
# what killed the first scan runs (two drivers, one adapter).
poller_parked = threading.Event()


def hist_add(key, val):
    if val is None:
        return
    dq = history.get(key)
    if dq is None:
        dq = history[key] = deque(maxlen=HIST_MAX)
    now = time.time()
    if dq and now - dq[-1][0] < 0.5 and dq[-1][1] == val:
        return
    dq.append((now, val))


def set_state(**kw):
    with lock:
        state.update(kw)


def get_state():
    with lock:
        s = dict(state)
        s["values"] = dict(state["values"])
        s["supported"] = dict(state["supported"])
        s["modules"] = {("%03X" % k): v for k, v in state["modules"].items()}
        s["dtcs"] = {("%03X" % k): v for k, v in state["dtcs"].items()}
        s["display"] = list(state["display"])
    c, _ = get_cfg()
    s["bridge"] = c
    s["log"] = LOG.info()
    s["scan"] = {"running": scan_state["running"],
                  "done": scan_state["done"], "step": scan_state["step"]}
    s["library"] = {code: LIBRARY[code]
                    for grp in state["dtcs"].values()
                    for lst in grp.values() for code in lst
                    if code in LIBRARY}
    return s


def load_prefs(vin):
    p = os.path.join(vehicle_dir(vin), "prefs.json")
    try:
        with open(p) as f:
            prefs = json.load(f)
        if isinstance(prefs.get("display"), list) and prefs["display"]:
            set_state(display=prefs["display"])
    except Exception:
        pass


def save_prefs(vin, display):
    ensure_vehicle(vin)
    p = os.path.join(vehicle_dir(vin), "prefs.json")
    with open(p, "w") as f:
        json.dump({"display": display}, f)
    set_state(display=display)

# --------------------------------------------------------------------------
# Engine: discovery, identity, polling
# --------------------------------------------------------------------------
def phys_header(src):
    return "%03X" % (0x7E0 + (src - 0x7E8))


def discover_modules(dev):
    """Functional-addressed identification. Returns
    {src: {role, vin, cal_ids, cvns, ecu_name, support0}}."""
    modules = {}
    masks, _ = dev.j1979(0x01, "00", header="7DF",
                         label="Module discovery — Mode 01 support")
    for src, data in masks.items():
        modules.setdefault(src, {})["support0"] = support_bits(data, 0x00)
    for itype, field in ((0x02, "vin"), (0x04, "cal_ids"),
                         (0x06, "cvns"), (0x0A, "ecu_name")):
        res, _ = dev.j1979(0x09, "%02X" % itype, header="7DF",
                           label="Module discovery — Mode 09 %02X" % itype)
        for src, data in res.items():
            dec = parse_mode09(itype, data)
            if dec:
                modules.setdefault(src, {})[field] = (
                    dec.get(field) or dec)
    # Physical fill-in: some answers only come when a module is
    # addressed directly (on the Optima: both CVNs and the TCM's name
    # were missing from the functional pass, present physically).
    for src in list(modules):
        hdr = phys_header(src)
        for itype, field in ((0x02, "vin"), (0x04, "cal_ids"),
                             (0x06, "cvns"), (0x0A, "ecu_name")):
            if modules[src].get(field):
                continue
            res, _ = dev.j1979(0x09, "%02X" % itype, header=hdr,
                               label="Module ID (physical) — Mode 09 %02X"
                                     % itype)
            data = res.get(src)
            if data:
                dec = parse_mode09(itype, data)
                if dec:
                    modules[src][field] = dec.get(field) or dec
    # Direct knock: modules that never answer the functional
    # broadcast (manufacturer-protocol modules - on Ford/Mazda
    # HS-CAN: ABS/DSC, airbag, cluster, body, steering) are asked
    # at their own physical addresses in UDS. A refusal is an
    # answer: the module is alive and speaking.
    for resp in (0x768, 0x73F, 0x728, 0x72E, 0x738):
        if resp in modules:
            continue
        hdr = "%03X" % (resp - 8)
        hit = None
        try:
            res, _ = dev.request("3E00", header=hdr,
                                 label="Knock - TesterPresent %03X"
                                       % resp)
            hit = res.get(resp)
        except Exception:
            hit = None
        if hit is not None:
            modules.setdefault(resp, {})["knock"] = "tester present"
        else:
            try:
                ures, _ = dev.uds_read("F190", header=hdr,
                                       label="Knock - DID F190 %03X"
                                             % resp)
                if ures.get(resp) is not None:
                    modules.setdefault(resp, {})["knock"] = "uds F190"
            except Exception:
                pass
        if resp in modules:
            m = modules[resp]
            for did in ("F190", "F18C", "F187"):
                try:
                    ures, _ = dev.uds_read(
                        did, header=hdr,
                        label="Knock ID - %s %03X" % (did, resp))
                except Exception:
                    continue
                r = ures.get(resp)
                if r and r[0] == "pos":
                    txt = obdlib.ascii_clean(r[1])
                    m.setdefault("uds_ids", {})[did] = (
                        txt if txt and len(txt) >= 2 else r[1].hex())
    for src, m in modules.items():
        m["role"] = module_name(src)
    return modules


def walk_support(dev, src):
    """Full Mode 01 support walk for one module (physical)."""
    hdr = phys_header(src)
    supported = []
    base = 0x00
    while True:
        res, _ = dev.j1979(0x01, "%02X" % base, header=hdr,
                           label="%s support walk %02X"
                                 % (module_name(src), base))
        data = res.get(src)
        if not data or len(data) < 4:
            break
        pids = support_bits(data[:4], base)
        supported.extend(pids)
        nxt = base + 0x20
        if nxt not in pids or nxt > 0xC0:
            break
        base = nxt
    return sorted(set(supported))


def read_dtcs_all(dev):
    """Stored/pending/permanent DTCs per module (functional, attributed)."""
    out = {}
    for mode, kind in ((0x03, "stored"), (0x07, "pending"),
                       (0x0A, "permanent")):
        res, _ = dev.j1979(mode, None, header="7DF",
                           label="DTC read — Mode %02X" % mode)
        for src, data in res.items():
            out.setdefault(src, {})[kind] = parse_dtcs(data)
    return out


TIER_A = {0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0C, 0x0D, 0x0E,
          0x0F, 0x10, 0x11, 0x14, 0x15, 0x16, 0x17, 0x18, 0x19, 0x1A,
          0x1B, 0x1F, 0x2F, 0x42, 0x43, 0x44, 0x45}


VCX_GETINFO = bytes([0xBB, 0x80, 0x00, 0x8C, 0x00, 0x0C, 0xBB])


def vcx_parse(raw):
    frames = []
    cur = bytearray(); esc = False; started = False
    for b in raw:
        if b == 0xBB:
            if started and cur:
                frames.append(bytes(cur))
            cur = bytearray(); esc = False; started = True
            continue
        if not started:
            continue
        if esc:
            cur.append((~b) & 0xFF); esc = False
        elif b == 0xDD:
            esc = True
        else:
            cur.append(b)
    best = None
    for f in frames:
        if len(f) >= 2 and (sum(f[:-1]) & 0xFF) == f[-1]:
            if best is None or len(f) > len(best):
                best = f
    if best is None:
        return None
    txt = "".join(chr(c) if 32 <= c < 127 else " " for c in best)
    return " ".join(txt.split())


def vcx_link_loop(my_cfg, my_gen):
    import socket as _s
    while True:
        _, gen_now = get_cfg()
        if gen_now != my_gen:
            return
        try:
            s = _s.create_connection((my_cfg["host"], my_cfg["port"]),
                                     timeout=5)
            s.settimeout(0.4)
            end = time.time() + 1.0
            while time.time() < end:
                try:
                    s.recv(4096)
                except _s.timeout:
                    pass
            s.sendall(VCX_GETINFO)
            raw = b""
            end = time.time() + 3.0
            while time.time() < end:
                try:
                    d = s.recv(4096)
                    if d:
                        raw += d
                except _s.timeout:
                    pass
            s.close()
            info = vcx_parse(raw)
            if not info:
                raise ConnectionError("no framed reply")
            set_state(status="VCX LINK", vin=None, modules={}, dtcs={},
                      supported={}, values={},
                      detail="VXDIAG NANO answering via USB bridge - "
                             "identity: %s - car data pending the "
                             "session build" % info,
                      connected_since=time.time())
        except Exception as e:
            set_state(status="WAITING",
                      detail="VXDIAG NANO not answering (%s)"
                             % type(e).__name__)
        time.sleep(8)


def worker():
    global LOG
    while True:
        dev = None
        my_cfg, my_gen = get_cfg()
        try:
            if my_cfg.get("preset") == "vxdiag":
                set_state(status="WAITING",
                          detail="connecting to VXDIAG NANO over USB bridge")
                from vcx_adapter import VcxElmSession
                dev = VcxElmSession.connect(my_cfg["host"], my_cfg["port"],
                                            timeout=5.0)
            else:
                set_state(status="WAITING",
                          detail="connecting via %s (%s:%d)"
                                 % (my_cfg["label"], my_cfg["host"],
                                    my_cfg["port"]))
                dev = ElmSession.connect(my_cfg["host"], my_cfg["port"],
                                         timeout=10.0)
            elm_holder["dev"] = dev
            set_state(detail="adapter answered, identifying vehicle")
            modules = discover_modules(dev)
            if not modules:
                raise ConnectionError("no module answered")
            vin = None
            for src in sorted(modules):
                v = modules[src].get("vin")
                if isinstance(v, str) and len(v) >= 11:
                    vin = v
                    break
            supported = {}
            for src in modules:
                supported[src] = walk_support(dev, src)
            primary = 0x7E8 if 0x7E8 in modules else min(modules)
            sup_meta = {}
            for pid in supported.get(primary, []):
                meta = pid_meta(pid)
                meta = dict(meta, pid="%02X" % pid)
                sup_meta["%02X" % pid] = meta
            dtcs = read_dtcs_all(dev)
            if vin:
                LOG.retarget(vin)
                ensure_vehicle(vin)
                update_profile(
                    vin, modules=["%03X" % s for s in sorted(modules)])
                load_prefs(vin)
            light_modules = {}
            for src, m in modules.items():
                light_modules[src] = {
                    "role": m.get("role"), "vin": m.get("vin"),
                    "cal_ids": m.get("cal_ids"), "cvns": m.get("cvns"),
                    "ecu_name": m.get("ecu_name"),
                    "supported_count": len(supported.get(src, []))}
            set_state(vin=vin, modules=light_modules, dtcs=dtcs,
                      supported=sup_meta, status="CONNECTED",
                      detail="live", connected_since=time.time(),
                      unsupported=[])
            LOG.write({"ts": datetime.datetime.now()
                       .isoformat(timespec="seconds"),
                       "event": "identified", "vin": vin,
                       "modules": light_modules,
                       "bridge": my_cfg})
            nodata = {}
            skip = set()
            last_snap_status = None
            tier_b = [p for p in supported.get(primary, [])
                      if p not in TIER_A]
            b_idx = 0
            last_dtc = time.time()
            last_ok = time.time()
            while True:
                _, gen_now = get_cfg()
                if gen_now != my_gen:
                    raise ConnectionError("bridge config changed")
                if scan_state["running"] or clear_state["running"]:
                    poller_parked.set()
                    time.sleep(0.5)
                    continue
                poller_parked.clear()
                hdr = phys_header(primary)
                batch = [p for p in supported.get(primary, [])
                         if p in TIER_A and p not in skip]
                for _ in range(6):
                    if tier_b:
                        p = tier_b[b_idx % len(tier_b)]
                        b_idx += 1
                        if p not in skip and p not in batch:
                            batch.append(p)
                cycle_reads = 0
                for pid in batch:
                    meta = pid_meta(pid)
                    key = meta["key"]
                    try:
                        res, _ = dev.j1979(0x01, "%02X" % pid, header=hdr,
                                           label="Live — %s" % meta["name"])
                    except Exception:
                        raise ConnectionError("pid read failed")
                    data = res.get(primary)
                    val = None
                    if data:
                        val = decode_pid(pid, data).get("value")
                    if val is None:
                        nodata[key] = nodata.get(key, 0) + 1
                        if nodata[key] >= 2 and key not in skip:
                            skip.add(pid)
                            with lock:
                                state["unsupported"] = sorted(
                                    pid_meta(p)["key"] for p in skip)
                            LOG.write({
                                "ts": datetime.datetime.now()
                                    .isoformat(timespec="seconds"),
                                "event": "unsupported_pid",
                                "pid": "%02X" % pid, "key": key,
                                "bridge": my_cfg})
                        continue
                    nodata[key] = 0
                    cycle_reads += 1
                    with lock:
                        state["values"][key] = val
                        state["last_update"] = time.time()
                    hist_add(key, val)
                    last_ok = time.time()
                try:
                    vraw = dev.at("ATRV").strip().rstrip("Vv")
                    vv = float(vraw)
                    with lock:
                        state["values"]["voltage"] = vv
                    hist_add("voltage", vv)
                except Exception:
                    pass
                if time.time() - last_ok > 15:
                    set_state(status="NO DATA",
                              detail="adapter connected but not answering")
                elif state["status"] != "CONNECTED":
                    set_state(status="CONNECTED", detail="live")
                if time.time() - last_ok > 60:
                    LOG.close("no_data_60s - session cut by watchdog "
                              "(Justin's protocol, 2026-12-26)")
                    LOG = SessionLog()
                    raise ConnectionError("session cut: no data for 60s")
                if time.time() - last_dtc > 30:
                    try:
                        set_state(dtcs=read_dtcs_all(dev))
                    except Exception:
                        pass
                    last_dtc = time.time()
                snap = get_state()
                if cycle_reads > 0 or snap["status"] != last_snap_status:
                    last_snap_status = snap["status"]
                    LOG.write({
                        "ts": datetime.datetime.now()
                            .isoformat(timespec="seconds"),
                        "epoch": time.time(), "status": snap["status"],
                        "vin": snap["vin"], "bridge": snap["bridge"],
                        "dtcs": snap["dtcs"], "values": snap["values"],
                        "unsupported": snap.get("unsupported", [])})
        except Exception as e:
            set_state(status="WAITING",
                      detail="waiting for adapter (%s)" % type(e).__name__,
                      connected_since=None)
            elm_holder["dev"] = None
            if dev is not None:
                dev.close()
            time.sleep(30 if "session cut" in str(e) else
                       (8 if my_cfg.get("preset") == "vxdiag" else 3))



# --------------------------------------------------------------------------
# DTC clear (Justin's order, 2026-12-26) - the read side's other hand.
# Per-module, behind the same poller-park handshake as the scan, and
# every attempt is proven by an immediate re-read and filed to the
# vehicle's clears.jsonl. Nothing here runs without a tap in the page.
# --------------------------------------------------------------------------
def clear_line(txt):
    with clear_lock:
        clear_state["lines"].append(txt)
        del clear_state["lines"][:-200]


def read_uds_dtcs(dev, src):
    """UDS DTC read (19 02, all statuses) for one module - the same
    decode the scan uses. Returns (codes, refusal): codes is a list of
    {"code", "status"} or None when the module did not answer at all;
    refusal is "NRC xx" when the module actively refused."""
    hdr = phys_header(src)
    res, _ = dev.request("1902FF", header=hdr,
                         label="UDS DTCs (19 02) - %03X" % src)
    payload = res.get(src)
    if payload and payload[:2] == b"\x59\x02":
        codes = []
        body = payload[3:]
        for i in range(0, len(body) - 3, 4):
            a, b, c, st = body[i:i + 4]
            if a == 0 and b == 0 and c == 0:
                continue
            codes.append({"code": "%s-%02X" % (obdlib.fmt_dtc(a, b), c),
                          "status": "0x%02X" % st})
        return codes, None
    if payload and payload[:1] == b"\x7f":
        return None, ("NRC %02X" % payload[2] if len(payload) >= 3
                      else "refused")
    return None, None


def _uds_clear_once(dev, src, hdr, keepalive=False):
    """One UDS 0x14 attempt. Returns (ok, detail). A 0x78
    responsePending is ridden out in the request layer (up to
    30 s) before the payload is judged here, so a 7F 14 78 that
    survives the ride means the module was STILL busy after the
    full wait - never an instant verdict."""
    res, _ = dev.request("14FFFFFF", header=hdr,
                         label="Clear DTCs (UDS 14) - %03X" % src,
                         pending_timeout=30.0, keepalive=keepalive)
    payload = res.get(src)
    if payload and payload[:1] == b"\x54":
        return True, "module answered 0x54 - codes cleared"
    if payload and payload[:1] == b"\x7f" and len(payload) >= 3:
        if payload[2] == 0x78:
            return False, ("module still busy after the full wait "
                           "(NRC 78) - erase not confirmed")
        return False, "NRC %02X" % payload[2]
    if payload:
        return False, "unexpected reply %s" % payload[:4].hex()
    return False, "no answer"


def clear_module_dtcs(dev, src):
    """Clear one module's DTCs and prove it by re-reading them.
    Powertrain (7E8/7E9): J1979 Mode 04. Everything else: UDS 0x14,
    with an extended-session fallback when the module fences the
    service in the default session (NRC 11/7E/7F or silence)."""
    hdr = phys_header(src)
    role = module_name(src)
    result = {"module": "%03X" % src, "role": role, "method": None,
              "cleared": False, "detail": "", "steps": [],
              "reread": None, "reread_refusal": None}
    if src in (0x7E8, 0x7E9):
        result["method"] = "J1979 Mode 04"
        res, _ = dev.request("04", header=hdr,
                             label="Clear DTCs (Mode 04) - %s" % role)
        payload = res.get(src)
        if payload and payload[:1] == b"\x44":
            result["cleared"] = True
            result["detail"] = "module answered 0x44 - codes cleared"
        elif payload and payload[:1] == b"\x7f" and len(payload) >= 3:
            result["detail"] = "refused: NRC %02X" % payload[2]
        elif payload:
            result["detail"] = "unexpected reply %s" % payload[:4].hex()
        else:
            result["detail"] = "no answer to Mode 04"
        result["steps"].append("Mode 04 -> %s" % result["detail"])
        if result["cleared"]:
            grp = read_dtcs_all(dev).get(src, {})
            result["reread"] = [c for kind in
                                 ("stored", "pending", "permanent")
                                 for c in grp.get(kind, [])]
        return result
    result["method"] = "UDS 0x14 (ClearDiagnosticInformation)"
    ok, detail = _uds_clear_once(dev, src, hdr)
    result["steps"].append("UDS 14 (default session) -> %s" % detail)
    in_extended = False
    if not ok:
        if detail in ("NRC 11", "NRC 7E", "NRC 7F", "no answer"):
            clear_line("%s fenced the clear (%s) - opening an extended "
                       "session and retrying" % (role, detail))
            res, _ = dev.request("1003", header=hdr,
                                 label="Extended session (10 03) - %s"
                                       % role)
            payload = res.get(src)
            if payload and payload[:2] == b"\x50\x03":
                in_extended = True
                result["steps"].append("10 03 -> extended session open")
                ok, detail = _uds_clear_once(dev, src, hdr,
                                             keepalive=True)
                result["steps"].append(
                    "UDS 14 (extended session) -> %s" % detail)
            else:
                d2 = ("NRC %02X" % payload[2]
                      if payload and payload[:1] == b"\x7f"
                      and len(payload) >= 3 else "no answer")
                result["steps"].append("10 03 -> %s" % d2)
    result["cleared"] = ok
    result["detail"] = detail
    if ok:
        codes, refusal = read_uds_dtcs(dev, src)
        result["reread"] = codes
        result["reread_refusal"] = refusal
    if in_extended:
        try:
            dev.request("1001", header=hdr,
                        label="Default session (10 01) - %s" % role)
            result["steps"].append("10 01 -> back to default session")
        except Exception:
            result["steps"].append("10 01 -> return to default failed")
    return result


def run_clear(src):
    dev = elm_holder["dev"]
    with clear_lock:
        clear_state.update(running=True, done=False, lines=[],
                           result=None, module="%03X" % src,
                           started=datetime.datetime.now()
                           .isoformat(timespec="seconds"))
    role = module_name(src)
    vin = state["vin"]
    try:
        if dev is None:
            clear_line("Clear aborted: no adapter session.")
            return
        clear_line("Waiting for the live poller to park...")
        if not poller_parked.wait(timeout=20):
            clear_line("Clear aborted: poller did not park - the live "
                       "dashboard keeps the session.")
            return
        clear_line("Poller parked - the session is the clear's alone.")
        clear_line("Clearing %s (%03X)..." % (role, src))
        result = clear_module_dtcs(dev, src)
        for st in result["steps"]:
            clear_line("  " + st)
        if result["cleared"]:
            rr = result["reread"]
            if rr:
                clear_line("Re-read: %d code(s) still present: %s"
                           % (len(rr), ", ".join(
                               c["code"] if isinstance(c, dict) else c
                               for c in rr)))
            elif result.get("reread_refusal"):
                clear_line("Re-read refused (%s) - the clear was "
                           "accepted; run Scan Vehicle to see the "
                           "module fresh." % result["reread_refusal"])
            else:
                clear_line("Re-read: module is clean - no codes remain.")
        else:
            clear_line("Clear NOT done: %s" % result["detail"])
        with clear_lock:
            clear_state["result"] = result
        if vin:
            rec = {"ts": clear_state["started"], "vin": vin,
                   "module": result["module"], "role": role,
                   "method": result["method"],
                   "cleared": result["cleared"],
                   "detail": result["detail"], "steps": result["steps"],
                   "reread": result["reread"],
                   "reread_refusal": result["reread_refusal"]}
            try:
                ensure_vehicle(vin)
                with open(os.path.join(vehicle_dir(vin), "clears.jsonl"),
                          "a") as f:
                    f.write(json.dumps(rec) + "\n")
            except Exception:
                pass
            try:
                LOG.write({"ts": datetime.datetime.now()
                           .isoformat(timespec="seconds"),
                           "event": "dtc_clear", "vin": vin,
                           "module": result["module"], "role": role,
                           "method": result["method"],
                           "cleared": result["cleared"],
                           "detail": result["detail"],
                           "reread": result["reread"]})
            except Exception:
                pass
    except Exception as e:
        clear_line("Clear failed partway: %s: %s"
                   % (type(e).__name__, e))
    finally:
        with clear_lock:
            clear_state["running"] = False
            clear_state["done"] = True


# --------------------------------------------------------------------------
# Full Scan (Build 1 core) — read-only: Modes 01/02/03/06/07/09/0A + UDS 0x22
# --------------------------------------------------------------------------
DID_NAMES = {0xF180: "Boot software ID", 0xF187: "OEM part number",
             0xF189: "ECU software version", 0xF18A: "System supplier ID",
             0xF18B: "ECU production date", 0xF18C: "ECU serial number",
             0xF190: "VIN", 0xF191: "ECU hardware number",
             0xF197: "System name", 0xF19E: "Exhaust regulation",
             0xF1A0: "Software fingerprint", 0xF1AA: "System supplier ECU HW"}


def scan_line(txt):
    with scan_lock:
        scan_state["lines"].append(txt)
        del scan_state["lines"][:-400]


def run_scan():
    dev = elm_holder["dev"]
    with scan_lock:
        scan_state.update(running=True, done=False, lines=[], counts={},
                          file=None, stop=False,
                          started=datetime.datetime.now()
                          .isoformat(timespec="seconds"))
    counts = {"modules": 0, "pids_read": 0, "pids_decoded": 0,
              "pids_raw_only": 0, "dids_answered": 0, "dids_refused": 0,
              "dtcs_total": 0}
    try:
        if dev is None:
            scan_line("Scan aborted: no adapter session.")
            return
        scan_line("Waiting for the live poller to park…")
        if not poller_parked.wait(timeout=20):
            scan_line("Scan aborted: poller did not park — session "
                      "stays with the live dashboard.")
            return
        scan_line("Poller parked — the session is the scan's alone.")
        vin0 = state["vin"]
        scan_line("Full scan started — %s" % (vin0 or "vehicle unknown"))
        scan_line("Step 1: module discovery (functional addressing)")
        modules = discover_modules(dev)
        counts["modules"] = len(modules)
        for src in sorted(modules):
            m = modules[src]
            scan_line("  %s (%03X): CAL %s · CVN %s · %s"
                      % (m.get("role"), src, m.get("cal_ids"),
                         m.get("cvns"), m.get("ecu_name")))
        vin = vin0
        if not vin:
            for src in sorted(modules):
                v = modules[src].get("vin")
                if isinstance(v, str) and len(v) >= 11:
                    vin = v
                    break
        if not vin:
            scan_line("Scan aborted: no VIN read — cannot file per vehicle.")
            return
        ensure_vehicle(vin)
        record = {"vin": vin, "ts": scan_state["started"],
                  "bridge": get_cfg()[0], "modules": {}}
        try:
            dtcs_all = read_dtcs_all(dev)
        except Exception as e:
            scan_line("  DTC read failed (%s) — continuing" % e)
            dtcs_all = {}
        for src in sorted(modules):
            if scan_state.get("stop"):
                scan_line("Stop requested - remaining modules skipped.")
                break
            name = module_name(src)
            hdr = phys_header(src)
            mrec = {"role": name, "identity": modules[src],
                    "dtcs": dtcs_all.get(src, {}),
                    "pids": {}, "mode09": {}, "freeze_frame": {},
                    "mode06": {}, "dids": {}, "did_refusals": {}}
            if modules[src].get("knock"):
                try:
                    ures, _ = dev.request(
                        "1902FF", header=hdr,
                        label="Scan - %s UDS DTCs (19 02)" % name)
                    payload = ures.get(src)
                    if payload and payload[:2] == b"\x59\x02":
                        codes = []
                        body = payload[3:]
                        for i in range(0, len(body) - 3, 4):
                            a, b, c, st = body[i:i + 4]
                            if a == 0 and b == 0 and c == 0:
                                continue
                            codes.append({"code": "%s-%02X"
                                                  % (obdlib.fmt_dtc(a, b), c),
                                          "status": "0x%02X" % st})
                        mrec["dtcs"]["uds"] = codes
                        scan_line("  %s UDS DTCs: %s"
                                  % (name, codes or "none"))
                    elif payload and payload[:1] == b"\x7f":
                        mrec["dtcs"]["uds_refused"] = (
                            "NRC %02X" % payload[2]
                            if len(payload) >= 3 else "refused")
                        scan_line("  %s UDS DTC read refused: %s"
                                  % (name, mrec["dtcs"]["uds_refused"]))
                    else:
                        scan_line("  %s UDS DTC read: no answer"
                                  % name)
                except Exception as e:
                    scan_line("  %s UDS DTC read failed (%s)"
                              % (name, type(e).__name__))
            n_dtc = sum(len(v) for v in mrec["dtcs"].values()
                        if isinstance(v, list))
            counts["dtcs_total"] += n_dtc
            scan_line("Step 2: %s — DTCs: %s"
                      % (name, mrec["dtcs"] or "none"))
            scan_line("Step 3: %s — Mode 01 support walk + read all" % name)
            try:
                sup = walk_support(dev, src)
            except Exception as e:
                scan_line("  %s support walk failed (%s) — continuing "
                          "with none" % (name, type(e).__name__))
                sup = []
            mrec["supported"] = ["%02X" % p for p in sup]
            for pid in sup:
                if scan_state.get("stop"):
                    scan_line("  %s: PID walk stopped by owner" % name)
                    break
                res, _ = dev.j1979(0x01, "%02X" % pid, header=hdr,
                                   label="Scan — %s PID %02X" % (name, pid))
                data = res.get(src)
                if data is None:
                    continue
                dec = decode_pid(pid, data)
                meta = pid_meta(pid)
                decoded = any(v is not None for v in dec.values())
                mrec["pids"]["%02X" % pid] = {
                    "key": meta["key"], "name": meta["name"],
                    "unit": meta["unit"], "category": meta["category"],
                    "raw": bytes(data).hex(), "decoded": dec}
                counts["pids_read"] += 1
                if decoded:
                    counts["pids_decoded"] += 1
                else:
                    counts["pids_raw_only"] += 1
                time.sleep(0.02)
            scan_line("  %s: %d PIDs read" % (name, len(mrec["pids"])))
            scan_line("Step 4: %s — Mode 09 identification" % name)
            supres, _ = dev.j1979(0x09, "00", header=hdr,
                                  label="Scan — %s Mode 09 support" % name)
            mask = supres.get(src, b"")
            itypes = support_bits(mask[:4], 0x00) if len(mask) >= 4 else []
            for it in itypes:
                if it == 0x00:
                    continue
                res, _ = dev.j1979(0x09, "%02X" % it, header=hdr,
                                   label="Scan — %s Mode 09 %02X"
                                         % (name, it))
                data = res.get(src)
                if data is None:
                    continue
                mrec["mode09"]["%02X" % it] = {
                    "raw": bytes(data).hex(),
                    "decoded": parse_mode09(it, data)}
            scan_line("  %s: Mode 09 types %s"
                      % (name, sorted(mrec["mode09"])))
            scan_line("Step 5: %s — freeze frame" % name)
            ff = {}
            fres, _ = dev.j1979(0x02, "00", header=hdr,
                                label="Scan — %s freeze-frame support" % name)
            fmask = fres.get(src, b"")
            if fmask:
                dres, _ = dev.j1979(0x02, "02", header=hdr,
                                    label="Scan — %s freeze-frame DTC"
                                          % name)
                ddata = dres.get(src, b"")
                ff["dtc"] = (parse_dtcs(ddata[:2]) or [None])[0] \
                    if ddata else None
                ff["values"] = {}
                for pid in support_bits(fmask[:4], 0x00):
                    if pid in (0x00, 0x02):
                        continue
                    res, _ = dev.j1979(0x02, "%02X00" % pid, header=hdr,
                                       label="Scan — %s FF PID %02X"
                                             % (name, pid))
                    data = res.get(src)
                    if data:
                        ff["values"]["%02X" % pid] = {
                            "raw": bytes(data).hex(),
                            "decoded": decode_pid(pid, data)}
                scan_line("  %s: freeze frame DTC %s, %d values"
                          % (name, ff.get("dtc"), len(ff["values"])))
            else:
                scan_line("  %s: no freeze frame stored" % name)
            mrec["freeze_frame"] = ff
            scan_line("Step 6: %s — Mode 06 monitor results" % name)
            mres, mraw = dev.j1979(0x06, None, header=hdr,
                                   label="Scan — %s Mode 06" % name)
            mdata = mres.get(src)
            if mdata:
                recs = parse_mode06(mdata)
                mrec["mode06"] = {"records": recs,
                                  "raw": bytes(mdata).hex()}
                scan_line("  %s: %d monitor records" % (name, len(recs)))
            else:
                scan_line("  %s: Mode 06 no data" % name)
            record["modules"]["%03X" % src] = mrec
        if scan_state.get("stop"):
            scan_line("Stop requested - identification sweep will exit "
                      "at the first module boundary.")
        scan_line("Step 7: UDS identification sweep (F100–F1FF, read-only)")
        try:
            dev.at("ATSP6")
            for src in sorted(modules):
                if scan_state.get("stop"):
                    scan_line("  sweep stopped by owner")
                    break
                name = module_name(src)
                hdr = phys_header(src)
                mrec = record["modules"]["%03X" % src]
                answered, refused = {}, {}
                dead = 0
                for did in range(0xF100, 0xF200):
                    if scan_state.get("stop"):
                        scan_line("  %s sweep stopped by owner" % name)
                        break
                    try:
                        res, _ = dev.uds_read("%04X" % did, header=hdr,
                                              label="Scan — %s DID %04X"
                                                    % (name, did))
                    except Exception as e:
                        # A stalled transfer is data too: record it,
                        # re-initialise the adapter, and keep sweeping.
                        refused["error_" + type(e).__name__] = \
                            refused.get("error_" + type(e).__name__, 0) + 1
                        scan_line("  %s DID %04X: %s — recovering session"
                                  % (name, did, type(e).__name__))
                        try:
                            if hasattr(dev, "recover"):
                                dev.recover()
                            else:
                                dev.at("ATZ", wait=2.0)
                                dev.at("ATE0"); dev.at("ATL0")
                                dev.at("ATH1"); dev.at("ATSP6")
                                dev.header = None
                                dev.set_header(hdr)
                        except Exception:
                            scan_line("  session recovery failed — "
                                      "sweep stopped for %s" % name)
                            break
                        continue
                    time.sleep(0.03)
                    r = res.get(src)
                    if r is None:
                        refused["no_answer"] = refused.get("no_answer", 0) + 1
                        dead += 1
                        if dead >= 48:
                            scan_line("  %s: 48 DIDs of pure silence "
                                      "in a row - session is dead, "
                                      "sweep stopped" % name)
                            break
                        continue
                    dead = 0
                    if r[0] == "pos":
                        payload = r[1]
                        entry = {"raw": payload.hex()}
                        txt = obdlib.ascii_clean(payload)
                        if txt and len(txt) >= 2:
                            entry["ascii"] = txt
                        if did in DID_NAMES:
                            entry["name"] = DID_NAMES[did]
                        answered["%04X" % did] = entry
                        counts["dids_answered"] += 1
                    elif r[0] == "neg":
                        nm = NRC_NAMES.get(r[1], "NRC %02X" % r[1])
                        refused[nm] = refused.get(nm, 0) + 1
                        counts["dids_refused"] += 1
                    if did % 64 == 0:
                        scan_line("  %s sweep: %04X… (%d answered so far)"
                                  % (name, did, len(answered)))
                mrec["dids"] = answered
                mrec["did_refusals"] = refused
                scan_line("  %s: %d DIDs answered, refusals %s"
                          % (name, len(answered), refused))
        finally:
            try:
                dev.at("ATSP0")
                dev.header = None
            except Exception:
                pass
        # file the record per vehicle
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        vdir = vehicle_dir(vin)
        jname = "scan-%s.json" % stamp
        with open(os.path.join(vdir, "scans", jname), "w") as f:
            json.dump(record, f, indent=1)
        for src_hex, mrec in record["modules"].items():
            with open(os.path.join(vdir, "modules", src_hex + ".json"),
                      "w") as f:
                json.dump(mrec, f, indent=1)
        update_profile(vin, modules=sorted(record["modules"]),
                       last_scan=jname)
        tname = "scan-%s.txt" % stamp
        with open(os.path.join(vdir, "scans", tname), "w") as f:
            f.write("\n".join(scan_state["lines"]) + "\n")
        with scan_lock:
            scan_state["counts"] = counts
            scan_state["file"] = jname
        if scan_state.get("stop"):
            scan_line("Scan stopped by owner - the record saved below "
                      "is partial.")
        scan_line("Scan complete — %s" % json.dumps(counts))
        scan_line("Saved: vehicles/%s/scans/%s (+ .txt twin)" % (vin, jname))
        # Sync pipeline: a completed scan goes home on its own.
        fire_sync()
        # refresh live module/dtc state from the scan
        light = {}
        for src in modules:
            light[src] = {"role": module_name(src),
                          "vin": modules[src].get("vin"),
                          "cal_ids": modules[src].get("cal_ids"),
                          "cvns": modules[src].get("cvns"),
                          "ecu_name": modules[src].get("ecu_name"),
                          "supported_count":
                              len(record["modules"]["%03X" % src]
                                  .get("supported", []))}
        set_state(modules=light, dtcs=dtcs_all)
    except Exception as e:
        scan_line("Scan failed partway: %s: %s" % (type(e).__name__, e))
    finally:
        with scan_lock:
            scan_state["running"] = False
            scan_state["done"] = True
            scan_state["step"] = "done"

# --------------------------------------------------------------------------
# HTTP layer
# --------------------------------------------------------------------------
PAGE_PATH = os.path.join(BASE, "page.html")


ACQUISITION_STATUS = "/root/acs-src/var/acquisition-status.json"


def acquisition_status():
    """Project only public fields from the runner's bounded local snapshot."""
    try:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open(ACQUISITION_STATUS, flags), 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError
            raw = stream.read(8193)
        if len(raw) > 8192:
            raise ValueError
        data = json.loads(raw.decode('utf-8'))
        if not isinstance(data, dict):
            raise ValueError
        stamp = data['updated_at']
        if not re.fullmatch(r'[0-9-]+T[0-9:.]+(?:Z|[+]00:00)', stamp):
            raise ValueError
        updated = datetime.datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        age = (datetime.datetime.now(datetime.timezone.utc) - updated).total_seconds()
        if not 0 <= age < 60:
            return {'status': 'stale', 'error': 'No current acquisition update'}
        result = {'updated_at': stamp}
        for key in ('run_id', 'mode', 'status'):
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', data[key]):
                raise ValueError
            result[key] = data[key]
        for key in ('accepted_bytes', 'expected_bytes'):
            n = data[key]
            if type(n) is not int or not 0 <= n < 2**53:
                raise ValueError
            result[key] = n
        accepted, expected = result['accepted_bytes'], result['expected_bytes']
        if accepted > expected:
            raise ValueError
        error = data.get('error') or ''
        result['error'] = re.sub(r'[^A-Za-z0-9 .,():_-]', '?', error[:240])
        result['sha256'] = None
        if result['status'] == 'simulated' and result['mode'] != 'simulate':
            raise ValueError
        if result['status'].lower() in ('verified', 'complete', 'completed', 'success', 'succeeded', 'simulated'):
            digest = data['sha256']
            if error or not expected or accepted != expected or not re.fullmatch('[a-fA-F0-9]{64}', digest):
                raise ValueError
            result['sha256'] = digest.lower()
        return result
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return {'status': 'unavailable', 'error': 'No valid acquisition summary'}


def _downsample(series, maxpts=240):
    if len(series) <= maxpts:
        return [[round(t, 1), v] for t, v in series]
    step = len(series) / maxpts
    return [[round(series[int(i * step)][0], 1), series[int(i * step)][1]]
            for i in range(maxpts)]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/firmware/status":
            self._json(acquisition_status())
        elif path == "/api/data":
            self._json(get_state())
        elif path == "/api/scan":
            with scan_lock:
                self._json(dict(scan_state))
        elif path == "/api/clear":
            with clear_lock:
                self._json(dict(clear_state))
        elif path == "/api/lastscan":
            vin = state["vin"]
            scan = None
            if vin:
                sdir = os.path.join(vehicle_dir(vin), "scans")
                try:
                    names = sorted(n for n in os.listdir(sdir)
                                   if n.endswith(".json"))
                    if names:
                        with open(os.path.join(sdir, names[-1])) as f:
                            scan = json.load(f)
                except Exception:
                    scan = None
            self._json({"scan": scan})
        elif path == "/api/bus":
            self._json({"entries": bus_recent(150)})
        elif path == "/api/history":
            keys = []
            if "?" in self.path:
                for part in self.path.split("?", 1)[1].split("&"):
                    if part.startswith("keys="):
                        keys = [k for k in part[5:].split(",") if k]
            out = {}
            for k in keys:
                if k in history:
                    out[k] = _downsample(list(history[k]))
            self._json(out)
        elif path == "/api/vehicles":
            self._json({"vehicles": list_vehicles(),
                        "current": state["vin"]})
        elif path == "/api/car-history":
            vin = state["vin"]
            if "?" in self.path:
                for part in self.path.split("?", 1)[1].split("&"):
                    if part.startswith("vin=") and len(part) > 4:
                        vin = part[4:]
            self._json(car_history(vin))
        elif path == "/api/file":
            self._send_vehicle_file()
        elif path == "/api/log":
            self._send_log()
        elif path == "/":
            try:
                with open(PAGE_PATH, "rb") as f:
                    body = f.read()
                self._send(200, "text/html; charset=utf-8", body)
            except Exception:
                self._send(500, "text/plain", b"page.html missing")
        else:
            self.send_response(404)
            self.end_headers()

    def _send_log(self):
        try:
            with open(LOG.path, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition",
                             'attachment; filename="%s"' % LOG.filename)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception:
            self.send_response(404)
            self.end_headers()

    def _send_vehicle_file(self):
        # Read-only access to one vehicle's saved artifacts (scans,
        # research, session logs). The resolved path is locked inside
        # vehicles/<VIN>/ - anything escaping it is refused.
        import urllib.parse
        vin = ""
        rel = ""
        if "?" in self.path:
            for part in self.path.split("?", 1)[1].split("&"):
                if part.startswith("vin="):
                    vin = urllib.parse.unquote(part[4:])
                elif part.startswith("path="):
                    rel = urllib.parse.unquote(part[5:])
        if not vin or not rel or "/" in vin or "\\" in vin or ".." in vin:
            self.send_response(400)
            self.end_headers()
            return
        base = os.path.realpath(os.path.join(VEHICLES_DIR, vin))
        target = os.path.realpath(os.path.join(base, rel))
        if target != base and not target.startswith(base + os.sep):
            self.send_response(403)
            self.end_headers()
            return
        if not os.path.isfile(target):
            self.send_response(404)
            self.end_headers()
            return
        with open(target, "rb") as f:
            body = f.read()
        ext = os.path.splitext(target)[1].lower()
        ctype = {".json": "application/json",
                 ".txt": "text/plain; charset=utf-8",
                 ".md": "text/plain; charset=utf-8",
                 ".jsonl": "text/plain; charset=utf-8"}.get(
                     ext, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Disposition",
                         'attachment; filename="%s"'
                         % os.path.basename(target))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            n = int(self.headers.get("Content-Length", 0))
            req = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            req = {}
        if path == "/api/config":
            self._post_config(req)
        elif path == "/api/prefs":
            vin = state["vin"]
            disp = req.get("display")
            if not vin:
                self._json({"ok": False, "error": "no vehicle connected"},
                           400)
            elif not isinstance(disp, list) or not disp:
                self._json({"ok": False, "error": "display list empty"}, 400)
            else:
                save_prefs(vin, [str(k) for k in disp])
                self._json({"ok": True, "display": state["display"]})
        elif path == "/api/scan/start":
            if scan_state["running"]:
                self._json({"ok": False, "error": "scan already running"})
            elif elm_holder["dev"] is None:
                self._json({"ok": False, "error": "no adapter session"},
                           400)
            else:
                threading.Thread(target=run_scan, daemon=True).start()
                self._json({"ok": True})
        elif path == "/api/scan/stop":
            if not scan_state["running"]:
                self._json({"ok": False, "error": "no scan running"})
            else:
                with scan_lock:
                    scan_state["stop"] = True
                scan_line("Stop requested from the page - finishing "
                          "the current read, then saving.")
                self._json({"ok": True})
        elif path == "/api/clear":
            self._post_clear(req)
        elif path == "/api/research":
            self._post_research(req)
        else:
            self.send_response(404)
            self.end_headers()

    def _post_clear(self, req):
        if get_cfg()[0].get("preset") == "vxdiag":
            self._json({"ok": False,
                        "error": "DTC clearing is disabled on the "
                                 "read-only VCX session"}, 400)
            return
        raw = str(req.get("module", "")).strip()
        try:
            src = int(raw, 16)
        except Exception:
            self._json({"ok": False,
                        "error": "module must be a hex address like 768"},
                       400)
            return
        if src not in (state.get("modules") or {}):
            self._json({"ok": False,
                        "error": "module %s is not part of the connected "
                                  "vehicle" % raw}, 400)
            return
        if scan_state["running"]:
            self._json({"ok": False, "error": "a scan is running"})
            return
        if clear_state["running"]:
            self._json({"ok": False,
                        "error": "a clear is already running"})
            return
        if elm_holder["dev"] is None:
            self._json({"ok": False, "error": "no adapter session"}, 400)
            return
        threading.Thread(target=run_clear, args=(src,),
                         daemon=True).start()
        self._json({"ok": True})

    def _post_config(self, req):
        try:
            preset = str(req.get("preset", "included"))
            if preset not in PRESETS:
                preset = "custom"
            host = str(req.get("host", "")).strip()
            port = int(req.get("port", 35000))
            if not host:
                raise ValueError("host is empty")
            if not (1 <= port <= 65535):
                raise ValueError("port out of range")
            new = {"preset": preset, "host": host, "port": port,
                   "label": PRESETS[preset]["label"]}
            save_config(new)
            set_state(status="WAITING",
                      detail="bridge changed, reconnecting")
            self._json({"ok": True, "bridge": new})
        except Exception as e:
            self._json({"ok": False, "error": str(e)}, 400)

    def _post_research(self, req):
        import urllib.parse
        code = str(req.get("code", "")).strip().upper()
        vin = state["vin"]
        if not code or not vin:
            self._json({"ok": False,
                        "error": "need a code and a connected vehicle"}, 400)
            return
        ensure_vehicle(vin)
        prof = {}
        try:
            with open(os.path.join(vehicle_dir(vin), "profile.json")) as f:
                prof = json.load(f)
        except Exception:
            pass
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        ticket = {"code": code, "vin": vin, "ts": stamp,
                  "vehicle": prof, "status": "queued",
                  "library_entry": LIBRARY.get(code),
                  "context_dtcs": state["dtcs"]}
        name = "ticket-%s-%s.json" % (code, stamp)
        for d in (os.path.join(vehicle_dir(vin), "research"), QUEUE_DIR):
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, name), "w") as f:
                json.dump(ticket, f, indent=1)
        # Build 2: filing a ticket fires a worker pass (detached) - the
        # queue is worked by the pipeline, never relayed by hand.
        try:
            _lf = open(os.path.join(QUEUE_DIR, "worker.log"), "a")
            subprocess.Popen([sys.executable,
                              os.path.join(BASE, "research_worker.py")],
                             stdout=_lf, stderr=_lf, start_new_session=True)
        except Exception:
            pass
        car = " ".join(str(prof.get(k, "")) for k in
                       ("year", "make", "model")).strip()
        q = urllib.parse.quote("%s %s fault code" % (code, car))
        self._json({"ok": True, "ticket": name,
                    "search_url": "https://www.google.com/search?q=" + q})

    def _json(self, obj, code=200):
        self._send(code, "application/json",
                   json.dumps(obj).encode())

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    load_config()
    LOG.write({"ts": datetime.datetime.now().isoformat(timespec="seconds"),
               "event": "session_start", "log_file": LOG.filename})
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=sync_loop, daemon=True).start()
    ThreadingHTTPServer(SERVE, Handler).serve_forever()
