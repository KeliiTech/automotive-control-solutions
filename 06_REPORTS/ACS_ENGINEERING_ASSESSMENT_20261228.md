# ACS Engineering Assessment — 2026-12-28 UTC

## Executive state

Build 7's offline foundation is complete. Build 8's objective — a native ACS read of the installed Mazda PCM and a verified complete binary image — is not complete and is not ready for a vehicle read.

No Mazda firmware request has been made by the current Build 8 path. No installed PCM image exists in the audited ACS/KELII records. The current Mazda profile has no target upload evidence, no access method, no memory regions, no expected image size, and no coverage proof. `acs-tuner firmware-status` was last recorded returning exit 3 / `BLOCKED` with `vehicle_io_performed: false`.

The core is real code, not a paper design. It is nevertheless an offline-tested transfer engine and a permit-gated wire method, not a functioning, verified Mazda reader. A missing production orchestration path is also material: the CLI currently exposes `firmware-status`, not a live `firmware-read` command.

This assessment uses existing records and source. No vehicle command, scan, ECU write, reset, security request, software launch, installation, purchase, or source transfer was performed for it.

## 1. What is known about the specific PCM

Verified from the saved diagnostic record and prior live scan:

- Vehicle: 2012 Mazda3, Gen 2 BL, Skyactiv-G 2.0 application. The saved VIN is `JM1BL1V7XC1631431`.
- ECM record: CAL ID `PE2GEM000PE06020`; CVN `CDA08E85`; F111 `PE07-188K1-A`; F112 `PE2G-18881-M`; F113 `PE2G-18881-L`; F188 `PE2G-188K2-M`.
- The latest preserved ACS scan, `scan-20261228-015911.json` and `.txt`, confirmed the expected VIN/CALID/CVN and six diagnostic modules. The scan is diagnostic evidence only; it contains no firmware transfer.
- Mazda TSB 01-024/12 lists `PE2G-188K2-M or later` as a reprogramming calibration label for certain 2012 Mazda3 SKYACTIV 2.0L FED/M-T applications. This matches saved F188. The TSB warns calibration labels are for reprogramming and are not necessarily orderable PCM part numbers. It does not identify the physical unit currently installed.

Inferred, with limits:

- Parts-catalog cross-references associate the PE2G Federal/Canada manual-transmission service family with a Mitsubishi E.G.I. control unit. That is family-level evidence, not proof of the installed PCM's supplier, processor, board revision, or suffix.
- `0x7E0`/`0x7E8` are the request/response IDs used by the saved diagnostic path and currently carried in the candidate profile. Their use for a firmware-transfer session is not independently verified.
- UDS RequestUpload `0x35`, upload TransferData `0x36`, and TransferExit `0x37` are a candidate based on the KELII reference implementation. They have not been observed on this PCM.

Still unknown:

- Exact physical PCM part/revision, processor/MCU, flash organization, boot/application/calibration banks, EEPROM/NVRAM scope, and any protected or omitted regions.
- Whether this target supports `0x35/0x36/0x37`, which addressing format and regions it accepts, its session/access requirements, transfer limits, response timing, or firmware-specific CAN addressing.
- Total image length and what a supported reader calls a complete image.
- Mazda-specific controller checksum and restore compatibility. These remain separate from the first correctly scoped read-only artifact and are not current read gates.

There is no Mazda PE binary available for meaningful Ghidra analysis. KELII's Ghidra projects and summary are GM E98 (4 MiB PowerPC BE VLE) material; the saved summary reports zero functions. That does not provide Mazda processor or memory-map evidence.

### Existing software, drivers, and source findings

