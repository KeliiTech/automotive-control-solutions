import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path

from acs_tuner.firmware_acquisition import (
    AccessNotProven,
    AccessGrant,
    FirmwareReadProfile,
    FirmwareReadError,
    PartialTransferError,
    PendingOnlyResponse,
    ProfileNotReady,
    TransferProtocolError,
    UdsUploadReader,
    UdsUploadRegion,
    assemble_image_export,
    encode_request_upload,
    export_binary_create_only,
    mazda_pe_candidate_profile,
)
from acs_tuner.cli import main as cli_main

IDENTITY = (
    ("vin", "JM1TEST00000000001"),
    ("cal_id", "TEST-CAL"),
    ("cvn", "00112233"),
)
LIVE_IDENTITY = dict(IDENTITY)


def make_profile(*, scope="full_controller", source_kind="synthetic_test",
                 length=10, response_timeout=1.0):
    region = UdsUploadRegion(
        name="flash-test", address=0x1000, length=length,
        address_bytes=4, size_bytes=4, image_offset=0,
        memory_class=("calibration" if scope == "calibration_only" else "flash"),
        data_format_identifier=0,
        evidence_ref="test-fixture:region",
    )
    profile = FirmwareReadProfile(
        profile_id="test-profile", status="verified",
        transport_id="test-transport", protocol_id="uds-upload-test",
        request_can_id=0x7E0, response_can_id=0x7E8,
        expected_identity=IDENTITY, regions=(region,), scope=scope,
        source_kind=source_kind,
        profile_evidence_ref="test-fixture:profile",
        protocol_evidence_ref="test-fixture:protocol",
        access_evidence_ref="test-fixture:access",
        memory_map_evidence_ref="test-fixture:memory-map",
        integrity_evidence_ref="test-fixture:integrity",
        coverage_evidence_ref=("test-fixture:coverage"
                               if scope == "full_controller" else None),
        full_image_size=(length if scope == "full_controller" else None),
    )
    grant = AccessGrant(
        profile_id=profile.profile_id, identity=IDENTITY,
        method="test-fixture-only", evidence_ref="test-fixture:access",
        p2_star_timeout_s=response_timeout,
    )
    return profile, region, grant


class ScriptedTransport:
    name = "test-transport"

    def __init__(self, image=b"ABCDEFGHIJ", max_block=6,
                 pending_first=False, wrong_counter=False, drop_at=None):
        self.image = image
        self.max_block = max_block
        self.pending_first = pending_first
        self.wrong_counter = wrong_counter
        self.drop_at = drop_at
        self.requests = []
        self.timeouts = []
        self.offset = 0

    def exchange(self, request, timeout_s):
        request = bytes(request)
        self.requests.append(request)
        self.timeouts.append(timeout_s)
        if timeout_s <= 0:
            raise AssertionError("timeout must be explicit and positive")
        if request[0] == 0x35:
            if self.pending_first:
                return [bytes((0x7F, 0x35, 0x78))]
            return [bytes((0x75, 0x10, self.max_block))]
        if request[0] == 0x36:
            counter = request[1]
            if self.drop_at == counter:
                raise OSError("simulated transport drop")
            width = self.max_block - 2
            chunk = self.image[self.offset:self.offset + width]
            self.offset += len(chunk)
            response_counter = (counter + 1) & 0xFF if self.wrong_counter else counter
            return [bytes((0x76, response_counter)) + chunk]
        if request == b"\x37":
            return [b"\x77"]
        raise AssertionError(f"unexpected UDS request {request.hex()}")


