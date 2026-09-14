from __future__ import annotations

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
PUBLISHABLE = [
    ROOT / "03_SCRIPTS" / "acs_orchestrator.ps1",
    ROOT / "03_SCRIPTS" / "automation_inventory.yaml",
    ROOT / "03_SCRIPTS" / "dashboard" / "acs_project_summary.ps1",
    ROOT / "03_SCRIPTS" / "pipeline" / "acs_ingest_firmware.ps1",
    *sorted((ROOT / "03_SCRIPTS" / "modules").glob("*.py")),
    *sorted((ROOT / "03_SCRIPTS" / "modules").glob("*.ps1")),
]

FORBIDDEN_LITERALS = (
    "F:\\AI_snapshots",
    "G:\\Downloads",
    "D:\\_Moved",
    "J:\\Drive_Archives",
)
VIN_PATTERN = re.compile(r"(?<![A-Z0-9])[A-HJ-NPR-Z0-9]{17}(?![A-Z0-9])")


def test_publishable_legacy_source_has_no_private_vehicle_device_or_host_literals():
    failures: list[str] = []
    for path in PUBLISHABLE:
        text = path.read_text(encoding="utf-8", errors="replace")
        for literal in FORBIDDEN_LITERALS:
            if literal.lower() in text.lower():
                failures.append(f"{path.relative_to(ROOT)} contains {literal}")
        if VIN_PATTERN.search(text):
            failures.append(f"{path.relative_to(ROOT)} contains a VIN-shaped value")
        if re.search(r'Write-Row\s+"Serial"\s+"[^"$]+"', text, re.IGNORECASE):
            failures.append(f"{path.relative_to(ROOT)} contains a hard-coded serial")

    assert not failures, "\n".join(failures)


def test_publishable_powershell_entry_points_default_to_repository_root():
    for relative in (
        "03_SCRIPTS/acs_orchestrator.ps1",
        "03_SCRIPTS/dashboard/acs_project_summary.ps1",
        "03_SCRIPTS/pipeline/acs_ingest_firmware.ps1",
    ):
        text = (ROOT / relative).read_text(encoding="utf-8", errors="replace")
        assert "$PSScriptRoot" in text, f"{relative} lacks a repository-relative default"


def test_orchestrator_dry_run_does_not_persist_results():
    text = (ROOT / "03_SCRIPTS" / "acs_orchestrator.ps1").read_text(
        encoding="utf-8", errors="replace"
    )
    marker = "$runResults | ConvertTo-Json"
    index = text.index(marker)
    guard_window = text[max(0, index - 250) : index]
    assert "if (-not $script:isDryRun)" in guard_window


def test_hardware_probe_hashes_instance_identity_before_output():
    text = (ROOT / "03_SCRIPTS" / "modules" / "acs_hardware_probe.ps1").read_text(
        encoding="utf-8", errors="replace"
    )
    assert "instance_fingerprint:" in text
    assert "instance_id:" not in text
    assert "OutFile" not in text


def test_identifier_and_descriptor_outputs_are_private_opt_in():
    identifier = (ROOT / "03_SCRIPTS" / "modules" / "acs_identifier_extract.ps1").read_text(
        encoding="utf-8", errors="replace"
    )
    descriptor = (ROOT / "03_SCRIPTS" / "modules" / "acs_gm_descriptor_parser.ps1").read_text(
        encoding="utf-8", errors="replace"
    )
    assert "[switch]$PrivateOutput" in identifier
    assert '[REDACTED-VIN]' in identifier
    assert "if ($PrivateOutput)" in identifier
    assert "[switch]$PrivateOutput" in descriptor
    assert "if ($PrivateOutput)" in descriptor
    assert "$lastDescriptorStart" in descriptor
    assert "$i -le $lastDescriptorStart" in descriptor


def test_pipeline_does_not_persist_absolute_source_path():
    text = (ROOT / "03_SCRIPTS" / "pipeline" / "acs_ingest_firmware.ps1").read_text(
        encoding="utf-8", errors="replace"
    )
    assert "firmware     = $fwName" in text
    assert '"**Firmware:** $fwName"' in text
    assert "firmware     = $FirmwarePath" not in text
    assert '"**Firmware:** $FirmwarePath"' not in text


def test_heartbeat_schema_uses_neutral_id_and_redaction_contract():
    schema = (ROOT / "07_SANDBOX" / "schemas" / "heartbeat-event.schema.json").read_text(
        encoding="utf-8", errors="replace"
    )
    assert '"$id": "urn:acs:schema:heartbeat-event:1"' in schema
    assert "redacted" in schema.lower()
