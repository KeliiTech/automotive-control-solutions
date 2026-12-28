import hashlib
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from acs_tuner import acquisition_vcx as replay
from acs_tuner.acquisition import collect
from acs_tuner.firmware_acquisition import (
    AccessNotProven, FirmwareReadError, FirmwareReadPermit, TransferProtocolError,
    VcxFirmwareTransport, encode_request_upload,
)
from test_firmware_acquisition import LIVE_IDENTITY, make_profile


def test_cli_replay(tmp_path, monkeypatch):
    from acs_tuner import cli
    from acs_tuner.acquisition_verify import verify
    import json
    status = tmp_path/'snapshot.json'
    monkeypatch.setattr(cli, 'ACQUISITION_STATUS',status)
    output = tmp_path/'vcx.bin'
    with patch('socket.socket',side_effect=AssertionError), patch('subprocess.Popen',side_effect=AssertionError):
        assert cli.main(['firmware-read','--mode','simulate','--transport','vcx','--output',str(output)]) == 0
        assert verify(output)['verified_regions'] == 2
    assert json.loads(status.read_text())['status']=='simulated'
    assert json.loads(Path(str(output)+'.receipt.json').read_text())['backend']=='vcx-replay'


def test_offline_replay():
    progress = []
    report = replay.offline_replay(progress.append)
    assert progress == [4, 8, 10, 14, 18, 20]
    assert report == dict(mode='offline-vcx-replay', source_kind='synthetic_test',
                          vehicle_io_performed=False, accepted_bytes=20, frames_sent=10,
                          sha256=hashlib.sha256(b'ABCDEFGHIJ' * 2).hexdigest())


def test_boundary_refuses_before_wire():
    with replay.VcxFixture() as fixture:
        p = fixture.profile
        permit = FirmwareReadPermit(p, p.regions[0], fixture.grant(p), fixture.identify())
        adapter = fixture.transport(permit)
        request = encode_request_upload(permit.region)
        with pytest.raises(AccessNotProven):
            adapter.exchange(request, 1.0)
        permit.begin()
        for bad in (b'\x34', b'\x37', request[:-1]):
            with pytest.raises(AccessNotProven):
                adapter.exchange(bad, 1.0)
        with pytest.raises(TransferProtocolError):
            adapter.exchange(request, 2.0)
        assert not adapter.wire.writes
        hardware_id = replace(p, transport_id=VcxFirmwareTransport.name)
        synthetic = FirmwareReadPermit(hardware_id, p.regions[0], fixture.grant(p),
                                       fixture.identify())
        with pytest.raises(FirmwareReadError, match='synthetic'):
            VcxFirmwareTransport(SimpleNamespace(firmware_read_exchange=None), synthetic)


def test_bad_frames():
    frame = replay._frame(0, 0x7e8, bytes.fromhex('bb dd ee'))
    assert replay._decode(frame, 0, 0x7e8) == bytes.fromhex('bb dd ee')
    for invalid in (frame[:-1], frame + frame, frame[:5] + b'X' + frame[6:],
                    replay._frame(0, 0x7e9, b'x'), replay._frame(1, 0x7e8, b'x')):
        with pytest.raises(TransferProtocolError):
            replay._decode(invalid, 0, 0x7e8)


def test_actual_dashboard_adapter_with_memory_wire_only():
    # Exercise its live-only guard separately; never relabel the replay fixture.
    with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'obd-dash'), *sys.path]):
        from vcx_adapter import VcxElmSession
        from vcx_session import FrameParser as Parser
    profile, region, grant = make_profile(source_kind='live_ecu')
    profile = replace(profile, transport_id=VcxFirmwareTransport.name)
    wire = replay.FakeWire(region)
    client = SimpleNamespace(parser=Parser(), rx_messages=[], stray_frames=[])
    session = VcxElmSession(wire, client, response_timeout=0.1)
    permits = []

    def factory(permit):
        permits.append(permit)
        return VcxFirmwareTransport(session, permit)

    with patch.object(session, 'firmware_read_exchange', wraps=session.firmware_read_exchange) as exchange:
        result, = collect(profile, LIVE_IDENTITY, grant, factory)
    assert result.data == b'ABCDEFGHIJ'
    assert len(wire.writes) == exchange.call_count == 5
    assert all(call.kwargs['permit'] is permits[0] for call in exchange.call_args_list)
