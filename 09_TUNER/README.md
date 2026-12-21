# 09_TUNER — ACS own-use tuning component

Built 2026-12-19 on Justin's order ("Build it", 19:19 HST; "Add it to my
software and then let's do some tests", 19:20 HST; all-vehicles scope,
19:32 HST). Lives INSIDE the ACS project as numbered area `09_TUNER`,
following the ACS layout. The Dell tree and the published GitHub repo
are untouched; a push of this area is a separate approval packet.

## What it is

A vendor-neutral tuning component in the ACS foundation's spirit:
identity, checksum, definitions, and transport are per-controller
plugins behind common interfaces (`src/acs_tuner/plugins.py`).
Checksum schemes are data — JSON specs (`src/acs_tuner/specs/`) in a
kiviTuner-plugin pattern, also exportable as Universal-Patcher-style
XML — never hardcoded into core code.

Controller status at delivery:

| Controller | Status | Notes |
|---|---|---|
| ACDelco E98 (MPC5674F) | **FULL** | Verified end-to-end on the preserved dump: identity, Sum+CVN checksum verify + fixup, definitions pack, simulated transport |
| ACDelco E92 (MPC5674F) | PARTIAL | Layout spec from PCM Hammer E92Layout; not verified — no E92 image in hand |
| Cummins CM2350 (MPC5674F) | STUB | Identity markers + RP1210/J1939 profile; no checksum spec yet (verify refuses) |
| Continental CPC3Evo (MPC5674F) | STUB | Identity markers + RP1210/J1939 profile |
| Delphi DCM6.2V (MPC5674F) | STUB | Identity markers + J2534/XCP profiles |
| ACDelco E87 (MPC5565) | STUB | Identity markers + J2534 profile |

Adding a controller = add `specs/<id>.json` + one `Plugin` entry +
a definitions pack under `packs/<vehicle_os>/`. Core does not change.

## ACS integration

- Code references ACS rather than duplicating it: the diagnostic agent
  (`acs_linux_handoff_20260901/acs_agent`, incl. its J1939 lineage) is
  the diagnostics side; the tuner is the calibration side. Transport
  profiles map to ACS protocol work (J1939 agent for RP1210 controllers,
  FlexCAN/UDS analysis in `04_ANALYSIS` for E98).
- Knowledge libraries are consumed read-only from `work/source_material/`
  (copies of the Dell controller/vehicle/calibration libraries, hashed).
- Safety posture is ACS's own: originals read-only, bench-only with
  spare-ECU guard, read-back verification, and the ME7Sum rule — the
  tool refuses to emit any file it cannot fully verify (exit 3).

## Layout

- `src/acs_tuner/` — package: `dump`, `identity`, `checksum` (attack
  harness + E98 scheme), `engines` (spec-driven), `plugins`,
  `definitions`, `transport` (bench-guarded J2534 / RP1210-J1939 / XCP
  + simulator), `cli` (`acs-tuner`).
- `tests/` — unit + end-to-end tests incl. a second-controller
  (CM2350 stub) fixture proving the plugin path on non-E98 data.
- `packs/e98_55543455/` — first definitions pack (per-vehicle/per-OS).
- `work/` — LOCAL ONLY (git-ignored): dump copy + Dell source material.
- `tools/` — LOCAL ONLY: PCM Hammer (E98 fork) + Ghidra 12.2.
- `ghidra/` — headless re-import project (local).
- `out/` — run outputs (attack report, tune candidates, spec exports).

## Commands

```
PYTHONPATH=src .venv/bin/python -m acs_tuner.cli identify <dump> [--controller e98]
PYTHONPATH=src .venv/bin/python -m acs_tuner.cli checksum <dump> [--controller X] [--attack]
PYTHONPATH=src .venv/bin/python -m acs_tuner.cli definitions <library> <out_dir>
PYTHONPATH=src .venv/bin/python -m acs_tuner.cli tune <dump> <offset> <hex> --out <dir> [--no-fixup]
PYTHONPATH=src .venv/bin/python -m acs_tuner.cli transport-demo <dump>
```

No live ECU connection exists in this build. A bench session (PCM
Hammer E98 path: kernel load 0x40000400, CAN 0x7E0/0x7E8, FlexCAN A)
is a separate, separately authorized task.

## Front end — ACS Tuner Console (added 2026-12-20)

A local web app wraps this backend so a non-programmer can use it:
open a dump, see the identity and per-segment checksum verdicts, browse
the definitions pack, try edits in a sandbox that enforces the same
refuse-if-unverified rule as the CLI, run the simulated transport demo,
and use an experimental read-only ELM327 probe (bench-guarded). Start it
with \`start_acs.bat\` (Windows) or \`start_acs.sh\` (Linux/Termux);
see \`README_FRONTEND.md\`. Code lives in \`ui/\` (stdlib-only server).

## Desktop app (app/)

A native windowed application (PySide6/Qt) lives in `app/` — no browser,
no local server. Dashboard, Firmware view (segment map, entropy graph,
preserved Ghidra function browser), Maps, tune sandbox, and the Connect
screen with the simulator and the read-only ELM327/Vpecker probe. See
`app/README_APP.md`. Packaged builds are on the GitHub release page.
