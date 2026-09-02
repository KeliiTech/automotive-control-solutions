import pytest
from acs_agent import AdjustmentPlan

def test_adjustment_plan_requires_approval_and_verification():
    plan = AdjustmentPlan("vehicle_parameter", "truck-001:idle_limit", "owner requested a controlled proposal", {"from": 1200, "to": 900})
    with pytest.raises(ValueError): plan.record_applied("not approved")
    plan.approve(); plan.record_applied("adapter response captured")
    plan.verify("read-back matches requested value")
    assert plan.as_dict()["state"] == "verified"

def test_adjustment_plan_can_edit_app_documents_without_vehicle_access():
    plan = AdjustmentPlan("document_edit", "knowledge/engine-notes.md", "add reviewed observation", {"append": "voltage check"})
    plan.approve(); plan.record_applied("app workspace write")
    assert plan.state == "applied"
