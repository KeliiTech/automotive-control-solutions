# Offline CAN-frame evidence intake and replay

## Scope and safety boundary

This slice adds a canonical schema for already-exported classical CAN frames. It operates only on a user-approved local JSONL file through `ApprovedFileReader`.

It does not discover hardware, open CAN/J2534/serial/USB handles, reproduce capture timing, transmit frames, contact a vehicle, clear DTCs, calibrate or program a module, or create a vehicle association. Replay means returning validated frame copies in source order for deterministic offline parsers.

## Input contract

Each non-blank JSONL line must be one object with exactly:

- `captured_at`: timezone-aware ISO-8601 string;
- `channel`: non-blank source channel label;
- `arbitration_id`: integer CAN identifier;
- `is_extended_id`: boolean (`false` permits `0x000`–`0x7FF`; `true` permits `0x00000000`–`0x1FFFFFFF`);
- `data_hex`: zero through eight complete bytes of hexadecimal text; whitespace is permitted and normalized away;
- `direction`: exactly `received`.

This first schema is intentionally classical-CAN-only. CAN FD payloads, remote/error frames, transmit exports, live adapters, ISO-TP reassembly, and protocol interpretation remain outside the slice. Malformed JSON, extra/missing fields, naive timestamps, out-of-range identifiers, transmit direction, and payloads longer than eight bytes fail closed with the source line.

## Canonical evidence

`intake_can_frame_evidence` returns `acs.can-frame-evidence.v1` with:

- `source_kind: offline_can_frame_jsonl`;
- `offline_only: true`, `actionable: false`, and `vehicle_association: null`;
- source-ordered frames with canonical identifier/payload forms, sequence, and source line;
- caller-supplied non-secret `source_label` and SHA-256 of exact source bytes;
- an explicit replay contract: deterministic order, no timing reproduction, no transport opening, and no transmission.

`replay_can_frame_evidence` revalidates the schema, safety contract, count, sequence, and canonical frame form before returning deep copies. It has no adapter or timing API.

## Example

```python
from acs_agent import (
    ApprovedFileReader,
    intake_can_frame_evidence,
    replay_can_frame_evidence,
)

capture = r"C:\approved\capture.jsonl"
reader = ApprovedFileReader([r"C:\approved"])
evidence = intake_can_frame_evidence(
    reader, capture, source_label="technician-export-1"
)
frames = replay_can_frame_evidence(evidence)
```

No output is persisted. A separate reviewed persistence or parser step is required.
