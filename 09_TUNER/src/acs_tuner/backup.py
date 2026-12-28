"""Offline ECU-image artifact manifesting and verification.

This module consumes an already-existing local file. It never talks to an
ECU, interprets declared address ranges as proof of complete flash coverage,
or claims that an image can be restored. File SHA-256 and controller
checksum/coverage/restore compatibility are reported as separate facts.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .dump import Dump, copy_file_verified

SCHEMA = "acs-ecu-image-manifest/v1"


def _integer(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be an integer, not a boolean")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError as exc:
            raise ValueError(f"{field} must be an integer or 0x-prefixed value") from exc
    raise ValueError(f"{field} must be an integer or 0x-prefixed value")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalise_ranges(ranges: Iterable[dict], image: bytes) -> tuple[list[dict], dict]:
    if ranges is None:
        ranges = []
    if not isinstance(ranges, (list, tuple)):
        raise ValueError("ranges must be a list of range objects")

    normal = []
    image_intervals = []
    ecu_intervals = []
    for index, item in enumerate(ranges):
        if not isinstance(item, dict):
            raise ValueError(f"range {index} must be an object")
        offset = _integer(item.get("image_offset"), f"ranges[{index}].image_offset")
        length = _integer(item.get("length"), f"ranges[{index}].length")
        if offset < 0 or length <= 0 or offset + length > len(image):
            raise ValueError(f"range {index} falls outside the image file")
        address_raw = item.get("ecu_address")
        address = None if address_raw is None else _integer(
            address_raw, f"ranges[{index}].ecu_address")
        if address is not None and address < 0:
            raise ValueError(f"range {index} has a negative ECU address")
        image_intervals.append((offset, offset + length, index))
        if address is not None:
            ecu_intervals.append((address, address + length, index))
        segment = image[offset:offset + length]
        normal.append({
            "label": str(item.get("label", f"range-{index + 1}")),
            "image_offset": offset,
            "length": length,
            "ecu_address": (None if address is None else f"0x{address:X}"),
            "source": "caller_declared_not_independently_authenticated",
            "range_sha256": _sha256(segment),
        })

    def check_nonoverlap(intervals, label):
        ordered = sorted(intervals)
        for previous, current in zip(ordered, ordered[1:]):
            if current[0] < previous[1]:
                raise ValueError(
                    f"declared {label} ranges overlap: {previous[2]} and {current[2]}")
        return ordered

    image_intervals = check_nonoverlap(image_intervals, "image-offset")
    ecu_intervals = check_nonoverlap(ecu_intervals, "ECU-address")

    mapped_file_bytes = sum(end - start for start, end, _ in image_intervals)
    file_contiguous = bool(image_intervals) and image_intervals[0][0] == 0
    if file_contiguous:
        cursor = 0
        for start, end, _ in image_intervals:
            if start != cursor:
                file_contiguous = False
                break
            cursor = end
        file_contiguous = file_contiguous and cursor == len(image)

    ecu_covered_bytes = sum(end - start for start, end, _ in ecu_intervals)
    ecu_span_bytes = (ecu_intervals[-1][1] - ecu_intervals[0][0]
                      if ecu_intervals else 0)
    ecu_gaps = max(0, ecu_span_bytes - ecu_covered_bytes) if ecu_intervals else None
    coverage = {
        "image_file_size_bytes": len(image),
        "declared_image_bytes_mapped": mapped_file_bytes,
        "image_file_bytes_without_declared_range": len(image) - mapped_file_bytes,
        "declared_ranges_cover_entire_file": file_contiguous,
        "ecu_addressed_bytes_declared": ecu_covered_bytes,
        "ecu_address_span_bytes": ecu_span_bytes if ecu_intervals else None,
        "gaps_inside_declared_ecu_address_span_bytes": ecu_gaps,
        "ecu_memory_map_status": "caller_declared" if ecu_intervals else "not_provided",
        "full_ecu_memory_coverage": False,
        "coverage_claim": "not_established",
        "reason": ("No independently verified ECU memory map/total size is supplied; "
                   "file-range coverage cannot prove full-device coverage."),
    }
    return normal, coverage


def _controller_integrity(dump: Dump, controller: str | None) -> dict:
    if not controller:
        return {
            "status": "NOT_CHECKED",
            "profile": None,
            "detail": "No controller-specific checksum profile selected; file SHA-256 only.",
        }
    try:
        from .plugins import get_plugin
        plugin = get_plugin(controller)
    except KeyError:
        return {
            "status": "UNVERIFIED",
            "profile": None,
            "detail": f"No registered checksum plugin for controller '{controller}'.",
        }
    status, detail = plugin.validate(dump)
    return {"status": status, "profile": plugin.spec, "detail": detail}


def build_backup_manifest(image_path: Path, *, metadata: dict | None = None,
                          ranges: list[dict] | None = None,
                          controller: str | None = None) -> dict:
    """Describe a local image file without claiming a complete ECU backup."""
    dump = Dump(Path(image_path))
    if metadata is None:
        metadata = {}
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be a JSON object")
    try:
        json.dumps(metadata)
    except (TypeError, ValueError) as exc:
        raise ValueError("metadata must contain only JSON-compatible values") from exc
    normal_ranges, coverage = _normalise_ranges(ranges, dump.data)
    controller_integrity = _controller_integrity(dump, controller)
    return {
        "schema": SCHEMA,
        "artifact": {
            "file_name": dump.path.name,
            "size_bytes": dump.size,
            "sha256": dump.sha256,
            "hash_scope": "entire imported file",
        },
        "acquisition": {
            "mode": "offline_file",
            "ecu_io_performed": False,
            "metadata_authentication": "not_established",
        },
        "identity": {
            "status": "caller_supplied_not_independently_authenticated"
                         if metadata else "unknown",
            "values": metadata,
        },
        "coverage": {**coverage, "ranges": normal_ranges},
        "integrity": {
            "file_sha256": {"status": "computed", "value": dump.sha256},
            "controller_checksum": controller_integrity,
        },
        "restore_compatibility": {
            "status": "NOT_ESTABLISHED",
            "required_evidence": [
                "exact physical ECU hardware/processor identification",
                "documented original-read method and complete memory map",
                "tool/interface support for this exact ECU revision",
                "independent restore/readback compatibility evidence",
            ],
        },
        "backup_claim": "ARTIFACT_INTEGRITY_ONLY",
    }


def verify_backup_artifact(image_path: Path, manifest: dict) -> dict:
    """Recheck file and declared-range hashes; never upgrades ECU coverage."""
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA:
        raise ValueError("unsupported or malformed ACS ECU-image manifest")
    dump = Dump(Path(image_path))
    artifact = manifest.get("artifact")
    coverage = manifest.get("coverage")
    if not isinstance(artifact, dict) or not isinstance(coverage, dict):
        raise ValueError("manifest is missing artifact or coverage records")
    range_items = coverage.get("ranges", [])
    if not isinstance(range_items, list):
        raise ValueError("manifest coverage ranges must be a list")
    size_ok = dump.size == artifact.get("size_bytes")
    sha_ok = dump.sha256 == artifact.get("sha256")
    ranges_ok = True
    checked_ranges = 0
    for item in range_items:
        if not isinstance(item, dict):
            ranges_ok = False
            break
        offset = _integer(item.get("image_offset"), "range.image_offset")
        length = _integer(item.get("length"), "range.length")
        if offset < 0 or length <= 0 or offset + length > dump.size:
            ranges_ok = False
            break
        if _sha256(dump.data[offset:offset + length]) != item.get("range_sha256"):
            ranges_ok = False
            break
        checked_ranges += 1
    return {
        "artifact_matches_manifest": bool(size_ok and sha_ok and ranges_ok),
        "size_matches": size_ok,
        "sha256_matches": sha_ok,
        "declared_range_hashes_match": ranges_ok,
        "declared_ranges_checked": checked_ranges,
        "full_ecu_memory_coverage": False,
        "restore_compatibility": "NOT_ESTABLISHED",
    }


def write_manifest_no_overwrite(path: Path, manifest: dict) -> None:
    """Write a JSON sidecar once; refuse to overwrite an existing manifest."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        with path.open("x", encoding="utf-8") as stream:
            created = True
            json.dump(manifest, stream, indent=2, sort_keys=True)
            stream.write("\n")
    except Exception:
        if created:
            try:
                path.unlink()
            except OSError:
                pass
        raise


def archive_image(image_path: Path, archive_dir: Path, *,
                  metadata: dict | None = None, ranges: list[dict] | None = None,
                  controller: str | None = None) -> tuple[Path, Path, dict]:
    """Copy an existing file into a fresh archive and hash-verify it.

    The source remains untouched. Both the archive image and manifest are
    create-only; an existing artifact is never replaced by this operation.
    """
    source = Dump(Path(image_path))
    destination = Path(archive_dir) / source.path.name
    manifest_path = destination.with_name(destination.name + ".manifest.json")
    archived = copy_file_verified(source.path, destination, source.sha256)
    try:
        manifest = build_backup_manifest(archived, metadata=metadata,
                                         ranges=ranges, controller=controller)
        write_manifest_no_overwrite(manifest_path, manifest)
    except Exception:
        try:
            archived.unlink()
        except OSError:
            pass
        raise
    return archived, manifest_path, manifest
