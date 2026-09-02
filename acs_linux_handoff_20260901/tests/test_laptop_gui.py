import json
import re
import threading
import urllib.error
import urllib.request
import uuid

import pytest

from acs_agent.laptop_gui import (
    MAX_UPLOAD_BYTES,
    CaptureValidationError,
    create_server,
    review_capture,
    validate_capture,
)


VALID = {
    "message_type": "DM1",
    "payload": "01 00 39 30 05 83 FF FF FF FF",
    "source": "offline-fixture:dm1-basic",
    "captured_at": "2026-08-31T19:00:00Z",
    "pgn": 65226,
    "source_address": 0,
}


def multipart(payload: bytes) -> tuple[bytes, str]:
    boundary = "----acs-test-" + uuid.uuid4().hex
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"capture\"; filename=\"capture.json\"\r\n"
        "Content-Type: application/json\r\n\r\n"
    ).encode() + payload + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def post(server, value):
    body, content_type = multipart(json.dumps(value).encode())
    request = urllib.request.Request(
        f"http://127.0.0.1:{server.server_port}/api/review",
        data=body,
        headers={"Content-Type": content_type},
    )
    return urllib.request.urlopen(request)


def test_initial_page_states_offline_read_only_boundary():
    server = create_server(0)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        page = urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/").read().decode()
        assert "Offline and read-only" in page
        assert "type='file'" in page
        assert "/api/review" in page
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


def test_valid_fixture_decodes_dtc_and_provenance():
    review = review_capture(VALID)
    assert review["findings"][0]["spn"] == 12345
    assert review["findings"][0]["fmi"] == 5
    assert review["provenance"]["source"] == VALID["source"]
    assert review["clear_capability"] is False
    assert review["actionable"] is False


@pytest.mark.parametrize(
    "value, message",
    [
        ({**VALID, "source": "host-file:/etc/passwd"}, "approved"),
        ({**VALID, "message_type": "DM3"}, "message_type"),
        ({**VALID, "payload": "not hex"}, "valid complete-byte"),
        ({"payload": VALID["payload"]}, "Missing required"),
    ],
)
def test_malformed_or_unapproved_input_is_rejected(value, message):
    with pytest.raises(CaptureValidationError, match=message):
        validate_capture(value)


def test_oversized_payload_is_rejected_without_parser_call():
    with pytest.raises(CaptureValidationError, match="safe size"):
        validate_capture({**VALID, "payload": "AA" * (MAX_UPLOAD_BYTES + 1)})


def test_http_review_and_report_link_are_loopback_and_read_only():
    server = create_server(0)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        response = post(server, VALID)
        page = response.read().decode()
        assert "SPN 12345" in page
        assert "offline / read-only / non-actionable" in page
        marker = "/reports/"
        report_match = re.search(r"/reports/[^']+", page)
        assert report_match is not None
        report_path = marker + report_match.group(0).split(marker, 1)[1]
        report_url = f"http://127.0.0.1:{server.server_port}{report_path}"
        report = urllib.request.urlopen(report_url).read().decode()
        assert "ACS Diagnostic Evidence" in report
        assert "12345" in report
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/reports/../etc/passwd")
        assert exc.value.code == 404
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
