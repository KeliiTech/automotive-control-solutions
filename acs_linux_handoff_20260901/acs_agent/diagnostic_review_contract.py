"""Offline, versioned backend-shaped diagnostic review contract fixture.

This module is intentionally an ACS-owned boundary fixture. It validates a small
JSON payload without importing backend runtime code, then wraps it in the
existing read-only ``DiagnosticCaseReview`` used by ``context_from_case_review``.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from .case_review import DiagnosticCaseReview

SCHEMA_VERSION = "diagnostic-case-review/v1"

# Minimum shape needed to retain case/evidence identity at the ACS boundary.
_ALLOWED_TOP_LEVEL = frozenset({"schema_version", "case", "evidence_records"})
_ALLOWED_CASE = frozenset({"case_id", "vehicle_id", "case_state"})
_ALLOWED_EVIDENCE = frozenset({"evidence_id", "category", "server_timestamp"})

DIAGNOSTIC_CASE_REVIEW_V1: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "case": {
        "case_id": "case-contract-1",
        "vehicle_id": "vehicle-contract-1",
        "case_state": "technician_review",
    },
    "evidence_records": [
        {
            "evidence_id": "evidence-contract-1",
            "category": "customer_report",
            "server_timestamp": "2026-08-31T19:00:00+00:00",
        }
    ],
}


def _require_object(value: Any, field: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    return value


def _reject_unknown(value: Mapping[str, Any], allowed: frozenset[str], field: str) -> None:
    unknown = set(value) - allowed
    if unknown:
        name = sorted(str(item) for item in unknown)[0]
        raise ValueError(f"unsupported field {field}.{name}")


def _required_text(value: Any, field: str, *, identity: bool = False) -> str:
    if not isinstance(value, str) or not value.strip():
        suffix = " identity" if identity else ""
        raise ValueError(f"{field} must be a non-blank{suffix} string")
    return value.strip()


def diagnostic_case_review_from_payload(payload: Mapping[str, Any]) -> DiagnosticCaseReview:
    """Validate V1 and return a copied ACS review record.

    Unknown fields are rejected rather than ignored. Unknown/absent backend
    values are therefore never silently promoted to model context; callers must
    publish a new schema version and fixture when the contract changes.
    """
    root = _require_object(payload, "diagnostic review")
    _reject_unknown(root, _ALLOWED_TOP_LEVEL, "payload")
    if root.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version: {root.get('schema_version')!r}")

    case = _require_object(root.get("case"), "case")
    _reject_unknown(case, _ALLOWED_CASE, "case")
    case_id = _required_text(case.get("case_id"), "case.case_id", identity=True)
    _required_text(case.get("vehicle_id"), "case.vehicle_id", identity=True)
    _required_text(case.get("case_state"), "case.case_state")

    records = root.get("evidence_records")
    if not isinstance(records, list) or len(records) != 1:
        raise ValueError("evidence_records must contain exactly one review record")
    evidence = _require_object(records[0], "evidence_records[0]")
    _reject_unknown(evidence, _ALLOWED_EVIDENCE, "evidence_records[0]")
    evidence_id = _required_text(evidence.get("evidence_id"), "evidence_records[0].evidence_id", identity=True)
    created_at = _required_text(evidence.get("server_timestamp"), "evidence_records[0].server_timestamp")
    _required_text(evidence.get("category"), "evidence_records[0].category")

    return DiagnosticCaseReview(
        evidence_id=evidence_id,
        case_id=case_id,
        created_at=created_at,
        payload=deepcopy(dict(root)),
    )


__all__ = [
    "DIAGNOSTIC_CASE_REVIEW_V1",
    "SCHEMA_VERSION",
    "diagnostic_case_review_from_payload",
]
