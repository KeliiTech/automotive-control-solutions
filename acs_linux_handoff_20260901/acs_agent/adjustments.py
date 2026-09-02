"""Auditable adjustment plans for documents and future vehicle controls."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any

VALID_KINDS = frozenset({"document_edit", "knowledge_update", "vehicle_parameter", "vehicle_command"})
VALID_STATES = frozenset({"draft", "approved", "applied", "verified", "rejected"})

@dataclass
class AdjustmentPlan:
    kind: str
    target: str
    rationale: str
    changes: dict[str, Any]
    state: str = "draft"
    evidence: list[str] = field(default_factory=list)
    def __post_init__(self) -> None:
        if self.kind not in VALID_KINDS: raise ValueError("unsupported adjustment kind")
        if self.state not in VALID_STATES: raise ValueError("unsupported adjustment state")
        if not self.target.strip() or not self.rationale.strip(): raise ValueError("target and rationale are required")
        if not isinstance(self.changes, dict) or not self.changes: raise ValueError("changes must be a non-empty object")
    def approve(self) -> None:
        if self.state != "draft": raise ValueError("only draft plans can be approved")
        self.state = "approved"
    def record_applied(self, evidence: str) -> None:
        if self.state != "approved": raise ValueError("only approved plans can be applied")
        if not evidence.strip(): raise ValueError("application evidence is required")
        self.evidence.append(evidence.strip()); self.state = "applied"
    def verify(self, evidence: str) -> None:
        if self.state != "applied": raise ValueError("only applied plans can be verified")
        if not evidence.strip(): raise ValueError("verification evidence is required")
        self.evidence.append(evidence.strip()); self.state = "verified"
    def reject(self) -> None:
        if self.state not in {"draft", "approved"}: raise ValueError("plan cannot be rejected now")
        self.state = "rejected"
    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "target": self.target.strip(), "rationale": self.rationale.strip(), "changes": dict(self.changes), "state": self.state, "evidence": list(self.evidence)}
