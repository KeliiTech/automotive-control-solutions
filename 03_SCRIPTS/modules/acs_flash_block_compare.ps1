# ACS Module: acs_flash_block_compare.ps1
# Purpose: Analyze firmware dump at configurable block boundaries, report utilization and erased regions
# Inputs: -FilePath (path to .bin), -BlockSize (bytes, default 16384 = 16KB), -ReportErased (bool)
# Outputs: Machine-readable YAML with block map, utilization, erased region alignment
# Usage: & .\acs_flash_block_compare.ps1 -FilePath "dump.bin" [-BlockSize 16384] [-ReportErased]

param(
    [Parameter(Mandatory=$true)]
    [string]$FilePath,
    [int]$BlockSize = 16384,
    [switch]$ReportErased
)

if (-not (Test-Path $FilePath)) {
    Write-Output "error: File not found: $FilePath"
    exit 1
}

$timestamp = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"
$bytes = [System.IO.File]::ReadAllBytes($FilePath)
$size = $bytes.Length
$totalBlocks = [math]::Floor($size / $BlockSize)

$blockResults = @()
$erasedRanges = @()
$inErased = $false
$erasedStart = 0

for ($b = 0; $b -lt $totalBlocks; $b++) {
    $offset = $b * $BlockSize
    $endOffset = $offset + $BlockSize - 1

    # Check if block is fully erased (0xFF)
    $isErased = $true
    $nonFFCount = 0
    for ($i = 0; $i -lt $BlockSize; $i += 64) {
        $idx = $offset + $i
        if ($idx -lt $size -and $bytes[$idx] -ne 0xFF) {
            $isErased = $false
            $nonFFCount++
        }
    }

    # Quick entropy estimate (sample-based)
    $uniqueBytes = @{}
    for ($s = 0; $s -lt [math]::Min(256, $BlockSize); $s += 1) {
        $idx = $offset + [math]::Floor($s * $BlockSize / 256)
        if ($idx -lt $size) {
            $bv = $bytes[$idx]
            $uniqueBytes[$bv] = $true
        }
    }

    $blockType = "DATA"
    if ($isErased) { $blockType = "ERASED" }
    elseif ($uniqueBytes.Count -le 4) { $blockType = "SPARSE" }
    elseif ($uniqueBytes.Count -ge 200) { $blockType = "HIGH_ENTROPY" }

    $blockResults += [PSCustomObject]@{
        Block      = $b
        StartHex   = "0x$($offset.ToString('X6'))"
        EndHex     = "0x$($endOffset.ToString('X6'))"
        Type       = $blockType
        UniqueSamp = $uniqueBytes.Count
    }

    # Track contiguous erased ranges
    if ($isErased -and -not $inErased) {
        $erasedStart = $offset
        $inErased = $true
    } elseif (-not $isErased -and $inErased) {
        $erasedRanges += [PSCustomObject]@{
            Start = $erasedStart
            End   = $offset - 1
            Bytes = $offset - $erasedStart
        }
        $inErased = $false
    }
}
if ($inErased) {
    $erasedRanges += [PSCustomObject]@{
        Start = $erasedStart
        End   = $size - 1
        Bytes = $size - $erasedStart
    }
}

$erasedBlocks = ($blockResults | Where-Object { $_.Type -eq 'ERASED' }).Count
$dataBlocks = ($blockResults | Where-Object { $_.Type -ne 'ERASED' }).Count

Write-Output "# ACS Flash Block Comparison Report"
Write-Output "# Generated: $timestamp"
Write-Output "# Module: acs_flash_block_compare.ps1"
Write-Output "---"
Write-Output "file: `"$FilePath`""
Write-Output "size_bytes: $size"
Write-Output "block_size: $BlockSize"
Write-Output "total_blocks: $totalBlocks"
Write-Output "erased_blocks: $erasedBlocks"
Write-Output "data_blocks: $dataBlocks"
Write-Output "utilization_pct: $([math]::Round($dataBlocks / $totalBlocks * 100, 1))"
Write-Output ""
Write-Output "erased_ranges:"
foreach ($r in $erasedRanges) {
    $aligned16k = (($r.Start % 16384) -eq 0) -and ((($r.End + 1) % 16384) -eq 0 -or ($r.End + 1) -eq $size)
    Write-Output "  - start: `"0x$($r.Start.ToString('X6'))`""
    Write-Output "    end: `"0x$($r.End.ToString('X6'))`""
    Write-Output "    size_bytes: $($r.Bytes)"
    Write-Output "    size_kb: $([math]::Round($r.Bytes / 1024, 1))"
    Write-Output "    aligned_16k: $aligned16k"
}
Write-Output ""
Write-Output "block_map:"
foreach ($br in $blockResults) {
    Write-Output "  - block: $($br.Block)"
    Write-Output "    range: `"$($br.StartHex)-$($br.EndHex)`""
    Write-Output "    type: $($br.Type)"
}
Write-Output "---"
