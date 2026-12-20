"""Step 6 — `acs-tuner` CLI.

Subcommands:
  identify   <dump>                     identity extraction + verdict
  checksum   <dump> [--attack]          verify (refuses if unverified) / run attack
  definitions <calibration_library> <out_dir>   WinOLS-cluster -> XDF/JSON bridge
  tune       <dump> <offset> <hexbytes> --out <dir>
                                        dry-run edit on a COPY; ends with
                                        checksum verification; REFUSES to
                                        keep the output if unverified
                                        (exit code 3, file removed).
  transport-demo <dump>                 simulated bench read-path demo

Exit codes: 0 ok · 2 usage/input error · 3 refused (unverified checksum)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from . import __version__
from .dump import Dump, make_working_copy
from .identity import extract_identifiers
from .checksum import run_attack, verify_image, save_attack_report
from .definitions import convert
from .transport import BenchGuard, E98ReadSession, open_device


def _plugin_for(args, d):
    from .plugins import get_plugin, auto_identify
    if getattr(args, "controller", None):
        return get_plugin(args.controller)
    return auto_identify(d)


def cmd_identify(args) -> int:
    d = Dump(Path(args.dump))
    rep = extract_identifiers(d)
    plugin = _plugin_for(args, d)
    out = {"file": str(d.path), "size": d.size, "sha256": d.sha256,
           "plugin": ({"id": plugin.id, "name": plugin.name, "status": plugin.status}
                      if plugin else None),
           **rep.to_dict()}
    print(json.dumps(out, indent=2))
    return 0


def cmd_checksum(args) -> int:
    d = Dump(Path(args.dump))
    if args.attack:
        result = run_attack(d)
        print(json.dumps({
            "combinations_tested": result["combinations_tested"],
            "matches": result["matches"],
            "consistent_scheme": result["consistent_scheme"],
            "hypothesis_no_in_image_checksum": result["hypothesis_no_in_image_checksum"],
        }, indent=2))
        if args.out:
            save_attack_report(result, Path(args.out))
        return 0
    plugin = _plugin_for(args, d)
    if plugin is not None:
        status, detail = plugin.validate(d)
    else:
        status, detail = verify_image(d)
    print(f"checksum: {status} — {detail}")
    return 0 if status == "VERIFIED" else 3


def cmd_definitions(args) -> int:
    report = convert(Path(args.library), Path(args.out_dir),
                     Path(args.csv) if args.csv else None)
    print(json.dumps(report, indent=2))
    return 0


def cmd_tune(args) -> int:
    from .checksum import fixup_e98
    d = Dump(Path(args.dump))
    out_dir = Path(args.out)
    work = make_working_copy(d, out_dir, "tuned_candidate.bin")
    offset = int(args.offset, 0)
    new_bytes = bytes.fromhex(args.hexbytes)
    data = bytearray(work.read_bytes())
    data[offset:offset + len(new_bytes)] = new_bytes
    fixed = []
    if not args.no_fixup:
        plugin = _plugin_for(args, d)
        if plugin is not None and plugin.spec:
            fixed = plugin.fixup(data, offset, offset + len(new_bytes))
        else:
            fixed = fixup_e98(data, offset, offset + len(new_bytes))
    work.write_bytes(bytes(data))
    print(f"edit applied on COPY only: offset {hex(offset)} <- {args.hexbytes} "
          f"({len(new_bytes)} bytes); original untouched sha256={d.sha256}")
    print(f"checksum fixup applied to segments: {fixed if fixed else 'none (--no-fixup)'}")
    edited = Dump(work)
    plugin = _plugin_for(args, d)
    if plugin is not None:
        status, detail = plugin.validate(edited)
    else:
        status, detail = verify_image(edited)
    print(f"post-edit checksum: {status} — {detail}")
    if status != "VERIFIED":
        work.unlink()
        print(f"REFUSED: candidate output removed ({work}); "
              "the tool does not emit files it cannot fully verify (ME7Sum rule).")
        return 3
    print(f"verified candidate kept: {work} sha256={edited.sha256}")
    return 0


def cmd_transport_demo(args) -> int:
    d = Dump(Path(args.dump))
    guard = BenchGuard(bench_power_supply=True, spare_ecu=True, operator_present=True)
    dev = open_device("simulated", image=d.data)
    sess = E98ReadSession(dev, guard)
    os_id = sess.identify()
    block = sess.read_range(0x40000, 0x100)
    ok = block == d.slice(0x40000, 0x40100)
    print(json.dumps({"os_id": os_id, "readback_matches_dump": ok, "log": sess.log}, indent=2))
    return 0 if ok else 2


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="acs-tuner")
    p.add_argument("--version", action="version", version=f"acs-tuner {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("identify"); s.add_argument("dump")
    s.add_argument("--controller"); s.set_defaults(fn=cmd_identify)
    s = sub.add_parser("checksum"); s.add_argument("dump")
    s.add_argument("--attack", action="store_true"); s.add_argument("--out")
    s.add_argument("--controller"); s.set_defaults(fn=cmd_checksum)
    s = sub.add_parser("definitions"); s.add_argument("library"); s.add_argument("out_dir")
    s.add_argument("--csv"); s.set_defaults(fn=cmd_definitions)
    s = sub.add_parser("tune"); s.add_argument("dump"); s.add_argument("offset")
    s.add_argument("hexbytes"); s.add_argument("--out", required=True)
    s.add_argument("--no-fixup", action="store_true"); s.add_argument("--controller")
    s.set_defaults(fn=cmd_tune)
    s = sub.add_parser("transport-demo"); s.add_argument("dump")
    s.set_defaults(fn=cmd_transport_demo)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
