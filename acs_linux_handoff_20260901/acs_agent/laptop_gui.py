"""Dependency-free, loopback-only ACS offline diagnostic review GUI."""
from __future__ import annotations

import html
import json
import secrets
import tempfile
from email import policy
from email.parser import BytesParser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse

from .j1939 import J1939PayloadError, parse_payload
from .report import render_evidence_html
from .workflow import build_diagnostic_result

MAX_UPLOAD_BYTES = 1_048_576
APPROVED_SOURCE_PREFIXES = ("offline-fixture:", "capture:")


class CaptureValidationError(ValueError):
    """Safe, user-facing rejection for an uploaded capture."""


def validate_capture(value: Any) -> dict[str, Any]:
    """Validate the narrow JSON contract before invoking ACS parser APIs."""
    if not isinstance(value, Mapping):
        raise CaptureValidationError("Upload must be a JSON object.")
    required = {"payload", "message_type", "source", "captured_at"}
    missing = sorted(required.difference(value))
    if missing:
        raise CaptureValidationError("Missing required field(s): " + ", ".join(missing) + ".")
    allowed = required | {"pgn", "source_address"}
    unknown = sorted(set(value).difference(allowed))
    if unknown:
        raise CaptureValidationError("Unsupported field(s): " + ", ".join(unknown) + ".")
    source = value["source"]
    if not isinstance(source, str) or not source.strip().lower().startswith(APPROVED_SOURCE_PREFIXES):
        raise CaptureValidationError("Source must identify an approved offline fixture or capture.")
    message_type = value["message_type"]
    if not isinstance(message_type, str) or message_type.strip().upper() not in {"DM1", "DM2"}:
        raise CaptureValidationError("message_type must be DM1 or DM2.")
    payload = value["payload"]
    if not isinstance(payload, (str, bytes)):
        raise CaptureValidationError("payload must be hexadecimal text.")
    if isinstance(payload, str) and len(payload) > MAX_UPLOAD_BYTES:
        raise CaptureValidationError("payload exceeds the safe size limit.")
    for field, low, high in (("pgn", 0, 0x3FFFF), ("source_address", 0, 0xFF)):
        if field in value and value[field] is not None:
            candidate = value[field]
            if isinstance(candidate, bool) or not isinstance(candidate, int) or not low <= candidate <= high:
                raise CaptureValidationError(f"{field} is outside the supported range.")
    try:
        record = parse_payload(
            payload,
            message_type=message_type,
            source=source,
            captured_at=value["captured_at"],
            pgn=value.get("pgn"),
            source_address=value.get("source_address"),
        )
    except (J1939PayloadError, TypeError, ValueError) as exc:
        raise CaptureValidationError(str(exc)) from exc
    return record


def review_capture(value: Any) -> dict[str, Any]:
    """Return parser evidence plus the existing deterministic review result."""
    record = validate_capture(value)
    result = build_diagnostic_result(record)
    findings = [
        {
            "spn": finding.spn,
            "fmi": finding.fmi,
            "occurrence_count": finding.occurrence_count,
            "meaning": finding.meaning,
            "catalog_status": finding.catalog_status,
            "confidence": finding.confidence,
            "lamp_status": dict(finding.lamp_status),
        }
        for finding in result.findings
    ]
    return {
        "record": record,
        "findings": findings,
        "provenance": dict(result.provenance),
        "limitations": list(result.limitations),
        "next_review_questions": list(result.next_review_questions),
        "clear_capability": False,
        "actionable": False,
        "status": "offline / read-only / non-actionable",
    }


