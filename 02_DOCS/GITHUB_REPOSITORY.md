# ACS Private GitHub Repository Boundary

## Repository

- Intended remote: `KeliiTech/automotive-control-solutions`
- Visibility: private
- Owner/final authority: Justin
- Dell operator: Ronald Weasley
- GitHub publication route: authenticated Linux relay; no Linux credentials copied to the Dell

## Included in the first commit

- ACS orientation, architecture, goals, journey, and handoff documentation.
- The incoming ACS Python application package with provenance-preserving directory name.
- Unit tests for the ACS package.
- Safety and workflow documentation.
- Synthetic J1939 DM1 fixture.
- Dell read-only heartbeat implementation, documentation, and tests.
- Repository boundary, ignore rules, and proprietary notice.

## Explicitly excluded

- Firmware images and dumps.
- Ghidra projects, decompilation output, addresses, and generated reverse-engineering analysis.
- Vendor applications, installers, drivers, DLLs, executables, and licensed data.
- Raw vehicle captures, scanner logs, heartbeat/runtime evidence, databases, reports, and backups.
- VINs, customer/subscriber identifiers, calibration and license material.
- Tokens, credentials, cookies, keys, sessions, environments, and authentication material.
- Hermes runtime/orchestration state.

## Safety statement

Repository presence does not prove a scanner, adapter, vehicle, ECU, protocol session, read operation, or programming operation is available. Current ACS vehicle-protocol behavior in this commit is offline and non-actionable. Live or write-capable work remains separately gated.

## Validation before publication

- Incoming ACS package: `102 passed` on 2026-09-02.
- Dell heartbeat: `6 passed` on 2026-09-02.
- Exact staged index must be enumerated and scanned before commit.
- Remote privacy, default branch, exact commit, and file exclusions must be verified after push.

## Rollback

Before remote publication: remove `.git` to return the workspace to its prior non-repository state; project files remain preserved.

After remote publication: remove the private GitHub repository only with Justin's explicit approval. Local rollback remains removal of `.git`; excluded evidence is unaffected.
