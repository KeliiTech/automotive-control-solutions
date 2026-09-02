# Offline heartbeat evidence intake

## Reconciled boundary

This slice connects two existing ACS artifact families without merging or overwriting either tree:

- Dell producer and historical evidence remain under `../03_SCRIPTS/heartbeat/`, `../07_SANDBOX/schemas/heartbeat-event.schema.json`, and `../04_ANALYSIS/heartbeat_sessions/`.
- The portable ACS package remains under this `acs_linux_handoff_20260901/` tree.
- `acs_agent.heartbeat_intake.intake_heartbeat_session` is a read-only, offline consumer of a user-approved heartbeat session directory.

The bridge does not import the Dell heartbeat collector, invoke PowerShell, inspect live host state, open a device, load J2534, open serial/CAN channels, contact a vehicle, or persist a vehicle association.

## Input contract

The approved session directory must contain:

- `manifest.json` from the Dell `read_only_host_observer`;
- `events.jsonl` matching the Dell heartbeat event envelope.

Intake fails closed unless the manifest declares `does_not_transmit: true` and every established no-capture boundary, including vehicle/USB/serial payloads, J2534 API calls, named-pipe payloads, credentials, tokens, process command lines, and process modules.

Events are validated as JSON objects with a timezone-bearing `timestamp`, a supported `category`, a non-empty `action`, and optional object-valued `data`. Unsupported fields and malformed records are rejected with the source line number.

## Canonical output

The function returns an `acs.heartbeat-session-evidence.v1` mapping containing:

- `source_kind: windows_host_metadata_heartbeat`;
- explicit `offline_only: true`, `actionable: false`, and `vehicle_association: null` boundaries;
- the validated manifest and normalized events with source-line provenance;
- SHA-256 hashes of the exact manifest and JSONL source bytes.

This evidence can support later human review and deterministic ACS workflows. It is not diagnostic payload evidence, proof of ECU communication, vehicle verification, or permission to perform an action.

## Example

```python
from acs_agent import ApprovedFileReader, intake_heartbeat_session

session = r"C:\Users\Admin\Projects\ACS\04_ANALYSIS\heartbeat_sessions\mvp-live-test"
reader = ApprovedFileReader([session])
evidence = intake_heartbeat_session(reader, session)
```

No output is written by intake. A separate, explicitly designed persistence step is required before storing the canonical bundle.
