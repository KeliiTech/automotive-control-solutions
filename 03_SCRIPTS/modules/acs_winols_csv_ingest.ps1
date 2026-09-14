# ACS Module: acs_winols_csv_ingest.ps1
# Purpose: Ingest WinOLS map export CSV and produce structured calibration address analysis
# Inputs: -CsvPath (path to WinOLS CSV), -DumpSize (flash size in bytes, default 4194304)
# Outputs: Machine-readable YAML with address distribution, region analysis, cal name patterns
# CSV format expected: Address;Name;Id;Size;Comment (semicolon-delimited)
# Usage: & .\acs_winols_csv_ingest.ps1 -CsvPath "winols.csv" [-DumpSize 4194304]

param(
    [Parameter(Mandatory=$true)]
    [string]$CsvPath,
    [int]$DumpSize = 4194304
)

if (-not (Test-Path $CsvPath)) {
    Write-Output "error: File not found: $CsvPath"
    exit 1
}

$timestamp = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"

# Read and parse CSV
$rawLines = Get-Content $CsvPath -Encoding UTF8
$header = $rawLines[0]
$delimiter = if ($header -match ';') { ';' } else { ',' }
$dataLines = $rawLines | Select-Object -Skip 1 | Where-Object { $_.Trim() -ne '' }

$entries = @()
foreach ($line in $dataLines) {
    $fields = $line -split $delimiter
    if ($fields.Count -ge 4) {
        $addrStr = $fields[0].Trim().Trim('"')
        $name = $fields[1].Trim().Trim('"')
        $id = $fields[2].Trim().Trim('"')
        $sizeStr = $fields[3].Trim().Trim('"')
        $comment = if ($fields.Count -ge 5) { $fields[4].Trim().Trim('"') } else { "" }

        # Parse address (hex with 0x prefix, or plain hex containing A-F, or decimal)
        $addr = 0
        if ($addrStr -match '^0x') { $addr = [convert]::ToUInt32($addrStr, 16) }
        elseif ($addrStr -match '^\d+$') { $addr = [uint32]$addrStr }
        elseif ($addrStr -match '^[0-9A-Fa-f]+$') { $addr = [convert]::ToUInt32($addrStr, 16) }

        $entries += [PSCustomObject]@{
            Address = $addr
            Name    = $name
            Id      = $id
            Size    = $sizeStr
            Comment = $comment
        }
    }
}

# Deduplicate by address
$uniqueAddrs = $entries | Sort-Object Address -Unique

# Analyze address distribution by 256KB blocks
$blockSize = 256 * 1024
$totalBlocks = [math]::Ceiling($DumpSize / $blockSize)
$blockCounts = @{}
for ($b = 0; $b -lt $totalBlocks; $b++) { $blockCounts[$b] = 0 }
foreach ($e in $uniqueAddrs) {
    $block = [int][math]::Floor($e.Address / $blockSize)
    if ($blockCounts.ContainsKey($block)) { $blockCounts[$block]++ }
}

# Calibration name pattern analysis
$prefixCounts = @{}
foreach ($e in $entries) {
    if ($e.Name.Length -ge 2) {
        $prefix = $e.Name.Substring(0, 2)
        if (-not $prefixCounts.ContainsKey($prefix)) { $prefixCounts[$prefix] = 0 }
        $prefixCounts[$prefix]++
    }
}

# Diesel indicator search
$dieselKeywords = @('DPF', 'SCR', 'DEF', 'EGR', 'SOOT', 'REGEN', 'NOx', 'AdBlue', 'UREA')
$dieselMatches = @()
foreach ($kw in $dieselKeywords) {
    $matches = $entries | Where-Object { $_.Name -match $kw -or $_.Comment -match $kw }
    if ($matches) {
        $dieselMatches += [PSCustomObject]@{ Keyword = $kw; Count = $matches.Count }
    }
}

# Address range
$minAddr = [uint32]($uniqueAddrs | Measure-Object -Property Address -Minimum).Minimum
$maxAddr = [uint32]($uniqueAddrs | Measure-Object -Property Address -Maximum).Maximum

Write-Output "# ACS WinOLS CSV Ingest Report"
Write-Output "# Generated: $timestamp"
Write-Output "# Module: acs_winols_csv_ingest.ps1"
Write-Output "---"
Write-Output "source_file: `"$CsvPath`""
Write-Output "delimiter: `"$delimiter`""
Write-Output "total_lines: $($dataLines.Count)"
Write-Output "unique_addresses: $($uniqueAddrs.Count)"
Write-Output "address_range:"
Write-Output "  min: `"0x$($minAddr.ToString('X6'))`""
Write-Output "  max: `"0x$($maxAddr.ToString('X6'))`""
Write-Output "  span_bytes: $($maxAddr - $minAddr)"
Write-Output "  within_dump: $(if ($maxAddr -lt $DumpSize) { 'true' } else { 'false' })"
Write-Output ""
Write-Output "block_distribution_256k:"
foreach ($b in ($blockCounts.Keys | Sort-Object)) {
    $bi = [int]$b
    $start = $bi * $blockSize
    $count = $blockCounts[$b]
    if ($count -gt 0) {
        Write-Output "  - block: $bi"
        Write-Output "    range: `"0x$($start.ToString('X6'))-0x$(($start + $blockSize - 1).ToString('X6'))`""
        Write-Output "    cal_addresses: $count"
    }
}
Write-Output ""
Write-Output "name_prefixes:"
foreach ($p in ($prefixCounts.GetEnumerator() | Sort-Object Value -Descending | Select-Object -First 15)) {
    Write-Output "  - prefix: `"$($p.Key)`""
    Write-Output "    count: $($p.Value)"
}
Write-Output ""
Write-Output "diesel_indicators:"
if ($dieselMatches.Count -gt 0) {
    Write-Output "  detected: true"
    foreach ($dm in $dieselMatches) {
        Write-Output "  - keyword: `"$($dm.Keyword)`""
        Write-Output "    matches: $($dm.Count)"
    }
} else {
    Write-Output "  detected: false"
}
Write-Output "---"
