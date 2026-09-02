"""Deterministic, read-only summaries of persisted diagnostic case reviews."""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from .case_review import list_diagnostic_cases
from .storage import ACSDataStore

OFFLINE_NON_ACTIONABLE = "offline-non-actionable"


@dataclass(frozen=True)
class DiagnosticCaseSummary:
    """An immutable aggregate over one vehicle's offline diagnostic cases."""

    vehicle_id: str
    case_count: int
    message_type_counts: Mapping[str, int]
    finding_count: int
    occurrence_count: int
    evidence_status: str = OFFLINE_NON_ACTIONABLE
    actionable: bool = False

    @property
    def total_findings(self) -> int:
        """Compatibility-friendly name for the total number of findings."""
        return self.finding_count

    @property
    def total_occurrences(self) -> int:
        """Compatibility-friendly name for finding occurrence totals."""
        return self.occurrence_count


def summarize_diagnostic_cases(
    store: ACSDataStore,
    *,
    vehicle_id: str,
) -> DiagnosticCaseSummary:
    """Aggregate ``list_diagnostic_cases`` output without changing storage.

    Case order is the review adapter's stable insertion order. Message-type
    counts retain first-seen order, while all values are copied into an
    immutable mapping before the summary is returned.
    """
    if not isinstance(store, ACSDataStore):
        raise TypeError("store must be an ACSDataStore")
    records = list_diagnostic_cases(store, vehicle_id=vehicle_id)
    normalized_vehicle_id = vehicle_id.strip()

    message_type_counts: dict[str, int] = {}
    finding_count = 0
    occurrence_count = 0
    for record in records:
        message_type = record.payload.get("message_type")
        if isinstance(message_type, str):
            message_type_counts[message_type] = message_type_counts.get(message_type, 0) + 1
        findings = record.payload.get("findings", ())
        if isinstance(findings, (list, tuple)):
            finding_count += len(findings)
            for finding in findings:
                if isinstance(finding, dict):
                    occurrences = finding.get("occurrence_count", 0)
                    if isinstance(occurrences, int) and not isinstance(occurrences, bool):
                        occurrence_count += occurrences

    return DiagnosticCaseSummary(
        vehicle_id=normalized_vehicle_id,
        case_count=len(records),
        message_type_counts=MappingProxyType(dict(message_type_counts)),
        finding_count=finding_count,
        occurrence_count=occurrence_count,
    )


__all__ = ["DiagnosticCaseSummary", "OFFLINE_NON_ACTIONABLE", "summarize_diagnostic_cases"]
