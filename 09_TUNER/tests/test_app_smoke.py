"""Smoke tests for the ACS desktop app (09_TUNER/app).

Runs the real window offscreen against a copy of the preserved dump when
one is available on this machine; skips cleanly elsewhere. The corpus and
dump are local-only materials, so these tests never require them in CI.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

APP_DIR = Path(__file__).resolve().parent.parent / "app"
TUNER_DIR = APP_DIR.parent
sys.path.insert(0, str(APP_DIR))

import pytest  # noqa: E402

pytest.importorskip("PySide6", reason="desktop app needs PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

DUMP = TUNER_DIR / "work" / "dump" / "Stock_Dump_55543455_ORIGINAL.bin"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_corpus_index_parses_headers(qapp, tmp_path):
    from corpus import CorpusIndex
    sample = tmp_path / "mini.c"
    sample.write_text(
        "/* ============================================================\n"
        " * Function: demo_func\n"
        " * Entry:    00001000\n"
        " * Body:     00001000 - 0000103F\n"
        " * ============================================================ */\n"
        "void demo_func(void) { return; }\n")
    idx = CorpusIndex(sample)
    assert len(idx) == 1
    assert idx.functions[0]["name"] == "demo_func"
    assert "demo_func" in idx.body(idx.functions[0])


@pytest.mark.skipif(not DUMP.exists(), reason="preserved dump is local-only")
def test_window_loads_real_dump(qapp):
    import acs_app
    win = acs_app.MainWindow()
    win.load_file(DUMP)
    assert win.status == "VERIFIED"
    assert len(win.segments) == 6
    assert all(s["ok"] for s in win.segments)
    assert (win.identity.verdict or {}).get(
        "controller_family", "").startswith("ACDelco E98")
    assert win.seg_map.segments, "segment map must have real segments"
    assert win.entropy.values, "entropy graph must have data"
    entries = win._map_entries()
    assert entries, "maps list must not be empty"
    if win.corpus is not None:
        assert len(win.corpus) > 1000
