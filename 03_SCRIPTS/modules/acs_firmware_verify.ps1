# ACS Module: acs_firmware_verify.ps1
# Purpose: Verify firmware dump integrity (hash check) and basic structural validation
# Inputs: -FilePath (path to .bin), -ExpectedSHA256 (optional known hash)
# Outputs: Machine-readable YAML with hash, size, boot structure, confidence
# Usage: & .\acs_firmware_verify.ps1 -FilePath "dump.bin" [-ExpectedSHA256 "41442C..."]

param(
    [Parameter(Mandatory=$true)]
    [string]$FilePath,
    [string]$ExpectedSHA256 = ""
)

if (-not (Test-Path $FilePath)) {
    Write-Output "error: File not found: $FilePath"
    exit 1
}

$timestamp = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"
$fileInfo = Get-Item $FilePath

# Compute hashes
$sha256 = (Get-FileHash $FilePath -Algorithm SHA256).Hash
$sha1 = (Get-FileHash $FilePath -Algorithm SHA1).Hash
$md5 = (Get-FileHash $FilePath -Algorithm MD5).Hash

# Hash verification
$hashMatch = "N/A"
if ($ExpectedSHA256) {
    if ($sha256 -eq $ExpectedSHA256.ToUpper()) {
        $hashMatch = "MATCH"
    } else {
        $hashMatch = "MISMATCH"
    }
}

# Read first 256 bytes for boot structure analysis
$bytes = [System.IO.File]::ReadAllBytes($FilePath)
$size = $bytes.Length

# Check RCHW (MPC55xx/56xx/57xx BAM boot)
# RCHW is a 32-bit word at offset 0x00. Boot ID 0x5A is at byte offset 0x00 in the RCHW
# BUT in big-endian MPC5674F, the boot_id field is at byte[1] (bits 8-15 of the 32-bit RCHW word)
# Some devices place it at byte[0]. Check both positions.
$rchw_byte0 = $bytes[0]
$rchw_byte1 = if ($size -ge 2) { $bytes[1] } else { 0 }
$has_rchw = ($rchw_byte0 -eq 0x5A) -or ($rchw_byte1 -eq 0x5A)
$rchw_boot_id = if ($rchw_byte0 -eq 0x5A) { $rchw_byte0 } elseif ($rchw_byte1 -eq 0x5A) { $rchw_byte1 } else { $rchw_byte0 }

# Check boot vector at offset 0x04
$boot_vector = 0
if ($size -ge 8) {
    $boot_vector = ([uint32]$bytes[4] -shl 24) -bor ([uint32]$bytes[5] -shl 16) -bor ([uint32]$bytes[6] -shl 8) -bor [uint32]$bytes[7]
}

# Check for VLE e_b branches (0x78xx) in vector table area (0x10-0x110)
$vle_branch_count = 0
if ($size -ge 0x110) {
    for ($i = 0x10; $i -lt 0x110; $i += 2) {
        if ($bytes[$i] -eq 0x78) { $vle_branch_count++ }
    }
}

# Check erased regions (0xFF fill)
$erased_blocks_16k = 0
$total_blocks_16k = [math]::Floor($size / 16384)
for ($b = 0; $b -lt $total_blocks_16k; $b++) {
    $offset = $b * 16384
    $allFF = $true
    # Sample 64 bytes from block start, middle, end
    foreach ($sample in @(0, 8192, 16380)) {
        $idx = $offset + $sample
        if ($idx -lt $size -and $bytes[$idx] -ne 0xFF) { $allFF = $false; break }
    }
    if ($allFF) { $erased_blocks_16k++ }
}

# Known size matches
$size_match = "UNKNOWN"
if ($size -eq 4194304) { $size_match = "MPC5674F (4MB) or MPC5644A (4MB)" }
elseif ($size -eq 2097152) { $size_match = "MPC5566 (2MB class) or similar" }
elseif ($size -eq 1572864) { $size_match = "MPC5634M (1.5MB class)" }
elseif ($size -eq 8388608) { $size_match = "MPC5777C (8MB class) or AURIX TC3xx" }

# Architecture detection
$arch = "UNKNOWN"
if ($has_rchw -and $vle_branch_count -ge 3) { $arch = "Power Architecture e200 VLE (MPC55xx/56xx/57xx)" }
elseif ($has_rchw) { $arch = "Power Architecture e200 (VLE not confirmed)" }

Write-Output "# ACS Firmware Verification Report"
Write-Output "# Generated: $timestamp"
Write-Output "# Module: acs_firmware_verify.ps1"
Write-Output "---"
Write-Output "file:"
Write-Output "  path: `"$FilePath`""
Write-Output "  name: `"$($fileInfo.Name)`""
Write-Output "  size_bytes: $size"
Write-Output "  read_only: $($fileInfo.IsReadOnly)"
Write-Output "  last_modified: `"$($fileInfo.LastWriteTime.ToString('yyyy-MM-ddTHH:mm:ss'))`""
Write-Output "hashes:"
Write-Output "  sha256: `"$sha256`""
Write-Output "  sha1: `"$sha1`""
Write-Output "  md5: `"$md5`""
Write-Output "  expected_sha256: `"$ExpectedSHA256`""
Write-Output "  hash_match: $hashMatch"
Write-Output "structure:"
Write-Output "  rchw_boot_id: `"0x$($rchw_boot_id.ToString('X2'))`""
Write-Output "  rchw_present: $has_rchw"
Write-Output "  boot_vector: `"0x$($boot_vector.ToString('X8'))`""
Write-Output "  vle_branch_count_0x10_0x110: $vle_branch_count"
Write-Output "  detected_architecture: `"$arch`""
Write-Output "  size_match: `"$size_match`""
Write-Output "flash:"
Write-Output "  total_16k_blocks: $total_blocks_16k"
Write-Output "  erased_16k_blocks: $erased_blocks_16k"
Write-Output "  utilized_16k_blocks: $($total_blocks_16k - $erased_blocks_16k)"
Write-Output "  utilization_pct: $([math]::Round(($total_blocks_16k - $erased_blocks_16k) / $total_blocks_16k * 100, 1))"
Write-Output "confidence: $(if ($hashMatch -eq 'MATCH') { 'CONFIRMED' } elseif ($hashMatch -eq 'N/A' -and $has_rchw) { 'LIKELY' } else { 'UNKNOWN' })"
Write-Output "---"
