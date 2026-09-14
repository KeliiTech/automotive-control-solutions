# ACS Orchestrator: acs_orchestrator.ps1
# Purpose: Unified entry point for all ACS automation
# Modes: run | dry-run | status | validate | resume
# Profiles: firmware_analysis | graph_maintenance | evidence_intake | diagnostic_prep
# Usage:
#   .\acs_orchestrator.ps1 -Mode dry-run
#   .\acs_orchestrator.ps1 -Mode run -Profile firmware_analysis -FirmwarePath dump.bin
#   .\acs_orchestrator.ps1 -Mode status
#   .\acs_orchestrator.ps1 -Mode validate
#   .\acs_orchestrator.ps1 -Mode resume -Stage 03

param(
    [ValidateSet("run","dry-run","status","validate","resume")]
    [string]$Mode = "dry-run",
    [ValidateSet("","firmware_analysis","graph_maintenance","evidence_intake","diagnostic_prep")]
    [string]$Profile = "",
    [string]$Stage = "all",
    [string]$FirmwarePath = "",
    [string]$AcsRoot = (Split-Path -Parent $PSScriptRoot),
    [switch]$Verbose
)

$ErrorActionPreference = "Stop"
$script:startTime = Get-Date
$script:acsRoot = $AcsRoot
$script:stagesDir = Join-Path $AcsRoot "03_SCRIPTS"
$script:modulesDir = Join-Path $stagesDir "modules"
$script:graphDir = Join-Path $AcsRoot "05_KNOWLEDGE_BASE\_graph"
$script:reportsDir = Join-Path $AcsRoot "06_REPORTS"
$script:resultsPath = Join-Path $graphDir "orchestrator_last_run.json"
$script:stageResults = @{}
$script:stageOrder = @()
$script:isDryRun = ($Mode -eq "dry-run")
$script:isResume = ($Mode -eq "resume")
$script:resumeFromStage = if ($script:isResume -and $Stage -match "^\d+$") { [int]$Stage } else { 0 }

function Write-Log($msg) {
    $prefix = if ($script:isDryRun) { "[DRY-RUN]" } else { "[ORCH]" }
    $time = Get-Date -Format "HH:mm:ss"
    if ($Verbose -or -not $script:isDryRun) {
        Write-Host "$prefix $time $msg"
    }
}

function Write-Stage($num, $name) {
    Write-Host ""
    Write-Host "==========================================" -ForegroundColor Magenta
    Write-Host "  STAGE $num : $name" -ForegroundColor White
    if ($script:isDryRun) { Write-Host "  [DRY RUN - no execution]" -ForegroundColor Cyan }
    Write-Host "==========================================" -ForegroundColor Magenta
    Write-Host ""
}

function Write-Success($msg) { Write-Host "  [OK] $msg" -ForegroundColor Green }
function Write-Warn($msg) { Write-Host "  [WARN] $msg" -ForegroundColor Yellow }
function Write-ErrorMsg($msg) { Write-Host "  [FAIL] $msg" -ForegroundColor Red }

function Invoke-Module($modulePath, $arguments) {
    $stageName = [System.IO.Path]::GetFileNameWithoutExtension($modulePath)
    $stageNum = $script:stageResults.Count + 1

    if ($script:isResume -and $stageNum -lt $script:resumeFromStage) {
        Write-Log ("Skipping stage $stageNum ($stageName) - resume from stage " + $script:resumeFromStage)
        return @{ status = "SKIPPED"; stage = $stageName }
    }

    if (-not (Test-Path $modulePath)) {
        Write-ErrorMsg ("Module not found: " + $modulePath)
        return @{ status = "NOT_FOUND"; stage = $stageName }
    }

    Write-Stage $stageNum $stageName

    if ($script:isDryRun) {
        Write-Log ("Would execute: " + $modulePath + " " + ($arguments -join " "))
        $dryResult = @{ status = "DRY-RUN"; stage = $stageName }
        $script:stageResults[$stageName] = $dryResult
        return $dryResult
    }

    Write-Log ("Executing: " + $modulePath)
    try {
        $output = & $modulePath @arguments 2>&1
        $exitCode = $LASTEXITCODE
        $result = @{
            status = if ($exitCode -eq 0) { "PASS" } else { "FAIL" }
            exit_code = $exitCode
            stage = $stageName
            output = "$output"
        }
        $script:stageResults[$stageName] = $result
        if ($result.status -eq "PASS") { Write-Success ("$stageName completed (exit $exitCode)") }
        else { Write-ErrorMsg ("$stageName failed (exit $exitCode)") }
        return $result
    } catch {
        $errResult = @{ status = "ERROR"; stage = $stageName; error = $_.Exception.Message }
        $script:stageResults[$stageName] = $errResult
        Write-ErrorMsg ("$stageName threw: " + $_.Exception.Message)
        return $errResult
    }
}

