"""Unit tests for acs_tuner (09_TUNER). Run with the project venv:
  .venv/bin/python -m pytest tests/ -q
Dump-dependent tests skip cleanly when the preserved dump copy is absent.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from acs_tuner.dump import Dump, make_working_copy          # noqa: E402
from acs_tuner.identity import parse_descriptor, extract_identifiers  # noqa: E402
from acs_tuner.checksum import ALGORITHMS, run_attack, verify_image, _crc16  # noqa: E402
from acs_tuner import checksum as checksum_module                  # noqa: E402
from acs_tuner import engines as engines_module                    # noqa: E402
from acs_tuner.definitions import parse_cluster, convert    # noqa: E402
from acs_tuner.transport import BenchGuard, BenchGuardError, open_device  # noqa: E402
from acs_tuner.cli import main                              # noqa: E402

TUNER = Path(__file__).resolve().parents[1]
DUMP_PATH = TUNER / "work" / "dump" / "Stock_Dump_55543455_ORIGINAL.bin"
CALIB = TUNER / "work" / "source_material" / "calibration_library"
EXPECTED_DUMP_SHA256 = "41442c1ebb862097e8825404d4d7ca700c52651cb5c36c560a7045e58c29f00e"

needs_dump = pytest.mark.skipif(not DUMP_PATH.exists(), reason="dump copy not present")


def _synthetic_descriptor(field_a=0x6862, chk=0x6FCF, rev=b"AB", pn=b"12677071"):
    raw = struct.pack(">HH", field_a, 0x8102) + b"\x20\x00\xc1"
    raw += struct.pack(">H", chk) + rev + b"\xff\xff\x00\x00\x00" + pn
    assert len(raw) == 24
    return raw


class _FakeDump:
    def __init__(self, data): self.data = data
    def slice(self, a, b): return self.data[a:b]


def test_descriptor_parse_synthetic():
    rec = _synthetic_descriptor()
    blob = b"\x00" * 0x100 + rec
    d = parse_descriptor(_FakeDump(blob), 0x102)
    assert d is not None
    assert d.field_a == 0x6862 and d.checksum_candidate == 0x6FCF
    assert d.revision == "AB" and d.part_number == "12677071"


def test_descriptor_rejects_garbage():
    assert parse_descriptor(_FakeDump(b"\x00" * 64), 0x20) is None


def test_crc16_known_vectors():
    # CRC-16/ARC("123456789") = 0xBB3D ; CRC-16/X25 = 0x906E ; CCITT-FALSE = 0x29B1
    assert ALGORITHMS["crc16_arc"](b"123456789") == 0xBB3D
    assert ALGORITHMS["crc16_x25"](b"123456789") == 0x906E
    assert ALGORITHMS["crc16_ccitt_false"](b"123456789") == 0x29B1
    assert ALGORITHMS["crc16_modbus"](b"123456789") == 0x4B37


def test_engine_crc16_gm_matches_reflected_vector_and_is_incremental():
    data = bytes((i * 31 + 7) & 0xFF for i in range(4096))
    known = b"123456789"
    expected = ALGORITHMS["crc16_arc"](known)
    assert expected == 0xBB3D
    assert engines_module._crc16_gm(known, 0, 0, len(known) - 1) == expected
    assert checksum_module._crc_gm(known, 0, 0, len(known) - 1) == expected

    whole = engines_module._crc16_gm(data, 0, 0, len(data) - 1)
    first = engines_module._crc16_gm(data, 0, 0, 2047)
    split = engines_module._crc16_gm(data, first, 2048, len(data) - 1)
    assert split == whole



def test_sum_variants():
    assert ALGORITHMS["sum16_be"](b"\x00\x01\x00\x02") == 3
    assert ALGORITHMS["crc32_lo16"](b"123456789") == (0xCBF43926 & 0xFFFF)


@needs_dump
def test_dump_hash_matches_dell_record():
    d = Dump(DUMP_PATH)
    assert d.sha256 == EXPECTED_DUMP_SHA256
    assert d.size == 4194304


@needs_dump
def test_identity_extraction_and_verdict():
    rep = extract_identifiers(Dump(DUMP_PATH))
    values = [v for _, v in rep.os_ids]
    assert "GM_E2013G5049021_P24" in values
    assert "GM_E2013G506B011_P24" in values
    assert len(rep.descriptors) == 5
    assert [d.part_number for d in rep.descriptors] == [
        "12677071", "12671351", "12671356", "12677695", "12676828"]
    assert rep.verdict["controller_family"].startswith("ACDelco E98")
    assert rep.verdict["confidence"] == "CONFIRMED"


@needs_dump
def test_checksum_e98_scheme_verifies_stock():
    from acs_tuner.checksum import validate_e98
    d = Dump(DUMP_PATH)
    status, _ = verify_image(d)
    assert status == "VERIFIED"
    res = validate_e98(d.data)
    assert res["all_sums_and_cvns_valid"] is True
    assert set(res["segments"]) == {"OS", "System", "Fuel", "Speedo", "EngineDiag", "Engine"}
    # ACS descriptor field_a == PCM Hammer segment Sum for the 5 cal segments
    rep = extract_identifiers(d)
    by_start = {s["start"]: s for s in res["segments"].values()}
    for desc in rep.descriptors:
        seg = by_start[hex(desc.offset - 2)]
        assert int(seg["sum_stored"], 16) == desc.field_a


@needs_dump
def test_checksum_corrupted_copy_fails(tmp_path):
    work = make_working_copy(Dump(DUMP_PATH), tmp_path)
    data = bytearray(work.read_bytes())
    data[0x404C4] ^= 0xFF
    work.write_bytes(bytes(data))
    status, _ = verify_image(Dump(work))
    assert status == "UNVERIFIED"


def test_attack_runs_and_reports(monkeypatch):
    """Exercise the checksum search on small fixture regions, not 4 MiB E98.

    The production diagnostic can be intentionally expensive; the unit test
    needs to verify enumeration/reporting, not repeat a full historical dump
    search on every project test run.
    """
    offsets = (0x80, 0x100, 0x180, 0x200, 0x280)
    ends = {offset: offset + 0x60 for offset in offsets}
    monkeypatch.setattr(checksum_module, "DESCRIPTOR_OFFSETS", offsets)
    monkeypatch.setattr(checksum_module, "SEGMENT_ENDS", ends)

    class FixtureDump:
        def __init__(self):
            self.data = bytearray(b"\x00" * 0x400)
            for offset in offsets:
                record = (struct.pack(">HH", 0x6862, 0x8102)
                          + b"\x20\x00\xc1"
                          + struct.pack(">H", 0x6FCF)
                          + b"AB\xff\xff\x00\x00\x00"
                          + b"12677071")
                self.data[offset - 2:offset + 22] = record

        def slice(self, start, end):
            return bytes(self.data[start:end])

    result = run_attack(FixtureDump())
    assert result["combinations_tested"] > 1000
    # any claimed consistent scheme must cover all five segments
    if result["consistent_scheme"]:
        assert result["consistent_scheme"]["segments"] >= 5


def test_definitions_cluster_parse():
    c = parse_cluster(CALIB / "calreg_winols_cluster_1.yaml")
    assert c["count"] == 465 and c["start"] == 0x0404C4 and c["end"] == 0x056BE7


def test_definitions_conversion_counts(tmp_path):
    report = convert(CALIB, tmp_path)
    assert report["addresses_claimed_in_library"] == 853
    assert report["region_entries_out"] == 4
    assert report["individual_addresses_out"] == 0
    model = json.loads((tmp_path / "acs_e98_definitions.json").read_text())
    assert sum(r["count"] for r in model["regions"]) == 853
    assert "<XDFFORMAT" in (tmp_path / "acs_e98_definitions.xdf").read_text()


def test_bench_guard_blocks_unprepared():
    with pytest.raises(BenchGuardError):
        open_device("j2534")
    with pytest.raises(BenchGuardError):
        BenchGuard().require()


@needs_dump
def test_working_copy_and_cli_tune_refuses(tmp_path):
    d = Dump(DUMP_PATH)
    work = make_working_copy(d, tmp_path)
    assert hashlib.sha256(work.read_bytes()).hexdigest() == EXPECTED_DUMP_SHA256
    # without fixup the edited copy cannot verify -> refused, output removed
    rc = main(["tune", str(DUMP_PATH), "0x404C4", "FF", "--out", str(tmp_path / "o"),
               "--no-fixup"])
    assert rc == 3
    assert not (tmp_path / "o" / "tuned_candidate.bin").exists()
    # original untouched
    assert Dump(DUMP_PATH).sha256 == EXPECTED_DUMP_SHA256


@needs_dump
def test_cli_tune_with_fixup_verifies(tmp_path):
    rc = main(["tune", str(DUMP_PATH), "0x404C4", "FF", "--out", str(tmp_path / "t")])
    assert rc == 0
    cand = tmp_path / "t" / "tuned_candidate.bin"
    assert cand.exists()
    status, _ = verify_image(Dump(cand))
    assert status == "VERIFIED"
    assert Dump(DUMP_PATH).sha256 == EXPECTED_DUMP_SHA256


@needs_dump
def test_cli_identify_and_transport_demo(capsys):
    assert main(["identify", str(DUMP_PATH)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"]["controller_family"].startswith("ACDelco E98")
    assert main(["transport-demo", str(DUMP_PATH)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["readback_matches_dump"] is True
    assert out["os_id"] == "GM_E2013G5049021_P24"
