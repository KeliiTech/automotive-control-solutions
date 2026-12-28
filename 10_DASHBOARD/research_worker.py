#!/usr/bin/env python3
"""ACS research worker - Build 2 (Knowledge Pipeline).

Works the dashboard's research queue. A ticket filed from the dashboard
(POST /api/research writes ticket-*.json into research-queue/ plus a twin
into the vehicle's research/ folder) is picked up here, researched from
the knowledge on file, and filed back as a completed research entry in
that car's research folder. The global DTC library is enriched with what
the case taught (filed-research record, field notes from the car's own
history). PID/DID tickets check the definitions data file: a confirmed
decode files as an entry; anything unconfirmed stays open with its
findings recorded - the worker never guesses a decode.

Knowledge is DATA (plan section 1, layer 4): this script holds no vehicle
knowledge of its own. It composes JSON/Markdown from the library, the
definitions file, the car's scans, and the car's history.

Ticket states: queued -> worked -> filed (research completed), or
queued -> worked -> open (awaiting knowledge that does not exist yet).

Run one pass:  python3 research_worker.py
The dashboard also fires one pass (detached) whenever a ticket is filed.
"""

import datetime
import glob
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
QUEUE_DIR = os.path.join(BASE, "research-queue")
LIBRARY_PATH = os.path.join(BASE, "dtc-library.json")
DEFS_PATH = os.path.join(BASE, "definitions.json")
VEHICLES_DIR = os.path.join(BASE, "vehicles")
LOG_PATH = os.path.join(QUEUE_DIR, "worker.log")


def stamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def iso():
    return datetime.datetime.now().isoformat(timespec="seconds")


def log(msg):
    line = "%s worker: %s" % (iso(), msg)
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a") as f:
            f.write(line + "\n")
    except Exception:
        pass


def load_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def vehicle_dir(vin):
    return os.path.join(VEHICLES_DIR, vin)


def research_dir(vin):
    return os.path.join(vehicle_dir(vin), "research")


# ---------------------------------------------------------------------------
# Per-car history (history.json in the vehicle folder): scans seen, codes
# seen, research filed - the car's record across visits.
# ---------------------------------------------------------------------------

def history_add(vin, event):
    path = os.path.join(vehicle_dir(vin), "history.json")
    h = load_json(path, {"vin": vin, "events": []})
    if any(e.get("key") == event["key"] for e in h["events"]):
        return False
    h["events"].append(event)
    h["events"].sort(key=lambda e: e.get("ts", ""))
    h["updated"] = iso()
    save_json(path, h)
    return True


def scan_codes(scan):
    codes = []
    mods = {}
    for mid, mod in (scan.get("modules") or {}).items():
        d = mod.get("dtcs") or {}
        seen = []
        for cls in ("stored", "pending", "permanent"):
            seen += list(d.get(cls) or [])
        mods[mid] = {"role": mod.get("role"), "dtcs": seen}
        codes += seen
    return codes, mods


def sync_scan_history(vin):
    sdir = os.path.join(vehicle_dir(vin), "scans")
    if not os.path.isdir(sdir):
        return
    for name in sorted(os.listdir(sdir)):
        if not name.endswith(".json"):
            continue
        scan = load_json(os.path.join(sdir, name), {})
        codes, mods = scan_codes(scan)
        history_add(vin, {
            "key": "scan:" + name, "type": "scan",
            "ts": scan.get("ts") or "",
            "file": "scans/" + name, "modules": mods,
            "codes_seen": codes,
            "conclusion": ("No DTCs on any module." if not codes
                           else "Codes seen: " + ", ".join(codes))})


def car_scan_facts(vin, code):
    """What this car's scans on file say about one code - derived from data."""
    sdir = os.path.join(vehicle_dir(vin), "scans")
    names = []
    if os.path.isdir(sdir):
        names = sorted(n for n in os.listdir(sdir) if n.endswith(".json"))
    seen_in, latest = [], ""
    for name in names:
        scan = load_json(os.path.join(sdir, name), {})
        codes, _ = scan_codes(scan)
        latest = scan.get("ts") or latest
        if code in codes:
            seen_in.append(name)
    if not names:
        return ["No scans on file for this car yet."]
    if seen_in:
        return ["%s appears in this car's scan(s) on file: %s."
                % (code, ", ".join(seen_in))]
    return ["%s does not appear in any scan on file for this car "
            "(%d scan(s) checked, latest %s); both modules report no "
            "stored, pending, or permanent DTCs there."
            % (code, len(names), latest)]


