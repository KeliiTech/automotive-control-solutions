# ACS Module: acs_gm_descriptor_parser.ps1
# Purpose: Parse GM/Continental 22-byte segment descriptors from firmware binary
# Inputs: -FilePath (path to .bin), -SearchStart (hex offset, default 0x0), -SearchEnd (hex offset, default 0 = entire file)
# Outputs: Machine-readable YAML with parsed descriptors
# Format: index(2) · 20 00 c1(3) · checksum_cand(2) · rev(2 ASCII) · FF FF 00 00 00(5) · part_number(8 ASCII)
# Usage: & .\acs_gm_descriptor_parser.ps1 -FilePath "dump.bin" [-SearchStart 0x200] [-SearchEnd 0x2000]

param(
    [Parameter(Mandatory=$true)]
    [string]$FilePath,
    [int]$SearchStart = 0x0,
    [int]$SearchEnd = 0,
    [switch]$PrivateOutput
)

if (-not (Test-Path $FilePath)) {
    Write-Output "error: File not found: $FilePath"
    exit 1
}

$timestamp = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"
$bytes = [System.IO.File]::ReadAllBytes($FilePath)
$size = $bytes.Length
if ($SearchEnd -eq 0) { $SearchEnd = $size }

# Signature: bytes[2..4] = 0x20, 0x00, 0xC1
$descriptors = @()
$descriptorSize = 22

$lastDescriptorStart = [math]::Min($SearchEnd, $size) - $descriptorSize
for ($i = $SearchStart; $i -le $lastDescriptorStart; $i++) {
    if ($bytes[$i + 2] -eq 0x20 -and $bytes[$i + 3] -eq 0x00 -and $bytes[$i + 4] -eq 0xC1) {
        # Validate: bytes[9..13] should be FF FF 00 00 00
        if ($bytes[$i + 9] -eq 0xFF -and $bytes[$i + 10] -eq 0xFF -and
            $bytes[$i + 11] -eq 0x00 -and $bytes[$i + 12] -eq 0x00 -and $bytes[$i + 13] -eq 0x00) {

            $index = ([uint16]$bytes[$i] -shl 8) -bor [uint16]$bytes[$i + 1]
            $chkCand = ([uint16]$bytes[$i + 5] -shl 8) -bor [uint16]$bytes[$i + 6]
            $rev = [char]$bytes[$i + 7] + [string][char]$bytes[$i + 8]
            $pn = ""
            for ($p = 0; $p -lt 8; $p++) {
                $pn += [char]$bytes[$i + 14 + $p]
            }

            $descriptors += [PSCustomObject]@{
                Offset     = $i
                Index      = $index
                ChkCand    = $chkCand
                Revision   = $rev
                PartNumber = $pn.Trim()
                RawHex     = ($bytes[($i)..($i + $descriptorSize - 1)] | ForEach-Object { $_.ToString('X2') }) -join ' '
            }
        }
    }
}

Write-Output "# ACS GM Descriptor Parser Report"
Write-Output "# Generated: $timestamp"
Write-Output "# Module: acs_gm_descriptor_parser.ps1"
Write-Output "---"
Write-Output "file: `"$([System.IO.Path]::GetFileName($FilePath))`""
Write-Output "search_range: `"0x$($SearchStart.ToString('X6'))-0x$($SearchEnd.ToString('X6'))`""
Write-Output "descriptor_format: `"index(2) 20_00_C1(3) checksum_cand(2) rev(2) FF_FF_00_00_00(5) part_number(8)`""
Write-Output "descriptor_size: $descriptorSize"
Write-Output "descriptors_found: $($descriptors.Count)"
Write-Output ""
Write-Output "descriptors:"
foreach ($d in $descriptors) {
    Write-Output "  - offset: `"0x$($d.Offset.ToString('X6'))`""
    Write-Output "    index: $($d.Index)"
    Write-Output "    checksum_candidate: `"0x$($d.ChkCand.ToString('X4'))`""
    Write-Output "    revision: `"$($d.Revision)`""
    Write-Output "    part_number: `"$($d.PartNumber)`""
    if ($PrivateOutput) {
        Write-Output "    raw_hex: `"$($d.RawHex)`""
    }
}
Write-Output "---"
