"""Checksum engines — data-driven, kiviTuner-plugin style.

No OEM algorithm is hardcoded into core code. A controller's checksum
scheme lives in a JSON spec (src/acs_tuner/specs/<controller>.json):
image size, segment pointer-table layout, and which generic engines to
run. The generic engines implemented here:

  word_sum_twos_complement_be — 16-bit BE word sum, two's complement
  crc16_gm_byteswap           — reflected CRC-16 (poly 0xA001), init 0,
                                result byte-swapped (GM CVN)

To support a new controller: add a spec JSON + a plugin entry in
plugins.py. No core changes. (Universal Patcher XML export of a spec
can be generated with `spec_to_up_xml()`.)
"""
from __future__ import annotations

import json
from pathlib import Path

SPECS_DIR = Path(__file__).parent / "specs"


def load_spec(controller: str) -> dict:
    path = SPECS_DIR / f"{controller}.json"
    if not path.exists():
        raise FileNotFoundError(f"no checksum spec for controller '{controller}' at {path}")
    return json.loads(path.read_text())


def _u32(data, o): return int.from_bytes(data[o:o + 4], "big")
def _u16(data, o): return int.from_bytes(data[o:o + 2], "big")


def _blocks(data, ptr, count):
    return [(_u32(data, ptr + 8 * i), _u32(data, ptr + 8 * i + 4)) for i in range(count)]


def _word_sum_twos_complement_be(data, bl) -> int:
    total = 0
    for s, e in bl:
        a = s
        while a < e:
            total += (data[a] << 8) | data[a + 1]
            a += 2
    return (-total) & 0xFFFF


def _make_crc16_gm_table() -> tuple[int, ...]:
    """Build the reflected 0xA001 table once instead of eight bit steps/byte."""
    table = []
    for value in range(256):
        crc = value
        for _ in range(8):
            crc = ((crc >> 1) ^ 0xA001) if crc & 1 else (crc >> 1)
        table.append(crc & 0xFFFF)
    return tuple(table)


_CRC16_GM_TABLE = _make_crc16_gm_table()


def _crc16_gm(data, crc, s, e) -> int:
    """Incremental reflected CRC-16/ARC (GM engine), over inclusive [s, e]."""
    crc &= 0xFFFF
    for i in range(s, e + 1):
        crc = (crc >> 8) ^ _CRC16_GM_TABLE[(crc ^ data[i]) & 0xFF]
    return crc & 0xFFFF


def _crc16_gm_byteswap(data, bl) -> int:
    crc = 0
    for s, e in bl:
        crc = _crc16_gm(data, crc, s, e)
    return ((crc & 0xFF) << 8) | (crc >> 8)


ENGINES = {
    "word_sum_twos_complement_be": _word_sum_twos_complement_be,
    "crc16_gm_byteswap": _crc16_gm_byteswap,
}


def validate_with_spec(data: bytes, spec: dict) -> dict:
    """Validate an image against a controller spec. Same result shape
    regardless of controller — this is the all-vehicle core path."""
    if len(data) != spec["image_size"]:
        return {"applicable": False,
                "reason": f"size 0x{len(data):X} != spec 0x{spec['image_size']:X}"}
    sum_engine = ENGINES[spec["sum_engine"]]
    cvn_engine = ENGINES[spec["cvn_engine"]]
    segs, all_ok = {}, True
    for seg in spec["segments"]:
        start = _u32(data, seg["addr_ptr"])
        sb = _blocks(data, seg["sum_blocks_ptr"], seg["sum_blocks_count"])
        cb = _blocks(data, seg["cvn_blocks_ptr"], seg["cvn_blocks_count"])
        s_stored, s_calc = _u16(data, start + seg["sum_offset"]), sum_engine(data, sb)
        c_stored, c_calc = _u16(data, start + seg["cvn_offset"]), cvn_engine(data, cb)
        ok = (s_stored == s_calc) and (c_stored == c_calc)
        all_ok &= ok
        segs[seg["name"]] = {"start": hex(start),
                             "sum_stored": hex(s_stored), "sum_calc": hex(s_calc),
                             "sum_ok": s_stored == s_calc,
                             "cvn_stored": hex(c_stored), "cvn_calc": hex(c_calc),
                             "cvn_ok": c_stored == c_calc}
    return {"applicable": True, "all_sums_and_cvns_valid": all_ok, "segments": segs}


def fixup_with_spec(data: bytearray, spec: dict, lo: int, hi: int) -> list:
    sum_engine = ENGINES[spec["sum_engine"]]
    cvn_engine = ENGINES[spec["cvn_engine"]]
    fixed = []
    for seg in spec["segments"]:
        start = _u32(data, seg["addr_ptr"])
        sb = _blocks(data, seg["sum_blocks_ptr"], seg["sum_blocks_count"])
        cb = _blocks(data, seg["cvn_blocks_ptr"], seg["cvn_blocks_count"])
        if not any(s < hi and lo <= e for s, e in sb + cb):
            continue
        new_cvn = cvn_engine(data, cb)
        data[start + seg["cvn_offset"]:start + seg["cvn_offset"] + 2] = new_cvn.to_bytes(2, "big")
        new_sum = sum_engine(data, sb)
        data[start + seg["sum_offset"]:start + seg["sum_offset"] + 2] = new_sum.to_bytes(2, "big")
        fixed.append(seg["name"])
    return fixed


def spec_to_up_xml(spec: dict) -> str:
    """Universal-Patcher-style XML describing the scheme (for interop)."""
    lines = ['<?xml version="1.0" encoding="utf-8"?>',
             f'<ChecksumSpec controller="{spec["controller"]}" '
             f'sumEngine="{spec["sum_engine"]}" cvnEngine="{spec["cvn_engine"]}">']
    for seg in spec["segments"]:
        lines.append(
            f'  <Segment name="{seg["name"]}" addrPtr="0x{seg["addr_ptr"]:X}" '
            f'sumOffset="0x{seg["sum_offset"]:X}" cvnOffset="0x{seg["cvn_offset"]:X}" />')
    lines.append("</ChecksumSpec>")
    return "\n".join(lines) + "\n"
