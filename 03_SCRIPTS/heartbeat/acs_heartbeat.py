#!/usr/bin/env python
"""ACS Scan-Tool Heartbeat.

A read-only Windows observer for USB/PnP, diagnostic process, COM-port,
J2534 registration, loaded-module, and TCP endpoint metadata.

It does not open a scan tool, call PassThruConnect, read vehicle traffic,
transmit CAN/J2534 messages, hook another process, or capture payloads.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

SENSITIVE_KEY_FRAGMENTS = (
    "command_line",
    "commandline",
    "token",
    "password",
    "secret",
    "credential",
    "cookie",
    "authorization",
    "private_key",
)

DIAGNOSTIC_PROCESS_PATTERN = (
    "ids|fdrs|fjds|forscan|vcm scanner|vcmscanner|vcm editor|vcmeditor|"
    "versatune|gds2|tech2win|techline|mdi|vxdiag|managercenter|j2534|passthru|"
    "mongoose|drewtech|scanmaster|obd|canalyzer|canoe"
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def redact_record(value: Any) -> Any:
    """Remove fields that may expose credentials or launch arguments."""
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            normalized = str(key).lower().replace("-", "_")
            if any(fragment in normalized for fragment in SENSITIVE_KEY_FRAGMENTS):
                continue
            cleaned[key] = redact_record(item)
        return cleaned
    if isinstance(value, list):
        return [redact_record(item) for item in value]
    return value


class JsonlSink:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, event: dict[str, Any]) -> None:
        cleaned = redact_record(event)
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(cleaned, sort_keys=True, separators=(",", ":")) + "\n")


def _index(items: Iterable[dict[str, Any]], fields: tuple[str, ...]) -> dict[tuple[Any, ...], dict[str, Any]]:
    result: dict[tuple[Any, ...], dict[str, Any]] = {}
    for item in items or []:
        key = tuple(item.get(field) for field in fields)
        result[key] = item
    return result


def _collection_items(snapshot: dict[str, Any], collection: str | tuple[str, ...]) -> list[dict[str, Any]]:
    names = (collection,) if isinstance(collection, str) else collection
    for name in names:
        if name in snapshot:
            return snapshot.get(name, []) or []
    return []


def _lifecycle_events(
    previous: dict[str, Any],
    current: dict[str, Any],
    category: str,
    collection: str | tuple[str, ...],
    key_fields: tuple[str, ...],
    added_action: str,
    removed_action: str,
    timestamp: str,
) -> list[dict[str, Any]]:
    before = _index(_collection_items(previous, collection), key_fields)
    after = _index(_collection_items(current, collection), key_fields)
    events: list[dict[str, Any]] = []
    for key in sorted(after.keys() - before.keys(), key=str):
        events.append({"timestamp": timestamp, "category": category, "action": added_action, "data": after[key]})
    for key in sorted(before.keys() - after.keys(), key=str):
        events.append({"timestamp": timestamp, "category": category, "action": removed_action, "data": before[key]})
    return events


def diff_snapshots(previous: dict[str, Any], current: dict[str, Any], timestamp: str | None = None) -> list[dict[str, Any]]:
    """Return deterministic lifecycle events between two host snapshots."""
    timestamp = timestamp or utc_now()
    events: list[dict[str, Any]] = []
    events += _lifecycle_events(previous, current, "device", "devices", ("instance_id",), "connected", "disconnected", timestamp)
    events += _lifecycle_events(previous, current, "process", "processes", ("pid",), "started", "stopped", timestamp)
    events += _lifecycle_events(previous, current, "j2534", ("j2534s", "j2534"), ("view", "key", "dll"), "registered", "unregistered", timestamp)
    events += _lifecycle_events(previous, current, "serial_port", "serial_ports", ("device_id",), "appeared", "disappeared", timestamp)
    events += _lifecycle_events(previous, current, "tcp_endpoint", "tcp_endpoints", ("pid", "local", "remote", "state"), "opened", "closed", timestamp)
    return events


def _powershell_json(script: str, timeout: int = 30) -> dict[str, Any]:
    completed = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"PowerShell snapshot failed ({completed.returncode}): {completed.stderr.strip()}")
    text = completed.stdout.strip()
    if not text:
        raise RuntimeError("PowerShell snapshot returned no JSON")
    return json.loads(text)


def build_windows_snapshot_script() -> str:
    """Build a non-invasive OS-metadata query without opening tool handles."""
    pattern = DIAGNOSTIC_PROCESS_PATTERN.replace("'", "''")
    return rf"""
