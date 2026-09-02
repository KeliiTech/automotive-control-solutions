"""ACS-owned, read-only adapter for structured diagnostic assistant results."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Mapping

from .case_review import DiagnosticCaseReview
from .local_model import LocalModelError, complete

_REQUIRED_RESPONSE_KEYS = frozenset(
    {
        "case_id", "case_state", "safety", "confirmed_facts", "likely_causes",
        "required_tests", "missing_information", "sources", "limitations", "next_question",
    }
)
_ALLOWED_STATES = frozenset(
    {"intake", "triage", "evidence_collection", "source_retrieval", "hypothesis",
     "test_plan", "awaiting_results", "refinement", "technician_review", "closed_unresolved"}
)
_ALLOWED_SAFETY = frozenset({"normal", "urgent", "stop_now", "emergency"})
_ALLOWED_SKILLS = frozenset({"customer_safe", "technician", "specialist"})


class AssistantResultError(ValueError):
    """Raised when a model result cannot be accepted as evidence-only output."""


@dataclass(frozen=True)
class DiagnosticCaseContext:
    """Validated, sanitized context supplied to the local model."""

    case_id: str
    vehicle_id: str
    case_state: str
    evidence: tuple[Mapping[str, Any], ...]

    @classmethod
    def from_mapping(cls, value: Any) -> "DiagnosticCaseContext":
        if not isinstance(value, Mapping):
            raise ValueError("diagnostic case context must be an object")
        fields = {}
        for field in ("case_id", "vehicle_id", "case_state"):
            item = value.get(field)
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f"{field} must be a non-blank string")
            fields[field] = item.strip()
        if fields["case_state"] not in _ALLOWED_STATES:
            raise ValueError("case_state is not a valid diagnostic state")
        raw_evidence = value.get("evidence")
        if not isinstance(raw_evidence, (list, tuple)):
            raise ValueError("evidence must be a list")
        evidence = []
        for index, item in enumerate(raw_evidence):
            if not isinstance(item, Mapping):
                raise ValueError(f"evidence[{index}] must be an object")
            evidence_id = item.get("evidence_id")
            if not isinstance(evidence_id, str) or not evidence_id.strip():
                raise ValueError(f"evidence[{index}].evidence_id must be a non-blank string")
            # Copy only JSON-compatible caller data; never pass executable/tool metadata through.
            try:
                copied = json.loads(json.dumps(dict(item), separators=(",", ":")))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"evidence[{index}] must contain JSON-compatible data") from exc
            evidence.append(copied)
        return cls(**fields, evidence=tuple(evidence))

    def as_prompt_context(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "vehicle_id": self.vehicle_id,
            "case_state": self.case_state,
            "evidence": [dict(item) for item in self.evidence],
        }


@dataclass(frozen=True)
class AssistantResult:
    """Validated model output plus its originating case context; never persisted here."""

    context: DiagnosticCaseContext
    response: Mapping[str, Any]


def context_from_case_review(
    review: DiagnosticCaseReview,
    *,
    vehicle_id: str,
    case_state: str,
) -> DiagnosticCaseContext:
    """Adapt one persisted review record into validated model context.

    The review record is read-only and supplies only evidence. Vehicle identity
    and workflow state remain explicit boundary inputs rather than being
    inferred from the persisted diagnostic payload.
    """
    if not isinstance(review, DiagnosticCaseReview):
        raise TypeError("review must be a DiagnosticCaseReview")
    return DiagnosticCaseContext.from_mapping(
        {
            "case_id": review.case_id,
            "vehicle_id": vehicle_id,
            "case_state": case_state,
            "evidence": [
                {
                    "evidence_id": review.evidence_id,
                    "kind": "diagnostic_case",
                    "created_at": review.created_at,
                    "data": review.payload,
                }
            ],
        }
    )


def _text_list(value: Any, field: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise AssistantResultError(f"{field} must contain only text")
    result = [item.strip() for item in value]
    if any(not item for item in result):
        raise AssistantResultError(f"{field} must contain non-empty text")
    return result


def _validate_response(payload: Any, context: DiagnosticCaseContext) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise AssistantResultError("assistant response must be a valid JSON object")
    if set(payload) != _REQUIRED_RESPONSE_KEYS:
        missing = _REQUIRED_RESPONSE_KEYS - set(payload)
        extra = set(payload) - _REQUIRED_RESPONSE_KEYS
        detail = ", ".join(sorted(missing or extra))
        raise AssistantResultError(f"response does not match evidence-only contract: {detail}")
    case_id = payload["case_id"]
    if not isinstance(case_id, str) or not case_id.strip() or case_id.strip() != context.case_id:
        raise AssistantResultError("response case_id must match diagnostic case context")
    state = payload["case_state"]
    if not isinstance(state, str) or state.strip() not in _ALLOWED_STATES:
        raise AssistantResultError("response case_state must be evidence-only diagnostic state")
    safety = payload["safety"]
    if not isinstance(safety, Mapping) or set(safety) - {"level", "reason", "drive_recommendation"}:
        raise AssistantResultError("response safety does not match evidence-only contract")
    level = safety.get("level")
    if not isinstance(level, str) or level.strip() not in _ALLOWED_SAFETY:
        raise AssistantResultError("response safety.level is invalid")
    normalized_safety = {"level": level.strip()}
    for key in ("reason", "drive_recommendation"):
        if key in safety:
            if not isinstance(safety[key], str) or not safety[key].strip():
                raise AssistantResultError(f"response safety.{key} must contain non-empty text")
            normalized_safety[key] = safety[key].strip()
    normalized = {"case_id": context.case_id, "case_state": state.strip(), "safety": normalized_safety}
    for key in ("confirmed_facts", "missing_information", "sources", "limitations"):
        normalized[key] = _text_list(payload[key], key)
    causes = payload["likely_causes"]
    if not isinstance(causes, list):
        raise AssistantResultError("likely_causes must be a list")
    normalized["likely_causes"] = []
    for cause in causes:
        if not isinstance(cause, Mapping) or set(cause) - {"cause", "confidence", "supporting_evidence", "contradicting_evidence", "citations"}:
            raise AssistantResultError("likely causes do not match evidence-only contract")
        text, confidence = cause.get("cause"), cause.get("confidence")
        if not isinstance(text, str) or not text.strip() or not isinstance(confidence, str) or confidence.strip() not in {"low", "medium", "high"}:
            raise AssistantResultError("likely causes must contain text fields and low, medium, or high confidence")
        normalized["likely_causes"].append({
            "cause": text.strip(), "confidence": confidence.strip(),
            "supporting_evidence": _text_list(cause.get("supporting_evidence", []), "likely_causes.supporting_evidence"),
            "contradicting_evidence": _text_list(cause.get("contradicting_evidence", []), "likely_causes.contradicting_evidence"),
            "citations": _text_list(cause.get("citations", []), "likely_causes.citations"),
        })
    tests = payload["required_tests"]
    if not isinstance(tests, list):
        raise AssistantResultError("required_tests must be a list")
    normalized["required_tests"] = []
    for test in tests:
        if not isinstance(test, Mapping) or set(test) - {"test", "purpose", "required_skill", "safety_constraints", "expected_results"}:
            raise AssistantResultError("required tests do not match evidence-only contract")
        if not isinstance(test.get("test"), str) or not test["test"].strip() or not isinstance(test.get("purpose"), str) or not test["purpose"].strip():
            raise AssistantResultError("each required test needs text test and purpose")
        skill = test.get("required_skill", "customer_safe")
        if not isinstance(skill, str) or skill.strip() not in _ALLOWED_SKILLS:
            raise AssistantResultError("required_skill is invalid")
        normalized["required_tests"].append({
            "test": test["test"].strip(), "purpose": test["purpose"].strip(), "required_skill": skill.strip(),
            "safety_constraints": _text_list(test.get("safety_constraints", []), "required_tests.safety_constraints"),
            "expected_results": _text_list(test.get("expected_results", []), "required_tests.expected_results"),
        })
    question = payload["next_question"]
    if not isinstance(question, str):
        raise AssistantResultError("next_question must be text")
    normalized["next_question"] = question.strip()
    return normalized


def complete_diagnostic_case(context: Mapping[str, Any] | DiagnosticCaseContext, **kwargs: Any) -> AssistantResult:
    """Call the resolved local model once and return only validated read-only output."""
    validated = context if isinstance(context, DiagnosticCaseContext) else DiagnosticCaseContext.from_mapping(context)
    try:
        raw = complete(validated.as_prompt_context(), **kwargs)
        payload = json.loads(raw)
    except LocalModelError:
        raise
    except (TypeError, json.JSONDecodeError) as exc:
        raise AssistantResultError("assistant response must be valid JSON object") from exc
    return AssistantResult(validated, _validate_response(payload, validated))


__all__ = [
    "AssistantResult", "AssistantResultError", "DiagnosticCaseContext",
    "complete_diagnostic_case", "context_from_case_review",
]
