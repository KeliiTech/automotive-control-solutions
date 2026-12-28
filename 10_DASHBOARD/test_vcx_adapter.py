import sys
import struct
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "vcx"))

from vcx_adapter import VcxElmSession, VcxError  # noqa: E402
from vcx_session import FrameParser, OP_MSG, frame_build  # noqa: E402
from acs_tuner.firmware_acquisition import (  # noqa: E402
    AccessGrant, FirmwareReadPermit, FirmwareReadProfile, UdsUploadRegion,
    UdsUploadReader, VcxFirmwareTransport, assemble_image_export,
    encode_request_upload,
)


class FakeTransport:
    def __init__(self, response=b""):
        self.response = response
        self.writes = []

    def write(self, data):
        self.writes.append(data)

    def read_some(self, timeout_s):
        if self.response:
            data, self.response = self.response, b""
            return data
        time.sleep(min(timeout_s, 0.01))
        return b""

    def close(self):
        pass


class FakeClient:
    def __init__(self):
        self.parser = FrameParser()
        self.rx_messages = []
        self.stray_frames = []


class FakeControlClient:
    instances = []

    def __init__(self, transport):
        self.transport = transport
        self.parser = FrameParser()
        self.rx_messages = []
        self.stray_frames = []
        self.calls = []
        self.session_ok = False
        self.channel_closed = False
        self.__class__.instances.append(self)

    def get_info(self):
        self.calls.append("get_info")

    def license_unlock(self):
        self.calls.append("license_unlock")
        self.session_ok = True

    def open_channel(self, chan, engine, baud):
        self.calls.append(("open_channel", chan, engine, baud))

    def close_channel(self, chan):
        self.channel_closed = True

    def xact(self, opcode, chan, payload):
        self.calls.append(("xact", opcode, chan, payload))
        return 0, b""


class FakeSocket:
    def __init__(self):
        self.was_closed = False

    def close(self):
        self.was_closed = True


def rx_frame(can_id, payload):
    can = struct.pack(">I", can_id) + payload
    body = struct.pack(">I", 0) + struct.pack(">H", len(can)) + can
    return frame_build(0x00, OP_MSG, 0, body)


class ScriptedFirmwareTransport(FakeTransport):
    """Offline VCX-wire fixture; never opens a socket or touches an ECU."""

    def __init__(self, image=b"ABCDEFGHIJ"):
        super().__init__()
        self.image = image
        self.offset = 0
        self.tx_parser = FrameParser()
        self.uds_requests = []

    def write(self, data):
        self.writes.append(data)
        for content in self.tx_parser.feed(data):
            body_length = struct.unpack_from(">H", content, 8)[0]
            body = content[10:10 + body_length]
            tx_id = struct.unpack_from(">I", body, 0)[0] & 0x7FF
            request = body[4:]
            self.uds_requests.append(request)
            if request[0] == 0x35:
                response = bytes.fromhex("75 10 06")
            elif request[0] == 0x36:
                counter = request[1]
                chunk = self.image[self.offset:self.offset + 4]
                self.offset += len(chunk)
                response = bytes((0x76, counter)) + chunk
            elif request == b"\x37":
                response = b"\x77"
            else:
                raise AssertionError(f"unexpected wire request {request.hex()}")
            self.response += rx_frame(tx_id + 8, response)


