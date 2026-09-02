import json
from pathlib import Path
from acs_agent import parse_payload, render_evidence_html

def test_rendered_report_contains_decoded_evidence():
    record = parse_payload("01 00 39 30 05 83", message_type="DM1", source="fixture", captured_at="2026-08-31T19:00:00Z")
    page = render_evidence_html(record)
    assert "ACS Diagnostic Evidence" in page
    assert "12345" in page
    assert "clear_capability" in page
