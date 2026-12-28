"""Offline binary VCX replay only. No device, channel setup or socket."""
from dataclasses import replace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import struct
import time

from .acquisition import collect
from .acquisition_sim import Fixture
from .firmware_acquisition import (
    FirmwareReadPermit, ProfileNotReady, TransferProtocolError,
    assemble_image_export, encode_request_upload,
)

# Load the sibling project's actual framing codec without modifying sys.path.
_spec = spec_from_file_location('_vcx_codec', Path(__file__).resolve().parents[3]
                                / 'vcx' / 'vcx_session.py')
_codec = module_from_spec(_spec)
_spec.loader.exec_module(_codec)


def _frame(direction, can_id, pdu):
    body = struct.pack('>IHI', 0, len(pdu) + 4, can_id) + pdu
    return _codec.frame_build(direction, _codec.OP_MSG, 0, body)


def _decode(frame, direction, can_id):
    frames = _codec.FrameParser().feed(frame)
    if len(frames) != 1 or len(frames[0]) < 16:
        raise TransferProtocolError('missing or invalid VCX message')
    pdu = frames[0][14:-1]
    # The fixture accepts only a single canonical frame, including its header,
    # channel, declared length, CAN address, escaping and checksum.
    if frame != _frame(direction, can_id, pdu):
        raise TransferProtocolError('unexpected VCX envelope')
    return pdu


class FakeWire:
    """In-memory ISO15765 peer. Only the fixed fixture transcript is accepted."""

    def __init__(self, region):
        self.writes = []
        self.pending = b''
        self.steps = iter([(encode_request_upload(region), bytes.fromhex('751006')),
                           (b'6\x01', b'v\x01ABCD'), (b'6\x02', b'v\x02EFGH'),
                           (b'6\x03', b'v\x03IJ'), (b'7', b'w')])

    def write(self, frame):
        request = _decode(frame, 1, 0x7E0)
        if self.pending:
            raise TransferProtocolError('unread VCX response')
        expected, response = next(self.steps, (None, None))
        if request != expected:
            raise TransferProtocolError('unexpected VCX fixture request')
        self.writes.append(frame)
        self.pending = _frame(0, 0x7E8, response)

    def read_some(self, timeout_s):
        if not self.pending:
            time.sleep(min(timeout_s, 0.01))
        response, self.pending = self.pending, b''
        return response


class VcxFixture(Fixture):
    name = 'offline-binary-vcx'
    profile = replace(Fixture.profile, transport_id=name, request_can_id=0x7E0,
                      response_can_id=0x7E8)

    def __init__(self):
        self.wires = []

    def transport(self, permit):
        adapter = _ReplayTransport(self, permit)
        self.wires.append(adapter.wire)
        return adapter


class _ReplayTransport:
    name = VcxFixture.name

    def __init__(self, fixture, permit):
        if (fixture.closed or not isinstance(permit, FirmwareReadPermit)
                or permit.profile != VcxFixture.profile
                or permit.profile.source_kind != 'synthetic_test'):
            raise ProfileNotReady('offline VCX fixture permit required')
        self.fixture = fixture
        self.permit = permit
        self.wire = FakeWire(permit.region)

    def exchange(self, request, timeout_s):
        permit = self.permit
        if self.fixture.closed or timeout_s != permit.p2_star_timeout_s:
            raise TransferProtocolError('closed fixture or incorrect P2*')
        permit.authorize_request(request, permit.request_can_id, permit.response_can_id)
        self.wire.write(_frame(1, permit.request_can_id, request))
        return [_decode(self.wire.read_some(timeout_s), 0, permit.response_can_id)]


def offline_replay(progress=None):
    """CLI entry point returning a JSON-ready simulation report, never live data."""
    with VcxFixture() as fixture:
        profile = fixture.profile
        results = collect(profile, fixture.identify(), fixture.grant(profile),
                          fixture.transport, progress)
    image = assemble_image_export(profile, results)
    return dict(mode='offline-vcx-replay', source_kind=image.source_kind,
                vehicle_io_performed=False, accepted_bytes=len(image.data),
                frames_sent=sum(len(wire.writes) for wire in fixture.wires),
                sha256=image.sha256)
