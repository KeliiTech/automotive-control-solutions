import json

import pytest

from acs_agent import (
    AssistantResultError,
    ACSDataStore,
    build_diagnostic_result,
    complete_diagnostic_case,
    context_from_case_review,
    list_diagnostic_cases,
    parse_payload,
    persist_diagnostic_case,
)


CAPTURED = "2026-08-31T19:00:00Z"


def _persisted_case(store):
    record = parse_payload(
        "01 00 39 30 05 83 FF FF FF FF",
        message_type="DM1",
        source="offline-fixture",
        captured_at=CAPTURED,
        pgn=65226,
        source_address=0,
    )
    persist_diagnostic_case(
        store,
        case_id="case-review-1",
        vehicle_id="truck-1",
        result=build_diagnostic_result(record),
    )
    return list_diagnostic_cases(store, vehicle_id="truck-1", case_id="case-review-1")[0]


def _assistant_response(case_id):
    return {
        "case_id": case_id,
        "case_state": "technician_review",
        "safety": {"level": "normal", "reason": "Evidence review only"},
        "confirmed_facts": ["A persisted offline DM1 case was supplied"],
        "likely_causes": [{"cause": "A monitored condition", "confidence": "low"}],
        "required_tests": [{"test": "Review captured evidence", "purpose": "Separate fact from hypothesis"}],
        "missing_information": [],
        "sources": ["diagnostic-case:case-review-1"],
        "limitations": ["Offline evidence only"],
        "next_question": "What additional evidence is available?",
    }


def test_persisted_review_maps_to_assistant_result_context_without_mutation(tmp_path, monkeypatch):
    store = ACSDataStore(tmp_path / "app")
    review = _persisted_case(store)
    before = store.list_evidence("truck-1")
    calls = []

    def fake_complete(context, **kwargs):
        calls.append((context, kwargs))
        return json.dumps(_assistant_response("case-review-1"))

    monkeypatch.setattr("acs_agent.assistant_result.complete", fake_complete)
    result = complete_diagnostic_case(context_from_case_review(review, vehicle_id="truck-1", case_state="technician_review"))

    assert result.context.case_id == review.case_id
    assert result.context.vehicle_id == "truck-1"
    assert result.context.evidence[0]["evidence_id"] == review.evidence_id
    assert result.context.evidence[0]["data"] == review.payload
    assert result.response["case_id"] == review.case_id
    assert calls[0][0]["evidence"][0]["data"] == review.payload
    assert store.list_evidence("truck-1") == before


def test_review_to_assistant_boundary_fails_closed_on_case_identity_mismatch(tmp_path, monkeypatch):
    store = ACSDataStore(tmp_path / "app")
    review = _persisted_case(store)
    monkeypatch.setattr(
        "acs_agent.assistant_result.complete",
        lambda context, **kwargs: json.dumps(_assistant_response("different-case")),
    )

    with pytest.raises(AssistantResultError, match="case_id must match"):
        complete_diagnostic_case(context_from_case_review(review, vehicle_id="truck-1", case_state="technician_review"))


def test_backend_review_payload_maps_to_context_and_rejects_missing_identity_or_actionable_output(monkeypatch):
    backend_review = {
        "case": {
            "case_id": "case_backend_1",
            "vehicle_id": "vehicle_backend_1",
            "case_state": "technician_review",
            "complaint": "Intermittent hesitation under load",
        },
        "responses": [{
            "case_id": "case_backend_1",
            "case_state": "technician_review",
            "safety": {"level": "normal"},
            "confirmed_facts": ["The customer reported hesitation under load"],
            "likely_causes": [],
            "required_tests": [{"test": "Review captured evidence", "purpose": "Separate fact from hypothesis"}],
            "missing_information": [],
            "sources": ["backend-diagnostic-case"],
            "limitations": ["No live vehicle verification"],
            "next_question": "What additional evidence is available?",
            "response_id": "response_backend_1",
            "created_by": "technician_backend_1",
            "created_at": "2026-08-31T19:00:00+00:00",
        }],
        "events": [{"event_type": "response_recorded", "case_id": "case_backend_1"}],
        "evidence_count": 1,
        "evidence_records": [{
            "evidence_id": "evidence_backend_1",
            "category": "customer_report",
            "description": "Hesitation under load",
            "server_timestamp": "2026-08-31T18:59:00+00:00",
        }],
    }

    def context_from_backend_review(payload):
        case = payload["case"]
        return {
            "case_id": case.get("case_id"),
            "vehicle_id": case.get("vehicle_id"),
            "case_state": case.get("case_state"),
            "evidence": [{
                "evidence_id": payload["evidence_records"][0]["evidence_id"],
                "kind": "diagnostic_case_review",
                "data": payload,
            }],
        }

    monkeypatch.setattr(
        "acs_agent.assistant_result.complete",
        lambda context, **kwargs: json.dumps(_assistant_response("case_backend_1")),
    )
    result = complete_diagnostic_case(context_from_backend_review(backend_review))
    assert result.context.case_id == "case_backend_1"
    assert result.context.vehicle_id == "vehicle_backend_1"
    assert result.context.case_state == "technician_review"
    assert result.context.evidence[0]["data"] == backend_review

    missing_identity = json.loads(json.dumps(backend_review))
    del missing_identity["case"]["vehicle_id"]
    with pytest.raises(ValueError, match="vehicle_id"):
        complete_diagnostic_case(context_from_backend_review(missing_identity))

    actionable = json.loads(json.dumps(_assistant_response("case_backend_1")))
    actionable["vehicle_command"] = "clear codes"
    monkeypatch.setattr(
        "acs_agent.assistant_result.complete",
        lambda context, **kwargs: json.dumps(actionable),
    )
    with pytest.raises(AssistantResultError, match="evidence-only"):
        complete_diagnostic_case(context_from_backend_review(backend_review))
