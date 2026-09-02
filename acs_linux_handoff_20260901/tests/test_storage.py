import pytest
from acs_agent import ACSDataStore, ApprovedFileReader, import_text_document

def test_store_persists_vehicle_and_append_only_evidence(tmp_path):
    store = ACSDataStore(tmp_path / "app")
    store.save_vehicle("truck-1", {"make": "unknown"})
    store.append_evidence("ev-1", "truck-1", "scan", {"dtc_count": 1}, "2026-08-31T19:00:00Z")
    store.append_evidence("ev-2", "truck-1", "note", {"text": "voltage observed"}, "2026-08-31T19:01:00Z")
    assert store.get_vehicle("truck-1")["make"] == "unknown"
    assert [item["evidence_id"] for item in store.list_evidence("truck-1")] == ["ev-1", "ev-2"]

def test_import_reads_approved_file_and_indexes_content(tmp_path):
    source = tmp_path / "imports"; source.mkdir(); document = source / "j1939-notes.txt"; document.write_text("PGN 65262 coolant temperature")
    store = ACSDataStore(tmp_path / "app")
    result = import_text_document(ApprovedFileReader([source]), document, store, doc_id="doc-1", title="J1939 notes")
    assert len(result["sha256"]) == 64
    assert store.search_knowledge("coolant temperature")[0]["doc_id"] == "doc-1"
    with pytest.raises(PermissionError): import_text_document(ApprovedFileReader([source]), tmp_path / "outside.txt", store, doc_id="doc-2", title="blocked")
