"""Deterministic fixture. Never opens a device or socket."""
from .firmware_acquisition import (AccessGrant, FirmwareReadProfile, UdsUploadRegion,
                                   encode_request_upload, TransferProtocolError)


class Wire:
    name = 'test-transport'

    def __init__(self, permit):
        self.permit = permit
        self.steps = iter([(encode_request_upload(permit.region), bytes.fromhex('751006')),
                           (b'6\x01', b'v\x01ABCD'), (b'6\x02', b'v\x02EFGH'),
                           (b'6\x03', b'v\x03IJ'), (b'7', b'w')])

    def exchange(self, request, timeout_s):
        expected, response = next(self.steps)
        if request != expected or timeout_s != self.permit.p2_star_timeout_s:
            raise TransferProtocolError('fixture sequence mismatch')
        return [response]


class Fixture:
    name = Wire.name
    identity = (('vin','SYNTHETIC-ONLY'), ('cal_id','TEST'), ('cvn','00000000'))
    profile = FirmwareReadProfile(
        'fixture-two', 'verified', name, 'fixture-upload', 1, 2, identity,
        tuple(UdsUploadRegion(f'fixture-{i}', addr, 10, 4, 4, i*10, 'flash', 0,
                              'fixture:region') for i, addr in enumerate((4096,8192))),
        'full_controller','synthetic_test','fixture:profile','fixture:protocol',
        'fixture:access','fixture:map','fixture:integrity','fixture:coverage',20)
    closed = True
    transport = Wire

    def __enter__(self):
        self.closed = False
        return self

    def identify(self):
        return dict(self.identity)

    def grant(self, profile):
        if self.closed or profile != self.profile:
            raise ValueError('fixture channel mismatch')
        return AccessGrant(profile.profile_id,self.identity,'simulation','fixture:access',1.0)

    def __exit__(self, *exc):
        self.closed = True
