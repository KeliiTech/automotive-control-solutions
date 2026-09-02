import json
from typing import cast

import pytest

from acs_agent import (
    ACSDataStore,
    CASE_KIND,

    StructuredDiagnosticResult,
    build_diagnostic_result,
    parse_payload,
    persist_diagnostic_case,
)


CAPTURED = "2026-08-31T19:00:00Z"


def result_for(message_type="DM1"):
    record = parse_payload(
        "01 00 39 30 05 83 FF FF FF FF" if message_type == "DM1" else "00 00 39 30 05 83",
        message_type=message_type,
        source="offline-fixture",
        captured_at=CAPTURED,
        pgn=65226 if message_type == "DM1" else 65227,
        source_address=0,
    )
    return build_diagnostic_result(record)


def test_dm1_case_is_append_only_and_exactly_read_back(tmp_path):
    store = ACSDataStore(tmp_path / "app")
    stored = persist_diagnostic_case(
        store, case_id="case-dm1", vehicle_id="truck-1", result=result_for()
    )
    assert stored["evidence_id"] == "diagnostic-case:case-dm1"
    assert stored["kind"] == CASE_KIND
    assert stored["data"]["case_id"] == "case-dm1"
    assert stored["data"]["provenance"]["pgn"] == 65226
    assert stored["data"]["raw_payload"] == "010039300583FFFFFFFF"
    assert store.list_evidence("truck-1") == [stored]


def test_dm2_case_preserves_provenance_and_all_contract_fields(tmp_path):
    result = result_for("DM2")
    store = ACSDataStore(tmp_path / "app")
    stored = persist_diagnostic_case(store, case_id="case-dm2", vehicle_id="truck-2", result=result)
    assert stored["data"] == {
        "case_id": "case-dm2", "source": "offline-fixture", "captured_at": CAPTURED,
        "raw_payload": "000039300583", "message_type": "DM2",
        "findings": [{
            "spn": 12345, "fmi": 5, "occurrence_count": 3,
            "lamp_status": {"byte_0": {"mil": 0, "rsl": 0, "awl": 0, "pl": 0}, "byte_1": {"mil": 0, "rsl": 0, "awl": 0, "pl": 0}},
            "meaning": "Unknown (no local catalog definition)", "catalog_status": "unknown",
            "confidence": "evidence-only", "evidence_status": "validated-parser-record",
        }],
        "confidence": "evidence-only", "evidence_status": "validated-parser-record",
        "limitations": list(result.limitations), "review_questions": list(result.next_review_questions),
        "provenance": dict(result.provenance),
    }


def test_serialization_is_deterministic_and_duplicate_is_rejected(tmp_path):
    store = ACSDataStore(tmp_path / "app")
    first = persist_diagnostic_case(store, case_id="same", vehicle_id="truck", result=result_for())
    second_result = result_for()
    second_payload = persist_diagnostic_case(store, case_id="other", vehicle_id="truck", result=second_result)["data"]
    first_without_id = {key: value for key, value in first["data"].items() if key != "case_id"}
    second_without_id = {key: value for key, value in second_payload.items() if key != "case_id"}
    assert json.dumps(first_without_id, sort_keys=True, separators=(",", ":")) == json.dumps(second_without_id, sort_keys=True, separators=(",", ":"))
    with pytest.raises(ValueError, match="already exists"):
        persist_diagnostic_case(store, case_id="same", vehicle_id="truck", result=result_for())


@pytest.mark.parametrize("case_id, vehicle_id", [("", "truck"), (" ", "truck"), ("case", ""), ("case", " ")])
def test_blank_ids_are_rejected(tmp_path, case_id, vehicle_id):
    with pytest.raises(ValueError):
        persist_diagnostic_case(ACSDataStore(tmp_path / "app"), case_id=case_id, vehicle_id=vehicle_id, result=result_for())


def test_wrong_type_and_malformed_timestamp_are_rejected(tmp_path):
    store = ACSDataStore(tmp_path / "app")
    with pytest.raises(TypeError):
        persist_diagnostic_case(store, case_id="case", vehicle_id="truck", result=cast(StructuredDiagnosticResult, {}))
    invalid = StructuredDiagnosticResult(
        source="fixture", captured_at="not-a-time", raw_payload_hex="00", provenance={}, message_type="DM1",
        findings=(), confidence="evidence-only", evidence_status="validated", limitations=(), next_review_questions=(),
    )
    with pytest.raises(ValueError, match="captured_at"):
        persist_diagnostic_case(store, case_id="case", vehicle_id="truck", result=invalid)


def test_actionable_boundary_is_rejected(tmp_path):
    class ActionableResult(StructuredDiagnosticResult):
        @property
        def actionable(self):
            return True

    base = result_for()
    actionable = ActionableResult(**base.__dict__)
    with pytest.raises(ValueError, match="actionable"):
        persist_diagnostic_case(ACSDataStore(tmp_path / "app"), case_id="case", vehicle_id="truck", result=actionable)
