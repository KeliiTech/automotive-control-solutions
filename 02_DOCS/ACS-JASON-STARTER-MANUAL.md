# ACS Starter Manual - Start Here, Before the Course

Written for Jason. This is the on-ramp. The ACS course material in this repo
assumes you already know the basics below. This manual is the basics, in
order, in plain words. Nothing here needs an AI or a language model to run,
read, or learn from. It is a book, not a bot.

How to use it: read it top to bottom once. Then go lesson by lesson with the
repo open next to you. Every lesson points at the real thing in the code or
in a car, so you are never just reading theory.

---

## Lesson 0 - Counting like a computer

You joked you are still learning how to count. Good news: this actually is
lesson zero in ECU work, and it is the right place to start.

- Decimal is how people count: 0 to 9, then carry. Base 10.
- Binary is how computers count: 0 and 1 only. Base 2. One digit is a bit.
- Eight bits make a byte. A byte holds a number from 0 to 255.
- Hexadecimal is how ECU people count: 0 to 9, then A to F. Base 16.
  One hex digit is exactly four bits, so two hex digits are exactly one
  byte. That is the whole reason hex exists in this world - it is binary
  written so a human can read it.

Examples worth memorizing:

- 0x10 in hex is 16 in decimal. The 0x in front just means "hex follows."
- 0xFF is 255, the biggest byte.
- An address like 0x7E0 is just a number in hex. Module addresses, memory
  addresses, message IDs - all of them are counting, in hex.

When a scan tool shows you a code like P0300 or a module answering on
0x7E8, you are looking at counting. Learn to count in hex and half the
mystery in this field falls off.

Try it: count 0x00 to 0x20 out loud. After 0x09 comes 0x0A, not 0x10.
That one habit is the lesson.

---

## Lesson 1 - The car side, in plain words

- ECU / PCM / ECM: the computer that runs the engine. Different badges,
  same job. It reads sensors, does math, and fires injectors and plugs.
- Modules: a modern car is not one computer, it is a room full of them.
  Engine, transmission, brakes (ABS), airbags, cluster, body. Each one is
  a module with its own job and its own address.
- CAN bus: the two wires all the modules talk on. A message on the bus is
  called a frame. Every frame has an ID (who it is for, or what it is
  about) and data (up to 8 bytes in classic CAN). Modules shout frames,
  every module hears everything, each one only listens to the IDs it
  cares about. Like a group chat where everybody sees every message and
  only answers their own name.
- OBD-II port: the 16-pin plug under the dash. It is the front door to
  the CAN bus and the diagnostic services behind it.
- DTC: a diagnostic trouble code. When a module sees something wrong, it
  writes the code down and keeps it. Reading codes is asking the modules
  what they wrote down. Clearing codes is asking them to erase the note -
  it never fixes the thing that made them write it.
- PID: a live value you can ask for - RPM, coolant temperature, throttle
  position, fuel trim. Mode 01 is the standard list every car supports.
- UDS: the deeper diagnostic language (Unified Diagnostic Services).
  Standard OBD asks polite public questions. UDS is how you ask a specific
  module specific questions, read its identity, and read its memory.
  Most of the interesting work lives here.

---

## Lesson 2 - What ACS is

ACS is three things, and only three things:

1. A scanner. It talks to cars through adapters and reads what the
   modules say - live data, codes, identities, memory.
2. A library. Every real scan adds to it: codes with plain-language
   meanings, module identities, definitions. The library is data files,
   not magic, and it grows from real cars.
3. Bridges. An adapter (the plug you own) speaks its own electrical
   language. A bridge turns that into a simple network endpoint the
   software connects to. Swap the adapter, keep the software.

What ACS is not: it is not an AI, and no model runs inside it. It is
Python. It does not call the internet, it does not ask a language model
anything, it does not flash your car. The model is only how it gets
built - the same way a calculator is how you do math without the math
becoming the calculator's opinion.

The repo, folder by folder:

- 09_TUNER - the tuner package. Identifies controller dumps, verifies
  checksums, works with definitions, runs the read path against real
  and simulated devices.
- 10_DASHBOARD - the dashboard build. The one-tap scan tool: live data,
  full scans, per-module codes, clear with proof, per-vehicle records.
- 11_USB_BRIDGE - the little Android app that puts the VXDIAG NANO
  adapter on a network endpoint for the dashboard.
- 02_DOCS - the plan and the documents, including this manual.
- 06_REPORTS - the build and evidence reports. Real work, dated.

---

## Lesson 3 - Run it with zero AI

You need: a computer, Python 3.11 or newer, and this repo. That is all.

