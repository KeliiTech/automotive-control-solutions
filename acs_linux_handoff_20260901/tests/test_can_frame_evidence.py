import hashlib
import json

import pytest

from acs_agent import (
    ApprovedFileReader,
    CANFrameEvidenceError,
    intake_can_frame_evidence,
    replay_can_frame_evidence,
)


def _write_capture(path, frames):
    path.write_text(
        "".join(json.dumps(frame, sort_keys=True) + "\n" for frame in frames),
        encoding="utf-8",
    )
    return path


def _frame(**overrides):
    frame = {
        "captured_at": "2026-09-01T16:00:00Z",
        "channel": "offline-fixture",
        "arbitration_id": 0x7E8,
        "is_extended_id": False,
        "data_hex": "03 7F 22 31 00 00 00 00",
        "direction": "received",
    }
    frame.update(overrides)
    return frame


def test_intake_and_replay_build_non_actionable_canonical_evidence(tmp_path):
    capture = _write_capture(
        tmp_path / "capture.jsonl",
        [
            _frame(),
            _frame(
                captured_at="2026-09-01T16:00:00.010Z",
                arbitration_id=0x18DAF110,
                is_extended_id=True,
                data_hex="02 10 03",
            ),
        ],
    )

    evidence = intake_can_frame_evidence(
        ApprovedFileReader([tmp_path]), capture, source_label="bench-export"
    )

    assert evidence["schema"] == "acs.can-frame-evidence.v1"
    assert evidence["source_kind"] == "offline_can_frame_jsonl"
    assert evidence["offline_only"] is True
    assert evidence["actionable"] is False
    assert evidence["vehicle_association"] is None
    assert evidence["frame_count"] == 2
    assert evidence["frames"][0] == {
        "sequence": 1,
        "source_line": 1,
        "captured_at": "2026-09-01T16:00:00Z",
        "channel": "offline-fixture",
        "arbitration_id": 0x7E8,
        "arbitration_id_hex": "7E8",
        "id_format": "standard",
        "data_hex": "037F223100000000",
        "data_length": 8,
        "direction": "received",
    }
    assert evidence["frames"][1]["arbitration_id_hex"] == "18DAF110"
    assert evidence["provenance"] == {
        "source_label": "bench-export",
        "source_sha256": hashlib.sha256(capture.read_bytes()).hexdigest(),
    }
    assert evidence["replay"] == {
        "mode": "deterministic_offline_evidence",
        "preserves_source_order": True,
        "reproduces_timing": False,
        "opens_transport": False,
        "transmits": False,
    }

    replayed = replay_can_frame_evidence(evidence)
    assert replayed == evidence["frames"]
    assert replayed is not evidence["frames"]


def test_replay_rejects_tampered_transmit_frame(tmp_path):
    capture = _write_capture(tmp_path / "capture.jsonl", [_frame()])
    evidence = intake_can_frame_evidence(
        ApprovedFileReader([tmp_path]), capture, source_label="bench-export"
    )
    evidence["frames"][0]["direction"] = "transmitted"

    with pytest.raises(CANFrameEvidenceError, match="direction"):
        replay_can_frame_evidence(evidence)


def test_replay_rejects_tampered_frame_payload(tmp_path):
    capture = _write_capture(tmp_path / "capture.jsonl", [_frame()])
    evidence = intake_can_frame_evidence(
        ApprovedFileReader([tmp_path]), capture, source_label="bench-export"
    )
    evidence["frames"][0]["data_hex"] = "NOT-HEX"

    with pytest.raises(CANFrameEvidenceError, match="data_hex"):
        replay_can_frame_evidence(evidence)


def test_intake_accepts_zero_length_classical_can_frame(tmp_path):
    capture = _write_capture(
        tmp_path / "capture.jsonl",
        [_frame(arbitration_id=0x100, data_hex="")],
    )

    evidence = intake_can_frame_evidence(
        ApprovedFileReader([tmp_path]), capture, source_label="zero-length-fixture"
    )

    assert evidence["frames"][0]["data_hex"] == ""
    assert evidence["frames"][0]["data_length"] == 0


@pytest.mark.parametrize(
    ("frame", "message"),
    [
        (_frame(direction="transmitted"), "direction must be received"),
        (_frame(arbitration_id=0x800), "standard CAN range"),
        (_frame(data_hex="00 01 02 03 04 05 06 07 08"), "at most 8 bytes"),
        (_frame(data_hex="ABC"), "complete-byte hexadecimal"),
        (_frame(captured_at="2026-09-01 16:00:00"), "timezone-aware"),
    ],
)
def test_intake_rejects_noncanonical_or_actionable_frames(tmp_path, frame, message):
    capture = _write_capture(tmp_path / "capture.jsonl", [frame])

    with pytest.raises(CANFrameEvidenceError, match=message):
        intake_can_frame_evidence(
            ApprovedFileReader([tmp_path]), capture, source_label="invalid-fixture"
        )


def test_intake_reports_source_line_for_malformed_json(tmp_path):
    capture = tmp_path / "capture.jsonl"
    capture.write_text(json.dumps(_frame()) + "\n{not-json}\n", encoding="utf-8")

    with pytest.raises(CANFrameEvidenceError, match="line 2.*valid JSON"):
        intake_can_frame_evidence(
            ApprovedFileReader([tmp_path]), capture, source_label="malformed-fixture"
        )


def test_replay_rejects_changed_safety_contract(tmp_path):
    capture = _write_capture(tmp_path / "capture.jsonl", [_frame()])
    evidence = intake_can_frame_evidence(
        ApprovedFileReader([tmp_path]), capture, source_label="bench-export"
    )
    evidence["replay"]["transmits"] = True

    with pytest.raises(CANFrameEvidenceError, match="replay contract"):
        replay_can_frame_evidence(evidence)


def test_replay_requires_explicit_null_vehicle_association(tmp_path):
    capture = _write_capture(tmp_path / "capture.jsonl", [_frame()])
    evidence = intake_can_frame_evidence(
        ApprovedFileReader([tmp_path]), capture, source_label="bench-export"
    )
    del evidence["vehicle_association"]

    with pytest.raises(CANFrameEvidenceError, match="vehicle_association"):
        replay_can_frame_evidence(evidence)
