"""ACS Tuner — native desktop application.

A real windowed program (PySide6 / Qt). No browser, no web server: this
window IS the app. It wraps the same acs_tuner backend as the CLI and the
(local-only) web console — identity, checksum verify/fixup, definitions
packs, Ghidra corpus browsing, simulated transport, and the experimental
read-only ELM327/Vpecker probe behind the bench guard.

Safety posture is the backend's own, unchanged:
  * Originals are read-only. Edits happen only on a working copy.
  * ME7Sum rule: a change whose safety numbers do not verify is refused
    and the candidate is thrown away.
  * Real transports stay locked. The ELM327 probe can only ask questions
    (AT info commands + OBD Mode 01 reads from a fixed list). There is
    no write or flash function anywhere in this app.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path

# --------------------------------------------------------------------------
# Layout: find the 09_TUNER tree in dev checkouts and in packaged builds.
# --------------------------------------------------------------------------

def _find_tuner_dir() -> Path:
    here = Path(__file__).resolve().parent
    candidates = [here.parent]
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates += [exe_dir, exe_dir / "_internal",
                       Path(getattr(sys, "_MEIPASS", exe_dir))]
    for cand in candidates:
        if (cand / "src" / "acs_tuner").is_dir() and (cand / "ui" / "server.py").is_file():
            return cand
    return here.parent


TUNER_DIR = _find_tuner_dir()
SRC_DIR = TUNER_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from acs_tuner.dump import Dump  # noqa: E402
from acs_tuner.identity import extract_identifiers  # noqa: E402
from acs_tuner.checksum import verify_image, fixup_e98  # noqa: E402
from acs_tuner import engines  # noqa: E402
from acs_tuner.plugins import auto_identify  # noqa: E402
from acs_tuner.transport import (  # noqa: E402
    BenchGuard, E98ReadSession, open_device,
)

# Reuse the console build's tested glue (pack loading, verdict path,
# value reads, ELM probe) — one implementation, two front ends.
_spec = importlib.util.spec_from_file_location(
    "acs_ui_server", TUNER_DIR / "ui" / "server.py")
ui_server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ui_server)

from corpus import CorpusIndex, find_corpus  # noqa: E402

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QPainter, QPen  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QCheckBox, QComboBox, QFileDialog, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

WORK_DIR = TUNER_DIR / "work" / "app"
WORKING_COPY = WORK_DIR / "working_copy.bin"
SAMPLE_DUMP = TUNER_DIR / "work" / "dump" / "Stock_Dump_55543455_ORIGINAL.bin"

SEG_COLORS = ["#2f81f7", "#3fb950", "#d29922", "#bc8cff", "#f778ba", "#39c5cf",
              "#e5534b", "#8b949e"]

DARK = """
QWidget { background: #0d1117; color: #e6edf3; font-size: 14px; }
QTabWidget::pane { border: 1px solid #30363d; }
QTabBar::tab { background: #161b22; padding: 10px 22px; font-size: 15px;
               border: 1px solid #30363d; }
QTabBar::tab:selected { background: #1f6feb; color: white; }
QPushButton { background: #21262d; border: 1px solid #30363d; border-radius: 8px;
              padding: 12px 20px; font-size: 15px; min-height: 26px; }
QPushButton:hover { background: #30363d; }
QPushButton.primary { background: #1f6feb; color: white; font-weight: bold; }
QPushButton.danger { background: #6e1d1d; }
QLineEdit, QSpinBox, QComboBox { background: #161b22; border: 1px solid #30363d;
              border-radius: 6px; padding: 8px; font-size: 14px; }
QTableWidget, QListWidget, QPlainTextEdit { background: #161b22;
              border: 1px solid #30363d; font-size: 13px; }
QHeaderView::section { background: #21262d; padding: 6px; }
QLabel.title { font-size: 24px; font-weight: bold; }
QLabel.big { font-size: 17px; }
QLabel.pass { color: #3fb950; font-weight: bold; }
QLabel.fail { color: #f85149; font-weight: bold; }
QCheckBox { font-size: 14px; padding: 4px; }
"""


def plain_status(status: str) -> str:
    return {"VERIFIED": "All safety numbers check out.",
            "UNVERIFIED": "Safety numbers do NOT check out."}.get(
                status, status)


# --------------------------------------------------------------------------
# Painted widgets: segment map + entropy graph (the Firmware view visuals)
# --------------------------------------------------------------------------

class SegmentMapWidget(QWidget):
    """Colored block map of the controller file, one band per segment."""

    def __init__(self):
        super().__init__()
        self.segments = []  # {name, lo, hi, ok, color}
        self.total = 0
        self.setMinimumHeight(215)

    def set_data(self, segments, total):
        self.segments = segments
        self.total = total
        self.update()

    def paintEvent(self, _evt):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        if not self.segments or not self.total:
            p.setPen(QColor("#8b949e"))
            p.drawText(10, 30, "Open a controller file to see its map.")
            return
        bar_y, bar_h = 34, 54
        p.setPen(QPen(QColor("#30363d")))
        p.drawRect(8, bar_y, w - 16, bar_h)
        font = QFont()
        font.setPointSize(11)
        p.setFont(font)
        for seg in self.segments:
            x0 = 8 + (w - 16) * seg["lo"] / self.total
            x1 = 8 + (w - 16) * seg["hi"] / self.total
            color = QColor(seg["color"])
            p.fillRect(int(x0), bar_y, max(3, int(x1 - x0)), bar_h, color)
            if seg["ok"] is True:
                p.setPen(QPen(QColor("#3fb950"), 3))
            elif seg["ok"] is False:
                p.setPen(QPen(QColor("#f85149"), 3))
            else:
                p.setPen(QPen(QColor("#30363d"), 1))
            p.drawRect(int(x0), bar_y, max(3, int(x1 - x0)), bar_h)
            if x1 - x0 > 78:  # name inside the block when it fits
                p.setPen(QColor("#0d1117"))
                bold = QFont(font)
                bold.setBold(True)
                p.setFont(bold)
                p.drawText(int(x0) + 6, bar_y + 24, seg["name"])
                p.setFont(font)
        p.setPen(QColor("#8b949e"))
        p.drawText(8, 20, "File map — each colored block is one part of the "
                          "controller program. Green edge = safety numbers "
                          "check out, red edge = they do not.")
        # legend: one chip + label per segment, flowed in rows
        fm = p.fontMetrics()
        lx, ly = 8, bar_y + bar_h + 26
        for seg in self.segments:
            label = f"{seg['name']}  0x{seg['lo']:X}–0x{seg['hi']:X}"
            tw = fm.horizontalAdvance(label) + 26
            if lx + tw > w - 8:
                lx = 8
                ly += 24
            p.fillRect(lx, ly - 11, 14, 14, QColor(seg["color"]))
            p.setPen(QColor("#e6edf3"))
            p.drawText(lx + 20, ly, label)
            lx += tw + 14


class EntropyWidget(QWidget):
    """How 'busy' each slice of the file is — code is busy, empty is flat."""

    def __init__(self):
        super().__init__()
        self.values = []
        self.setMinimumHeight(130)

    def set_data(self, data: bytes, block: int = 8192):
        vals = []
        for i in range(0, len(data), block):
            chunk = data[i:i + block]
            if not chunk:
                break
            counts = [0] * 256
            for b in chunk:
                counts[b] += 1
            n = len(chunk)
            ent = 0.0
            for c in counts:
                if c:
                    pr = c / n
                    ent -= pr * math.log2(pr)
            vals.append(ent / 8.0)
        self.values = vals
        self.update()

    def paintEvent(self, _evt):
        p = QPainter(self)
        w, h = self.width(), self.height()
        p.setPen(QColor("#8b949e"))
        if not self.values:
            p.drawText(10, 24, "Open a controller file to see this graph.")
            return
        p.drawText(8, 16, "File activity graph — high = dense program code, "
                          "low = empty or simple data.")
        top, bottom = 26, h - 10
        p.setPen(QPen(QColor("#39c5cf"), 1))
        n = len(self.values)
        prev = None
        for i, v in enumerate(self.values):
            x = 8 + (w - 16) * i / max(1, n - 1)
            y = bottom - (bottom - top) * v
            if prev is not None:
                p.drawLine(int(prev[0]), int(prev[1]), int(x), int(y))
            prev = (x, y)


# --------------------------------------------------------------------------
# Main window
# --------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ACS Tuner — Automotive Control Solutions")
        self.resize(1440, 920)
        self.pack = ui_server.load_pack()
        self.original = None          # bytes of the opened file
        self.original_name = None
        self.identity = None          # IdentityReport
        self.plugin = None
        self.segments = None          # validate_bytes segment list
        self.status = None
        self.corpus = None            # CorpusIndex | None
        self._corpus_tried = False

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.tab_dash = self._build_dashboard()
        self.tab_fw = self._build_firmware()
        self.tab_maps = self._build_maps()
        self.tab_tune = self._build_tune()
        self.tab_conn = self._build_connect()
        for name, wdg in [("Dashboard", self.tab_dash),
                          ("Firmware", self.tab_fw),
                          ("Maps", self.tab_maps),
                          ("Try a Change", self.tab_tune),
                          ("Connect", self.tab_conn)]:
            self.tabs.addTab(wdg, name)

    # -- shared state ------------------------------------------------------
    def working_bytes(self):
        if WORKING_COPY.exists():
            return WORKING_COPY.read_bytes()
        return None

    def effective_bytes(self):
        w = self.working_bytes()
        return w if w is not None else self.original

    def clear_working_copy(self):
        try:
            WORKING_COPY.unlink()
        except FileNotFoundError:
            pass

    # ======================================================================
    # Dashboard
    # ======================================================================
    def _build_dashboard(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        title = QLabel("ACS Tuner")
        title.setProperty("class", "title")
        lay.addWidget(title)
        row = QHBoxLayout()
        btn_open = QPushButton("Open a controller file…")
        btn_open.setProperty("class", "primary")
        btn_open.clicked.connect(self.open_file_dialog)
        row.addWidget(btn_open)
        self.btn_sample = QPushButton("Open the preserved Colorado file")
        self.btn_sample.clicked.connect(
            lambda: self.load_file(SAMPLE_DUMP))
        if not SAMPLE_DUMP.exists():
            self.btn_sample.setEnabled(False)
            self.btn_sample.setText("Preserved file not on this computer")
        row.addWidget(self.btn_sample)
        row.addStretch()
        lay.addLayout(row)
        self.lbl_file = QLabel("No file open yet.")
        self.lbl_file.setProperty("class", "big")
        lay.addWidget(self.lbl_file)
        self.lbl_verdict = QLabel("")
        self.lbl_verdict.setProperty("class", "big")
        lay.addWidget(self.lbl_verdict)
        self.card = QPlainTextEdit()
        self.card.setReadOnly(True)
        self.card.setMaximumHeight(210)
        lay.addWidget(self.card)
        lay.addWidget(QLabel("Parts of the file and their safety numbers:"))
        self.seg_table = QTableWidget(0, 4)
        self.seg_table.setHorizontalHeaderLabels(
            ["Part", "Safety sum", "Safety code", "Result"])
        self.seg_table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.seg_table)
        return w

    def open_file_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open a controller file", "",
            "Controller files (*.bin);;All files (*)")
        if path:
            self.load_file(Path(path))

    def load_file(self, path: Path):
        path = Path(path)
        try:
            d = Dump(path)
        except Exception as e:
            QMessageBox.warning(self, "Could not open", str(e))
            return
        self.original = d.data
        self.original_name = path.name
        self.clear_working_copy()
        self.identity = extract_identifiers(d)
        self.refresh_verdict()
        self._refresh_dashboard()
        self._refresh_firmware()
        self._refresh_maps()
        self._refresh_tune_state()

    def refresh_verdict(self):
        data = self.effective_bytes()
        if data is None:
            return
        self.status, _detail, self.segments, self.plugin = \
            ui_server.validate_bytes(data)

    def _refresh_dashboard(self):
        if self.original is None:
            return
        rep = self.identity
        v = rep.verdict or {}
        self.lbl_file.setText(
            f"File: {self.original_name}  •  {len(self.original):,} bytes")
        ok = self.status == "VERIFIED"
        self.lbl_verdict.setText(
            f"{v.get('controller_family', 'Unknown controller')} — "
            f"{v.get('confidence', '')}   •   {plain_status(self.status)}")
        self.lbl_verdict.setProperty("class", "big pass" if ok else "big fail")
        self.lbl_verdict.style().unpolish(self.lbl_verdict)
        self.lbl_verdict.style().polish(self.lbl_verdict)
        lines = [
            f"Controller: {v.get('controller_family', '—')}",
            f"Maker: {v.get('manufacturer', '—')}",
            f"Application: {v.get('application', '—')}",
            f"Processor: {self.plugin.mcu if self.plugin else '—'}",
            "Operating system IDs: " +
            ", ".join(val for _o, val in rep.os_ids) or "—",
            "Maker numbers (A2C): " + ", ".join(sorted(set(rep.a2c_numbers))),
            "Segment part numbers: " +
            ", ".join(d.part_number for d in rep.descriptors),
            f"Support level: {self.plugin.status if self.plugin else '—'}"
            f" ({self.plugin.name if self.plugin else 'unknown controller'})",
            f"Settings list: {self.pack['label']}",
        ]
        self.card.setPlainText("\n".join(lines))
        self.seg_table.setRowCount(0)
        if self.segments:
            spec_res = None
            if self.plugin is not None and self.plugin.spec:
                try:
                    spec_res = engines.validate_with_spec(
                        self.effective_bytes(),
                        engines.load_spec(self.plugin.spec))
                except Exception:
                    spec_res = None
            for seg in self.segments:
                r = self.seg_table.rowCount()
                self.seg_table.insertRow(r)
                self.seg_table.setItem(r, 0, QTableWidgetItem(seg["name"]))
                if spec_res and seg["name"] in spec_res["segments"]:
                    s = spec_res["segments"][seg["name"]]
                    self.seg_table.setItem(
                        r, 1, QTableWidgetItem(
                            f"{s['sum_stored']} {'✓' if s['sum_ok'] else '✗'}"))
                    self.seg_table.setItem(
                        r, 2, QTableWidgetItem(
                            f"{s['cvn_stored']} {'✓' if s['cvn_ok'] else '✗'}"))
                else:
                    self.seg_table.setItem(r, 1, QTableWidgetItem("—"))
                    self.seg_table.setItem(r, 2, QTableWidgetItem("—"))
                res = QTableWidgetItem("PASS" if seg["ok"] else "FAIL")
                res.setForeground(QColor("#3fb950" if seg["ok"] else "#f85149"))
                self.seg_table.setItem(r, 3, res)
        self.seg_table.resizeColumnsToContents()

    # ======================================================================
    # Firmware view — segment map, entropy, Ghidra function browser
    # ======================================================================
    def _build_firmware(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.seg_map = SegmentMapWidget()
        lay.addWidget(self.seg_map)
        self.entropy = EntropyWidget()
        lay.addWidget(self.entropy)
        row = QHBoxLayout()
        row.addWidget(QLabel("Program functions found by the earlier "
                             "deep analysis (Ghidra):"))
        self.fn_search = QLineEdit()
        self.fn_search.setPlaceholderText("Search functions…")
        self.fn_search.textChanged.connect(self._fill_functions)
        row.addWidget(self.fn_search)
        lay.addLayout(row)
        self.lbl_corpus = QLabel("")
        lay.addWidget(self.lbl_corpus)
        split = QHBoxLayout()
        self.fn_list = QListWidget()
        self.fn_list.currentItemChanged.connect(self._show_function)
        split.addWidget(self.fn_list, 2)
        self.fn_body = QPlainTextEdit()
        self.fn_body.setReadOnly(True)
        self.fn_body.setFont(QFont("Monospace", 11))
        split.addWidget(self.fn_body, 3)
        lay.addLayout(split)
        return w

    def _ensure_corpus(self):
        if self._corpus_tried:
            return
        self._corpus_tried = True
        path = find_corpus()
        if path is not None:
            try:
                self.corpus = CorpusIndex(path)
            except Exception:
                self.corpus = None

    def _refresh_firmware(self):
        data = self.effective_bytes()
        if data is None:
            return
        # segment map from the real spec blocks in the opened file
        segs = []
        if self.plugin is not None and self.plugin.spec:
            try:
                spec = engines.load_spec(self.plugin.spec)
                status_by_name = {s["name"]: s["ok"]
                                  for s in (self.segments or [])}
                for i, seg in enumerate(spec["segments"]):
                    start = engines._u32(data, seg["addr_ptr"])
                    blocks = (engines._blocks(data, seg["sum_blocks_ptr"],
                                              seg["sum_blocks_count"]) +
                              engines._blocks(data, seg["cvn_blocks_ptr"],
                                              seg["cvn_blocks_count"]))
                    lo = min([start] + [b[0] for b in blocks])
                    hi = max([start + 64] + [b[1] for b in blocks])
                    segs.append({"name": seg["name"], "lo": lo, "hi": hi,
                                 "ok": status_by_name.get(seg["name"]),
                                 "color": SEG_COLORS[i % len(SEG_COLORS)]})
            except Exception:
                segs = []
        self.seg_map.set_data(segs, len(data))
        self.entropy.set_data(data)
        self._ensure_corpus()
        if self.corpus is not None:
            self.lbl_corpus.setText(
                f"{len(self.corpus):,} functions in the preserved analysis. "
                "Pick one to read what it does.")
        else:
            self.lbl_corpus.setText(
                "The preserved deep-analysis file is not on this computer, "
                "so the function list is empty. The map and graph above "
                "are still live from your file.")
        self._fill_functions()

    def _fill_functions(self):
        self.fn_list.clear()
        if self.corpus is None:
            return
        fns = self.corpus.search(self.fn_search.text(), limit=800)
        for fn in fns:
            item = QListWidgetItem(
                f"{fn['name']}   @ 0x{fn['entry']:08X}   "
                f"({fn['hi'] - fn['lo'] + 1} bytes)")
            item.setData(Qt.UserRole, fn)
            self.fn_list.addItem(item)

    def _show_function(self, current, _prev):
        if current is None or self.corpus is None:
            return
        fn = current.data(Qt.UserRole)
        header = (f"{fn['name']}\nStarts at 0x{fn['entry']:08X} • "
                  f"covers 0x{fn['lo']:08X}–0x{fn['hi']:08X}\n"
                  f"{'—' * 60}\n")
        self.fn_body.setPlainText(header + self.corpus.body(fn))

    # ======================================================================
    # Maps view
    # ======================================================================
    def _build_maps(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        self.map_search = QLineEdit()
        self.map_search.setPlaceholderText(
            "Search settings by name or address…")
        self.map_search.textChanged.connect(self._fill_maps)
        row.addWidget(self.map_search)
        self.lbl_pack = QLabel(self.pack["label"])
        row.addWidget(self.lbl_pack)
        lay.addLayout(row)
        split = QHBoxLayout()
        self.map_list = QListWidget()
        self.map_list.currentItemChanged.connect(self._show_map)
        split.addWidget(self.map_list, 2)
        right = QVBoxLayout()
        self.map_title = QLabel("Pick a setting to see its values.")
        self.map_title.setProperty("class", "big")
        right.addWidget(self.map_title)
        self.map_grid = QTableWidget(0, 0)
        right.addWidget(self.map_grid)
        rw = QWidget()
        rw.setLayout(right)
        split.addWidget(rw, 3)
        lay.addLayout(split)
        return w

    def _map_entries(self):
        entries = list(self.pack.get("addresses") or [])
        if not entries:
            for reg in self.pack.get("regions") or []:
                entries.append({"name": reg.get("display_name") or reg["id"],
                                "address": reg["start"], "size": "",
                                "level": "REGION"})
        return entries

    def _fill_maps(self):
        self.map_list.clear()
        q = (self.map_search.text() or "").strip().lower()
        shown = 0
        for e in self._map_entries():
            if q and q not in e["name"].lower() \
                    and q not in f"0x{e['address']:x}":
                continue
            item = QListWidgetItem(
                f"{e['name']}   @ 0x{e['address']:X}   {e.get('size', '')}")
            item.setData(Qt.UserRole, e)
            self.map_list.addItem(item)
            shown += 1
            if shown >= 800:
                break

    def _refresh_maps(self):
        self._fill_maps()

    def _show_map(self, current, _prev):
        if current is None:
            return
        e = current.data(Qt.UserRole)
        data = self.effective_bytes()
        self.map_title.setText(
            f"{e['name']}  •  address 0x{e['address']:X}  •  "
            f"size {e.get('size') or 'area'}")
        self.map_grid.clear()
        self.map_grid.setRowCount(0)
        self.map_grid.setColumnCount(0)
        if data is None:
            return
        count = ui_server.value_count(e.get("size", ""))
        values = ui_server.read_values(data, e["address"], count)
        if not values:
            return
        import re as _re
        m = _re.match(r"\s*(\d+)\s*x\s*(\d+)", e.get("size") or "")
        rows, cols = (int(m.group(1)), int(m.group(2))) if m else (len(values), 1)
        if rows * cols != len(values):
            rows, cols = len(values), 1
        lo, hi = min(values), max(values)
        self.map_grid.setRowCount(rows)
        self.map_grid.setColumnCount(cols)
        for i, v in enumerate(values):
            r, c = divmod(i, cols)
            item = QTableWidgetItem(str(v))
            if hi > lo:
                t = (v - lo) / (hi - lo)
                color = QColor.fromHsv(int(240 - 240 * t), 160, 90 + int(90 * t))
                item.setBackground(color)
                item.setForeground(QColor("#ffffff"))
            self.map_grid.setItem(r, c, item)
        self.map_grid.resizeColumnsToContents()


    # ======================================================================
    # Tune sandbox
    # ======================================================================
    def _build_tune(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        info = QLabel(
            "Changes happen ONLY on a working copy. Your original file is "
            "never touched. If the safety numbers do not check out after a "
            "change, the change is refused and thrown away.")
        info.setWordWrap(True)
        lay.addWidget(info)
        form = QGridLayout()
        form.addWidget(QLabel("Setting address (like 0x40E78):"), 0, 0)
        self.tune_addr = QLineEdit()
        form.addWidget(self.tune_addr, 0, 1)
        form.addWidget(QLabel("Position inside the setting:"), 1, 0)
        self.tune_index = QSpinBox()
        self.tune_index.setRange(0, 511)
        form.addWidget(self.tune_index, 1, 1)
        form.addWidget(QLabel("New value (0–65535):"), 2, 0)
        self.tune_value = QSpinBox()
        self.tune_value.setRange(0, 65535)
        form.addWidget(self.tune_value, 2, 1)
        lay.addLayout(form)
        self.chk_fix = QCheckBox("Fix the safety numbers after my change "
                                 "(recommended)")
        self.chk_fix.setChecked(True)
        lay.addWidget(self.chk_fix)
        row = QHBoxLayout()
        btn = QPushButton("Apply change to working copy")
        btn.setProperty("class", "primary")
        btn.clicked.connect(self.apply_tune)
        row.addWidget(btn)
        btn_reset = QPushButton("Throw away working copy")
        btn_reset.setProperty("class", "danger")
        btn_reset.clicked.connect(self.reset_tune)
        row.addWidget(btn_reset)
        row.addStretch()
        lay.addLayout(row)
        self.tune_status = QLabel("")
        self.tune_status.setProperty("class", "big")
        self.tune_status.setWordWrap(True)
        lay.addWidget(self.tune_status)
        self.tune_before_after = QPlainTextEdit()
        self.tune_before_after.setReadOnly(True)
        lay.addWidget(self.tune_before_after)
        return w

    def _refresh_tune_state(self):
        if self.original is None:
            self.tune_status.setText("Open a controller file first.")
            return
        w = self.working_bytes()
        if w is None:
            self.tune_status.setText(
                "No working copy yet — your file is exactly as opened.")
        else:
            diff = sum(1 for a, b in zip(w, self.original) if a != b)
            self.tune_status.setText(
                f"Working copy in use: {diff} changed positions. "
                f"{plain_status(self.status)}")

    def reset_tune(self):
        self.clear_working_copy()
        self.refresh_verdict()
        self._refresh_dashboard()
        self._refresh_tune_state()
        self.tune_before_after.setPlainText("Working copy thrown away.")

    def apply_tune(self):
        if self.original is None:
            QMessageBox.information(self, "No file", "Open a controller file first.")
            return
        try:
            address = int(self.tune_addr.text().strip(), 0)
        except ValueError:
            QMessageBox.warning(self, "Address", "That address does not look right.")
            return
        index = self.tune_index.value()
        value = self.tune_value.value()
        fix_safety = self.chk_fix.isChecked()
        offset = address + 2 * index
        base = self.effective_bytes()
        if offset < 0 or offset + 2 > len(base):
            self.tune_status.setText(
                "That change falls outside the file. Nothing was changed.")
            return
        b_status, _bd, b_segments, plugin = ui_server.validate_bytes(base)
        cand = bytearray(base)
        old_value = int.from_bytes(cand[offset:offset + 2], "big")
        cand[offset:offset + 2] = value.to_bytes(2, "big")
        fixed, fix_error = [], None
        if fix_safety:
            try:
                if plugin is not None:
                    fixed = plugin.fixup(cand, offset, offset + 2)
                else:
                    fixed = fixup_e98(cand, offset, offset + 2)
            except Exception as e:
                fix_error = str(e)
        a_status, _ad, a_segments, _p = ui_server.validate_bytes(bytes(cand))

        def seg_lines(segs):
            if not segs:
                return "  (no segment detail)"
            return "\n".join(f"  {s['name']}: {'PASS' if s['ok'] else 'FAIL'}"
                             for s in segs)
        self.tune_before_after.setPlainText(
            f"Change at 0x{address:X} position {index}: "
            f"{old_value} → {value}\n"
            f"Before: {b_status}\n{seg_lines(b_segments)}\n"
            f"After: {a_status}\n{seg_lines(a_segments)}\n"
            f"Safety fix applied to: {', '.join(fixed) if fixed else 'nothing'}")
        if a_status != "VERIFIED":
            # ME7Sum rule — identical to the CLI: candidate thrown away.
            self.tune_status.setText(
                "CHANGE REFUSED AND THROWN AWAY. The safety numbers did "
                "not check out, so nothing was saved. Your working copy "
                "and your original file are unchanged.")
            return
        WORK_DIR.mkdir(parents=True, exist_ok=True)
        WORKING_COPY.write_bytes(bytes(cand))
        msg = ("Change saved to your working copy and the safety numbers "
               "check out. Your original file was not touched.")
        if fix_error:
            msg += f" (Note: safety fix reported: {fix_error})"
        self.tune_status.setText(msg)
        self.refresh_verdict()
        self._refresh_dashboard()
        self._refresh_maps()

    # ======================================================================
    # Connect view
    # ======================================================================
    PID_CHOICES = [("010C", "Engine speed"), ("010D", "Vehicle speed"),
                   ("0105", "Coolant temperature"), ("010F", "Intake air temperature"),
                   ("0110", "Air flow (MAF)"), ("0111", "Throttle position")]

    def _build_connect(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.conn_status = QPlainTextEdit()
        self.conn_status.setReadOnly(True)
        self.conn_status.setMaximumHeight(150)
        self.conn_status.setPlainText(
            "Practice device (simulator): READY — pretends to be a "
            "controller, using the file you opened.\n"
            "Workshop connections (J2534 / heavy-duty RP1210 / XCP): "
            "LOCKED — no live connection is enabled in this app.\n"
            "Wireless plug probe (ELM327 / Vpecker): EXPERIMENTAL, "
            "READ-ONLY — see below.")
        lay.addWidget(self.conn_status)
        btn_sim = QPushButton("Run the practice device")
        btn_sim.clicked.connect(self.run_simulator)
        lay.addWidget(btn_sim)
        self.sim_out = QPlainTextEdit()
        self.sim_out.setReadOnly(True)
        self.sim_out.setMaximumHeight(130)
        lay.addWidget(self.sim_out)
        lay.addWidget(QLabel("Wireless plug probe — the plug can only be "
                             "asked questions. Nothing is ever written."))
        self.chk_power = QCheckBox("Power is safe (bench supply, or the "
                                   "vehicle is parked safely)")
        self.chk_mine = QCheckBox("This is a spare/test controller or my "
                                  "own vehicle")
        self.chk_present = QCheckBox("I am present and watching")
        for c in (self.chk_power, self.chk_mine, self.chk_present):
            lay.addWidget(c)
        row = QHBoxLayout()
        self.elm_mode = QComboBox()
        self.elm_mode.addItems(["wifi", "serial"])
        row.addWidget(QLabel("Plug connection:"))
        row.addWidget(self.elm_mode)
        self.elm_host = QLineEdit("192.168.0.10")
        self.elm_host.setPlaceholderText("WiFi address or serial device")
        row.addWidget(self.elm_host)
        self.elm_port = QSpinBox()
        self.elm_port.setRange(1, 65535)
        self.elm_port.setValue(35000)
        row.addWidget(QLabel("Port:"))
        row.addWidget(self.elm_port)
        lay.addLayout(row)
        prow = QHBoxLayout()
        self.pid_checks = {}
        for code, label in self.PID_CHOICES:
            cb = QCheckBox(f"{label} ({code})")
            if code in ("010C", "010D"):
                cb.setChecked(True)
            self.pid_checks[code] = cb
            prow.addWidget(cb)
        lay.addLayout(prow)
        btn_probe = QPushButton("Ask the plug (read-only probe)")
        btn_probe.setProperty("class", "primary")
        btn_probe.clicked.connect(self.run_probe)
        lay.addWidget(btn_probe)
        self.probe_out = QPlainTextEdit()
        self.probe_out.setReadOnly(True)
        lay.addWidget(self.probe_out)
        return w

    def run_simulator(self):
        if self.original is None:
            self.sim_out.setPlainText(
                "Open a controller file first — the practice device reads from it.")
            return
        try:
            guard = BenchGuard(bench_power_supply=True, spare_ecu=True,
                               operator_present=True)
            dev = open_device("simulated", image=self.original)
            sess = E98ReadSession(dev, guard)
            os_id = sess.identify()
            block = sess.read_range(0x40000, 0x100)
            ok = block == self.original[0x40000:0x40100]
        except Exception as e:
            self.sim_out.setPlainText(f"The practice run could not finish: {e}")
            return
        self.sim_out.setPlainText(
            "SIMULATOR RUN — a pretend controller made from your file. "
            "Nothing real was connected.\n"
            f"Controller said: {os_id}\n"
            f"Read-back matches your file: {'yes' if ok else 'NO'}\n" +
            "\n".join(sess.log))

    def run_probe(self):
        body = {
            "checks": {"power_safe": self.chk_power.isChecked(),
                       "my_vehicle_or_spare": self.chk_mine.isChecked(),
                       "present": self.chk_present.isChecked()},
            "mode": self.elm_mode.currentText(),
            "host": self.elm_host.text().strip(),
            "device": self.elm_host.text().strip(),
            "port": self.elm_port.value(),
            "pids": [c for c, cb in self.pid_checks.items() if cb.isChecked()],
        }
        res = ui_server.run_elm_probe(body)
        lines = [res.get("plain", "")]
        if res.get("missing"):
            lines.append("Still needed:")
            lines += [f"  • {m}" for m in res["missing"]]
        for ln in res.get("lines") or []:
            lines.append(f"{ln['label']}: {ln['plain']}")
        self.probe_out.setPlainText("\n".join(lines))


# --------------------------------------------------------------------------
# Entry point + pre-delivery gate mode
# --------------------------------------------------------------------------

def build_app(argv):
    app = QApplication(argv)
    app.setStyleSheet(DARK)
    win = MainWindow()
    return app, win


def gate_mode(args) -> int:
    """Headless walk of every view against a copy of the real dump.
    Prints a JSON summary and writes screenshots, then exits."""
    app, win = build_app([sys.argv[0]])
    win.resize(1440, 920)
    win.show()
    app.processEvents()
    checks = {}
    if args.open:
        win.load_file(Path(args.open))
        app.processEvents()
        checks["file_opened"] = win.original is not None
        checks["identity_family"] = (win.identity.verdict or {}).get(
            "controller_family")
        checks["checksum_status"] = win.status
        checks["segments"] = len(win.segments or [])
        checks["segments_pass"] = sum(1 for s in (win.segments or []) if s["ok"])
        # exercise the tune sandbox: refusal without the safety fix,
        # then a saved change with it — on the gate copy only.
        entries = win._map_entries()
        if entries:
            e0 = entries[0]
            cur = ui_server.read_values(win.original, e0["address"], 1)[0]
            win.tune_addr.setText(f"0x{e0['address']:X}")
            win.tune_index.setValue(0)
            win.tune_value.setValue((cur + 1) % 65536)
            win.chk_fix.setChecked(False)
            win.apply_tune()
            app.processEvents()
            checks["tune_refused_without_fix"] = \
                "REFUSED" in win.tune_status.text()
            checks["no_working_copy_after_refusal"] = \
                win.working_bytes() is None
            win.chk_fix.setChecked(True)
            win.apply_tune()
            app.processEvents()
            checks["tune_saved_with_fix"] = \
                "saved to your working copy" in win.tune_status.text()
            checks["working_copy_verified"] = win.status == "VERIFIED"
            win.reset_tune()
            app.processEvents()
        # exercise the simulator demo
        win.run_simulator()
        app.processEvents()
        checks["simulator_ran"] = "SIMULATOR RUN" in win.sim_out.toPlainText()
        checks["simulator_readback"] = \
            "matches your file: yes" in win.sim_out.toPlainText()
    if args.shots:
        out = Path(args.shots)
        out.mkdir(parents=True, exist_ok=True)
        if win.fn_list.count():
            win.fn_list.setCurrentRow(0)
        if win.map_list.count():
            win.map_list.setCurrentRow(0)
        app.processEvents()
        names = ["dashboard", "firmware", "maps", "tune", "connect"]
        for i, name in enumerate(names):
            win.tabs.setCurrentIndex(i)
            app.processEvents()
            win.grab().save(str(out / f"{name}.png"))
        checks["screenshots"] = names
    checks["corpus_functions"] = len(win.corpus) if win.corpus else 0
    checks["pack_source"] = win.pack["source"]
    checks["pack_entries"] = len(win._map_entries())
    # map spot check: first map-shaped entry's values vs raw dump bytes
    if win.original is not None:
        for e in win._map_entries():
            cnt = ui_server.value_count(e.get("size", ""))
            if cnt > 1:
                vals = ui_server.read_values(win.original, e["address"], 4)
                raw = [int.from_bytes(
                    win.original[e["address"] + 2 * i:
                                 e["address"] + 2 * i + 2], "big")
                    for i in range(min(4, cnt))]
                checks["map_spot_entry"] = e["name"]
                checks["map_values_match"] = vals == raw
                break
    print(json.dumps(checks, indent=2))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="acs-tuner-app")
    ap.add_argument("--open", help="open this controller file at start")
    ap.add_argument("--shots", help="gate mode: save view screenshots here")
    args = ap.parse_args(argv)
    if args.shots:
        return gate_mode(args)
    app, win = build_app(sys.argv[:1])
    if args.open:
        win.load_file(Path(args.open))
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
