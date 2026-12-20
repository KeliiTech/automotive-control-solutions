"""Dump handling: read-only loading, hashing, working copies."""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Dump:
    """An immutable in-memory view of a firmware image."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.data = self.path.read_bytes()  # read-only open
        self.sha256 = hashlib.sha256(self.data).hexdigest()
        self.size = len(self.data)

    def byte_at(self, offset: int) -> int:
        return self.data[offset]

    def slice(self, start: int, end: int) -> bytes:
        return self.data[start:end]


def make_working_copy(dump: Dump, dest_dir: Path, name: str = "working.bin") -> Path:
    """Create the ONLY kind of file this tool is allowed to modify."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / name
    shutil.copyfile(dump.path, dest)
    assert sha256_of(dest) == dump.sha256, "working copy hash mismatch"
    return dest
