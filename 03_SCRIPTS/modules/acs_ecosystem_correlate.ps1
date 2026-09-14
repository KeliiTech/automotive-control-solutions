# ACS Module: acs_ecosystem_correlate.ps1
# Purpose: Cross-reference firmware/vehicle evidence against universal baseline indexes
#          to find matching ecosystems and confidence levels
# Inputs: -Architecture (e.g. "PowerPC e200 VLE"), -FlashSize (bytes), -Supplier (e.g. "Continental"),
#         -Vehicle (e.g. "Chevrolet Colorado"), -FuelType (e.g. "diesel"), -BaselinePath (index dir)
# Outputs: Machine-readable YAML with matching ecosystems, evidence, unknowns
# Usage: & .\acs_ecosystem_correlate.ps1 -Architecture "PowerPC e200 VLE" -FlashSize 4194304 -Supplier "Continental"

param(
    [string]$Architecture = "",
    [int]$FlashSize = 0,
    [string]$Supplier = "",
    [string]$Vehicle = "",
    [string]$FuelType = "",
    [string]$BaselinePath = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) "05_KNOWLEDGE_BASE\research_library\universal_baseline")
)

$timestamp = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"

Write-Output "# ACS Ecosystem Correlation Report"
Write-Output "# Generated: $timestamp"
Write-Output "# Module: acs_ecosystem_correlate.ps1"
Write-Output "---"
Write-Output "query:"
Write-Output "  architecture: `"$Architecture`""
Write-Output "  flash_size_bytes: $FlashSize"
Write-Output "  supplier: `"$Supplier`""
Write-Output "  vehicle: `"$Vehicle`""
Write-Output "  fuel_type: `"$FuelType`""
Write-Output ""

# Load baseline CSVs
$results = @()

# 1. Match processor ecosystem
if (Test-Path "$BaselinePath\processor_ecosystem_index.csv") {
    $procIndex = Import-Csv "$BaselinePath\processor_ecosystem_index.csv"
    Write-Output "processor_matches:"
    $matched = $false
    foreach ($row in $procIndex) {
        $archMatch = $false
        $sizeMatch = $false
        if ($Architecture -and $row.architecture -match [regex]::Escape($Architecture.Split(' ')[0])) { $archMatch = $true }
        if ($FlashSize -gt 0) {
            $flashDesc = $row.common_ecu_use + " " + $row.representative_parts
            if ($FlashSize -eq 4194304 -and ($flashDesc -match '4 MB' -or $flashDesc -match '4MB' -or $row.representative_parts -match '5674F|5644A')) { $sizeMatch = $true }
            if ($FlashSize -eq 2097152 -and ($flashDesc -match '2 MB' -or $flashDesc -match '2MB')) { $sizeMatch = $true }
        }
        if ($archMatch -or $sizeMatch) {
            Write-Output "  - family: `"$($row.processor_family)`""
            Write-Output "    parts: `"$($row.representative_parts)`""
            Write-Output "    architecture: `"$($row.architecture)`""
            Write-Output "    match_type: `"$(if ($archMatch -and $sizeMatch) {'arch+size'} elseif ($archMatch) {'arch'} else {'size'})`""
            Write-Output "    confidence: `"$($row.confidence)`""
            $matched = $true
        }
    }
    if (-not $matched) { Write-Output "  none_matched: true" }
}

# 2. Match controller family
if (Test-Path "$BaselinePath\controller_family_index.csv") {
    $ctrlIndex = Import-Csv "$BaselinePath\controller_family_index.csv"
    Write-Output ""
    Write-Output "controller_family_matches:"
    $matched = $false
    foreach ($row in $ctrlIndex) {
        $supplierMatch = $Supplier -and $row.supplier -match [regex]::Escape($Supplier)
        $vehicleMatch = $Vehicle -and $row.known_vehicle_groups -match [regex]::Escape($Vehicle.Split(' ')[0])
        if ($supplierMatch -or $vehicleMatch) {
            Write-Output "  - family: `"$($row.controller_family)`""
            Write-Output "    supplier: `"$($row.supplier)`""
            Write-Output "    known_oems: `"$($row.known_oems)`""
            Write-Output "    likely_processors: `"$($row.likely_processors)`""
            Write-Output "    match_type: `"$(if ($supplierMatch -and $vehicleMatch) {'supplier+vehicle'} elseif ($supplierMatch) {'supplier'} else {'vehicle'})`""
            Write-Output "    confidence: `"$($row.confidence)`""
            $matched = $true
        }
    }
    if (-not $matched) { Write-Output "  none_matched: true" }
}

# 3. Match manufacturer
if ($Vehicle -and (Test-Path "$BaselinePath\manufacturer_index.csv")) {
    $mfrIndex = Import-Csv "$BaselinePath\manufacturer_index.csv"
    Write-Output ""
    Write-Output "manufacturer_matches:"
    $matched = $false
    foreach ($row in $mfrIndex) {
        if ($row.manufacturer -match [regex]::Escape($Vehicle.Split(' ')[0])) {
            Write-Output "  - manufacturer: `"$($row.manufacturer)`""
            Write-Output "    ecu_suppliers: `"$($row.common_ecu_suppliers)`""
            Write-Output "    protocols: `"$($row.common_protocols)`""
            Write-Output "    service_url: `"$($row.official_service_info_url)`""
            Write-Output "    confidence: `"$($row.confidence)`""
            $matched = $true
        }
    }
    if (-not $matched) { Write-Output "  none_matched: true" }
}

# 4. Match tools
if ($Supplier -and (Test-Path "$BaselinePath\tool_capability_index.csv")) {
    $toolIndex = Import-Csv "$BaselinePath\tool_capability_index.csv"
    Write-Output ""
    Write-Output "tool_matches:"
    foreach ($row in $toolIndex) {
        if ($row.supported_domains -match [regex]::Escape($Supplier) -or
            ($Vehicle -and $row.supported_domains -match [regex]::Escape($Vehicle.Split(' ')[0]))) {
            Write-Output "  - tool: `"$($row.tool)`""
            Write-Output "    purpose: `"$($row.purpose)`""
            Write-Output "    confidence: `"$($row.confidence)`""
        }
    }
}

Write-Output ""
Write-Output "unknowns:"
if (-not $Architecture) { Write-Output "  - architecture: not provided" }
if ($FlashSize -eq 0) { Write-Output "  - flash_size: not provided" }
if (-not $Supplier) { Write-Output "  - supplier: not provided" }
if (-not $Vehicle) { Write-Output "  - vehicle: not provided" }
if (-not $FuelType) { Write-Output "  - fuel_type: not provided" }
Write-Output "---"
