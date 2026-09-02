from acs_agent import ProtocolCatalog, ProtocolCatalogEntry, build_diagnostic_result, parse_payload


DM1 = "01 00 39 30 05 83 FF FF FF FF"


def test_dm1_workflow_preserves_provenance_and_finding_fields():
    record = parse_payload(DM1, message_type="DM1", source="offline-fixture", captured_at="2026-08-31T19:00:00Z", pgn=65226, source_address=0)
    result = build_diagnostic_result(record, catalog=ProtocolCatalog([
        ProtocolCatalogEntry("J1939", "DM1", "SPN:12345", "Example signal", "local fixture")
    ]))
    assert result.source == "offline-fixture"
    assert result.captured_at == "2026-08-31T19:00:00Z"
    assert result.raw_payload_hex == "010039300583FFFFFFFF"
    assert result.provenance["pgn"] == 65226
    assert result.findings[0].spn == 12345
    assert result.findings[0].fmi == 5
    assert result.findings[0].occurrence_count == 3
    assert result.findings[0].lamp_status["byte_0"]["mil"] == 1
    assert result.actionable is False
    assert any("unknown" in item.lower() for item in result.limitations)


def test_unknown_spn_is_explicit_and_dm2_is_supported():
    record = parse_payload("00 00 39 30 05 83", message_type="DM2", source="fixture", captured_at="2026-08-31T19:00:00Z")
    result = build_diagnostic_result(record)
    assert result.message_type == "DM2"
    assert result.findings[0].catalog_status == "unknown"
    assert result.findings[0].meaning.startswith("Unknown")
    assert result.confidence == "evidence-only"


def test_workflow_is_deterministic_and_does_not_make_vehicle_claims():
    record = parse_payload(DM1, message_type="DM1", source="fixture", captured_at="2026-08-31T19:00:00Z")
    first = build_diagnostic_result(record)
    second = build_diagnostic_result(record)
    assert first == second
    combined = " ".join(first.limitations).lower()
    assert "inferred" in combined or "verification" in combined
    assert first.actionable is False