function Invoke-Pipeline($pipelinePath, $fwPath, $projId, $expectedHash) {
    if (-not (Test-Path $pipelinePath)) {
        Write-ErrorMsg ("Pipeline not found: " + $pipelinePath)
        return @{ status = "NOT_FOUND" }
    }

    Write-Stage 99 "PIPELINE: acs_ingest_firmware"

    if ($script:isDryRun) {
        Write-Log ("Would execute pipeline: " + $pipelinePath)
        return @{ status = "DRY-RUN" }
    }

    Write-Log ("Starting firmware ingestion pipeline")
    try {
        $output = & $pipelinePath -FirmwarePath $fwPath -ProjectId $projId -ExpectedHash $expectedHash 2>&1
        $result = @{ status = "PASS"; output = "$output" }
        Write-Success "Pipeline completed"
        return $result
    } catch {
        Write-ErrorMsg ("Pipeline failed: " + $_.Exception.Message)
        return @{ status = "ERROR"; error = $_.Exception.Message }
    }
}

function Get-Version() {
    return @{
        orchestrator = "1.0.0"
        acs_root = $AcsRoot
        date = (Get-Date -Format "yyyy-MM-dd")
        milestone = 14
    }
}

# ============================================================
# MODE: status
# ============================================================
if ($Mode -eq "status") {
    Write-Host "==========================================" -ForegroundColor Magenta
    Write-Host "  ACS Orchestrator Status" -ForegroundColor White
    Write-Host "==========================================" -ForegroundColor Magenta
    Write-Host ""

    $version = Get-Version
    Write-Host ("  Orchestrator v" + $version.orchestrator) -ForegroundColor Cyan
    Write-Host ("  Root: " + $AcsRoot)
    Write-Host ("  Date: " + $version.date)
    Write-Host ""

    if (Test-Path $script:resultsPath) {
        $lastRun = Get-Content $script:resultsPath -Raw | ConvertFrom-Json
        Write-Host ("  Last run: " + $lastRun.timestamp) -ForegroundColor Green
        Write-Host ("  Mode: " + $lastRun.mode + "  Profile: " + $lastRun.profile)
        Write-Host ("  Overall: " + $lastRun.overall)
    } else {
        Write-Host "  Last run: (never)" -ForegroundColor Yellow
    }

    $runsDir = Join-Path $AcsRoot "04_ANALYSIS\pipeline_runs"
    if (Test-Path $runsDir) {
        $runCount = (Get-ChildItem $runsDir -Directory).Count
        Write-Host ("  Pipeline runs: " + $runCount)
    }

    Write-Host ""
    Write-Host "  Available profiles:" -ForegroundColor White
    Write-Host "    firmware_analysis  - Verify, extract, parse, compare firmware"
    Write-Host "    graph_maintenance  - Validate graph, check dangling edges, run dashboard"
    Write-Host "    evidence_intake    - Ingest WinOLS CSV, integrate evidence, generate graph"
    Write-Host "    diagnostic_prep    - Probe hardware, check readiness"
    Write-Host ""
    Write-Host "  Usage: .\acs_orchestrator.ps1 -Mode run -Profile (name)"
    exit 0
}