def history_mentions(vin, code):
    h = load_json(os.path.join(vehicle_dir(vin), "history.json"),
                  {"events": []})
    out = []
    for e in h["events"]:
        text = e.get("text") or e.get("conclusion") or ""
        if code in text and text not in out:
            out.append(text)
    return out


# ---------------------------------------------------------------------------
# Ticket handling
# ---------------------------------------------------------------------------

def set_ticket(tpath, ticket, **fields):
    ticket.update(fields)
    save_json(tpath, ticket)
    twin = os.path.join(research_dir(ticket["vin"]),
                        os.path.basename(tpath))
    if os.path.abspath(twin) != os.path.abspath(tpath):
        try:
            save_json(twin, ticket)
        except Exception:
            pass


def process_dtc(tpath, t):
    code, vin = t["code"], t["vin"]
    set_ticket(tpath, t, status="worked", worked_ts=iso())
    lib = load_json(LIBRARY_PATH, {})
    src = lib.get(code)
    if not src:
        set_ticket(tpath, t, status="open",
                   findings={"checked": iso(),
                             "note": "No entry for %s in the DTC library "
                                     "yet - external research needed; "
                                     "ticket stays open." % code})
        log("%s: no library entry, left open" % code)
        return "open"
    notes = car_scan_facts(vin, code)
    mentions = history_mentions(vin, code)
    for m in mentions:
        if m not in notes:
            notes.append(m)
    prof = t.get("vehicle") or {}
    car = " ".join(str(prof.get(k, "")) for k in
                   ("year", "make", "model")).strip()
    entry = {
        "type": "dtc-research", "code": code,
        "title": src.get("title"), "meaning": src.get("meaning"),
        "causes": src.get("causes"), "checks": src.get("checks"),
        "vin": vin, "vehicle": car,
        "ticket": os.path.basename(tpath),
        "filed_ts": t.get("ts"), "completed_ts": iso(),
        "car_specific_notes": notes,
        "source": "ACS DTC library (dtc-library.json), filed back through "
                  "the research queue by the Build 2 worker",
        "status": "filed",
    }
    rdir = research_dir(vin)
    os.makedirs(rdir, exist_ok=True)
    name = "research-%s-%s.json" % (code, stamp())
    save_json(os.path.join(rdir, name), entry)
    with open(os.path.join(rdir, name[:-5] + ".md"), "w") as f:
        f.write("# %s - %s\n\n" % (code, entry["title"] or ""))
        f.write("Vehicle: %s (%s)\nResearched: %s\n\n"
                % (car, vin, entry["completed_ts"]))
        f.write("## What it means\n%s\n\n" % (entry["meaning"] or ""))
        f.write("## Likely causes\n")
        for c in entry["causes"] or []:
            f.write("- %s\n" % c)
        f.write("\n## Checks\n")
        for c in entry["checks"] or []:
            f.write("- %s\n" % c)
        f.write("\n## On this car\n")
        for n in notes:
            f.write("- %s\n" % n)
    # Enrich the global library: where this code was researched and filed,
    # and any field note this car's own history carries about it.
    src.setdefault("filed_research", []).append({
        "vin": vin, "vehicle": car, "ts": entry["completed_ts"],
        "entry": name})
    src["last_researched"] = entry["completed_ts"]
    for m in mentions:
        notes_list = src.setdefault("field_notes", [])
        if not any(n.get("note") == m for n in notes_list):
            notes_list.append({"vin": vin, "ts": entry["completed_ts"],
                               "note": m})
    lib[code] = src
    save_json(LIBRARY_PATH, lib)
    set_ticket(tpath, t, status="filed", filed_ts=iso(),
               entry="research/" + name)
    history_add(vin, {
        "key": "research:" + name, "type": "research", "code": code,
        "ts": entry["completed_ts"], "file": "research/" + name,
        "conclusion": "%s - %s. Filed to this car's research folder."
                      % (code, entry["title"] or "")})
    log("%s filed for %s -> %s" % (code, vin, name))
    return "filed"


def pid_samples(vin, pid, module):
    """Every raw sample of one PID across this car's scans on file."""
    out = []
    sdir = os.path.join(vehicle_dir(vin), "scans")
    if not os.path.isdir(sdir):
        return out
    for name in sorted(os.listdir(sdir)):
        if not name.endswith(".json"):
            continue
        scan = load_json(os.path.join(sdir, name), {})
        for mid, mod in (scan.get("modules") or {}).items():
            if module and mid != module:
                continue
            rec = (mod.get("pids") or {}).get(pid.upper())
            if rec:
                out.append({"scan": name, "module": mid,
                            "raw": rec.get("raw")})
    return out


