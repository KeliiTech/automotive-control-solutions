import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

HEARTBEAT_DIR = Path(__file__).resolve().parents[1] / "heartbeat"
sys.path.insert(0, str(HEARTBEAT_DIR))

from acs_heartbeat import (
    JsonlSink,
    build_windows_snapshot_script,
    collect_windows_snapshot,
    diff_snapshots,
    redact_record,
    replay_events,
)


class HeartbeatDiffTests(unittest.TestCase):
    def test_diff_reports_device_and_process_lifecycle(self):
        previous = {
            "devices": [{"instance_id": "USB\\OLD", "friendly_name": "Old adapter"}],
            "processes": [{"pid": 10, "name": "IDS.exe"}],
            "j2534": [],
        }
        current = {
            "devices": [{"instance_id": "USB\\NEW", "friendly_name": "VCX adapter"}],
            "processes": [{"pid": 20, "name": "FORScan.exe"}],
            "j2534": [{"key": "VXDIAG - J2534", "dll": "C:\\VCXPT32.dll"}],
        }

        events = diff_snapshots(previous, current, timestamp="2026-08-04T12:00:00Z")
        kinds = {(event["category"], event["action"]) for event in events}

        self.assertEqual(
            kinds,
            {
                ("device", "connected"),
                ("device", "disconnected"),
                ("process", "started"),
                ("process", "stopped"),
                ("j2534", "registered"),
            },
        )
        self.assertTrue(all(event["timestamp"] == "2026-08-04T12:00:00Z" for event in events))

    def test_redaction_removes_sensitive_fields_recursively(self):
        record = {
            "name": "IDS.exe",
            "command_line": "IDS.exe --token SECRET",
            "auth_token": "SECRET",
            "nested": {"password": "SECRET", "safe": "kept"},
        }

        cleaned = redact_record(record)

        self.assertNotIn("command_line", cleaned)
        self.assertNotIn("auth_token", cleaned)
        self.assertNotIn("password", cleaned["nested"])
        self.assertEqual(cleaned["nested"]["safe"], "kept")


class HeartbeatLiveCollectionTests(unittest.TestCase):
    def test_snapshot_script_tracks_versatuner_process(self):
        script = build_windows_snapshot_script()

        self.assertIn("versatune", script.lower())

    def test_snapshot_script_does_not_open_tool_process_or_vehicle_channels(self):
        script = build_windows_snapshot_script()

        for forbidden in (
            ".Modules",
            "Get-PnpDeviceProperty",
            "Win32_SerialPort",
            "PassThruOpen",
            "PassThruConnect",
            "System.IO.Ports.SerialPort",
            "CreateFile",
            "WriteFile",
        ):
            self.assertNotIn(forbidden, script)

    @unittest.skipUnless(os.name == "nt", "Windows-only live collector")
    def test_live_snapshot_completes_fast_enough_for_polling(self):
        started = time.monotonic()
        snapshot = collect_windows_snapshot()
        elapsed = time.monotonic() - started

        self.assertLess(elapsed, 20.0)
        self.assertEqual(snapshot["capture_scope"], "host_metadata_only")
        self.assertFalse(snapshot["payload_capture"])
        self.assertFalse(snapshot["transmit_capability"])


class HeartbeatStorageTests(unittest.TestCase):
    def test_jsonl_sink_appends_redacted_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            sink = JsonlSink(path)
            sink.write({"category": "process", "command_line": "secret", "name": "IDS.exe"})
            sink.write({"category": "heartbeat", "status": "alive"})

            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

        self.assertEqual(len(rows), 2)
        self.assertNotIn("command_line", rows[0])
        self.assertEqual(rows[0]["name"], "IDS.exe")
        self.assertEqual(rows[1]["status"], "alive")

    def test_replay_events_summarizes_categories_without_hardware(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            path.write_text(
                "\n".join(
                    [
                        json.dumps({"category": "device", "action": "connected"}),
                        json.dumps({"category": "process", "action": "started"}),
                        json.dumps({"category": "device", "action": "disconnected"}),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            summary = replay_events(path)

        self.assertEqual(summary["total_events"], 3)
        self.assertEqual(summary["by_category"], {"device": 2, "process": 1})


if __name__ == "__main__":
    unittest.main()