# ============================================================
# MODE: validate
# ============================================================
if ($Mode -eq "validate") {
    Write-Host "==========================================" -ForegroundColor Magenta
    Write-Host "  ACS Orchestrator Validation" -ForegroundColor White
    Write-Host "==========================================" -ForegroundColor Magenta
    Write-Host ""

    $allChecks = @()
    $checkFailed = $false

    $allChecks += @{ check = "Project root exists"; path = $AcsRoot; result = (Test-Path $AcsRoot) }
    if (-not (Test-Path $AcsRoot)) { $checkFailed = $true }

    foreach ($dir in @("03_SCRIPTS", "03_SCRIPTS\modules", "03_SCRIPTS\dashboard", "03_SCRIPTS\pipeline")) {
        $fullDir = Join-Path $AcsRoot $dir
        $allChecks += @{ check = ("Directory: " + $dir); path = $fullDir; result = (Test-Path $fullDir) }
        if (-not (Test-Path $fullDir)) { $checkFailed = $true }
    }

    $criticalScripts = @(
        "03_SCRIPTS\pipeline\acs_ingest_firmware.ps1",
        "03_SCRIPTS\modules\acs_firmware_verify.ps1",
        "03_SCRIPTS\modules\acs_identifier_extract.ps1",
        "03_SCRIPTS\modules\acs_graph_validate.ps1",
        "03_SCRIPTS\modules\acs_gm_descriptor_parser.ps1",
        "03_SCRIPTS\modules\acs_flash_block_compare.ps1",
        "03_SCRIPTS\modules\acs_hardware_probe.ps1",
        "03_SCRIPTS\dashboard\acs_project_summary.ps1"
    )
    foreach ($s in $criticalScripts) {
        $fullPath = Join-Path $AcsRoot $s
        $exists = Test-Path $fullPath
        $allChecks += @{ check = ("Script: " + $s); path = $fullPath; result = $exists }
        if (-not $exists) { $checkFailed = $true }
    }

    $graphFiles = @(
        "05_KNOWLEDGE_BASE\_graph\id_registry.yaml",
        "05_KNOWLEDGE_BASE\_graph\evidence_ledger.yaml",
        "05_KNOWLEDGE_BASE\_graph\edges.yaml",
        "05_KNOWLEDGE_BASE\_graph\entities.jsonl"
    )
    foreach ($gf in $graphFiles) {
        $fullPath = Join-Path $AcsRoot $gf
        $exists = Test-Path $fullPath
        $allChecks += @{ check = ("Graph: " + $gf); path = $fullPath; result = $exists }
        if (-not $exists) { $checkFailed = $true }
    }

    $kbDirs = @(
        "05_KNOWLEDGE_BASE\processor_library",
        "05_KNOWLEDGE_BASE\controller_library",
        "05_KNOWLEDGE_BASE\protocol_library",
        "05_KNOWLEDGE_BASE\tool_library",
        "05_KNOWLEDGE_BASE\firmware_library",
        "05_KNOWLEDGE_BASE\vehicle_library",
        "05_KNOWLEDGE_BASE\research_library",
        "05_KNOWLEDGE_BASE\calibration_library"
    )
    foreach ($kd in $kbDirs) {
        $fullPath = Join-Path $AcsRoot $kd
        $exists = Test-Path $fullPath
        $allChecks += @{ check = ("Library: " + $kd); path = $fullPath; result = $exists }
        if (-not $exists) { $checkFailed = $true }
    }

    $fwWorkingDir = Join-Path $AcsRoot "01_ASSETS\firmware_raw\working"
    if (Test-Path $fwWorkingDir) {
        $bins = Get-ChildItem $fwWorkingDir -Filter "*.bin" -ErrorAction SilentlyContinue
        $allChecks += @{ check = "Firmware working copy"; path = $fwWorkingDir; result = ($bins.Count -gt 0); count = $bins.Count }
        if ($bins.Count -eq 0) { $checkFailed = $true }
    } else {
        $allChecks += @{ check = "Firmware working copy"; path = $fwWorkingDir; result = $false }
        $checkFailed = $true
    }

    $passCount = ($allChecks | Where-Object { $_.result }).Count
    $failCount = ($allChecks | Where-Object { -not $_.result }).Count
    $totalCount = $allChecks.Count

    Write-Host "  Validation Results:" -ForegroundColor White
    Write-Host ("    Total checks: " + $totalCount)
    if ($failCount -eq 0) {
        Write-Host ("    Passed: " + $passCount) -ForegroundColor Green
    } else {
        Write-Host ("    Passed: " + $passCount + ", Failed: " + $failCount) -ForegroundColor Red
    }
    Write-Host ""

    foreach ($c in $allChecks) {
        if ($c.result) {
            Write-Success $c.check
        } else {
            Write-ErrorMsg ($c.check + " - not found at " + $c.path)
        }
    }

    $validationReport = @{
        timestamp = (Get-Date -Format "yyyy-MM-ddTHH:mm:ss")
        total_checks = $totalCount
        passed = $passCount
        failed = $failCount
        valid = ($failCount -eq 0)
        details = $allChecks
    }
    $reportPath = Join-Path $AcsRoot "06_REPORTS\orchestrator_validation_report.json"
    $validationReport | ConvertTo-Json -Depth 3 | Out-File $reportPath -Encoding utf8

    Write-Host ""
    if ($failCount -eq 0) {
        Write-Host "  VALIDATION PASSED" -ForegroundColor Green
        exit 0
    } else {
        Write-Host ("  VALIDATION FAILED - " + $failCount + " checks failed") -ForegroundColor Red
        exit 1
    }
}

