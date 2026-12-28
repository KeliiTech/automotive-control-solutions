# ACS Build 8 Session Checkpoint

Date: 2026-12-28 UTC
Owner seat: Cortana / ACS project
Use this file to resume in a new chat without restarting completed research or tests.

## Current decision state

Build 7 offline acquisition foundation is complete. Build 8 remains active and incomplete. The objective is still an actual, complete, verified binary from the installed Mazda PCM through native ACS. No such image has been acquired. No Build 8 firmware request has been sent. Do not claim readiness for a vehicle read.

No ECU write, erase, programming, reset, security request, purchase, install, or vehicle connection was performed in the latest documentation/checkpoint work. The ordinary S9 diagnostic scan is existing read-only diagnostic evidence, not a firmware image.

## Target evidence

Verified from the saved Mazda diagnostic record and scan:

- 2012 Mazda3 Gen 2 BL, Skyactiv-G 2.0 application; VIN `JM1BL1V7XC1631431`.
- ECM CALID `PE2GEM000PE06020`; CVN `CDA08E85`.
- F111 `PE07-188K1-A`; F112 `PE2G-18881-M`; F113 `PE2G-18881-L`; F188 `PE2G-188K2-M`.
- Latest preserved ACS scan confirmed identity and six modules; it did not perform memory transfer.
- Mazda TSB 01-024/12 connects the matching F188 string to a reprogramming calibration label for some 2012 Mazda3 2.0L FED/manual applications. It does not prove the physical installed PCM part number or a raw memory map.

Inferred only: catalog evidence suggests a Mitsubishi E.G.I. PE2G service family for a Federal/Canada manual application. Exact installed hardware supplier/suffix, processor/MCU, board revision, flash architecture, and memory geometry remain unknown.

Unknown: whether this exact PCM supports UDS `0x35/0x36/0x37`; accepted addressing format and CAN IDs for a firmware transfer; required authorized session/access state; response and block behavior; readable flash/EEPROM/NVRAM/boot regions; exclusions; expected byte count; and full-image definition. `0x7E0/0x7E8` are observed in diagnostic context, not verified transfer IDs.

## ACS implementation status

- `/root/acs-src/src/acs_tuner/firmware_acquisition.py`: real generic, fail-closed UDS upload mechanics, tested offline. Includes `encode_request_upload`, response parsing, `FirmwareReadProfile`, `AccessGrant`, `FirmwareReadPermit`, `UdsUploadReader.read_region()`, image assembly, and create-only image/manifest export/read-back.
- `/root/obd-dash/vcx_adapter.py::VcxElmSession.firmware_read_exchange()`: dedicated permit-gated method over the existing binary VCX link; tested with fake wire only. Normal diagnostic allowlist remains unchanged.
- `/root/acs-src/specs/mazda_pe_firmware_read_profile.json`: candidate with identity but no target-support evidence, access method/source, memory regions, image size, or coverage evidence.
- `/root/acs-src/src/acs_tuner/cli.py::cmd_firmware_status()`: offline blocker report only. No production `firmware-read` command or all-region acquisition orchestration exists.
- `/root/acs-src/src/acs_tuner/backup.py`: generic offline local-file manifest/archive/verify; cannot read an ECU or promote caller-declared ranges to full coverage.
- Mazda checksum and restore compatibility are unknown/not implemented; they are separate from the first properly scoped read-only artifact and are not read gates.
- KELII's Mazda Python reader is a mock/reference only. Its ASCII ELM transport, candidate security attempts, reset finalizer, four-byte ALFID `0x44`, and 2 MiB default are not target evidence and were not imported into the native path.

Latest recorded test evidence: full ACS suite 50 passed in 16.23s; VCX adapter 12 passed; KELII Mazda reference 33/33; `compileall` passed. All are offline fixtures/software tests, not live firmware proof. Do not rerun unchanged tests just for a new chat.

## Device state

Cortana/S9 seat:

- Active code: `/root/acs-src` and `/root/obd-dash`.
- Existing Nano binary VCX path is live-verified for diagnostics only.
- Python 3.14.10 and Python 3.13.5 are present; no additional runtime is needed for current offline code. Local `/root/acs-src` is not a Git worktree.

