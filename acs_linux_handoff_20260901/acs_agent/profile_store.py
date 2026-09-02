"""App-owned profile and memory storage.

The caller provides the storage directory; no home-directory or system path
is discovered by the agent. Only JSON profile state is read/written here.
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

class ProfileStore:
    def __init__(self, app_data_dir: str | Path) -> None:
        self.root = Path(app_data_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "acs_profile.json"
    def load(self, user_id: str) -> dict[str, Any]:
        if not self.path.exists():
            return {"user_id": user_id, "preferences": {}, "vehicles": {}, "skills": [], "memory": []}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if data.get("user_id") != user_id:
            raise ValueError("profile belongs to a different ACS user")
        return data
    def save(self, profile: dict[str, Any]) -> None:
        if not isinstance(profile.get("user_id"), str) or not profile["user_id"].strip():
            raise ValueError("profile user_id is required")
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(profile, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(self.path)
