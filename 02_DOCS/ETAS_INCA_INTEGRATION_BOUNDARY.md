# ETAS INCA — ACS Integration and Safety Boundary

**Source reviewed:** ETAS, “INCA software products”

**Official URL:** https://www.etas.com/ww/en/products-services/data-acquisition-processing-tools/software-products/inca-software-products/

**Review date:** 2026-09-13

**Evidence class:** Official vendor product-family page; no ETAS software or protected data was acquired.

## What ETAS officially positions INCA to do

ETAS presents INCA as an engineering environment for automotive electronic-system measurement, ECU calibration, diagnostics, and validation. The official page identifies use in vehicles, test benches, laboratories, simulations, and ECU prototyping/development.

The base-product description identifies these capability areas:

- ECU measurement and calibration, including offline and runtime parameter work;
- measurement-data acquisition, calculation, visualization, and recording;
- vehicle-bus monitoring and acquisition across CAN, LIN, Ethernet, and FlexRay;
- interfaces to test-bench and connected measurement hardware;
- ECU flashing;
- diagnostics with an ODX-Link integration area;
- simulation and prototyping;
- open-interface and automation areas;
- optional add-ons and combination with other ETAS products.

ETAS also lists compatible hardware families including ES4xx, ES5xx, ES6xx, ES8xx, ES9xx, and ETK/FETK/XETK/M-ETK interfaces. Exact function availability remains product-, add-on-, hardware-, ECU-, project-, and license-dependent.

## ACS classification

INCA is a **professional measurement, calibration, diagnostics, and validation ecosystem**. It is not evidence of a universal aftermarket all-system service scanner and must not be treated as one.

Within the ACS translation stack, a licensed INCA installation could occupy several distinct roles:

```text
Measurement/calibration application
→ documented ETAS interface or lawful export
→ supported ETAS/third-party measurement hardware
→ ECU or vehicle bus
```

or, for diagnostics:

```text
INCA diagnostics / ODX-Link area
→ licensed diagnostic description and supported interface
→ vehicle network
→ authorized ECU diagnostic service
```

These paths are separate from generic OBD-II, J2534, D-PDU/MVCI, RP1210, and OEM service-tool workflows. Shared CAN, transport, timestamp, provenance, and evidence concepts do not make the products interchangeable.

## Lawful ACS integration points

ACS may evaluate only interfaces and data exchanges that ETAS documents and licenses for the installed product/version. Candidate integration classes are:

1. import/export of user-authorized measurement or result files;
2. metadata-only registration of an INCA installation, version, and enabled capabilities;
3. documented open interfaces or automation APIs where the applicable ETAS license permits use;
4. post-session intake of owner-authorized, sanitized logs or measurement exports;
5. simulator/offline fixtures derived from synthetic or redistribution-cleared data.

Before implementing an adapter, ACS must record the exact INCA version, add-ons, license scope, supported hardware, API/documentation source, file format, and redistribution rights.

## Prohibited or unsupported assumptions

ACS must not:

- copy, bundle, or redistribute INCA binaries, service packs, installers, license files, ETAS drivers, or vendor libraries;
- copy protected A2L, ODX, calibration, measurement, seed/key, firmware, or OEM project data without rights;
- infer that “open interfaces” means an unrestricted or unlicensed API;
- infer that broad ECU compatibility proves support for a specific ECU, vehicle, interface, or operation;
- invoke flashing, online calibration, diagnostic routines, or security access without explicit authorization, power controls, backups, and rollback/recovery planning;
- treat successful data import as proof of live ECU communication.

## ACS next gate

No executable INCA adapter is approved by this review alone. The next safe step is to obtain the official documentation for the exact licensed INCA version and select one non-invasive, offline exchange path for a synthetic fixture. Live measurement, calibration, diagnostics, or flashing remain separately gated.
