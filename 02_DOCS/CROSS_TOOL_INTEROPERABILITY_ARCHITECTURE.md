# ACS Cross-Tool Interoperability Architecture

## Purpose

ACS must understand both sides of an automotive diagnostic exchange:

1. the host-facing language exposed by an interface or vendor API; and
2. the vehicle-facing electrical, transport, diagnostic, and OEM protocol stack.

The intended result is not a claim that every device can perform every operation. It is a normalized ACS layer that can use any **physically capable, legitimately accessible, and independently verified** interface for a supported operation.

## Layer model

```text
ACS case / requested diagnostic operation
        |
        v
Normalized diagnostic service
(read DTCs, read PID/DID, identify module, observe data)
        |
        v
OEM/vehicle profile
(module addresses, gateways, buses, DIDs, sessions, limitations)
        |
        v
Protocol codec
(J1979, UDS, KWP2000, J1939, J1708/J1587, OEM services)
        |
        v
Transport/framing
(ISO-TP, J1939 TP, raw CAN, K-line framing, DoIP)
        |
        v
ACS hardware-adapter contract
(ELM/BLE, J2534, D-PDU/MVCI, RP1210, SocketCAN, documented vendor API)
        |
        v
Physical interface and vehicle network
(CAN, CAN FD, K-line, J1850, Ethernet/DoIP, J1708, FlexRay where supported)
```

## Normalized adapter contract

Every ACS hardware plugin should expose bounded operations such as:

- enumerate and identify the interface;
- report capabilities without promoting claims to proof;
- read supply/DLC voltage when supported;
- open and close a supported transport;
- configure receive filters;
- transmit only an explicitly authorized diagnostic request;
- receive timestamped frames;
- report errors and timing information;
- terminate cleanly and release the interface.

The browser, model, or case record must never supply arbitrary DLL paths, executable paths, raw commands, or unreviewed transmit payloads.

## Separation of reusable knowledge

### Reusable across tools

- CAN identifier and payload representation
- ISO-TP segmentation/reassembly
- Standard OBD-II/J1979 services and PIDs
- UDS service framing and negative-response handling
- KWP2000 framing where the physical interface supports it
- J1939 PGNs, SPNs, DM messages, addressing, and transport protocol
- DTC normalization
- timestamps, provenance, evidence storage, and reporting
- vehicle/module profiles derived from lawful, reviewed sources

### Adapter-specific

- BLE/serial framing and ELM-style AT commands
- J2534 DLL loading and PassThru API calls
- D-PDU/MVCI module discovery and API calls
- RP1210 DLL/API calls
- HP Tuners proprietary host communication
- interface firmware behavior, pin routing, filters, timing, and device limits

### Vehicle/OEM-specific

- module addressing and gateway routing
- proprietary DIDs/PIDs and data scaling
- security access and authenticated diagnostics
- topology and variant coding
- service procedures, calibrations, and programming sequences

## Why similar protocols do not make every tool interchangeable

An interface can only be adapted when all required layers exist:

- correct physical transceiver and OBD connector pin routing;
- support for the required bus speed and framing;
- a documented or otherwise lawfully usable host API;
- functioning driver and architecture compatibility;
- permission/authorization to use the device and OEM service;
- sufficient buffering, filtering, timing, and voltage behavior;
- vehicle gateway and security requirements satisfied;
- a verified recovery path for any consequential operation.

Examples:

- A BLE OBD dongle may speak standard engine OBD-II while lacking raw addressing or enhanced-module access.
- A Ford-oriented J2534 device may contain general CAN hardware while its firmware, driver, pin routing, or authorization limits it to Ford workflows.
- An MPVI3 may support several physical protocols but expose them through HP Tuners' proprietary software rather than a general ACS API.
- A CAN-only interface cannot become a K-line, DoIP, FlexRay, or J1708 interface through software alone.

## Owned-interface targets

1. **Veepeak OBDCheck BLE+ adapter**
   - First target: read-only standard OBD-II through a documented compatible command path.
   - Do not claim enhanced OEM modules without evidence.

2. **HP Tuners MPVI3 adapter**
   - First target: reviewed import of VCM Scanner exports/logs.
   - Direct control requires an officially supported/documented API or another lawful stable integration path.
   - VCM Editor writes remain separately gated.

3. **VXDIAG VCX/Nano NX500 Pro adapter**
   - Owner-confirmed intended ecosystem: Ford/FORScan/FJDS.
   - First target: Windows registration/capability verification without opening a vehicle channel.
   - Do not claim Mercedes support based only on generic J2534/MVCI package markings.

## Development sequence

1. Define normalized read-only request/result schemas.
2. Build deterministic ISO-TP, J1979, UDS, KWP2000, and J1939 codecs using synthetic/offline fixtures.
3. Implement capability negotiation and fail-closed operation selection.
4. Implement one read-only adapter at a time using documented APIs.
5. Validate each adapter against an ECU simulator.
6. Validate receive-only behavior with a separately verified listen-only interface.
7. Conduct a bounded read-only vehicle session with exact vehicle/module authorization.
8. Preserve raw evidence, decoded output, errors, and teardown verification.
9. Consider bidirectional/service operations only as separate capabilities.
10. Keep coding, key/security, calibration, and programming behind independent approval and recovery gates.

## Prohibited shortcuts

ACS must not learn protocols by silently hooking scanner processes, stealing credentials, altering licensed software, bypassing security gateways, transmitting unknown payloads, or experimenting on a customer's vehicle. Payload learning uses official standards/documentation, lawful exports, released post-session logs, synthetic fixtures, simulators, or a separate verified listen-only capture interface.

## Success criterion

ACS succeeds when the same normalized, authorized read-only diagnostic operation can run through more than one compatible adapter and produce equivalent evidence, while clearly reporting every unsupported or unverified layer. It does not succeed by displaying a universal-support claim.
