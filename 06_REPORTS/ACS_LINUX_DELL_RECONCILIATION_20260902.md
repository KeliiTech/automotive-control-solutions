# ACS Linux snapshot to Dell baseline reconciliation

Date: 2026-09-02 UTC
Task: `t_2498d071`
Owner/final authority: Justin
Scope: read-only reconciliation plus this report; no product-code changes and no live vehicle interaction.

## 1. Outcome

The Dell ACS baseline and incoming Linux package are two adjacent, non-overlaid trees, not two Git revisions of one checkout:

- Dell authority/root: `C:\Users\Admin\Projects\ACS`
- Incoming package: `C:\Users\Admin\Projects\ACS\acs_linux_handoff_20260901`
- Governing handoff: `ACS_LINUX_TO_DELL_HANDOFF.md` (read completely; 21 lines)

No `.git` directory or `.git` worktree file exists under the ACS root or incoming package. Therefore Git branch, HEAD, recent history, tracked changes, untracked changes, and a Git diff are unavailable. This is an environmental/source-package limitation, not evidence of a clean checkout. No reset, checkout, clean, merge, copy-over, or discard operation was performed.

For reproducible content identifiers, excluding `.git`, `.pytest_cache`, `__pycache__`, and excluding the nested Linux package from the Dell set:

- Dell pre-report content: 454 files; tree SHA-256 `86eba9860847f05e39abaf19d77f2f01d7a7c6123e5fe75cdb2b0ab726198521`
- Linux package content: 54 files; tree SHA-256 `f819e785c35b99405a0d5af8f9187358c9d25efc372fb15c2f9de9e68b2cdd12`

These hashes are content-manifest identifiers, not Git commits. The Dell hash is explicitly the state before this report was added.

## 2. Baseline and revision evidence

Commands executed from `C:\Users\Admin\Projects\ACS`:

```text
pwd && git rev-parse --show-toplevel && git branch --show-current && git rev-parse HEAD && git status --short --branch && git log --oneline --decorate -15
```

Relevant output:

```text
/c/Users/Admin/Projects/ACS
fatal: not a git repository (or any of the parent directories): .git
```

The explicit root/snapshot checks were also run:

```text
git -C . status --short --branch
git -C ./acs_linux_handoff_20260901 status --short --branch
git -C . log --oneline --decorate -10
git -C ./acs_linux_handoff_20260901 log --oneline --decorate -10
```

All four returned:

```text
fatal: not a git repository (or any of the parent directories): .git
```

A recursive filesystem check found no `.git` directory or `.git` file under the ACS root. Consequently:

- Dell baseline path is proven, but a Git baseline revision is not present.
- Current Git revision is `UNAVAILABLE (Git metadata absent)`.
- Pre-existing tracked/untracked status is `UNDETERMINABLE`, not clean.
- Recent Git history and patch ancestry are `UNAVAILABLE`.
- No `*.patch` file or additional Linux-named patch reference was found; the handoff identifies only the incoming snapshot directory.

Tree reconciliation command (Python 3.11, hashes each file then hashes sorted `relative-path + NUL + file-hash` records):

```text
python - <<'PY'
from pathlib import Path
import hashlib
root=Path(r'C:\Users\Admin\Projects\ACS')
snap=root/'acs_linux_handoff_20260901'
EXCLUDE={'.git','.pytest_cache','__pycache__'}
def files(base, skip_snapshot=False):
    out={}
    for p in base.rglob('*'):
        if not p.is_file(): continue
        rel=p.relative_to(base)
        if any(x in EXCLUDE for x in rel.parts): continue
        if skip_snapshot and rel.parts and rel.parts[0]=='acs_linux_handoff_20260901': continue
        out[rel.as_posix()]=p
    return out
def digest(fs):
    h=hashlib.sha256()
    for rel,p in sorted(fs.items()):
        h.update(rel.encode()); h.update(b'\0')
        h.update(hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()
print(len(files(root,True)), digest(files(root,True)))
print(len(files(snap)), digest(files(snap)))
PY
```

Relevant output:

```text
DELL_NON_GENERATED_FILES 454
LINUX_NON_GENERATED_FILES 54
DELL_TREE_SHA256 86eba9860847f05e39abaf19d77f2f01d7a7c6123e5fe75cdb2b0ab726198521
LINUX_TREE_SHA256 f819e785c35b99405a0d5af8f9187358c9d25efc372fb15c2f9de9e68b2cdd12
COMMON_RELATIVE_PATHS 1
IDENTICAL_COMMON 0
DIFFERENT_COMMON 1
DIFF README.md 57b65e7a61cff6a4120489fff4525a9ae51f2c06a7328eb24121559e3650d60d 7f8e5e8404272a64abbd35882d4b961b26b739f6a0d367917330b4d61f67dde1
LINUX_ONLY 53
DELL_ONLY 453
```