def _page(review: Mapping[str, Any] | None = None, error: str | None = None, report_url: str | None = None) -> bytes:
    body = ""
    if error:
        body += f"<section class='error' role='alert'><strong>Review rejected:</strong> {html.escape(error)}</section>"
    if review:
        record = review["record"]
        dtcs = "".join(
            f"<li>SPN {item['spn']} / FMI {item['fmi']} — occurrences {item['occurrence_count']} — {html.escape(item['meaning'])}</li>"
            for item in review["findings"]
        ) or "<li>No DTC records</li>"
        limitations = "".join(f"<li>{html.escape(item)}</li>" for item in review["limitations"])
        body += f"""<section class='card'><h2>Decoded evidence</h2><p><b>Message:</b> {html.escape(record['message_type'])}<br><b>Source:</b> {html.escape(record['source'])}<br><b>Captured:</b> {html.escape(record['captured_at'])}</p><h3>DTC findings</h3><ul>{dtcs}</ul></section><section class='card'><h2>Review boundary</h2><p><b>Status:</b> {html.escape(review['status'])}<br><b>Clear capability:</b> false<br><b>Provenance:</b></p><pre>{html.escape(json.dumps(review['provenance'], indent=2, sort_keys=True))}</pre><h3>Limitations</h3><ul>{limitations}</ul>"""
        if report_url:
            body += f"<p><a class='button' href='{html.escape(report_url)}'>Open HTML evidence report</a></p>"
        body += "</section>"
    document = f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>ACS Laptop Diagnostic Review</title><style>body{{font:16px system-ui;max-width:920px;margin:0 auto;padding:1rem;color:#17202a;background:#f5f7f9}}header,.card{{background:#fff;border:1px solid #ccd6dd;border-radius:10px;padding:1.25rem;margin:1rem 0}}.boundary{{border-left:5px solid #d97706;background:#fff7e6;padding:1rem}}.error{{border-left:5px solid #b91c1c;background:#fee2e2;padding:1rem;margin:1rem 0}}label{{display:block;font-weight:600;margin:.75rem 0 .35rem}}input[type=file]{{display:block;margin-bottom:1rem}}button,.button{{display:inline-block;background:#155e75;color:#fff;border:0;border-radius:6px;padding:.7rem 1rem;text-decoration:none;cursor:pointer}}pre{{white-space:pre-wrap;overflow:auto;background:#f1f5f9;padding:.75rem;border-radius:6px}}small{{color:#475569}}</style></head><body><header><h1>ACS Laptop Diagnostic Review</h1><p class='boundary'><b>Offline and read-only.</b> This page reviews a user-selected approved fixture or capture. It does not connect to a vehicle, call a model or network service, change codes, or execute commands.</p><form method='post' action='/api/review' enctype='multipart/form-data'><label for='capture'>Diagnostic fixture/capture (JSON)</label><input id='capture' name='capture' type='file' accept='.json,application/json' required><button type='submit'>Review evidence</button></form><small>Maximum upload size: 1 MiB. Approved source prefixes: offline-fixture: or capture:.</small></header>{body}</body></html>"""
    return document.encode("utf-8")


def create_server(port: int = 8765) -> ThreadingHTTPServer:
    report_dir = Path(tempfile.mkdtemp(prefix="acs-laptop-gui-"))
    reports: dict[str, Path] = {}

    class Handler(BaseHTTPRequestHandler):
        server_version = "ACSLaptopReview/1.0"

        def _send(self, payload: bytes, status: HTTPStatus = HTTPStatus.OK, content_type: str = "text/html; charset=utf-8") -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path == "/":
                self._send(_page())
                return
            prefix = "/reports/"
            token = path[len(prefix):] if path.startswith(prefix) else ""
            report = reports.get(token) if token and "/" not in token else None
            if report and report.is_file() and report.parent == report_dir:
                self._send(report.read_bytes())
            else:
                self._send(b"Not found", HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8")

        def do_POST(self) -> None:  # noqa: N802
            if urlparse(self.path).path != "/api/review":
                self._send(b"Not found", HTTPStatus.NOT_FOUND, "text/plain; charset=utf-8")
                return
            try:
                length = int(self.headers.get("Content-Length", "-1"))
            except ValueError:
                length = -1
            if length < 0 or length > MAX_UPLOAD_BYTES + 64 * 1024:
                self._send(_page(error="Upload is missing or exceeds the safe size limit."), HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                return
            try:
                body = self.rfile.read(length)
                message = BytesParser(policy=policy.default).parsebytes(
                    b"Content-Type: " + self.headers["Content-Type"].encode("ascii")
                    + b"\r\nMIME-Version: 1.0\r\n\r\n" + body
                )
                fields = [part for part in message.iter_parts() if part.get_param("name", header="content-disposition") == "capture"]
                if len(fields) != 1:
                    raise CaptureValidationError("Select one JSON capture file.")
                decoded: Any = fields[0].get_payload(decode=True)
                raw = decoded if isinstance(decoded, bytes) else (decoded or "").encode("utf-8")
                if len(raw) > MAX_UPLOAD_BYTES:
                    raise CaptureValidationError("Upload exceeds the safe size limit.")
                review = review_capture(json.loads(raw.decode("utf-8")))
                token = secrets.token_urlsafe(16)
                report_path = report_dir / f"{token}.html"
                report_path.write_text(render_evidence_html(review["record"]), encoding="utf-8")
                reports[token] = report_path
                self._send(_page(review, report_url=f"/reports/{token}"))
            except (KeyError, UnicodeDecodeError, json.JSONDecodeError, CaptureValidationError) as exc:
                self._send(_page(error=str(exc)), HTTPStatus.BAD_REQUEST)
            except Exception:
                self._send(_page(error="The upload could not be reviewed safely."), HTTPStatus.BAD_REQUEST)

        def log_message(self, format: str, *args: Any) -> None:
            return

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="ACS loopback-only offline diagnostic review GUI")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    server = create_server(args.port)
    print(f"ACS offline review GUI: http://127.0.0.1:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down ACS offline review GUI.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
