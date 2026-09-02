import json

import pytest

from acs_agent.assistant_result import (
    DiagnosticCaseContext,
    AssistantResultError,
    complete_diagnostic_case,
)


CONTEXT = {
    "case_id": "case-1",
    "vehicle_id": "vehicle-1",
    "case_state": "hypothesis",
    "evidence": [{"evidence_id": "diagnostic-case:case-1", "kind": "diagnostic_case"}],
}


def response_payload():
    return {
        "case_id": "case-1",
        "case_state": "hypothesis",
        "safety": {"level": "normal"},
        "confirmed_facts": ["DM1 evidence was supplied"],
        "likely_causes": [{"cause": "A monitored condition", "confidence": "low"}],
        "required_tests": [{"test": "Review the captured evidence", "purpose": "Separate fact from hypothesis"}],
        "missing_information": [],
        "sources": ["diagnostic-case:case-1"],
        "limitations": ["Offline evidence only"],
        "next_question": "What additional evidence is available?",
    }


def test_validated_context_calls_local_model_and_returns_normalized_contract(monkeypatch):
    calls = []

    def fake_complete(context, **kwargs):
        calls.append((context, kwargs))
        return json.dumps(response_payload())

    monkeypatch.setattr("acs_agent.assistant_result.complete", fake_complete)
    result = complete_diagnostic_case(CONTEXT, endpoint="http://127.0.0.1:8080/v1/chat/completions")

    assert isinstance(result.context, DiagnosticCaseContext)
    assert result.response["case_id"] == "case-1"
    assert result.response["likely_causes"][0]["confidence"] == "low"
    assert calls == [(
        {"case_id": "case-1", "vehicle_id": "vehicle-1", "case_state": "hypothesis", "evidence": CONTEXT["evidence"]},
        {"endpoint": "http://127.0.0.1:8080/v1/chat/completions"},
    )]


def test_invalid_model_json_is_fail_closed(monkeypatch):
    monkeypatch.setattr("acs_agent.assistant_result.complete", lambda context, **kwargs: "not-json")

    with pytest.raises(AssistantResultError, match="valid JSON object"):
        complete_diagnostic_case(CONTEXT)


def test_contract_rejects_actionable_or_unknown_response_fields(monkeypatch):
    payload = response_payload()
    payload["case_state"] = "resolved"
    payload["vehicle_command"] = "clear codes"
    monkeypatch.setattr("acs_agent.assistant_result.complete", lambda context, **kwargs: json.dumps(payload))

    with pytest.raises(AssistantResultError, match="evidence-only"):
        complete_diagnostic_case(CONTEXT)


def test_invalid_context_is_rejected_before_model_call(monkeypatch):
    called = False

    def fake_complete(*args, **kwargs):
        nonlocal called
        called = True
        return "{}"

    monkeypatch.setattr("acs_agent.assistant_result.complete", fake_complete)
    with pytest.raises(ValueError, match="vehicle_id"):
        complete_diagnostic_case({**CONTEXT, "vehicle_id": " "})
    assert called is False
