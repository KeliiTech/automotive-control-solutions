"""Offline intake for ACS read-only Windows heartbeat session artifacts."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .file_access import ApprovedFileReader


HEARTBEAT_EVIDENCE_SCHEMA = "acs.heartbeat-session-evidence.v1"
ALLOWED_CAPTURES = frozenset({
    "usb_pnp_metadata",
    "serial_port_metadata",
    "diagnostic_process_lifecycle",
    "j2534_registry",
    "watched_process_tcp_endpoint_metadata",
})
REQUIRED_NO_CAPTURE = frozenset({
    "vehicle_bus_payloads",
    "usb_payloads",
    "serial_payloads",
    "j2534_api_calls",
    "named_pipe_payloads",
    "credentials",
    "license_tokens",
    "process_command_lines",
    "process_modules",
})
EVENT_CATEGORIES = frozenset({
    "session", "heartbeat", "device", "process", "j2534", "serial_port", "tcp_endpoint"
})
EVENT_KEYS = frozenset({"timestamp", "category", "action", "data"})


class HeartbeatIntakeError(ValueError):
    """The selected heartbeat artifacts do not satisfy the offline intake contract."""


def _validate_event(event: Any, source_line: int) -> dict[str, Any]:
    prefix = f"events.jsonl line {source_line}"
    if not isinstance(event, dict):
        raise HeartbeatIntakeError(f"{prefix} must be an object")
    missing = [key for key in ("timestamp", "category", "action") if key not in event]
    if missing:
        raise HeartbeatIntakeError(f"{prefix} is missing {', '.join(missing)}")
    extra = sorted(set(event) - EVENT_KEYS)
    if extra:
        raise HeartbeatIntakeError(f"{prefix} has unsupported fields: {', '.join(extra)}")
    timestamp = event["timestamp"]
    if not isinstance(timestamp, str):
        raise HeartbeatIntakeError(f"{prefix} timestamp must be a date-time string")
    try:
        parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError as error:
        raise HeartbeatIntakeError(f"{prefix} timestamp is not a valid date-time") from error
    if parsed_timestamp.tzinfo is None:
        raise HeartbeatIntakeError(f"{prefix} timestamp must include a timezone")
    if event["category"] not in EVENT_CATEGORIES:
        raise HeartbeatIntakeError(f"{prefix} category is unsupported")
    if not isinstance(event["action"], str) or not event["action"].strip():
        raise HeartbeatIntakeError(f"{prefix} action must be a non-empty string")
    if "data" in event and not isinstance(event["data"], dict):
        raise HeartbeatIntakeError(f"{prefix} data must be an object")
    return event


def intake_heartbeat_session(
    reader: ApprovedFileReader,
    session_dir: str | Path,
) -> dict[str, Any]:
    """Normalize one approved heartbeat session without live access."""
    session_dir = Path(session_dir)
    manifest_bytes = reader.read_bytes(session_dir / "manifest.json")
    events_bytes = reader.read_bytes(session_dir / "events.jsonl")
    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HeartbeatIntakeError("manifest.json must contain valid UTF-8 JSON") from error
    if not isinstance(manifest, dict):
        raise HeartbeatIntakeError("manifest must be a JSON object")
    if manifest.get("schema_version") != 1:
        raise HeartbeatIntakeError("manifest must use schema_version 1")
    if manifest.get("mode") != "read_only_host_observer":
        raise HeartbeatIntakeError("manifest mode must be read_only_host_observer")
    if manifest.get("does_not_transmit") is not True:
        raise HeartbeatIntakeError("manifest does_not_transmit must be true")
    captures = manifest.get("captures")
    if not isinstance(captures, list) or not all(isinstance(item, str) for item in captures):
        raise HeartbeatIntakeError("manifest captures must be a list of strings")
    unsupported_captures = sorted(set(captures) - ALLOWED_CAPTURES)
    if unsupported_captures:
        raise HeartbeatIntakeError(
            "manifest declares unsupported capture: " + ", ".join(unsupported_captures)
        )
    declared_no_capture = manifest.get("does_not_capture")
    if not isinstance(declared_no_capture, list) or not all(
        isinstance(item, str) for item in declared_no_capture
    ):
        raise HeartbeatIntakeError("manifest does_not_capture must be a list of strings")
    missing_boundaries = sorted(REQUIRED_NO_CAPTURE - set(declared_no_capture))
    if missing_boundaries:
        raise HeartbeatIntakeError(
            "manifest does_not_capture is missing: " + ", ".join(missing_boundaries)
        )
    events = []
    try:
        event_lines = events_bytes.decode("utf-8").splitlines()
    except UnicodeDecodeError as error:
        raise HeartbeatIntakeError("events.jsonl must be UTF-8") from error
    for source_line, line in enumerate(event_lines, start=1):
        if not line.strip():
            continue
        try:
            parsed_event = json.loads(line)
        except json.JSONDecodeError as error:
            raise HeartbeatIntakeError(
                f"events.jsonl line {source_line} must contain valid JSON"
            ) from error
        event = _validate_event(parsed_event, source_line)
        events.append({"source_line": source_line, **event})
    return {
        "schema": HEARTBEAT_EVIDENCE_SCHEMA,
        "source_kind": "windows_host_metadata_heartbeat",
        "offline_only": True,
        "actionable": False,
        "vehicle_association": None,
        "manifest": manifest,
        "event_count": len(events),
        "events": events,
        "provenance": {
            "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            "events_sha256": hashlib.sha256(events_bytes).hexdigest(),
        },
    }


__all__ = ["HEARTBEAT_EVIDENCE_SCHEMA", "HeartbeatIntakeError", "intake_heartbeat_session"]
