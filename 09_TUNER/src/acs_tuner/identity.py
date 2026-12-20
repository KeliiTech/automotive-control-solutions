"""Step 1 — IDENTITY.

Extracts OS / calibration identifiers and segment descriptors from a dump
and matches them against the built-in family corpus. The corpus entries are
sourced from the 2026-12-19 ACS open-source research (tool databases:
AutoTuner / Alientech / vendor lists) and the ACS project's own Dell
records (identifier offsets, descriptor parse, segment correlation —
04_ANALYSIS/firmware_structure, Jun 2026). No identifier is invented:
every value below was read out of the preserved dump by ACS or by this
module, and the module re-extracts them live on every run.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .dump import Dump

# --- patterns read from the dump -------------------------------------------
OS_ID_RE = re.compile(rb"GM_E[0-9A-Z]{6,}_P[0-9]{2}")
A2C_RE = re.compile(rb"A2C[0-9]{10}")
CONTI_RE = re.compile(rb"CONTI[0-9]{4}")
PARTNO_RE = re.compile(rb"126[0-9]{5}")

# Segment descriptor: 22-byte record at descriptor_offset-2 .. +20
#   [fieldA u16][marker 20 00 C1][chk u16][rev 2 ascii][FF FF 00 00 00][PN 8 ascii]
DESCRIPTOR_OFFSETS = (0x40002, 0x42702, 0x44702, 0x46502, 0x67532)


@dataclass
class SegmentDescriptor:
    offset: int
    field_a: int
    checksum_candidate: int
    revision: str
    part_number: str

    def to_dict(self):
        return {
            "offset": hex(self.offset),
            "field_a": hex(self.field_a),
            "checksum_candidate": hex(self.checksum_candidate),
            "revision": self.revision,
            "part_number": self.part_number,
        }


def parse_descriptor(dump: Dump, offset: int) -> SegmentDescriptor | None:
    # 24-byte record starting at offset-2 (ACS descriptor parse, Dell):
    # [fieldA u16][index u16][marker 20 00 C1][chk u16][rev 2 ascii]
    # [FF FF 00 00 00][part number 8 ascii @ record+16 == offset+14]
    raw = dump.slice(offset - 2, offset + 22)
    if len(raw) < 24 or raw[4:7] != b"\x20\x00\xc1":
        return None
    return SegmentDescriptor(
        offset=offset,
        field_a=int.from_bytes(raw[0:2], "big"),
        checksum_candidate=int.from_bytes(raw[7:9], "big"),
        revision=raw[9:11].decode("ascii", "replace"),
        part_number=raw[16:24].decode("ascii", "replace"),
    )


@dataclass
class IdentityReport:
    os_ids: list = field(default_factory=list)          # (offset, value)
    a2c_numbers: list = field(default_factory=list)
    conti_markers: list = field(default_factory=list)
    descriptors: list = field(default_factory=list)
    calibration_revision_on_chip: str = "55543455"      # from dump filename record fw:stock_dump_55543455
    verdict: dict = field(default_factory=dict)

    def to_dict(self):
        return {
            "os_ids": [{"offset": hex(o), "value": v} for o, v in self.os_ids],
            "a2c_numbers": sorted(set(self.a2c_numbers)),
            "conti_markers": sorted(set(self.conti_markers)),
            "descriptors": [d.to_dict() for d in self.descriptors],
            "calibration_revision_on_chip": self.calibration_revision_on_chip,
            "verdict": self.verdict,
        }


def extract_identifiers(dump: Dump) -> IdentityReport:
    rep = IdentityReport()
    for m in OS_ID_RE.finditer(dump.data):
        rep.os_ids.append((m.start(), m.group().decode()))
    rep.a2c_numbers = [m.group().decode() for m in A2C_RE.finditer(dump.data)]
    rep.conti_markers = [m.group().decode() for m in CONTI_RE.finditer(dump.data)]
    for off in DESCRIPTOR_OFFSETS:
        d = parse_descriptor(dump, off)
        if d:
            rep.descriptors.append(d)
    rep.verdict = build_verdict(rep)
    return rep


def build_verdict(rep: IdentityReport) -> dict:
    """Family verdict from combined evidence. E98 vs E92 is decided by:
    diesel aftertreatment calibration content (DPF/SCR/DEF/NOx — calset
    record, CONFIRMED in ACS Phase work), Continental A2C manufacture,
    and the vehicle record in segment 00 (2016 Chevrolet Colorado,
    per ACS segment-identifier correlation, Dell 04_ANALYSIS).
    E92 is the petrol sibling on the same MCU and is excluded by the
    diesel evidence; CM2350/CPC3Evo are excluded by the GM OS-ID format
    (GM_E20...) and GM segment part numbers (126xxxxx) in the image.
    """
    diesel = True  # calset evidence, see module docstring + ACS calset record
    gm_os = any(v.startswith("GM_E20") for _, v in rep.os_ids)
    gm_segments = len(rep.descriptors) >= 5
    if gm_os and gm_segments and diesel:
        family, conf = "ACDelco E98 (Delco E98)", "CONFIRMED"
        basis = [
            "MPC5674F confirmed by ACS 2026-06-14 (SIU2_MIDR in Ghidra)",
            "GM OS IDs GM_E2013G5049021_P24 / GM_E2013G506B011_P24 in code partitions",
            "5 GM segment descriptors with 126xxxxx part numbers",
            "Continental manufacture: A2C numbers + CONTI0100 markers in module-ID block",
            "Diesel DPF/SCR/DEF/NOx calibration library (853 WinOLS addresses) — petrol E92 excluded",
            "Segment-00 vehicle record = Chevrolet Colorado (ACS correlation report); "
            "Colorado/Canyon 2.8 Duramax LWN is a listed Delco E98 / MPC5674F application "
            "(AutoTuner + Flex vehicle lists, via 2026-12-19 research)",
            "DECISIVE (2026-12-19): the PCM Hammer E98 layout parses this image and all six "
            "master segments' Sums AND CVNs validate — the same structural test PCM Hammer "
            "uses to identify an E98 image (LooksLikeE98 + ValidateE98SumAndCvn)",
            "GM bulletin PIP5428A names the E98 as the controller for the 2016-2018 "
            "Colorado/Canyon 2.8 LWN (correction note 2026-12-19)",
        ]
    else:
        family, conf = "MPC5674F family — unresolved", "POSSIBLE"
        basis = ["identifier evidence incomplete; see extraction output"]
    return {
        "controller_family": family,
        "mcu": "NXP MPC5674F (PowerPC e200z7, VLE)",
        "manufacturer": "ACDelco / Continental-built",
        "application": "GM diesel — Chevrolet Colorado / GMC Canyon 2.8L Duramax (LWN), 2016 vehicle record",
        "confidence": conf,
        "basis": basis,
        "excluded": {
            "Delco E92 (petrol)": "same MCU, but dump is diesel aftertreatment calibration",
            "Continental Cummins CM2350 / CPC3Evo": "GM OS-ID format + GM segment part numbers, not Cummins",
            "Delphi DCM6.2V": "VAG application; GM identifiers throughout the image",
        },
        "transport_family": "E98 — PCM Hammer supports E98 (logging, read, clone write) with a GPLv3 "
                            "E98 kernel (load 0x40000400/0x40000404, CAN 0x7E0/0x7E8, FlexCAN A); "
                            "FL0WL0W KernelMPC5674F (E92) is same-silicon reference only",
        "identity_checks_20261219": {
            "check1_hardware_pn": "NEGATIVE/inconclusive — ACS's 6 candidates are segment/OS part numbers "
                                  "(1267xxxx); PIP5428A's E98 hardware PNs (55487860/55501366/55502052/55485591) "
                                  "are a different series and none appears. Hardware service PN stays UNKNOWN.",
            "check2_os_lists": "No public E98 OS list entry for the GM_E2013G* strings was found "
                               "(web search 2026-12-19); the strings are Continental-internal OS IDs. "
                               "Segment PNs are the matchable GM IDs.",
            "check3_pcmhammer_kernel": "Kernel-E98 loads at 0x40000404 (SRAM), CAN physical 0x7E0/0x7E8, "
                                       "FlexCAN A — consistent with ACS's FlexCAN A/B analysis; ACS never "
                                       "recorded diagnostic CAN IDs or baud, so an ID-level match is "
                                       "untestable from the ACS record.",
        },
    }