$ErrorActionPreference = 'SilentlyContinue'
$pattern = '{pattern}'

$entities = @(Get-CimInstance Win32_PnPEntity | Where-Object {{
    $_.PNPDeviceID -like 'USB\*' -or $_.PNPClass -eq 'Ports' -or
    $_.Name -match 'VCX|VXDIAG|VCI|VCM|J2534|OBD|CAN|Mongoose|DrewTech|MDI|MPVI|CH343'
}})
$devices = @($entities | ForEach-Object {{
    [ordered]@{{
        instance_id = "$($_.PNPDeviceID)"; friendly_name = "$($_.Name)"; class = "$($_.PNPClass)";
        status = "$($_.Status)"; problem = "$($_.ConfigManagerErrorCode)";
        manufacturer = "$($_.Manufacturer)"; service = "$($_.Service)"
    }}
}})

$processes = @()
$watchedPids = @()
Get-Process | Where-Object {{ $_.ProcessName -match $pattern }} | ForEach-Object {{
    $pidValue = [int]$_.Id
    $watchedPids += $pidValue
    $processes += [ordered]@{{ pid = $pidValue; name = "$($_.ProcessName).exe" }}
}}

$j2534 = @()
foreach($base in @('HKLM:\SOFTWARE\PassThruSupport.04.04','HKLM:\SOFTWARE\WOW6432Node\PassThruSupport.04.04')) {{
    if(Test-Path $base) {{
        Get-ChildItem $base | ForEach-Object {{
            $x = Get-ItemProperty $_.PSPath
            $dll = "$($x.FunctionLibrary)"
            $j2534 += [ordered]@{{ view = $base; key = "$($_.PSChildName)"; name = "$($x.Name)"; vendor = "$($x.Vendor)"; dll = $dll; dll_exists = [bool]($dll -and (Test-Path $dll)) }}
        }}
    }}
}}

$serialPorts = @($entities | Where-Object {{ $_.PNPClass -eq 'Ports' }} | ForEach-Object {{
    $match = [regex]::Match("$($_.Name)", '\((COM\d+)\)')
    $portId = if($match.Success) {{ $match.Groups[1].Value }} else {{ "" }}
    [ordered]@{{ device_id = $portId; name = "$($_.Name)"; description = "$($_.Description)"; pnp_device_id = "$($_.PNPDeviceID)" }}
}})

$tcpEndpoints = @()
if($watchedPids.Count -gt 0) {{
    Get-NetTCPConnection | Where-Object {{ $watchedPids -contains [int]$_.OwningProcess }} | ForEach-Object {{
        $tcpEndpoints += [ordered]@{{ pid = [int]$_.OwningProcess; local = "$($_.LocalAddress):$($_.LocalPort)"; remote = "$($_.RemoteAddress):$($_.RemotePort)"; state = "$($_.State)" }}
    }}
}}

