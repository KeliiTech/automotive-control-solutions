#!/usr/bin/env python3
"""ACS OBD — tablet -> the Linux sync pipeline (Justin's design,
2026-12-26 01:44 HST).

Local-first, store-and-forward. The dashboard always saves scans,
session logs and research into the car's folder on the tablet first;
this pass pushes new/changed files home to Kelii over the Tailscale
route (rsync over ssh, using the tablet's own key). No network never
blocks a scan — unsent files simply stay queued in the manifest
comparison and go on a later pass.

One-way only: tablet -> Linux. Nothing is deleted on either side.

State: /root/obd-dash/sync-manifest.json maps each vehicle-relative
path ("<VIN>/scans/scan-....json") to {size, sha256, sent_ts} of the
copy that is home. A file whose content changed since (the live
session log grows) is re-sent on the next pass; a file is marked
sent only if its hash after the transfer still matches the hash
that was transferred.

Home landing (on Kelii): ~/acs-obd/vehicles/<VIN>/... mirror, plus
~/acs-obd/INBOX/arrivals.jsonl (one line per received file) and
~/acs-obd/INBOX/latest.json (most recent arrival — the car being
worked on right now).

Triggers: fired detached by the dashboard after a scan completes
and at the end of a research-worker pass, run periodically by the
dashboard service (~5 min), and runnable by hand:
    python3 /root/obd-dash/sync_home.py
Log: /root/obd-dash/sync.log
"""

import datetime
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
VEHICLES_DIR = os.path.join(BASE, "vehicles")
MANIFEST_PATH = os.path.join(BASE, "sync-manifest.json")
LOCK_PATH = os.path.join(BASE, ".sync-home.lock")
LOG_PATH = os.path.join(BASE, "sync.log")

REMOTE = "kelii@100.103.60.15"
REMOTE_ROOT = "acs-obd"  # relative to Kelii's home
KEY = "/data/data/com.termux/files/home/.ssh/id_ed25519"
SSH = ["/usr/bin/ssh", "-i", KEY, "-o", "BatchMode=yes",
       "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=accept-new"]
RSYNC_RSH = " ".join(SSH)


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(
        timespec="seconds")