- KELII's PE Python reader is the only exact-family source found in the audited project. It is mock-tested, not a live reader, and its ELM ASCII transport, candidate security path, reset finalizer, fixed address format, and 2 MiB default are not portable target facts.
- Dell's registered VXDIAG J2534 driver/API and the user's reported prior HP Tuners Ford writes establish a general Windows PassThru programming route. They do not establish an ACS reader or Mazda memory-read behavior. The current Nano/driver association was not present in the last device enumeration result.
- VersaTuner Free 26.2.2.0 is reported by the Windows uninstall registry, and Justin reports it connects to the Mazda. The archived capability audit describes Free as logging/DTC; its stock-file backup is tied to tune installation/programming, not a demonstrated standalone read. No tune/backup operation was run.
- Mazda MMP/IDS documentation describes reprogramming/latest-calibration workflows, not an installed raw image. FORScan's documented firmware backup is a service/OEM file path, not an as-installed flash read. HP Tuners Ford history and generic TOAD/diagnostic tools do not establish a Mazda PE raw reader.
- Prior research records a PCMflash Module 10 family-level direct-read claim for Mazda PE and BitBox/MazdaEdit family/later-model leads. None establishes this exact 2012 BL/F111 controller, full flash plus any other regions, Nano compatibility, or current ownership. No purchase or tool launch was made; PCMflash is not the ACS solution.

## 2. What ACS can do today

| Component | Status | What is actually verified |
|---|---|---|
| S9/ACS dashboard diagnostic path | Implemented and live-verified for diagnostics | The saved scan shows live multi-module identification and standard diagnostic reads through the existing binary VCX path. This is not ECU-memory acquisition. |
| Normal binary VCX request API | Implemented and live-verified for allowlisted diagnostic requests | `VcxElmSession._validate_pdu()` permits configured J1979 reads plus UDS DID/DTC reads. It refuses session/security and upload services through the ordinary path. |
| Native UDS upload mechanics | Implemented and tested offline only | `src/acs_tuner/firmware_acquisition.py`: `encode_request_upload`, response parsers, `FirmwareReadProfile`, `AccessGrant`, `FirmwareReadPermit`, and `UdsUploadReader.read_region()` implement evidence-bound one-region `0x35/0x36/0x37` mechanics, pending handling, block counters, exact lengths, and fail-closed abort. Tests use scripted synthetic data. |
| Binary VCX firmware exchange method | Implemented and tested offline only | `obd-dash/vcx_adapter.py::VcxElmSession.firmware_read_exchange()` is separate from the ordinary allowlist, requires an ACS permit, binds CAN IDs and P2* to that permit, and sends over the binary VCX framing. `test_vcx_adapter.py` exercises it with fake transports; no Mazda transfer has run. |
| Region assembly and image export primitives | Implemented and tested offline only | `assemble_image_export()` requires exactly one result per profiled region, contiguous offsets, exact lengths and hashes, and evidence for a full-controller claim. `export_binary_create_only()` writes a no-overwrite image/manifest pair and reads both back. Synthetic files only. |
| Mazda PE candidate profile | Partially implemented; intentionally not ready | `specs/mazda_pe_firmware_read_profile.json` has identity values but `target_support_evidence: []`, no access method/source, `regions: []`, `image_size_bytes: null`, `scope: unknown`, and no coverage evidence. Firmware-transfer support is explicitly false. |
| `firmware-status` | Implemented and tested offline | `src/acs_tuner/cli.py::cmd_firmware_status()` reads the profile and reports blockers without vehicle I/O. There is no production `firmware-read` CLI or end-to-end live workflow yet. |
| Generic image manifest/import/verify | Implemented and tested offline only | `src/acs_tuner/backup.py` describes an existing file, hashes it, supports create-only archive/import and verification, and keeps caller-declared ranges separate from authenticated ECU coverage. It cannot read an ECU or prove a complete dump. |
| Mazda checksum/restore | Not implemented / unknown | No Mazda checksum plugin or restore evidence exists. These are recorded separately and are not prerequisites to preserving a correctly scoped read-only original. |
| KELII Mazda PE reader | Reference only; mock-tested | `03_SCRIPTS/modules/acs_mazda_pe/read_client.py`, `transport.py`, `mock_ecu.py`, and 33 tests are a design reference. No live PCM connection was established. |
| Dell J2534 integration inside ACS | Not implemented | A Windows J2534 registration and tools exist, and Justin reports past HP Tuners PassThru programming. There is no verified ACS-to-Dell J2534 bridge or Mazda read method. |
| Actual installed Mazda image | Not acquired | No verified binary, complete coverage report, acquisition manifest, or read-back hash exists. |

### Important boundaries in the existing implementation