1. Clone the repo and open 09_TUNER.
2. Set PYTHONPATH to the src folder, the way the README shows.
3. Run the tests. They pass with no car and no adapter. Tests are the
   code proving itself to you, in the open, before you trust any of it.
4. Run the transport demo. It runs the whole read path against a
   simulated device, so you can watch a read happen end to end with
   nothing plugged into anything.
5. Run identify and checksum on a dump file. A dump is a copy of a
   controller's memory saved as a file. The tool tells you what it is
   and whether its checksum - the built-in math check that proves the
   file is intact - is right.

When all five steps work, you have run ACS the same way it runs here.
No account, no model, no subscription. Python and files.

The dashboard (10_DASHBOARD) is the same idea with a page on top: it
serves a local page, connects to a bridge endpoint, and scans. Read its
README before running it.

---

## Lesson 4 - Plug in your own tools

The bridge idea is the whole trick, and it is simple:

- Your adapter plugs into the car (ELM327, a J2534 pass-thru, the NANO).
- The adapter or its bridge app exposes a network endpoint - an address
  and a port on your own machine or your own network.
- ACS connects to that endpoint and speaks the car's languages (OBD,
  then UDS) through it.

Your tools stay your tools. ACS never needs to own the hardware, and
the unlock, licensing, and security parts of any job stay inside the
tool that was built and licensed for them. ACS reads, records, and
organizes. That boundary is deliberate and it does not move.

Every scan you run adds to the library: the code definitions and
vehicle records are data files in the repo, written in formats you can
open and read. Your cars, your scans, your additions to the history.

---

## Lesson 5 - The rules (read these twice)

1. Stock file first. Before anything changes, the original gets read
   and saved, untouched, in two places. No exceptions.
2. Work on copies. The original is the recovery, not the experiment.
3. Reading is safe, writing is earned. Scans and reads cannot hurt a
   car. A write can. Writes happen on a bench, on a spare controller,
   first - never as a first try on the only computer a car has.
4. A cleared code is not a fixed car. It is a note erased. The car
   decides if the note comes back.
5. If you do not know what a number means, do not change it. Look it
   up, ask, or leave it. That rule is most of tuning.

---

## Lesson 6 - The learning order (the course, mapped)

The ACS course follows the order the system itself is built in. Learn
in this order and each step makes the next one obvious:

1. CAN first. How the car talks: frames, IDs, who answers what. The
   dashboard's bus activity view shows raw frames next to their
   decoded meaning, so every scan is a lesson on a real car.
2. Protocols. OBD modes, then UDS services. What a request looks like,
   what a response looks like, what a refusal looks like and why.
3. Engine data. PIDs, fuel trims, timing, knock - what the numbers
   mean and what healthy looks like before you ever judge a tune.
4. Definitions. How a dump is organized: maps, axes, units, checksums.
   This is where the tuner package earns its keep.
5. The bench. A spare controller on a desk, powered safely, where
   reads and - later, carefully - the write path get learned with
   nothing at stake.

Jason's call on this was right, and it is in the plan: learn how the
vehicle talks first, and everything after it gets easier.

---

## Glossary - the words, once

- Adapter: the hardware plug between a computer and the car's port.
- Bench: a controller on a desk instead of in a car, powered by a
  supply, safe to learn on.
- Bridge: software that turns an adapter into a network endpoint.
- Bus: the shared wires modules talk on. CAN is the bus in most cars.
- Calibration: the tune data inside a controller - the maps and values.
- Checksum: a math fingerprint of a file. If the file changes, the
  fingerprint stops matching. That is how you know a copy is true.
- Controller: any module computer. The engine one is the ECM/PCM.
- Definitions: the map that says where things live inside a dump and
  what they mean - without them a dump is just bytes.
- DTC: a trouble code a module stored about itself.
- Dump / image: a full copy of a controller's memory, saved as a file.
- Frame: one message on the CAN bus: an ID plus data bytes.
- Hex: base 16 counting. The native written language of this field.
- J2534: the standard pass-thru adapter interface mechanics' tools use.
- PID: one live value you can request, like RPM or coolant temp.
- Scan: asking modules who they are, how they feel, and what they
  wrote down. Reading, never writing.
- UDS: the deep diagnostic protocol. Specific questions to specific
  modules.
- VIN: the car's serial number. Everything files under it.

---

Start at Lesson 0. Count to 0x20 in hex without stumbling and you are
already ahead of where this manual starts. Then run the tests, watch
the simulator read, and point the tool at a real car when you are
ready. The course is waiting at Lesson 6 whenever you are.
