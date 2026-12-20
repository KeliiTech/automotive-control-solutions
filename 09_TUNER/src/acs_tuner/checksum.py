"""Step 3 — CHECKSUM ATTACK.

Targets: the five segment descriptors each carry two unexplained u16
fields (field_a and the candidate checksum field). ACS tested 640
hypotheses in Jun 2026 (8 simple algorithms) — 0 matched. This module
runs a much wider attack: a CRC-16 parameter catalogue, CRC-32 variants,
sums, Fletcher/Adler, over multiple plausible segment-region definitions,
against both fields in both byte orders.

ME7Sum rule: `verify_image()` only returns VERIFIED when a scheme in
SCHEMES reproduces the stored value on the stock image for EVERY
segment. Until then the scheme registry is empty and the CLI refuses
to emit any tuned file. A negative attack result is a result: it is
evidence for the "no in-image checksum / programming-time CRC"
hypothesis (LamboTool MED9.1 precedent, 2026-12-19 research §6.3).
"""
from __future__ import annotations

import json
import zlib
from pathlib import Path

from .dump import Dump
from .identity import DESCRIPTOR_OFFSETS, parse_descriptor

# ---------------------------------------------------------------- algorithms
def _reflect(v: int, bits: int) -> int:
    r = 0
    for _ in range(bits):
        r = (r << 1) | (v & 1)
        v >>= 1
    return r

def _crc16(data: bytes, poly: int, init: int, refin: bool, refout: bool, xorout: int) -> int:
    # MSB-first over (optionally reflected) input bytes; reflect the
    # register at the end when refout is set. Verified against the
    # reveng CRC catalogue check values for "123456789" (11 models).
    crc = init
    for b in data:
        if refin:
            b = _reflect(b, 8)
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ poly) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    if refout:
        crc = _reflect(crc, 16)
    return crc ^ xorout

# name, poly, init, refin, refout, xorout  (reveng CRC catalogue, CRC-16)
CRC16_CATALOG = [
    ("crc16_arc",        0x8005, 0x0000, True,  True,  0x0000),
    ("crc16_modbus",     0x8005, 0xFFFF, True,  True,  0x0000),
    ("crc16_maxim",      0x8005, 0x0000, True,  True,  0xFFFF),
    ("crc16_usb",        0x8005, 0xFFFF, True,  True,  0xFFFF),
    ("crc16_ccitt_false",0x1021, 0xFFFF, False, False, 0x0000),
    ("crc16_xmodem",     0x1021, 0x0000, False, False, 0x0000),
    ("crc16_x25",        0x1021, 0xFFFF, True,  True,  0xFFFF),
    ("crc16_kermit",     0x1021, 0x0000, True,  True,  0x0000),
    ("crc16_aug_ccitt",  0x1021, 0x1D0F, False, False, 0x0000),
    ("crc16_genibus",    0x1021, 0xFFFF, False, False, 0xFFFF),
    ("crc16_mcrf4xx",    0x1021, 0xFFFF, True,  True,  0x0000),
    ("crc16_riello",     0x1021, 0xB2AA, True,  True,  0x0000),
    ("crc16_tms37157",   0x1021, 0x89EC, True,  True,  0x0000),
    ("crc16_a",          0x1021, 0xC6C6, True,  True,  0x0000),
    ("crc16_dnp",        0x3D65, 0x0000, True,  True,  0xFFFF),
    ("crc16_en13757",    0x3D65, 0x0000, False, False, 0xFFFF),
    ("crc16_t10dif",     0x8BB7, 0x0000, False, False, 0x0000),
    ("crc16_teledisk",   0xA097, 0x0000, False, False, 0x0000),
    ("crc16_cdma2000",   0xC867, 0xFFFF, False, False, 0x0000),
    ("crc16_ibm3740",    0x1021, 0xFFFF, False, False, 0x0000),
    ("crc16_buypass",    0x8005, 0x0000, False, False, 0x0000),
    ("crc16_dds110",     0x8005, 0x800D, False, False, 0x0000),
]

def _sum16(data: bytes, byteorder: str) -> int:
    total = 0
    for i in range(0, len(data) - 1, 2):
        total += int.from_bytes(data[i:i + 2], byteorder)
    if len(data) % 2:
        total += data[-1] << 8 if byteorder == "big" else data[-1]
    return total & 0xFFFF

def _fletcher16(data: bytes) -> int:
    s1 = s2 = 0
    for b in data:
        s1 = (s1 + b) % 255
        s2 = (s2 + s1) % 255
    return (s2 << 8) | s1

ALGORITHMS = {}
for _name, _p, _i, _ri, _ro, _x in CRC16_CATALOG:
    ALGORITHMS[_name] = (lambda p, i, ri, ro, x: lambda d: _crc16(d, p, i, ri, ro, x))(_p, _i, _ri, _ro, _x)