- The read core does not open a diagnostic session or perform SecurityAccess. It expects an already evidenced runtime access grant. That grant could document a supported default-session/no-security route if authoritative evidence proves it; no key or security sequence is guessed.
- The code reads one explicit region at a time. `assemble_image_export()` can assemble a complete evidence-backed profile, but no production command currently opens the channel, binds a live identity and grant, iterates all regions, and produces the image.
- File SHA-256/read-back verifies the artifact on disk. It cannot establish that the bytes came from the PCM or that omitted memory does not exist.
- The ordinary diagnostic allowlist remains intact. No generic UDS upload/security permission was added.

### Existing regression evidence

The latest recorded results are:

- Full ACS suite: 50 passed in 16.23 seconds.
- Binary VCX adapter suite: 12 passed, including a scripted full upload over binary framing.
- KELII Mazda PE reference suite: 33/33 passed against mocks/synthetic images and loopback only.
- `compileall`: passed.

These are offline/software results, not a live PCM read. No unchanged tests were rerun for this assessment because the code was not changed.

The separate ACS `09_TUNER` tree is not Mazda support: E98 is the validated offline controller, E92 is partial, and other listed controllers are stubs. That work and the GM E98 dump must not be used as Mazda protocol evidence.

## 3. Resources across the three devices

### Cortana — S9+/Linux PRoot seat

- Current workspaces: `/root/acs-src` (native ACS code and tests), `/root/obd-dash` (live diagnostic adapter), `/root/hermes-home/ACS-PLAN.md` (canonical plan), and the saved Mazda scan under `/root/obd-dash/vehicles/JM1BL1V7XC1631431/scans/`.
- Existing Nano path is a binary VCX diagnostic transport. It has live diagnostic proof, not ECU-memory upload proof. The native upload method now exists as a separate fail-closed API but has only fake-wire tests.
- Python environment is available locally (Python 3.14.10; Python 3.13.5 is also present as `python3`, without its pip module). Existing project tests have already run; no installation is needed for the current offline source.
- Ghidra/JDK are not available in this seat. The current relevant Mazda reader is Python source and was traced directly.
- `/root/acs-src` is not a Git worktree, so there is no local branch/commit/diff record for the Build 8 changes. The files and test records are the evidence of state.

### KELII — Linux workstation

- Existing ACS repository: `/home/kelii/Projects/automotive-control-solutions`, branch `main`, commit `f7cd5c1`. The 17 audited relevant plan/module/test files match the existing local reference snapshot by SHA-256; no duplicate copy was needed.
- Contains the Mazda PE Python mock/reference, its tests, GM/E-series source/fixtures, Java, and Ghidra 12.2 PUBLIC/headless analyzer. The Ghidra projects are E98/GM only; no PE image, relevant compiled Mazda reader, or raw Mazda capture was found in the scoped records.
- The 15 saved Mazda JSONL files contain 5,334 valid records and no identified raw PDU/request/transmit fields. The bounded ACS/`acs-obd` artifact search found no Mazda PE image/VBF/CAN capture. The KELII J2534 bridge source is an ASCII ELM-face stub with `backend=none`/`NO DATA`, not the deployed tablet's binary VCX path.
- KELII is useful for source/reference work and Ghidra if an applicable binary appears. Its current saved project is not the Build 8 native ACS live reader.

### Dell — Windows/J2534 and commercial-tool host

