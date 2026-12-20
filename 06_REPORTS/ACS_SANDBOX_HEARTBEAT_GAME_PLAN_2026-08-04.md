# ACS Sandbox and Heartbeat Game Plan

**Date:** 2026-08-04  
**Status:** Phase 0 implementation validated; later capture layers require controlled design and authorization.

## Direction

ACS should become a layered automotive communications laboratory and evidence system, not a monolithic replacement for every OEM application. It should understand and normalize the stack beneath IDS and other scan tools while keeping vendor adapters replaceable.

## Phase 0 — Preserve and define the vocabulary

Build the shared model linking application, VCI/J2534, transport, protocol, controller, diagnostic service, and evidence. Never use ECU, PCM, VCM, and VCI interchangeably.

**Acceptance:** every observation identifies the exact layer it proves and the layers it does not prove.

## Phase 1 — Host heartbeat

Detect scan-tool hardware and diagnostic software without opening, probing, redirecting, or hooking them. Produce append-only, redacted JSONL sessions.

**Implemented MVP:** `03_SCRIPTS/heartbeat/acs_heartbeat.py`.

**Acceptance:** unit tests pass; live snapshot completes; manifest states no payload capture/transmission; short watch session creates valid replayable logs.

## Phase 2 — Evidence intake adapters

Inventory locations and formats of IDS/FDRS/FJDS/FORScan/HP Tuners/VCX and other authorized logs. Copy logs after tools release them. Hash originals, redact secrets, retain source provenance, and normalize only the fields needed for protocol research.

**Acceptance:** an imported session can be traced back to an unchanged source file and no credential/token material enters ACS.

## Phase 3 — Canonical frame model and decoders

Build parsers in order:

1. raw CAN/CAN FD frame;
2. ISO-TP segmentation and reassembly;
3. OBD-II and UDS service/response framing;
4. J1939 addressing and transport where applicable;
5. OEM-specific interpretation as evidence-backed adapters.

**Acceptance:** fixture tests decode known requests, positive responses, negative responses, multi-frame traffic, timeouts, and malformed input entirely offline.

## Phase 4 — Passive hardware lab

Use a physically separate, verified listen-only interface on a bench harness or authorized vehicle. Avoid USB filter drivers, J2534 proxies, process hooks, and COM redirects during live OEM-tool work. Programming sessions remain outside experimental capture until timing and isolation are proven.

**Acceptance:** observer cannot transmit; disconnecting it does not affect OEM-tool communication; captured timing is correlated without altering the primary path.

## Phase 5 — ECU simulator

Implement deterministic simulated ECUs and a virtual bus. Start with VIN/DTC/calibration-ID reads, ISO-TP flow control, UDS session behavior, and negative responses. Use synthetic and sanitized captures.

**Acceptance:** ACS can reproduce protocol behavior without a vehicle or customer module.

## Phase 6 — Read-only ACS scan tool

Implement adapter discovery and a minimal read-only diagnostic client. Keep vendor drivers behind adapters. Every operation declares whether it is passive, read-only request/response, actuator control, configuration, security, or programming.

**Acceptance:** identify vehicle/modules and read DTCs/calibration IDs on a supported authorized target with complete evidence and no write-capable controls exposed.

## Phase 7 — Advanced workflows

Only after the earlier layers are proven: guided routines, configuration, PMI, firmware, and immobilizer/key operations. Each becomes a separate gated subsystem with stable power, backups, authorization, recovery, and audit requirements.

## Immediate next build

1. Install the heartbeat as an optional Windows scheduled task only after approval.
2. Add a post-session IDS/VCX log discovery adapter that copies—never tails, locks, or modifies—released files.
3. Define the canonical protocol-frame schema.
4. Build an offline CAN → ISO-TP → UDS decoder using fixtures and strict TDD.
5. Design a separate passive-listener hardware path before capturing live vehicle payloads.
