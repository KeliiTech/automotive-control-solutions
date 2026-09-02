import pytest
from typing import cast

from acs_agent import (
    ACSDataStore,
    OFFLINE_NON_ACTIONABLE,
    build_diagnostic_result,
    parse_payload,
    persist_diagnostic_case,
    summarize_diagnostic_cases,
)


CAPTURED = "2026-08-31T19:00:00Z"


def result_for(message_type="DM1"):
    payload = "01 00 39 30 05 83 FF FF FF FF" if message_type == "DM1" else "00 00 39 30 05 83"
    record = parse_payload(
        payload, message_type=message_type, source="offline-fixture",
        captured_at=CAPTURED, pgn=65226 if message_type == "DM1" else 65227,
        source_address=0,
    )
    return build_diagnostic_result(record)


def test_summary_is_vehicle_scoped_and_deterministic(tmp_path):
    store = ACSDataStore(tmp_path / "app")
    persist_diagnostic_case(store, case_id="first", vehicle_id="truck-1", result=result_for())
    persist_diagnostic_case(store, case_id="second", vehicle_id="truck-1", result=result_for("DM2"))
    persist_diagnostic_case(store, case_id="other", vehicle_id="truck-2", result=result_for())

    summary = summarize_diagnostic_cases(store, vehicle_id=" truck-1 ")

    assert summary.vehicle_id == "truck-1"
    assert summary.case_count == 2
    assert summary.message_type_counts == {"DM1": 1, "DM2": 1}
    assert summary.finding_count == 2
    assert summary.total_findings == 2
    assert summary.occurrence_count == 6
    assert summary.total_occurrences == 6
    assert summary.evidence_status == OFFLINE_NON_ACTIONABLE
    assert summary.actionable is False


def test_empty_summary_has_stable_zero_values(tmp_path):
    summary = summarize_diagnostic_cases(ACSDataStore(tmp_path / "app"), vehicle_id="truck")
    assert summary.case_count == 0
    assert summary.message_type_counts == {}
    assert summary.finding_count == 0
    assert summary.occurrence_count == 0
    assert summary.evidence_status == OFFLINE_NON_ACTIONABLE


def test_summary_output_is_immutable_and_storage_is_unchanged(tmp_path):
    store = ACSDataStore(tmp_path / "app")
    persist_diagnostic_case(store, case_id="case", vehicle_id="truck", result=result_for())
    before = store.list_evidence("truck")
    summary = summarize_diagnostic_cases(store, vehicle_id="truck")

    with pytest.raises(TypeError):
        cast(dict[str, int], summary.message_type_counts)["DM2"] = 1
    assert store.list_evidence("truck") == before


@pytest.mark.parametrize("vehicle_id", ["", " ", "\t"])
def test_blank_vehicle_ids_are_rejected(tmp_path, vehicle_id):
    with pytest.raises(ValueError, match="vehicle_id"):
        summarize_diagnostic_cases(ACSDataStore(tmp_path / "app"), vehicle_id=vehicle_id)