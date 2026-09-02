import pytest

from acs_agent import (
    ACSDataStore,
    DiagnosticCaseReview,
    build_diagnostic_result,
    list_diagnostic_cases,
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


def test_vehicle_scoped_review_preserves_payload_and_provenance(tmp_path):
    store = ACSDataStore(tmp_path / "app")
    persist_diagnostic_case(store, case_id="first", vehicle_id="truck-1", result=result_for())
    persist_diagnostic_case(store, case_id="second", vehicle_id="truck-1", result=result_for("DM2"))
    persist_diagnostic_case(store, case_id="other-truck", vehicle_id="truck-2", result=result_for())

    records = list_diagnostic_cases(store, vehicle_id="truck-1")
    stored = store.list_evidence("truck-1")

    assert all(isinstance(record, DiagnosticCaseReview) for record in records)
    assert [record.evidence_id for record in records] == [
        "diagnostic-case:first", "diagnostic-case:second"
    ]
    assert [record.case_id for record in records] == ["first", "second"]
    assert [record.payload for record in records] == [item["data"] for item in stored]
    assert records[0].payload["provenance"]["pgn"] == 65226
    assert records[1].payload["provenance"]["pgn"] == 65227


def test_exact_case_filter_and_missing_case_are_deterministic(tmp_path):
    store = ACSDataStore(tmp_path / "app")
    persist_diagnostic_case(store, case_id="one", vehicle_id="truck", result=result_for())
    persist_diagnostic_case(store, case_id="two", vehicle_id="truck", result=result_for("DM2"))

    assert [item.case_id for item in list_diagnostic_cases(store, vehicle_id="truck", case_id="two")] == ["two"]
    assert list_diagnostic_cases(store, vehicle_id="truck", case_id="missing") == []


def test_non_case_evidence_is_excluded_and_results_are_copied(tmp_path):
    store = ACSDataStore(tmp_path / "app")
    store.append_evidence("note", "truck", "technician_note", {"case_id": "note"}, CAPTURED)
    persist_diagnostic_case(store, case_id="case", vehicle_id="truck", result=result_for())
    before = store.list_evidence("truck")
    records = list_diagnostic_cases(store, vehicle_id="truck")
    records[0].payload["source"] = "caller-mutated"

    assert [item.case_id for item in records] == ["case"]
    assert store.list_evidence("truck") == before


@pytest.mark.parametrize("vehicle_id, case_id", [("", None), (" ", None), ("truck", ""), ("truck", " ")])
def test_blank_ids_are_rejected(tmp_path, vehicle_id, case_id):
    with pytest.raises(ValueError):
        list_diagnostic_cases(ACSDataStore(tmp_path / "app"), vehicle_id=vehicle_id, case_id=case_id)
