# ACS diagnostic case review

`list_diagnostic_cases` is the offline, read-only query adapter for persisted
`diagnostic_case` evidence. It calls only `ACSDataStore.list_evidence`, scopes
the result to the requested vehicle, filters out every other evidence kind, and
optionally applies an exact `case_id` filter.

## Contract

The adapter rejects blank `vehicle_id` values and blank non-`None` `case_id`
values. A case ID that is not present returns an empty list. Results preserve
the storage evidence order (the existing store orders by insertion rowid), and
each `DiagnosticCaseReview` preserves the stored evidence ID, case ID, creation
timestamp, and exact payload including provenance.

Returned payloads are deep copies. A caller may therefore inspect or annotate a
review record without mutating ACS storage. The dataclass itself is frozen;
this does not make its copied payload immutable, intentionally keeping the
review boundary convenient while preserving storage isolation.

This slice is implemented and test-verified for offline persisted DM1/DM2
cases. It is not deployed, live, or vehicle-verified. It performs no network,
transport, model call, live vehicle read, ECU command, DTC clearing, calibration,
or production change.

## Versioned contract fixture

`acs_agent.diagnostic_review_contract.DIAGNOSTIC_CASE_REVIEW_V1` is the ACS-owned,
offline fixture for future cross-project contract tests. Its minimum backend-shaped
payload is versioned as `diagnostic-case-review/v1` and contains only:

- `case.case_id` and `case.vehicle_id`: backend-owned identity; both are required.
- `case.case_state`: descriptive backend state retained for contract parity; ACS
  still receives workflow state explicitly at `context_from_case_review`.
- one `evidence_records` entry with `evidence_id`, `category`, and
  `server_timestamp`; the timestamp becomes the review's `created_at`.

The adapter copies the complete validated payload into `DiagnosticCaseReview` so
`context_from_case_review` can pass it as evidence without mutation. Missing or
blank identity is rejected closed. Unsupported fields and unsupported schema
versions are rejected rather than ignored; adding fields requires a new versioned
fixture and explicit contract change. Unknown backend values are not inferred,
and this fixture does not import or execute backend runtime code.