Kelii:

- Existing repo `/home/kelii/Projects/automotive-control-solutions`, branch `main`, commit `f7cd5c1`.
- Ghidra 12.2 PUBLIC and Java are installed, but existing Ghidra projects are GM E98 only; no Mazda PE binary/capture was found in the scoped records.
- 15 saved Mazda JSONL files contain 5,334 valid records but no identified raw/PDU/request/transmit fields. Scoped search found no Mazda PE image/VBF/CAN capture.
- Its separate J2534 source is an ASCII ELM stub (`backend=none`/`NO DATA`), not the S9 binary VCX path.

Dell:

- Verified Windows J2534 files: `C:\ProgramData\VCX\Apps\PASSTHRU\VCXPT32.dll` and `J2534Tool.exe`; registered `WOW6432Node\PassThruSupport.04.04\VXDIAG - J2534`, advertising CAN/ISO15765. File hashes are recorded in the evidence ledger.
- Python 3.11.15 64-bit AMD64. `C:\Program Files\dotnet\dotnet.exe` exists; runtime version not collected.
- User-reported past HP Tuners PassThru ECM/Ford BCM programming and VersaTuner-to-Mazda connection are not proof of Mazda raw-read support.
- Windows uninstall registry reports VersaTuner Free 26.2.2.0. Four common VersaTuner data roots were absent; no files were found there. Other save paths remain unsearched. No VersaTuner/J2534 tool was launched for this checkpoint.
- Last connected-device query had no VXDIAG/VCX/PassThru name match; this is point-in-time state, not proof the device is unavailable.

No Build 8 ACS checkout or live J2534 bridge on Dell is confirmed. The current native implementation remains on Cortana/S9; do not copy/duplicate the whole project. User has offered Ford/Chevy/other image files, but no paths/hashes have been supplied; they could test generic file/assembly/checksum tooling, not Mazda protocol or coverage.

## Remaining blockers and shortest path

1. Exact authorized PE read procedure and response behavior are missing. Need applicable documentation, an already-authorized transfer trace, or a supported reader's exact-target evidence. Do not infer a session, security method, addressing format, or `0x35/0x36/0x37` support from mocks.
2. Authorized access state is missing. It might be a documented default session with no security; prove it rather than guess keys or bypass.
3. Full memory coverage is missing. Need exact regions, lengths, exclusions, expected bytes, and complete-image semantics from an authoritative map or exact supported-reader report. Do not assume 2 MiB.
4. After 1–3, build a mock-tested production ACS workflow/CLI that binds live identity and access, reads every approved region, assembles the image, and exports the create-only original/manifest. This is offline code work once evidence exists.
5. Then prepare a controlled read-only procedure for owner approval and vehicle-ready confirmation. A physical vehicle connection is eventually required unless a valid pre-existing original is found. Nano-to-Dell is not needed now; use it only if the documented read method requires the Windows J2534 path.
6. Verify actual bytes, coverage, block integrity, expected length, SHA-256/read-back, and metadata. No write, erase, reset, or programming.

Not blanket prerequisites: physical PCM label/MCU, prior live transfer, controller checksum, restore rehearsal, second copy, spare ECU, write bench, or catalytic-converter inspection. Ask for hardware detail only if a supported read profile depends on it.

## Primary resume files

- Canonical plan: `/root/hermes-home/ACS-PLAN.md`.
- Current evidence ledger: `/root/acs-src/ACS_BUILD8_MAZDA_READ_EVIDENCE_20261228.md`.
- Full engineering assessment: `/root/acs-src/ACS_ENGINEERING_ASSESSMENT_20261228.md`.
- Current checkpoint/history: `/root/acs-src/ACS_DIRECT_IMAGE_NEXT_PASS_20261227.md`.
- Dell evidence: `/root/acs-src/ACS_DELL_J2534_EVIDENCE_20261227.md`.
- Owned-software audit: `/root/acs-src/ACS_OWNED_SOFTWARE_AUDIT_20261227.md`.
- Probe/fallback history: `/root/acs-src/ACS_PROBE_FALLBACK_20261227.md`.
- Mazda hardware research: `/root/acs-src/MAZDA_PE_HARDWARE_RESEARCH_20261227.md`.
- Offline scope: `/root/acs-src/MAZDA_BACKUP_SCOPE.md` and `/root/obd-dash/ACS_BACKUP_SCOPE_20261226.md`.
- Native source and tests are listed above.