def log(msg):
    line = "%s %s" % (now_iso(), msg)
    try:
        with open(LOG_PATH, "a") as f:
            f.write(line + "\n")
    except Exception:
        pass
    print(line, flush=True)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest():
    try:
        with open(MANIFEST_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def save_manifest(man):
    tmp = MANIFEST_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(man, f, indent=1, sort_keys=True)
    os.replace(tmp, MANIFEST_PATH)


def kind_of(rel):
    parts = rel.split("/")
    sub = parts[1] if len(parts) > 1 else ""
    name = parts[-1]
    if sub == "scans":
        return "scan"
    if sub == "sessions":
        return "session"
    if sub == "modules":
        return "module"
    if sub == "research":
        return "ticket" if name.startswith("ticket-") else "research"
    if name == "profile.json":
        return "profile"
    if name == "history.json":
        return "history"
    return "other"


def vehicle_label(vin):
    try:
        with open(os.path.join(VEHICLES_DIR, vin, "profile.json")) as f:
            p = json.load(f)
        return " ".join(str(p.get(k, "")) for k in
                        ("year", "make", "model")).strip()
    except Exception:
        return ""


def walk_files():
    out = []
    if not os.path.isdir(VEHICLES_DIR):
        return out
    for root, dirs, names in os.walk(VEHICLES_DIR):
        dirs.sort()
        for name in sorted(names):
            if name.startswith("."):
                continue
            full = os.path.join(root, name)
            rel = os.path.relpath(full, VEHICLES_DIR).replace(os.sep, "/")
            out.append((rel, full))
    return out


def run(cmd, timeout=1200, inp=None):
    return subprocess.run(cmd, input=inp, capture_output=True,
                          text=True, timeout=timeout)


def main():
    lf = open(LOCK_PATH, "a+")
    try:
        fcntl.flock(lf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("pass skipped: another sync pass is running")
        return 0

    # Connectivity + landing check. Failure here means offline: the
    # queue holds, nothing is marked, the pass simply ends.
    try:
        r = run(SSH + [REMOTE, "mkdir -p ~/%s/vehicles ~/%s/INBOX"
                       % (REMOTE_ROOT, REMOTE_ROOT)], timeout=60)
        if r.returncode != 0:
            log("pass aborted: Kelii unreachable (%s)"
                % (r.stderr.strip()[:160] or "ssh failed"))
            return 1
    except Exception as e:
        log("pass aborted: Kelii unreachable (%r)" % e)
        return 1

    man = load_manifest()
    changed = []  # (rel, full, size, sha256)
    for rel, full in walk_files():
        try:
            size = os.path.getsize(full)
            digest = sha256_of(full)
        except Exception as e:
            log("skip %s: %r" % (rel, e))
            continue
        ent = man.get(rel)
        if not ent or ent.get("size") != size \
                or ent.get("sha256") != digest:
            changed.append((rel, full, size, digest))

    if not changed:
        log("pass complete: nothing to send (%d files home)"
            % len(man))
        return 0

    # Transfer the changed set, paths relative to vehicles/.
    fd, listpath = tempfile.mkstemp(prefix="sync-files-")
    try:
        with os.fdopen(fd, "w") as f:
            for rel, _full, _s, _d in changed:
                f.write(rel + "\n")
        r = run(["/usr/bin/rsync", "-az", "--files-from=" + listpath,
                 "-e", RSYNC_RSH, VEHICLES_DIR + "/",
                 "%s:%s/vehicles/" % (REMOTE, REMOTE_ROOT)])
        if r.returncode != 0:
            log("pass failed at rsync: %s"
                % (r.stderr.strip()[:200] or "rc=%d" % r.returncode))
            return 1
    finally:
        try:
            os.unlink(listpath)
        except Exception:
            pass

    # Mark sent only what still matches the hash that was sent; a
    # file that changed mid-pass (the live session log) stays queued.
    arrivals = []
    sent_ts = now_iso()
    for rel, full, size, digest in changed:
        try:
            if os.path.getsize(full) != size or sha256_of(full) != digest:
                log("deferred (changed during pass): %s" % rel)
                continue
        except Exception:
            continue
        man[rel] = {"size": size, "sha256": digest, "sent_ts": sent_ts}
        vin = rel.split("/")[0]
        arrivals.append({"ts": sent_ts, "vin": vin,
                         "vehicle": vehicle_label(vin), "path": rel,
                         "kind": kind_of(rel), "size": size,
                         "sha256": digest})
    save_manifest(man)

    if arrivals:
        payload = "".join(json.dumps(a) + "\n" for a in arrivals)
        try:
            r = run(SSH + [REMOTE, "cat >> ~/%s/INBOX/arrivals.jsonl"
                           % REMOTE_ROOT], inp=payload, timeout=60)
            if r.returncode != 0:
                log("arrivals append failed: %s"
                    % (r.stderr.strip()[:160]))
        except Exception as e:
            log("arrivals append failed: %r" % e)
        latest = dict(arrivals[-1])
        latest["note"] = ("Most recent file home from the tablet - "
                          "the car being worked on right now.")
        try:
            fd, tmplocal = tempfile.mkstemp(prefix="sync-latest-")
            with os.fdopen(fd, "w") as f:
                json.dump(latest, f, indent=1)
            run(["/usr/bin/scp", "-i", KEY, "-o", "BatchMode=yes",
                 "-o", "ConnectTimeout=15",
                 "-o", "StrictHostKeyChecking=accept-new",
                 tmplocal, "%s:%s/INBOX/latest.json.tmp"
                 % (REMOTE, REMOTE_ROOT)], timeout=60)
            run(SSH + [REMOTE, "mv ~/%s/INBOX/latest.json.tmp "
                       "~/%s/INBOX/latest.json"
                       % (REMOTE_ROOT, REMOTE_ROOT)], timeout=60)
            os.unlink(tmplocal)
        except Exception as e:
            log("latest.json update failed: %r" % e)

    total = sum(a["size"] for a in arrivals)
    log("pass complete: sent %d file(s), %d bytes; %d deferred/queued"
        % (len(arrivals), total, len(changed) - len(arrivals)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
