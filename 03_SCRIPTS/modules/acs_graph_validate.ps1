# ACS Module: acs_graph_validate.ps1
# Purpose: Validate knowledge graph integrity (no dangling edges, all IDs resolvable, evidence consistency)
# Inputs: -AcsRoot (project root; defaults to the repository root)
# Outputs: Machine-readable YAML validation report + exit code (0 = clean, 1 = warnings, 2 = errors)
# Usage: & .\acs_graph_validate.ps1 [-AcsRoot "C:\path\to\ACS"] [-ReportFile "report.yaml"]

param(
    [string]$AcsRoot = (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)),
    [string]$ReportFile = ""
)

$ErrorActionPreference = "Stop"
$timestamp = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"
$graphDir = Join-Path $AcsRoot "05_KNOWLEDGE_BASE\_graph"
$kbDir = Join-Path $AcsRoot "05_KNOWLEDGE_BASE"

$issues = @()
$warnings = @()
$errors = @()

Write-Output "# ACS Graph Validation Report"
Write-Output "# Generated: $timestamp"
Write-Output "# Module: acs_graph_validate.ps1"
Write-Output "---"

# ---- STEP 1: Build complete ID registry from all YAML + entities.jsonl ----
Write-Output "step_1_build_id_registry:"
$allIds = New-Object System.Collections.Generic.HashSet[string]

# Scan all YAML files (skip _graph/)
Get-ChildItem $kbDir -Recurse -Filter *.yaml -File | Where-Object { $_.FullName -notmatch '\\_graph\\' } | ForEach-Object {
    $content = Get-Content $_.FullName -Raw
    [regex]::Matches($content, '^(?:-\s+)?(?:id|stable_id):\s*(\S+)', 'Multiline') | ForEach-Object {
        [void]$allIds.Add($_.Groups[1].Value)
    }
    # Also check for entity-style nested ids
    [regex]::Matches($content, '(?:^|\n)\s{2,}- id:\s*(\S+)', 'Multiline') | ForEach-Object {
        [void]$allIds.Add($_.Groups[1].Value)
    }
}

# Scan entities.jsonl
$ejsonl = Join-Path $graphDir "entities.jsonl"
if (Test-Path $ejsonl) {
    Get-Content $ejsonl | ForEach-Object {
        if ($_ -match '"stable_id"\s*:\s*"([^"]+)"') {
            [void]$allIds.Add($Matches[1])
        }
    }
}

# Scan id_registry.yaml
$regFile = Join-Path $graphDir "id_registry.yaml"
$regIds = New-Object System.Collections.Generic.HashSet[string]
if (Test-Path $regFile) {
    Get-Content $regFile | ForEach-Object {
        if ($_ -match '^\s*-\s+(.+)$') {
            [void]$regIds.Add($Matches[1].Trim())
        }
    }
}

# Add known whitelist IDs
@('asset:acs_inventory') | ForEach-Object { [void]$allIds.Add($_) }

Write-Output "  total_ids_found: $($allIds.Count)"
Write-Output "  registry_ids: $($regIds.Count)"

# ---- STEP 2: Validate edges.yaml (canonical graph) ----
Write-Output ""
Write-Output "step_2_validate_edges_yaml:"

$edgeFiles = @(
    @{Path = Join-Path $graphDir "edges.yaml"; Name = "edges.yaml"},
    @{Path = Join-Path $graphDir "edges_firmware_structure.yaml"; Name = "edges_firmware_structure.yaml"},
    @{Path = Join-Path $graphDir "edges_firmware_descriptor.yaml"; Name = "edges_firmware_descriptor.yaml"}
)

$totalEdges = 0
$danglingEdges = 0
$edgeDetails = @()