class FirmwareAcquisitionTests(unittest.TestCase):
    def test_cli_firmware_status_reports_blockers_without_vehicle_io(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli_main(["firmware-status"])
        result = json.loads(output.getvalue())
        self.assertEqual(code, 3)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertFalse(result["vehicle_io_performed"])
        self.assertTrue(any("memory regions" in item
                            for item in result["blockers"]))
        self.assertTrue(any("controller checksum method" in item
                            for item in result["warnings"]))

    def test_cli_readiness_uses_evidence_not_status_or_prior_transfer_flag(self):
        profile_path = (Path(__file__).resolve().parents[1] / "specs"
                        / "mazda_pe_firmware_read_profile.json")
        fixture = json.loads(profile_path.read_text())
        fixture["status"] = "candidate"
        fixture["transport"]["firmware_transfer_verified"] = False
        fixture["protocol"]["target_support_evidence"] = ["test-authority-ref"]
        fixture["access"].update({
            "session_method": "test-authorized-session",
            "source": "test-access-evidence",
        })
        fixture["memory"].update({
            "regions": [{"name": "fixture", "address": 0, "length": 10}],
            "scope": "full_controller",
            "image_size_bytes": 10,
            "coverage_evidence": "test-coverage-evidence",
        })
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "profile.json"
            path.write_text(json.dumps(fixture))
            output = io.StringIO()
            with redirect_stdout(output):
                code = cli_main(["firmware-status", "--profile", str(path)])
        result = json.loads(output.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "PROFILE_READY_FOR_CONTROLLED_READ")
        self.assertEqual(result["declared_profile_status"], "candidate")
        self.assertFalse(result["vehicle_io_performed"])

    def test_request_upload_encoding_is_explicit_and_big_endian(self):
        region = UdsUploadRegion(
            name="r", address=0x1234, length=0x56,
            address_bytes=2, size_bytes=2, image_offset=0,
            memory_class="flash", data_format_identifier=0,
            evidence_ref="fixture",
        )
        self.assertEqual(encode_request_upload(region),
                         bytes.fromhex("35 00 22 12 34 00 56"))

    def test_blocked_mazda_profile_refuses_before_transport_io(self):
        profile = mazda_pe_candidate_profile()
        fake = ScriptedTransport()
        region = UdsUploadRegion(
            name="fixture", address=0, length=1,
            address_bytes=4, size_bytes=4, image_offset=0,
            memory_class="unknown", data_format_identifier=0,
            evidence_ref="test-fixture",
        )
        grant = AccessGrant(profile.profile_id, (), "none", "", 1.0)
        with self.assertRaises(ProfileNotReady):
            UdsUploadReader(fake, profile, region, grant, {})
        self.assertEqual(fake.requests, [])
        self.assertIsNone(profile.full_image_size)
        self.assertEqual(profile.regions, ())

    def test_read_region_and_full_coverage_export_with_scripted_transport(self):
        profile, region, grant = make_profile()
        transport = ScriptedTransport()
        reader = UdsUploadReader(transport, profile, region, grant, LIVE_IDENTITY)
        result = reader.read_region()
        self.assertEqual(result.data, b"ABCDEFGHIJ")
        self.assertEqual(result.sha256, hashlib.sha256(b"ABCDEFGHIJ").hexdigest())
        self.assertEqual(transport.requests[0], encode_request_upload(region))
        self.assertEqual(transport.requests[1:], [b"\x36\x01", b"\x36\x02", b"\x36\x03", b"\x37"])
        export = assemble_image_export(profile, [result])
        self.assertTrue(export.full_controller_image)
        self.assertEqual(export.scope, "full_controller")
        self.assertEqual(export.data, b"ABCDEFGHIJ")

    def test_declared_blocked_label_does_not_override_complete_evidence(self):
        profile, region, grant = make_profile()
        profile = replace(profile, status="blocked")
        result = UdsUploadReader(
            ScriptedTransport(), profile, region, grant, LIVE_IDENTITY).read_region()
        self.assertEqual(result.data, b"ABCDEFGHIJ")

    def test_session_grant_supplies_runtime_p2_star(self):
        profile, region, grant = make_profile()
        grant = replace(grant, p2_star_timeout_s=2.5)
        transport = ScriptedTransport()
        UdsUploadReader(transport, profile, region, grant, LIVE_IDENTITY).read_region()
        self.assertTrue(transport.timeouts)
        self.assertEqual(set(transport.timeouts), {2.5})

    def test_transport_mismatch_refuses_before_request(self):
        profile, region, grant = make_profile()
        transport = ScriptedTransport()
        transport.name = "wrong-transport"
        with self.assertRaises(ProfileNotReady):
            UdsUploadReader(transport, profile, region, grant, LIVE_IDENTITY)
        self.assertEqual(transport.requests, [])

    def test_calibration_profile_never_claims_full_controller(self):
        profile, region, grant = make_profile(scope="calibration_only")
        result = UdsUploadReader(
            ScriptedTransport(), profile, region, grant, LIVE_IDENTITY).read_region()
        export = assemble_image_export(profile, [result])
        self.assertFalse(export.full_controller_image)
        self.assertEqual(export.scope, "calibration_only")
        self.assertIsNone(export.coverage_evidence_ref)

    def test_pending_only_response_fails_without_resending_request(self):
        profile, region, grant = make_profile()
        transport = ScriptedTransport(pending_first=True)
        reader = UdsUploadReader(transport, profile, region, grant, LIVE_IDENTITY)
        with self.assertRaises(PendingOnlyResponse):
            reader.read_region()
        self.assertEqual(transport.requests, [encode_request_upload(region)])

    def test_wrong_block_counter_fails_closed(self):
        profile, region, grant = make_profile()
        reader = UdsUploadReader(
            ScriptedTransport(wrong_counter=True), profile, region, grant,
            LIVE_IDENTITY)
        with self.assertRaises(PartialTransferError):
            reader.read_region()

    def test_unverified_access_grant_refuses_before_transport_io(self):
        profile, region, grant = make_profile()
        bad = AccessGrant(profile.profile_id, IDENTITY, "unknown", "", 1.0)
        transport = ScriptedTransport()
        with self.assertRaises(AccessNotProven):
            UdsUploadReader(transport, profile, region, bad, LIVE_IDENTITY)
        self.assertEqual(transport.requests, [])

    def test_create_only_export_hashes_and_preserves_scope(self):
        profile, region, grant = make_profile(scope="calibration_only")
        result = UdsUploadReader(
            ScriptedTransport(), profile, region, grant, LIVE_IDENTITY).read_region()
        export = assemble_image_export(profile, [result])
        with tempfile.TemporaryDirectory() as tmp:
            image_path, manifest_path = export_binary_create_only(
                export, Path(tmp) / "cal.bin")
            manifest = json.loads(manifest_path.read_text())
            self.assertEqual(image_path.read_bytes(), b"ABCDEFGHIJ")
            self.assertEqual(manifest["sha256"], export.sha256)
            self.assertEqual(manifest["scope"], "calibration_only")
            self.assertFalse(manifest["full_controller_image"])
            self.assertEqual(manifest["file_sha256_status"], "verified_after_write")
            self.assertEqual(manifest["controller_checksum_status"], "NOT_COMPUTED")
            self.assertEqual(manifest["source"], "synthetic_test")
            self.assertEqual(manifest["identity"], dict(IDENTITY))
            self.assertEqual(manifest["regions"][0]["address"], 0x1000)
            self.assertEqual(manifest["evidence"]["memory_map"],
                             "test-fixture:memory-map")
            with self.assertRaises(FileExistsError):
                export_binary_create_only(export, image_path)

    def test_full_profile_without_coverage_proof_is_blocked(self):
        profile, region, grant = make_profile()
        broken = FirmwareReadProfile(
            profile_id=profile.profile_id, status=profile.status,
            transport_id=profile.transport_id, protocol_id=profile.protocol_id,
            request_can_id=profile.request_can_id,
            response_can_id=profile.response_can_id,
            expected_identity=profile.expected_identity,
            regions=profile.regions, scope=profile.scope,
            source_kind=profile.source_kind,
            profile_evidence_ref=profile.profile_evidence_ref,
            protocol_evidence_ref=profile.protocol_evidence_ref,
            access_evidence_ref=profile.access_evidence_ref,
            memory_map_evidence_ref=profile.memory_map_evidence_ref,
            integrity_evidence_ref=profile.integrity_evidence_ref,
            coverage_evidence_ref=None, full_image_size=None,
        )
        with self.assertRaises(ProfileNotReady):
            UdsUploadReader(ScriptedTransport(), broken, region, grant, LIVE_IDENTITY)


if __name__ == "__main__":
    unittest.main(verbosity=2)