Resume from this state. Do not restart scans/research, do not change model automatically, and do not request a vehicle connection until exact method/access/coverage and the controlled procedure are ready. The owner will select the next model/session manually.
## 2026-12-28 12:25 UTC — implementation delta (supersedes CLI absence above)

Native firmware-read now executes two-region offline simulation, permit-bound collection, progress, deadline checks, interrupted receipt, assembly and create-only export. Live mode explicitly blocked. No hardware, original or new target evidence. Fixture receipts/simulation-gAcFaiQq/sim.bin 20 bytes SHA256 17149463707426e0fbefd1a9f5d0c8d4097622184322bb75bd4d14256e76616d independently checked. Use PYTHONPATH=src:tests:/root/obd-dash .venv/bin/python -m pytest tests/ -q (56 passed 16.83s); global interpreter lacks pytest. VCX unittest 12 passed. AWS SHARED-FOUNDATION handoff staging-acs8-cli-20261228-1225. Remaining: native transport/provider integration, real access/map evidence, approvals and vehicle proof. CLI baseline b770c1f4cd5e6009856df4dce45daa931210b3b149d88c00fe63bca0662c8272; core baseline 92f15e41366e2727176737bdb46f944e5830fcb4198f37c03c97101c0f375a53. Milestone hashes:

1e008819d79d5a753f51c6ecb777a7e160eb11d38dce7e6c063ffc881150b8d3  src/acs_tuner/firmware_acquisition.py
dcec57e3446336405c81c981ba3f747fa04fb4f946ef253e6178ab6bdc0b9d4f  src/acs_tuner/acquisition.py
2f6ba77896c4c200397cbdc478874bb622d16bbf58d5b9711b4f4d062891f151  src/acs_tuner/acquisition_sim.py
9ca88245be3edb7ec40a6d79f35e714491595090c33beeb155bbf6b063ff1e7f  src/acs_tuner/cli.py
974c9ed116a0a7bdf79ef4524b0f1917a17777459b84ba65a02adf6c81734ca7  tests/test_acquisition.py

## 2026-12-28 12:29 UTC — RPC fixture and status panel integrated

Read-only via Kelii: Dell C:\Users\Admin\acs_app_build\09_TUNER located; inventory at inspection: 5 matching, 6 divergent, 12 Cortana-only. No corresponding Kelii directories. Verified driver PE 014C, registered hash, x86 PowerShell/Add-Type. No remote writes. No authoritative ABI header located. Local windows/j2534 files are fixture-only, not deployed or tested on Windows. Confirm write scope for new fixture files before staging; do not overwrite Dell work. No driver or vehicle access.

Shared run now accepts exact local and Dell RPC fixture classes only. Local pipe peer through runner/export passed. Dashboard GET /api/firmware/status and page panel support simulation digest and stale suppression. .venv/bin/python -m pytest tests/ -q: 59 passed, 10 subtests passed in 18.13s. python3 -B -m unittest test_acquisition_panel: 5 passed. No live dashboard launch. Mazda gates unchanged.

b69b1e154837bd24e8dec027bd742cd40506158d3d336b44791dc79c78611938  src/acs_tuner/acquisition.py
55bbdcf56a948b4d06ea366ac79a5245808f46465d20eefdc928a9d03a74c8cb  src/acs_tuner/acquisition_j2534.py

## 12:47 UTC — Dell x86 interop and independent verification

