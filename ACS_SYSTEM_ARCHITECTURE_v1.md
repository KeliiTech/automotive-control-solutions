# ACS_SYSTEM_ARCHITECTURE_v1
**Automotive Control Solutions — Universal Automotive Intelligence Architecture**
Phase 3 design · Date: 2026-06-10 · Status: **Architecture design only** (no implementation, no installs, no firmware/RE work)

> Scope rules honored: no software installed, no firmware modified, no proprietary tool reverse-engineered,
> no vehicle-specific facts assumed. Seed data = evidence discovered in Phase 1 + the confirmed MPVI device below.

---

## 0. The core problem & the answer

**Problem.** Support *any* vehicle, *any* ECU family, *any* protocol, *any* tuning tool, *any* firmware
architecture — and never have to redesign the system when the next one appears.

**Answer (one sentence).** Keep a small, vendor-neutral **canonical knowledge core** (a typed knowledge
graph + content-addressed asset store + evidence ledger) and push every vendor-specific detail to the
edges as **pluggable adapters** that translate the outside world *into* the canonical model.

The core never learns about "HP Tuners" or "PowerPC" directly. It only knows **Entities, Edges, Assets,
Evidence, and Confidence**. New tools/formats/protocols/interfaces arrive as *data + adapters*, not as
code changes to the core. This is the single property that prevents a future redesign.

```
            ADAPTERS (replaceable)        CANONICAL CORE (stable)        SURFACES (replaceable)
   ┌───────────────────────────┐   ┌──────────────────────────────┐   ┌─────────────────────┐
   │ tool adapters  (hpt,forscan│   │  Knowledge Graph (entities + │   │ Unified Query UI     │
   │ toad, winols, efilive…)    │──▶│  edges, all typed)           │──▶│ Mechanic console     │
   │ format adapters (.hpt .bin │   │  Asset Store (SHA-256, RO)   │   │ Reports / exports    │
   │  .a2l .ols .xdf .hpl…)     │   │  Evidence Ledger + Confidence│   │ API for future apps  │
   │ protocol adapters (uds,can,│◀──│  Identity / ID registry      │◀──│ (one interface above │
   │  obdii, kwp, j1939…)       │   │  Ontology / schemas          │   │  all five "brains")  │
   │ interface adapters (MPVI,  │   └──────────────────────────────┘   └─────────────────────┘
   │  J2534, VCX, Mongoose, CAN)│                  ▲
   └───────────────────────────┘                  │
                                          Validation Officer gate
                                   (evidence + confidence on every write)
```

**Mermaid (logical layers):**
```mermaid
flowchart TB
  subgraph L1[Acquisition / Adapter Layer — replaceable]
    TA[Tool adapters] ; FA[Format adapters] ; PA[Protocol adapters] ; IA[Interface adapters]
  end
  subgraph L2[Canonical Knowledge Core — stable]
    KG[(Knowledge Graph)] ; AS[(Asset Store SHA-256)] ; EL[(Evidence Ledger)] ; ID[(ID Registry)] ; ON[Ontology/Schemas]
  end
  subgraph L3[Intelligence / Correlation Layer — the 'brains']
    AR[Archivist] ; FW[Firmware Analyst] ; CAL[Calibration Analyst] ; TL[Tool Analyst]
    DG[Diagnostic Analyst] ; VH[Vehicle Analyst] ; RD[Research Director] ; VO[Validation Officer]
  end
  subgraph L4[Presentation Layer — replaceable]
    UI[Unified console] ; RP[Reports/Exports] ; API[Programmatic API]
  end
  L1 --> L2 --> L3 --> L4
  VO -. gates writes .-> L2
```

**Design invariants (never violated):**
1. The core stores **typed entities + typed edges**; adding a new type is additive, never a migration of old data.
2. Every entity/edge carries **provenance + confidence** (`CONFIRMED/LIKELY/POSSIBLE/UNKNOWN`).
3. **Assets are immutable** (content-addressed, read-only originals); analysis lives in separate derived records.
4. Vendor knowledge lives in **data (manifests) + adapters**, never hardcoded in the core.
5. Canonical units & enums (SI + controlled vocabularies); adapters convert vendor units at the boundary.

---

## SECTION 1 — ACS DIVISIONS (the "brains")

