# ACS - Automotive Control Solutions

Private repository: `KeliiTech/automotive-control-solutions`

ACS is an evidence-first, vendor-neutral automotive diagnostic and research foundation. It coordinates distinct software, interface, protocol, and vehicle adapters rather than treating one application or device as a universal scanner.

Required tool and vehicle scope includes HP Tuners, FORScan/Ford tooling, Mazda tuning, J2534 interfaces, future RP1210 interfaces, generic OBD-II workflows, Freightliner Cascadia, Volvo trucks, and other explicitly inventoried scanners. Each capability remains `unknown` until supported by identified hardware/software, source evidence, tests, and the required safety authorization.

The current implemented scanner behavior is predominantly offline and non-actionable. See `02_DOCS/MULTI_SCANNER_HEAVY_DUTY_ROADMAP.md` for the verified baseline and missing live-transport layers.

Firmware, processor documentation, service information, and verified evidence are the sources of truth. Commercial tools such as HP Tuners, EFILive, WinOLS, Ghidra, Techstream, IDS/FDRS, and GM MDI are reference/tool layers only.

## Rules

- Every finding should preserve claim, evidence, source, reasoning, and confidence.
- Confidence labels: `CONFIRMED`, `LIKELY`, `POSSIBLE`, `UNKNOWN`.
- Never invent maps, offsets, names, checksums, processor behavior, vehicle fitment, or tool capability.
- Forums and community references are leads or supplements, not primary evidence.
- Originals are read-only. Work from preserved copies. Hash everything.
- No firmware modification, flashing, patching, map naming, or security/emissions bypass work unless explicitly approved and lawful.

## Start Here

- System architecture: `ACS_SYSTEM_ARCHITECTURE_v1.md`
- Cross-tool interoperability: `02_DOCS/CROSS_TOOL_INTEROPERABILITY_ARCHITECTURE.md`
- Multi-scanner and heavy-duty roadmap: `02_DOCS/MULTI_SCANNER_HEAVY_DUTY_ROADMAP.md`
- ETAS INCA boundary: `02_DOCS/ETAS_INCA_INTEGRATION_BOUNDARY.md`
- Published automation boundary: `03_SCRIPTS/README.md`
- Current redacted interface inventory: `00_INVENTORY/ACS_INTERFACE_INVENTORY_2026-09-02.md`
- GitHub publication boundary: `02_DOCS/GITHUB_REPOSITORY.md`

The following reports and evidence paths are historical local references and remain excluded from GitHub:

- Foundation report: `06_REPORTS/ACS_FOUNDATION_REPORT.md`
- Phase 4 source recovery: `06_REPORTS/ACS_PHASE4_SOURCE_RECOVERY_AND_RESEARCH_REPORT.md`
- Phase 5 firmware preservation and processor verification: `06_REPORTS/ACS_PHASE5_FIRMWARE_PRESERVATION_AND_PROCESSOR_VERIFICATION.md`
- Phase 6 real knowledge index report: `06_REPORTS/ACS_PHASE6_REAL_KNOWLEDGE_INDEX_REPORT.md`
- Phase 11 universal baseline report: `06_REPORTS/ACS_PHASE11_UNIVERSAL_BASELINE_REPORT.md`
- Calibration library report: `06_REPORTS/ACS_CALIBRATION_LIBRARY_AND_STATIC_DEVICE_EVIDENCE_REPORT.md`
- Change log: `06_REPORTS/ACS_CHANGE_LOG.md`
- Raw inventory: `00_INVENTORY/INVENTORY_2026-06-10.md`

## Project Status (Milestones 1-18)

### Completed Milestones