The only colliding relative path is `README.md`, and its contents differ. Because the snapshot remains nested, neither README overwrites the other.

## 3. Pre-existing Dell work that must be preserved

The following was present before this reconciliation and is authoritative Dell-local work:

1. Evidence/research and preserved assets
   - `00_INVENTORY/`, `01_ASSETS/`, `02_ASSETS/`, `02_DOCS/`, `04_ANALYSIS/`, `05_KNOWLEDGE_BASE/`, `06_REPORTS/`, `templates/`
   - 453 Dell-only non-generated paths versus the incoming package.
   - Preserved GM/Continental original and read-only working firmware copies remain separate under `01_ASSETS/firmware_raw/`.

2. Windows automation and analysis
   - `03_SCRIPTS/acs_orchestrator.ps1`
   - PowerShell pipeline/modules and Ghidra scripts under `03_SCRIPTS/`
   - Generated analysis and knowledge artifacts remain in their established Dell layout.

3. Windows scan-tool heartbeat producer
   - Executable producer: `03_SCRIPTS/heartbeat/acs_heartbeat.py`
   - Tests: `03_SCRIPTS/tests/test_acs_heartbeat.py`
   - Event schema: `07_SANDBOX/schemas/heartbeat-event.schema.json`
   - Historical sessions: `04_ANALYSIS/heartbeat_sessions/`
   - Safety boundary is host metadata only; no COM/J2534/vehicle channel opening or payload capture (`03_SCRIPTS/heartbeat/README.md`, Safety contract).

4. Broad protocol knowledge
   - `05_KNOWLEDGE_BASE/protocol_library/protocol_index.csv` contains 11 standards-backed protocol records: OBD-II, CAN, CAN FD, ISO-TP, UDS, KWP2000, J1939, LIN, FlexRay, Automotive Ethernet, and DoIP.
   - This broader Dell catalog must not be replaced by the incoming package's J1939 DM1/DM2 runtime catalog.

Because Git metadata is absent, none of these files can honestly be labelled “tracked” or “untracked.” They are all pre-existing filesystem state and must be preserved as authoritative work.

## 4. Linux-package-only work

Excluding caches/bytecode, the incoming package has 53 paths not present at the same relative location in the Dell tree:

- `acs_agent/`: 23 Python modules
- `tests/`: 17 test modules
- `docs/`: 10 documents
- `examples/dm1.json`: 1 fixture
- `acs_gui.log` and `acs_gui.err`: 2 runtime-log artifacts

The substantive Linux-package capabilities are:

- ACS-native agent/profile/tool registry and fail-closed capability sandbox (`agent.py`, `sandbox.py`).
- Approved-root reads and ACS-owned writes (`file_access.py`).
- J1939 DM1/DM2 deterministic parsing, evidence ledger, catalog, workflow, report, and CLI (`j1939.py`, `protocol_catalog.py`, `workflow.py`, `report.py`, `cli.py`).
- Persistent profiles, ACS data, cases, reviews, summaries, adjustment plans, and structured assistant results (`profile_store.py`, `storage.py`, `case_*`, `adjustments.py`, `assistant_result.py`).
- Optional OpenAI-compatible model boundary (`local_model.py`).
- Loopback-only offline review GUI (`laptop_gui.py`).
- Offline Dell heartbeat session intake (`heartbeat_intake.py`).
- Receive-only classical-CAN JSONL intake and deterministic replay (`can_frame_evidence.py`).

The package test suite currently contains more work than the handoff's original “68 tests passed” statement: the current run is 88 passed. File modification times also show nine source/doc/test files newer than the handoff file, specifically the heartbeat-intake slice and later CAN-frame intake/replay slice. These are pre-existing changes at the start of this reconciliation and must not be overwritten by the next worker.

Files newer than the handoff include:

```text
2026-09-01T22:52:55Z docs/HEARTBEAT_EVIDENCE_INTAKE.md
2026-09-01T22:55:17Z tests/test_heartbeat_intake.py
2026-09-01T22:56:00Z acs_agent/heartbeat_intake.py
2026-09-02T02:18:00Z acs_agent/__init__.py
2026-09-02T02:21:05Z docs/CAN_FRAME_EVIDENCE_REPLAY.md
2026-09-02T02:21:05Z README.md
2026-09-02T02:21:06Z docs/ARCHITECTURE.md
2026-09-02T02:22:03Z tests/test_can_frame_evidence.py
2026-09-02T02:22:19Z acs_agent/can_frame_evidence.py
```

Modification times establish current ordering on this Dell copy; they do not substitute for missing commit ancestry.

## 5. Already present, complementary, or superseded

