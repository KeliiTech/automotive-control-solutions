"""Native Dell J2534 checks. No PassThruConnect or vehicle message path."""
import json
import os
import re
import shlex
import subprocess
from .acquisition import utc
from .acquisition_j2534 import _DEPLOYED_ARGV, _SSH

SOURCE = r'C:\Users\Admin\acs_app_build\09_TUNER\windows\acs-native-20261228\Driver.cs'
PIN = '97e855d519045431bd3cc1d40c82f3598a6937c81a6ccfc45f5a32f4748235f4'
HOST = r'C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe -NoProfile -NonInteractive '


class ProbeError(RuntimeError):
    pass


def command(script):
    return _DEPLOYED_ARGV[:-1] + (' '.join(_SSH)+' dell '+shlex.quote(HOST+'-Command "'+script+'"'),)


def probe(mode, *, confirmed=False):
    if mode not in ('driver','standalone') or confirmed is not (mode=='standalone'):
        raise ValueError('standalone requires explicit confirmation of USB only and OBD disconnected')
    entry = 'Standalone($true)' if confirmed else 'CheckLibrary()'
    script = ("$ErrorActionPreference='Stop'; $p='"+SOURCE+"'; "
              "if ([IntPtr]::Size -ne 4 -or (Get-FileHash -LiteralPath $p).Hash -ne '"+PIN+"') {exit 3}; "
              "$t=Join-Path (Split-Path $p) DriverChecks.cs; "
              "if ((Get-FileHash -LiteralPath $t).Hash -ne 'bf54377e7563e6b51f4400921e98f0794fb50d1144f936f538b634213c4c0c3c') {exit 3}; "
              "Add-Type -Path @($p,$t); [AcsOffline.Driver]::"+entry)
    try:
        cp = subprocess.run(command(script),stdin=subprocess.DEVNULL,capture_output=True,
                            shell=False,timeout=30,check=False)
    except subprocess.TimeoutExpired as exc:
        raise ProbeError('SSH timeout; remote state unknown, no automatic retry') from exc
    if cp.returncode:
        detail=re.search(rb'(Open|ReadVersion|Close) J2534 status=-?[0-9]+',cp.stderr)
        raise ProbeError(detail[0].decode() if detail else 'Dell process exit '+str(cp.returncode))
    line=cp.stdout.rstrip(b'\r\n')
    info=dict(mode=mode,adapter_verified=False,vehicle_io_performed=False,bus_opened=False,
              worker_sha256=PIN,process_bits=32)
    if mode=='driver' and line==b'J2534_LIBRARY_OK|x86|10|GetLastError=0|no-device-open':
        return dict(info,status='driver_loaded',resolved_exports=10,device_opened=False)
    if confirmed and re.fullmatch(rb'J2534_ADAPTER_VERSION\|[ -{}~]{1,80}\|[ -{}~]{1,80}\|04\.04',line):
        _,fw,dll,api=line.decode('ascii').split('|')
        if fw.strip() and dll.strip():
            return dict(info,status='driver_reported_version',device_opened=True,
                        firmware=fw,dll=dll,api=api)
    raise ProbeError('missing or invalid driver result')


def check(args):
    if args.confirm_usb_only != (args.check_mode=='standalone'):
        print(json.dumps(dict(status='blocked',reason='Confirm only a standalone USB unit disconnected from vehicle and OBD.')))
        return 3
    try:
        with args.receipt.open('x',encoding='utf8') as stream:
            result=dict(started_at=utc(),mode=args.check_mode,vehicle_io_performed=False,
                        adapter_verified=False)
            try:
                result.update(probe(args.check_mode,confirmed=args.confirm_usb_only))
            except (OSError,ProbeError) as exc:
                result.update(status='failed',error=str(exc))
            result['finished_at']=utc()
            json.dump(result,stream,sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        if json.loads(args.receipt.read_text())!=result:
            raise OSError('receipt mismatch')
    except (OSError,ValueError) as exc:
        print(json.dumps(dict(status='receipt_error',error=type(exc).__name__)))
        return 4
    print(json.dumps(result))
    return 4 if result['status']=='failed' else 0
