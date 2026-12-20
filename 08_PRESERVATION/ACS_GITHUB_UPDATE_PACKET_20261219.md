# ACS GitHub Update Packet — Proposed, Awaiting Justin's Exact Approval
Date: 2026-12-19 HST · Prepared by Muse (GitHub chat track) · **Nothing has been pushed, committed, or created. This packet is the approval request.**
Basis: `acs-consolidated-understanding-20261219.md` (Dell reviewed live 2026-12-19, Kelii + GitHub from the same-day inventory).

---

## Headline — read this first

**No code push is needed. The Dell working repo and GitHub are already in sync**: Dell `C:\Users\Admin\Projects\ACS` is the working clone of `KeliiTech/automotive-control-solutions`, branch `main`, HEAD `2b52101b` = GitHub HEAD, working tree clean (verified 2026-12-19). The published code/docs have not drifted in either direction since 2026-09-14.

What an "update" can actually add is the material the project's own publication boundary (`.gitignore` + the Sep 2026 publication reports) kept local. This packet proposes that in three tiers. **Tier 1 is the recommendation.** Tiers 2–3 are decision items, not recommendations, and Tier 3 is "stays out" under any tier.

Visibility: **no change proposed to either repo.** ⚠️ `acs-foundation-console` remains **public** — that stays flagged as Justin's separate call; this packet does not touch it, and nothing from Tier 1–2 goes into it (it is a public repo; all proposed content goes to the **private** repo only).

