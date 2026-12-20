# ACS Private GitHub Publication Report

Date: 2026-09-02
Owner/final authority: Justin
Dell operator: Ronald Weasley

## Published repository

- URL: https://github.com/KeliiTech/automotive-control-solutions
- Visibility: PRIVATE
- Default branch: `main`
- Commit: `668a613cef2d381da2ab4ee2f1f1c58d0a6ce7a4`
- Commits: 2
- Tracked files: 69
- Latest push: multi-scanner and heavy-duty roadmap plus corrected ACS repository scope
- GitHub tree nodes, including directories: 79

## Validation

- Incoming ACS package: `102 passed in 3.06s`
- Dell heartbeat: `6 passed in 5.52s`
- Staged files scanned: 68
- Staged bytes: 253,931
- Forbidden staged extensions: 0
- Forbidden staged paths: 0
- NUL/binary staged files: 0
- private-key/token/provider-secret patterns: 0
- VIN-like strings after redaction: 0
- GitHub forbidden path hits: 0
- GitHub forbidden extension hits: 0
- Dell, Linux import, and GitHub commit matched exactly.

## Redaction

A complete VIN found in the historical root README was replaced in both occurrences with `[REDACTED-VIN]` before commit. A credential-assignment heuristic in `laptop_gui.py` was reviewed and is a locally generated random report-handle token, not stored authentication material.

## Included

- Root orientation, goals, journey, architecture, and handoff documents.
- Private repository boundary and proprietary notice.
- Incoming ACS Python application package.
- ACS unit tests and synthetic DM1 fixture.
- Safety/workflow documentation.
- Dell read-only heartbeat implementation, documentation, and tests.
- Evidence-first finding template.

## Excluded

- Firmware images/dumps.
- Ghidra project databases and generated decompilation/analysis.
- Vendor binaries, software, drivers, and installers.
- Raw captures, scanner/heartbeat logs, runtime databases, reports, and backups.
- VINs, customer/subscriber identifiers, licenses, and calibrations.
- Credentials, keys, tokens, cookies, sessions, and environments.
- Hermes runtime state.

## Publication route

A complete Git bundle was created on Dell, SHA-256 verified after transfer, imported on the authenticated Linux node, and pushed with Linux's existing GitHub authentication. No Linux GitHub credential was copied to Dell.

## Rollback

- Local repository metadata can be removed by deleting `C:\Users\Admin\Projects\ACS\.git`; this does not remove project files.
- Remote repository deletion requires Justin's explicit approval and must be performed through the authorized GitHub account.
- Excluded preservation evidence remains local and unmodified.

## Publication update — 2026-09-13

- Prior remote `main`: `5f9fbec0ac844d88e760ae6b8224f8524acf4238`.
- Published commit: `d9a44383578d9725e1eddabd7ce241000cd6fd56`.
- Change: 30 files, 5,216 insertions, 13 deletions.
- Included curated repository-relative offline orchestration, reusable modules, a privacy-safe dashboard, pipeline source, sandbox schema/docs, redacted interface inventory, heartbeat updates, publication-safety tests, and the official-source ETAS INCA integration boundary.
- ETAS software, licenses, protected datasets, Ghidra dump-specific automation, generated decompilation, firmware, vehicle/VIN records, serial-bearing records, calibrations, captures, and runtime reports remained excluded.
- Validation: ACS application `102 passed`; heartbeat/publication suite `11 passed`; 7 Python legacy modules and 11 PowerShell scripts parsed with zero syntax errors.
- Staged scan: 30 files / 242,726 bytes; zero binary blobs, blocked extensions, VIN-shaped values, secret assignments, private keys, personal user paths, or long numeric identifiers.
- Transfer bundle: 170,544 bytes; SHA-256 `5f25af492d434ab654ae7e81ab813997dd4fc5cc4578d2f7d7df431945bab5ac`; local and Linux hashes matched.
- GitHub API verified: repository private, default branch `main`, exact commit match, 111 tracked blobs, required sample paths present, prohibited sample paths absent.
- Temporary Dell bundle, Linux clone, Linux bundle, and temporary askpass helper were removed after verification.
- Rollback: create a normal revert commit for `d9a44383578d9725e1eddabd7ce241000cd6fd56`, validate it, and push through the same authenticated Linux relay. Do not rewrite published history or delete the private repository without Justin's separate approval.

## Independent-audit correction — 2026-09-13

- Audit-triggered corrective commit: `2b52101b291789592f553279b2005f66dabd5c7f`.
- Heartbeat schema now uses neutral URN `urn:acs:schema:heartbeat-event:1` and requires redaction guidance for unrestricted metadata.
- Identifier extraction redacts VIN values by default; raw values require explicit `-PrivateOutput`.
- Descriptor parsing omits raw descriptor bytes by default; raw bytes require explicit `-PrivateOutput`.
- Pipeline output records the firmware basename rather than an absolute source path.
- Hardware probe keeps only a SHA-256 instance fingerprint and no longer advertises an unimplemented output-file option.
- Fixed exact-length 22-byte descriptor parsing; synthetic default/private-output behavior was executed successfully.
- Replaced the stale automation manifest with a truthful publication inventory.
- Removed the evidence inventory, decompilation-report generator, and unsafe canonical graph mutator from Git tracking while preserving all three locally.
- Added four independently approved owner-authored Ghidra validation utilities plus protocol and machine-readable safety contracts.
- Validation: `102 passed` application tests; `14 passed` heartbeat/publication tests; zero changed-source parse errors; 20 staged paths / 82,179 bytes with zero prohibited-content findings.
- Corrective bundle: 183,402 bytes; SHA-256 `90769f170555e8c44e4e7274a429747f2687d29609b58d664c296afbafee82fc`; complete history through `2b52101b291789592f553279b2005f66dabd5c7f` verified before transfer and again during metadata recovery.