ALGORITHMS.update({
    "sum8": lambda d: sum(d) & 0xFF,
    "sum16_be": lambda d: _sum16(d, "big"),
    "sum16_le": lambda d: _sum16(d, "little"),
    "sum16_be_comp": lambda d: (-_sum16(d, "big")) & 0xFFFF,
    "sum16_le_comp": lambda d: (-_sum16(d, "little")) & 0xFFFF,
    "sum16_be_onescomp": lambda d: (~_sum16(d, "big")) & 0xFFFF,
    "sum32_be_lo16": lambda d: sum(int.from_bytes(d[i:i+4], "big") for i in range(0, len(d) - 3, 4)) & 0xFFFF,
    "sum32_be_hi16": lambda d: (sum(int.from_bytes(d[i:i+4], "big") for i in range(0, len(d) - 3, 4)) >> 16) & 0xFFFF,
    "crc32_lo16": lambda d: zlib.crc32(d) & 0xFFFF,
    "crc32_hi16": lambda d: (zlib.crc32(d) >> 16) & 0xFFFF,
    "crc32c_lo16": lambda d: _crc32c(d) & 0xFFFF,
    "adler32_lo16": lambda d: zlib.adler32(d) & 0xFFFF,
    "adler32_hi16": lambda d: (zlib.adler32(d) >> 16) & 0xFFFF,
    "fletcher16": _fletcher16,
})

_CRC32C_TABLE = None
def _crc32c(data: bytes) -> int:
    global _CRC32C_TABLE
    if _CRC32C_TABLE is None:
        poly = 0x82F63B78
        _CRC32C_TABLE = []
        for n in range(256):
            c = n
            for _ in range(8):
                c = (c >> 1) ^ poly if c & 1 else c >> 1
            _CRC32C_TABLE.append(c)
    crc = 0xFFFFFFFF
    for b in data:
        crc = _CRC32C_TABLE[(crc ^ b) & 0xFF] ^ (crc >> 8)
    return crc ^ 0xFFFFFFFF

# ------------------------------------------------------------------- regions
# Segment data spans between descriptor records (ACS segment correlation).
SEGMENT_ENDS = {0x40002: 0x42702, 0x42702: 0x44702, 0x44702: 0x46502,
                0x46502: 0x67532, 0x67532: 0x1C0000}

def region_variants(dump: Dump, desc_off: int):
    """Plausible (name, bytes) region definitions for one segment."""
    end = SEGMENT_ENDS[desc_off]
    variants = {
        "desc_to_next": dump.slice(desc_off - 2, end - 2),
        "desc_plus2_to_next": dump.slice(desc_off, end - 2),
        "data_after_desc": dump.slice(desc_off + 20, end - 2),
        "pn_end_to_next": dump.slice(desc_off + 20, end - 2),
        "seg_start_to_next": dump.slice(desc_off - 2 + 0x10, end - 2),
        "full_span": dump.slice(desc_off - 2, end + 20),
    }
    # zeroed-checksum-field variant of desc_to_next (chk bytes at +7..+8 rel to desc_off-2+5)
    raw = bytearray(variants["desc_to_next"])
    raw[7:9] = b"\x00\x00"
    variants["desc_to_next_chk_zeroed"] = bytes(raw)
    raw2 = bytearray(variants["desc_to_next"])
    raw2[0:2] = b"\x00\x00"
    variants["desc_to_next_fielda_zeroed"] = bytes(raw2)
    return variants

# -------------------------------------------------------------------- attack
def run_attack(dump: Dump) -> dict:
    tested = 0
    matches = []
    per_segment = {}
    for off in DESCRIPTOR_OFFSETS:
        desc = parse_descriptor(dump, off)
        if desc is None:
            continue
        targets = {
            "checksum_candidate_be": desc.checksum_candidate,
            "checksum_candidate_le": int.from_bytes(desc.checksum_candidate.to_bytes(2, "big"), "little"),
            "field_a_be": desc.field_a,
            "field_a_le": int.from_bytes(desc.field_a.to_bytes(2, "big"), "little"),
        }
        seg_matches = []
        for rname, region in region_variants(dump, off).items():
            for aname, fn in ALGORITHMS.items():
                val = fn(region)
                tested += 1
                for tname, tval in targets.items():
                    if val == tval:
                        m = {"segment": hex(off), "region": rname, "algorithm": aname,
                             "target": tname, "value": hex(val)}
                        matches.append(m)
                        seg_matches.append(m)
        per_segment[hex(off)] = {"part_number": desc.part_number, "matches": seg_matches}
    return {
        "combinations_tested": tested,
        "matches": matches,
        "per_segment": per_segment,
        "consistent_scheme": _consistent_scheme(matches),
        "hypothesis_no_in_image_checksum": (
            "SUPPORTED (not proven)" if not matches else "WEAKENED — a field matched somewhere"),
    }

def _consistent_scheme(matches):
    """A scheme is only real if the SAME (region, algorithm, target)
    reproduces the stored field for all five segments."""
    from collections import Counter
    keys = Counter((m["region"], m["algorithm"], m["target"]) for m in matches)
    for key, count in keys.items():
        if count >= 5:
            return {"region": key[0], "algorithm": key[1], "target": key[2], "segments": count}
    return None