Eight divisions. Each is a **module/agent** with a contract: it reads the graph, does one job, writes
back evidence-tagged nodes. They never write raw vendor data directly — they write *canonical* records,
gated by the Validation Officer.

| # | Division | Inputs | Outputs | Core responsibility | Knowledge it must hold |
|---|----------|--------|---------|---------------------|------------------------|
| 1 | **Archivist** | Raw files, drives, exports, screenshots | `Asset` nodes (hashed), provenance, dedupe map | Discover, hash, classify, preserve, deduplicate, never lose an original | File signatures, storage layout, hashing, dedupe heuristics |
| 2 | **Firmware Analyst** | Raw flash/`.bin`, processor manuals | `FirmwareImage`, `MemoryRegion`, code/vector findings | Map firmware structure *only when a raw image exists* | Processor ISAs, memory maps, vectors, compilers, ELF/SREC layout |
| 3 | **Calibration Analyst** | `.hpt/.ols/.a2l/.xdf/.bin`, logs | `CalibrationSet`, `Map`/`Axis` *candidates*, scaling | Identify calibration regions, axes, conversions — as candidates with evidence | Map/axis structures, interpolation, scaling, ASAP2/DAMOS concepts |
| 4 | **Tool Analyst** | Tool installers, file formats, docs | `Tool` capability manifests, format support matrix | Model what each tool *can/can't* do and which files it speaks | Tool capabilities, formats, licensing, supported controllers |
| 5 | **Diagnostic Analyst** | OBD/CAN/UDS logs, DTCs, scan exports | `DiagSession`, decoded DTC/PID/freeze-frame | Interpret diagnostic data into canonical findings | OBD-II/UDS/KWP/J1939 services, DTC/PID dictionaries |
| 6 | **Vehicle Analyst** | VIN/RPO, build sheets, manuals | `VehicleConfig`, controller roster per build | Resolve a real vehicle into its powertrain + controller set | VIN/RPO decoding, platform/option knowledge, build variance |
| 7 | **Research Director** | Knowledge gaps, official sources | Research tasks, sourced references, priorities | Decide what to learn next; pull **official** sources first | Source hierarchy, document provenance, gap analysis |
| 8 | **Validation Officer** | Every proposed node/edge | Approve/reject + confidence label | Enforce evidence rules; **no unsourced fact enters the graph** | The ACS validation standard (below) |

Inter-division rule: a division may **propose** edges into another's domain (e.g., Tool Analyst proposes
"tool X supports ECU family Y"), but the **owning** division + Validation Officer must confirm before it
becomes `CONFIRMED`. Cross-division proposals are how correlation happens.

---

## SECTION 2 — VEHICLE KNOWLEDGE MODEL

Modeled as a graph, not a flat table, because the real relationships are **many-to-many** (one controller
spans many vehicles; one vehicle has many controllers; swaps break the OEM mapping).

**Entities & IDs**
```
Manufacturer     id: mfr:<slug>                      e.g. mfr:gm, mfr:ford
Model            id: model:<mfr>.<slug>              e.g. model:ford.f250
ModelYear        id: my:<model>.<year>               e.g. my:ford.f250.1999
VehicleConfig    id: cfg:<my>.<powertrain-hash>      a specific build (engine+trans+controllers)
Engine           id: eng:<mfr>.<family>.<disp>       e.g. eng:gm.ls.4_8l   (attrs, no assumed RPO)
Transmission     id: trans:<mfr>.<code>
ControllerInstance id: ecu:<vin-or-asset-hash>       a physical/observed module
VehicleInstance  id: vin:<VIN>                        an actual vehicle (optional, when known)
```

**Edges**
```
Model        --made_by-->        Manufacturer
ModelYear    --year_of-->        Model
VehicleConfig--config_of-->      ModelYear
VehicleConfig--has_engine-->     Engine
VehicleConfig--has_trans-->      Transmission
VehicleConfig--has_controller--> ControllerInstance   (role: ECM|TCM|BCM|ABS|…)
ControllerInstance--instance_of--> ECU_Family          (Section 3)
ControllerInstance--runs-->       FirmwareImage
FirmwareImage--contains-->        CalibrationSet
VehicleInstance--is_config-->     VehicleConfig
VehicleInstance--swapped: true    (flag + note when build ≠ OEM, e.g. LS-into-F250)
```

