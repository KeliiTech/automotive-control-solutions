import pytest
from acs_agent import (
    ACSAgent, AgentProfile, AppSandbox, AppWorkspace, ApprovedFileReader, CapabilityDenied,
    DiagnosticEvidenceLedger, FileAccessDenied, J1939PayloadError, ProfileStore,
    SandboxPolicy, ToolRegistry, parse_payload,
)

def test_dm1_parser_preserves_evidence_and_decodes_dtc():
    record = parse_payload("01 00 39 30 05 83 FF FF FF FF", message_type="dm1", source="fixture", captured_at="2026-08-31T19:00:00Z", pgn=65226, source_address=0)
    assert record["message_type"] == "DM1"
    assert record["raw_payload_hex"] == "010039300583FFFFFFFF"
    assert record["dtcs"][0]["spn"] == 12345
    assert record["clear_capability"] is False

def test_parser_rejects_partial_record_and_unknown_message():
    with pytest.raises(J1939PayloadError): parse_payload("00 00 01", message_type="DM1", source="fixture", captured_at="2026-08-31T19:00:00Z")
    with pytest.raises(J1939PayloadError): parse_payload("00 00", message_type="DM11", source="fixture", captured_at="2026-08-31T19:00:00Z")

def test_ledger_is_append_only_to_callers():
    ledger = DiagnosticEvidenceLedger()
    record = parse_payload("00 00 FF FF FF FF", message_type="DM1", source="fixture", captured_at="2026-08-31T19:00:00Z")
    returned = ledger.append(record); returned["dtcs"].append({"spn": 999})
    assert ledger.records()[0]["dtcs"] == []

def test_profile_and_tool_registry_are_user_specific():
    registry = ToolRegistry(); registry.register("read_fixture", lambda value: value + 1)
    agent = ACSAgent(AgentProfile("sister", preferences={"detail": "technician"}, enabled_tools={"read_fixture"}), registry)
    assert agent.tool_catalog() == ["read_fixture"]
    assert registry.call("read_fixture", value=4) == 5
    assert agent.safety_policy["dtc_clear"] is False

def test_sandbox_denies_system_and_vehicle_capabilities_by_default():
    sandbox = AppSandbox()
    sandbox.register("read_case", "app_case_read", lambda: "ok")
    sandbox.register("clear_dtc", "dtc_clear", lambda: "bad")
    with pytest.raises(CapabilityDenied): sandbox.invoke("clear_dtc")
    with pytest.raises(CapabilityDenied): sandbox.invoke("read_case")

def test_sandbox_allows_only_explicit_application_capability():
    sandbox = AppSandbox(SandboxPolicy({"app_case_read"}))
    sandbox.register("read_case", "app_case_read", lambda: "ok")
    assert sandbox.invoke("read_case") == "ok"

def test_profile_store_is_app_scoped_and_user_bound(tmp_path):
    store = ProfileStore(tmp_path)
    profile = {"user_id": "sister", "preferences": {"detail": "technician"}, "vehicles": {}, "skills": [], "memory": []}
    store.save(profile)
    assert store.load("sister")["preferences"]["detail"] == "technician"
    with pytest.raises(ValueError): store.load("different-user")

def test_file_reader_is_read_only_and_root_scoped(tmp_path):
    source = tmp_path / "source"; source.mkdir(); file = source / "scan.json"; file.write_text('{"ok":true}')
    reader = ApprovedFileReader([source])
    assert reader.read_text(file) == '{"ok":true}'
    assert "scan.json" in reader.list_files()
    with pytest.raises(FileAccessDenied): reader.read_text(tmp_path / "outside.txt")