# ------------------------------------------- verified scheme: E98 Sum + CVN
# Source: PCM Hammer (E98 fork) FileValidator.cs — E98Layout, CalcE92Sum,
# CalcE92Cvn, Crc16Gm — reproduced independently in Python here and
# validated against the preserved dump on 2026-12-19: all six master
# segments' Sums AND CVNs reproduce exactly (see build report). This is
# also the resolution of the ACS descriptor mystery: the five ACS segment
# descriptors are the five calibration segments' headers — 'field_a' is
# the segment Sum; the OS segment (start 0x20000) has no ACS descriptor.
# (name, addrPtr, cvnOffset, cvnBlockPtr, cvnBlockCount, sumOffset, sumBlockPtr, sumBlockCount)
E98_LAYOUT = [
    ("OS",         0x20036, 0x30, 0x20046, 4, 0x10, 0x20066, 3),
    ("System",     0x20082, 0x20, 0x2008A, 2, 0x00, 0x2009A, 1),
    ("Fuel",       0x200A6, 0x20, 0x200AE, 2, 0x00, 0x200BE, 1),
    ("Speedo",     0x200CA, 0x20, 0x200D2, 2, 0x00, 0x200E2, 1),
    ("EngineDiag", 0x200EE, 0x20, 0x200F6, 2, 0x00, 0x20106, 1),
    ("Engine",     0x20112, 0x20, 0x2011A, 2, 0x00, 0x2012A, 1),
]

def _u32(data, o): return int.from_bytes(data[o:o + 4], "big")
def _u16(data, o): return int.from_bytes(data[o:o + 2], "big")

def _blocks(data, ptr, count):
    return [(_u32(data, ptr + 8 * i), _u32(data, ptr + 8 * i + 4)) for i in range(count)]

def _calc_sum(data, bl) -> int:
    total = 0
    for s, e in bl:
        a = s
        while a < e:
            total += (data[a] << 8) | data[a + 1]
            a += 2
    return (-total) & 0xFFFF

def _crc_gm(data, crc, s, e) -> int:
    crc &= 0xFFFF
    for i in range(s, e + 1):
        crc ^= data[i]
        for _ in range(8):
            crc = ((crc >> 1) ^ 0xA001) & 0xFFFF if crc & 1 else (crc >> 1) & 0xFFFF
    return crc

def _calc_cvn(data, bl) -> int:
    crc = 0
    for s, e in bl:
        crc = _crc_gm(data, crc, s, e)
    return ((crc & 0xFF) << 8) | (crc >> 8)

def validate_e98(data: bytes) -> dict:
    """Full E98 Sum+CVN validation — now delegated to the data-driven
    engine spec (specs/e98.json) so the E98 scheme is data, not core
    code. Kept as a named wrapper for the E98 lead case."""
    from . import engines
    return engines.validate_with_spec(data, engines.load_spec("e98"))

def fixup_e98(data: bytearray, lo: int, hi: int) -> list:
    """Recompute Sum+CVN for every master segment whose covered blocks
    intersect [lo, hi). Order: CVN first, then Sum (Sum blocks cover the
    stored CVN bytes for some segments). Returns segment names fixed."""
    fixed = []
    for name, addrPtr, cvnOff, cvnPtr, cvnCnt, sumOff, sumPtr, sumCnt in E98_LAYOUT:
        start = _u32(data, addrPtr)
        sb = _blocks(data, sumPtr, sumCnt)
        cb = _blocks(data, cvnPtr, cvnCnt)
        covered = sb + cb
        if not any(s < hi and lo <= e for s, e in covered):
            continue
        new_cvn = _calc_cvn(data, cb)
        data[start + cvnOff:start + cvnOff + 2] = new_cvn.to_bytes(2, "big")
        new_sum = _calc_sum(data, sb)
        data[start + sumOff:start + sumOff + 2] = new_sum.to_bytes(2, "big")
        fixed.append(name)
    return fixed

SCHEMES = {"e98_sum_cvn (PCM Hammer FileValidator, reproduced)": "e98"}

def verify_image(dump: Dump) -> tuple[str, str]:
    """VERIFIED only when the registered E98 scheme fully reproduces
    every master segment's Sum and CVN on this image (ME7Sum rule)."""
    res = validate_e98(dump.data)
    if res.get("applicable") and res.get("all_sums_and_cvns_valid"):
        return "VERIFIED", "E98 scheme: all 6 master segments' Sums and CVNs reproduce"
    if not res.get("applicable"):
        return "UNVERIFIED", f"not an E98-sized image ({res.get('reason')}); output refused (ME7Sum rule)"
    bad = [n for n, s in res["segments"].items() if not (s["sum_ok"] and s["cvn_ok"])]
    return "UNVERIFIED", f"E98 Sum/CVN mismatch in: {', '.join(bad)}; output refused (ME7Sum rule)"

def save_attack_report(result: dict, path: Path):
    Path(path).write_text(json.dumps(result, indent=2))
