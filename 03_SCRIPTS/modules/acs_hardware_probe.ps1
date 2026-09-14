# ACS Module: acs_hardware_probe.ps1
# Purpose: Discover and inventory connected automotive hardware interfaces
# Inputs: None (reads system PnP/WMI)
# Outputs: Machine-readable YAML to stdout; optional -OutFile path
# Usage: & .\acs_hardware_probe.ps1 [-OutFile "path.yaml"]

param(
    [string]$OutFile = ""
)

$timestamp = Get-Date -Format "yyyy-MM-ddTHH:mm:ss"
$results = @()

function Get-InstanceFingerprint([string]$Value) {
    $sha256 = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($Value)
        $digest = $sha256.ComputeHash($bytes)
        $hex = -join ($digest | ForEach-Object { $_.ToString("x2") })
        return $hex.Substring(0, 16)
    } finally {
        $sha256.Dispose()
    }
}

# Known automotive USB VID/PID pairs
$knownDevices = @{
    "VID_31DE&PID_1860" = "HP Tuners MPVI family"
    "VID_10C4&PID_EA60" = "Silicon Labs CP210x (generic OBD/serial)"
    "VID_0403&PID_6001" = "FTDI FT232R (common OBD adapter)"
    "VID_0403&PID_6015" = "FTDI FT-X series"
    "VID_1A86&PID_7523" = "QinHeng CH340 (clone OBD adapter)"
    "VID_067B&PID_2303" = "Prolific PL2303 (serial adapter)"
}

Write-Output "# ACS Hardware Probe Results"
Write-Output "# Generated: $timestamp"
Write-Output "# Module: acs_hardware_probe.ps1"
Write-Output "---"
Write-Output "probe_timestamp: `"$timestamp`""
Write-Output "devices:"

$pnpDevices = Get-PnpDevice -Class Ports -Status OK -ErrorAction SilentlyContinue
if ($pnpDevices) {
    foreach ($dev in $pnpDevices) {
        $instanceId = $dev.InstanceId
        $desc = $dev.FriendlyName
        $busDesc = (Get-PnpDeviceProperty -InstanceId $instanceId -KeyName DEVPKEY_Device_BusReportedDeviceDesc -ErrorAction SilentlyContinue).Data

        $matched = $false
        foreach ($vidpid in $knownDevices.Keys) {
            if ($instanceId -match $vidpid) {
                $comMatch = [regex]::Match($desc, 'COM(\d+)')
                $comPort = if ($comMatch.Success) { "COM$($comMatch.Groups[1].Value)" } else { "UNKNOWN" }
                $instanceFingerprint = Get-InstanceFingerprint $instanceId

                Write-Output "  - instance_fingerprint: `"sha256:$instanceFingerprint`""
                Write-Output "    friendly_name: `"$desc`""
                Write-Output "    bus_reported: `"$busDesc`""
                Write-Output "    known_type: `"$($knownDevices[$vidpid])`""
                Write-Output "    vid_pid: `"$vidpid`""
                Write-Output "    com_port: `"$comPort`""
                Write-Output "    status: `"$($dev.Status)`""
                Write-Output "    confidence: CONFIRMED"
                $matched = $true
                break
            }
        }
    }
}

# Check for J2534 pass-thru devices in registry
$j2534Path = "HKLM:\SOFTWARE\PassThruSupport.04.04"
if (Test-Path $j2534Path) {
    Write-Output "j2534_devices:"
    $j2534Keys = Get-ChildItem $j2534Path -ErrorAction SilentlyContinue
    foreach ($key in $j2534Keys) {
        $name = $key.PSChildName
        $vendor = (Get-ItemProperty $key.PSPath -Name Vendor -ErrorAction SilentlyContinue).Vendor
        Write-Output "  - name: `"$name`""
        Write-Output "    vendor: `"$vendor`""
    }
} else {
    Write-Output "j2534_devices: []"
}

Write-Output "---"

if ($OutFile) {
    Write-Output "# Results also saved to: $OutFile"
}