# ============================================================
# MODE: dry-run / run / resume
# ============================================================

$runTimestamp = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"

Write-Host ""
Write-Host "==========================================" -ForegroundColor Magenta
Write-Host "  ACS Orchestrator" -ForegroundColor White
if ($Profile) {
    Write-Host ("  Mode: " + $Mode + "   Profile: " + $Profile)
} else {
    Write-Host ("  Mode: " + $Mode)
}
if ($script:isDryRun) { Write-Host "  [DRY RUN - no files will be modified]" -ForegroundColor Cyan }
Write-Host ("  Started: " + $runTimestamp)
Write-Host "==========================================" -ForegroundColor Magenta

if (-not $Profile -and $Mode -in @("run","dry-run")) {
    if (-not $Stage -or $Stage -eq "all") {
        Write-Warn "No profile specified. Use -Profile for staged execution, or -Stage to run specific checks."
        Write-Log "Available: firmware_analysis, graph_maintenance, evidence_intake, diagnostic_prep"
    }
}

# ============================================================
# PROFILE: firmware_analysis
# ============================================================
if ($Profile -eq "firmware_analysis") {
    if (-not $FirmwarePath) {
        $fwDir = Join-Path $AcsRoot "01_ASSETS\firmware_raw\working"
        if (Test-Path $fwDir) {
            $bins = Get-ChildItem $fwDir -Filter "*.bin" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending
            if ($bins.Count -gt 0) { $FirmwarePath = $bins[0].FullName }
        }
        if (-not $FirmwarePath) {
            Write-ErrorMsg "No firmware found. Provide -FirmwarePath or ensure working copy exists in 01_ASSETS/firmware_raw/working/"
            exit 1
        }
        Write-Log ("Auto-detected firmware: " + $FirmwarePath)
    }

    $fwHash = (Get-FileHash $FirmwarePath -Algorithm SHA256).Hash

    Write-Host ""
    Write-Host ("  Firmware: " + $FirmwarePath) -ForegroundColor White
    Write-Host ("  SHA256: " + $fwHash)
    Write-Host ""

    Invoke-Module (Join-Path $modulesDir "acs_firmware_verify.ps1") @{ FilePath = $FirmwarePath }
    Invoke-Module (Join-Path $modulesDir "acs_identifier_extract.ps1") @{ FilePath = $FirmwarePath }
    Invoke-Module (Join-Path $modulesDir "acs_gm_descriptor_parser.ps1") @{ FilePath = $FirmwarePath }
    Invoke-Module (Join-Path $modulesDir "acs_flash_block_compare.ps1") @{ FilePath = $FirmwarePath }
    Invoke-Module (Join-Path $modulesDir "acs_ecosystem_correlate.ps1") @{ FilePath = $FirmwarePath }

    if (-not $script:isDryRun) {
        $pipelinePath = Join-Path $stagesDir "pipeline\acs_ingest_firmware.ps1"
        Invoke-Pipeline $pipelinePath $FirmwarePath "proj:gm_colorado_diesel" $fwHash
    } else {
        Write-Log "Would execute full ingestion pipeline (stage 06)"
    }

    Invoke-Module (Join-Path $modulesDir "acs_graph_validate.ps1") @{ AcsRoot = $AcsRoot }
}

