"""One-shot fixture RPC over Linux subprocess pipes. No native mode."""
from dataclasses import asdict
import hashlib
import json
import os
import select
import shlex
import subprocess
import threading
import time

from .acquisition_sim import Fixture, Wire


class Fault(RuntimeError):
    pass


# Fixed, fixture-only route. Neither command nor path comes from user input.
_SSH = ('ssh', '-T', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
        '-o', 'UpdateHostKeys=no', '-o', 'ConnectTimeout=8', '-o', 'ClearAllForwardings=yes')
# The Windows SSH stdin stream stalls after one .NET read; use a fixed
# Windows text pipe and normalize its CRLF in the bounded fixture reader.
_WORKER = (r'C:\Windows\System32\more.com | '
           r'C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe '
           '-NoProfile -NonInteractive -Command "'
           "$ErrorActionPreference='Stop';"
           r"$p='C:\Users\Admin\acs_app_build\09_TUNER\ACS_DellFixture_B8_20261228\Native.cs';"
           "if ([IntPtr]::Size -ne 4 -or (Get-FileHash -LiteralPath $p).Hash -ne "
           "'0d1d2701c98771e75b097c34214f8cd53aa5321d67f6b321058129bf5ed962cd') {exit 3};"
           "$i=Join-Path (Split-Path $p) FixtureInput.cs;"
           "if ((Get-FileHash -LiteralPath $i).Hash -ne "
           "'9b81bc123409c0d1383578c07785cfb83392f8f6719233226c461a87b9cda523') {exit 3};"
           'Add-Type -Path @($p,$i); if ([FixtureWorker]::NativeEnabled) {exit 3};'
           '[FixtureWorker]::Run((New-Object FixtureInput),[Console]::Out,(New-Object FakeApi))"')
_DEPLOYED_ARGV = _SSH + (
    '-o', 'IdentitiesOnly=yes', '-i', '/data/data/com.termux/files/home/.ssh/id_ed25519',
    '-o', 'UserKnownHostsFile=/root/.ssh/known_hosts', 'kelii@100.103.60.15',
    ' '.join(_SSH) + ' dell ' + shlex.quote(_WORKER))


def connect():
    """Explicit opt-in to the Windows fake API, never a device connection."""
    return DellFixture(subprocess.Popen(_DEPLOYED_ARGV, shell=False, bufsize=0,
                       stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL))


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise Fault('duplicate field')
    return obj


_DIGEST = '6901fbf8ef7f05b4401976956a9fa00641a893b89a1b65085d01dfbccfafa0f8'
_SEQUENCE = [('hello', 'ready', 'fixture'), ('open', 'open', 'fixture'),
             ('identify', 'reading', 'SYNTHETIC-ONLY')] + [
    ('read-step', 'reading', value) for value in
    ('751006', '760141424344', '760245464748', '7603494a', '77') * 2
] + [('close', 'closed', 'closed')]


class Client:
    def __init__(self, proc):
        self.proc = proc
        self.index = 0
        self.lock = threading.Lock()
        self.closed = False

    def stop(self, graceful=False):
        if self.closed:
            return
        self.closed = True
        self.proc.stdin.close()
        self.proc.stdout.close()
        if graceful:
            try:
                if self.proc.wait(timeout=1) != 0:
                    raise Fault('worker exit failure')
                return
            except subprocess.TimeoutExpired:
                pass
        self.proc.kill()
        self.proc.wait()
        if graceful:
            raise Fault('worker did not exit')

    def call(self, op, timeout_ms=1000):
        if not self.lock.acquire(False):
            raise Fault('busy')
        try:
            if self.closed or type(timeout_ms) is not int or not 1 <= timeout_ms <= 60000:
                raise Fault('invalid call')
            deadline = time.monotonic() + timeout_ms / 1000
            expected, state, result = _SEQUENCE[self.index]
            if op != expected:
                raise Fault('sequence')
            args = {}
            if op == 'open':
                args = dict(mode='fixture', digest=_DIGEST)
            elif op == 'read-step':
                region, step = divmod(self.index - 3, 5)
                args = dict(region=region, step=step)
            ident = self.index + 1
            q = dict(v=1, id=ident, op=op, timeout_ms=timeout_ms, args=args)
            raw = json.dumps(q, separators=(',', ':')).encode() + b'\n'
            inp, out = self.proc.stdin, self.proc.stdout
            if select.select([out], [], [], 0)[0]:
                raise Fault('unsolicited reply')
            os.set_blocking(inp.fileno(), False)
            if os.write(inp.fileno(), raw) != len(raw):
                raise Fault('short request')
            line = bytearray()
            while b'\n' not in line:
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([out], [], [], left)[0]:
                    raise Fault('deadline')
                chunk = os.read(out.fileno(), 4097)
                line.extend(chunk)
                if not chunk or len(line) > 4096:
                    raise Fault('framing')
            if line.count(b'\n') != 1 or not line.endswith(b'\n'):
                raise Fault('trailing data')
            reply = json.loads(line.decode('ascii'), object_pairs_hook=_unique)
            wanted = dict(v=1, id=ident, ok=True, state=state, result=result, error=None)
            if (reply != wanted or any(type(reply[k]) is not type(v) for k,v in wanted.items())
                    or time.monotonic() >= deadline):
                raise Fault('invalid reply')
            self.index = ident
            if op == 'close':
                self.stop(True)
            return reply['result']
        except BaseException as exc:
            self.stop()
            if not isinstance(exc, Exception):
                raise
            raise Fault('fixture RPC failed') from None
        finally:
            self.lock.release()


class DellFixture(Fixture):
    def __init__(self, proc):
        self.client = Client(proc)

    def __enter__(self):
        encoded = json.dumps(asdict(self.profile), sort_keys=True, separators=(',', ':'))
        if hashlib.sha256(encoded.encode()).hexdigest() != _DIGEST:
            self.client.stop()
            raise Fault('unapproved fixture')
        # SSH setup and x86 compilation are outside the transfer budget.
        self.client.call('hello', 15000)
        self.client.call('open')
        return super().__enter__()

    def identify(self):
        self.client.call('identify')
        return super().identify()

    def transport(self, permit):
        index = self.client.index
        if (index not in (3, 8) or permit.profile != self.profile
                or permit.region != self.profile.regions[(index-3)//5]):
            raise Fault('fixture region mismatch')
        return _Steps(self.client, permit)

    def __exit__(self, *exc):
        try:
            if exc[0] is None:
                self.client.call('close')
        finally:
            self.client.stop()
            super().__exit__(*exc)


class _Steps(Wire):
    def __init__(self, client, permit):
        super().__init__(permit)
        self.client = client

    def exchange(self, request, timeout_s):
        # Validate the scripted request locally. No raw frame crosses the pipe.
        super().exchange(request, timeout_s)
        return [bytes.fromhex(self.client.call('read-step', int(timeout_s * 1000)))]
