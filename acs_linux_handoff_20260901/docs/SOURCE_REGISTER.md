# ACS Source Register

Updated: 2026-08-31

## Source precedence

1. Explicit owner instruction and ACS safety policy.
2. Current ACS source and tests.
3. Current JustinMobile application contracts and tests.
4. Authorized local data imported through `ApprovedFileReader`.
5. Local-ai-assistant historical repository and its provenance records.
6. Public technical references with a recorded URL, retrieval date, and license status.
7. Model-generated interpretation, which is never evidence by itself.

Remote GitHub content is not assumed available or authoritative. A local checkout, branch, commit, and test result must be recorded for every code-derived claim.

## Repositories

| Source | Local path | Remote | Observed revision/state | ACS treatment |
|---|---|---|---|---|
| JustinMobile application | `/home/kelii/000/Projects/JustinMobile_site` | `linux-origin`: `https://github.com/KeliiTech/JustinMobile_site-linux.git`; `origin`: `git@github.com:KeliiTech/JustinMobile_site.git` | branch `phase3-finish-worker-model-customer`; HEAD `c7663f330d318c54933b8bd9ea900e4fe673249e`; heavily dirty | Current application integration source; preserve dirty work; do not reset/clean/stash or treat HEAD as complete acceptance |
| Local AI Assistant | `/home/kelii/000/Projects/local-ai-assistant` | `https://github.com/KeliiTech/local-ai-assistant.git` | `main`; HEAD `29585cb4a65ed67a88f21fa3b3750f6fe5929da2`; clean at review | Historical/reference source for assistant architecture, mechanic mode, model routing, and knowledge workflows; not ACS runtime authority |

## ACS-owned implementation

| Component | Path | State |
|---|---|---|
| Embedded agent boundary | `acs_agent/agent.py`, `sandbox.py` | SOURCE_VERIFIED / TEST_VERIFIED |
| App-owned storage | `acs_agent/storage.py`, `profile_store.py`, `file_access.py` | SOURCE_VERIFIED / TEST_VERIFIED |
| Local model boundary | `acs_agent/local_model.py` | SOURCE_VERIFIED; live model call not claimed |
| J1939 evidence parser | `acs_agent/j1939.py` | SOURCE_VERIFIED / TEST_VERIFIED; offline DM1/DM2 only |
| Adjustment lifecycle | `acs_agent/adjustments.py` | SOURCE_VERIFIED / TEST_VERIFIED; vehicle application not implemented |
| Fixtures and tests | `examples/`, `tests/` | TEST_VERIFIED |

## External/public technical sources

Public sources must be imported into an ACS-owned workspace only after recording URL, retrieval time, license/access class, file hash, and applicability. Copyrighted SAE and manufacturer material must be used only when the owner has lawful access. Public summaries may explain concepts but do not replace licensed service data.

## Unknowns intentionally preserved

- Exact current loaded-model identity/quantization on the Linux host.
- Manufacturer-specific PGN/SPN meanings.
- Proprietary diagnostic services and security authorization.
- Which fleet/OEM gateways expose read or write diagnostic APIs.
- Dell hardware/runtime current availability.
- Whether a future data file is licensed for redistribution.
