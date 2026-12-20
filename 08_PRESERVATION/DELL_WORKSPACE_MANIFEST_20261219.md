# Dell Workspace Manifest - 2026-12-19

Preservation manifest for the Dell-only ACS workspace material. Names, sizes, and SHA-256 hashes only - no file contents are included for the items listed here.

- Source machine: Dell (C:\Users\Admin\Projects\ACS)
- Generated: 2026-12-19 (at Tier 1 push time)
- Repo state at generation: branch main, HEAD 2b52101b291789592f553279b2005f66dabd5c7f, working tree clean
- Method: originals read-only; every item below was hashed in place on the Dell.

## Firmware binaries (recorded by hash only - binaries stay on the Dell)

| Path | Bytes | SHA-256 |
|---|---|---|
| 01_ASSETS/firmware_raw/originals/Stock_Dump_55543455_ORIGINAL.bin | 4194304 | 41442C1EBB862097E8825404D4D7CA700C52651CB5C36C560A7045E58C29F00E |
| 01_ASSETS/firmware_raw/working/Stock_Dump_55543455_WORKING_READONLY.bin | 4194304 | 41442C1EBB862097E8825404D4D7CA700C52651CB5C36C560A7045E58C29F00E |

The two copies are byte-identical (same SHA-256).

## Ghidra project databases (recorded by hash only - databases stay on the Dell)

| Path | Bytes | SHA-256 |
|---|---|---|
| 04_ANALYSIS/ghidra_projects/ACS_GM_VLE.rep/idata/00/~00000000.db/db.11.gbf | 55033856 | F7E8252B37CA66517EC4FAE8A086E282EC60BFD39AB4EE8952F5D7D920307B1F |
| 04_ANALYSIS/ghidra_projects/ACS_GM_VLE.rep/idata/00/~00000000.db/db.12.gbf | 55033856 | CF5E824E3210F1802DD06D35AB4B27B62D91DB3EEA2427EA9DF37C7475E1C7EE |

## Full decompilation export (recorded by hash only - stays on the Dell)

| Path | Bytes | SHA-256 |
|---|---|---|
| full_decompilation.c | 4446203 | 4F49DB9D743EB398721F077DA34450D7C256774A230C96C9EFB1AF51D9BEB36F |

## Per-area inventory of Dell-only material (counts and bytes, computed at generation)

| Area | Files | Bytes |
|---|---|---|
| 00_INVENTORY/ | 17 | 116998 |
| 04_ANALYSIS/ | 85 | 133127246 |
| 05_KNOWLEDGE_BASE/ | 183 | 1498927 |
| 06_REPORTS/ | 108 | 974505 |
| 02_ASSETS/ (identifier-bearing area - file names redacted by design) | 1 | names withheld |

Total content files in the Dell workspace, excluding .git: 618

## What this manifest is for

GitHub records exactly what exists on the Dell so any future copy can be verified against these hashes, without hosting the firmware, the Ghidra databases, the decompilation export, the calibration library, or any identifier material. Those items stay Dell-only under the project publication boundary.
