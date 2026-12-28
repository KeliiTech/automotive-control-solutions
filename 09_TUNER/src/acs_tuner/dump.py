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


def copy_file_verified(source_path: Path, dest_path: Path,
                       expected_sha256: str | None = None) -> Path:
    """Create a new file without overwriting; remove partial/bad copies."""
    source = Path(source_path)
    dest = Path(dest_path)
    if source.resolve() == dest.resolve():
        raise ValueError("source and destination must be different files")
    dest.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        with dest.open("xb") as output:
            created = True
            with source.open("rb") as input_file:
                shutil.copyfileobj(input_file, output)
    except Exception:
        if created:
            try:
                dest.unlink()
            except OSError:
                pass
        raise
    actual = sha256_of(dest)
    if expected_sha256 is not None and actual != expected_sha256:
        dest.unlink()
        raise ValueError("copied file hash differs from the expected source hash")
    return dest


def make_working_copy(dump: Dump, dest_dir: Path, name: str = "working.bin") -> Path:
    """Create a new working copy; never overwrite an existing file."""
    dest_dir = Path(dest_dir)
    dest = dest_dir / name
    return copy_file_verified(dump.path, dest, dump.sha256)
