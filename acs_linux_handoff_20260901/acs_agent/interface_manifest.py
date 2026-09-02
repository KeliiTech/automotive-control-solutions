"""Pure offline contract for caller-supplied interface capability metadata.

This module deliberately has no discovery, device, transport, process, network, or
vehicle API. A normalized manifest describes claims; it never proves capability.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any


INTERFACE_CAPABILITY_MANIFEST_SCHEMA = "acs.interface-capability-manifest.v1"

_REQUIRED_TEXT_FIELDS = ("interface_id", "display_name")
_REQUIRED_LABEL_FIELDS = (
    "transport_labels",
    "physical_protocol_labels",
    "declared_capability_labels",
    "limitations",
)
_RESERVED_OUTPUT_FIELDS = frozenset(
    {"schema", "offline_only", "actionable", "vehicle_association"}
)
_ACTION_TOKENS = frozenset(
    {
        "command",
        "commands",
        "endpoint",
        "endpoints",
        "open",
        "connect",
        "transceive",
        "send",
        "write",
        "flash",
        "clear",
        "driver",
        "dll",
        "invoke",
        "invocation",
        "executable",
    }
)


class InterfaceManifestError(ValueError):
    """Caller-supplied metadata violates the offline descriptor contract."""


class InterfaceCapabilityManifest(dict[str, Any]):
    """Canonical pure-data interface descriptor marked offline/non-actionable."""


def _key_tokens(key: str) -> set[str]:
    normalized = "".join(character.lower() if character.isalnum() else " " for character in key)
    return set(normalized.split())


def _normalize_text(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InterfaceManifestError(f"{path} must be a non-empty string")
    return value.strip()


def _normalize_labels(value: Any, path: str) -> list[str]:
    if not isinstance(value, (list, tuple)):
        raise InterfaceManifestError(f"{path} must be a list of non-empty strings")
    normalized: list[str] = []
    for index, item in enumerate(value):
        label = _normalize_text(item, f"{path}[{index}]")
        if label not in normalized:
            normalized.append(label)
    if not normalized:
        raise InterfaceManifestError(f"{path} must not be empty")
    return normalized


def _copy_descriptive_value(value: Any, path: str) -> Any:
    if callable(value):
        raise InterfaceManifestError(f"{path} callable values are not permitted")
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise InterfaceManifestError(f"{path} must be finite")
        return value
    if isinstance(value, (list, tuple)):
        return [
            _copy_descriptive_value(item, f"{path}[{index}]")
            for index, item in enumerate(value)
        ]
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key in sorted(value):
            if not isinstance(key, str) or not key.strip():
                raise InterfaceManifestError(f"{path} keys must be non-empty strings")
            if _key_tokens(key) & _ACTION_TOKENS:
                raise InterfaceManifestError(f"{path}.{key} action-bearing field is not permitted")
            result[key] = _copy_descriptive_value(value[key], f"{path}.{key}")
        return result
    raise InterfaceManifestError(
        f"{path} must contain descriptive JSON-compatible values only"
    )


def normalize_interface_manifest(source: Mapping[str, Any]) -> InterfaceCapabilityManifest:
    """Validate and copy one in-memory descriptor without external side effects."""
    if not isinstance(source, Mapping):
        raise InterfaceManifestError("interface manifest must be an in-memory mapping")

    for key, value in source.items():
        if not isinstance(key, str) or not key.strip():
            raise InterfaceManifestError("interface manifest keys must be non-empty strings")
        if key in _RESERVED_OUTPUT_FIELDS:
            raise InterfaceManifestError(f"{key} is reserved canonical output metadata")
        if _key_tokens(key) & _ACTION_TOKENS:
            raise InterfaceManifestError(f"{key} action-bearing field is not permitted")
        _copy_descriptive_value(value, key)

    missing = [
        field
        for field in (*_REQUIRED_TEXT_FIELDS, *_REQUIRED_LABEL_FIELDS, "provenance", "confidence")
        if field not in source
    ]
    if missing:
        raise InterfaceManifestError("missing required fields: " + ", ".join(missing))

    confidence = source["confidence"]
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        raise InterfaceManifestError("confidence must be a number from 0 through 1")
    if not math.isfinite(float(confidence)) or not 0 <= confidence <= 1:
        raise InterfaceManifestError("confidence must be a number from 0 through 1")

    provenance = source["provenance"]
    if not isinstance(provenance, Mapping) or not provenance:
        raise InterfaceManifestError("provenance must be a non-empty descriptive mapping")

    normalized = InterfaceCapabilityManifest(
        schema=INTERFACE_CAPABILITY_MANIFEST_SCHEMA,
        offline_only=True,
        actionable=False,
        vehicle_association=None,
    )
    for key in sorted(source):
        if key in _REQUIRED_TEXT_FIELDS:
            normalized[key] = _normalize_text(source[key], key)
        elif key in _REQUIRED_LABEL_FIELDS:
            normalized[key] = _normalize_labels(source[key], key)
        elif key == "confidence":
            normalized[key] = float(confidence)
        else:
            normalized[key] = _copy_descriptive_value(source[key], key)
    return normalized


__all__ = [
    "INTERFACE_CAPABILITY_MANIFEST_SCHEMA",
    "InterfaceCapabilityManifest",
    "InterfaceManifestError",
    "normalize_interface_manifest",
]
