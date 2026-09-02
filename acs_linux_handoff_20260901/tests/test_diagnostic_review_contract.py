import copy

import pytest

from acs_agent.diagnostic_review_contract import (
    DIAGNOSTIC_CASE_REVIEW_V1,
    diagnostic_case_review_from_payload,
)


def test_v1_backend_shaped_fixture_is_accepted_for_context_boundary():
    review = diagnostic_case_review_from_payload(DIAGNOSTIC_CASE_REVIEW_V1)

    assert review.case_id == "case-contract-1"
    assert review.evidence_id == "evidence-contract-1"
    assert review.created_at == "2026-08-31T19:00:00+00:00"
    assert review.payload == DIAGNOSTIC_CASE_REVIEW_V1


@pytest.mark.parametrize("missing_path", [("case", "case_id"), ("case", "vehicle_id"), ("evidence_records", 0, "evidence_id")])
def test_missing_identity_is_rejected_closed(missing_path):
    payload = copy.deepcopy(DIAGNOSTIC_CASE_REVIEW_V1)
    target = payload
    for part in missing_path[:-1]:
        target = target[part]
    del target[missing_path[-1]]

    with pytest.raises(ValueError, match="identity"):
        diagnostic_case_review_from_payload(payload)


def test_unsupported_fields_are_rejected_closed():
    payload = copy.deepcopy(DIAGNOSTIC_CASE_REVIEW_V1)
    payload["case"]["customer_id"] = "must-not-cross-boundary"

    with pytest.raises(ValueError, match="unsupported field"):
        diagnostic_case_review_from_payload(payload)


def test_unsupported_schema_version_is_rejected_closed():
    payload = copy.deepcopy(DIAGNOSTIC_CASE_REVIEW_V1)
    payload["schema_version"] = "diagnostic-case-review/v2"

    with pytest.raises(ValueError, match="schema_version"):
        diagnostic_case_review_from_payload(payload)