**Why this survives swaps & oddballs:** the LS-4.8-in-F-250 project is just a `VehicleConfig` whose
`has_engine` points to a GM engine while `config_of` points to a Ford `ModelYear`, with `swapped:true`.
No schema change. The **controller** is its own node; if it's a GM controller in a Ford chassis, the edges
say exactly that. *(Per evidence rules, this example's actual ECU stays `UNKNOWN` until the module is read.)*

**Storage v1 (file-based):** one YAML file per entity under `05_KNOWLEDGE_BASE/vehicle_library/`, with
edges either inline (`relationships:` block) or in a sibling `_edges.yaml`. Logical model = graph; physical
model = files now, migratable to a graph DB (e.g., SQLite+edges, or Neo4j) later with zero ontology change.

---

## SECTION 3 — ECU KNOWLEDGE MODEL

```
ECU_Family       id: ecu_family:<slug>        e.g. ecu_family:gm.e38 (only when evidence supports it)
Processor        id: cpu:<vendor>.<part>      e.g. cpu:nxp.mpc56xx.e200z7   (e200z7 = evidence on disk)
Architecture     id: isa:<name>               e.g. isa:powerpc.vle, isa:tricore, isa:arm, isa:renesas_rh850
MemoryRegion     id: mem:<ecu_family>.<name>  {kind: flash|ram|eeprom|cal, start, size, endianness}
```

**Per ECU_Family record (schema):**
```yaml
id: ecu_family:<slug>
display_name: <string>
processor: cpu:<...>            # edge: uses_processor
architecture: isa:<...>         # edge: built_on
memory_layout:                  # list of MemoryRegion (each evidence-tagged)
  - { kind: flash, start: 0x?, size: 0x?, endianness: big|little, confidence: UNKNOWN }
protocols: [ proto:uds, proto:can ]      # edges: speaks
known_tools:  [ tool:hptuners.vcm_suite ] # edges: supported_by  (from Tool Analyst)
known_calibrations: [ calset:* ]          # edges: has_known_cal
evidence: [ ev:* ]              # every non-trivial field cites the ledger
confidence: CONFIRMED|LIKELY|POSSIBLE|UNKNOWN
```

**Edges**
```
ECU_Family --uses_processor--> Processor --implements--> Architecture
ECU_Family --has_region-->     MemoryRegion
ECU_Family --speaks-->         Protocol
ECU_Family --supported_by-->   Tool
ECU_Family --has_known_cal-->  CalibrationSet
```

**Evidence note (Phase 1):** the only processor manual on disk is the **e200z7 (PowerPC VLE)** reference —
so `cpu:nxp.mpc56xx.e200z7` and `isa:powerpc.vle` are seedable as **reference nodes**. They are **NOT**
linked to the F-250 controller until that module is identified. Architecture, never assumption.

---

## SECTION 4 — PROTOCOL KNOWLEDGE MODEL

A protocol node describes a **layered capability**, not a vehicle fact. ACS needs, per protocol, enough to
*interpret data* and *reason about what a tool/interface can reach* — never to bypass security.

**Schema (`protocol_library/`):**
```yaml
id: proto:<slug>            # proto:obdii, proto:can, proto:canfd, proto:uds, proto:kwp2000, proto:j1939
layer_model:               # which OSI-ish layers it occupies
  physical:   <e.g. CAN 2-wire / K-line>
  datalink:   <e.g. ISO 11898-2; CAN-FD>
  transport:  <e.g. ISO-TP 15765-2>
  application:<e.g. ISO 14229 UDS services / SAE J1979 PIDs>
addressing:  <11/29-bit CAN IDs, functional/physical, source/target>
speeds:      [ 500k, 250k, CAN-FD data phase … ]
services:    [ list of service IDs / modes ACS can DECODE ]   # interpretation only
identifiers: { dtc_format: <…>, pid_dictionary: ref, did_dictionary: ref }
security:    { has_seed_key: true/false }   # METADATA ONLY — ACS does not implement bypass
standards:   [ ISO 14229, ISO 15765, SAE J1979, SAE J1939, ISO 14230 ]   # official sources
applies_to:  [ ecu_family:* ]   # edge: spoken_by   (evidence-tagged)
```

**What ACS must know per protocol (summary table):**

| Protocol | Lives at | ACS must decode | Key dictionaries |
|----------|----------|-----------------|------------------|
| OBD-II | App over CAN/K-line | Modes 01–0A, generic PIDs, DTCs | J1979 PID + DTC tables |
| CAN / CAN-FD | Data-link/transport | Frame IDs, ISO-TP reassembly | (bus DBC if available) |
| UDS (14229) | Application | DIDs, DTC services (19), read-by-ID (22), routine (31) | DID/DTC catalogs |
| KWP2000 | Application (K-line/CAN) | Service IDs, ECU identification | KWP service map |
| J1939 | Heavy-duty CAN | PGNs, SPNs, SA/DA | PGN/SPN catalog |
| OEM protocols | varies | modeled as `proto:oem.<mfr>.<name>` | per-OEM, evidence-only |

Protocols are added as **new nodes** — the model never changes shape for a new protocol.

---

## SECTION 5 — TOOL KNOWLEDGE MODEL

Each tool is described by a **capability manifest** (data, not code). The Tool Analyst maintains them.
Reasoning ("which tool can open this file / reach this ECU?") runs over manifests, so new tools need only a
new manifest.

**Manifest schema (`tool_library/<tool>.yaml`):**
```yaml
id: tool:<vendor>.<product>
display_name: <string>
class: [ tuning | diagnostics | bench_flash | disassembler | service_info ]
license: { owned: true|false, evidence: ev:* }
capabilities:   [ read_cal, write_cal, datalog, dtc_read, dtc_clear, bench_read, full_flash, map_edit, disassemble ]
limitations:    [ free-text + structured flags, e.g. "no bench mode", "license-locked to VIN count" ]
file_formats:
  reads:  [ fmt:hpt, fmt:hpl ]
  writes: [ fmt:hpt ]
supported_controllers: [ ecu_family:* ]     # edge: supports  (evidence-tagged, may be UNKNOWN)
supported_vehicles:    [ model:* | "broad: GM/Ford/…" ]
interfaces:            [ iface:hptuners.mpvi ]   # which hardware it drives
install_media:         [ asset:<sha256> ]        # local installer if present
source_official:       <vendor URL>
evidence: [ ev:* ]
confidence: CONFIRMED|LIKELY|POSSIBLE|UNKNOWN
```

**Seed manifests from Phase 1 evidence (installers on disk; none installed):**

| Tool | class | reads/writes | install media | Evidence |
|------|-------|--------------|---------------|----------|
| `tool:hptuners.vcm_suite` | tuning+diag | `.hpt`,`.hpl` | `VCM Suite.msi` (F:/J:) | CONFIRMED installer; order PDF → license LIKELY |
| `tool:forscan` | diagnostics | Ford/Mazda CAN/UDS | `FORScanSetup2.3.60` (F:) | CONFIRMED installer |
| `tool:toad` | diagnostics | generic OBD-II | `TOAD-Scan-Customer-*.exe` | CONFIRMED installer |
| `tool:winols` | cal/map disc. | `.ols`,`.bin`,`.a2l`,damos | — (not present) | MISSING |
| `tool:efilive` | tuning | GM/Cummins | — (not present) | MISSING |
| `tool:ghidra` | disassembler | `.bin`/ELF, PPC-VLE | — (not present) | MISSING |

ACS **models** these tools and **ingests their outputs**; it does **not** reverse-engineer or wrap them.

---

## SECTION 6 — FILE KNOWLEDGE MODEL

Every file becomes an immutable `Asset` plus a `FileClassification`. Classification is a pipeline, and
**confidence is mandatory** because extensions lie (Phase 1 proved this: `.mod`, `.bin`, `.hex` were mostly
non-automotive).

**Classification pipeline:**
```
1. Hash (SHA-256)             → content identity + dedupe
2. Magic/signature sniff      → e.g. "HPT " 48 50 54 20  (trust over extension)
3. Extension + size heuristic → corroborate
4. Provenance                 → path, source channel (e.g. Telegram), sibling files
5. Entropy probe             → compressed/encrypted vs plaintext (non-destructive)
6. Entity linking            → propose edges to vehicle/ECU/tool
7. Confidence label          → CONFIRMED only if signature+context agree
```

**Format reference (how ACS classifies & indexes each):**

| Ext | Canonical `fmt:` | Class | Primary tool | Index keys | Notes |
|-----|------------------|-------|--------------|-----------|-------|
| `.bin` | fmt:bin | raw firmware/cal | winols/ghidra | size, endianness?, region map | **gate by context** — huge false-positive rate |
| `.hex`/`.s19`/`.mot` | fmt:srec / fmt:ihex | raw firmware (text) | bench tools | record type, address range | beware 3D-printer `.hex` |
| `.hpt` | fmt:hpt | calibration (HP Tuners) | vcm_suite | "HPT " magic, compressed | proprietary container |
| `.hpl` | fmt:hpl | datalog (HP Tuners) | vcm_scanner | "HPT " magic, channels | |
| `.a2l` | fmt:a2l | ASAP2 cal description | winols/INCA | maps, axes, conversions | plaintext, high value |
| `.damos` | fmt:damos | cal description (Bosch) | winols | map/axis defs | |
| `.xdf` | fmt:xdf | cal definition (TunerPro) | tunerpro | map defs (XML) | plaintext |
| `.ols` | fmt:ols | WinOLS project | winols | project meta | proprietary |
| `.csv`/`.log` | fmt:csv / fmt:log | datalog/export | many | channels, time base | **gate by context** |

`FileClassification` record links: `--describes-->ControllerInstance`, `--produced_by-->Tool`,
`--format-->fmt:*`, each with confidence + evidence.

---

## SECTION 7 — KNOWLEDGE BASE DESIGN

Extends the existing ACS tree (created in Phase 0/1). **Libraries are graph partitions**, not silos —
cross-library edges are first-class.

```
F:\AI_snapshots\MILESTONES\ACS\
  00_INVENTORY/                 # raw scans, asset ledger, dedupe maps   (Archivist)
  01_ASSETS/                    # immutable originals (RO) + working copies, by SHA-256
  02_DOCS/                      # processor_manuals / datasheets / oem_docs / tool_docs
  05_KNOWLEDGE_BASE/
     processor_library/         # cpu:* , isa:* , MemoryRegion templates
     tool_library/              # tool:* capability manifests
     vehicle_library/           # mfr/model/my/cfg/engine/trans/controller nodes
     protocol_library/          # proto:* nodes
     firmware_library/          # FirmwareImage analyses (only when raw images exist)
     calibration_library/       # CalibrationSet + Map/Axis candidates
     manual_library/            # index of the 48 GB service-manual trove (per-vehicle TOC)
     _graph/                    # edges.yaml, id_registry.yaml, ontology.yaml, evidence_ledger.yaml
  06_REPORTS/                   # phase reports, generated correlations
  templates/                    # FINDING_TEMPLATE.md + entity templates
```

**Universal metadata header (every knowledge file):**
```yaml
id: <typed id>
type: <entity type>
display_name: <string>
status: CONFIRMED | LIKELY | POSSIBLE | UNKNOWN
evidence: [ ev:<id>, … ]        # → _graph/evidence_ledger.yaml
relationships:                  # outbound edges (typed)
  - { edge: <verb>, to: <id>, confidence: <…>, evidence: [ev:*] }
created: <date>  updated: <date>
```

**Evidence ledger entry (`_graph/evidence_ledger.yaml`):**
```yaml
- id: ev:0001
  claim: '.hpt files use the "HPT " (48 50 54 20) signature'
  source: 'D:\_Moved\Desktop\LS4.8_F250_Tune_Package\*.hpt @offset 0'
  method: 'hex read of first 4 bytes'
  confidence: CONFIRMED
```

**Relationships** are stored once, in `_graph/edges.yaml`, as `{from, edge, to, confidence, evidence}` —
so any library can reference any other without duplication, and a graph DB can ingest it verbatim later.

---

## SECTION 8 — USER WORKFLOWS

Each workflow is a path through the layers; outputs are evidence-tagged records, never bare assertions.

**A. Mechanic diagnosis**
`VIN/symptom → Vehicle Analyst resolves VehicleConfig + controller roster → Diagnostic Analyst pulls
applicable DTC/PID dictionaries → correlate with Manual library (service procedures) → ranked probable
causes (each with confidence + manual citation).`

**B. OBD scan interpretation**
`Import scan/log (.hpl/.csv/.log) → Format adapter normalizes channels → Diagnostic Analyst decodes
DTCs/PIDs/freeze-frames → Vehicle/ECU context attaches meaning → human-readable findings + raw evidence.`

**C. Service-manual lookup**
`Vehicle + system query → Manual library index (the 48 GB trove, pre-indexed per vehicle) → return exact
manual/section + page → cite as source. (No guessing; if not indexed, Research Director queues it.)`

**D. Firmware analysis** *(only when a raw image exists — none yet)*
`Raw .bin + Processor library (e.g. e200z7 map) → Firmware Analyst maps vectors/regions → candidates with
confidence → never asserts function purpose without evidence.`

**E. Calibration analysis**
`Open .hpt/.ols/.a2l/.xdf or raw cal region → Calibration Analyst proposes maps/axes/scaling as candidates
→ cross-check against tool's exposed definitions (Tool Analyst) → "exposed vs hidden vs unknown" report.`

**F. Tool comparison**
`Pick a controller/file → query tool manifests → matrix of which tools read/write/flash it, their limits,
which interface each needs → recommend the right tool for the job (e.g. "VCM Suite reads this .hpt; WinOLS
would be needed for raw-map discovery — not installed").`

**G. Vehicle history tracking**
`Per VehicleInstance: timeline of assets (tunes, logs, DTC backups, manuals) ordered by date+hash →
"what changed, when, with which tool" → diff calibration versions (e.g. the two F-250 .hpt files).`

---

## SECTION 9 — FUTURE HARDWARE SUPPORT

**Confirmed evidence (verified this phase):**
```
Device : USB Serial Device (COM17)   Present=True, Status=OK
ID     : USB\VID_31DE&PID_1860\5&230B5917&0&4     (VID_31DE = HP Tuners, Inc.)
Serial : 2207045277 (user-reported)   Driver: Microsoft USB CDC (generic serial)
```
→ Node `iface:hptuners.mpvi` = **CONFIRMED present** (HP Tuners MPVI-family interface; exact MPVI2-vs-MPVI3
model not assertable from PID alone — flag for confirmation). This closes the Phase-1 hardware gap.

**Design: Interface Abstraction Layer (IAL).** ACS treats hardware as **adapters behind one contract**, so
adding an interface is a manifest + driver-adapter, never a redesign. *(ACS remains an intelligence layer;
direct device I/O is an optional future capability — today ACS models interfaces and ingests tool outputs.)*

**Interface manifest (`_graph/interfaces/<iface>.yaml`):**
```yaml
id: iface:<vendor>.<family>          # iface:hptuners.mpvi, iface:generic.j2534, iface:vcx.nano …
display_name: <string>
usb_ids:   [ { vid: 0x31DE, pid: 0x1860 } ]
transport: [ usb_cdc_serial | j2534_dll | d-pdu | socketcan ]
present:   true|false                # from live PnP probe
serial:    <string>
protocols_physical: [ can, canfd, kline ]   # what the hardware can carry
driven_by_tools:    [ tool:hptuners.vcm_suite ]   # edge
capabilities:       [ read, flash, datalog, bench? ]
evidence: [ ev:* ]
confidence: CONFIRMED|LIKELY|POSSIBLE|UNKNOWN
```

**Adapter contract (so any future interface drops in):**
```
IInterfaceAdapter:
  probe()        -> present?, serial, firmware rev        (read-only PnP/USB)
  describe()     -> capabilities, protocols_physical
  (future) open()/transceive()/close()  -> raw frames     # only if/when ACS does direct I/O
```
Pre-seeded adapter stubs (manifest-only until needed): **MPVI (confirmed)**, **J2534** (generic PassThru DLL),
**VCX Nano**, **Mongoose**, **generic CAN/SocketCAN**. New interface = new manifest implementing the contract.
The core's reasoning ("which interface can reach ECU family X with tool Y?") runs over manifests — unchanged
when hardware is added.

---

## SECTION 10 — ROADMAP (Phases 4–6)

### Phase 4 — Seed the Core & Index What We Own
- **Requirements:** entity/edge schemas (this doc), Archivist asset ledger, the 48 GB manual trove.
- **Work:** hash+register all Phase-1 assets as `Asset` nodes; build `tool_library` manifests for VCM
  Suite/FORScan/TOAD; seed `processor_library` with e200z7/PPC-VLE reference nodes; build per-vehicle
  index of `Service Manuals.zip`; create the `iface:hptuners.mpvi` node.
- **Dependencies:** none beyond Phase-1 evidence. **No installs, no flashing.**
- **Risks:** manual-trove indexing volume (215k files) — mitigate with incremental indexing + dedupe.
- **Expected output:** a populated, queryable knowledge graph (file-based) covering everything already owned.

### Phase 5 — Live Diagnostics & Tool Output Ingestion
- **Requirements:** authorized install of **owned, licensed** tools (VCM Suite/FORScan/TOAD) **off C:**;
  the confirmed MPVI interface; sample scans/logs.
- **Work:** format adapters for `.hpl`/`.csv` logs and scan exports; Diagnostic Analyst DTC/PID/UDS
  decoding; Workflows A/B/C end-to-end on a real vehicle the user designates.
- **Dependencies:** Phase 4 core; user authorization to install; VIN/RPO of a target vehicle.
- **Risks:** proprietary container opacity (`.hpt`); license/VIN limits; **must not** auto-flash. Mitigate:
  ingest tool *exports*, never wrap the tool.
- **Expected output:** unified diagnostic interpretation above HP Tuners/FORScan/TOAD outputs.

### Phase 6 — Firmware & Calibration Intelligence
- **Requirements:** a **raw flash read** of an identified controller (the current #1 blocker); the matching
  **device datasheet**; Ghidra (free) for code analysis; optionally WinOLS/TunerPro for maps.
- **Work:** Firmware Analyst memory/vector mapping; Calibration Analyst map/axis *candidate* discovery;
  Workflow E "exposed vs hidden vs unknown" comparing firmware contents to tool-exposed definitions.
- **Dependencies:** Phases 4–5; identified ECU; legal raw read; processor docs.
- **Risks:** legal/brick/emissions exposure; checksum/encryption on containers; temptation to assume map
  types. Mitigate: read-only analysis, evidence-gated candidates, Validation Officer veto.
- **Expected output:** firmware-level understanding deeper than commercial tools expose — the original ACS mission, now on a universal substrate.

---

## Consolidated: Data Model · Expansion · Risks · Validation

**Data model (one paragraph).** A typed **knowledge graph** (`entities` + `edges`, each with confidence +
evidence) over an immutable **content-addressed asset store**, with a separate **evidence ledger** and **ID
registry**. Physical storage v1 = structured files (YAML/JSON/Markdown) in the library tree; logical model is
DB-agnostic and migrates to SQLite/graph DB without ontology change.

**Expansion strategy.** New *vehicle/ECU/protocol* = new **nodes**. New *tool/format/interface* = new
**manifest + adapter**. The core code is closed to vendor specifics and open to data — so growth is additive.
Adapters fail-soft: an unknown format is stored as an `Asset` with `classification: UNKNOWN`, never dropped.

**Risks (architecture-level).** (1) Ontology drift → mitigate with `_graph/ontology.yaml` versioning. (2)
False classification (proven real in Phase 1) → signature-over-extension + confidence. (3) Proprietary
opacity → model capabilities, ingest exports, don't reverse tools. (4) Legal/safety on flashing → ACS stays
read/advice by default; any write action is human-performed in the native tool. (5) Source trust (Telegram
docs) → verify against official vendor docs before `CONFIRMED`.

**Validation standards (binding, inherited + extended).** Every node/edge: `Claim · Evidence · Source ·
Reasoning · Confidence` (`templates/FINDING_TEMPLATE.md`). No unsourced fact enters the graph (Validation
Officer gate). Confidence is mandatory and defaults to `UNKNOWN`. Assets immutable; originals read-only.
Official sources outrank forums (leads only). **No vehicle-specific fact is asserted without evidence** — the
F-250's ECU and the e200z7 linkage remain `UNKNOWN` by design until a module read proves them.

---
*Phase 3 deliverable. Architecture only — nothing installed, no firmware touched, no proprietary tool reverse-engineered, no vehicle-specific facts assumed.*