| Capability | Dell baseline | Incoming package | Reconciliation |
|---|---|---|---|
| Windows scan-tool heartbeat collection | Implemented producer, schema, historical sessions | No live collector | Preserve Dell producer; do not port it into the package. |
| Heartbeat evidence intake | Producer data exists on Dell | `heartbeat_intake.py` consumes approved completed sessions offline | Already implemented and verified after the handoff; no longer a missing slice. |
| Classical CAN evidence replay | Dell architecture/library anticipates CAN/ISO-TP/UDS and retains analysis artifacts | `can_frame_evidence.py` provides strict receive-only offline intake/replay | Already implemented after the handoff; no longer a missing slice. |
| Protocol knowledge | Broad 11-record standards-backed Dell catalog | Runtime catalog currently accepts J1939 DM1/DM2 only | Complementary. Dell catalog supersedes the package as the breadth/source index; package code remains the narrow tested runtime decoder. Do not replace either with the other. |
| Evidence/provenance | Large Dell ledger/graph/research corpus | App-local parser ledger and hashed intake bundles | Separate persistence models; integration remains missing. |
| GUI | Dell has architecture/reports but no equivalent package GUI path | Loopback-only offline upload/review GUI | Linux-package-only; keep nested until an explicit Dell integration design exists. |

Real compatibility proof for the already-present heartbeat bridge was run against the existing Dell session:

```text
python - <<'PY'
from pathlib import Path
from acs_agent import ApprovedFileReader, intake_heartbeat_session
session=Path(r'C:\Users\Admin\Projects\ACS\04_ANALYSIS\heartbeat_sessions\mvp-live-test')
r=intake_heartbeat_session(ApprovedFileReader([session]),session)
print(r['schema'],r['offline_only'],r['actionable'],r['event_count'])
print(r['provenance'])
print([(e['category'],e['action'],e['source_line']) for e in r['events']])
PY
```

Output:

```text
acs.heartbeat-session-evidence.v1 True False 3
{'manifest_sha256': 'e86edf4162ed0ee1ad0ac9a6fbba2cdd1d437e994325d65e74fa81bb6bf12753', 'events_sha256': '2e7472c2ee61bece6e166b26e8240db3f16a8bc1b20fc70dddd7a8bd653f8ed6'}
[('session', 'started', 1), ('heartbeat', 'alive', 2), ('session', 'stopped', 3)]
```

This opened only completed local artifacts through `ApprovedFileReader`; it did not invoke the live heartbeat collector.

## 6. Conflicts and platform-specific incompatibilities

1. Git/change-control conflict
   - Both the parent task wording and normal workflow expect Git status/history/diffs.
   - No Git metadata exists. A next worker cannot reliably distinguish old versus new changes using Git and must record exact before/after file manifests and hashes instead.

2. Root collision
   - Both trees have a distinct `README.md`. Blind copying the package over the Dell root would overwrite the authoritative Dell README.
   - All package integration must remain path-specific; do not flatten the snapshot.

3. Windows-only heartbeat producer
   - `03_SCRIPTS/heartbeat/acs_heartbeat.py` invokes `powershell.exe` and Windows CIM/registry/network cmdlets. It is intentionally Dell/Windows-specific and incompatible with Linux execution.
   - `acs_agent/heartbeat_intake.py` is portable because it only reads completed artifacts; keep that separation.

4. Network boundaries
   - `acs_agent/local_model.py` can make explicit HTTP requests to a configured OpenAI-compatible endpoint; defaults are loopback, but it is not part of a pure offline-data slice unless mocked or not invoked.
   - `acs_agent/laptop_gui.py` binds a loopback HTTP server at `127.0.0.1`; it is not arbitrary external networking, but it creates a local listener and should remain outside the selected data-contract slice.

5. CLI/document path drift
   - Incoming README says `cd acs`, but the copied directory is named `acs_linux_handoff_20260901`. The command is stale for the Dell placement.

6. Scope mismatch
   - Dell architecture is universal/multi-protocol and expects adapter boundaries (`ACS_SYSTEM_ARCHITECTURE_v1.md`, Sections 4 and 9).
   - Current package runtime interpretation remains J1939 DM1/DM2 only. It must not be described as universal decoding.

7. Generated artifacts
   - `.pytest_cache`, `__pycache__`, `acs_gui.log`, and `acs_gui.err` are runtime/generated evidence, not source implementation or revision proof. They should not be used to infer clean status.

## 7. Offline candidate gaps

The following missing slices can be implemented entirely from in-memory values, approved local fixtures, or existing completed artifacts:

1. Offline interface capability descriptor/adapter contract (metadata only; no probe/open/transceive methods).
2. Offline ISO-TP reassembly over already-validated receive-only CAN evidence.
3. Reviewed persistence bridge for existing heartbeat/CAN evidence into the ACS app-owned store.
4. GUI read-only views over existing persisted cases/evidence without new collectors.

Only candidate 1 is selected below. The others are explicitly out of scope for the next implementation task.

