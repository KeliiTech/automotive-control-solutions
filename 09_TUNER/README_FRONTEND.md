# ACS Tuner Console — the app you can see and touch

The tuner started life as commands you type. This is the front end: a
small app that opens in your web browser, with big buttons, plain words,
and everything visible. No typing commands, no installing extra software
beyond Python itself.

## How to download

1. Go to the project's release page on GitHub:
   **https://github.com/KeliiTech/automotive-control-solutions/releases**
2. Open the newest release and download the ZIP file attached to it
   (under "Assets").
3. Unzip it anywhere — a folder on your computer, or on a tablet/phone
   with a file manager. You get a folder called
   `automotive-control-solutions`.

You can also press the green **Code → Download ZIP** button on the
project's main GitHub page. Same thing.

## How to start it

You need Python 3 (free). Then:

- **Windows:** open the folder, go into `09_TUNER`, and double-click
  **`start_acs.bat`**. A small window opens and your browser shows the
  app. Leave that small window open while you use the app; close it to stop.
- **Linux / Android tablet or phone (Termux):** open a terminal in the
  `09_TUNER` folder and run **`./start_acs.sh`**. It prints an address
  (usually `http://localhost:8770`) — open that in your browser.
  In Termux, Python is installed with `pkg install python`.

The app runs only on your own device. Nothing is sent anywhere.

## What each screen does

1. **Open a file** — give the app a controller file (a copy of what's
   inside a vehicle computer, often called a "dump"). Send it from your
   device or type where it lives. The app reads it and tells you, in
   plain words: which controller it is, which vehicle it belongs to, and
   whether its **safety numbers** add up. Safety numbers are built-in
   checks inside the file — if they add up, the file is whole. Your
   original file is only ever read, never changed.
2. **Settings list** — every named setting inside the controller that a
   tuner can change, searchable by name or position. Tap one to see the
   values stored in it right now. On a computer that also has the full
   list (853 named settings for the E98), you get every setting; anywhere
   else you get the settings grouped into 4 areas.
3. **Try a change** — the safe sandbox. Pick a setting, pick a value,
   type a new one, and apply. The change lands on a **working copy**,
   never your original. After the change, the app re-does and re-checks
   the safety numbers. If they don't add up, the change is **refused and
   thrown away** — the app will not keep a file it cannot verify. You can
   untick the safety fix to watch a refusal happen on purpose.
4. **Connect** — talking to real hardware. A **practice device
   (simulator)** pretends to be a controller using your opened file, so
   you can practise the read path safely. An **experimental, read-only
   ELM327 probe** can ask a cheap ELM327 plug for basic live readings
   (engine speed, vehicle speed, temperatures) — it can only ask
   questions, it cannot write anything, and it stays locked until three
   safety boxes are ticked. The workshop cables (J2534, RP1210, XCP) are
   shown but **locked** in this version.

## Current limits — read this

- **No flashing, no writing to a real controller.** Nothing in this app
  can change a vehicle. Changes exist only in a working-copy file on
  your device.
- **One controller is fully worked out:** the ACDelco E98 (GM diesel —
  Colorado/Canyon 2.8 Duramax). Others (E92, Cummins CM2350, CPC3Evo,
  Delphi DCM6.2V, E87) are recognised but their safety numbers are not
  worked out yet, so changes to those files are refused by design.
- **The full 853-setting list is not in the download.** It lives only on
  the owner's computer. Everywhere else the settings list shows the
  4 areas those settings live in.
- **The ELM327 probe is experimental.** WiFi plugs work out of the box;
  Bluetooth/USB serial plugs need the free `pyserial` library installed
  (`pip install pyserial`). It reads basic readings only — it is not a
  scan tool and cannot clear codes.
- The app is a local tool for the project's owner and collaborators,
  for learning and bench work — not a commercial tuning product.
