# ACS Local Diagnostic Agent

This is a separate ACS-owned agent environment inside JustinMobile. It does not use or modify the host Hermes profile.

## Baseline capabilities

- User-approved, read-only file discovery and import from selected folders.
- App-owned editable workspace for ACS documents, notes, knowledge, reports, and profiles.
- No host-system control: no shell, subprocess, OS-control, arbitrary filesystem, or arbitrary network capability.
- Explicit vehicle capability gates; vehicle write and DTC clear remain disabled by default.
- Explicit tool registry and safety policy.
- Offline J1939 DM1/DM2 decoding with raw-payload provenance.
- Append-only in-process evidence ledger.
- Structured diagnostic report generation.
- Optional OpenAI-compatible local-model adapter; no network call is made by default.
- Offline, approved-root intake of Dell read-only heartbeat sessions into a non-actionable canonical evidence bundle with source hashes.
- Canonical intake and deterministic replay of approved offline classical-CAN JSONL evidence; receive-only, no timing reproduction, no transport, and no transmission.

The embedded agent has no shell, subprocess, OS-control, arbitrary filesystem, arbitrary network, credential, vehicle-write, or DTC-clear capability. The model is an assistant over validated evidence, not the source of truth.

## Run

```text
cd acs
python -m pytest -q
python -m acs_agent.cli examples/dm1.json
```

## Next bounded slice

Persist evidence and profiles, then connect the validated result to JustinMobile diagnostic cases. Live CAN, ECU commands, and DTC clearing remain separate gated tools.
