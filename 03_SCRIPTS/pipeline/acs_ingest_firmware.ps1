# ACS Master Pipeline: acs_ingest_firmware.ps1
# Purpose: End-to-end firmware ingestion pipeline (6 stages)
# Stages: 1.Verify → 2.Extract → 3.Parse → 4.Compare → 5.Correlate → 6.Report
# Inputs: -FirmwarePath (required), -ProjectId (optional), -ExpectedHash (optional)
# Output: Per-sample folder under 04_ANALYSIS/pipeline_runs/ with JSON + Markdown
# Rules: Read-only. Do not modify firmware. Do not overwrite previous runs.
# Usage: & .\acs_ingest_firmware.ps1 -FirmwarePath "dump.bin" [-ProjectId "proj:gm_colorado_diesel"] [-ExpectedHash "41442C..."]

param(
    [Parameter(Mandatory=$true)]
    [string]$FirmwarePath,
    [string]$ProjectId = "",
    [string]$ExpectedHash = "",
    [string]$AcsRoot = (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $FirmwarePath)) {
    Write-Output "FATAL: Firmware file not found: $FirmwarePath"
    exit 1
}

$timestamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
$fwName = [System.IO.Path]::GetFileNameWithoutExtension($FirmwarePath)
$runId = "${fwName}_${timestamp}"
$outputDir = Join-Path $AcsRoot "04_ANALYSIS\pipeline_runs\$runId"
$modulesDir = Join-Path $AcsRoot "03_SCRIPTS\modules"

if (Test-Path $outputDir) {
    Write-Output "FATAL: Output directory already exists (no overwrite): $outputDir"
    exit 1
}

New-Item -ItemType Directory -Force $outputDir | Out-Null

$results = @{
    run_id       = $runId
    timestamp    = (Get-Date -Format "yyyy-MM-ddTHH:mm:ss")
    firmware     = $FirmwarePath
    project_id   = $ProjectId
    expected_hash = $ExpectedHash
    stages       = @{}
    overall      = "RUNNING"
}

function Write-StageHeader($stage, $name) {
    Write-Output ""
    Write-Output "=========================================="
    Write-Output "  STAGE $stage : $name"
    Write-Output "=========================================="
}

function Save-StageOutput($stageName, $output) {
    $outFile = Join-Path $outputDir "${stageName}.yaml"
    $output | Out-File -FilePath $outFile -Encoding utf8
    return $outFile
}

# ============================================================
# STAGE 1: VERIFY
# ============================================================
Write-StageHeader 1 "FIRMWARE VERIFICATION"

$verifyArgs = @{ FilePath = $FirmwarePath }
if ($ExpectedHash) { $verifyArgs.ExpectedSHA256 = $ExpectedHash }

try {
    $verifyOutput = & "$modulesDir\acs_firmware_verify.ps1" @verifyArgs 2>&1
    $verifyFile = Save-StageOutput "01_verify" $verifyOutput
    Write-Output $verifyOutput

    $verifyText = $verifyOutput -join "`n"
    $hashMatch = if ($verifyText -match 'hash_match:\s*(\S+)') { $Matches[1] } else { "N/A" }
    $archDetected = if ($verifyText -match 'detected_architecture:\s*"([^"]+)"') { $Matches[1] } else { "UNKNOWN" }
    $sizeBytes = if ($verifyText -match 'size_bytes:\s*(\d+)') { [int]$Matches[1] } else { 0 }
    $rchwPresent = if ($verifyText -match 'rchw_present:\s*(\S+)') { $Matches[1] } else { "False" }
    $vleCount = if ($verifyText -match 'vle_branch_count_0x10_0x110:\s*(\d+)') { [int]$Matches[1] } else { 0 }
    $sizeMatch = if ($verifyText -match 'size_match:\s*"([^"]+)"') { $Matches[1] } else { "UNKNOWN" }

    $stage1Pass = ($hashMatch -ne "MISMATCH")
    $results.stages["01_verify"] = @{
        status = if ($stage1Pass) { "PASS" } else { "FAIL" }
        hash_match = $hashMatch
        architecture = $archDetected
        size_bytes = $sizeBytes
        rchw_present = $rchwPresent
        vle_branches = $vleCount
        size_match = $sizeMatch
    }
} catch {
    $results.stages["01_verify"] = @{ status = "ERROR"; error = $_.Exception.Message }
    $stage1Pass = $false
}

