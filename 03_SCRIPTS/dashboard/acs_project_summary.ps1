# ACS Dashboard: acs_project_summary.ps1
# Purpose: Print a privacy-safe, repository-relative ACS project summary.
# Output: Aggregate counts and capability state only; no VINs, serials, or customer paths.

param(
    [string]$AcsRoot = (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
)

$ErrorActionPreference = "Stop"
$divider = "=" * 70
$graphDir = Join-Path $AcsRoot "05_KNOWLEDGE_BASE\_graph"
$kbDir = Join-Path $AcsRoot "05_KNOWLEDGE_BASE"
$scriptsDir = Join-Path $AcsRoot "03_SCRIPTS"

function Write-Section([string]$Title) {
    Write-Host ""
    Write-Host $divider -ForegroundColor Cyan
    Write-Host ("  " + $Title) -ForegroundColor White
    Write-Host $divider -ForegroundColor Cyan
}

function Write-Row([string]$Label, [object]$Value, [string]$State = "") {
    $labelPad = $Label.PadRight(34)
    Write-Host ("  " + $labelPad + $Value) -NoNewline
    if ($State) {
        $color = switch ($State) {
            "READY" { "Green" }
            "PARTIAL" { "Yellow" }
            "MISSING" { "Red" }
            default { "Gray" }
        }
        Write-Host (" [" + $State + "]") -ForegroundColor $color
    } else {
        Write-Host ""
    }
}

function Get-FileCount([string]$Path, [string]$Filter = "*") {
    if (-not (Test-Path $Path)) { return 0 }
    return @(Get-ChildItem -LiteralPath $Path -File -Filter $Filter -ErrorAction SilentlyContinue).Count
}

function Get-RecursiveFileCount([string]$Path, [string]$Filter = "*") {
    if (-not (Test-Path $Path)) { return 0 }
    return @(Get-ChildItem -LiteralPath $Path -Recurse -File -Filter $Filter -ErrorAction SilentlyContinue).Count
}

Write-Host ""
Write-Host $divider -ForegroundColor Cyan
Write-Host "     ACS - Automotive Control Solutions" -ForegroundColor White
Write-Host "     Privacy-Safe Project Dashboard" -ForegroundColor Gray
Write-Host ("     " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss")) -ForegroundColor Gray
Write-Host $divider -ForegroundColor Cyan

Write-Section "REPOSITORY"
Write-Row "Root" $AcsRoot
Write-Row "Architecture documents" (Get-FileCount (Join-Path $AcsRoot "02_DOCS") "*.md")
Write-Row "PowerShell source files" (Get-RecursiveFileCount $scriptsDir "*.ps1")
Write-Row "Python source files" (Get-RecursiveFileCount $scriptsDir "*.py")
Write-Row "Test files" (Get-FileCount (Join-Path $scriptsDir "tests") "test_*.py")

Write-Section "SAFE EXECUTION BOUNDARY"
Write-Row "Host heartbeat" "OS metadata only" "READY"
Write-Row "Post-session evidence intake" "Authorized logs only" "PARTIAL"
Write-Row "Offline firmware analysis" "Input required; no firmware writes" "PARTIAL"
Write-Row "Live vehicle transmission" "Not exposed by dashboard" "MISSING"
Write-Row "Programming/coding" "Requires separate approval and safety gates" "MISSING"

Write-Section "OFFLINE AUTOMATION"
$automation = @(
    @{ Name = "Orchestrator"; Path = (Join-Path $scriptsDir "acs_orchestrator.ps1") },
    @{ Name = "Firmware ingestion pipeline"; Path = (Join-Path $scriptsDir "pipeline\acs_ingest_firmware.ps1") },
    @{ Name = "Graph validator"; Path = (Join-Path $scriptsDir "modules\acs_graph_validate.ps1") },
    @{ Name = "Heartbeat observer"; Path = (Join-Path $scriptsDir "heartbeat\acs_heartbeat.py") }
)
foreach ($item in $automation) {
    $state = if (Test-Path $item.Path) { "READY" } else { "MISSING" }
    Write-Row $item.Name ([System.IO.Path]::GetFileName($item.Path)) $state
}

Write-Section "KNOWLEDGE AND RUNTIME SEPARATION"
Write-Row "Knowledge-base files" (Get-RecursiveFileCount $kbDir "*.yaml")
Write-Row "Graph directory present" (Test-Path $graphDir)
Write-Row "Runtime reports tracked" "No; excluded by publication policy" "READY"
Write-Row "Firmware binaries tracked" "No; excluded by publication policy" "READY"
Write-Row "VIN/device identifiers displayed" "No" "READY"

Write-Section "CURRENT ORCHESTRATOR STATE"
$lastRunPath = Join-Path $graphDir "orchestrator_last_run.json"
if (Test-Path $lastRunPath) {
    try {
        $lastRun = Get-Content -LiteralPath $lastRunPath -Raw | ConvertFrom-Json
        Write-Row "Last run timestamp" $lastRun.timestamp
        Write-Row "Last run mode" $lastRun.mode
        Write-Row "Last run profile" $lastRun.profile
        Write-Row "Last run status" $lastRun.overall
    } catch {
        Write-Row "Last run state" "Unreadable runtime artifact" "PARTIAL"
    }
} else {
    Write-Row "Last run state" "No runtime artifact" "PARTIAL"
}

Write-Host ""
Write-Host "Dashboard complete. No files or vehicle interfaces were modified." -ForegroundColor Green