- Direct read-only inspection verified `C:\ProgramData\VCX\Apps\PASSTHRU\VCXPT32.dll` (111,616 bytes; SHA-256 `53f2c09e398a5be0971936d1d95ae48f6e4753717159fc7b11cb0257374d2e95`) and `J2534Tool.exe` (487,424 bytes; SHA-256 `dbd50902e0e9bd7450609ad441a05bcdcbbe5468acbe4fb81afa98bf4852cab4`). The `WOW6432Node\PassThruSupport.04.04\VXDIAG - J2534` registration points at them/config and advertises CAN/ISO15765. The J2534 tool was not launched.
- Python on PATH is 3.11.15, 64-bit AMD64. `C:\Program Files\dotnet\dotnet.exe` exists; its runtime version/architecture was not collected. The driver registration is in the 32-bit registry branch. Prior HP Tuners PassThru writes are user-reported, so a generic Windows PassThru programming route has been used; the exact binding to this DLL/Nano has not been independently established.
- Justin reports VersaTuner is on the Dell and connects to the Mazda. A read-only Windows uninstall-registry query now reports two `VersaTuner Free` entries at version 26.2.2.0; one DisplayIcon points to `C:\Users\Admin\AppData\Local\Package Cache\{02E2D7B6-D61D-4F46-B579-A87BB7BDFCEE}\VersaTuner.exe`. The two records do not prove two separate installs or a successful current launch. Four common data roots (`AppData\Local\VersaTuner`, `AppData\Roaming\VersaTuner`, `Documents\VersaTuner`, `ProgramData\VersaTuner`) were absent; no files were found in those scoped locations. Other backup locations were not searched. The archived software audit describes Free as logging/DTC and vendor stock backup as occurring during tune installation/programming; do not use that workflow for this read-only build. The user-reported connection and registry install record do not prove raw-image read.
- At the time of the last Windows connected-device query, no VXDIAG/VCX/PassThru name matched. That is a point-in-time enumeration result, not a contradiction of the user's historical use. No Build 8 ACS source checkout or live J2534 read integration on Dell has been verified.

### Inter-device use

There is an authorized read-only SSH route through KELII to inspect Dell metadata, and the KELII source snapshot is already present locally. No current need exists to copy the whole project or duplicate installations. The current native code belongs on Cortana/S9 with the binary VCX adapter. Dell's Windows J2534 DLL cannot be called directly by that Linux process; using Dell as the live transport would require a separately implemented/verified Windows-side ACS client or bridge, which does not exist. Do not build that bridge until the target read method and coverage are known.

Justin has offered Ford, Chevy 4.8, and other vehicle image files for generic tests, but no file paths/hashes have been supplied or inspected here. They can test generic file parsing, byte assembly, manifest, gap detection, and known checksum code; they cannot establish Mazda PE access, protocol, processor, or coverage. Keep their identities and results isolated by controller.

## 4. Exact blockers and what has/has not been attempted

### A. Target read procedure and response behavior — genuine blocker

Requirement: reliable evidence that this exact PE controller supports a particular read-only service/sequence, addressing format, session behavior, response/transfer semantics, and transport addressing. The current `0x7E0/0x7E8` values are diagnostic observations, not independent firmware-transfer proof.

Evidence and attempts: the KELII reader source was traced through identity, `0x10` sessions, candidate `0x27`, `0x35/0x36/0x37`, exit, and finalizer. It hard-codes ALFID `0x44`/four-byte address and length and assumes 2 MiB; its tests use 32 KiB synthetic images and mocks. It uses ASCII ELM-over-TCP, not the S9 binary VCX path, and sends ECUReset `0x11 0x01` in a finalizer. The real scan records have no firmware PDU/capture. Public Mazda material found documents calibration reprogramming, not a raw installed-image read.

Why it remains: none of the source, mock, diagnostic scan, calibration file label, or generic J2534 use proves this target's upload service. No live firmware attempt was made; this is not a failed ECU read.

Alternatives: an already-authorized exact-PE procedure/trace or supported reader documentation. If a documented supported reader abstracts the internal protocol, its exact target applicability and full coverage report could be evidence. A future first controlled read can verify live transfer behavior once the method and access are already supported; do not send speculative services to discover them.

Can Cortana resolve independently? Source/mock and public documentation already available were reviewed. Without an applicable authorized trace/document or supported reader coverage evidence, code cannot safely infer the missing controller behavior.

### B. Authorized access method — genuine blocker

Requirement: an evidenced way to enter whatever state the supported reader requires. This could be a documented default session with no security access; it does not have to be a seed/key sequence. If security access is required, it must be documented and authorized, not guessed.

Evidence and attempts: the native `AccessGrant` and permit gates require a method/source and runtime P2* value. The KELII source tries candidate SecurityAccess keys, but is mock-only and not accepted. Mazda TSB/MMP reflash descriptions do not establish raw-read access. No security request has been sent to the PCM.

Alternatives: exact vendor/official procedure, prior authorized raw PDU trace, or an exact-target reader's documented access/coverage report. The VersaTuner backup feature found in the audit is coupled to tune installation/programming and is outside this read-only assignment.

Can Cortana resolve independently? Not from current diagnostic IDs or generic tools. No attempt to bypass access controls is allowed.

