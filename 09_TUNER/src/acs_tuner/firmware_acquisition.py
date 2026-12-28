"""Native, fail-closed UDS firmware-upload core for ACS.

This module does not guess a controller memory map, open a diagnostic session,
compute an ECU key, or issue security access. A read requires a verified
controller profile, a separately evidenced access grant, and a transport that
implements the dedicated firmware-read method. The target Mazda PE profile is
currently blocked because its memory map, PE security method, and exact upload
behavior have not been established.

UDS upload wire services used here are only 0x35 RequestUpload, 0x36
TransferData in upload direction (empty request data), and 0x37
RequestTransferExit. No RequestDownload, write, erase, reset, or generic
security-probing method is provided.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


class FirmwareReadError(RuntimeError):
    """Base class for fail-closed firmware acquisition errors."""


class ProfileNotReady(FirmwareReadError):
    pass


class AccessNotProven(FirmwareReadError):
    pass


class TransferProtocolError(FirmwareReadError):
    pass


class PendingOnlyResponse(TransferProtocolError):
    """The transport returned NRC 0x78 without a final response.

    The client intentionally does not resend the same UDS request.
    The transport must keep receiving under the P2* timeout supplied by the
    authorized runtime-session grant instead.
    """


class PartialTransferError(FirmwareReadError):
    def __init__(self, message: str, partial: bytes):
        super().__init__(message)
        self.partial = bytes(partial)


@dataclass(frozen=True)
class UdsUploadRegion:
    name: str
    address: int
    length: int
    address_bytes: int
    size_bytes: int
    image_offset: int
    memory_class: str
    data_format_identifier: int
    evidence_ref: str

    def __post_init__(self):
        if not self.name or not self.evidence_ref:
            raise ValueError("region name and evidence_ref are required")
        if not (1 <= self.address_bytes <= 8 and 1 <= self.size_bytes <= 8):
            raise ValueError("address_bytes and size_bytes must be 1..8")
        if self.address < 0 or self.address >= 1 << (8 * self.address_bytes):
            raise ValueError("region address does not fit address_bytes")
        if self.length <= 0 or self.length >= 1 << (8 * self.size_bytes):
            raise ValueError("region length does not fit size_bytes")
        if self.image_offset < 0:
            raise ValueError("image_offset cannot be negative")
        if not (0 <= self.data_format_identifier <= 0xFF):
            raise ValueError("data_format_identifier must be a byte")


def encode_request_upload(region: UdsUploadRegion) -> bytes:
    """Encode ISO 14229 RequestUpload from an explicit profile region."""
    alfid = (region.size_bytes << 4) | region.address_bytes
    return (bytes((0x35, region.data_format_identifier, alfid))
            + region.address.to_bytes(region.address_bytes, "big")
            + region.length.to_bytes(region.size_bytes, "big"))


def _final_response(responses: list[bytes], service: int) -> bytes:
    final = None
    for response in responses:
        if not isinstance(response, (bytes, bytearray)) or not response:
            raise TransferProtocolError("transport returned an empty/non-byte PDU")
        response = bytes(response)
        if response[0] == 0x7F:
            if len(response) < 3 or response[1] != service:
                raise TransferProtocolError(
                    f"negative response does not match service 0x{service:02X}")
            if response[2] == 0x78:
                continue
            raise TransferProtocolError(
                f"ECU negative response: SID 0x{service:02X}, NRC 0x{response[2]:02X}")
        final = response
    if final is None:
        raise PendingOnlyResponse(
            f"service 0x{service:02X} returned only responsePending; "
            "request was not resent")
    return final


def parse_request_upload_response(responses: list[bytes]) -> int:
    """Return maxNumberOfBlockLength from a positive 0x75 response."""
    response = _final_response(responses, 0x35)
    if len(response) < 3 or response[0] != 0x75:
        raise TransferProtocolError("RequestUpload response is not 0x75")
    length_format = response[1]
    width = length_format >> 4
    if not (1 <= width <= 8) or len(response) != 2 + width:
        raise TransferProtocolError("invalid maxNumberOfBlockLength encoding")
    maximum = int.from_bytes(response[2:], "big")
    if maximum <= 2:
        raise TransferProtocolError("maxNumberOfBlockLength cannot carry data")
    return maximum


def parse_transfer_data_response(responses: list[bytes], block_counter: int,
                                 expected_bytes: int) -> bytes:
    response = _final_response(responses, 0x36)
    if len(response) < 3 or response[0] != 0x76:
        raise TransferProtocolError("TransferData response is not 0x76")
    if response[1] != block_counter:
        raise TransferProtocolError(
            f"TransferData block counter {response[1]} != {block_counter}")
    data = response[2:]
    if len(data) != expected_bytes:
        raise TransferProtocolError(
            f"TransferData returned {len(data)} bytes; expected {expected_bytes}")
    return data


def parse_transfer_exit_response(responses: list[bytes]) -> bytes:
    response = _final_response(responses, 0x37)
    if not response or response[0] != 0x77:
        raise TransferProtocolError("RequestTransferExit response is not 0x77")
    return response[1:]


@dataclass(frozen=True)
class FirmwareReadProfile:
    profile_id: str
    status: str
    transport_id: str
    protocol_id: str
    request_can_id: int | None
    response_can_id: int | None
    expected_identity: tuple[tuple[str, str], ...]
    regions: tuple[UdsUploadRegion, ...]
    scope: str
    source_kind: str
    profile_evidence_ref: str | None
    protocol_evidence_ref: str | None
    access_evidence_ref: str | None
    memory_map_evidence_ref: str | None
    integrity_evidence_ref: str | None
    coverage_evidence_ref: str | None
    full_image_size: int | None

    def __post_init__(self):
        if not self.profile_id:
            raise ValueError("profile_id is required")
        if self.status not in ("candidate", "blocked", "verified"):
            raise ValueError("profile status must be candidate, blocked, or verified")
        if self.scope not in ("unknown", "region_only", "calibration_only",
                              "full_controller"):
            raise ValueError("unsupported image scope")
        if self.source_kind not in ("live_ecu", "synthetic_test"):
            raise ValueError("source_kind must be live_ecu or synthetic_test")
        keys = [k for k, _ in self.expected_identity]
        if not keys:
            raise ValueError("expected_identity must bind the profile to a controller")
        if len(keys) != len(set(keys)):
            raise ValueError("expected_identity contains duplicate keys")

    def blockers(self) -> list[str]:
        gaps = []
        if not self.transport_id:
            gaps.append("transport is unspecified")
        if self.transport_id == "vxdiag-binary-vcx":
            if self.request_can_id is None or self.response_can_id is None:
                gaps.append("verified request/response CAN IDs are missing")
            elif not (0 <= self.request_can_id <= 0x7FF
                      and 0 <= self.response_can_id <= 0x7FF):
                gaps.append("CAN IDs are not standard 11-bit IDs")
        if not self.protocol_id or not self.protocol_evidence_ref:
            gaps.append("target upload protocol evidence is missing")
        if not self.profile_evidence_ref:
            gaps.append("controller/profile identity evidence is missing")
        if not self.access_evidence_ref:
            gaps.append("controller session/security access evidence is missing")
        if not self.memory_map_evidence_ref or not self.regions:
            gaps.append("authoritative memory regions are missing")
        if self.scope == "full_controller":
            if not self.coverage_evidence_ref or not self.full_image_size:
                gaps.append("complete-controller coverage evidence is missing")
            elif not self._regions_cover_full_image():
                gaps.append("profile regions do not exactly cover the declared image")
        if self.scope == "calibration_only" and any(
                r.memory_class != "calibration" for r in self.regions):
            gaps.append("calibration-only profile contains a non-calibration region")
        return gaps

    def _regions_cover_full_image(self) -> bool:
        if not self.full_image_size or not self.regions:
            return False
        ordered = sorted(self.regions, key=lambda r: r.image_offset)
        cursor = 0
        for region in ordered:
            if region.image_offset != cursor:
                return False
            cursor += region.length
        return cursor == self.full_image_size

    def require_ready(self, live_identity: dict[str, str]) -> None:
        gaps = self.blockers()
        if gaps:
            raise ProfileNotReady("profile not ready: " + "; ".join(gaps))
        expected = dict(self.expected_identity)
        mismatches = {k: (expected[k], live_identity.get(k))
                      for k in expected if live_identity.get(k) != expected[k]}
        if mismatches:
            raise ProfileNotReady(f"live identity does not match profile: {mismatches}")


@dataclass(frozen=True)
class AccessGrant:
    profile_id: str
    identity: tuple[tuple[str, str], ...]
    method: str
    evidence_ref: str
    p2_star_timeout_s: float

    def require(self, profile: FirmwareReadProfile,
                live_identity: dict[str, str]) -> None:
        if not self.method or not self.evidence_ref:
            raise AccessNotProven("controller-access method/evidence is missing")
        if (not isinstance(self.p2_star_timeout_s, (int, float))
                or isinstance(self.p2_star_timeout_s, bool)
                or not self.p2_star_timeout_s > 0
                or self.p2_star_timeout_s > 300):
            raise AccessNotProven(
                "authorized session grant lacks a usable P2* timeout")
        if self.profile_id != profile.profile_id:
            raise AccessNotProven("access grant belongs to another profile")
        if self.evidence_ref != profile.access_evidence_ref:
            raise AccessNotProven("access grant evidence does not match profile")
        expected = dict(self.identity)
        if expected != dict(profile.expected_identity):
            raise AccessNotProven(
                "access grant is not bound to the complete profile identity")
        if any(live_identity.get(k) != v for k, v in expected.items()):
            raise AccessNotProven("access grant identity does not match live identity")


class FirmwareReadPermit:
    """Capability limited to one profiled 0x35/0x36/0x37 upload sequence."""

    def __init__(self, profile: FirmwareReadProfile, region: UdsUploadRegion,
                 grant: AccessGrant, live_identity: dict[str, str]):
        profile.require_ready(live_identity)
        grant.require(profile, live_identity)
        if region not in profile.regions:
            raise ProfileNotReady("region is not part of this evidence-bound profile")
        self.profile = profile
        self.region = region
        self.grant = grant
        self.live_identity = dict(live_identity)
        self.p2_star_timeout_s = float(grant.p2_star_timeout_s)
        self.phase = "idle"
        self.expected_counter = 1
        self.bytes_received = 0
        self.data_per_block = None

    @property
    def request_can_id(self) -> int:
        return self.profile.request_can_id

    @property
    def response_can_id(self) -> int:
        return self.profile.response_can_id

    def begin(self) -> None:
        if self.phase != "idle":
            raise TransferProtocolError("permit is already in use")
        self.phase = "request-upload"

    def authorize_request(self, request: bytes, request_can_id: int,
                          response_can_id: int) -> None:
        if request_can_id != self.request_can_id or response_can_id != self.response_can_id:
            raise AccessNotProven("CAN IDs do not match the evidence-bound profile")
        if self.phase == "request-upload":
            if bytes(request) != encode_request_upload(self.region):
                raise AccessNotProven("RequestUpload does not match profiled region")
            return
        if self.phase == "transfer":
            if len(request) != 2 or request[0] != 0x36:
                raise AccessNotProven("only empty-data upload TransferData is allowed")
            if request[1] != self.expected_counter:
                raise AccessNotProven("TransferData block counter is out of sequence")
            return
        if self.phase == "transfer-exit":
            if bytes(request) != b"\x37" or self.bytes_received != self.region.length:
                raise AccessNotProven("TransferExit is allowed only after full region")
            return
        raise AccessNotProven("no active profiled upload transaction")

    def upload_opened(self, maximum_block_length: int) -> None:
        if self.phase != "request-upload" or maximum_block_length <= 2:
            raise TransferProtocolError("invalid upload-open transition")
        self.data_per_block = maximum_block_length - 2
        self.phase = "transfer"

    def record_block(self, counter: int, byte_count: int) -> None:
        if self.phase != "transfer" or counter != self.expected_counter:
            raise TransferProtocolError("invalid transfer block state")
        if byte_count <= 0 or self.bytes_received + byte_count > self.region.length:
            raise TransferProtocolError("transfer block exceeds profiled region")
        self.bytes_received += byte_count
        self.expected_counter = (self.expected_counter + 1) & 0xFF
        if self.bytes_received == self.region.length:
            self.phase = "transfer-exit"

    def closed(self) -> None:
        if self.phase != "transfer-exit":
            raise TransferProtocolError("upload cannot close before region is complete")
        self.phase = "closed"

    def abort(self) -> None:
        self.phase = "aborted"


class UdsPduTransport(Protocol):
    name: str

    def exchange(self, request: bytes, timeout_s: float) -> list[bytes]:
        ...


class VcxFirmwareTransport:
    """Adapter for the ACS binary-VCX session's dedicated firmware-read API.

    The generic dashboard request method remains read-only and unchanged. This
    wrapper can only reach firmware-read PDUs through the permit-gated method.
    """

    name = "vxdiag-binary-vcx"

    def __init__(self, vcx_session: Any, permit: FirmwareReadPermit):
        if not hasattr(vcx_session, "firmware_read_exchange"):
            raise FirmwareReadError(
                "VCX session lacks the permit-gated firmware-read API")
        if permit.profile.transport_id != self.name:
            raise FirmwareReadError("permit is for a different transport")
        if permit.profile.source_kind != "live_ecu":
            raise FirmwareReadError("synthetic/test profile cannot use VCX hardware")
        self.vcx_session = vcx_session
        self.permit = permit

    def exchange(self, request: bytes, timeout_s: float) -> list[bytes]:
        return self.vcx_session.firmware_read_exchange(
            bytes(request), permit=self.permit, timeout_s=timeout_s)


@dataclass(frozen=True)
class RegionReadResult:
    profile_id: str
    region_name: str
    address: int
    image_offset: int
    data: bytes
    sha256: str
    scope: str
    controller_checksum_status: str
    controller_integrity_evidence_ref: str | None


@dataclass(frozen=True)
class RegionReceipt:
    name: str
    address: int
    length: int
    image_offset: int
    sha256: str
    memory_class: str
    evidence_ref: str


@dataclass(frozen=True)
class ImageExport:
    profile_id: str
    data: bytes
    sha256: str
    scope: str
    source_kind: str
    full_controller_image: bool
    coverage_evidence_ref: str | None
    controller_checksum_status: str
    controller_integrity_evidence_ref: str | None
    identity: tuple[tuple[str, str], ...]
    profile_evidence_ref: str
    protocol_evidence_ref: str
    access_evidence_ref: str
    memory_map_evidence_ref: str
    regions: tuple[RegionReceipt, ...]

    def __post_init__(self):
        if hashlib.sha256(self.data).hexdigest() != self.sha256:
            raise ValueError("ImageExport SHA-256 does not match its data")
        if self.full_controller_image and (
                self.scope != "full_controller" or not self.coverage_evidence_ref):
            raise ValueError("full-controller claim requires matching scope and evidence")


def _terminal_response(responses: list[bytes], service: int) -> bytes:
    return _final_response(responses, service)


class UdsUploadReader:
    """Read only explicitly profiled UDS upload regions from an authorized session."""

    def __init__(self, transport: UdsPduTransport, profile: FirmwareReadProfile,
                 region: UdsUploadRegion, grant: AccessGrant,
                 live_identity: dict[str, str],
                 permit: FirmwareReadPermit | None = None):
        profile.require_ready(live_identity)
        grant.require(profile, live_identity)
        if region not in profile.regions:
            raise ProfileNotReady("requested region is not in the profile")
        transport_id = getattr(transport, "name", None)
        if transport_id != profile.transport_id:
            raise ProfileNotReady(
                f"transport {transport_id!r} does not match profile {profile.transport_id!r}")
        self.transport = transport
        self.profile = profile
        self.region = region
        self.permit = permit or FirmwareReadPermit(
            profile, region, grant, live_identity)
        if (self.permit.profile != profile or self.permit.region != region
                or self.permit.grant != grant
                or self.permit.live_identity != dict(live_identity)):
            raise ProfileNotReady("permit does not match reader profile/region/grant")
        if getattr(transport, "permit", self.permit) is not self.permit:
            raise ProfileNotReady("VCX transport is bound to a different read permit")

    def _exchange(self, pdu: bytes) -> list[bytes]:
        self.permit.authorize_request(
            pdu, self.permit.request_can_id, self.permit.response_can_id)
        timeout = self.permit.p2_star_timeout_s
        return self.transport.exchange(pdu, timeout_s=timeout)

    def read_region(self, *, accepted=None, before_send=None) -> RegionReadResult:
        def exchange(pdu):
            if before_send:
                before_send(self.permit.p2_star_timeout_s)
            return self._exchange(pdu)

        out = bytearray()
        self.permit.begin()
        try:
            response = _terminal_response(
                exchange(encode_request_upload(self.region)), 0x35)
            maximum = parse_request_upload_response([response])
            self.permit.upload_opened(maximum)
            data_per_block = maximum - 2
            counter = 1
            while len(out) < self.region.length:
                wanted = min(data_per_block, self.region.length - len(out))
                try:
                    responses = exchange(bytes((0x36, counter)))
                    block_response = _terminal_response(responses, 0x36)
                    block = parse_transfer_data_response(
                        [block_response], counter, wanted)
                    self.permit.record_block(counter, len(block))
                except Exception as exc:
                    if isinstance(exc, PartialTransferError):
                        raise
                    raise PartialTransferError(
                        f"transfer stopped after {len(out)} bytes: {exc}", bytes(out)) from exc
                out.extend(block)
                if accepted:
                    accepted(len(block))
                counter = (counter + 1) & 0xFF
            exit_response = _terminal_response(exchange(b"\x37"), 0x37)
            parse_transfer_exit_response([exit_response])
            self.permit.closed()
        except BaseException:
            self.permit.abort()
            raise
        data = bytes(out)
        return RegionReadResult(
            profile_id=self.profile.profile_id,
            region_name=self.region.name,
            address=self.region.address,
            image_offset=self.region.image_offset,
            data=data,
            sha256=hashlib.sha256(data).hexdigest(),
            scope=self.profile.scope,
            controller_checksum_status="NOT_COMPUTED",
            controller_integrity_evidence_ref=self.profile.integrity_evidence_ref,
        )


def assemble_image_export(profile: FirmwareReadProfile,
                           results: list[RegionReadResult]) -> ImageExport:
    profile_gaps = profile.blockers()
    if profile_gaps:
        raise FirmwareReadError(
            "cannot export while profile evidence is incomplete: "
            + "; ".join(profile_gaps))
    by_name = {r.region_name: r for r in results}
    names = [r.name for r in profile.regions]
    if len(by_name) != len(results) or set(by_name) != set(names):
        raise FirmwareReadError("export requires exactly one result per profiled region")
    if any(item.profile_id != profile.profile_id for item in results):
        raise FirmwareReadError("region result belongs to a different profile")
    ordered = sorted((by_name[n] for n in names), key=lambda r: r.image_offset)
    profile_regions = {region.name: region for region in profile.regions}
    cursor = 0
    chunks = []
    for item in ordered:
        if item.image_offset != cursor:
            raise FirmwareReadError(
                "profile regions are not contiguous; do not invent padding")
        expected = profile_regions[item.region_name].length
        if len(item.data) != expected or hashlib.sha256(item.data).hexdigest() != item.sha256:
            raise FirmwareReadError(f"region artifact failed integrity check: {item.region_name}")
        chunks.append(item.data)
        cursor += len(item.data)
    data = b"".join(chunks)
    full = (profile.scope == "full_controller"
            and profile.coverage_evidence_ref is not None
            and profile.full_image_size == len(data)
            and profile._regions_cover_full_image())
    if profile.scope == "full_controller" and not full:
        raise FirmwareReadError("full-controller coverage evidence did not validate")
    digest = hashlib.sha256(data).hexdigest()
    receipts = tuple(
        RegionReceipt(
            name=item.region_name,
            address=item.address,
            length=len(item.data),
            image_offset=item.image_offset,
            sha256=item.sha256,
            memory_class=profile_regions[item.region_name].memory_class,
            evidence_ref=profile_regions[item.region_name].evidence_ref,
        ) for item in ordered
    )
    return ImageExport(
        profile_id=profile.profile_id,
        data=data,
        sha256=digest,
        scope=("full_controller" if full else profile.scope),
        source_kind=profile.source_kind,
        full_controller_image=full,
        coverage_evidence_ref=(profile.coverage_evidence_ref if full else None),
        controller_checksum_status="NOT_COMPUTED",
        controller_integrity_evidence_ref=profile.integrity_evidence_ref,
        identity=profile.expected_identity,
        profile_evidence_ref=profile.profile_evidence_ref,
        protocol_evidence_ref=profile.protocol_evidence_ref,
        access_evidence_ref=profile.access_evidence_ref,
        memory_map_evidence_ref=profile.memory_map_evidence_ref,
        regions=receipts,
    )


def export_binary_create_only(image: ImageExport, path: Path) -> tuple[Path, Path]:
    """Create an immutable binary+manifest pair; never overwrite either."""
    path = Path(path)
    manifest_path = path.with_name(path.name + ".manifest.json")
    if path.exists() or manifest_path.exists():
        raise FileExistsError("image or manifest already exists; refusing overwrite")
    path.parent.mkdir(parents=True, exist_ok=True)
    created_image = False
    created_manifest = False
    try:
        with path.open("xb") as stream:
            created_image = True
            stream.write(image.data)
            stream.flush()
            os.fsync(stream.fileno())
        disk_data = path.read_bytes()
        if (len(disk_data) != len(image.data)
                or hashlib.sha256(disk_data).hexdigest() != image.sha256):
            raise FirmwareReadError("exported image hash does not match read buffer")
        manifest = {
            "schema": "acs-firmware-acquisition/v1",
            "profile_id": image.profile_id,
            "image_file": path.name,
            "size_bytes": len(disk_data),
            "sha256": image.sha256,
            "source": image.source_kind,
            "scope": image.scope,
            "full_controller_image": image.full_controller_image,
            "coverage_evidence_ref": image.coverage_evidence_ref,
            "coverage_claim": ("complete_controller_image"
                               if image.full_controller_image else image.scope),
            "identity": dict(image.identity),
            "evidence": {
                "profile": image.profile_evidence_ref,
                "protocol": image.protocol_evidence_ref,
                "access": image.access_evidence_ref,
                "memory_map": image.memory_map_evidence_ref,
            },
            "regions": [
                {
                    "name": region.name,
                    "address": region.address,
                    "length": region.length,
                    "image_offset": region.image_offset,
                    "sha256": region.sha256,
                    "memory_class": region.memory_class,
                    "evidence_ref": region.evidence_ref,
                }
                for region in image.regions
            ],
            "file_sha256_status": "verified_after_write",
            "controller_checksum_status": image.controller_checksum_status,
            "controller_integrity_evidence_ref": image.controller_integrity_evidence_ref,
            "write_or_erase_performed": False,
        }
        with manifest_path.open("x", encoding="utf-8") as stream:
            created_manifest = True
            json.dump(manifest, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        if json.loads(manifest_path.read_text(encoding="utf-8")) != manifest:
            raise FirmwareReadError("manifest read-back does not match export metadata")
        path.chmod(0o444)
        return path, manifest_path
    except Exception:
        if created_image:
            try:
                path.unlink()
            except OSError:
                pass
        if created_manifest:
            try:
                manifest_path.unlink()
            except OSError:
                pass
        raise


def mazda_pe_candidate_profile() -> FirmwareReadProfile:
    """Known Mazda identity only; deliberately no guessed region or key."""
    return FirmwareReadProfile(
        profile_id="mazda-pe-jm1bl1v7xc1631431-candidate",
        status="candidate",
        transport_id="vxdiag-binary-vcx",
        protocol_id="UDS RequestUpload 0x35 / TransferData 0x36 / TransferExit 0x37 (unverified on this PCM)",
        request_can_id=0x7E0,
        response_can_id=0x7E8,
        expected_identity=(
            ("vin", "JM1BL1V7XC1631431"),
            ("cal_id", "PE2GEM000PE06020"),
            ("cvn", "CDA08E85"),
            ("f111", "PE07-188K1-A"),
            ("f112", "PE2G-18881-M"),
            ("f113", "PE2G-18881-L"),
            ("f188", "PE2G-188K2-M"),
        ),
        regions=(),
        scope="unknown",
        source_kind="live_ecu",
        profile_evidence_ref="/root/obd-dash/vehicles/JM1BL1V7XC1631431/scans/scan-20261228-015911.json",
        protocol_evidence_ref=None,
        access_evidence_ref=None,
        memory_map_evidence_ref=None,
        integrity_evidence_ref=None,
        coverage_evidence_ref=None,
        full_image_size=None,
    )
