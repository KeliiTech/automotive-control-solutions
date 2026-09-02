import hashlib
import json

import pytest

from acs_agent import ApprovedFileReader, HeartbeatIntakeError, intake_heartbeat_session


def _write_session(session_dir, *, manifest=None, events=None):
    session_dir.mkdir()
    manifest = manifest or {
        "schema_version": 1,
        "created": "2026-08-05T09:15:30Z",
        "mode": "read_only_host_observer",
        "captures": ["usb_pnp_metadata"],
        "does_not_capture": [
            "vehicle_bus_payloads",
            "usb_payloads",
            "serial_payloads",
            "j2534_api_calls",
            "named_pipe_payloads",
            "credentials",
            "license_tokens",
            "process_command_lines",
            "process_modules",
        ],
        "does_not_transmit": True,
    }
    events = events or [
        {
            "timestamp": "2026-08-05T09:15:30Z",
            "category": "session",
            "action": "started",
            "data": {"capture_scope": "host_metadata_only"},
        },
        {
            "timestamp": "2026-08-05T09:15:31Z",
            "category": "heartbeat",
            "action": "alive",
            "data": {"device_count": 1},
        },
    ]
    manifest_path = session_dir / "manifest.json"
    events_path = session_dir / "events.jsonl"
    manifest_path.write_text(json.dumps(manifest) + "\n", encoding="utf-8")
    events_path.write_text(
        "".join(json.dumps(event, sort_keys=True) + "\n" for event in events),
        encoding="utf-8",
    )
    return manifest_path, events_path


def test_intake_builds_canonical_offline_evidence_with_source_hashes(tmp_path):
    session_dir = tmp_path / "session"
    manifest_path, events_path = _write_session(session_dir)

    result = intake_heartbeat_session(ApprovedFileReader([session_dir]), session_dir)

    assert result["schema"] == "acs.heartbeat-session-evidence.v1"
    assert result["source_kind"] == "windows_host_metadata_heartbeat"
    assert result["offline_only"] is True
    assert result["actionable"] is False
    assert result["vehicle_association"] is None
    assert result["event_count"] == 2
    assert result["events"][0]["source_line"] == 1
    assert result["events"][0]["category"] == "session"
    assert result["provenance"]["manifest_sha256"] == hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    assert result["provenance"]["events_sha256"] == hashlib.sha256(events_path.read_bytes()).hexdigest()


def test_intake_rejects_manifest_that_does_not_prove_non_transmission(tmp_path):
    session_dir = tmp_path / "session"
    manifest = {
        "schema_version": 1,
        "created": "2026-08-05T09:15:30Z",
        "mode": "read_only_host_observer",
        "captures": ["usb_pnp_metadata"],
        "does_not_capture": [],
        "does_not_transmit": False,
    }
    _write_session(session_dir, manifest=manifest)

    with pytest.raises(HeartbeatIntakeError, match="does_not_transmit"):
        intake_heartbeat_session(ApprovedFileReader([session_dir]), session_dir)


def test_intake_rejects_non_observer_manifest_mode(tmp_path):
    session_dir = tmp_path / "session"
    manifest = {
        "schema_version": 1,
        "created": "2026-08-05T09:15:30Z",
        "mode": "live_vehicle_capture",
        "captures": ["vehicle_bus_payloads"],
        "does_not_capture": [
            "vehicle_bus_payloads",
            "usb_payloads",
            "serial_payloads",
            "j2534_api_calls",
            "named_pipe_payloads",
            "credentials",
            "license_tokens",
            "process_command_lines",
            "process_modules",
        ],
        "does_not_transmit": True,
    }
    _write_session(session_dir, manifest=manifest)

    with pytest.raises(HeartbeatIntakeError, match="read_only_host_observer"):
        intake_heartbeat_session(ApprovedFileReader([session_dir]), session_dir)


def test_intake_requires_all_declared_no_capture_boundaries(tmp_path):
    session_dir = tmp_path / "session"
    manifest = {
        "schema_version": 1,
        "created": "2026-08-05T09:15:30Z",
        "mode": "read_only_host_observer",
        "captures": ["usb_pnp_metadata"],
        "does_not_capture": ["credentials"],
        "does_not_transmit": True,
    }
    _write_session(session_dir, manifest=manifest)

    with pytest.raises(HeartbeatIntakeError, match="vehicle_bus_payloads"):
        intake_heartbeat_session(ApprovedFileReader([session_dir]), session_dir)


def test_intake_reports_source_line_for_invalid_event(tmp_path):
    session_dir = tmp_path / "session"
    events = [
        {
            "timestamp": "2026-08-05T09:15:30Z",
            "category": "session",
            "action": "started",
        },
        {"category": "heartbeat", "action": "alive"},
        {
            "timestamp": "2026-08-05T09:15:32Z",
            "category": "session",
            "action": "stopped",
        },
    ]
    _write_session(session_dir, events=events)

    with pytest.raises(HeartbeatIntakeError, match="line 2.*timestamp"):
        intake_heartbeat_session(ApprovedFileReader([session_dir]), session_dir)


def test_intake_rejects_unknown_manifest_schema_version(tmp_path):
    session_dir = tmp_path / "session"
    manifest = {
        "schema_version": 2,
        "created": "2026-08-05T09:15:30Z",
        "mode": "read_only_host_observer",
        "captures": ["usb_pnp_metadata"],
        "does_not_capture": list(
            {
                "vehicle_bus_payloads",
                "usb_payloads",
                "serial_payloads",
                "j2534_api_calls",
                "named_pipe_payloads",
                "credentials",
                "license_tokens",
                "process_command_lines",
                "process_modules",
            }
        ),
        "does_not_transmit": True,
    }
    _write_session(session_dir, manifest=manifest)

    with pytest.raises(HeartbeatIntakeError, match="schema_version 1"):
        intake_heartbeat_session(ApprovedFileReader([session_dir]), session_dir)


def test_intake_reports_source_line_for_malformed_json(tmp_path):
    session_dir = tmp_path / "session"
    _write_session(session_dir)
    (session_dir / "events.jsonl").write_text(
        '{"timestamp":"2026-08-05T09:15:30Z","category":"session","action":"started"}\n'
        '{not-json}\n',
        encoding="utf-8",
    )

    with pytest.raises(HeartbeatIntakeError, match="line 2.*valid JSON"):
        intake_heartbeat_session(ApprovedFileReader([session_dir]), session_dir)


def test_intake_rejects_non_metadata_capture_declaration(tmp_path):
    session_dir = tmp_path / "session"
    manifest = {
        "schema_version": 1,
        "created": "2026-08-05T09:15:30Z",
        "mode": "read_only_host_observer",
        "captures": ["vehicle_bus_payloads"],
        "does_not_capture": [
            "vehicle_bus_payloads",
            "usb_payloads",
            "serial_payloads",
            "j2534_api_calls",
            "named_pipe_payloads",
            "credentials",
            "license_tokens",
            "process_command_lines",
            "process_modules",
        ],
        "does_not_transmit": True,
    }
    _write_session(session_dir, manifest=manifest)

    with pytest.raises(HeartbeatIntakeError, match="unsupported capture.*vehicle_bus_payloads"):
        intake_heartbeat_session(ApprovedFileReader([session_dir]), session_dir)
