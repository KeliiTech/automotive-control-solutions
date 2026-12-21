"""Ghidra corpus access for the ACS desktop app.

The preserved ACS analysis corpus (full_decompilation.c, produced by the
original June 2026 Ghidra work and carried in 09_TUNER/work/source_material/
on the analysis machine) is LOCAL-ONLY material: it is never shipped in
the repo or in a release. This module finds it when it is present on the
machine the app runs on, indexes its function headers, and serves each
function's decompiled body on demand. When the corpus is absent, the
Firmware view falls back to segment/entropy visuals only and says so —
no function data is ever invented.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
TUNER_DIR = APP_DIR.parent

CORPUS_CANDIDATES = [
    TUNER_DIR / "work" / "source_material" / "full_decompilation.c",
]

HEADER_RE = re.compile(
    r"/\* =+\s*\n \* Function:\s*(?P<name>.+?)\s*\n"
    r" \* Entry:\s*(?P<entry>[0-9A-Fa-f]+)\s*\n"
    r" \* Body:\s*(?P<lo>[0-9A-Fa-f]+)\s*-\s*(?P<hi>[0-9A-Fa-f]+)\s*\n"
    r" \* =+ \*/"
)


def find_corpus() -> Path | None:
    env = os.environ.get("ACS_CORPUS")
    if env and Path(env).exists():
        return Path(env)
    for cand in CORPUS_CANDIDATES:
        if cand.exists():
            return cand
    return None


class CorpusIndex:
    """Header index over full_decompilation.c with lazy body reads."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._text = self.path.read_text(errors="replace")
        self.functions = []  # dicts: name, entry, lo, hi, body_off, body_end
        matches = list(HEADER_RE.finditer(self._text))
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(self._text)
            self.functions.append({
                "name": m.group("name"),
                "entry": int(m.group("entry"), 16),
                "lo": int(m.group("lo"), 16),
                "hi": int(m.group("hi"), 16),
                "body_off": m.end(),
                "body_end": end,
            })

    def __len__(self):
        return len(self.functions)

    def body(self, fn: dict) -> str:
        return self._text[fn["body_off"]:fn["body_end"]].strip()

    def search(self, query: str, limit: int = 2000):
        q = (query or "").strip().lower()
        if not q:
            return self.functions[:limit]
        return [f for f in self.functions
                if q in f["name"].lower() or q in f"{f['entry']:08x}"][:limit]
