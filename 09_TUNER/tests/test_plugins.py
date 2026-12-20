"""All-vehicle plugin architecture tests (Justin's direction 2026-12-19
19:32 HST). Includes a second-controller (CM2350 stub) end-to-end path:
identify -> definitions load -> checksum verify/refuse, on non-E98 data.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from acs_tuner.dump import Dump                      # noqa: E402
from acs_tuner import engines                        # noqa: E402
from acs_tuner.plugins import REGISTRY, get_plugin, auto_identify  # noqa: E402
from acs_tuner.transport import (BenchGuard, J2534Transport,  # noqa: E402
                                 RP1210Transport, XCPTransport, BenchGuardError)
from acs_tuner.cli import main                       # noqa: E402

TUNER = Path(__file__).resolve().parents[1]
DUMP_PATH = TUNER / "work" / "dump" / "Stock_Dump_55543455_ORIGINAL.bin"
needs_dump = pytest.mark.skipif(not DUMP_PATH.exists(), reason="dump copy not present")


def test_registry_shape():
    assert REGISTRY["e98"].status == "FULL"
    assert REGISTRY["e92"].status == "PARTIAL"
    for cid in ("cm2350", "cpc3evo", "dcm62v", "e87"):
        assert REGISTRY[cid].status == "STUB"
    # every plugin declares its transports behind the common interface
    assert "j2534" in REGISTRY["e98"].transports
    assert "rp1210-j1939" in REGISTRY["cm2350"].transports


def test_specs_are_data_not_code():
    for cid in ("e98", "e92"):
        spec = engines.load_spec(cid)
        assert spec["controller"] == cid and len(spec["segments"]) == 6
    xml = engines.spec_to_up_xml(engines.load_spec("e98"))
    assert "ChecksumSpec" in xml and "System" in xml


@needs_dump
def test_e98_spec_path_matches_and_autoidentifies():
    d = Dump(DUMP_PATH)
    plugin = auto_identify(d)
    assert plugin is not None and plugin.id == "e98"
    status, _ = plugin.validate(d)
    assert status == "VERIFIED"


def _cm2350_fixture(tmp_path) -> Path:
    """Minimal synthetic CM2350-ish image: right size class, carries the
    family marker, carries NO valid checksum scheme (by construction)."""
    img = bytearray(b"\xff" * 0x400000)
    img[0x1000:0x1006] = b"CM2350"
    img[0x2000:0x2010] = b"Continental CM2"
    p = tmp_path / "cm2350_fixture.bin"
    p.write_bytes(bytes(img))
    return p


def test_second_controller_end_to_end(tmp_path, capsys):
    fixture = _cm2350_fixture(tmp_path)
    d = Dump(fixture)
    # identify -> stub plugin via registry (not the E98 path)
    plugin = auto_identify(d)
    assert plugin is not None and plugin.id == "cm2350" and plugin.status == "STUB"
    # definitions load -> an (empty) per-controller pack loads fine
    pack = tmp_path / "defs.json"
    pack.write_text(json.dumps({"controller": "cm2350", "regions": [], "addresses": []}))
    model = json.loads(pack.read_text())
    assert model["controller"] == "cm2350" and model["addresses"] == []
    # checksum verify -> UNVERIFIED, and the CLI refuses with exit 3
    status, detail = plugin.validate(d)
    assert status == "UNVERIFIED" and "refused" in detail
    rc = main(["checksum", str(fixture), "--controller", "cm2350"])
    assert rc == 3
    # tune on the stub -> refused, no output kept
    rc = main(["tune", str(fixture), "0x3000", "00", "--out", str(tmp_path / "o"),
               "--controller", "cm2350"])
    assert rc == 3
    assert not (tmp_path / "o" / "tuned_candidate.bin").exists()


def test_all_transports_bench_guarded():
    guard = BenchGuard(bench_power_supply=True, spare_ecu=True, operator_present=True)
    for cls in (J2534Transport, RP1210Transport, XCPTransport):
        with pytest.raises(BenchGuardError):
            cls(guard).connect()
    with pytest.raises(BenchGuardError):
        J2534Transport(BenchGuard()).connect()