if (-not $stage1Pass -and $hashMatch -eq "MISMATCH") {
    Write-Output "PIPELINE ABORT: Hash mismatch - firmware integrity failed."
    $results.overall = "FAIL"
    $results | ConvertTo-Json -Depth 5 | Out-File (Join-Path $outputDir "pipeline_result.json") -Encoding utf8
    exit 1
}

# ============================================================
# STAGE 2: EXTRACT IDENTIFIERS
# ============================================================
Write-StageHeader 2 "IDENTIFIER EXTRACTION"

try {
    $extractOutput = & "$modulesDir\acs_identifier_extract.ps1" -FilePath $FirmwarePath 2>&1
    Save-StageOutput "02_identifiers" $extractOutput | Out-Null
    Write-Output $extractOutput

    $extractText = $extractOutput -join "`n"
    $gmPnCount = ([regex]::Matches($extractText, 'value:\s*"\d{8}"')).Count
    $vinCount = ([regex]::Matches($extractText, 'wmi_decode:')).Count
    $continentalCount = ([regex]::Matches($extractText, 'A2C|CONTI')).Count

    $results.stages["02_identifiers"] = @{
        status = "PASS"
        gm_part_numbers = $gmPnCount
        vin_candidates = $vinCount
        continental_markers = $continentalCount
    }
} catch {
    $results.stages["02_identifiers"] = @{ status = "ERROR"; error = $_.Exception.Message }
}

# ============================================================
# STAGE 3: GM DESCRIPTOR PARSING
# ============================================================
Write-StageHeader 3 "GM DESCRIPTOR PARSING"

try {
    $parseOutput = & "$modulesDir\acs_gm_descriptor_parser.ps1" -FilePath $FirmwarePath 2>&1
    Save-StageOutput "03_descriptors" $parseOutput | Out-Null
    Write-Output $parseOutput

    $parseText = $parseOutput -join "`n"
    $descCount = if ($parseText -match 'descriptors_found:\s*(\d+)') { [int]$Matches[1] } else { 0 }

    $results.stages["03_descriptors"] = @{
        status = "PASS"
        descriptors_found = $descCount
    }
} catch {
    $results.stages["03_descriptors"] = @{ status = "ERROR"; error = $_.Exception.Message }
}

# ============================================================
# STAGE 4: FLASH BLOCK COMPARISON
# ============================================================
Write-StageHeader 4 "FLASH BLOCK COMPARISON"

try {
    $blockOutput = & "$modulesDir\acs_flash_block_compare.ps1" -FilePath $FirmwarePath 2>&1
    Save-StageOutput "04_flash_blocks" $blockOutput | Out-Null
    Write-Output $blockOutput

    $blockText = $blockOutput -join "`n"
    $utilPct = if ($blockText -match 'utilization_pct:\s*([\d.]+)') { $Matches[1] } else { "0" }
    $erasedBlocks = if ($blockText -match 'erased_blocks:\s*(\d+)') { [int]$Matches[1] } else { 0 }

    $results.stages["04_flash_blocks"] = @{
        status = "PASS"
        utilization_pct = $utilPct
        erased_blocks = $erasedBlocks
    }
} catch {
    $results.stages["04_flash_blocks"] = @{ status = "ERROR"; error = $_.Exception.Message }
}

# ============================================================
# STAGE 5: ECOSYSTEM CORRELATION
# ============================================================
Write-StageHeader 5 "ECOSYSTEM CORRELATION"

