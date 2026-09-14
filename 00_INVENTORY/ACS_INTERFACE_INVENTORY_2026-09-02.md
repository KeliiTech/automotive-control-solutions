# ACS Interface Inventory — Owner-Confirmed Hardware

Date: 2026-09-02
Owner/final authority: Justin
Evidence class: owner-supplied photographs and prior Dell read-only discovery
Safety state: inventory only; no interface was connected, opened, updated, licensed, or used on a vehicle during this record update

## Capability-state definitions

- **Photo-confirmed:** the owner supplied photographs showing the physical product and markings.
- **Host-detected:** Windows PnP/registry evidence identifies the connected device.
- **Application-verified:** the intended application opens the device successfully.
- **Vehicle-verified:** a vehicle/module responds during an authorized read-only session.
- **Write-verified:** excluded from this inventory; requires separate authorization, backup, power support, read-back, and rollback evidence.

## 1. Veepeak OBDCheck BLE+

- Manufacturer/product: Veepeak OBDCheck BLE+
- Form: compact 16-pin OBD-II Bluetooth Low Energy adapter
- Ownership/presence: **PHOTO-CONFIRMED**
- Serial: intentionally omitted from this record
- Intended role: convenient generic OBD-II powertrain DTC and live-data access through a compatible mobile application
- Current verification: physical identity only
- Not proven: Windows pairing, mobile-app pairing, supported protocols on a specific vehicle, enhanced OEM modules, ABS/ESP, SRS, HVAC, coding, bidirectional controls, or programming
- Safety/use boundary: generic read-only OBD-II intake first; never treat connection as proof of enhanced Mercedes module coverage

## 2. HP Tuners MPVI3

- Manufacturer/product: HP Tuners MPVI3
- Form: 16-pin OBD-II interface with USB/Bluetooth capability and auxiliary connection
- Ownership/presence: **PHOTO-CONFIRMED**; earlier Dell PnP evidence also identified `HP TUNERS MPVI3`
- Serial: intentionally omitted from this record
- Intended applications: HP Tuners VCM Scanner and VCM Editor
- Current verification: physical identity confirmed; historical host detection exists
- Not proven by current photos: current driver health, account/license state, credits, current firmware, application-device connection, or support for a specific VIN/module
- Safety/use boundary: VCM Scanner/read-only logging is distinct from VCM Editor calibration writes; no write based solely on device presence

## 3. VXDIAG VCX/Nano NX500 Pro

- Manufacturer/product: VXDIAG VCX/Nano NX500 Pro
- Product label: `VX005`
- Form: 16-pin OBD-II interface with wired Mini-USB connection and red/blue indicators
- Ownership/presence: **PHOTO-CONFIRMED**
- Serial: intentionally omitted from this record
- Package-declared standards: SAE J2534; ISO 22900 MVCI with D-PDU API
- Intended role: **Ford/FORScan/FJDS workflows, owner-confirmed**. It may serve as a J2534/MVCI pass-through only where the exact Ford application, hardware authorization, driver, API architecture, and vehicle support are independently verified.
- Current verification: physical product and package markings confirmed; intended Ford use confirmed by owner
- Mercedes status: **NOT CLAIMED / NOT PROVEN**. Do not select or test this interface for Mercedes work merely because the package declares J2534/MVCI.
- Safety/use boundary: do not launch a vendor manager while attached if it may auto-update firmware or synchronize licenses without explicit approval

## Current owner tool set

These are three separate interface classes, not interchangeable scanners:

1. **Veepeak BLE+** — fast generic mobile OBD-II intake.
2. **HP Tuners MPVI3** — HP Tuners scanning/tuning ecosystem for supported vehicles.
3. **VXDIAG NX500 Pro** — J2534/MVCI pass-through candidate for specifically supported OEM applications.

## Mercedes E320 case readiness

- Generic engine/emissions scan: **POSSIBLE** with Veepeak BLE+ and a compatible app; model-year and protocol still required.
- HP Tuners scan: **UNKNOWN** until the exact E320 year/VIN is checked against HP Tuners official support.
- Mercedes ABS/ESP/traction-control scan: **NOT YET PROVEN** with the owned tools.
- Mercedes HVAC/blend-door module scan or actuator test: **NOT YET PROVEN** with the owned tools.
- Mechanical steering/suspension inspection: independent of ACS/interface support and required because the wheel is reportedly pointing inward.

## Immediate evidence needed

1. Exact E320 model year, engine, and chassis generation.
2. Whether the traction-control lamp is ABS, ESP/BAS, or another displayed warning.
3. Safe stationary inspection of tire, wheel, inner/outer tie rods, ball joints, control arms/bushings, knuckle, wheel bearing, strut, and subframe.
4. Read-only generic OBD scan, preserving all codes and freeze-frame data without clearing.
5. A Mercedes-capable all-system scan for ABS/ESP and HVAC before replacing parts.

## Historical-document note

Earlier ACS inventory files stating that MPVI3/J2534 hardware was absent are preserved as dated historical observations. They must not be treated as current truth. This dated owner-confirmed inventory supersedes those absence claims for physical ownership only; it does not supersede the requirement for fresh host/application/vehicle verification.
