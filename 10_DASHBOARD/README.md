# ACS OBD Dashboard (10_DASHBOARD)

The working scan tool built Dec 25-27, 2026: a one-tap dashboard running in
the Galaxy Tab S9+ Debian environment, driven from the ACS Dashboard
home-screen shortcut.

Components:
- dash.py + page.html - the dashboard service and page (live data, full
  scans, per-module codes, clear with re-read proof, research queue,
  per-vehicle records, sync home to the Linux).
- obdlib.py - the ELM327 session library (J1979 + UDS, knock discovery,
  NRC 0x78 pending-riding, watchdog session caps).
- vcx_adapter.py - the VXDIAG NANO backend for the dashboard (read-only by
  design: no session control, no clear, no security access on this backend).
- vcx/ - the OpenVCX-protocol client (license handshake, ISO 15765 channel,
  live reads) that talks to the NANO through the tablet's USB bridge app.
- research_worker.py - works the DTC/PID research queue into per-vehicle
  records. sync_home.py - store-and-forward sync of vehicle records home.
- definitions.json / dtc-library.json - knowledge as data files.
- BUILD-STATE.txt - the build record and proof log.

Transports are interchangeable bridge endpoints: the included Veepeak BLE
bridge (127.0.0.1:35000), the VXDIAG NANO USB bridge (127.0.0.1:35002),
Wi-Fi ELM327 adapters, or a J2534 bridge via the Linux.

Proven live on a 2020 Kia Optima and a 2012 Mazda3 (ABS codes found and
cleared that broadcast-only scanners missed). Plan: 02_DOCS/ACS-PLAN.md.
