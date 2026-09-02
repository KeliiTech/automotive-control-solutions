import pytest

from acs_agent import ProtocolCatalog, ProtocolCatalogEntry, ProtocolEvidence, parse_payload


def test_catalog_entry_and_lookup_are_local_and_typed():
    entry = ProtocolCatalogEntry("j1939", "dm1", "SPN:12345", "Example pressure signal", "fixture-catalog")
    catalog = ProtocolCatalog([entry])
    assert catalog.lookup(message_type="DM1", spn=12345) == entry
    assert catalog.lookup(message_type="DM1", spn=99999) is None
    assert catalog.entries == (entry,)


@pytest.mark.parametrize("kwargs", [
    {"protocol": "", "message_type": "DM1", "identifier": "SPN:1", "meaning": "x", "source": "fixture"},
    {"protocol": "J1939", "message_type": "DM11", "identifier": "SPN:1", "meaning": "x", "source": "fixture"},
    {"protocol": "J1939", "message_type": "DM1", "identifier": " ", "meaning": "x", "source": "fixture"},
])
def test_catalog_rejects_malformed_entries(kwargs):
    with pytest.raises(ValueError):
        ProtocolCatalogEntry(**kwargs)


def test_evidence_rejects_missing_and_out_of_range_values():
    record = parse_payload("01 00 39 30 05 83", message_type="DM1", source="fixture", captured_at="2026-08-31T19:00:00Z")
    with pytest.raises(ValueError):
        ProtocolEvidence.from_record({**record, "source": ""})
    with pytest.raises(ValueError):
        ProtocolEvidence.from_record({**record, "dtcs": [{**record["dtcs"][0], "fmi": 32}]})
    with pytest.raises(ValueError):
        ProtocolEvidence.from_record({key: value for key, value in record.items() if key != "lamp_status"})