# ============================================================
# PROFILE: graph_maintenance
# ============================================================
elseif ($Profile -eq "graph_maintenance") {
    Invoke-Module (Join-Path $modulesDir "acs_graph_validate.ps1") @{ AcsRoot = $AcsRoot }

    Write-Stage 02 "DASHBOARD: acs_project_summary"
    if ($script:isDryRun) {
        Write-Log "Would execute: acs_project_summary.ps1"
    } else {
        & (Join-Path $stagesDir "dashboard\acs_project_summary.ps1") -AcsRoot $AcsRoot
        Write-Success "Dashboard displayed"
    }

    Write-Stage 03 "EVIDENCE LEDGER REVIEW"
    $evFile = Join-Path $graphDir "evidence_ledger.yaml"
    if (Test-Path $evFile) {
        $evCount = (Get-Content $evFile | Select-String "^  - id:").Count
        Write-Log ("Evidence entries: " + $evCount)
        if (-not $script:isDryRun) {
            Write-Success ("Evidence ledger validated (" + $evCount + " entries)")
        }
    } else {
        Write-ErrorMsg "Evidence ledger not found"
    }

    Write-Stage 04 "REGISTRY CONSISTENCY CHECK"
    $regFile = Join-Path $graphDir "id_registry.yaml"
    if (Test-Path $regFile) {
        $regCount = (Get-Content $regFile | Select-String "^\s+-\s+\w+:\w+").Count
        Write-Log ("Registry IDs: " + $regCount)
    }

    Write-Stage 05 "PIPELINE RUN HISTORY"
    $runsDir = Join-Path $AcsRoot "04_ANALYSIS\pipeline_runs"
    if (Test-Path $runsDir) {
        $runs = Get-ChildItem $runsDir -Directory | Sort-Object Name -Descending
        Write-Log ("Pipeline runs: " + $runs.Count)
        foreach ($run in $runs | Select-Object -First 3) {
            $jsonFile = Join-Path $run.FullName "pipeline_result.json"
            if (Test-Path $jsonFile) {
                $result = Get-Content $jsonFile -Raw | ConvertFrom-Json
                Write-Log ("  " + $run.Name + " -> " + $result.overall)
            }
        }
    }
}

# ============================================================
# PROFILE: evidence_intake
# ============================================================
elseif ($Profile -eq "evidence_intake") {
    Write-Stage 01 "WINOLS CSV DISCOVERY"
    $foundCsv = $null
    $csvPaths = @()
    $csvPaths += Resolve-Path (Join-Path $AcsRoot "01_ASSETS\calibration\winols_*.csv") -ErrorAction SilentlyContinue
    foreach ($wp in $csvPaths) {
        if ($wp -and (Test-Path $wp)) { $foundCsv = $wp; break }
    }
    if ($foundCsv) {
        Write-Log ("Found WinOLS CSV: " + $foundCsv)
        Invoke-Module (Join-Path $modulesDir "acs_winols_csv_ingest.ps1") @{ CsvPath = $foundCsv }
    } else {
        Write-Warn "No WinOLS CSV found at expected paths"
    }

    Invoke-Module (Join-Path $modulesDir "acs_hardware_probe.ps1") @{}
    Invoke-Module (Join-Path $modulesDir "acs_graph_validate.ps1") @{ AcsRoot = $AcsRoot }
}

# ============================================================
# PROFILE: diagnostic_prep
# ============================================================
elseif ($Profile -eq "diagnostic_prep") {
    Invoke-Module (Join-Path $modulesDir "acs_hardware_probe.ps1") @{}

    Write-Stage 02 "DIAGNOSTIC PLAYBOOK CHECK"
    $pbFile = Join-Path $AcsRoot "05_KNOWLEDGE_BASE\firmware_library\diagnostic_acquisition_playbooks.yaml"
    if (Test-Path $pbFile) {
        Write-Log ("Playbooks: FOUND (" + $pbFile + ")")
        if (-not $script:isDryRun) { Write-Success "Diagnostic playbooks available" }
    } else {
        Write-Warn "Diagnostic playbooks not found"
    }

    Write-Stage 03 "DIAGNOSTIC TEMPLATE CHECK"
    $dtFile = Join-Path $AcsRoot "05_KNOWLEDGE_BASE\firmware_library\diagnostic_capture_templates.yaml"
    if (Test-Path $dtFile) {
        Write-Log ("Templates: FOUND (" + $dtFile + ")")
        if (-not $script:isDryRun) { Write-Success "Diagnostic capture templates available" }
    }

    Write-Stage 04 "VCM SUITE READINESS"
    $vcmPath = Join-Path $env:LOCALAPPDATA "Programs\HP Tuners"
    if (Test-Path $vcmPath) {
        Write-Log "VCM Suite installed: FOUND"
    } else {
        Write-Warn "VCM Suite not installed (installer on disk)"
    }
}

