"""Tests for the ACS Tuner Console (09_TUNER/ui/server.py).

Run with the project venv:  .venv/bin/python -m pytest tests/test_ui_server.py -q
Dump-dependent tests skip cleanly when the preserved dump copy is absent.
The server itself is standard-library only; these tests drive it over
real HTTP on an ephemeral port.
"""
import importlib.util
import json
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

TUNER = Path(__file__).resolve().parents[1]
DUMP_PATH = TUNER / "work" / "dump" / "Stock_Dump_55543455_ORIGINAL.bin"
needs_dump = pytest.mark.skipif(not DUMP_PATH.exists(),
                                reason="dump copy not present")

_spec = importlib.util.spec_from_file_location(
    "acs_ui_server", TUNER / "ui" / "server.py")
ui = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ui)


@pytest.fixture(scope="module")
def server():
    httpd = ui.make_server("127.0.0.1", 0)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{port}"
    httpd.shutdown()


def _get(base, path):
    with urllib.request.urlopen(base + path, timeout=30) as r:
        return r.status, r.read()


def _post(base, path, obj):
    req = urllib.request.Request(
        base + path, data=json.dumps(obj).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def _post_multipart(base, path, filename, data):
    boundary = "----acsuitest"
    body = (f"--{boundary}\r\n".encode()
            + f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode()
            + b"Content-Type: application/octet-stream\r\n\r\n"
            + data + f"\r\n--{boundary}--\r\n".encode())
    req = urllib.request.Request(
        base + path, data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def test_index_and_assets_served(server):
    status, body = _get(server, "/")
    assert status == 200
    assert b"ACS Tuner Console" in body
    for asset in ("/style.css", "/app.js"):
        status, _ = _get(server, asset)
        assert status == 200


def test_state_and_pack_selection(server):
    _, body = _get(server, "/api/state")
    st = json.loads(body)
    assert "pack" in st
    expected = ui.load_pack()
    assert st["pack"]["settings"] == len(expected["addresses"])
    assert st["pack"]["areas"] == len(expected["regions"]) == 4


def test_definitions_search_and_paging(server):
    _, body = _get(server, "/api/definitions?limit=3")
    r = json.loads(body)
    assert r["pack"]["areas_total"] == 4
    assert len(r["entries"]) == 3
    assert r["total"] >= 4
    _, body = _get(server, "/api/definitions?q=winols")
    r = json.loads(body)
    assert r["total"] >= 1
    assert all(e["type"] == "area" for e in r["entries"])


def test_transport_status_locks_real_transports(server):
    _, body = _get(server, "/api/transport/status")
    r = json.loads(body)
    by_id = {t["id"]: t for t in r["transports"]}
    assert by_id["simulator"]["state"] == "ready"
    for locked in ("j2534", "rp1210", "xcp"):
        assert by_id[locked]["state"] == "locked"


def test_elm_probe_locked_without_safety_checks(server):
    r = _post(server, "/api/transport/elm-probe",
              {"mode": "wifi", "host": "192.0.2.1", "checks": {}, "pids": []})
    assert r["locked"] is True
    assert len(r["missing"]) == 3


def test_upload_and_unverified_file_refused_in_tune(server):
    r = _post_multipart(server, "/api/upload", "tiny.bin", b"\x00" * 2048)
    assert r["ok"] is True
    ident = _post(server, "/api/identify", {})
    assert ident["ok"] is True
    assert ident["checksum"]["status"] == "UNVERIFIED"
    apply = _post(server, "/api/tune/apply",
                  {"address": "0x10", "index": 0, "value": "1234",
                   "fix_safety": True})
    assert apply["refused"] is True
    _, body = _get(server, "/api/tune/state")
    assert json.loads(body)["has_working_copy"] is False


@needs_dump
def test_open_identify_sim_and_tune_cycle(server):
    r = _post(server, "/api/open", {"path": str(DUMP_PATH)})
    assert r["ok"] is True
    ident = _post(server, "/api/identify", {})
    assert ident["ok"] is True
    assert "E98" in ident["identity"]["family"]
    assert ident["checksum"]["status"] == "VERIFIED"
    assert ident["segments"] and all(s["ok"] for s in ident["segments"])

    sim = _post(server, "/api/transport/sim-demo", {})
    assert sim["ok"] is True and sim["mode"] == "SIMULATOR"
    assert sim["readback_matches"] is True

    # first definition area start is inside the System segment (CLI demo
    # used 0x404C4); read the current value, change it by one.
    _, body = _get(server, "/api/definitions?limit=1")
    area_start = json.loads(body)["entries"][0]["start"]
    _, body = _get(server, f"/api/entry?address={area_start}")
    current = json.loads(body)["values_current"][0]
    new_value = (current + 1) % 65536

    refused = _post(server, "/api/tune/apply",
                    {"address": hex(area_start), "index": 0,
                     "value": str(new_value), "fix_safety": False})
    assert refused["refused"] is True
    _, body = _get(server, "/api/tune/state")
    assert json.loads(body)["has_working_copy"] is False

    saved = _post(server, "/api/tune/apply",
                  {"address": hex(area_start), "index": 0,
                   "value": str(new_value), "fix_safety": True})
    assert saved["refused"] is False
    assert saved["after"]["status"] == "VERIFIED"
    _, body = _get(server, "/api/tune/state")
    ts = json.loads(body)
    assert ts["has_working_copy"] is True
    assert ts["checksum"]["status"] == "VERIFIED"

    reset = _post(server, "/api/tune/reset", {})
    assert reset["ok"] is True
    _, body = _get(server, "/api/tune/state")
    assert json.loads(body)["has_working_copy"] is False