## 8. Exactly one selected next slice

### Selected: offline interface capability descriptor contract

Implement a pure-data contract for describing an already-known interface/device and its declared capabilities. Do not implement a live adapter, probe, driver lookup, transport, discovery, channel open, transceive, timing, or command API.

Exact implementation scope under `acs_linux_handoff_20260901/`:

1. Add `acs_agent/interface_manifest.py`
   - Define one canonical schema identifier, suggested `acs.interface-capability-manifest.v1`.
   - Accept only an in-memory mapping supplied by the caller.
   - Validate and normalize descriptive fields such as interface identifier, display name, transport labels, physical protocol labels, declared capability labels, limitations, evidence/source, and confidence.
   - Output explicit `offline_only: true`, `actionable: false`, and `vehicle_association: null` fields.
   - Reject executable/callable values and action-bearing fields such as commands, endpoints, `open`, `connect`, `transceive`, `send`, `write`, `flash`, `clear`, or driver/DLL invocation requests.
   - Import no `subprocess`, `socket`, `ctypes`, serial/J2534/CAN library, HTTP client, or OS hardware-discovery API.
   - Preserve unknown descriptive labels rather than falsely asserting hardware support; provenance and limitations are mandatory.

2. Add `tests/test_interface_manifest.py`
   - Canonical normalization from a local in-memory fixture.
   - Explicit non-actionable/offline/null-vehicle fields.
   - Deterministic output and no mutation of caller data.
   - Missing provenance/confidence/limitations fails closed.
   - Callable/executable/action-bearing fields fail closed.
   - A static import/surface assertion proves the module exposes no probe/open/connect/transceive/send/write method and imports no hardware/network/process library.

3. Update `acs_agent/__init__.py`
   - Export only the descriptor validation error/type/function.

4. Add `docs/INTERFACE_CAPABILITY_MANIFEST.md`
   - State this is descriptive imported metadata only, not proof of device presence, ECU communication, protocol support, or permission to act.

Do not modify the Dell producer, heartbeat session artifacts, CAN intake/replay, protocol decoder, GUI, local-model code, persistence, firmware assets, knowledge graph, or orchestration.

### Why this slice cannot trigger live vehicle control

- Its only input is a caller-provided in-memory mapping.
- Its only output is validated descriptive data marked offline and non-actionable.
- It has no device discovery, filesystem scan, subprocess, DLL, COM, J2534, CAN, network, timing, or vehicle API.
- It exposes no `probe`, `open`, `connect`, `transceive`, `send`, `write`, `flash`, or DTC-clear operation.
- Tests must reject callables and action-bearing fields and statically verify the narrow import/API surface.
- “Declared capability” is evidence metadata only and is not proof that a device is present or usable.

### Required tests for the next worker

Run only offline tests/mocks/fixtures:

```text
cd C:\Users\Admin\Projects\ACS\acs_linux_handoff_20260901
python -m pytest -q tests/test_interface_manifest.py
python -m pytest -q
cd C:\Users\Admin\Projects\ACS
python -m pytest -q 03_SCRIPTS/tests/test_acs_heartbeat.py
python -m compileall -q acs_linux_handoff_20260901/acs_agent acs_linux_handoff_20260901/tests
```

The next worker must record a pre-edit file/hash manifest because Git status is unavailable, then report exact changed paths and post-edit hashes. It must not invoke `acs_heartbeat.py snapshot/watch`, start the GUI/local-model service, connect hardware, or interact with a vehicle.

## 9. Verification performed during reconciliation

Commands and results:

```text
cd C:\Users\Admin\Projects\ACS\acs_linux_handoff_20260901
python -m pytest -q
```

```text
88 passed in 2.75s
```

```text
cd C:\Users\Admin\Projects\ACS
python -m pytest -q 03_SCRIPTS/tests/test_acs_heartbeat.py
```

```text
6 passed in 4.87s
```

The Dell heartbeat suite includes a Windows-only read-only host-metadata snapshot test. It did not open a diagnostic channel or send vehicle traffic. No product source was modified by this reconciliation.

## 10. Change and rollback record

Changed by this task:

- Added only `06_REPORTS/ACS_LINUX_DELL_RECONCILIATION_20260902.md`.

Not changed:

- Product code, tests, fixtures, assets, caches, Git state, hardware configuration, network configuration, scan-tool configuration, vehicle state.

Rollback:

- Delete only `06_REPORTS/ACS_LINUX_DELL_RECONCILIATION_20260902.md`.

Residual risks:

- Missing Git metadata prevents authoritative ancestry and tracked/untracked attribution.
- Tree hashes change when any included file changes and are not substitutes for commits.
- Existing package logs/caches are generated artifacts.
- Universal protocol/device support remains designed but not implemented; no live or vehicle verification has occurred.