try {
    $corrArgs = @{}
    if ($archDetected -and $archDetected -ne "UNKNOWN") { $corrArgs.Architecture = $archDetected.Split('(')[0].Trim() }
    if ($sizeBytes -gt 0) { $corrArgs.FlashSize = $sizeBytes }
    $corrArgs.BaselinePath = Join-Path $AcsRoot "05_KNOWLEDGE_BASE\research_library\universal_baseline"

    $corrOutput = & "$modulesDir\acs_ecosystem_correlate.ps1" @corrArgs 2>&1
    Save-StageOutput "05_correlation" $corrOutput | Out-Null
    Write-Output $corrOutput

    $procMatches = ([regex]::Matches($corrOutput, '  - family:')).Count
    $ctrlMatches = ([regex]::Matches($corrOutput, 'controller_family_matches:') | ForEach-Object { 1 }).Count

    $results.stages["05_correlation"] = @{
        status = "PASS"
        processor_matches = $procMatches
        architecture_used = $archDetected
    }
} catch {
    $results.stages["05_correlation"] = @{ status = "ERROR"; error = $_.Exception.Message }
}

# ============================================================
# STAGE 6: REPORT GENERATION
# ============================================================
Write-StageHeader 6 "REPORT GENERATION"

$overallStatus = "PASS"
foreach ($stage in $results.stages.Values) {
    if ($stage.status -eq "FAIL") { $overallStatus = "FAIL"; break }
    if ($stage.status -eq "ERROR") { $overallStatus = "PARTIAL"; break }
}
$results.overall = $overallStatus

$jsonPath = Join-Path $outputDir "pipeline_result.json"
$results | ConvertTo-Json -Depth 5 | Out-File $jsonPath -Encoding utf8

$projLabel = if ($ProjectId) { $ProjectId } else { "(none)" }
$dateLabel = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
$s1status = $results.stages['01_verify'].status
$s2status = $results.stages['02_identifiers'].status
$s3status = $results.stages['03_descriptors'].status
$s4status = $results.stages['04_flash_blocks'].status
$s5status = $results.stages['05_correlation'].status
$fileNames = Get-ChildItem $outputDir | ForEach-Object { $_.Name }
$fileList = ($fileNames | ForEach-Object { "- $_" }) -join [Environment]::NewLine

$mdLines = @()
$mdLines += "# ACS Pipeline Run: $runId"
$mdLines += ""
$mdLines += "**Date:** $dateLabel"
$mdLines += "**Firmware:** $FirmwarePath"
$mdLines += "**Project:** $projLabel"
$mdLines += "**Overall:** $overallStatus"
$mdLines += ""
$mdLines += "## Stage Results"
$mdLines += ""
$mdLines += "Stage - Status - Key Findings"
$mdLines += "1. Verify - $s1status - Hash=$hashMatch, Arch=$archDetected, Size=$sizeBytes bytes"
$mdLines += "2. Extract - $s2status - GM PNs=$gmPnCount, VINs=$vinCount, Continental=$continentalCount"
$mdLines += "3. Parse - $s3status - Descriptors found=$descCount"
$mdLines += "4. Blocks - $s4status - Utilization=${utilPct}%, Erased=$erasedBlocks blocks"
$mdLines += "5. Correlate - $s5status - Processor matches=$procMatches, Arch=$archDetected"
$mdLines += "6. Report - PASS - This report"
$mdLines += ""
$mdLines += "## Files Generated"
$mdLines += ""
$mdLines += $fileList
$mdContent = $mdLines -join "`n"

$mdPath = Join-Path $outputDir "pipeline_summary.md"
$mdContent | Out-File $mdPath -Encoding utf8

Write-Output ""
Write-Output "=========================================="
Write-Output "  PIPELINE COMPLETE: $overallStatus"
Write-Output "  Output: $outputDir"
Write-Output "=========================================="
Write-Output ""
Write-Output "Files:"
foreach ($f in (Get-ChildItem $outputDir)) { Write-Output ("  " + $f.Name) }