| Milestone | Topic | Date | Status |
|-----------|-------|------|--------|
| 1 | Foundation & Inventory | 2026-06-10 | Complete |
| 2 | GM Segment Directory First Pass | 2026-06-10 | Complete |
| 3 | VIN Ident + Function Area Hypothesis | 2026-06-10 | Complete |
| 4 | IVT/Interrupt Vector Table Mapping | 2026-06-11 | Complete |
| 5 | Runtime Flow Reconstruction | 2026-06-14 | Complete |
| 6 | Cooperative Scheduler Decode | 2026-06-14 | Complete |
| 7 | Interrupt & Timer Tracing | 2026-06-14 | Complete |
| Platform | Pipeline & Library Expansion | 2026-06-14 | Complete |
| 8 | Calibration Library + Device Evidence | 2026-06-14 | Complete |
| 9 | Controller Identification & Runtime Classification | 2026-06-14 | Complete |
| 10 | Controller Resolution & Diagnostic Semantics | 2026-06-14 | Complete |
| 11 | Controller Model Identification & Live Evidence Readiness | 2026-06-14 | Complete |
| 12 | Contradiction Resolution & Evidence Acquisition Framework | 2026-06-14 | Complete |
| 13 | Evidence Acquisition Execution Framework | 2026-06-14 | Complete |
| 14 | Orchestrator Implementation & Automation Integration | 2026-06-14 | Complete |
| 15 | Diagnostic Protocol Classification | 2026-06-14 | Complete |
| 16 | CAN-Diagnostic Bridge Analysis | 2026-06-15 | Complete |
| 17 | Shared RAM Buffer & Diagnostic Bridge Resolution | 2026-06-19 | Complete |
| 18 | CAN Receive to Diagnostic Request Path Resolution | 2026-06-20 | Complete |
 
### Current Firmware Baseline

ACS has a preserved raw GM/Continental firmware image:

- Firmware record: `fw:stock_dump_55543455`
- Preserved original: `01_ASSETS/firmware_raw/originals/Stock_Dump_55543455_ORIGINAL.bin`
- Preserved working copy: `01_ASSETS/firmware_raw/working/Stock_Dump_55543455_WORKING_READONLY.bin`
- Architecture: Power Architecture e200 VLE family, big-endian, `CONFIRMED`
- Exact processor: NXP MPC5674F, **`CONFIRMED`** (upgraded via SIU2_MIDR Ghidra evidence)
- Exact controller model: `UNKNOWN`

### Key Achievement: MPC5674F CONFIRMED

The processor was upgraded from LIKELY-STRONG to CONFIRMED on 2026-06-14 via Ghidra medium-scope analysis. Boot function `FUN_00009920` at `0x9920` actively reads **SIU2_MIDR** at address `0xC3F90004` and extracts PART_NUM and MAJOR/MINOR_MASK fields. This address is exclusive to MPC5674F (SIU2 peripheral). No other MPC56xx family member has a readable register at `0xC3F90004`. See `04_ANALYSIS/ghidra_output/siu_midr_device_evidence.md` for full detail.

### Vehicle Entities

| Vehicle | VIN | Confidence | Entity File |
|---------|-----|-----------|-------------|
| Chevrolet Colorado (2016, 2.8L Duramax LWN diesel) | [REDACTED-VIN] | CONFIRMED | `vehicle_library/vehicle_gm_chevrolet_colorado_2016.yaml` |
| Ford F-250 (LS 4.8L V8 gasoline swap) | UNKNOWN | LIKELY | `vehicle_library/vehicle_ford_f250_ls_swap.yaml` |

### Calibration Library (NEW — populated 2026-06-14)

| Entity | ID | Addresses | Confidence |
|--------|-----|-----------|-----------|
| Calibration set | `calset:stock_55543455` | 853 (0x0404C4-0x15E17C) | CONFIRMED |
| Cluster 1 — Dense calibration | `calreg:winols_cluster_1` | 465 | CONFIRMED |
| Cluster 2 — Mixed cal + tables | `calreg:winols_cluster_2` | 193 | LIKELY |
| Cluster 3 — Sparse flags | `calreg:winols_cluster_3` | 16 | LIKELY |
| Cluster 4 — DPF/SCR emissions | `calreg:winols_cluster_4` | 179 | CONFIRMED |

Source: WinOLS CSV `WinOLS (Chevrolet Colorado (Original) - 55493455).csv` with Continental Ke/Kt/Ka naming convention. Diesel DPF/SCR/DEF aftertreatment calibration confirmed.

