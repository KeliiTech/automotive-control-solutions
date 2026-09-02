"""App-owned file access for the embedded ACS environment."""
from __future__ import annotations
from pathlib import Path

class FileAccessDenied(PermissionError):
    pass

class ApprovedFileReader:
    def __init__(self, roots: list[str | Path], *, max_bytes: int = 5_000_000) -> None:
        self.roots = tuple(Path(root).expanduser().resolve() for root in roots)
        self.max_bytes = max_bytes
    def _approved(self, path: str | Path) -> Path:
        candidate = Path(path).expanduser().resolve()
        if not any(candidate == root or root in candidate.parents for root in self.roots):
            raise FileAccessDenied("file is outside ACS-approved read roots")
        return candidate
    def list_files(self, relative_dir: str | Path = ".") -> list[str]:
        if str(relative_dir) == ".":
            if not self.roots: raise FileAccessDenied("no ACS read roots configured")
            directory = self.roots[0]
        else:
            directory = self._approved(relative_dir)
        if not directory.is_dir(): raise FileNotFoundError(directory)
        return sorted(str(path.relative_to(directory)) for path in directory.rglob("*") if path.is_file() and not path.is_symlink())
    def read_bytes(self, path: str | Path) -> bytes:
        target = self._approved(path)
        if not target.is_file() or target.is_symlink(): raise FileNotFoundError(target)
        if target.stat().st_size > self.max_bytes: raise ValueError("file exceeds ACS read limit")
        return target.read_bytes()
    def read_text(self, path: str | Path, encoding: str = "utf-8") -> str:
        return self.read_bytes(path).decode(encoding)

class AppWorkspace:
    """Mutable storage owned by ACS, never a general host filesystem tool."""
    def __init__(self, app_data_dir: str | Path, *, max_bytes: int = 5_000_000) -> None:
        self.root = Path(app_data_dir).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.max_bytes = max_bytes
    def path(self, relative_path: str | Path) -> Path:
        candidate = (self.root / relative_path).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            raise FileAccessDenied("path is outside the ACS application workspace")
        return candidate
    def write_text(self, relative_path: str | Path, content: str, encoding: str = "utf-8") -> Path:
        if not isinstance(content, str): raise TypeError("ACS document content must be text")
        encoded = content.encode(encoding)
        if len(encoded) > self.max_bytes: raise ValueError("document exceeds ACS write limit")
        target = self.path(relative_path); target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_bytes(encoded); temporary.replace(target)
        return target
    def read_text(self, relative_path: str | Path, encoding: str = "utf-8") -> str:
        target = self.path(relative_path)
        if not target.is_file(): raise FileNotFoundError(target)
        return target.read_text(encoding=encoding)
