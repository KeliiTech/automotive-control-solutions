# ACS Protocol Sandbox

## Mission

The sandbox is where ACS learns how automotive communication layers fit together without treating a customer vehicle as an experiment.

The working model is:

```text
OEM/scan application
        ↓
OEM VCI middleware or SAE J2534 API
        ↓
Provider DLL / driver / service
        ↓
USB, Ethernet, Wi-Fi, or serial transport to VCI
        ↓
Vehicle DLC and physical bus
        ↓
CAN / CAN FD / legacy transport
        ↓
ISO-TP / DoIP / J1939 transport
        ↓
UDS / OBD-II / OEM diagnostic services
        ↓
ECM / PCM / TCM / BCM / ABS / IPC / other ECUs
```

## Terminology boundary

- **ECU:** generic electronic control unit.
- **ECM:** engine control module.
- **PCM:** powertrain control module; may combine engine and transmission roles.
- **TCM:** transmission control module.
- **BCM:** body control module.
- **VCI:** vehicle communication interface between the computer and vehicle.
- **VCM:** context-dependent; may mean a Ford VCM interface or a vehicle control module. ACS must always record which meaning applies.
- **IDS/FJDS/FDRS/MDARS/GDS2/etc.:** PC applications above the interface/driver layer.
- **J2534:** standardized PC API for pass-through interfaces; not a vehicle protocol by itself.

## Sandbox layers

### Layer 0 — Host heartbeat (implemented)

Read-only detection of USB/PnP devices, COM-port names, diagnostic process lifecycle, J2534 registrations, and TCP endpoint metadata.

### Layer 1 — Post-session evidence intake

Copy and normalize user-authorized OEM and tool logs **after** a session. Redact credentials, subscription artifacts, and customer identifiers where they are not required.

### Layer 2 — Offline protocol decoder

Normalize authorized captures into a canonical frame record:

- timestamp;
- direction when proven;
- bus/channel;
- arbitration or addressing identifier;
- payload bytes;
- source format and hash;
- confidence and interpretation.

Decode framing before meaning: CAN → ISO-TP → UDS/OBD-II/J1939 → OEM-specific interpretation.

### Layer 3 — Passive bus lab

Use a separate interface in verified listen-only mode on owned/authorized hardware. No transmit capability should be exposed during baseline capture. Do not place an unverified passive observer on a module-programming session.

### Layer 4 — Deterministic simulator

Replay synthetic or sanitized authorized traces against ACS decoders, not against a vehicle. Simulate ECU responses, timing, multi-frame ISO-TP, negative responses, session state, and faults.

### Layer 5 — ACS scan-tool prototype

Build a vendor-neutral read-only client first: adapter discovery, voltage/version checks, VIN/module identification, DTC read, calibration-ID read, logging, and evidence export. Add active routines or programming only behind separate explicit safety gates.

## Non-goals

The sandbox will not bypass immobilizer/security access, clone proprietary credentials, intercept license tokens, defeat emissions/safety controls, or silently modify customer modules.