### Knowledge Graph

- 150+ unique canonical IDs (0 duplicates)
- 97 edges across 3 edge files (all endpoints valid — 100% clean)
- 108 evidence entries (evidence_ledger.yaml) — including 5 M16 + 5 M17 + 6 M18 bridge/CAN-Rx entries
- Evidence intake framework: 7 standardized packages with 10-stage pipeline
- Evidence linking model: auto-attach to 6 entity types via 8 edge types
- 20 cornerstone evidence entries identified with full provenance tracking
- 5 calibration entities integrated with firmware→calibration→region edges
- Runtime classification: four-layer dispatch (0x3Cxxxx scheduling → 0x35xxxx dispatchers → 0x31xxxx diagnostic supervisor → 0x1E4xxx diagnostic dispatchers → 0x00E0xx handlers), 22 dispatchers classified + 7 diagnostic dispatchers with callers identified (M16)
- Diagnostic: 7 dispatch tables (6 original + 1 discovered M16), 25 dispatched functions, 1 genuine SID (0x34 RequestDownload at 0x00D9D2); 0x31xxxx diagnostic supervisor layer discovered (M16). ISO-TP NOT FOUND. 0x7F NOT FOUND.
- CAN-Diagnostic bridge: HYBRID model (M17) -- response path is call-mediated (28 direct calls from 0x31xxxx supervisor to 0x1Axxxx CAN domain), request path unresolved. Zero direct RAM overlap across CAN/supervisor/diagnostic domains (M17). Diagnostic response buffer at 0x400000D4-DB identified (M17). 139 supervisor functions (130 discovered M17). FUN_d9b0 = UDS service dispatcher (M17). 0x3C region is scheduling layer, not bridge (M16). All 6 dispatcher callers found in 0x31xxxx (M16).
- CAN: 50 CAN functions, FlexCAN A/B, MAC accelerator filter (10 entries); FUN_0019bf40 reclassified as universal register-bank primitive (23+ banks, 56 callers).
- Graph hardening: M11 resolved 4 of 18 M10 warnings. Registry: 81 IDs. Entities.jsonl: 83 entries. Graph integrity across 7 consecutive milestones with 0 critical issues (M10→M15→M16).

## Knowledge Libraries

| Library | Files | Index |
|---------|-------|-------|
| `processor_library/` | 15 YAML + 1 index | processor_index.csv, README.md |
| `controller_library/` | 15 YAML + 1 index | controller_index.csv, README.md |
| `protocol_library/` | 1 index | protocol_index.csv, README.md |
| `tool_library/` | 1 index | tool_index.csv, README.md |
| `firmware_library/` | YAML + primer + Ghidra validation + templates | README.md |
| `hardware_library/` | 2 YAML | README.md |
| `vehicle_library/` | 3 YAML | README.md |
| `architecture_library/` | 1 architecture index + README | README.md |
| `calibration_library/` | **5 YAML** + 1 index + README | **calibration_index.csv** (populated) |
| `tuning_library/` | Empty | README.md |
| `validation_library/` | Empty | README.md |
| `research_library/` | 11 YAML + 7 CSVs (universal_baseline) | ACS_EXTERNAL_RESEARCH_SOURCES.md |

## Orchestration & Automation

See `03_SCRIPTS/automation_inventory.yaml` for full inventory (27 scripts) and status tracking. See `05_KNOWLEDGE_BASE/research_library/execution_profiles.yaml` for profile definitions.

### Orchestrator

`acs_orchestrator.ps1` is the unified entry point for all ACS automation.

**Modes:** `run`, `dry-run`, `status`, `validate`, `resume`

**Profiles:**
- `firmware_analysis` — 7 stages (verify, extract, parse, compare, correlate, pipeline, validate)
- `graph_maintenance` — 5 stages (validate, dashboard, evidence review, registry check, run history)
- `evidence_intake` — 3 stages (WinOLS CSV, hardware probe, graph validate)
- `diagnostic_prep` — 4 stages (hardware probe, playbook check, template check, VCM Suite check)