foreach ($ef in $edgeFiles) {
    if (-not (Test-Path $ef.Path)) {
        $warnings += "Edge file not found: $($ef.Name)"
        continue
    }

    $yamlContent = Get-Content $ef.Path -Raw
    # Extract edge records
    $edgeMatches = [regex]::Matches($yamlContent, '- \{ from:\s*(\S+),\s*edge:\s*(\S+),\s*to:\s*(\S+),', 'Multiline')

    foreach ($m in $edgeMatches) {
        $totalEdges++
        $from = $m.Groups[1].Value.Trim()
        $edgeType = $m.Groups[2].Value.Trim()
        $to = $m.Groups[3].Value.Trim()

        $fromOk = $allIds.Contains($from)
        $toOk = $allIds.Contains($to)

        if (-not $fromOk -or -not $toOk) {
            $danglingEdges++
            $missing = @()
            if (-not $fromOk) { $missing += "from=$from" }
            if (-not $toOk) { $missing += "to=$to" }
            $errMsg = "$($ef.Name): dangling edge $from --$edgeType--> $to ($($missing -join ', '))"
            $errors += $errMsg
            $edgeDetails += @{file = $ef.Name; from = $from; edge = $edgeType; to = $to; status = "DANGLING"; reason = $missing -join ', '}
        } else {
            $edgeDetails += @{file = $ef.Name; from = $from; edge = $edgeType; to = $to; status = "OK"}
        }
    }
}

Write-Output "  edge_files_found: $($edgeFiles.Count)"
Write-Output "  total_edges: $totalEdges"
Write-Output "  dangling_edges: $danglingEdges"
Write-Output "  ok_edges: $($totalEdges - $danglingEdges)"

# ---- STEP 3: Validate evidence_ledger.yaml structure ----
Write-Output ""
Write-Output "step_3_validate_evidence_ledger:"

$ledgerFile = Join-Path $graphDir "evidence_ledger.yaml"
$evidenceCount = 0
$evidenceMissingClaim = 0
$evidenceMissingConfidence = 0

if (Test-Path $ledgerFile) {
    $ledgerContent = Get-Content $ledgerFile -Raw
    $evBlocks = $ledgerContent -split '(?=^\s+- id:)' -split '(?=^\s+- id:)' | Where-Object { $_ -match 'id:' }

    foreach ($block in $evBlocks) {
        $evidenceCount++
        if ($block -notmatch 'claim:') { $evidenceMissingClaim++ }
        if ($block -notmatch 'confidence:') { $evidenceMissingConfidence++ }
    }
}

Write-Output "  evidence_entries: $evidenceCount"
Write-Output "  entries_missing_claim: $evidenceMissingClaim"
Write-Output "  entries_missing_confidence: $evidenceMissingConfidence"

# ---- STEP 4: Check library directory completeness ----
Write-Output ""
Write-Output "step_4_check_library_directories:"

$libraries = @(
    @{Name = "architecture_library"; Required = @("_architectures.yaml"); Optional = @()},
    @{Name = "calibration_library"; Required = @(); Optional = @()},
    @{Name = "controller_library"; Required = @("controller_index.csv"); Optional = @()},
    @{Name = "firmware_library"; Required = @(); Optional = @()},
    @{Name = "hardware_library"; Required = @(); Optional = @()},
    @{Name = "processor_library"; Required = @("processor_index.csv", "_architectures.yaml"); Optional = @()},
    @{Name = "protocol_library"; Required = @("protocol_index.csv"); Optional = @()},
    @{Name = "tool_library"; Required = @("tool_index.csv"); Optional = @()},
    @{Name = "tuning_library"; Required = @(); Optional = @()},
    @{Name = "validation_library"; Required = @(); Optional = @()},
    @{Name = "vehicle_library"; Required = @(); Optional = @()}
)

$libraryStatus = @()
foreach ($lib in $libraries) {
    $libPath = Join-Path $kbDir $lib.Name
    $exists = Test-Path $libPath
    $fileCount = 0
    $missingRequired = @()

    if ($exists) {
        $fileCount = (Get-ChildItem $libPath -File -ErrorAction SilentlyContinue).Count
        foreach ($req in $lib.Required) {
            $reqPath = Join-Path $libPath $req
            if (-not (Test-Path $reqPath)) {
                $missingRequired += $req
            }
        }
        if (-not (Test-Path (Join-Path $libPath "README.md"))) {
            $warnings += "Library $($lib.Name) missing README.md"
        }
    }

    $libraryStatus += @{
        name = $lib.Name
        exists = $exists
        file_count = $fileCount
        missing_required = $missingRequired
    }

    Write-Output "  $($lib.Name): exists=$exists files=$fileCount missing_required=$($missingRequired -join ',')"
}

