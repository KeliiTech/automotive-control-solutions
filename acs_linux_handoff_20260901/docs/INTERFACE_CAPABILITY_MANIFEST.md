# Offline interface capability manifest

Schema: `acs.interface-capability-manifest.v1`

`normalize_interface_manifest()` validates descriptive metadata that a caller has already supplied as an in-memory mapping. It performs no filesystem discovery, driver lookup, device probing, network access, timing, process launch, DLL loading, COM/J2534/CAN access, vehicle communication, or command execution.

## Safety meaning

Every normalized result contains:

- `offline_only: true`
- `actionable: false`
- `vehicle_association: null`

A manifest records claims and labels only. It is not proof that an interface is present, connected, licensed, supported by an OEM application, able to open a diagnostic channel, able to communicate with an ECU, or authorized to act on a vehicle. Declared capabilities remain unverified metadata unless separate evidence establishes them.

The validator fails closed when provenance, confidence, or limitations are missing; when executable/callable values appear; or when a field requests an action such as a command, endpoint, driver/DLL invocation, open, connect, transceive, send, write, flash, or clear operation. Unknown descriptive labels are preserved without converting them into support claims.

## Required input

The caller supplies a mapping with these fields:

- `interface_id`: non-empty descriptive identifier
- `display_name`: non-empty display label
- `transport_labels`: non-empty list of declared transport labels
- `physical_protocol_labels`: non-empty list of declared physical/protocol labels
- `declared_capability_labels`: non-empty list of capability claims
- `limitations`: non-empty list of explicit limitations
- `provenance`: non-empty descriptive mapping identifying the evidence/source
- `confidence`: numeric confidence from 0 through 1

Additional JSON-compatible descriptive fields are allowed and copied. Input is not mutated. Text is trimmed, duplicate list labels are removed while preserving their first-seen order, and output is deterministic for the same input.

## Offline example

```python
from acs_agent import normalize_interface_manifest

manifest = normalize_interface_manifest(
    {
        "interface_id": "inventory-device-1",
        "display_name": "Example declared interface",
        "transport_labels": ["USB"],
        "physical_protocol_labels": ["CAN"],
        "declared_capability_labels": ["J2534 declared"],
        "limitations": ["Vendor claim only; not live verified"],
        "provenance": {
            "source_kind": "owner-supplied inventory",
            "source_reference": "offline record",
        },
        "confidence": 0.5,
    }
)
```

This example normalizes only the literal mapping. It does not inspect or contact hardware and must not be used as permission or readiness evidence for live diagnostics or programming.