[ordered]@{{
    timestamp = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ');
    host = $env:COMPUTERNAME;
    devices = @($devices);
    processes = @($processes);
    j2534s = @($j2534);
    serial_ports = @($serialPorts);
    tcp_endpoints = @($tcpEndpoints);
    capture_scope = 'host_metadata_only';
    payload_capture = $false;
    transmit_capability = $false
}} | ConvertTo-Json -Depth 7 -Compress
"""


def collect_windows_snapshot() -> dict[str, Any]:
    """Collect read-only host metadata. No device handles or vehicle channels are opened."""
    if os.name != "nt":
        raise RuntimeError("Live heartbeat collection currently requires Windows")
    return redact_record(_powershell_json(build_windows_snapshot_script()))


def default_session_dir(acs_root: Path, timestamp: str | None = None) -> Path:
    label = (timestamp or utc_now()).replace(":", "").replace("-", "").replace("Z", "Z")
    return acs_root / "04_ANALYSIS" / "heartbeat_sessions" / label


def write_manifest(session_dir: Path, interval: float) -> Path:
    manifest = {
        "schema_version": 1,
        "created": utc_now(),
        "mode": "read_only_host_observer",
        "interval_seconds": interval,
        "captures": ["usb_pnp_metadata", "serial_port_metadata", "diagnostic_process_lifecycle", "j2534_registry", "watched_process_tcp_endpoint_metadata"],
        "does_not_capture": ["vehicle_bus_payloads", "usb_payloads", "serial_payloads", "j2534_api_calls", "named_pipe_payloads", "credentials", "license_tokens", "process_command_lines", "process_modules"],
        "does_not_transmit": True,
    }
    path = session_dir / "manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def run_watch(session_dir: Path, interval: float, heartbeat_interval: float, duration: float) -> int:
    sink = JsonlSink(session_dir / "events.jsonl")
    write_manifest(session_dir, interval)
    started = time.monotonic()
    previous = collect_windows_snapshot()
    sink.write({"timestamp": utc_now(), "category": "session", "action": "started", "data": previous})
    next_heartbeat = started + heartbeat_interval

    try:
        while duration <= 0 or time.monotonic() - started < duration:
            time.sleep(interval)
            current = collect_windows_snapshot()
            for event in diff_snapshots(previous, current):
                sink.write(event)
            now = time.monotonic()
            if now >= next_heartbeat:
                sink.write({
                    "timestamp": utc_now(),
                    "category": "heartbeat",
                    "action": "alive",
                    "data": {
                        "device_count": len(current.get("devices", [])),
                        "diagnostic_process_count": len(current.get("processes", [])),
                        "j2534_count": len(current.get("j2534s", [])),
                    },
                })
                next_heartbeat = now + heartbeat_interval
            previous = current
    except KeyboardInterrupt:
        pass
    finally:
        sink.write({"timestamp": utc_now(), "category": "session", "action": "stopped"})
    return 0


def replay_events(path: Path | str) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    actions: Counter[str] = Counter()
    total = 0
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            event = json.loads(line)
            total += 1
            counts[str(event.get("category", "unknown"))] += 1
            actions[f"{event.get('category', 'unknown')}:{event.get('action', 'unknown')}"] += 1
    return {"total_events": total, "by_category": dict(sorted(counts.items())), "by_action": dict(sorted(actions.items()))}


def _acs_root() -> Path:
    return Path(__file__).resolve().parents[2]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ACS read-only scan-tool heartbeat")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("snapshot", help="Print one redacted host-metadata snapshot")

    watch = sub.add_parser("watch", help="Continuously log lifecycle metadata")
    watch.add_argument("--interval", type=float, default=15.0)
    watch.add_argument("--heartbeat-interval", type=float, default=60.0)
    watch.add_argument("--duration", type=float, default=0.0, help="Seconds; 0 runs until stopped")
    watch.add_argument("--session-dir", type=Path)

    replay = sub.add_parser("replay", help="Summarize a captured JSONL session offline")
    replay.add_argument("events", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "snapshot":
        print(json.dumps(collect_windows_snapshot(), indent=2))
        return 0
    if args.command == "watch":
        if args.interval < 5.0:
            raise SystemExit("--interval must be at least 5 seconds in live mode to minimize host load")
        session_dir = args.session_dir or default_session_dir(_acs_root())
        print(f"ACS heartbeat session: {session_dir}")
        print("Scope: read-only host metadata; no payload capture and no vehicle transmission")
        return run_watch(session_dir, args.interval, args.heartbeat_interval, args.duration)
    if args.command == "replay":
        print(json.dumps(replay_events(args.events), indent=2))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
