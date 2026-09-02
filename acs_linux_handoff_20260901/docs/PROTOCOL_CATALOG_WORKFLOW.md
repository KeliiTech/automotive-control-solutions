# ACS protocol catalog and review workflow

This slice is an offline, dependency-free boundary over records already validated by `acs_agent.j1939.parse_payload`. It does not add transport, catalog scraping, live model calls, vehicle adapters, filesystem discovery, or control operations.

## Typed contract

`ProtocolEvidence.from_record(record)` validates and freezes the parser record. It requires a non-blank parser version, source, timezone-aware `captured_at`, complete hexadecimal raw payload, DM1/DM2 message type, lamp mappings with values 0–3, and DTC fields with SPN 0–131071, FMI 0–31, occurrence count 0–127, and a four-byte `raw_hex`. Optional PGN and source address are range checked. Parser provenance fields (including source, timestamp, raw payload, PGN, and address) are preserved.

`ProtocolCatalogEntry` is an app-supplied local definition with `protocol`, `message_type`, `identifier`, `meaning`, and `source`. The supported protocol is J1939 and supported messages are DM1 and DM2. `ProtocolCatalog.lookup()` only searches entries passed by the caller; no network or filesystem lookup occurs. An absent SPN is represented as `unknown`, with meaning `Unknown (no local catalog definition)`.

## Workflow contract

`build_diagnostic_result(record, catalog=...)` accepts either a parser mapping or `ProtocolEvidence`. It deterministically returns an immutable `StructuredDiagnosticResult` containing provenance, findings, confidence, evidence status, limitations, and next review questions. Each `DiagnosticFinding` contains SPN, FMI, occurrence count, lamp data, catalog status, meaning, and evidence status. Results are review-only (`actionable` is always false). They do not infer repair, code-state changes, safety, or live-vehicle verification.

## Exact verification

From `/home/kelii/000/Projects/JustinMobile_site/acs`:

```text
python -m pytest -q
# 22 passed
python -m compileall -q acs_agent
# exit 0
 git diff --check -- acs_agent tests docs/PROTOCOL_CATALOG_WORKFLOW.md
# exit 0
```

The repository is intentionally dirty from unrelated JustinMobile work. Only the bounded paths listed in the task were changed by this slice; generated Python caches are ignored/untracked runtime artifacts and were not edited as source.

## Limits and next order item

This is implemented and test-verified offline code, not deployed, live, or vehicle-verified functionality. DM1/DM2 payloads must already be complete and parser-validated; unknown/proprietary meanings remain unknown. The next order item is to connect validated results to ACS-owned persistent diagnostic cases, still without enabling live transport or vehicle control.