Route for any approved push (the project's own proven route): bundle created on the Dell → SHA-256 verified after transfer → imported on Kelii (the authenticated Linux node) → pushed with Kelii's existing GitHub authentication → staged-file safety scan before commit (the Sep 2026 scan: 0 forbidden extensions/paths, 0 binary/NUL, 0 VIN-like strings after redaction, 0 secret patterns) → GitHub API readback verification. No GitHub credential is copied to the Dell.

---

## Tier 1 — Recommended: record the Dell preservation state + the administrative reports

Target repo: `KeliiTech/automotive-control-solutions` (private), branch `main`, one new commit on top of `2b52101b`.

**1a. A preservation manifest (new file, generated at push time):**
- `08_PRESERVATION/DELL_WORKSPACE_MANIFEST_20261219.md` — a manifest of the Dell-only material, **names / sizes / SHA-256 hashes only, no file contents**: the 2 firmware binaries (4,194,304 B each, SHA-256 `41442C1E…F00E`), the 2 Ghidra database files (55,033,856 B each, hashes recorded in the consolidation), `full_decompilation.c`, and per-area file counts/bytes for `00_INVENTORY/` (17), `04_ANALYSIS/` (85), `05_KNOWLEDGE_BASE/` (183), `06_REPORTS/` (108) — so GitHub records exactly what exists on the Dell and can verify any future copy against it, without hosting any of it.
- VIN-bearing path names are listed **redacted** (the manifest names the areas, not the VIN-named folder/file).

**1b. Four administrative reports (exact Dell paths, 4 files, 31,824 bytes total)** — requires a `.gitignore` exception for these four paths only (same pattern the repo already uses for `07_SANDBOX/README.md`):
- `06_REPORTS/ACS_DELL_IMPORT_REPORT_2026-08-04.md` (3,426 B)
- `06_REPORTS/ACS_LINUX_DELL_RECONCILIATION_20260902.md` (18,424 B)
- `06_REPORTS/ACS_GITHUB_PUBLICATION_20260902.md` (5,905 B)
- `06_REPORTS/ACS_SANDBOX_HEARTBEAT_GAME_PLAN_2026-08-04.md` (4,069 B) — *(byte counts from the 2026-12-19 Dell listing)*
- Pre-push check specific to these: full-text scan for VIN-like strings, personal paths, and secret patterns (the publication report itself documents a prior VIN redaction in the root README — these four were read this pass and contain no VIN, but the scan runs anyway, per project rules).

**1c. Two Muse consolidation documents (new files, from this workspace):**
- `08_PRESERVATION/ACS_CONSOLIDATED_UNDERSTANDING_20261219.md` (the combined Dell/Kelii/GitHub account)
- A copy of this packet, `08_PRESERVATION/ACS_GITHUB_UPDATE_PACKET_20261219.md`, so the approval record travels with the update.

Tier 1 total: **7 files added, 0 files modified except `.gitignore` (4 exception lines), 0 deletions.** Nothing in Tier 1 is firmware, calibration, VIN, customer, credential, or vendor material.

## Tier 2 — Decision items (each needs its own explicit yes; none is bundled into Tier 1)

**2a. ACS Firmware School (Kelii-only, currently zero commits anywhere).**
Propose adding to the **private** repo as `firmware-school/`: `index.html` (187,119 B), `server.py`, `system-map/index.html`, `system-map/graph-data.js` — **4 files**. Explicitly OUT: the `cloudflared` binary (39,838,488 B) and the three dated backup folders (they stay on Kelii). Alternative Justin may prefer: a new separate private repo for the school — creating a repo is a separate approval, not assumed here. It does **not** go into the public console repo.

**2b. The remaining phase/milestone reports.**
`06_REPORTS/` remaining **104 files** (~943 KB of Markdown/JSON) — the full Jun–Sep 2026 research narrative. They were excluded in Sep 2026 as "preservation inventories and host-specific evidence." Publishing them to the private repo makes the research readable/verifiable off the Dell, but several contain host paths and detailed firmware-analysis content; each would need the staged safety scan, and any file failing it stays out and is named. Requires a broader `.gitignore` exception for `06_REPORTS/`.

**2c. Dump-specific Ghidra scripts.**
`03_SCRIPTS/ghidra/` — **17 unpublished files** (the `acs_*_investigate.py` milestone scripts, export/import scripts, setup/validation guides; the 4 validation utilities + publication README are already published). Excluded in Sep 2026 as "Ghidra dump-specific automation." They contain no firmware bytes, but they encode the dump's addresses/structure.

**2d. Knowledge libraries (non-calibration, non-VIN subset).**
From `05_KNOWLEDGE_BASE/`: `firmware_library/` 45, `controller_library/` 27 (excluding the VIN-adjacent correlation material if the scan flags it), `processor_library/` 25, `research_library/` 18 unpublished, `protocol_library/` 13 unpublished, `tool_library/` 13, `hardware_library/` 3, `architecture_library/` 1, `validation_library/` 1, `project_library/` 2, `_graph/` 17 — **≈165 files, ~1.3 MB of YAML/MD/CSV**. This is the project's knowledge core; the Sep 2026 boundary kept it local. Excluded from 2d even if approved: `calibration_library/` and `vehicle_library/` and `tuning_library/` (see Tier 3).

## Tier 3 — Stays out (under any approval of this packet; would need a different, specific conversation)

- **Firmware binaries**: `01_ASSETS/firmware_raw/` — both `.bin` files. Recorded by hash in Tier 1a only.
- **Ghidra project databases**: `04_ANALYSIS/ghidra_projects/` (110 MB `.gbf`/`.gpr`) and `full_decompilation.c` (4.4 MB) and `04_ANALYSIS/ghidra_output/` + `firmware_structure/` derived outputs — derived reverse-engineering output, excluded by the project's own rules.
- **Calibration material**: `05_KNOWLEDGE_BASE/calibration_library/` (7 files, the 853-address WinOLS set) and `tuning_library/` (2 files) — the `.gitignore` blocks `*calibration*` outright; this packet does not propose lifting that.
- **VIN / identifier material**: `02_ASSETS/` (VIN-named folder + NHTSA response), `05_KNOWLEDGE_BASE/vehicle_library/vehicle_vin_*.yaml` and the VIN-bearing vehicle/candidate files, `.hermes/` attachments (incl. a VIN-named `.abt`, BCM/DTC/PCM-reset shop logs).
- **Runtime state and junk**: `.hermes/` (12 files), `.pytest_cache/`, all `__pycache__/*.pyc`, `acs_gui.log/.err`, heartbeat session raw logs under `04_ANALYSIS/heartbeat_sessions/` (session *findings* are already in reports), `ManagerCenter.log`, the empty `Apps/Config/Download/03_TOOLS_NOTES/` folders.
- **Anything matching the repo's existing forbidden patterns**: credentials/keys/tokens, customer/subscriber/license files, vendor binaries/installers, captures (`.pcap/.blf/.mf4` etc.) — none were found staged in the Dell tree outside the areas above, and the pre-push scan re-checks.

## What does NOT change

- No repo created, deleted, renamed, or re-visibled. `acs-foundation-console` untouched (public — flagged, Justin's call).
- No Dell or Kelii files moved, copied, or deleted by the update itself; the bundle route copies *from* the Dell, originals stay.
- No other project touched; `JustinMobile_site` untouched anywhere.

## Approval wording (for Justin)

- "Approve Tier 1" → the 7-file commit above is prepared on the Dell, scanned, bundled, and pushed via Kelii, with readback verification reported back.
- Add any of "plus 2a / 2b / 2c / 2d" to include those items, each scanned the same way.
- Anything else stays exactly as it is today.

*Counts and hashes in this packet are from the live Dell listing of 2026-12-19. If the Dell tree changes before an approved push, the manifest in 1a is regenerated at push time and any count drift is reported before committing.*
