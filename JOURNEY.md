# ACS Journey

## Project identity

**ACS** stands for **Automotive Control Solutions**. It is an evidence-first automotive intelligence and research workspace for supervised ECU firmware research, calibration analysis, diagnostic interpretation, reverse-engineering support, and tool/vehicle/controller correlation.

ACS is not itself a flashing or tuning application. It preserves source artifacts, records provenance and confidence, analyzes firmware and calibration evidence, and helps determine which tools and workflows are appropriate before any vehicle write operation.

## Dell project beginning

- **Dell workspace created:** 2026-08-04
- **Source:** USB drive `D:\ACS`
- **Dell project location:** `C:\Users\Admin\Projects\ACS`
- **Transfer method:** preservation-first copy; the USB originals were not deleted or changed
- **Initial transfer:** 430 files, approximately 142 MiB copied with zero reported failures or mismatches
- **Hermes desktop Project:** `ACS — Automotive Control Solutions`

## What arrived

The imported project contains:

- inventories and source tracking;
- preserved original and read-only working firmware images;
- processor, controller, protocol, tool, vehicle, firmware, and calibration knowledge libraries;
- PowerShell and Python automation;
- Ghidra projects, exports, and decompilation output;
- an evidence ledger and typed knowledge graph;
- milestone, architecture, validation, and research reports.

## Established project path

The repository documents 18 completed technical milestones. Its strongest local research baseline is a preserved GM/Continental firmware image associated with stock-dump identifier `55543455`. The project reports the firmware as big-endian Power Architecture e200 VLE and identifies the processor as NXP MPC5674F with confirmed evidence in the latest README.

ACS has also built a broader vendor-neutral architecture intended to support additional vehicles, controllers, protocols, and tools through adapters rather than redesigning the core.

## Important unresolved questions

The imported evidence records several open or contradictory areas:

1. Exact GM controller model remains unknown.
2. Vehicle identity/context is contradictory in parts of the knowledge base.
3. Firmware segment boundaries and checksum algorithm remain unresolved.
4. Live CAN/UDS evidence is incomplete.
5. Some graph warnings and legacy dangling edges remain.
6. Older roadmap documents describe the orchestrator as missing, while the newer README says `acs_orchestrator.ps1` is working; this documentation drift must be verified against the copied files.
7. Future Ford/Mazda/GM diagnostic and programming work must remain separated from static ACS research until the hardware, software, subscription, vehicle, and recovery path are individually proven.

## Safety invariants

- Preserve original firmware and source artifacts unchanged.
- Work from copies and keep hashes/provenance.
- Never invent offsets, map names, checksums, controller identity, vehicle fitment, or tool capability.
- Separate read-only discovery from vehicle writes.
- Do not flash firmware, change module configuration, erase/program keys, bypass security, or alter emissions/safety systems without explicit lawful authorization and a verified recovery plan.
- Treat commercial tools as tool layers, not as the source of automotive truth.

## 2026-08-04 — Sandbox direction and heartbeat MVP

Justin established ACS's practical mission: understand how vehicle controllers, VCIs, OEM applications, J2534, and automotive protocols connect as one system, then use that understanding to create a better ACS scan tool.

The first host heartbeat was implemented and exercised. It records OS-maintained PnP/USB, COM-name, diagnostic-process, J2534-registration, and TCP-endpoint metadata. Six automated tests passed, including a live timing test and a safety test proving the generated observer script contains no COM/J2534 open calls, process-module enumeration, hooking, or write APIs. A short live session produced valid session-start, heartbeat, and session-stop records and replayed successfully.

A slow first implementation timed out because it queried five PnP properties separately for every device. The root cause was measured at approximately 37 seconds for 55 property calls. The collector was changed to a single CIM inventory query and to OS process-name enumeration without opening tool modules. The live collector then completed within the 20-second safety/performance gate.

The heartbeat is deliberately metadata-only. It does not yet capture CAN, ISO-TP, UDS, serial, USB, named-pipe, or J2534 payloads. Proxying and hooking were rejected for the live heartbeat because those methods can change timing or interfere with diagnostic/programming software. Actual protocol payload learning will use post-session released logs, offline fixtures/simulation, or a separate verified listen-only interface.

## Next chapter

Build the post-session evidence intake adapter and canonical frame schema, followed by offline CAN → ISO-TP → UDS decoding. Installing the heartbeat as an automatic Windows scheduled task remains a separate system change requiring confirmation.
