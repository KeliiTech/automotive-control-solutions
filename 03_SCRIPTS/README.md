# ACS Legacy Offline Automation

This directory contains ACS-owned offline automation preserved from the earlier Windows research workspace.

## Published components

- `acs_orchestrator.ps1` — repository-relative entry point; defaults to dry-run.
- `automation_inventory.yaml` — historical implementation inventory.
- `dashboard/acs_project_summary.ps1` — privacy-safe aggregate dashboard.
- `modules/` — offline hashing, parsing, graph, correlation, and analysis helpers.
- `pipeline/acs_ingest_firmware.ps1` — read-only input analysis that writes new run reports under ignored runtime directories.
- `heartbeat/` — metadata-only host observer.
- `tests/` — heartbeat and publication-safety tests.

## Safety boundary

Publishing source does not publish or authorize its inputs. Firmware, calibration files, customer/vehicle identifiers, captures, Ghidra projects, generated decompilation, runtime graphs, and reports remain ignored. Some offline modules can extract identifiers from owner-authorized input files; their output must remain local and must be redacted before any separate publication.

The legacy knowledge graph and universal-baseline datasets are optional local dependencies and are intentionally not bundled because the current tree mixes generic reference data with firmware-derived, vehicle-specific, and runtime evidence. Modules must handle their absence as an unavailable-data condition rather than inventing results.

The pipeline reads an explicitly supplied local file and writes a new analysis-run directory. It does not transmit to a vehicle and does not modify the input file. Run mode still requires owner authorization for the specific input and purpose; dry-run is the default where supported.

The `ghidra/` subtree remains excluded because its scripts contain dump-specific addresses and derived identifiers. This is a provenance boundary, not a claim that generic reverse-engineering automation is inherently prohibited.

## Portability

Published entry points resolve the ACS root from their repository location. Host-specific drive paths, full VINs, device serials, and customer-specific defaults are prohibited by `tests/test_publication_safety.py`.