### C. Complete memory scope — genuine blocker

Requirement: authoritative readable regions, addresses, lengths, gaps/exclusions, expected total bytes, and semantics of “complete image”. A calibration file or a file's own size is not full-controller coverage.

Evidence and attempts: the native profile has an empty `regions` list and unknown scope. KELII's 2 MiB is an unverified default; its fixtures are smaller. No PE image or capture was found in the scoped KELII/ACS records. The Mazda TSB's matching F188 string is a reflash calibration label, not a map.

Alternatives: exact supported-reader coverage report or authoritative controller memory map. A vendor family listing alone is not enough unless it specifies the exact PE2G target/revision and the complete read scope.

Can Cortana resolve independently? Not without a valid map/report/source. Do not invent a range.

### D. Production workflow — real implementation gap, not an evidence prerequisite

Requirement: after A–C are established, the native program still needs a controlled workflow to establish live identity/access, read all regions, assemble/export, handle failures, and close the channel without reset/write behavior.

Evidence and attempts: `firmware-status` is the only firmware CLI command. The core exposes `UdsUploadReader.read_region()` and export helpers; the adapter method is permit-gated and fake-wire tested. No production `firmware-read` orchestration exists.

Alternative/resolution: implement the orchestration in ACS after the target evidence exists, with mock tests first; keep the ordinary diagnostic allowlist unchanged. This code work can be done on Cortana without vehicle access.

### E. J2534 device binding — conditional path issue, not the primary read blocker

Requirement: only if the Dell J2534 route is selected, verify this exact Nano/driver/client can be opened by the ACS transport and is suitable for the documented target read method. Generic PassThru use on Ford does not prove Mazda read support.

Evidence: driver/DLL/tool and 04.04 registration are present; user reports prior HP Tuners PassThru programming and VersaTuner Mazda connection; last device enumeration query had no Nano name match; no new J2534 session was attempted. The current S9 route is binary VCX and distinct from the Windows J2534 API.

Alternative: keep S9 binary VCX as the main route and use Dell only if target evidence requires it. A USB-only Nano enumeration could be done later without vehicle connection, but is not required merely to re-prove the user's reported generic PassThru/diagnostic history.

### Not blockers

A physical PCM label, exact board/MCU, prior successful live transfer, controller checksum, restore rehearsal, second physical copy, spare ECU, or catalytic-converter inspection are not blanket prerequisites to preserving a correctly scoped read-only original. Hardware identity is needed only if the supported method/coverage selection depends on it. A parked vehicle and user approval are required for a future controlled live read, not for current offline work.

## 5. What is needed from Justin

Nothing physical is needed now. Do not plug the Nano into the car or Dell just to repeat a scan or prove generic PassThru; the history already reported is useful, though it is not raw-read evidence.

The only potentially useful offline input is the path to any already-existing exact-Mazda VersaTuner raw backup, read log, or coverage report, if one exists. Do not create one by installing a tune or initiating a backup workflow that programs the ECU. Existing Ford/Chevy image paths are optional for generic file-engine tests and are not needed for Mazda acquisition.

For the eventual actual installed-image read, the vehicle must be parked and connected through the selected supported interface, and Justin must approve the prepared controlled procedure/confirm readiness. No PCM removal, extra cable, or runtime is currently required or justified. A specific cable or bench supply would be considered only if the documented read method itself requires it. No additional authorization is needed for offline inspection; no write, erase, reset, or security bypass is authorized.

## 6. Shortest remaining path to an actual verified binary

