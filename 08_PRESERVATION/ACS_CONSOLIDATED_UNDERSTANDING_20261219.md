# ACS Consolidated Understanding — All Sources Combined
Date: 2026-12-19 HST · Sources: Dell (reviewed live this pass), Kelii, GitHub, prior inventory (`acs-project-understanding-20261219.md`), open-source research (`acs-open-source-research-20261219.md`)
Method note: Dell review was read-only — file listings, plain text reading, and SHA-256 hashes only; nothing on the Dell was changed, copied, or executed. Git log/status/remote were read at the start of the pass; after an execution-risk flag was raised on the repo content mid-pass, no further git commands and no repo scripts/tests were run — the rest of the review is plain file viewing. `JustinMobile_site` was not touched anywhere.

**ACS = Automotive Control Solutions.**

---

## 1. What ACS is, in one account

An evidence-first, vendor-neutral automotive diagnostic and firmware-understanding foundation — explicitly **not** a tuner or flasher as built. It coordinates distinct software, interface, protocol, and vehicle adapters rather than treating one application as a universal scanner. Its method, identical in every artifact on every machine: firmware, processor documentation, and service information are the sources of truth; every finding carries claim / evidence / source / reasoning / confidence (CONFIRMED / LIKELY / POSSIBLE / UNKNOWN); originals are read-only, work happens on copies, everything is hashed; maps, offsets, names, checksums, and fitment are never invented; no firmware modification, flashing, patching, or security/emissions bypass without explicit approval.

Architecture (ACS_SYSTEM_ARCHITECTURE_v1.md, 2026-06-10): a small canonical knowledge core — typed knowledge graph + SHA-256 content-addressed asset store + evidence ledger — with all vendor specifics pushed to pluggable adapters (ELM/BLE, J2534, D-PDU/MVCI, RP1210, vendor APIs, future native CAN). Build order in its own plan: evidence capture → protocol modeling → offline simulation → read-only diagnostics → (gated, much later) advanced workflows.

Scope inventoried: HP Tuners, FORScan/Ford (plus FJDS), Mazda (VersaTuner), J2534, RP1210 heavy-duty, generic OBD-II, Freightliner Cascadia, Volvo trucks; reference layers EFILive, WinOLS, Ghidra, Techstream, IDS/FDRS, GM MDI, ETAS INCA (with a written integration-boundary doc).

## 2. Full timeline

| Date | Event | Where it lives |
|---|---|---|
| 2026-06-10 | Foundation: architecture v1, inventories, foundation + Phase 1 reports | Dell `06_REPORTS/`, `00_INVENTORY/` |
| 2026-06-10 → 06-21 | Milestones 1–18 + Phases 4–11: GM/Continental firmware reverse engineering (detail §4) | Dell `04_ANALYSIS/`, `05_KNOWLEDGE_BASE/`, `06_REPORTS/` (108 files) |
| 2026-06-14 | Processor confirmed: NXP MPC5674F (SIU2_MIDR Ghidra evidence) | Dell reports + GitHub README |
| 2026-06-21 | Last deep-RE activity (CAN RX reports, M18 confidence update; Ghidra DB last written) | Dell |
| 2026-08-04 | Workspace imported from USB `D:\ACS` to Dell `C:\Users\Admin\Projects\ACS` — 430 files, 149,074,974 B, robocopy 0 failures; sandbox/heartbeat direction set; heartbeat MVP built + 6 tests passed | Dell import report |
| 2026-08-31 | `acs-local-diagnostic-agent` v0.1.0 package baseline dated | Kelii archive / Dell handoff folder |
| 2026-09-01 | Linux ACS snapshot handed to Dell (`acs_linux_handoff_20260901/`); 68 tests passed on Dell at handoff | Dell + GitHub |
| 2026-09-02 | Reconciliation of Dell baseline vs Linux package (two adjacent trees, not one checkout; package tests by then 88 passed); GitHub private repo created and published from Dell via a SHA-256-verified bundle relayed through the Linux node (Kelii) | Dell reconciliation + publication reports |
| 2026-09-02/03 | GitHub commits 1–3 (foundation, roadmap, interoperability architecture) | GitHub |
| 2026-09-07 | Extra heartbeat session on Dell (Mazda BL live read-only baseline); `ManagerCenter.log` + empty `Apps/Config/Download` folders appear (scan-tool host activity) | Dell `04_ANALYSIS/heartbeat_sessions/` |
| 2026-09-11/12 | ACS Firmware School built on Kelii (6-lesson course, AI tutor, vehicle system map) | Kelii only |
| 2026-09-13/14 | GitHub commits 4–5: curated offline automation + INCA boundary (Sep 13), independent-audit hardening (Sep 14, HEAD `2b52101b`); public console repo created (3 commits, Sep 14) | GitHub |
| 2026-09-14 → | **No activity in either GitHub repo, and no Dell ACS file modified after 2026-11-30 (`.git` housekeeping) / 2026-09-13 (content).** The project has been dormant since mid-September. | All |
| 2026-12-15 | ACS agent package archived on Kelii inside the agent-foundations archive | Kelii |
| 2026-12-17 | Backup mapping packet flags ACS as project #10; public console flagged for a visibility decision | Muse workspace |
| 2026-12-19 | First full inventory (Kelii + GitHub), open-source field research, and this Dell review + consolidation | Muse workspace |

