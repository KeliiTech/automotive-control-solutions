# ACS — THE PLAN
Written 2026-12-25, Cortana chat, at Justin's order: research first, one plan, then build to the plan. Select builds, each with a procedure, inside one fixed structure. Nothing builds until Justin approves this plan; after approval, each build runs its procedure and passes its proof gate before the next build starts.

Sources: architecture research 2026-12-25 (`~/workspace/research_notes/ecu-tool-architecture-research-20261226-0635/report.md`), Justin's design inputs (`DESIGN-INPUTS.md`, same folder), parked specs (`~/workspace/obd-dash-build/PARKED-SPECS.md`), and tonight's proven work on the 2020 Kia Optima.

**Revised 2026-12-26 by main chat at Justin's order** — §2 now carries the 2026-12-26 stand, and Builds 7–8 (the Mazda PE tune track) are added. This file is the one plan; copies live in the ACS repo on Kelii. Any agent starting ACS work reads this file first. Companion records from 2026-12-26: `~/workspace/research/2026-12-26-mazda3-skyactiv-g-tune-path.md`, `~/workspace/research/2026-12-26-mazda-seed-key-families.md`, `~/workspace/research/2026-12-26-mazda3-skyactiv-tunes-that-exist.md`, `~/workspace/acs-app-build/mazda-pe-readwrite-client-design-20261226.md`, `~/workspace/acs-app-build/speedlink/FIT-CHECK-20261226.md`.

---

## 1. The fixed structure (does not change between builds)

Every proven tool separates the same four layers. ACS is built in these layers, and a build never mixes them:

1. **Transport** — how bytes move. Today: the interchangeable bridge (our Veepeak BLE bridge at 127.0.0.1:35000 is the default; Wi-Fi ELM and custom TCP are the same layer). Later: the J2534 pass-thru joins this layer as a second transport for bulk work. ELM-class bridges are right for request/response reading; J2534 is required for sustained memory transfer (the FORScan/LsDroid split in the research).
2. **Protocol & security** — J1979 modes first, then UDS (ISO 14229). The fences live here: sessions (0x10), seed-key security (0x27), refusals (NRC 0x31 etc.). The tool records every fence it meets — the fence map is part of the product.
3. **Read/write engine** — the code that runs scans, polls, and (later) memory transfers, including a family kernel when a family's flash can only be read through one (PCM Hammer's pattern).
4. **Definitions** — human-readable knowledge as DATA files, never code: PID decoders, the DTC library, per-vehicle records, and later the calibration maps (the XDF/XML pattern from TunerPro/ECUFlash). Knowledge grows by editing data, not by rebuilding the tool.

**Data layer rule (Justin, 2026-12-25):** every vehicle files under its own VIN folder — profile, scans, sessions, modules, research. Nothing mixes between cars. The DTC library is the one global file (definitions are universal); each car's research lives in its own folder.

**Face rule (Justin):** the dashboard is the product. Status always visible, never a frozen screen, compact bridge bar, tabs generated from what the car supports, tap-a-tile detail. The Termux console is a maintenance hatch, never the product.

## 2. Where we stand (2026-12-25, verified live)