**Usage:**
```powershell
.\acs_orchestrator.ps1 -Mode validate                          # 26 checks
.\acs_orchestrator.ps1 -Mode dry-run -Profile graph_maintenance # Safe preview
.\acs_orchestrator.ps1 -Mode run -Profile firmware_analysis     # Full analysis
.\acs_orchestrator.ps1 -Mode status                             # Show status
.\acs_orchestrator.ps1 -Mode resume -Stage 03                   # Resume from stage
```

### Script Inventory

| Script | Location | Purpose | Status |
|--------|----------|---------|--------|
| `acs_orchestrator.ps1` | `03_SCRIPTS/` | Master orchestration (5 modes, 4 profiles) | WORKING |
| `acs_ingest_firmware.ps1` | `03_SCRIPTS/pipeline/` | 6-stage ingestion pipeline | WORKING |
| `acs_graph_validate.ps1` | `03_SCRIPTS/modules/` | Graph integrity validator | WORKING |
| `acs_firmware_verify.ps1` | `03_SCRIPTS/modules/` | Firmware hash/coherency verification | WORKING |
| `acs_identifier_extract.ps1` | `03_SCRIPTS/modules/` | String/identifier extraction | WORKING |
| `acs_graph_updater.py` | `03_SCRIPTS/modules/` | JSONL-to-YAML graph ingest | WORKING |
| `acs_project_summary.ps1` | `03_SCRIPTS/dashboard/` | Live project dashboard (v2.2) | WORKING |
| `phase7_generate.ps1` | `05_KNOWLEDGE_BASE/_graph/` | Graph generation (all entity types + edges) | WORKING |
| `acs_siu_midr_probe.py` | `03_SCRIPTS/ghidra/` | SIU_MIDR / MPC5674F register search script | WORKING |

## Validation Commands

```powershell
# Full project validation (26 checks)
.\acs_orchestrator.ps1 -Mode validate

# View orchestrator status
.\acs_orchestrator.ps1 -Mode status

# Dry-run graph maintenance (safe preview)
.\acs_orchestrator.ps1 -Mode dry-run -Profile graph_maintenance

# Run full firmware analysis
.\acs_orchestrator.ps1 -Mode run -Profile firmware_analysis

# Check knowledge counts
Import-Csv .\05_KNOWLEDGE_BASE\processor_library\processor_index.csv | Measure-Object  # 15
Import-Csv .\05_KNOWLEDGE_BASE\controller_library\controller_index.csv | Measure-Object  # 9
Import-Csv .\05_KNOWLEDGE_BASE\protocol_library\protocol_index.csv | Measure-Object  # 11
Import-Csv .\05_KNOWLEDGE_BASE\tool_library\tool_index.csv | Measure-Object  # 10
Import-Csv .\05_KNOWLEDGE_BASE\calibration_library\calibration_index.csv | Measure-Object  # 5

# Standalone graph integrity check
.\03_SCRIPTS\modules\acs_graph_validate.ps1

# Standalone dashboard
.\03_SCRIPTS\dashboard\acs_project_summary.ps1
```

## Known Blockers

