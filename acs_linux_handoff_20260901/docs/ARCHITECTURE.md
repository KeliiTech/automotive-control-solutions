# ACS Embedded Agent Architecture

## Purpose

ACS is a portable diagnostic and vehicle-understanding application. Its embedded agent is application-scoped and is not a general computer agent.

## Containment contract

The agent may:

- read files from folders explicitly approved by the user/application;
- write only inside the ACS application workspace;
- maintain ACS profiles, vehicle records, evidence, knowledge, reports, and adjustment plans;
- invoke tools registered by the ACS application;
- call the configured ACS model adapter when the application permits it.

The agent may not, by default:

- run shell commands or subprocesses;
- control the host operating system;
- read arbitrary host files;
- access credentials;
- use arbitrary network destinations;
- modify host services, packages, settings, or other applications;
- write to a vehicle network;
- clear DTCs or apply calibrations.

## Adaptive behavior

Personalization is stored as explicit app data:

- user preferences;
- enabled tools;
- vehicle profiles;
- reviewed observations;
- approved skills;
- case history;
- source provenance.

ACS does not silently retrain model weights or promote an unverified model answer into universal knowledge. A user-confirmed observation may become a scoped memory with provenance and review state.

## Action lifecycle

All document, knowledge, parameter, and vehicle-command changes use an auditable lifecycle:

```text
draft -> approved -> applied -> verified
```

A model can propose a plan. The application decides whether the capability is enabled. Vehicle-side actions require a separate authorization gate and read-back verification.

## Data flow

```text
approved file / capture / adapter
        -> normalized evidence
        -> ACS-owned persistence
        -> deterministic protocol/catalog tools
        -> local model explanation
        -> validated structured response
        -> user/technician review
        -> optional approved adjustment
        -> verification evidence
```

## Development order

1. Offline protocol and evidence schemas.
2. Import and provenance controls.
3. Persistent profiles, vehicles, and cases.
4. Local model structured-response adapter.
5. User-specific skills and reviewed memory.
6. Capture replay and J1939 transport reassembly. The current CAN-frame replay contract is deterministic and offline only: source order, no timing, no transport, no transmission.
7. Adapter interfaces for approved vehicle hardware.
8. Read-only live diagnostics.
9. Separately approved vehicle write operations.

## Repository boundaries

The JustinMobile repository is the current application integration target. The local-ai-assistant repository is historical/reference material. Neither remote GitHub repository is copied wholesale into ACS. Only reviewed, necessary concepts or source artifacts are imported with provenance.
