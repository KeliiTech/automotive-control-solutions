# ACS Private GitHub Repository Boundary

## Repository

- Intended remote: `KeliiTech/automotive-control-solutions`
- Visibility: private
- Owner/final authority: repository owner
- Dell operator: authorized Dell maintainer
- GitHub publication route: authenticated Linux relay; no Linux credentials copied to the Dell

## Included in the private repository

- ACS orientation, architecture, goals, journey, and handoff documentation.
- The incoming ACS Python application package with provenance-preserving directory name.
- Unit tests for the ACS package.
- Safety and workflow documentation.
- Synthetic J1939 DM1 fixture.
- Dell read-only heartbeat implementation, documentation, and tests.
- Repository-relative legacy offline orchestration, reusable analysis modules, a privacy-safe dashboard, and publication-safety tests.
- Protocol sandbox architecture and heartbeat event schema.
- Machine-readable safety and protocol-documentation contracts.
- Four reviewed, owner-authored Ghidra validation utilities; all dump-specific scripts and generated output remain excluded.
- Official-source tool-boundary research, including ETAS INCA, without vendor software or protected datasets.
- Repository boundary, ignore rules, and proprietary notice.

## Explicitly excluded

- Firmware images and dumps.
- Ghidra projects, dump-specific automation, decompilation output, addresses, and generated reverse-engineering analysis.
- Evidence and host/device inventories, even when locally redacted.
- Vendor applications, installers, drivers, DLLs, executables, and licensed data.
- Raw vehicle captures, scanner logs, heartbeat/runtime evidence, databases, reports, and backups.
- VINs, customer/subscriber identifiers, calibration and license material.
- Tokens, credentials, cookies, keys, sessions, environments, and authentication material.
- Hermes runtime/orchestration state.

## Safety statement

Repository presence does not prove a scanner, adapter, vehicle, ECU, protocol session, read operation, or programming operation is available. Published legacy automation operates on explicitly supplied offline files or host metadata; it does not authorize live vehicle access. Live or write-capable work remains separately gated.

## Validation before publication

- Incoming ACS application suite: `102 passed` on 2026-09-13.
- Heartbeat and publication-safety suite: `14 passed` on 2026-09-13.
- Corrective-change Python source: 5 files parsed with zero syntax errors.
- Corrective-change PowerShell source: 4 files parsed with zero syntax errors.
- Dashboard, orchestrator dry-run, and pipeline missing-input safety gate exercised successfully.
- Exact staged index must be enumerated and scanned before commit.
- Remote privacy, default branch, exact commit, and file exclusions must be verified after push.

## Rollback

Before remote publication: remove `.git` to return the workspace to its prior non-repository state; project files remain preserved.

After remote publication: remove the private GitHub repository only with Justin's explicit approval. Local rollback remains removal of `.git`; excluded evidence is unaffected.
