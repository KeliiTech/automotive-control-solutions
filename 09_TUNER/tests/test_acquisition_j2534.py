import hashlib
import subprocess
import sys
import unittest
from unittest.mock import patch

from acs_tuner.acquisition import collect
from acs_tuner.firmware_acquisition import assemble_image_export
from acs_tuner import acquisition_j2534 as rpc


# Independent pipe peer, not a Windows or driver test.
PEER = r"""
import json, sys, time
for index, line in enumerate(sys.stdin):
    q = json.loads(line)
    op = q['op']
    assert q['id'] == index+1 and q['v'] == 1
    assert op == (['hello','open','identify'] + ['read-step']*10 + ['close'])[index]
    if op == 'read-step':
        assert q['args'] == dict(region=(index-3)//5, step=(index-3)%5)
    if op == 'open':
        assert q['args'] == dict(mode='fixture', digest='6901fbf8ef7f05b4401976956a9fa00641a893b89a1b65085d01dfbccfafa0f8')
    result = {'hello':'fixture','open':'fixture','identify':'SYNTHETIC-ONLY','close':'closed',
              'read-step':['751006','760141424344','760245464748','7603494a','77'][(index-3)%5]}[op]
    state = dict(hello='ready',open='open',identify='reading',close='closed').get(op,'reading')
    reply = dict(v=1,id=index+1,ok=True,state=state,result=result,error=None)
    BAD
    print(json.dumps(reply),flush=True)
"""


def peer(bad='pass'):
    return subprocess.Popen([sys.executable, '-B', '-c', PEER.replace('BAD',bad)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, bufsize=0)


class Run(unittest.TestCase):
    def test_rpc(self):
        for bad in ('reply.update(id=0)', 'reply.update(v=True)', 'reply.update(extra=1)',
                    'reply.update(state="open")', 'reply.update(ok=False,error="secret")',
                    'print("x"*4097)', 'print("{")', 'sys.exit()', 'time.sleep(2)',
                    """print(json.dumps(reply).replace("{",'{"id":1,'))"""):
            with self.subTest(bad=bad):
                proc = peer(bad)
                with self.assertRaises(rpc.Fault) as error:
                    rpc.Client(proc).call('hello', 300)
                self.assertNotIn('secret', str(error.exception))
                self.assertIsNotNone(proc.poll())
        for op, ms in [('send',1),('open',1),('hello',True),('hello',0),('hello',60001)]:
            with self.assertRaises(rpc.Fault):
                rpc.Client(peer()).call(op,ms)
        with patch('subprocess.Popen') as spawn:
            rpc.connect()
            argv = spawn.call_args.args[0]
            self.assertFalse(spawn.call_args.kwargs['shell'])
            self.assertEqual(spawn.call_args.kwargs['stderr'], subprocess.DEVNULL)
            self.assertEqual(' '.join(argv).count('StrictHostKeyChecking=yes'), 2)
            self.assertIn('dell',argv[-1])
            self.assertIn('ACS_DellFixture_B8_20261228', argv[-1])
            self.assertIn('Get-FileHash', argv[-1])
            self.assertNotIn('ExecutionPolicy', argv[-1])
        client = rpc.Client(peer())
        try:
            with client.lock, self.assertRaises(rpc.Fault):
                client.call('hello')
            self.assertEqual(client.call('hello'), 'fixture')
        finally:
            client.stop()

    def test_shared_runner(self):
        self._exercise(lambda: rpc.DellFixture(peer()))

    def check_remote(self):
        # Explicit invocation only: unittest test_acquisition_j2534.Run.check_remote
        self._exercise(rpc.connect)

    def _exercise(self, factory):
        import json
        from acs_tuner.acquisition import run
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            backend = factory()
            try:
                path = Path(d) / 'fixture.bin'
                receipt = run([backend.profile], backend, path, lambda event: None)
                self.assertEqual(receipt['backend'], 'dell-rpc-fixture')
                self.assertFalse(receipt['vehicle_io_performed'])
                self.assertEqual(path.read_bytes(), b'ABCDEFGHIJ'*2)
                self.assertEqual(receipt['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
                self.assertEqual(receipt, json.loads(Path(str(path)+'.receipt.json').read_text()))
                self.assertEqual((receipt['status'], receipt['blocks']), ('simulated', 6))
            finally:
                backend.client.stop()

            def cancel(event):
                if event['status'] == 'running' and event['accepted_bytes'] == 4:
                    raise InterruptedError('fixture cancellation')

            backend = factory()
            try:
                path = Path(d) / 'cancel.bin'
                with self.assertRaises(InterruptedError):
                    run([backend.profile], backend, path, cancel)
                record = json.loads(Path(str(path)+'.receipt.json').read_text())
                self.assertEqual((record['status'], record['accepted_bytes']), ('incomplete', 4))
                self.assertFalse(record['vehicle_io_performed'])
                self.assertFalse(path.exists())
                self.assertIsNotNone(backend.client.proc.poll())
            finally:
                backend.client.stop()

    def test_cli_select(self):
        from acs_tuner import cli
        from acs_tuner.acquisition_verify import verify
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as d, patch.object(cli,'ACQUISITION_STATUS',Path(d)/'status'), patch.object(rpc,'connect',side_effect=lambda:rpc.DellFixture(peer())) as start:
            p=Path(d)/'run.bin'
            args=['firmware-read','--transport','j2534','--output',str(p),'--mode']
            self.assertEqual(cli.main(args+['live']),3)
            start.assert_not_called()
            self.assertEqual(cli.main(args+['simulate']),0)
            self.assertEqual(verify(p)['verified_bytes'],20)
            start.assert_called_once()

    def test_dell_fixture(self):
        with rpc.DellFixture(peer()) as backend:
            p = backend.profile
            results = collect(p, backend.identify(), backend.grant(p), backend.transport)
            image = assemble_image_export(p, results)
            self.assertEqual(image.data, b'ABCDEFGHIJABCDEFGHIJ')
            self.assertEqual(hashlib.sha256(image.data).hexdigest(),
                             '17149463707426e0fbefd1a9f5d0c8d4097622184322bb75bd4d14256e76616d')