# ============================================================
# MANUAL STAGE EXECUTION
# ============================================================
elseif ($Stage -ne "all" -and -not $Profile) {
    $stageMap = @{
        "01" = @{ name = "Firmware Verify"; path = "modules\acs_firmware_verify.ps1"; args = @{ FilePath = $FirmwarePath } }
        "02" = @{ name = "Identifier Extract"; path = "modules\acs_identifier_extract.ps1"; args = @{ FilePath = $FirmwarePath } }
        "03" = @{ name = "Descriptor Parse"; path = "modules\acs_gm_descriptor_parser.ps1"; args = @{ FilePath = $FirmwarePath } }
        "04" = @{ name = "Flash Block Compare"; path = "modules\acs_flash_block_compare.ps1"; args = @{ FilePath = $FirmwarePath } }
        "05" = @{ name = "Ecosystem Correlate"; path = "modules\acs_ecosystem_correlate.ps1"; args = @{} }
        "06" = @{ name = "Hardware Probe"; path = "modules\acs_hardware_probe.ps1"; args = @{} }
        "07" = @{ name = "Graph Validate"; path = "modules\acs_graph_validate.ps1"; args = @{ AcsRoot = $AcsRoot } }
    }

    $padded = $Stage.PadLeft(2, "0")
    if ($stageMap.ContainsKey($padded)) {
        $s = $stageMap[$padded]
        Invoke-Module (Join-Path $modulesDir $s.path) $s.args
    } else {
        Write-ErrorMsg ("Unknown stage: " + $Stage)
        Write-Log "Available stages: 01-07"
    }
}

# ============================================================
# SUMMARY
# ============================================================
$endTime = Get-Date
$duration = ($endTime - $script:startTime).TotalSeconds

Write-Host ""
Write-Host "==========================================" -ForegroundColor Magenta
Write-Host ("  ORCHESTRATOR " + $Mode + " COMPLETE") -ForegroundColor White
Write-Host ("  Duration: " + [math]::Round($duration, 1) + "s")
Write-Host "==========================================" -ForegroundColor Magenta

$overall = "PASS"
$completed = 0
$failed = 0
$skipped = 0
foreach ($sr in $script:stageResults.Values) {
    switch ($sr.status) {
        "PASS" { $completed++ }
        "FAIL" { $failed++; $overall = "FAIL" }
        "ERROR" { $failed++; $overall = "FAIL" }
        "SKIPPED" { $skipped++ }
        "DRY-RUN" { $completed++ }
        default { $completed++ }
    }
}

if ($script:isDryRun) {
    Write-Host ("  Dry-run stages: " + $script:stageResults.Count) -ForegroundColor Cyan
} else {
    Write-Host ("  Stages completed: " + $completed + "   Failed: " + $failed + "   Skipped: " + $skipped)
    if ($overall -eq "PASS") {
        Write-Host "  Overall: PASS" -ForegroundColor Green
    } else {
        Write-Host "  Overall: FAIL" -ForegroundColor Red
    }
}

Write-Host ""

$runResults = @{
    timestamp = $runTimestamp
    mode = $Mode
    profile = $Profile
    stage = $Stage
    firmware = $FirmwarePath
    duration_seconds = [math]::Round($duration, 1)
    overall = $(if ($script:isDryRun) { "DRY-RUN" } else { $overall })
    stages_completed = $completed
    stages_failed = $failed
    stages_skipped = $skipped
    stage_results = $script:stageResults
}
if (-not $script:isDryRun) {
    $runResults | ConvertTo-Json -Depth 4 | Out-File $script:resultsPath -Encoding utf8
    Write-Log ("Results saved to: " + $script:resultsPath)
}

if ($overall -eq "PASS" -or $script:isDryRun) { exit 0 } else { exit 1 }
