import ast
import copy
import inspect
from pathlib import Path

import pytest

from acs_agent.interface_manifest import (
    INTERFACE_CAPABILITY_MANIFEST_SCHEMA,
    InterfaceCapabilityManifest,
    InterfaceManifestError,
    normalize_interface_manifest,
)


def _manifest():
    return {
        "interface_id": "  nano-nx500-pro  ",
        "display_name": " Nano NX500 Pro ",
        "transport_labels": [" USB ", "Bluetooth", "USB"],
        "physical_protocol_labels": ["CAN", " ISO 15765-4 "],
        "declared_capability_labels": ["Ford diagnostics", "J2534 declared"],
        "limitations": ["Capabilities are vendor-declared", "No live verification"],
        "provenance": {
            "source_kind": "owner-supplied inventory",
            "source_reference": "offline fixture",
        },
        "confidence": 0.75,
        "vendor_labels": {"family": "Nano", "status": "declared"},
    }


def test_normalizes_in_memory_descriptor_to_canonical_non_actionable_manifest():
    source = _manifest()

    result = normalize_interface_manifest(source)

    assert isinstance(result, InterfaceCapabilityManifest)
    assert result["schema"] == INTERFACE_CAPABILITY_MANIFEST_SCHEMA
    assert result["interface_id"] == "nano-nx500-pro"
    assert result["display_name"] == "Nano NX500 Pro"
    assert result["transport_labels"] == ["USB", "Bluetooth"]
    assert result["offline_only"] is True
    assert result["actionable"] is False
    assert result["vehicle_association"] is None
    assert result["vendor_labels"] == {"family": "Nano", "status": "declared"}


def test_normalization_is_deterministic_and_does_not_mutate_caller_data():
    source = _manifest()
    original = copy.deepcopy(source)

    first = normalize_interface_manifest(source)
    second = normalize_interface_manifest(source)

    assert first == second
    assert source == original
    assert first is not second
    assert first["provenance"] is not source["provenance"]


@pytest.mark.parametrize("field", ["provenance", "confidence", "limitations"])
def test_required_safety_evidence_fields_fail_closed(field):
    source = _manifest()
    del source[field]

    with pytest.raises(InterfaceManifestError, match=field):
        normalize_interface_manifest(source)


@pytest.mark.parametrize(
    "unsafe_update",
    [
        {"command": "scan"},
        {"network_endpoint": "http://127.0.0.1"},
        {"open": True},
        {"driver_dll": "vendor.dll"},
        {"nested": {"send": "payload"}},
        {"callback": lambda: None},
    ],
)
def test_callable_and_action_bearing_fields_fail_closed(unsafe_update):
    source = _manifest()
    source.update(unsafe_update)

    with pytest.raises(InterfaceManifestError, match="not permitted|callable"):
        normalize_interface_manifest(source)


def test_invalid_confidence_and_empty_limitations_fail_closed():
    source = _manifest()
    source["confidence"] = 1.1
    with pytest.raises(InterfaceManifestError, match="confidence"):
        normalize_interface_manifest(source)

    source = _manifest()
    source["limitations"] = []
    with pytest.raises(InterfaceManifestError, match="limitations"):
        normalize_interface_manifest(source)


def test_package_exports_only_manifest_error_type_and_normalizer():
    import acs_agent

    assert acs_agent.InterfaceManifestError is InterfaceManifestError
    assert acs_agent.InterfaceCapabilityManifest is InterfaceCapabilityManifest
    assert acs_agent.normalize_interface_manifest is normalize_interface_manifest
    assert "INTERFACE_CAPABILITY_MANIFEST_SCHEMA" not in acs_agent.__all__


def test_module_has_static_offline_only_import_and_api_surface():
    import acs_agent.interface_manifest as module

    source = inspect.getsource(module)
    tree = ast.parse(source)
    imported_roots = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    imported_roots.update(
        node.module.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    )
    prohibited_imports = {
        "subprocess", "socket", "ctypes", "serial", "can", "requests", "httpx",
        "urllib", "winreg", "wmi",
    }
    assert imported_roots.isdisjoint(prohibited_imports)

    prohibited_api = {"probe", "open", "connect", "transceive", "send", "write", "flash", "clear"}
    public_callables = {
        name
        for name, value in vars(module).items()
        if not name.startswith("_") and callable(value)
    }
    assert public_callables.isdisjoint(prohibited_api)
    assert Path(module.__file__).name == "interface_manifest.py"
