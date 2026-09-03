# ACS Goals

**Status:** Direction established; phased implementation in progress  
**Created for Dell workspace:** 2026-08-04

## North-star goal

Build ACS into a trustworthy, evidence-backed automotive intelligence workspace that can preserve vehicle/controller knowledge, analyze firmware and calibration artifacts, interpret diagnostics, compare tools, and prepare safe supervised workflows without guessing or silently crossing into module programming.

## Immediate goals

### 1. Preserve and verify the imported baseline

- Keep the USB source unchanged.
- Confirm copied file counts, sizes, and hashes.
- Record the Dell workspace as the current working copy.
- Keep immutable originals separate from derived analysis.

### 2. Reconcile project truth

- Run existing validation in read-only mode.
- Compare current scripts against milestone and roadmap claims.
- Resolve documentation drift, especially orchestrator status and graph counts.
- Separate confirmed evidence from old hypotheses and stale reports.

### 3. Resolve the active GM baseline

- Confirm the exact controller model using physical labels, official service information, or live read-only identification.
- Resolve the contradictory vehicle context recorded in the knowledge base.
- Preserve the existing MPC5674F and Power Architecture evidence chain.
- Do not infer flashability from static analysis.

### 4. Strengthen the knowledge core

- Repair graph warnings and dangling legacy edges without discarding provenance.
- Add missing entity files and project-context tags.
- Consolidate duplicates only after aliases and evidence are preserved.
- Keep confidence labels and source citations mandatory.

### 5. Establish read-only diagnostic readiness

- Inventory each interface and OEM/tool stack independently.
- Prove USB, driver, J2534/VCI, application selection, vehicle identification, and module response as separate layers.
- Capture VIN, module topology, DTCs, calibration IDs, and stock configuration before considering writes.
- Build repeatable evidence-intake records for lawful diagnostic sessions.

### 6. Define safe future programming gates

Before any BCM, ECU, key, PMI, firmware, or calibration write, require:

- exact vehicle and module identity;
- compatible hardware proven in the intended OEM application;
- valid subscription/security access;
- stable laptop and regulated vehicle battery support;
- stock configuration/calibration backup;
- correct replacement-module information;
- unique compatible keys where required;
- explicit owner authorization and a recovery plan.

## Justin's established direction

ACS will be developed as a sandbox for understanding the entire automotive communication stack: ECM/PCM/TCM/BCM and other ECUs, VCIs and Ford VCM interfaces, J2534 middleware, OEM applications such as IDS, and the physical/transport/diagnostic protocols beneath them.

The intended long-term deliverable is a distinct ACS scan tool that improves on fragmented and aging vendor software. Development begins with evidence capture, protocol modeling, offline simulation, and read-only diagnostics—not with vehicle programming.

ACS must implement a cross-tool translation architecture: normalized diagnostic operations above reusable protocol codecs, OEM/vehicle profiles, and separate adapters for ELM/BLE, J2534, D-PDU/MVCI, RP1210, documented vendor APIs, and future native CAN hardware. If an interface has the required physical transceiver, pin routing, timing, accessible API, and authorization, ACS should be able to express the same supported read-only operation through that interface. Similar vehicle protocols alone do not override missing hardware layers, closed APIs, firmware restrictions, licensing, gateway security, or programming-safety requirements. See `02_DOCS/CROSS_TOOL_INTEROPERABILITY_ARCHITECTURE.md`.

The heartbeat must observe scan-tool connection and process lifecycle without probing the tool, opening its communication interfaces, redirecting traffic, hooking processes, or affecting reads/programming. Actual diagnostic payload learning will use released OEM logs, offline fixtures, or a physically separate verified listen-only interface.

The phased implementation is recorded in `06_REPORTS/ACS_SANDBOX_HEARTBEAT_GAME_PLAN_2026-08-04.md`.

## Not authorized by this document

This goals file does not authorize firmware flashing, module replacement programming, key erasure/programming, immobilizer resets, security bypass, emissions modifications, or changes to borrowed diagnostic hardware.
