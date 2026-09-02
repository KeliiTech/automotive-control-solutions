"""Dependency-free HTML view for validated ACS evidence."""
from __future__ import annotations
import html, json
from typing import Any

def render_evidence_html(record: dict[str, Any]) -> str:
    dtcs = "".join(f"<li>SPN {html.escape(str(d['spn']))} / FMI {html.escape(str(d['fmi']))} — occurrences {html.escape(str(d['occurrence_count']))}</li>" for d in record.get("dtcs", [])) or "<li>No DTC records</li>"
    payload = html.escape(json.dumps(record, indent=2, sort_keys=True))
    return f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>ACS Diagnostic Evidence</title><style>body{{font:16px system-ui;max-width:900px;margin:2rem auto;padding:0 1rem;color:#17202a}}.card{{border:1px solid #ccd6dd;border-radius:8px;padding:1rem;margin:1rem 0}}.warning{{background:#fff4d6}}pre{{white-space:pre-wrap;overflow:auto}}</style></head><body><h1>ACS Diagnostic Evidence</h1><div class='card'><b>Message:</b> {html.escape(record['message_type'])}<br><b>Source:</b> {html.escape(record['source'])}<br><b>Captured:</b> {html.escape(record['captured_at'])}</div><div class='card'><h2>Decoded DTCs</h2><ul>{dtcs}</ul><p><b>Clear capability:</b> {html.escape(str(record['clear_capability']))}</p></div><div class='card warning'><b>Boundary:</b> transport reassembly, live vehicle access, and code clearing are not included in this evidence view.</div><details><summary>Raw validated record</summary><pre>{payload}</pre></details></body></html>"""
