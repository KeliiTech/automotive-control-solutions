# ACS diagnostic case persistence

`persist_diagnostic_case` is the offline adapter between a validated
`StructuredDiagnosticResult` and the existing `ACSDataStore` evidence boundary.
It appends one evidence row with kind `diagnostic_case`; it does not change the
SQLite schema or storage behavior.

## Contract

The adapter requires non-blank `case_id` and `vehicle_id`, a
`StructuredDiagnosticResult`, a timezone-aware ISO-8601 `captured_at`, and the
result's review-only (`actionable is False`) boundary. The case identifier is
also encoded into the evidence identifier as `diagnostic-case:<case_id>`.

The deterministic JSON-compatible payload contains `case_id`, `source`,
`captured_at`, `raw_payload`, `message_type`, serialized `findings`,
`confidence`, `evidence_status`, `limitations`, `review_questions`, and the
original `provenance`. Mapping keys are normalized in sorted order and SQLite
also stores JSON with sorted keys. Duplicate evidence IDs are rejected.

After append, the adapter calls `list_evidence(vehicle_id)` and requires one
exact matching evidence ID/kind, payload identity, case identity, and
provenance. The returned row is the read-back record, not a live vehicle
observation.

## Evidence state and limits

This slice is implemented and test-verified for offline DM1/DM2 parser results.
It is not deployed, live, or vehicle-verified. It performs no network access,
transport, live vehicle read, ECU command, DTC clearing, calibration, or model
call. The existing storage schema and parser behavior remain unchanged.

Verification from `acs/`:

```text
python -m pytest -q
python -m compileall -q acs_agent
git diff --check -- acs_agent tests docs/DIAGNOSTIC_CASE_PERSISTENCE.md
```
