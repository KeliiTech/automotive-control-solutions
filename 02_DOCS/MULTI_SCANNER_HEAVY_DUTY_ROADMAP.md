# ACS Multi-Scanner and Heavy-Duty Capability Roadmap

## Required scope

ACS is a vendor-neutral automotive foundation. It must coordinate multiple independent diagnostic applications and interfaces rather than masquerading as one universal scanner.

Named software/tool families include:

- HP Tuners VCM Scanner and VCM Editor
- FORScan for Ford/Mazda workflows
- Ford FJDS
- VersaTuner for Mazda workflows
- VXDIAG/ALLScanner and registered J2534 interfaces
- Future OEM and heavy-duty diagnostic applications

Named heavy-duty vehicle targets include:

- Freightliner Cascadia
- Volvo trucks

## Protocol and transport families

Capabilities must be recorded and verified independently for:

- OBD-II diagnostic services
- Classical CAN
- ISO-TP
- UDS
- J2534 pass-through
- RP1210A/B/C
- J1939
- J1708/J1587 where required by legacy vehicles
- OEM/vendor-specific services and data

A product name, DLL registration, or documentation reference is not proof of vehicle support.

## Current verified capability

- ACS parses complete offline J1939 DM1 and DM2 payloads.
- ACS preserves source, timestamp, raw payload, PGN, source address, SPN, FMI, occurrence count, and lamp evidence.
- ACS provides deterministic offline review, case persistence, summaries, HTML reports, and an offline GUI.
- Dell inspection found seven J2534 registrations.
- Dell inspection found no RP1210 registry.

This does not prove live Freightliner or Volvo communication.

## Missing live heavy-duty scanner layers

1. Verified heavy-duty interface and connector inventory, including exact model and 6-pin/9-pin/OBD-II cabling.
2. RP1210 adapter support or a separately proven J2534/raw-CAN adapter path.
3. Receive-only live J1939 transport with timestamped raw evidence.
4. J1939 address claim and network/module discovery.
5. J1939 Transport Protocol connection-management/data-transfer reassembly.
6. Request/response handling for explicitly approved read-only PGNs.
7. Component identification, VIN, software identification, and ECU inventory evidence.
8. Live parameter/SPN decoding using sourced definitions and explicit unknowns.
9. Diagnostic-message support beyond DM1 and DM2.
10. J1708/J1587 support for legacy vehicles where required.
11. Freightliner/Detroit-specific catalogs and proprietary-data boundaries.
12. Volvo-specific catalogs and proprietary-data boundaries.
13. Vehicle, connector, voltage, ignition, interface, and session preflight.
14. Read-only DTC and live-data verification before any service command.
15. Separate authorization, capability, and read-back gates for clears, tests, calibrations, coding, and programming.

## Required scanner record

Each scanner/application/interface record must preserve:

- canonical ID, vendor, product, version, and installation path;
- exact hardware model, PnP identity, driver, cable, and connector;
- transport/API boundary: vendor API, J2534, RP1210, serial, raw CAN, or file import;
- supported protocol claims and evidence;
- supported vehicle families, years, engines, and ECUs;
- operation classes: inventory, launch, evidence import, read-only scan, live data, bidirectional controls, coding, and programming;
- verification state: declared, installed, registered, device present, offline verified, simulator verified, and vehicle verified;
- licensing and redistribution restrictions;
- required approval gate and rollback/read-back procedure.

## GUI contract

The Dell Foundation Console must keep four dimensions independent:

- **Software:** ACS, HP Tuners, FORScan, FJDS, VersaTuner, OEM tools, and future tools.
- **Interface:** J2534, RP1210, vendor drivers, physical device, connector, and powered state.
- **Vehicle:** make, family, year, engine, modules, network, and session evidence.
- **Capability:** installed, registered, connected, read-only verified, service-capable, programming-capable, and read-back verified.

No single “scanner connected” badge may collapse these dimensions.

## Safety boundary

Current development remains offline and non-actionable until an exact interface path is verified. Live vehicle access, transmission, clears, tests, coding, key/PATS work, calibration writes, and programming require separate authorization and bounded verification/rollback plans.
