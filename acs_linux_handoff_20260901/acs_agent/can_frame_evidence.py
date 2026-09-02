"""Canonical, deterministic intake and replay of offline CAN-frame evidence."""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from .file_access import ApprovedFileReader


CAN_FRAME_EVIDENCE_SCHEMA = "acs.can-frame-evidence.v1"
FRAME_KEYS = frozenset(
    {
        "captured_at",
        "channel",
        "arbitration_id",
        "is_extended_id",
        "data_hex",
        "direction",
    }
)
REPLAY_CONTRACT = {
    "mode": "deterministic_offline_evidence",
    "preserves_source_order": True,
    "reproduces_timing": False,
    "opens_transport": False,
    "transmits": False,
}


class CANFrameEvidenceError(ValueError):
    """An offline CAN-frame artifact violates the canonical evidence contract."""


def _text(value: Any, field: str, source_line: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CANFrameEvidenceError(
            f"capture line {source_line} {field} must be a non-empty string"
        )
    return value.strip()


def _normalize_frame(value: Any, source_line: int, sequence: int) -> dict[str, Any]:
    prefix = f"capture line {source_line}"
    if not isinstance(value, dict):
        raise CANFrameEvidenceError(f"{prefix} must be an object")
    missing = sorted(FRAME_KEYS - set(value))
    if missing:
        raise CANFrameEvidenceError(f"{prefix} is missing {', '.join(missing)}")
    extra = sorted(set(value) - FRAME_KEYS)
    if extra:
        raise CANFrameEvidenceError(f"{prefix} has unsupported fields: {', '.join(extra)}")

    captured_at = _text(value["captured_at"], "captured_at", source_line)
    try:
        parsed_time = datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
    except ValueError as error:
        raise CANFrameEvidenceError(
            f"{prefix} captured_at must be timezone-aware ISO-8601"
        ) from error
    if parsed_time.tzinfo is None or parsed_time.utcoffset() is None:
        raise CANFrameEvidenceError(
            f"{prefix} captured_at must be timezone-aware ISO-8601"
        )

    channel = _text(value["channel"], "channel", source_line)
    arbitration_id = value["arbitration_id"]
    if isinstance(arbitration_id, bool) or not isinstance(arbitration_id, int):
        raise CANFrameEvidenceError(f"{prefix} arbitration_id must be an integer")
    is_extended = value["is_extended_id"]
    if not isinstance(is_extended, bool):
        raise CANFrameEvidenceError(f"{prefix} is_extended_id must be boolean")
    maximum = 0x1FFFFFFF if is_extended else 0x7FF
    if not 0 <= arbitration_id <= maximum:
        label = "extended" if is_extended else "standard"
        raise CANFrameEvidenceError(
            f"{prefix} arbitration_id is outside the {label} CAN range"
        )

    direction = _text(value["direction"], "direction", source_line).lower()
    if direction != "received":
        raise CANFrameEvidenceError(
            f"{prefix} direction must be received; transmit evidence is rejected"
        )

    data_value = value["data_hex"]
    if not isinstance(data_value, str):
        raise CANFrameEvidenceError(f"{prefix} data_hex must be hexadecimal text")
    compact_data = "".join(data_value.split()).upper()
    if len(compact_data) % 2 or any(char not in "0123456789ABCDEF" for char in compact_data):
        raise CANFrameEvidenceError(f"{prefix} data_hex must be complete-byte hexadecimal")
    data_length = len(compact_data) // 2
    if data_length > 8:
        raise CANFrameEvidenceError(f"{prefix} classical CAN data must contain at most 8 bytes")

    return {
        "sequence": sequence,
        "source_line": source_line,
        "captured_at": captured_at,
        "channel": channel,
        "arbitration_id": arbitration_id,
        "arbitration_id_hex": f"{arbitration_id:X}",
        "id_format": "extended" if is_extended else "standard",
        "data_hex": compact_data,
        "data_length": data_length,
        "direction": "received",
    }


def intake_can_frame_evidence(
    reader: ApprovedFileReader,
    capture_path: str | Path,
    *,
    source_label: str,
) -> dict[str, Any]:
    """Read one approved JSONL export and return non-actionable offline evidence."""
    if not isinstance(source_label, str) or not source_label.strip():
        raise CANFrameEvidenceError("source_label must be a non-empty string")
    source_bytes = reader.read_bytes(capture_path)
    try:
        lines = source_bytes.decode("utf-8").splitlines()
    except UnicodeDecodeError as error:
        raise CANFrameEvidenceError("capture must be UTF-8 JSONL") from error

    frames = []
    for source_line, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            raw_frame = json.loads(line)
        except json.JSONDecodeError as error:
            raise CANFrameEvidenceError(
                f"capture line {source_line} must contain valid JSON"
            ) from error
        frames.append(_normalize_frame(raw_frame, source_line, len(frames) + 1))
    if not frames:
        raise CANFrameEvidenceError("capture must contain at least one CAN frame")

    return {
        "schema": CAN_FRAME_EVIDENCE_SCHEMA,
        "source_kind": "offline_can_frame_jsonl",
        "offline_only": True,
        "actionable": False,
        "vehicle_association": None,
        "frame_count": len(frames),
        "frames": frames,
        "replay": dict(REPLAY_CONTRACT),
        "provenance": {
            "source_label": source_label.strip(),
            "source_sha256": hashlib.sha256(source_bytes).hexdigest(),
        },
    }


def replay_can_frame_evidence(evidence: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Return source-ordered frame copies; never reproduce timing or open a transport."""
    if not isinstance(evidence, Mapping):
        raise CANFrameEvidenceError("evidence must be a mapping")
    if evidence.get("schema") != CAN_FRAME_EVIDENCE_SCHEMA:
        raise CANFrameEvidenceError("unsupported CAN-frame evidence schema")
    for field, required in (
        ("offline_only", True),
        ("actionable", False),
        ("vehicle_association", None),
    ):
        if field not in evidence or evidence[field] is not required:
            raise CANFrameEvidenceError(f"evidence safety field {field} is invalid")
    if evidence.get("replay") != REPLAY_CONTRACT:
        raise CANFrameEvidenceError("evidence replay contract is invalid")
    frames = evidence.get("frames")
    if not isinstance(frames, list) or evidence.get("frame_count") != len(frames):
        raise CANFrameEvidenceError("evidence frame_count does not match frames")
    if [frame.get("sequence") for frame in frames if isinstance(frame, Mapping)] != list(
        range(1, len(frames) + 1)
    ) or any(not isinstance(frame, Mapping) for frame in frames):
        raise CANFrameEvidenceError("evidence frames must have contiguous source order")
    for expected_sequence, frame in enumerate(frames, start=1):
        id_format = frame.get("id_format")
        if id_format not in {"standard", "extended"}:
            raise CANFrameEvidenceError("evidence frame id_format is invalid")
        source_line = frame.get("source_line")
        if isinstance(source_line, bool) or not isinstance(source_line, int) or source_line < 1:
            raise CANFrameEvidenceError("evidence frame source_line is invalid")
        normalized = _normalize_frame(
            {
                "captured_at": frame.get("captured_at"),
                "channel": frame.get("channel"),
                "arbitration_id": frame.get("arbitration_id"),
                "is_extended_id": id_format == "extended",
                "data_hex": frame.get("data_hex"),
                "direction": frame.get("direction"),
            },
            source_line,
            expected_sequence,
        )
        if normalized != dict(frame):
            raise CANFrameEvidenceError("evidence frame is not in canonical form")
    return deepcopy(frames)


__all__ = [
    "CAN_FRAME_EVIDENCE_SCHEMA",
    "CANFrameEvidenceError",
    "intake_can_frame_evidence",
    "replay_can_frame_evidence",
]