## 3. What each source holds

### 3a. Dell — `C:\Users\Admin\Projects\ACS` (PRIMARY, reviewed 2026-12-19)
Route used: Muse VM → Kelii (Tailscale proxy port 3130) → `ssh dell` (Kelii's pinned alias: HostName 100.116.37.94, User Admin, key `kingpin_to_dell_ed25519`) → hostname `Dell`, user `dell\admin`. The Dell is the project's home machine and the only complete copy.

**Size today: 816 files / 150,434,014 bytes (~143.5 MiB) / 226 directories, including `.git` (198 files).** Content files excluding `.git`: 618. (The "430 files" figure in the record was the 2026-08-04 USB import count; the tree grew afterward — handoff package, heartbeat sessions, publication work.)

**Git state (read at start of this pass):** it IS the working repo for `KeliiTech/automotive-control-solutions` — origin `https://github.com/KeliiTech/automotive-control-solutions.git`, branch `main`, HEAD `2b52101` = GitHub HEAD, working tree clean (0 changes). So Dell and GitHub are **in sync for everything Git tracks**; everything else on the Dell is excluded by the repo's own `.gitignore` (see §5). Historical note: the 2026-09-02 reconciliation report records that no `.git` existed then — the repo was created on the Dell afterward for the publication, exactly as the publication report describes.

Per-area breakdown (files / bytes):

| Area | Files | Bytes | What it is |
|---|---|---|---|
| `01_ASSETS/` | 2 | 8,388,608 | The preserved firmware: `Stock_Dump_55543455_ORIGINAL.bin` + `..._WORKING_READONLY.bin`, 4,194,304 B each, **identical SHA-256 `41442C1E…F00E`** (original and working copy are byte-identical) |
| `04_ANALYSIS/` | 85 | 133,127,246 | Ghidra project `ACS_GM_VLE` (10 files, 110,068,880 B — two 55,033,856 B `.gbf` databases, SHA-256 `F7E8252B…7B1F` / `CF5E824E…C7EE`), `ghidra_output/` (44 files, 20,122,496 B — function exports, scheduler/CAN/shared-RAM analyses), `firmware_structure/` (16 files — strings inventory, checksum hypotheses CSV, function candidates), heartbeat sessions (3 sessions, 6 files), pipeline runs (7 files) |
| `full_decompilation.c` (root) | 1 | 4,446,203 | Full Ghidra decompilation export of the dump (PowerPC:BE:64:VLE) |
| `05_KNOWLEDGE_BASE/` | 183 | 1,498,927 | The full knowledge libraries (§3a-i) + `ACS_LEGAL_ETHICAL_MODEL.md` |
| `06_REPORTS/` | 108 | 974,505 | Every phase/milestone report (§3a-ii) |
| `acs_linux_handoff_20260901/` | 137 | 792,619 | The diagnostic-agent package as received on Dell (incl. `__pycache__`/logs; 54 substantive files per the reconciliation) |
| `03_SCRIPTS/` | 51 | 595,615 | Orchestrator + modules + heartbeat + tests (published subset) **plus** 22 Ghidra scripts and a dashboard script (mostly unpublished, §5) |
| `00_INVENTORY/` | 17 | 116,998 | Firmware/hardware/toolchain/interface inventories, HP Tuners interface discovery, raw drive-scan CSVs |
| `02_DOCS/` | 4 | 17,957 | The four published docs |
| `02_ASSETS/` | 1 | 2,162 | One NHTSA VIN-decode response JSON, in a folder named with the full VIN — identifier material, Dell-only |
| `07_SANDBOX/` | 2 | 3,811 | README + heartbeat-event schema (both published) |
| Root docs | ~10 | — | README, GOALS, JOURNEY, architecture, handoff, LICENSE, `.gitignore`, `.gitattributes`, `ManagerCenter.log` (93 B, 2026-09-07) |
| `.hermes/` | 12 | 95,927 | Hermes desktop attachments from shop work: BCM/DTC/PCM-reset text logs (×2 copies each) and one VIN-named `.abt` file — runtime state, never part of the project publication |
| Empty | — | 0 | `Apps/`, `Config/`, `Download/`, `03_TOOLS_NOTES/` — 0 files (placeholders from the Sep 7 scan-tool session) |

No other ACS copy exists on the Dell: `C:\Users\Admin\Projects` holds only `ACS` and `Local-Presence-Lab`; no ACS-named items in the Admin home, Documents, Downloads, or Desktop top levels. The original USB (`D:\ACS`) was not attached during this review (drives present: C: and E:), so the USB copy could not be compared.

#### 3a-i. Knowledge libraries on the Dell (183 files; only 2 are on GitHub)
`firmware_library/` 45 YAML (the dump's runtime/CAN/UDS/ISO-TP models, checksum findings, segment directory, descriptor model), `controller_library/` 28 (Bosch EDC17/MED17/MG1-MD1, Continental Simos, Delphi GM Gen4, Denso, GM P01/P59, the ACS GM/Continental candidate + part-number correlation + resolution matrices), `processor_library/` 25 (MPC55xx/56xx/57xx incl. `processor_nxp_mpc5674f.yaml`, TriCore, RH850, SPC5, TMS570…), `research_library/` 19, `_graph/` 17 (evidence ledger, provenance matrix), `protocol_library/` 14, `tool_library/` 13, `calibration_library/` 7 (the 853-address WinOLS set: `calibration_index.csv` + 4 cluster YAMLs + `calset_stock_55543455.yaml`), `vehicle_library/` 5 (Colorado 2016, F-250 LS swap, identity resolution, one VIN-named vehicle file), `hardware_library/` 3, `tuning_library/` 2 (incl. the LS 4.8 F-250 package YAML), `project_library/` 2, `architecture_library/` 1, `validation_library/` 1.

#### 3a-ii. Reports on the Dell (108 files, all Dell-only)
Foundation/Phase 1/4/5/6 reports, Phases 7–11, Milestones 1–19 (incl. duplicates of the milestone line under both naming schemes), controller identification/resolution series, CAN/diagnostic bridge series, runtime/scheduler/INTC/ISO-TP/UDS reports, the blocker log, the 42 KB change log, plus the three administrative reports this consolidation relies on: `ACS_DELL_IMPORT_REPORT_2026-08-04.md`, `ACS_LINUX_DELL_RECONCILIATION_20260902.md`, `ACS_GITHUB_PUBLICATION_20260902.md` (publication + Sep 13 update + audit correction).

### 3b. Kelii (secondary)
- `~/Projects/acs-firmware-school-public` — the ACS Firmware School: 6-lesson single-page course ("Learn to read the evidence"), bounded stateless AI tutor in `server.py`, interactive Vehicle System Map, 39.8 MB `cloudflared` binary. Git repo with **zero commits — never pushed anywhere**. Built 2026-09-11/12. **Exists only on Kelii.**
- `~/jm-aws-move-20261214/agent-foundations-archive-20261215/corpus/acs/` — archive copy (2026-12-15) of the `acs-local-diagnostic-agent` v0.1.0 package — the same package as the Dell/GitHub handoff folder.
- No clone of either GitHub ACS repo by name on Kelii (searched in the first pass).

### 3c. GitHub (the curated public/private slice)
- `KeliiTech/automotive-control-solutions` (**private**): 5 commits, HEAD `2b52101b` (2026-09-14), no issues. Root docs, `02_DOCS/` (4), `03_SCRIPTS/` published subset (orchestrator, heartbeat, 13 modules, pipeline, tests), `05_KNOWLEDGE_BASE/` — only `protocol_library/README.md` + `research_library/legal_acs_boundaries.yaml`, `07_SANDBOX/`, and `acs_linux_handoff_20260901/` (the tested agent package; 68 tests at handoff, 88 by reconciliation, 102 in the final publication validation). Tracked set was 111 blobs at the Sep 13 publication update, adjusted by the Sep 14 corrective commit.
- `KeliiTech/acs-foundation-console` (**public**): 3 commits, HEAD `e4dba3a0` (2026-09-14) — two static HTML files only (neon console + Justin Mobile Garage placeholder). ⚠️ Public visibility is Justin's outstanding decision; nothing in it is sensitive code, but it is the only public ACS repo.

## 4. The technical work and how far it got (all sources combined)

**Firmware understanding (Jun 2026, Dell):** one preserved GM/Continental image, record `fw:stock_dump_55543455` (the 4 MiB binary in §3a). Power Architecture e200 VLE, big-endian — CONFIRMED. Processor **NXP MPC5674F — CONFIRMED** 2026-06-14 via Ghidra (boot function reads SIU2_MIDR at 0xC3F90004). Runtime reconstructed in layers: scheduling (0x3Cxxxx) → dispatchers (0x35xxxx) → diagnostic supervisor (0x31xxxx, 139 functions) → diagnostic dispatchers (0x1E4xxx) → handlers (0x00E0xx); 7 dispatch tables, 25 dispatched functions, one genuine UDS SID (0x34 RequestDownload); CAN side 50 functions, FlexCAN A/B, hybrid CAN↔diagnostic bridge model. Calibration library `calset:stock_55543455`: 853 WinOLS addresses in 4 clusters incl. a CONFIRMED DPF/SCR cluster (179). Knowledge graph: 150+ canonical IDs, 97 edges, 108 evidence-ledger entries.

**Diagnostics build (Aug–Sep 2026):** heartbeat MVP — Windows observer recording scan-tool lifecycle from OS metadata only (no probing/hooking/opening), 6 tests incl. a no-open safety test, plus a real Mazda session on 2026-09-07; offline J1939 agent — DM1/DM2 parsing with full evidence preservation, case persistence/review, HTML reports, protocol catalog, heartbeat intake, CAN-frame evidence replay, laptop GUI; the reconciliation verified the heartbeat→intake bridge working end-to-end on a real Dell session, and selected the offline interface-capability-manifest as the next slice (which was then implemented — `interface_manifest.py` is in the published package).

**Education surface (Sep 2026, Kelii):** the Firmware School, teaching the ACS method from the GM/MPC5674F material.

**The project's own verdict (README):** "The current implemented scanner behavior is predominantly **offline and non-actionable**."

## 5. Unique vs duplicated material

**Only on the Dell** (nowhere else found):
- The firmware binaries themselves (both copies, §3a) and the Ghidra project databases.
- All 108 `06_REPORTS/` files; all 17 `00_INVENTORY/` files; `full_decompilation.c`; `04_ANALYSIS/` in full (85 files).
- 181 of 183 knowledge-base files (all libraries except the 2 published files), including the entire 853-address calibration library and the graph/evidence ledger.
- 18 of 22 `03_SCRIPTS/ghidra/` files (only `acs_seed_analysis.py`, `acs_siu_midr_probe.py`, `acs_validate_candidates.py`, `acs_validate_headless.py` + `PUBLICATION_README.md` were approved for publication) and `03_SCRIPTS/dashboard/acs_project_summary.ps1`; also the modules the audit removed from Git tracking but preserved locally (evidence inventory, decompilation-report generator, graph mutator class tools — cf. `acs_explain_functions.py`, `acs_graph_updater.py` in the `.gitignore`).
- `02_ASSETS/` VIN decode, the VIN-named vehicle file, `.hermes/` shop attachments.
- The Dell-side heartbeat sessions (3, incl. the Mazda session) as raw session folders.

**Only on Kelii:** the Firmware School (complete, uncommitted).
**Only on GitHub:** nothing substantive — GitHub is a subset of the Dell tree (same HEAD), plus the public console repo, whose two HTML files exist only there (no Dell/Kelii copy found).

**Duplicated:** the agent package exists in three places (Dell handoff folder, GitHub, Kelii archive) — same package, no divergence found in the record; the two firmware `.bin` copies on the Dell are byte-identical to each other; root docs/`02_DOCS`/published scripts are identical between Dell and GitHub by virtue of the clean tree at the shared HEAD.

**Why the split exists (by design, not drift):** the Dell `.gitignore` excludes exactly the Dell-only areas — `00_INVENTORY/`, `01_ASSETS/`, `02_ASSETS/`, `03_TOOLS_NOTES/`, `04_ANALYSIS/`, `06_REPORTS/`, most of `05_KNOWLEDGE_BASE/`, `03_SCRIPTS/ghidra/*` (with 5 exceptions), plus patterns for firmware binaries, captures/logs/databases, credentials, and anything matching `*calibration*` or `*vin*`. The Sep 2026 publication reports document the same boundary, with staged-file scans (0 forbidden extensions/paths, 0 VIN-like strings after redaction, 0 secret patterns) before every push.

## 6. Current true state

- **Dormant since 2026-09-14** (GitHub) / 2026-09-13 (Dell content). No source is mid-edit: Dell tree clean at the shared HEAD.
- The complete project exists **only on the Dell** (plus the original USB, unverified this pass). GitHub holds the curated slice; Kelii holds the school + an agent archive. The Dell has a bad battery (stay plugged in) and a healthy 1 TB SSD with ~612 GB free — the sole complete copy sits on a machine Justin has considered retiring for RAM/drive (2026-12-18 note). **Preservation risk is the single most urgent fact in this consolidation.**
- The two next steps the project itself recorded were never done past selection: tree reconciliation (done 2026-09-02) and the interface-manifest slice (done) — beyond that, GOALS.md's readiness work (controller model confirmation, read-only diagnostic readiness layer by layer) is untouched.
- Outstanding decisions already on record: public visibility of `acs-foundation-console`; nothing else.

## 7. Gap list — from here to a working own-use tuning tool

From the first report's blocker list, the Dell reports, and the 2026-12-19 open-source research (which found the field has since shipped most of the missing layers — see that report §6 for the full build order):

1. **Controller identity (finite, unblocks everything):** exact GM controller model still UNKNOWN — 6 candidate part numbers; vehicle identity CONTRADICTORY (VIN decodes to a 2500HD L5P; WinOLS says Colorado). Research narrows the MPC5674F family hard (Delco E92; Delphi DCM6.2V; Continental Cummins CM2350 / CPC3Evo) — matching the dump's OS/cal IDs against the PCM Hacking E92 OS corpus (33 characterized OSs) is a bounded check, not open research.
2. **Checksum:** 0/640 hypotheses matched; algorithm unknown. Open attack routes now documented: locate the verify routine by code xrefs in the existing Ghidra project, test the "no in-image checksum / programming-time CRC" hypothesis, emulate candidates (pypcode ships the VLE SLEIGH specs), encode any result in Universal Patcher's checksum XML. Commercial tools prove the E92-class scheme is known; it is just not open.
3. **Live transport:** entirely missing — no RP1210 on the Dell (7 J2534 registrations found), no live J1939 transport, no address claim/discovery, no TP (ISO-TP/J1939) reassembly, no live SPN decoding, no Freightliner/Volvo catalogs, nothing vehicle-verified. Open stacks now exist at every layer (PCM Hammer incl. E92 read; FL0WL0W's KernelMPC5674F for this exact MCU; python-can RP1210; HeavyDiesel/OpenTruck for J1939).
4. **Firmware structure leftovers:** segment boundaries UNKNOWN; ISO-TP segmentation and UDS negative-response (0x7F) generation NOT FOUND in the analyzed code; CAN baud rate and message IDs unknown; no CAN trace or UDS session log exists.
5. **Definitions/editor bridge:** the 853-address library is in WinOLS form; the open ecosystem speaks XDF/A2L. Converters exist (xdfkit KP/OLS→XDF/JSON; MacTuner imports .ols) — the conversion has not been run.
6. **Diagnostics readiness:** 0 of 6 diagnostic readiness workflows fully READY; evidence collection was blocked on HP Tuners VCM Suite Pro Feature authorization; duplicate vehicle entities unconsolidated; 41 dangling legacy graph edges.
7. **Preservation/continuity (new, from this consolidation):** the full workspace has no complete backup off the Dell; the Firmware School has no commit anywhere; the public console's visibility is undecided. The GitHub update packet (`acs-github-update-packet-20261219.md`) addresses exactly this tier first, within the project's own publication rules.

*Dell figures are live counts from 2026-12-19; hashes are SHA-256 read this pass. VIN strings are redacted in this document by design — the Dell paths that contain one are described, not quoted.*
