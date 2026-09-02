# ACS diagnostic case-review summary

`summarize_diagnostic_cases` is a deterministic, offline, read-only aggregate
over the existing `list_diagnostic_cases` adapter. It does not access storage
directly and therefore preserves the adapter's vehicle scope and stable review
order.

## Contract

The returned `DiagnosticCaseSummary` preserves the normalized vehicle ID and
reports the number of cases, message-type counts, total finding count, and sum
of finding occurrence counts. Empty reviews return zero counts and an empty
message-type mapping. Blank vehicle IDs are rejected by the review boundary.

Summary mappings are immutable, and the dataclass is frozen. The summary is
explicitly marked `evidence_status="offline-non-actionable"` and
`actionable=False`: it is an evidence inventory, not a diagnosis, repair,
vehicle-safety decision, or command authorization.

This slice is implemented and test-verified offline. It is not deployed, live,
or vehicle-verified, and performs no network, transport, model call, live
vehicle read, ECU command, DTC clearing, calibration, or production change.