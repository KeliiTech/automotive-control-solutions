"""Controller plugins — the all-vehicle architecture (Justin's direction,
2026-12-19 19:32 HST: "This is for all vehicles").

ACS was designed vendor-neutral; the tuner follows. Identity, checksum,
definitions, and transport are per-controller plugins behind common
interfaces. E98 is the lead case and the only FULLY WORKED controller at
delivery (it is the dump in hand). Others are registered in the same
structure at honest statuses:

  FULL    — spec + engines implemented and verified against a real image
  PARTIAL — spec implemented from a published layout, not yet verified
            against a real image of that controller
  STUB    — identity hints + transport profile only; checksum validation
            returns UNVERIFIED (the tool refuses output) until an engine
            spec is added

Adding a controller = add a spec JSON (specs/) + one Plugin entry here
(+ a definitions pack). Core code does not change.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .dump import Dump
from . import engines


@dataclass
class Plugin:
    id: str
    name: str
    status: str                      # FULL | PARTIAL | STUB
    mcu: str = ""
    spec: str | None = None          # checksum spec name, if any
    transports: list = field(default_factory=list)
    identity_markers: list = field(default_factory=list)  # byte strings for stub ID
    notes: str = ""

    # -- identity ------------------------------------------------------
    def matches(self, dump: Dump) -> bool:
        if self.spec:
            try:
                res = engines.validate_with_spec(
                    dump.data, engines.load_spec(self.spec))
                return bool(res.get("applicable"))
            except Exception:
                return False
        return any(m in dump.data for m in self.identity_markers)

    # -- checksum ------------------------------------------------------
    def validate(self, dump: Dump):
        if not self.spec:
            return "UNVERIFIED", (f"no checksum engine spec registered for "
                                  f"{self.name} yet (plugin status {self.status}); "
                                  "output refused (ME7Sum rule)")
        res = engines.validate_with_spec(dump.data, engines.load_spec(self.spec))
        if res.get("applicable") and res.get("all_sums_and_cvns_valid"):
            return "VERIFIED", f"{self.name}: all segment Sums and CVNs reproduce (spec {self.spec})"
        if not res.get("applicable"):
            return "UNVERIFIED", f"image does not fit {self.name} spec ({res.get('reason')})"
        bad = [n for n, s in res["segments"].items() if not (s["sum_ok"] and s["cvn_ok"])]
        return "UNVERIFIED", f"{self.name} Sum/CVN mismatch in: {', '.join(bad)}; output refused"

    def fixup(self, data: bytearray, lo: int, hi: int) -> list:
        if not self.spec:
            return []
        return engines.fixup_with_spec(data, engines.load_spec(self.spec), lo, hi)


REGISTRY = {
    "e98": Plugin(
        id="e98", name="ACDelco E98", status="FULL", spec="e98",
        mcu="NXP MPC5674F (e200z7 VLE)",
        transports=["j2534"],
        notes="GM diesel (Colorado/Canyon LWN, Opel CDTi). Verified end-to-end "
              "against the preserved dump 2026-12-19."),
    "e92": Plugin(
        id="e92", name="ACDelco E92", status="PARTIAL", spec="e92",
        mcu="NXP MPC5674F (e200z7 VLE)",
        transports=["j2534"],
        notes="GM petrol sibling. Layout from PCM Hammer E92Layout; extra 32-bit "
              "sums not yet in spec; no E92 image in hand to verify against."),
    "cm2350": Plugin(
        id="cm2350", name="Continental Cummins CM2350", status="STUB",
        mcu="NXP MPC5674F (e200z7 VLE)",
        transports=["rp1210-j1939"],
        identity_markers=[b"CM2350"],
        notes="Heavy-duty diesel. Transport profile = ACS J1939 agent lineage "
              "(python-can RP1210 / HeavyDiesel patterns). No checksum spec yet."),
    "cpc3evo": Plugin(
        id="cpc3evo", name="Continental CPC3Evo", status="STUB",
        mcu="NXP MPC5674F (e200z7 VLE)",
        transports=["rp1210-j1939"],
        identity_markers=[b"CPC3"],
        notes="Freightliner common powertrain controller. Stub."),
    "dcm62v": Plugin(
        id="dcm62v", name="Delphi DCM6.2V", status="STUB",
        mcu="NXP MPC5674F (e200z7 VLE)",
        transports=["j2534", "xcp"],
        identity_markers=[b"DCM6"],
        notes="VAG diesel on the same silicon. Stub."),
    "e87": Plugin(
        id="e87", name="ACDelco E87", status="STUB",
        mcu="NXP MPC5565",
        transports=["j2534"],
        identity_markers=[b"GM_E87"],
        notes="GM 1.7 CDTi. Different MCU (MPC5565). Stub."),
}


def get_plugin(controller: str) -> Plugin:
    try:
        return REGISTRY[controller.lower()]
    except KeyError:
        raise KeyError(f"unknown controller '{controller}'; registered: "
                       f"{', '.join(REGISTRY)}")


def auto_identify(dump: Dump) -> Plugin | None:
    """FULL/PARTIAL plugins first (structural parse), then stub markers."""
    for p in REGISTRY.values():
        if p.status in ("FULL", "PARTIAL") and p.matches(dump):
            return p
    for p in REGISTRY.values():
        if p.status == "STUB" and p.matches(dump):
            return p
    return None
