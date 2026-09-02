# ACS Linux-to-Dell continuation handoff

OWNER: Justin
PRIMARY MACHINE: Dell Windows laptop
DELL ACS BASELINE: C:\Users\Admin\Projects\ACS
INCOMING SNAPSHOT: C:\Users\Admin\Projects\ACS\acs_linux_handoff_20260901

## Verified incoming work
The incoming snapshot is the Linux ACS foundation copied without overwriting the Dell baseline. On Dell it contains the tested ACS package, including J1939 DM1/DM2 evidence parsing, provenance, protocol catalog, deterministic workflow, case persistence/review/summary, local-model boundary, CLI, HTML report, and the first laptop GUI at acs_agent/laptop_gui.py. Dell-side verification: 68 tests passed; compileall passed.

## Dell-only work to preserve
The Dell baseline contains the 430-file evidence/research workspace, GM/Continental firmware research and read-only copies, Windows scan-tool heartbeat MVP, PnP/USB/COM/J2534 metadata observation, and the phased CAN -> ISO-TP -> UDS plan. Do not overwrite it.

## Owner architecture
ACS must support multiple scan tools and protocols, not J1939-only: Bluetooth/BLE, Wi-Fi/TCP, USB/serial, J2534 where available, OBD-II, ISO 15765-4 CAN, ISO 9141/K-line, ISO 14230/KWP2000, SAE J1850, J1939, J1708/J1587, proprietary and unknown traffic. Keep transport, device adapter, protocol adapter, raw evidence, deterministic decoding, live readings, and AI explanation separate. Preserve captures/grabs, provenance, unknowns, gateway limits, observed/inferred/standardized meaning, and device capability limits.

## GUI direction
Keep it a basic explorer: Overview, Vehicles, Captures/Grabs, Live Readings, Diagnostic Cases, Modules/Networks, Knowledge/Unknowns, Reports, Settings/Capabilities. The current GUI is offline/read-only and must say so; future live readings must use tested adapters and never fake data.

## Required next action
Reconcile the two trees, then implement one smallest safe missing offline slice on the Dell primary environment, preferably an offline evidence-intake bridge from heartbeat/session artifacts into ACS canonical evidence, or a protocol/device adapter contract. Run real tests. Report exact changed paths/results and implemented/tested/not-live/not-deployed/not-vehicle-verified status. Do not add live vehicle writes, DTC clearing, calibration, programming, arbitrary network/filesystem access, or ECU control.