1. Cortana/S9 and Dell, offline: the uninstall registry was checked and four common VersaTuner data roots were confirmed absent; no app was launched and no file was created. Only inspect another already-known/custom output path if one is available. Output: existing file metadata/hash and provenance, or a scoped “none found.” Independent for known paths; any nonstandard save path is not known.
2. Cortana + KELII + Dell records, offline: obtain an exact-PE authorized raw-read procedure/trace and complete coverage semantics. Prefer an existing vendor document/capture/coverage report; do not infer from mock or model-year marketing. Output: evidence-backed profile fields for protocol, access, CAN addressing, regions, expected length, and scope. Independent: only if such evidence already exists in accessible resources; otherwise external evidence is missing.
3. Cortana/S9 code: implement the production ACS workflow and exact profile using the existing `FirmwareReadPermit`, `UdsUploadReader`, and binary VCX API. Add tests for every supported region/response/error and ensure no writes/reset. Output: a functioning `firmware-read` workflow plus blocked/ready status. Independent: yes, once step 2 exists.
4. Cortana/S9 and Justin: prepare the exact controlled read procedure (services, power requirements, expected duration, abort behavior, what bytes/regions are claimed) and wait for Justin's parked/ready approval. No vehicle connection before this. This step needs Justin's readiness/approval.
5. Selected transport and vehicle: execute one read-only attempt only after all above gates. Output: actual binary plus acquisition manifest. Verify exact byte count, region coverage, transfer counters, file SHA-256, read-back, identity, and metadata. Keep partial results labeled; no ECU writes/erase/reset. This step necessarily requires physical vehicle access unless a valid pre-existing original file is found.
6. Optional separate verification: record ECU checksum and restore compatibility if authoritative methods become available; neither delays preservation of a correctly scoped original.

No PCMflash license or purchase is assumed in this plan. The native ACS path remains the goal.

## 7. Resource and token efficiency

There is no measured token-cost figure available, so no exact cost claim is made. The session did incur avoidable overhead: repeated long document excerpts, one backslash-escaping patch retry, and failed nested SSH quoting attempts for a read-only PE-header probe. User corrections about HP Tuners and VersaTuner were new evidence and justified record updates, but the corrections can be consolidated in one checkpoint/report going forward. No source-code tests were repeated after documentation-only edits.

Use deterministic scripts for file inventories, hash manifests, test counts, profile validation, and report generation. Read only changed source ranges; do not reprint the entire plan or repeat scan inventories. Run focused tests after code patches and the full suite only at meaningful milestones. KELII is appropriate for Python source tracing and Ghidra only when a relevant binary is available; Dell is appropriate for Windows/J2534 device/API work; Cortana/S9 remains the owner of the native ACS code and binary VCX target.

The constitution requires Justin to select models manually and forbids automatic provider/model switching. A smaller model could handle a mechanical code/test task if Justin selects it; no model switch was made for this assessment. Keep protocol interpretation and evidence judgments on the current session rather than spending tokens restating already-audited results.

## Evidence files and sources

- Canonical plan: `/root/hermes-home/ACS-PLAN.md`.
- Native evidence ledger: `/root/acs-src/ACS_BUILD8_MAZDA_READ_EVIDENCE_20261228.md`.
- Build 8 checkpoint: `/root/acs-src/ACS_DIRECT_IMAGE_NEXT_PASS_20261227.md`.
- Scope/identity and prior source audit: `/root/acs-src/MAZDA_BACKUP_SCOPE.md`, `/root/acs-src/ACS_OWNED_SOFTWARE_AUDIT_20261227.md`, `/root/acs-src/ACS_DELL_J2534_EVIDENCE_20261227.md`.
- Current source: `/root/acs-src/src/acs_tuner/firmware_acquisition.py`, `/root/acs-src/src/acs_tuner/backup.py`, `/root/acs-src/src/acs_tuner/cli.py`, `/root/acs-src/specs/mazda_pe_firmware_read_profile.json`, `/root/obd-dash/vcx_adapter.py`.
- Tests: `/root/acs-src/tests/test_firmware_acquisition.py`, `/root/acs-src/tests/test_backup_manifest.py`, `/root/obd-dash/test_vcx_adapter.py`; KELII reference suite at `/root/acs-src/reference/kelii-mazda-pe-20261227/`.
- Mazda TSB 01-024/12 (NHTSA-hosted original PDF): `https://static.nhtsa.gov/odi/tsbs/2012/SB-10097861-2532.pdf`; Mazda Service Info “PCM Reflashing”: `https://www.mazdaserviceinfo.com/pcm-reflashing`. These are calibration/reflash context only, not a raw installed-image procedure.
- VersaTuner official Gen2 BL Mazda3 support: `https://www.versatuner.com/features/mazda-3-skyactiv-g-2-0-gen2`; official FAQ: `https://www.versatuner.com/faq`. These establish vendor features/vehicle scope, not a non-programming complete PE2G read or coverage report.