1. Exact GM controller model remains `UNKNOWN` (6 candidate PNs ranked with weighted model, 23-field resolution matrix produced. All resolution attempts exhausted without TDS lookup or physical inspection. CONTRADICTORY vehicle identification: VIN decodes to 2500HD L5P, WinOLS says Colorado.)
2. Checksum algorithm 0/640 hypotheses matched.
3. Segment boundaries remain `UNKNOWN`.
4. ~~Processor is LIKELY-STRONG~~ → **RESOLVED: MPC5674F CONFIRMED via SIU2_MIDR**
5. ~~Master scheduler not CONFIRMED~~ → **PARTIALLY RESOLVED: cooperative scheduler with INTC priority gates classified at LIKELY. Master scheduler entity not isolated.**
6. ~~0x3Cxxxx control region callsite unresolved~~ → **RESOLVED: 296 functions, 10 dispatcher call sites, FUN_003c105c→FUN_0035f734 main path traced.**
7. Colorado (diesel) vs F-250 (gasoline LS swap) relationship `UNKNOWN`.
8. No CAN bus trace or UDS session log available — 0 of 6 diagnostic readiness workflows are fully READY.
9. UDS negative response (0x7F) generation NOT FOUND in analyzed handler cluster (0x00E0E4-0x00E200) — must exist in unanalyzed code regions or CAN Tx path.
10. ISO-TP segmentation not found.
11. CAN baud rate and specific message IDs unknown.
12. 13 of 14 Milestone 9 SID matches are VLE instruction encoding false positives — systemic risk for future SID searches.
13. 17 of 56 FUN_0019bf40 callers remain unresolved (cannot be classified).
14. 291 of 318 classified dispatcher functions are UNKNOWN domain.
15. Duplicate vehicle concept (`veh:vin_[REDACTED-VIN]` vs `veh:gm_chevrolet_colorado_2016`) unresolved — both IDs maintained in registry, consolidation deferred.
16. ~~Graph quality: 18 warnings~~ → **PARTIALLY RESOLVED: 4 of 18 warnings fixed. 13 remain (universal-baseline entity YAML gaps — acceptable).**
17. Diagnostic evidence collection NOT POSSIBLE without VCM Suite Pro Feature authorization — 4 of 6 readiness workflows BLOCKED.
18. Controller model 23-field matrix: 17 RESOLVED, 3 PARTIAL, 2 UNKNOWN, 1 CONTRADICTORY — vehicle model field remains contradictory.
19. Vehicle identity UNRESOLVED — all 3 decision tree branches assigned UNKNOWN likelihood. NHTSA VIN decode recommended as highest-value immediate action.
20. 23 documented contradictions across ACS knowledge base — 5 HIGH impact, 8 MEDIUM, 10 LOW. Top 3: vehicle identity (C01), 6 PNs blocking model (C05), VLE false-positive SIDs (C13).
21. ~~Evidence quality not classified~~ → **RESOLVED: evidence provenance audit completed — 73 entries classified across 5 provenance classes with quality scores, dependency chains, and 6 high-risk entries flagged.**
22. All evidence entries (pre-M13) lack `proj:` project context fields — cannot auto-filter by project.
23. 41 dangling edges in graph validation remain (pre-existing M1-M9 artifacts).

## Recommended Next Milestones

### Milestone 16: CAN–Diagnostic Bridge Analysis
1. Trace FUN_0035ecd4 (TG_DIAG) callees to confirm path to diagnostic dispatchers.
2. Decompile 10-20 functions from the 0x3C control region — search for CAN ID dispatch and SID extraction.
3. Fully decompile FUN_0000e164 (complex handler, 122 bytes) — trace all conditional branches for NRC logic.
4. Fully decompile FUN_00003b0c — multi-byte copy loop may be ISO-TP assembly.
5. Fully decompile FUN_001a01d0 — examine Tx message construction for response formatting.

### Milestone 17: Live Evidence Acquisition
5. Execute NHTSA VIN decode (free, 5 min, highest-value per-effort).
6. Obtain VCM Suite Pro Feature authorization.
7. Connect MPVI3 to compatible GM vehicle.
8. Execute VIN read template (tpl:vin_read — UDS $22 F190).
9. Execute ECU identification template (tpl:ecu_identification — UDS $22 F18C/F18D/F18E).
10. Execute supported services probe (tpl:supported_services — 14 SID probes).
11. Execute capability discovery (tpl:capability_discovery — session transitions, security access).
12. Cross-reference live evidence against firmware analysis through evidence linking model.
13. Resolve vehicle identity conflict (C01) with live VIN + controller ID.

### Graph Remediation (cross-cutting)
14. Create YAML files for 20 registry IDs currently without them.
15. Retroactively tag all 80+ evidence entries with proj: fields.
16. Consolidate duplicate vehicle entities when schema supports aliases.
17. Create engine_library/ and project_library/ directories.

### Platform Expansion
18. Install HP Tuners VCM Suite (installer already owned).
19. Install Ghidra (free).
20. Read GM gasoline ECU via owned HP Tuners as cross-architecture comparison.
