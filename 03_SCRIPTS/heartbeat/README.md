# ACS Scan-Tool Heartbeat

## Purpose

`acs_heartbeat.py` is the first safe observer for the ACS sandbox. It records **Windows host metadata** when scan-tool hardware and diagnostic applications appear or disappear.

It is intentionally not a protocol sniffer yet.

## Safety contract

The heartbeat:

- does not open COM ports;
- does not load or call a J2534 DLL;
- does not call `PassThruOpen` or `PassThruConnect`;
- does not open a vehicle network channel;
- does not enumerate another process's loaded modules;
- does not inject or hook code;
- does not proxy or redirect OEM application traffic;
- does not capture USB, serial, CAN, ISO-TP, UDS, or named-pipe payloads;
- does not collect process command lines, credentials, cookies, or license tokens;
- does not transmit anything to a VCI or vehicle.

It reads OS-maintained inventory: PnP metadata, COM-port names, process names/PIDs, J2534 registry entries, and TCP endpoint metadata for recognized diagnostic processes.

## Commands

From the ACS root:

```powershell
python .\03_SCRIPTS\heartbeat\acs_heartbeat.py snapshot
```

Run continuously with the low-impact defaults:

```powershell
python .\03_SCRIPTS\heartbeat\acs_heartbeat.py watch
```

Stop with `Ctrl+C`.

Replay/summarize a completed session offline:

```powershell
python .\03_SCRIPTS\heartbeat\acs_heartbeat.py replay .\04_ANALYSIS\heartbeat_sessions\SESSION\events.jsonl
```

## Output

Each watch session creates:

- `manifest.json` — declared scope and prohibited capture classes;
- `events.jsonl` — append-only lifecycle and heartbeat records.

Default location:

`04_ANALYSIS\heartbeat_sessions\<UTC timestamp>\`

## Current limitation

This layer says **what hardware/software appeared and which registered provider exists**. It does not reveal actual diagnostic messages.

Actual protocol learning must use one of these non-interfering paths:

1. logs exported by the OEM/tool after the session;
2. a second, isolated interface configured for listen-only passive CAN capture;
3. an offline simulator with synthetic or previously authorized captures.

A J2534 proxy DLL, process hook, USB filter driver, or serial-port redirector is not part of this heartbeat because it can change timing, alter application behavior, or interfere with programming.
