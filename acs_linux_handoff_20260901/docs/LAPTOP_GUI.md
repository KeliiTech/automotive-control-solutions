# ACS laptop diagnostic review GUI

## Capability

`python -m acs_agent.laptop_gui --port 8765` starts a dependency-free local review page bound to loopback (`127.0.0.1`). Open `http://127.0.0.1:8765/` in a browser and select one approved JSON fixture/capture. The first slice validates the existing capture contract, routes it through `parse_payload` and `build_diagnostic_result`, and displays decoded DTC evidence, provenance, review findings, limitations, `clear_capability: false`, and an offline/non-actionable status. The existing `render_evidence_html` renderer supplies a temporary HTML evidence report link.

The server shuts down cleanly with Ctrl-C. Uploaded data is held only for the review request; generated reports are placed in an application-owned temporary directory and are not persisted as ACS cases.

## Input boundary

Required fields are `payload`, `message_type` (`DM1` or `DM2`), `source`, and timezone-aware `captured_at`. Optional fields are `pgn` and `source_address`. Sources must explicitly use `offline-fixture:` or `capture:`. Uploads are limited to 1 MiB, malformed JSON/hex/time/ranges are rejected with a safe visible error, and unknown fields are rejected.

## Explicit limitations

This is an offline, read-only review surface. It does not browse host paths, auto-read directories, accept arbitrary network destinations, invoke a model, run shell/subprocesses, use live CAN/J1939 transport, connect to vehicles, use adapters, issue ECU commands, clear DTCs, calibrate, mutate storage, persist cases, handle credentials, or integrate with JustinMobile. It does not establish a diagnosis, repair, safe-to-drive status, or vehicle verification.

`NOT_DEPLOYED: true`
`NOT_LIVE: true`
`NOT_VEHICLE_VERIFIED: true`

## Verification evidence

From `acs/`:

- `python -m pytest -q tests/test_laptop_gui.py` -> **8 passed**
- `python -m pytest -q --ignore=tests/test_diagnostic_review_contract.py` -> **62 passed**
- `python -m compileall -q acs_agent` -> **passed**
- `python -m acs_agent.laptop_gui --help` -> **passed** (entry point and port option available)
- `python -m pytest -q` -> **68 passed** (independent final verification; the earlier collection limitation is no longer present)

## Status handoff

`IMPLEMENTED: acs/acs_agent/laptop_gui.py; acs/tests/test_laptop_gui.py; acs/docs/LAPTOP_GUI.md`
`TEST_VERIFIED: python -m pytest -q -> 62 passed; python -m compileall -q acs_agent -> passed; python -m acs_agent.laptop_gui --help -> passed`
`NOT_LIVE: true`
`NOT_DEPLOYED: true`
`NOT_VEHICLE_VERIFIED: true`
`CHANGES_MADE: added loopback-only stdlib HTTP review UI, bounded capture validation, deterministic review rendering, temporary safe report links, and focused tests/docs`
`OUT_OF_SCOPE: live transport, vehicle adapters, ECU commands, DTC clearing, calibration, model/network calls, shell/subprocess, arbitrary filesystem access, persistence mutation, credentials, and JustinMobile integration`
