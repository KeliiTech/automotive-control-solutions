"""Append-only persistence for validated, review-only diagnostic cases."""
from __future__ import annotations

import json
import math
import sqlite3
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from .storage import ACSDataStore
from .workflow import StructuredDiagnosticResult

CASE_KIND = "diagnostic_case"


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-blank string")
    return value.strip()


def _timestamp(value: Any, field: str) -> str:
    value = _required_text(value, field)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be timezone-aware ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware ISO-8601")
    return value


def _json_value(value: Any, field: str) -> Any:
    """Return a deterministic JSON-compatible copy or reject the value."""
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{field} must contain finite JSON numbers")
        return value
    if isinstance(value, Mapping):
        normalized = {}
        for key in sorted(value, key=lambda item: str(item)):
            if not isinstance(key, str):
                raise TypeError(f"{field} mapping keys must be strings")
            normalized[key] = _json_value(value[key], f"{field}.{key}")
        return normalized
    if isinstance(value, (list, tuple)):
        return [_json_value(item, f"{field}[]") for item in value]
    raise TypeError(f"{field} must contain JSON-compatible values")


def _finding_payload(finding: Any) -> dict[str, Any]:
    return {
        "spn": finding.spn,
        "fmi": finding.fmi,
        "occurrence_count": finding.occurrence_count,
        "lamp_status": _json_value(finding.lamp_status, "findings.lamp_status"),
        "meaning": finding.meaning,
        "catalog_status": finding.catalog_status,
        "confidence": finding.confidence,
        "evidence_status": finding.evidence_status,
    }


def _case_payload(case_id: str, result: StructuredDiagnosticResult) -> dict[str, Any]:
    payload = {
        "case_id": case_id,
        "source": result.source,
        "captured_at": result.captured_at,
        "raw_payload": result.raw_payload_hex,
        "message_type": result.message_type,
        "findings": [_finding_payload(finding) for finding in result.findings],
        "confidence": result.confidence,
        "evidence_status": result.evidence_status,
        "limitations": list(result.limitations),
        "review_questions": list(result.next_review_questions),
        "provenance": _json_value(result.provenance, "provenance"),
    }
    return _json_value(payload, "case")


def persist_diagnostic_case(
    store: ACSDataStore,
    *,
    case_id: str,
    vehicle_id: str,
    result: StructuredDiagnosticResult,
) -> dict[str, Any]:
    """Append one validated result and verify it through the store read path."""
    if not isinstance(store, ACSDataStore):
        raise TypeError("store must be an ACSDataStore")
    case_id = _required_text(case_id, "case_id")
    vehicle_id = _required_text(vehicle_id, "vehicle_id")
    if not isinstance(result, StructuredDiagnosticResult):
        raise TypeError("result must be a StructuredDiagnosticResult")
    if result.actionable is not False:
        raise ValueError("actionable diagnostic results cannot be persisted")
    captured_at = _timestamp(result.captured_at, "captured_at")
    payload = _case_payload(case_id, result)
    evidence_id = f"diagnostic-case:{case_id}"
    try:
        store.append_evidence(evidence_id, vehicle_id, CASE_KIND, payload, captured_at)
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"diagnostic case already exists: {case_id}") from exc

    readback = [
        item for item in store.list_evidence(vehicle_id)
        if item["kind"] == CASE_KIND and item["evidence_id"] == evidence_id
    ]
    if len(readback) != 1 or readback[0]["data"] != payload:
        raise RuntimeError("persisted diagnostic case failed exact read-back")
    if readback[0]["data"]["case_id"] != case_id or readback[0]["data"]["provenance"] != payload["provenance"]:
        raise RuntimeError("persisted diagnostic case identity or provenance mismatch")
    # This also guarantees the payload can be serialized independently of SQLite.
    json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return readback[0]


__all__ = ["CASE_KIND", "persist_diagnostic_case"]