class VcxAdapterTests(unittest.TestCase):
    def make_dev(self, can_id=0x7E8, payload=b"\x41\x0c\x00\x00",
                 timeout=0.15):
        transport = FakeTransport(rx_frame(can_id, payload))
        dev = VcxElmSession(transport, FakeClient(), response_timeout=timeout)
        return dev, transport

    def test_request_reassembles_and_attributes_response(self):
        dev, transport = self.make_dev()
        result, raw = dev.request("010C", header="7DF", label="rpm")
        self.assertEqual(result, {0x7E8: b"\x41\x0c\x00\x00"})
        self.assertIn("TX 7DF:010C", raw)
        self.assertEqual(len(transport.writes), 1)

    def test_j1979_strips_positive_response_prefix(self):
        dev, _ = self.make_dev(payload=b"\x41\x0c\x01\x2c")
        result, _ = dev.j1979(0x01, "0C")
        self.assertEqual(result, {0x7E8: b"\x01\x2c"})

    def test_uds_read_decodes_positive_response(self):
        dev, _ = self.make_dev(payload=b"\x62\xf1\x90" + b"JM1TEST")
        result, _ = dev.uds_read("F190", header="7E0")
        self.assertEqual(result, {0x7E8: ("pos", b"JM1TEST")})

    def test_write_and_session_services_refused_before_wire(self):
        for command in ("04", "1003", "14FFFFFF", "2701", "2EF19000", "3101", "3E00"):
            with self.subTest(command=command):
                dev, transport = self.make_dev()
                with self.assertRaises(VcxError):
                    dev.request(command)
                self.assertEqual(transport.writes, [])

    def test_connect_handshake_and_close_use_distinct_filter_slots(self):
        FakeControlClient.instances.clear()
        sock = FakeSocket()
        with patch("vcx_adapter.socket.create_connection", return_value=sock):
            with patch("vcx_adapter.VcxClient", FakeControlClient):
                dev = VcxElmSession.connect("127.0.0.1", 35002)
                client = FakeControlClient.instances[-1]
                self.assertEqual(client.calls[:3], [
                    "get_info", "license_unlock",
                    ("open_channel", 0, 0x8001, 500000)])
                filters = [c for c in client.calls if isinstance(c, tuple)
                           and c[0] == "xact"]
                self.assertEqual(len(filters), 7)
                self.assertEqual([c[3][1] for c in filters], list(range(7)))
                self.assertEqual(
                    [struct.unpack_from(">I", c[3], 5)[0] for c in filters],
                    [0x7E8, 0x7E9, 0x768, 0x73F, 0x728, 0x72E, 0x738])
                dev.close()
        self.assertTrue(client.channel_closed)
        self.assertTrue(sock.was_closed)

    def test_adapter_reset_is_refused(self):
        dev, transport = self.make_dev()
        with self.assertRaises(VcxError):
            dev.at("ATZ")
        self.assertEqual(transport.writes, [])

    def test_no_response_returns_empty_map(self):
        transport = FakeTransport()
        dev = VcxElmSession(transport, FakeClient(), response_timeout=0.02)
        result, _ = dev.request("010C")
        self.assertEqual(result, {})

    def _firmware_permit(self):
        region = UdsUploadRegion(
            name="fixture-flash", address=0x1000, length=10,
            address_bytes=4, size_bytes=4, image_offset=0,
            memory_class="flash", data_format_identifier=0,
            evidence_ref="test-fixture:region",
        )
        identity = (("vin", "JM1TEST00000000001"),)
        profile = FirmwareReadProfile(
            profile_id="test-vcx-profile", status="verified",
            transport_id="vxdiag-binary-vcx", protocol_id="test-uds-upload",
            request_can_id=0x7E0, response_can_id=0x7E8,
            expected_identity=identity, regions=(region,),
            scope="full_controller", source_kind="live_ecu",
            profile_evidence_ref="test-fixture:profile",
            protocol_evidence_ref="test-fixture:protocol",
            access_evidence_ref="test-fixture:access",
            memory_map_evidence_ref="test-fixture:memory-map",
            integrity_evidence_ref="test-fixture:integrity",
            coverage_evidence_ref="test-fixture:coverage",
            full_image_size=10,
        )
        grant = AccessGrant(
            profile_id=profile.profile_id, identity=identity,
            method="test-fixture-only", evidence_ref="test-fixture:access",
            p2_star_timeout_s=1.0,
        )
        return region, FirmwareReadPermit(profile, region, grant, dict(identity))

    def test_firmware_upload_api_accepts_only_profiled_request_with_permit(self):
        response = rx_frame(0x7E8, b"\x75\x10\x06")
        transport = FakeTransport(response)
        dev = VcxElmSession(transport, FakeClient(), response_timeout=0.1)
        region, permit = self._firmware_permit()
        permit.begin()
        result = dev.firmware_read_exchange(
            encode_request_upload(region), permit=permit, timeout_s=1.0)
        self.assertEqual(result, [b"\x75\x10\x06"])
        self.assertEqual(len(transport.writes), 1)

    def test_firmware_upload_api_refuses_without_active_permit_before_wire(self):
        transport = FakeTransport(rx_frame(0x7E8, b"\x75\x10\x06"))
        dev = VcxElmSession(transport, FakeClient(), response_timeout=0.1)
        region, permit = self._firmware_permit()
        with self.assertRaises(VcxError):
            dev.firmware_read_exchange(
                encode_request_upload(region), permit=permit, timeout_s=1.0)
        self.assertEqual(transport.writes, [])

    def test_firmware_upload_api_refuses_other_services_before_wire(self):
        transport = FakeTransport()
        dev = VcxElmSession(transport, FakeClient(), response_timeout=0.1)
        _, permit = self._firmware_permit()
        permit.begin()
        with self.assertRaises(VcxError):
            dev.firmware_read_exchange(b"\x10\x03", permit=permit, timeout_s=1.0)
        self.assertEqual(transport.writes, [])

    def test_pending_then_final_upload_response_is_collected_once(self):
        response = (rx_frame(0x7E8, b"\x7f\x35\x78")
                    + rx_frame(0x7E8, b"\x75\x10\x06"))
        transport = FakeTransport(response)
        dev = VcxElmSession(transport, FakeClient(), response_timeout=0.1)
        region, permit = self._firmware_permit()
        permit.begin()
        result = dev.firmware_read_exchange(
            encode_request_upload(region), permit=permit, timeout_s=1.0)
        self.assertEqual(result, [b"\x7f\x35\x78", b"\x75\x10\x06"])
        self.assertEqual(len(transport.writes), 1)

    def test_acs_upload_engine_integrates_with_binary_vcx_offline_fixture(self):
        region, permit = self._firmware_permit()
        wire = ScriptedFirmwareTransport()
        dev = VcxElmSession(wire, FakeClient(), response_timeout=0.1)
        transport = VcxFirmwareTransport(dev, permit)
        reader = UdsUploadReader(
            transport, permit.profile, region, permit.grant,
            dict(permit.profile.expected_identity), permit=permit)
        result = reader.read_region()
        export = assemble_image_export(permit.profile, [result])
        self.assertEqual(export.data, b"ABCDEFGHIJ")
        self.assertTrue(export.full_controller_image)
        self.assertEqual(wire.uds_requests[0], encode_request_upload(region))
        self.assertEqual(wire.uds_requests[-1], b"\x37")
        self.assertEqual(wire.uds_requests[1:4], [b"\x36\x01", b"\x36\x02", b"\x36\x03"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
