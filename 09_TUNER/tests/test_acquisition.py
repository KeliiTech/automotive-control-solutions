import unittest
from dataclasses import replace
from unittest.mock import Mock
from test_firmware_acquisition import make_profile, ScriptedTransport, LIVE_IDENTITY
from acs_tuner.acquisition import collect

class Run(unittest.TestCase):
    def test_two(self):
        p, a, grant = make_profile()
        b = replace(a, name='second', address=0x2000, image_offset=10)
        p = replace(p, regions=(a,b), full_image_size=20)
        factory = Mock(side_effect=[ScriptedTransport(), ScriptedTransport()])
        results = collect(p, LIVE_IDENTITY, grant, factory)
        self.assertEqual(len(results), 2)
        self.assertEqual([c.args[0].region for c in factory.call_args_list], [a,b])
        self.assertIsNot(factory.call_args_list[0].args[0], factory.call_args_list[1].args[0])
    def test_select(self):
        from acs_tuner.acquisition import select, ProfileNotReady
        p,r,_ = make_profile()
        self.assertIs(select([p], LIVE_IDENTITY,p.transport_id),p)
        for profiles,identity in [([p,p],LIVE_IDENTITY),([p],{}),([],LIVE_IDENTITY),
                ([replace(p,regions=(r,replace(r,name='dup',image_offset=10)),full_image_size=20)], LIVE_IDENTITY)]:
            with self.assertRaises(ProfileNotReady):
                select(profiles,identity,p.transport_id)

    def test_abort(self):
        p,r,g = make_profile()
        broken = ScriptedTransport(drop_at=2)
        events = []
        from acs_tuner.firmware_acquisition import PartialTransferError
        with self.assertRaises(PartialTransferError):
            collect(p,LIVE_IDENTITY,g,lambda _:broken,events.append)
        self.assertEqual(events,[4])
        self.assertEqual(len(broken.requests),3)

    def test_deadline(self):
        p,r,g = make_profile()
        wire = ScriptedTransport()
        with self.assertRaises(TimeoutError):
            collect(p,LIVE_IDENTITY,g,lambda _:wire,deadline=0)
        self.assertFalse(wire.requests)
    def test_cli(self):
        import tempfile, io, json, hashlib
        from contextlib import redirect_stdout,redirect_stderr
        from pathlib import Path
        from unittest.mock import patch
        from acs_tuner.cli import main
        with tempfile.TemporaryDirectory() as d, patch('acs_tuner.cli.ACQUISITION_STATUS',Path(d)/'status.json'), patch('socket.socket',side_effect=AssertionError), patch('subprocess.Popen',side_effect=AssertionError), redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()) as out:
            dest=Path(d)/'sim.bin'
            args=['firmware-read','--output',str(dest),'--mode','simulate','--transport','fixture']
            self.assertEqual(main(args),0)
            record=json.loads(out.getvalue())
            self.assertFalse(record['vehicle_io_performed'])
            self.assertEqual(dest.read_bytes(),b'ABCDEFGHIJ'*2)
            self.assertEqual(record['sha256'],hashlib.sha256(dest.read_bytes()).hexdigest())
            self.assertEqual(record['accepted_bytes'],20)
            self.assertEqual(main(args),4)
            self.assertEqual(main(args[:4]+['live','--transport','vcx']),3)

    def test_incomplete(self):
        from acs_tuner.acquisition import run
        from acs_tuner.acquisition_sim import Fixture
        from pathlib import Path
        import tempfile,json
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'sim.bin'
            b=Fixture()
            b.transport=Mock(side_effect=[ScriptedTransport(),ScriptedTransport(drop_at=1)])
            with self.assertRaises(Exception):
                run([b.profile],b,dest,lambda _:None)
            self.assertTrue(b.closed)
            self.assertFalse(dest.exists())
            rec=json.loads(Path(str(dest)+'.receipt.json').read_text())
            self.assertEqual((rec['status'],rec['accepted_bytes']),('incomplete',10))