# ---- STEP 5: Check duplicate IDs across canonical files ----
Write-Output ""
Write-Output "step_5_duplicate_id_check:"

$idOccurrences = @{}
Get-ChildItem $kbDir -Recurse -Filter *.yaml -File | Where-Object { $_.FullName -notmatch '\\_graph\\' } | ForEach-Object {
    $content = Get-Content $_.FullName -Raw
    [regex]::Matches($content, '^(?:-\s+)?(?:id|stable_id):\s*(\S+)', 'Multiline') | ForEach-Object {
        $idVal = $_.Groups[1].Value
        if (-not $idOccurrences.ContainsKey($idVal)) {
            $idOccurrences[$idVal] = @()
        }
        $idOccurrences[$idVal] += $_.FullName
    }
}

$duplicateIds = $idOccurrences.GetEnumerator() | Where-Object { $_.Value.Count -gt 1 }
Write-Output "  duplicate_ids_found: $($duplicateIds.Count)"
foreach ($d in $duplicateIds) {
    $errMsg = "Duplicate ID '$($d.Key)' in $($d.Value -join ', ')"
    $errors += $errMsg
    Write-Output "    $($d.Key): $($d.Value.Count) occurrences"
}

# ---- STEP 6: Registry vs actual file scan mismatch ----
Write-Output ""
Write-Output "step_6_registry_consistency:"

# IDs in files but not in registry
$inFilesNotRegistry = New-Object System.Collections.Generic.List[string]
foreach ($id in $allIds) {
    if (-not $regIds.Contains($id)) {
        # Skip non-canonical IDs like seg:*, finding:*, region:*, boundary:*, desc:*, csum:*, ident:*
        if ($id -notmatch '^(seg:|finding:|region:|boundary:|desc:|csum:|ident:|veh:|tg:|ext:)') {
            $inFilesNotRegistry.Add($id)
        }
    }
}

# IDs in registry but not in files
$inRegistryNotFiles = New-Object System.Collections.Generic.List[string]
foreach ($id in $regIds) {
    if (-not $allIds.Contains($id)) {
        $inRegistryNotFiles.Add($id)
    }
}

Write-Output "  ids_in_files_not_registry: $($inFilesNotRegistry.Count)"
foreach ($id in $inFilesNotRegistry) { Write-Output "    $id" }
Write-Output "  ids_in_registry_not_files: $($inRegistryNotFiles.Count)"
foreach ($id in $inRegistryNotFiles) { Write-Output "    $id" }

# ---- SUMMARY ----
Write-Output ""
Write-Output "summary:"
$exitCode = 0
if ($errors.Count -gt 0) { $exitCode = 2 }
elseif ($warnings.Count -gt 0) { $exitCode = 1 }

Write-Output "  exit_code: $exitCode"
Write-Output "  errors: $($errors.Count)"
Write-Output "  warnings: $($warnings.Count)"
Write-Output "  timestamp: $timestamp"

Write-Output ""
Write-Output "errors:"
foreach ($e in $errors) { Write-Output "  - `"$e`"" }
if ($errors.Count -eq 0) { Write-Output "  []" }

Write-Output ""
Write-Output "warnings:"
foreach ($w in $warnings) { Write-Output "  - `"$w`"" }
if ($warnings.Count -eq 0) { Write-Output "  []" }

Write-Output "---"

if ($ReportFile) {
    $reportContent = @"
# ACS Graph Validation Report (saved)
timestamp: $timestamp
total_ids: $($allIds.Count)
registry_ids: $($regIds.Count)
total_edges: $totalEdges
dangling_edges: $danglingEdges
evidence_entries: $evidenceCount
duplicate_ids: $($duplicateIds.Count)
errors: $($errors.Count)
warnings: $($warnings.Count)
exit_code: $exitCode
"@
    Set-Content $ReportFile $reportContent -Encoding utf8
    Write-Output "Report saved to: $ReportFile"
}

exit $exitCode
