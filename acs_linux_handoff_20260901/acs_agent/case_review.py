"""Read-only review access to persisted diagnostic case evidence."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from .case_persistence import CASE_KIND
from .storage import ACSDataStore


@dataclass(frozen=True)
class DiagnosticCaseReview:
    """A copied, review-only representation of one persisted diagnostic case."""

    evidence_id: str
    case_id: str
    created_at: str
    payload: dict[str, Any]


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-blank string")
    return value.strip()


def _review_record(item: dict[str, Any]) -> DiagnosticCaseReview:
    payload = deepcopy(item["data"])
    return DiagnosticCaseReview(
        evidence_id=item["evidence_id"],
        case_id=payload["case_id"],
        created_at=item["created_at"],
        payload=payload,
    )


def list_diagnostic_cases(
    store: ACSDataStore,
    *,
    vehicle_id: str,
    case_id: str | None = None,
) -> list[DiagnosticCaseReview]:
    """List persisted diagnostic cases for a vehicle in evidence insertion order.

    This is a read-only adapter over ``ACSDataStore.list_evidence``. The returned
    payloads are independent copies, so callers cannot mutate stored evidence.
    A missing exact case ID returns an empty list.
    """
    if not isinstance(store, ACSDataStore):
        raise TypeError("store must be an ACSDataStore")
    vehicle_id = _required_text(vehicle_id, "vehicle_id")
    if case_id is not None:
        case_id = _required_text(case_id, "case_id")

    records: list[DiagnosticCaseReview] = []
    for item in store.list_evidence(vehicle_id):
        if item["kind"] != CASE_KIND:
            continue
        payload = item["data"]
        stored_case_id = payload.get("case_id")
        if not isinstance(stored_case_id, str):
            continue
        if case_id is not None and stored_case_id != case_id:
            continue
        records.append(_review_record(item))
    return records


__all__ = ["DiagnosticCaseReview", "list_diagnostic_cases"]
