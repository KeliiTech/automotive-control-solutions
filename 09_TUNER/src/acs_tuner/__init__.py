"""acs_tuner — ACS own-use tuning tool (09_TUNER area of the ACS project).

Integrated component of Automotive Control Solutions. Safety posture
(ACS house rules, enforced in code):
  * Originals are READ-ONLY. This package never opens a source dump for
    writing; edits happen only on copies created by `make_working_copy`.
  * ME7Sum rule: the tool REFUSES to emit a tuned file whose checksum
    scheme is not fully verified against the stock image.
  * Transport is bench-only / spare-ECU, read-path first, dry-run only
    in this build. No live connection code path is enabled.
Every finding carries claim / evidence / confidence, per ACS method.
"""

__version__ = "0.3.0"
CONFIDENCE_LEVELS = ("CONFIRMED", "LIKELY", "POSSIBLE", "UNKNOWN")