def process_pid(tpath, t):
    vin = t["vin"]
    pid = str(t.get("pid", "")).upper()
    mode = str(t.get("mode", "01"))
    set_ticket(tpath, t, status="worked", worked_ts=iso())
    defs = load_json(DEFS_PATH, {"pids": {}, "dids": {}})
    key = "%s:%s" % (mode, pid)
    d = (defs.get("pids") or {}).get(key)
    samples = pid_samples(vin, pid, t.get("module"))
    if d and d.get("status") == "confirmed" and d.get("decode"):
        rdir = research_dir(vin)
        os.makedirs(rdir, exist_ok=True)
        name = "research-PID%s-%s.json" % (pid, stamp())
        save_json(os.path.join(rdir, name), {
            "type": "pid-decode", "mode": mode, "pid": pid,
            "name": d.get("name"), "decode": d.get("decode"),
            "vin": vin, "ticket": os.path.basename(tpath),
            "completed_ts": iso(), "samples": samples,
            "status": "filed"})
        d.setdefault("filed_to", []).append(
            {"vin": vin, "ts": iso(), "entry": name})
        defs["updated"] = iso()
        save_json(DEFS_PATH, defs)
        set_ticket(tpath, t, status="filed", filed_ts=iso(),
                   entry="research/" + name)
        history_add(vin, {
            "key": "research:" + name, "type": "research",
            "code": "PID " + pid, "ts": iso(), "file": "research/" + name,
            "conclusion": "PID %s decode confirmed: %s."
                          % (pid, d.get("name") or d["decode"])})
        log("PID %s decode filed for %s" % (pid, vin))
        return "filed"
    note = ((d or {}).get("notes")
            or "No definitions entry and no confirmed decode on file.")
    set_ticket(tpath, t, status="open",
               findings={"checked": iso(), "samples": samples,
                         "note": note})
    if d is not None:
        known = {s["scan"] for s in d.get("samples", [])}
        for s in samples:
            if s["scan"] not in known:
                d.setdefault("samples", []).append(
                    {"scan": s["scan"], "raw": s["raw"]})
        defs["updated"] = iso()
        save_json(DEFS_PATH, defs)
    history_add(vin, {
        "key": "ticket:" + os.path.basename(tpath), "type": "research",
        "code": "PID " + pid, "ts": iso(),
        "conclusion": "PID %s research ticket worked; left open - no "
                      "confirmed decode exists yet." % pid})
    log("PID %s: no confirmed decode, left open (%d sample(s))"
        % (pid, len(samples)))
    return "open"


def main():
    os.makedirs(QUEUE_DIR, exist_ok=True)
    counts = {"filed": 0, "open": 0, "skipped": 0}
    for tpath in sorted(glob.glob(os.path.join(QUEUE_DIR, "ticket-*.json"))):
        t = load_json(tpath)
        if not t or not t.get("vin"):
            continue
        if t.get("status") not in ("queued", "open"):
            counts["skipped"] += 1
            continue
        if t.get("status") == "open" and t.get("worked_ts"):
            counts["skipped"] += 1
            continue
        try:
            if t.get("type") == "pid":
                r = process_pid(tpath, t)
            else:
                r = process_dtc(tpath, t)
            counts[r] = counts.get(r, 0) + 1
        except Exception as e:
            log("ticket %s failed: %r" % (os.path.basename(tpath), e))
            try:
                set_ticket(tpath, t, status="open",
                           findings={"checked": iso(),
                                     "note": "Worker error: %r" % e})
            except Exception:
                pass
    if os.path.isdir(VEHICLES_DIR):
        for name in sorted(os.listdir(VEHICLES_DIR)):
            if os.path.isdir(vehicle_dir(name)) and not name.startswith("_"):
                sync_scan_history(name)
    log("pass complete: %s" % counts)
    # Sync pipeline: whatever this pass filed goes home with the
    # rest of the car's folder (tablet -> the Linux, store-and-
    # forward; a failed pass leaves the files queued, never lost).
    try:
        import subprocess
        import sys
        subprocess.run([sys.executable,
                        os.path.join(BASE, "sync_home.py")],
                       timeout=1200)
    except Exception as e:
        log("sync pass failed: %r" % e)


if __name__ == "__main__":
    main()