- **Live now:** ACS OBD dashboard on the S9 — live tiles (base + learning PIDs), session logging with download, bridge picker, status banner, one-tap ACS Dashboard shortcut; patched open-source bridge (the FFF0 fix); ACS bench CLI untouched in its lane. Proven end-to-end on the 2020 Kia Optima: live data, VIN (after the frame-format fix), ECM/TCM calibration IDs + CVNs, UDS boot software ID, P0043 with researched causes/checks.
- **Parked, specced, not built:** the full-discovery expansion (five rounds of Justin's specs, in PARKED-SPECS.md).
- **Known first step for module work:** capture this ELM clone's headers-on (ATH1) output format — the module discovery depends on it.

### Where we stand — 2026-12-26 (verified, from the day's records)

- **Build 2 PASSED** (Knowledge Pipeline). **Build 3 in progress:** the VCX NANO is wired into the dashboard as a transport and reads the Mazda live — six modules (ECM 7E8, ABS 768, RCM 73F, IPC 728, BCM 72E, SASM 738), live data flowing (verified 2026-12-26 evening, second full scan run). The at-home J2534 unit's identity is still uncaptured (plug it into the Linux, run the staged `~/j2534/capture-usb.sh`).
- **The tune car:** Justin's 2012 Mazda3 (Gen 2 BL), SkyActiv-G 2.0 (PE-VPS), VIN JM1BL1V7XC1631431, ECM cal PE2GEM000PE06020, CVN CDA08E85. Justin confirms the ECU is factory stock (previous owner did looks/exhaust/interior only, no tunes). The car has a racing pipe / downpipe kit (bought that way, brand unrecorded). OPEN FACT: whether a catalytic converter is still in the pipe — settle by looking, never by guessing; it sets the burble heat risk.
- **Justin's rulings for the tune track (2026-12-26):** no paying another company to touch his car (VersaTuner and the rest are reference/spec only, never the path); the stock file is pulled FIRST and never edited — work happens on copies or on a foundation tune; the goal mod is burble (pops/crackles) built safely.
- **The tune market, hunted 2026-12-26:** VersaTuner lists 14 tunes for this exact car (12 Stage 1 variants incl. crackle versions, anti-theft, valet) at Lite $249 / Full $399 — all locked inside their software (their files cannot be opened or imported elsewhere, per their own staff). DRTuned is live for this car ($349–$589; refuses pops/bangs in its own custom tunes). OVTune is dead for Mazda. NO stock or tune file for PE2GEM000PE06020 exists anywhere public — the only PE2G stock file Justin will ever own is the read from his own ECU. The MazdaEdit world (plain .bin files) still starts from reading the customer's own ECU.
- **SpeedLink: acquired, NO FIT for this car.** Repo + v0.8.0-alpha.27 in the ACS library, hash-verified, never run. Its supported list is 13 DISI-turbo calibrations only. It stays as the open reference stack — and its code carried the seed-key algorithm (below).
- **Seed-key (the unlock):** the algorithm is PUBLISHED — Ford KeyGenMkI 24-bit LFSR running with Mazda secrets, found inside SpeedLink's own code. Published Mazda secrets exist for the DISI cars (read + programming). What is NOT published: the PE ECU's own 5-byte secret. Candidates in order: the published Mazda secrets, then the Ford keybag; failing all, the family is invertible — two genuine seed/key pairs recover the secret. Our implementation is proven offline against all 7 published test vectors. Seeds are free (requesting one is not a failed attempt); key attempts are rationed by the design's budget (max 2 per candidate per power cycle, ≥10 s spacing, first NRC 0x36 stops the day; counters persist).
- **Read/write code: BUILT and tested (offline, no vehicle contact).** ACS repo on Kelii, `03_SCRIPTS/modules/acs_mazda_pe/`: seedkey.py, transport.py, mock_ecu.py, read_client.py, write_path.py (gates only — write stays code-disabled), panel_service.py, panel_server.py, panel_web/ (the dashboard tune/read panel). 33 tests, all passing, incl. mock-ECU failure passes (drop → quarantine, CVN flip → quarantine, identity mismatch → zero traffic, lockout accounting). The panel is a complete standalone module in the dashboard's pattern; the live S9 dashboard's source lives only on the tablet, so the panel deploys to the tablet as its own screen (panel_server.py with --vehicle-dir + --mirror-dir; a read ends SINGLE_COPY, never COMPLETE, without the mirror folder).
- **Transport rule for the tune track:** Veepeak BLE bridge carries the small talk (identity, sessions, seed observation, budgeted key attempts). Bulk transfers (the 2 MB read, any write) run WIRED only (NANO USB / J2534-class), in a fresh session with the proven key. No 2 MB over Bluetooth in v1.
- **Still open on this track:** Denso vs Mitsubishi build of Justin's ECU (settles erase/checksum details); the tablet bridge apps' byte-level face check; wired-transport value-for-value proof before the first bulk transfer; bench rehearsal of the full write circle on a spare ECU of this family before the write implementation exists.

## 3. The select builds

### BUILD 1 — Read Baseline (the dashboard, complete)
*Research stages 0–2: identify, enumerate, log. This build is Justin's five spec rounds, executed as ONE build with one procedure — not five patches.*

Procedure:
1. Capture the clone's ATH1 header format; extend the ELM layer to tag every response with its source module.
2. Full Scan, in the half-page Scan Vehicle panel, live line-by-line: Mode 01 support walk + every supported PID decoded (raw kept when no formula), Mode 02 freeze frame, Modes 03/07/0A, Mode 06 all results, Mode 09 all info types per module, UDS F100–F1FF sweep (default session, read-only).
3. Module discovery by functional addressing; per-module records (identity, codes, live set, refusals).
4. Per-vehicle filing live: session logger and scans file into `vehicles/<VIN>/…`; the Optima's existing material migrates in as vehicle file #1.
5. Tab interface generated from the car: Live Data, Graphs, category tabs (Fuel Trim etc.), one tab per module (with its refused/unsupported list — the fence map), Codes (library + Research), Bus Activity (who spoke, when, what — from our own session traffic, limit stated in the panel; the feed has a raw mode showing the actual CAN frames with their IDs next to the plain-language decode — this is the learning surface, see §5).
6. Interaction finish: compact bridge bar; options screen choosing displayed readings while logging keeps everything; tap-a-tile detail (graph + behavior reads: RPM trace; coolant heat-up/cool-down times + averages; throttle stuck-open/closed + percentages; fuel pressures with gauge markers).
7. DTC library seeded (P0043 full entry) + Research button (ticket + search) working.

Proof gate: full scan run on the Optima from Justin's tap on Scan Vehicle; he sees the panel run, the tabs the car produced, and the module cards. Scan file + session log verified in the Optima's folder.
Scope fence: READ-ONLY. No clears, no session control, no security access in this build, on any car.

### BUILD 2 — Knowledge Pipeline (Cortana researches what the tool finds)
Procedure:
1. Research queue becomes a worked queue: a ticket from the dashboard is picked up, researched (definitions, causes, checks, car-specific notes), and the result files back into that car's research folder and enriches the global DTC library.
2. Per-car history view: a car's folder shows what was found across visits (codes seen, when, what research concluded) — the software visibly knows more about every car it has scanned.
3. PID/DID knowledge files grow the same way: an unknown PID or DID that a scan captured raw gets a research ticket; a confirmed decode enters the definitions data file.

Proof gate: P0043's ticket, filed from the dashboard, comes back as a completed research entry in the Optima's folder without Justin relaying anything.

### BUILD 3 — J2534 Transport (the pass-thru joins the bridge layer)
Procedure:
1. The J2534 unit from Justin's photo is identified exactly (vendor, model, driver) and its driver/API path established on the tablet or the Linux.
2. It registers in the bridge picker as another transport ("Pass-thru — J2534"), same interchange rule as the other bridges.
3. Raw-frame access proven: the same identification reads as Build 1 repeated through the pass-thru, plus a bus-activity view fed by real frames (the pass-thru sees traffic the ELM cannot).

Proof gate: Optima identity read through the pass-thru matches the Build 1 record value-for-value.

### BUILD 4 — Bench Read (first bulk memory read, spare ECU only)
*Research stage 5. The E98 is the first family — the ACS pack and scaffold already target it.*

Procedure (bench rules are part of the procedure, from the research):
1. Bench rig: regulated power supply (not a charger; ~13.5–14 V held), spare E98 ECU, the pass-thru, operator present. BenchGuard's three conditions (bench power, spare ECU, operator present) stay the gate in code.
2. Identify the bench ECU (Mode 09 fingerprint) and file it as a vehicle record.
3. Security path for the family: session + seed-key (0x10/0x27) implemented for E98 from the family's known algorithm sources; refusals logged, never forced.
4. Read path: UDS download services (0x34–0x37) where the ECU offers them; otherwise the family kernel route (upload a RAM kernel, PCM Hammer pattern) — chosen by what the ECU answers, recorded either way.
5. Full stock image read out, size + checksum verified, stored in two places, labeled VIN/OS/CAL ID.

Proof gate: a verified, restorable stock image of the bench ECU exists in two places. Nothing has been written to any ECU.

### BUILD 5 — Definitions for One OS (understanding the code)
Procedure:
1. From the Build 4 image: locate the calibration segment; begin the map for that exact OS — tables, scalars, switches — authored as a definition DATA file (XDF-pattern: address, size, axes, conversion), built from disassembly + comparison against any community definitions that exist for the family.
2. The dashboard/ACS gains a calibration view for that OS: the image rendered as named tables with current values (read-only view first).
3. Checksum/CVN handling for the family implemented and proven against the stock image (recompute → matches stock CVN).

Proof gate: Justin opens the calibration view and sees the bench ECU's actual tables, named, with stock values; checksum proof shown.

### BUILD 6 — Write Path (bench only, separately gated)
*Research stage 7. This build does not start on plan approval alone — it needs Justin's separate go, at the bench, when Builds 4–5 are proven.*

Procedure:
1. Recovery first, before any write: the ladder is implemented and rehearsed on the bench ECU (don't unplug/cycle → tool recovery on stable power → rewrite original through the bootloader → bench/boot recovery from the full backup).
2. Checksum correction before every write, automatically.
3. First write is calibration-only (smart write), one parameter changed, on the bench ECU; read back and verify; then a drive-relevant table change, still bench-verified by read-back.
4. Only after bench writes are boring does any in-car write get proposed — as its own decision, per car, with its stock image already on file from a Build 4-class read.

Proof gate: a changed value written to the bench ECU, read back changed, then the stock image restored and verified — the full circle, on the spare, first.

### BUILD 7 — Mazda PE Stock Read (the live tune track; Justin's own car)
*The read/write design and code already exist (see §2, 2026-12-26 stand). This build is the first contact with the real car, in the design's order. Design of record: `~/workspace/acs-app-build/mazda-pe-readwrite-client-design-20261226.md`.*

Procedure:
1. Deploy the panel to the tablet (or run it on Kelii with the tablet as the screen). Battery maintainer on (~13.5–14 V), engine off, key on — the panel cannot measure voltage on this path; the maintainer is the operator's gate.
2. Connect over the Veepeak bridge; identity re-confirm — VIN, cal PE2GEM000PE06020, CVN CDA08E85 — or the session does not start.
3. Seed observation: collect the seeds the ECU hands out (free, no attempts spent). Log them in the car's session record.
4. Candidate keys, in registry order, inside the persisted attempt budget (max 2 per candidate per power cycle, ≥10 s apart; first NRC 0x36 stops the day; NRC 0x37 waited out in full). A candidate that opens security ends this step.
5. If no candidate opens it: stop. The fallback is pair capture (two genuine seed/key pairs recover the secret) — a research task, not more attempts.
6. With security proven, the READ runs wired (NANO USB), fresh session, known key: full 2 MB upload, triple verification (exact size, SHA-256 manifest, post-read cal/CVN re-check against CDA08E85), landing in `vehicles/JM1BL1V7XC1631431/stock/`, read-only. COMPLETE only when two copies exist and verify.
7. Settle the open facts in the same visit if the car allows: Denso vs Mitsubishi (identity data), cat present or not (look at the pipe).

Proof gate: a verified stock original of Justin's Mazda exists in two places, hash + CVN proven, read-only — and nothing has been written to the car.
Scope fence: READ-ONLY on the car. The write path stays code-disabled; no exceptions in this build.

### BUILD 8 — PE Definitions + the Burble Tune (on copies only)
*Starts only after Build 7's proof gate. The original stock file is never edited — every step works on a copy whose hash lineage chains back to the Build 7 original.*

Procedure:
1. Map-finding on the stock copy: locate the calibration segment and identify the tables (no PE2G definitions exist anywhere — this map is authored here, as a definition DATA file per the §1 layer rule). Priority tables for the goal: decel fuel cut behavior and the overrun region of the ignition map.
2. Checksum/CVN handling for this ECU proven against the stock copy (recompute → matches CDA08E85) before any edited file is considered real.
3. The burble build, on a copy: delayed decel fuel cut + ignition retard on overrun, in the mild part-throttle shape the platform's own record supports. The heat rule is stated on the tune: if a stock cat is still in the pipe (Build 7, step 7), the crackle stays mild or does not ship — catalyst substrate melt is the documented failure.
4. The dashboard calibration view renders the copy's tables named, with stock values beside edited values (Build 5's pattern, this OS).
5. Any in-car write of an edited file is Build 6's decision all over again: bench rehearsal on a spare ECU of this family first, then Justin's separate go, per car. It is not part of this build.

Proof gate: Justin opens the calibration view and sees his own car's actual tables, named, stock vs burble values side by side, on a copy — with the checksum proof shown and the stock original untouched.

## 4. Standing rules for every build

- Read-only until a build's procedure says otherwise; a build's scope fence is part of its procedure.
- Every build ends with evidence Justin can see (a tap he makes, a file he can open, a value that changed) — never a claim.
- Definitions and knowledge land as data files; if a build needs a code change to hold new knowledge, the build is wrong.
- The work car rule stands: other people's/employer's vehicles get look-in only, at the depth Justin sets per car. Coding work happens on Justin's own cars and bench ECUs.
- One build at a time, in order. A new idea parks in DESIGN-INPUTS.md until the current build closes.

## 5. Learning track (Jason's input, 2026-12-25)

Jason's ruling on his side: learn CAN bus first — how the vehicle talks — because the comms system understood first makes everything later easier. The plan already runs in that order (transport, then protocol, then engine, then definitions); the same order is the study order. Two concrete consequences inside the builds above, no extra build:

- Build 1's Bus Activity feed carries the raw mode (frames + IDs + decode side by side), so every scan doubles as a CAN lesson on a real car.
- Build 3's pass-thru widens the raw view to traffic the ELM cannot see; Build 4's bench is where CAN gets hands-on (a bench ECU can be watched talking with nothing else on the bus).

Jason's Udemy coursework is his own track; the tool's job is to give him real frames to point it at.
