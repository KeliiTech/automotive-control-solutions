"""Deterministic, review-only diagnostic workflow over validated evidence."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .protocol_catalog import ProtocolCatalog, ProtocolEvidence


@dataclass(frozen=True)
class DiagnosticFinding:
    spn: int
    fmi: int
    occurrence_count: int
    lamp_status: Mapping[str, Mapping[str, int]]
    meaning: str
    catalog_status: str
    confidence: str
    evidence_status: str


@dataclass(frozen=True)
class StructuredDiagnosticResult:
    source: str
    captured_at: str
    raw_payload_hex: str
    provenance: Mapping[str, Any]
    message_type: str
    findings: tuple[DiagnosticFinding, ...]
    confidence: str
    evidence_status: str
    limitations: tuple[str, ...]
    next_review_questions: tuple[str, ...]

    @property
    def actionable(self) -> bool:
        return False


def build_diagnostic_result(
    record: Mapping[str, Any] | ProtocolEvidence,
    *,
    catalog: ProtocolCatalog | None = None,
) -> StructuredDiagnosticResult:
    """Convert one parser record into a stable, non-actionable review result."""
    evidence = record if isinstance(record, ProtocolEvidence) else ProtocolEvidence.from_record(record)
    if not isinstance(evidence, ProtocolEvidence):
        raise TypeError("record must be a parser mapping or ProtocolEvidence")
    catalog = catalog if catalog is not None else ProtocolCatalog()
    if not isinstance(catalog, ProtocolCatalog):
        raise TypeError("catalog must be a ProtocolCatalog")
    findings = []
    for dtc in evidence.dtcs:
        entry = catalog.lookup(message_type=evidence.message_type, spn=dtc["spn"])
        findings.append(DiagnosticFinding(
            spn=dtc["spn"], fmi=dtc["fmi"], occurrence_count=dtc["occurrence_count"],
            lamp_status=evidence.lamp_status,
            meaning=entry.meaning if entry else "Unknown (no local catalog definition)",
            catalog_status="known_local" if entry else "unknown",
            confidence="catalog-supported" if entry else "evidence-only",
            evidence_status="validated-parser-record",
        ))
    return StructuredDiagnosticResult(
        source=evidence.source, captured_at=evidence.captured_at,
        raw_payload_hex=evidence.raw_payload_hex,
        provenance=evidence.provenance, message_type=evidence.message_type,
        findings=tuple(findings),
        confidence="catalog-supported" if findings and all(f.catalog_status == "known_local" for f in findings) else "evidence-only",
        evidence_status="validated-parser-record",
        limitations=(
            "This result is a review aid over offline parser evidence only.",
            "Local catalog coverage is incomplete; unknown meanings remain unknown.",
            "No repair, code-state change, safety determination, or live-vehicle verification is inferred.",
        ),
        next_review_questions=(
            "Which module and vehicle context should a technician associate with this evidence?",
            "What documented service test should be reviewed before any decision?",
        ),
    )


DiagnosticWorkflow = build_diagnostic_result

__all__ = ["DiagnosticFinding", "StructuredDiagnosticResult", "DiagnosticWorkflow", "build_diagnostic_result"]
