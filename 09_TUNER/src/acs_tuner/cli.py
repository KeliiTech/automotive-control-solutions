"""Step 6 — `acs-tuner` CLI.

Subcommands:
  identify   <dump>                     identity extraction + verdict
  checksum   <dump> [--attack]          verify (refuses if unverified) / run attack
  definitions <calibration_library> <out_dir>   WinOLS-cluster -> XDF/JSON bridge
  backup-manifest <image> --out <manifest.json>
                                        offline SHA-256 / declared-range sidecar
  backup-import <image> --out-dir <dir>  archive file + manifest, no overwrite
  backup-verify <image> <manifest.json>  recheck file and declared-range hashes
  firmware-status [--profile <json>]     offline readiness gate; never connects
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
from .backup import (archive_image, build_backup_manifest, verify_backup_artifact,
                    write_manifest_no_overwrite)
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


def cmd_backup_manifest(args) -> int:
    def load_json_object(path, label):
        if path is None:
            return {}
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError(f"{label} must contain a JSON object")
        return value

    metadata = load_json_object(args.metadata_json, "metadata")
    range_doc = load_json_object(args.ranges_json, "range map")
    ranges = range_doc.get("ranges", [])
    if not isinstance(ranges, list):
        raise ValueError("range map 'ranges' must be a JSON list")
    manifest = build_backup_manifest(
        Path(args.image), metadata=metadata, ranges=ranges,
        controller=args.controller)
    out = Path(args.out)
    write_manifest_no_overwrite(out, manifest)
    print(json.dumps({
        "manifest": str(out),
        "artifact_sha256": manifest["artifact"]["sha256"],
        "backup_claim": manifest["backup_claim"],
        "coverage_claim": manifest["coverage"]["coverage_claim"],
        "controller_checksum": manifest["integrity"]["controller_checksum"]["status"],
        "restore_compatibility": manifest["restore_compatibility"]["status"],
    }, indent=2))
    return 0


def cmd_backup_import(args) -> int:
    def load_json_object(path, label):
        if path is None:
            return {}
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError(f"{label} must contain a JSON object")
        return value

    metadata = load_json_object(args.metadata_json, "metadata")
    range_doc = load_json_object(args.ranges_json, "range map")
    ranges = range_doc.get("ranges", [])
    if not isinstance(ranges, list):
        raise ValueError("range map 'ranges' must be a JSON list")
    archived, manifest_path, manifest = archive_image(
        Path(args.image), Path(args.out_dir), metadata=metadata,
        ranges=ranges, controller=args.controller)
    print(json.dumps({
        "archived_image": str(archived),
        "manifest": str(manifest_path),
        "artifact_sha256": manifest["artifact"]["sha256"],
        "backup_claim": manifest["backup_claim"],
        "coverage_claim": manifest["coverage"]["coverage_claim"],
        "restore_compatibility": manifest["restore_compatibility"]["status"],
    }, indent=2))
    return 0


def cmd_backup_verify(args) -> int:
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    result = verify_backup_artifact(Path(args.image), manifest)
    print(json.dumps(result, indent=2))
    return 0 if result["artifact_matches_manifest"] else 3


ACQUISITION_STATUS = Path(__file__).resolve().parents[2] / 'var' / 'acquisition-status.json'


def cmd_vcx_check(args):
    from .tablet_evidence import check
    return check(args)


def cmd_capture_verify(args):
    from .tablet_evidence import audit_cli
    return audit_cli(args)


def cmd_firmware_verify(args) -> int:
    from .acquisition_verify import verify
    try:
        result = verify(args.image)
    except (OSError,ValueError,KeyError,TypeError,RecursionError) as exc:
        print(json.dumps(dict(status='invalid_or_incomplete', error=type(exc).__name__,
                              vehicle_io_performed=False)))
        return 4
    print(json.dumps(result))
    return 0


def cmd_firmware_read(args) -> int:
    import os
    from .acquisition import run
    from .acquisition_sim import Fixture

    def publish(data):
        print(json.dumps(data), file=sys.stderr)
        target = ACQUISITION_STATUS
        try:
            target.parent.mkdir(exist_ok=True)
            tmp = target.with_name(data['run_id'] + '.tmp')
            with tmp.open('x') as stream:
                json.dump(data,stream)
            os.replace(tmp,target)
        except OSError as exc:
            print('dashboard status unavailable:',type(exc).__name__,file=sys.stderr)

    if (args.mode != 'simulate' or args.transport not in ('fixture','vcx','j2534')
            or (args.restart_from and args.transport != 'fixture')):
        print(json.dumps(dict(status='BLOCKED',vehicle_io_performed=False,
                              reason='Only offline fixtures enabled; restart requires local fixture')))
        return 3
    try:
        if args.restart_from:
            from .acquisition_verify import restart_fixture
            result = restart_fixture(args.restart_from,args.output,publish)
        elif args.transport == 'j2534':
            from .acquisition_j2534 import connect
            backend = connect()
            try:
                result = run([backend.profile],backend,args.output,publish)
            finally:
                backend.client.stop()
        else:
            if args.transport == 'vcx':
                from .acquisition_vcx import VcxFixture
                backend = VcxFixture()
            else:
                backend = Fixture()
            result = run([backend.profile],backend,args.output,publish)
    except (Exception, KeyboardInterrupt) as exc:
        print(json.dumps(dict(status='incomplete',error=type(exc).__name__,vehicle_io_performed=False)))
        return 4
    print(json.dumps(result))
    return 0


def cmd_firmware_status(args) -> int:
    default_profile = (Path(__file__).resolve().parents[2] / "specs"
                       / "mazda_pe_firmware_read_profile.json")
    profile_path = Path(args.profile) if args.profile else default_profile
    doc = json.loads(profile_path.read_text(encoding="utf-8"))
    if doc.get("schema") != "acs-firmware-read-profile/v1":
        raise ValueError("unsupported firmware profile schema")
    transport = doc.get("transport", {})
    protocol = doc.get("protocol", {})
    access = doc.get("access", {})
    memory = doc.get("memory", {})
    integrity = doc.get("integrity", {})
    blockers = []
    warnings = []
    if not transport.get("id"):
        blockers.append("read transport is not specified")
    if not transport.get("firmware_transfer_verified"):
        warnings.append(
            "first controlled read will verify target behavior of the offline-tested VCX path")
    if not protocol.get("target_support_evidence"):
        blockers.append("target UDS upload behavior is not verified")
    access_method = (access.get("session_method")
                     or access.get("security_access_method")
                     or access.get("authorized_reader"))
    if not access_method or not access.get("source"):
        blockers.append("diagnostic session/security access method is not established")
    if not memory.get("regions"):
        blockers.append("authoritative memory regions are not established")
    if memory.get("scope") != "full_controller" or not memory.get("coverage_evidence"):
        blockers.append("complete-controller memory coverage is not established")
    if not integrity.get("controller_checksum_method"):
        warnings.append(
            "controller checksum method is not established; file SHA-256/readback remains separate")
    out = {
        "profile": str(profile_path),
        "profile_id": doc.get("profile_id"),
        "declared_profile_status": doc.get("status"),
        "status": "PROFILE_READY_FOR_CONTROLLED_READ" if not blockers else "BLOCKED",
        "vehicle_io_performed": False,
        "blockers": blockers,
        "warnings": warnings,
    }
    print(json.dumps(out, indent=2))
    return 0 if not blockers else 3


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


def cmd_obd(args) -> int:
    from .transport import open_device
    dev = open_device("elm327", host=args.host, port=args.port)
    print(json.dumps({
        "vin": dev.vin(),
        "snapshot": dev.snapshot(),
        "dtcs": dev.dtcs(),
    }, indent=2))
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
    s = sub.add_parser("backup-manifest"); s.add_argument("image")
    s.add_argument("--out", required=True); s.add_argument("--metadata-json")
    s.add_argument("--ranges-json"); s.add_argument("--controller")
    s.set_defaults(fn=cmd_backup_manifest)
    s = sub.add_parser("backup-import"); s.add_argument("image")
    s.add_argument("--out-dir", required=True); s.add_argument("--metadata-json")
    s.add_argument("--ranges-json"); s.add_argument("--controller")
    s.set_defaults(fn=cmd_backup_import)
    s = sub.add_parser("backup-verify"); s.add_argument("image")
    s.add_argument("manifest"); s.set_defaults(fn=cmd_backup_verify)
    s = sub.add_parser('firmware-verify', help='verify exported fixture and region hashes offline')
    s.add_argument('image', type=Path)
    s.set_defaults(fn=cmd_firmware_verify)
    s = sub.add_parser('vcx-check',help='tablet adapter GetInfo only; no vehicle channel')
    s.add_argument('--receipt',type=Path,required=True)
    s.set_defaults(fn=cmd_vcx_check)
    s = sub.add_parser('capture-verify',help='audit recorded diagnostic PDUs offline')
    s.add_argument('directory',type=Path)
    s.set_defaults(fn=cmd_capture_verify)
    from .native_j2534 import check as check_driver
    s = sub.add_parser('j2534-check',help='Dell native library or USB-only version check; no vehicle messages')
    s.add_argument('check_mode',choices=['driver','standalone'])
    s.add_argument('--confirm-usb-only',action='store_true',help='Only for standalone: one Nano on Dell USB, disconnected from OBD/vehicle, no other clients')
    s.add_argument('--receipt',type=Path,required=True)
    s.set_defaults(fn=check_driver)
    s = sub.add_parser("firmware-read")
    s.add_argument('--restart-from', type=Path, help='incomplete local fixture path; start fresh, never replay a partial transfer')
    s.add_argument('--mode', required=True, choices=['simulate','live'])
    s.add_argument('--transport', required=True, choices=['fixture','vcx','j2534'],
                   help='fixture: local; vcx: in-memory frames; j2534: Dell via SSH, fake API only')
    s.add_argument('--output', type=Path, required=True)
    s.set_defaults(fn=cmd_firmware_read)
    s = sub.add_parser("firmware-status")
    s.add_argument("--profile")
    s.set_defaults(fn=cmd_firmware_status)
    s = sub.add_parser("tune"); s.add_argument("dump"); s.add_argument("offset")
    s.add_argument("hexbytes"); s.add_argument("--out", required=True)
    s.add_argument("--no-fixup", action="store_true"); s.add_argument("--controller")
    s.set_defaults(fn=cmd_tune)
    s = sub.add_parser("obd"); s.add_argument("--host", required=True)
    s.add_argument("--port", type=int, default=35000); s.set_defaults(fn=cmd_obd)
    s = sub.add_parser("transport-demo"); s.add_argument("dump")
    s.set_defaults(fn=cmd_transport_demo)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