Justin authorized create-only Windows backend deployment and offline tests, not device access. Local windows/j2534/Binding.cs and BindingTest.cs → Dell C:\Users\Admin\acs_app_build\09_TUNER\windows\acs-binding-20261228 as Binding-v1.cs and BindingTest.cs. SHA256 11d9f326f571e2464355e898e0e47eecfee9325dc8eb84eb86bd61b052accde8 and b57dc6097cd2fca760f6ffb93a1073cba99d07167a9fb7d32ca7fedfc0f1693c verified locally and remotely. First unversioned Binding.cs stream timed out, locked on inspection; do not use, delete or overwrite it. Bounded create-only transfer succeeded. x86 PowerShell Add-Type -Path Binding-v1.cs,BindingTest.cs; [AcsOffline.Check]::Run() passed on Dell. Static export name checks (8), managed 4152-byte layout, simulated lifecycle, faults and malformed responses. No DLL load, live API calls or device. Private native constructor remains inaccessible; no firmware command exposed. Matching exports do not verify calling semantics. Test Identify is synthetic PID 0C only, not controller identity.

src/acs_tuner/acquisition_verify.py, acquisition.py, cli.py, tests/test_acquisition_verify.py: 13 focused passes. firmware-verify validated prior 20-byte fixture and both region hashes; --restart-from requires interrupted local fixture receipt, fresh destination, never replays a controller request. AWS staging-acs8-interop-20261228-1247. Scheduled notice update was not saved; gateway reported stopped. No ignition instructions authorized.

## 12:49 UTC — binary VCX offline CLI

Integrated acquisition_vcx.VcxFixture in shared runner, CLI and verifier. CLI --mode simulate --transport vcx produced receipts/vcx-replay-gtDHXCnl/sim.bin; firmware-verify confirmed two regions, six accepted blocks in receipt, 20 synthetic bytes with matching previous simulation SHA-256. 24 tests passed across test_acquisition_vcx.py, test_acquisition_verify.py and test_acquisition.py. No live path enabled. ACS_BUILD8_PE_DELTA_20261228.md excludes the EcuTek map example as proof of exact PE acquisition; no qualifying new procedure or map.

## 12:53 UTC — consolidated milestone

See /root/acs-src/ACS_BUILD8_MORNING.md. Dell ACS_DellFixture_B8_20261228 C# worker deployed create-only and verified via real CLI --mode simulate --transport j2534. receipts/dell-rpc-WwkrfQUE/sim.bin passed firmware-verify and sha256sum. Full regression 78 passed, 10 subtests passed, compileall OK. No native hardware calls. firmware-status still exits 3. AWS handoff staging-acs8-morning-20261228-1253, receipt seat-cortana-03ec6c80601a24e164eb1def.

## 2026-12-28 — physical tablet adapter confirmation

Owner confirmed Nano on S9+. USB 1a86:55d3 active. First GetInfo timed out; with 0.5 s bridge settle and 4 s response budget a single restricted GetInfo on 127.0.0.1:35002 returned 73 wire bytes and valid 64-byte identification containing VCX-NANO and VCXA.BIN. No channel open, vehicle command or firmware read. This confirms tablet device communication, not vehicle power conditions or Windows J2534 device access. Dell driver-only CLI receipt receipts/native-VSlRXAD9/driver-recheck.json: 32-bit actual DLL loaded, ten exports, native GetLastError succeeded, no device opened. 8 native tests passed. Passive diagnostic capture in /root/obd-dash/vcx_capture.py and vcx_adapter.py remains default off; 16 capture/adapter tests passed. See ACS_J2534_PRIMARY_EVIDENCE.md and ACS_PE_SUPPORTED_READ_DELTA.md. Mazda gates unchanged.

## 13:20 UTC — installed CLI tablet validation

src/acs_tuner/tablet_evidence.py and cli.py now provide vcx-check --receipt NEW_PATH and capture-verify DIRECTORY. tests/test_tablet_evidence.py covers frame parsing, closed connection, no retransmission, receipt collision, redaction, empty/tampered captures. Real S9+ vcx-check: receipts/tablet-2a0RL1na/getinfo.json SHA256 fc3931acfc177c7956cc824450db94e300966fccc69216dd9adc2f70dacb3416; 73 bytes, checksum valid, 64 info bytes, VCX-NANO / VCXA.BIN, 3 ms after 500 ms settle. No channel. Capture audit checks existing recorded PDUs and does not prove completeness, authenticity or firmware support. Full pytest 92 passed, 10 subtests passed in 19.81s; compileall passed. No authorization to open a vehicle channel. Remaining Dell device version check requires moving Nano to Dell, disconnected from OBD. Do not conflate tablet GetInfo with Windows driver device binding.

