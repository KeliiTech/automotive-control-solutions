# ACS Module: acs_identifier_extract.ps1
# Purpose: Extract printable identifiers from firmware binary (GM PNs, VIN, Continental markers, OS IDs)
# Inputs: -FilePath, -MinLength, optional -PrivateOutput for raw identifiers
# Outputs: Machine-readable YAML with categorized identifiers
# Usage: & .\acs_identifier_extract.ps1 -FilePath "dump.bin" [-MinLength 6]

param(
    [Parameter(Mandatory=$true)]
    [string]$FilePath,
    [int]$MinLength = 6,
    [switch]$PrivateOutput
)

if (-not (Test-Path $FilePath)) {
    Write-Output "error: File not found: $FilePath"
    exit 1
}

$timestamp = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"
$bytes = [System.IO.File]::ReadAllBytes($FilePath)
$size = $bytes.Length

# Extract printable ASCII strings with offsets
$strings = @()
$current = ""
$startOffset = 0

for ($i = 0; $i -lt $size; $i++) {
    $b = $bytes[$i]
    if ($b -ge 0x20 -and $b -le 0x7E) {
        if ($current.Length -eq 0) { $startOffset = $i }
        $current += [char]$b
    } else {
        if ($current.Length -ge $MinLength) {
            $strings += [PSCustomObject]@{ Offset = $startOffset; Text = $current }
        }
        $current = ""
    }
}
if ($current.Length -ge $MinLength) {
    $strings += [PSCustomObject]@{ Offset = $startOffset; Text = $current }
}

# Categorize identifiers
$gmPartNumbers = $strings | Where-Object { $_.Text -match '^\d{8}$' -or $_.Text -match '^\d{8}[A-Z]{2}$' }
$vinCandidates = $strings | Where-Object { $_.Text -match '^[A-HJ-NPR-Z0-9]{17}$' }
$gmOsIds = $strings | Where-Object { $_.Text -match 'GM_E\d{4}' }
$continentalIds = $strings | Where-Object { $_.Text -match 'A2C\d+' -or $_.Text -match 'CONTI\d+' }
$calNames = $strings | Where-Object { $_.Text -match '^K[aeit][A-Za-z0-9_]{4,}' }
$softwareVersions = $strings | Where-Object { $_.Text -match '_P\d{2}$' -or $_.Text -match '_R\d{2}$' }

Write-Output "# ACS Identifier Extraction Report"
Write-Output "# Generated: $timestamp"
Write-Output "# Module: acs_identifier_extract.ps1"
Write-Output "---"
Write-Output "file: `"$([System.IO.Path]::GetFileName($FilePath))`""
Write-Output "size_bytes: $size"
Write-Output "total_strings_found: $($strings.Count)"
Write-Output "min_length: $MinLength"
Write-Output ""
Write-Output "gm_part_numbers:"
foreach ($pn in $gmPartNumbers | Select-Object -First 20) {
    Write-Output "  - offset: `"0x$($pn.Offset.ToString('X6'))`""
    Write-Output "    value: `"$($pn.Text)`""
}

Write-Output "vin_candidates:"
foreach ($vin in $vinCandidates | Select-Object -First 5) {
    Write-Output "  - offset: `"0x$($vin.Offset.ToString('X6'))`""
    if ($PrivateOutput) {
        Write-Output "    value: `"$($vin.Text)`""
    } else {
        Write-Output "    value: `"[REDACTED-VIN]`""
    }
    # Basic WMI decode
    $wmi = $vin.Text.Substring(0, 3)
    $wmiNote = switch -Wildcard ($wmi) {
        "1G*" { "General Motors USA" }
        "1GC*" { "Chevrolet truck USA" }
        "2G*" { "General Motors Canada" }
        "3G*" { "General Motors Mexico" }
        "1F*" { "Ford USA" }
        "WBA*" { "BMW Germany" }
        "WVW*" { "Volkswagen Germany" }
        default { "lookup required" }
    }
    Write-Output "    wmi_decode: `"$wmiNote`""
}

Write-Output "gm_os_identifiers:"
foreach ($os in $gmOsIds | Select-Object -First 10) {
    Write-Output "  - offset: `"0x$($os.Offset.ToString('X6'))`""
    Write-Output "    value: `"$($os.Text)`""
}

Write-Output "continental_markers:"
foreach ($c in $continentalIds | Select-Object -First 10) {
    Write-Output "  - offset: `"0x$($c.Offset.ToString('X6'))`""
    Write-Output "    value: `"$($c.Text)`""
}

Write-Output "calibration_names:"
foreach ($cal in $calNames | Select-Object -First 20) {
    Write-Output "  - offset: `"0x$($cal.Offset.ToString('X6'))`""
    Write-Output "    value: `"$($cal.Text)`""
}

Write-Output "---"
