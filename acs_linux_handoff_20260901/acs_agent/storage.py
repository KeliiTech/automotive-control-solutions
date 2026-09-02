"""ACS-owned persistent storage; database stays inside the app workspace."""
from __future__ import annotations
import json, sqlite3
from pathlib import Path
from typing import Any
from .file_access import AppWorkspace

class ACSDataStore:
    def __init__(self, app_data_dir: str | Path) -> None:
        self.workspace = AppWorkspace(app_data_dir)
        self.db_path = self.workspace.path("acs.sqlite3")
        self._init()
    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection
    def _init(self) -> None:
        with self._connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS vehicles (vehicle_id TEXT PRIMARY KEY, data_json TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS evidence (evidence_id TEXT PRIMARY KEY, vehicle_id TEXT NOT NULL, kind TEXT NOT NULL, data_json TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS knowledge (doc_id TEXT PRIMARY KEY, title TEXT NOT NULL, source TEXT NOT NULL, content TEXT NOT NULL, content_hash TEXT NOT NULL);
            """)
    def save_vehicle(self, vehicle_id: str, data: dict[str, Any]) -> None:
        if not vehicle_id.strip(): raise ValueError("vehicle_id is required")
        with self._connect() as db:
            db.execute("INSERT INTO vehicles(vehicle_id,data_json) VALUES(?,?) ON CONFLICT(vehicle_id) DO UPDATE SET data_json=excluded.data_json", (vehicle_id.strip(), json.dumps(data, sort_keys=True)))
    def get_vehicle(self, vehicle_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT data_json FROM vehicles WHERE vehicle_id=?", (vehicle_id.strip(),)).fetchone()
        return json.loads(row[0]) if row else None
    def append_evidence(self, evidence_id: str, vehicle_id: str, kind: str, data: dict[str, Any], created_at: str) -> None:
        if not all(isinstance(value, str) and value.strip() for value in (evidence_id, vehicle_id, kind, created_at)): raise ValueError("evidence identifiers and timestamp are required")
        with self._connect() as db:
            db.execute("INSERT INTO evidence(evidence_id,vehicle_id,kind,data_json,created_at) VALUES(?,?,?,?,?)", (evidence_id.strip(), vehicle_id.strip(), kind.strip(), json.dumps(data, sort_keys=True), created_at.strip()))
    def list_evidence(self, vehicle_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT evidence_id,kind,data_json,created_at FROM evidence WHERE vehicle_id=? ORDER BY rowid", (vehicle_id.strip(),)).fetchall()
        return [{"evidence_id": row[0], "kind": row[1], "data": json.loads(row[2]), "created_at": row[3]} for row in rows]
    def save_knowledge(self, doc_id: str, title: str, source: str, content: str, content_hash: str) -> None:
        if not all(isinstance(value, str) and value.strip() for value in (doc_id, title, source, content, content_hash)): raise ValueError("knowledge metadata and content are required")
        with self._connect() as db:
            db.execute("INSERT INTO knowledge(doc_id,title,source,content,content_hash) VALUES(?,?,?,?,?) ON CONFLICT(doc_id) DO UPDATE SET title=excluded.title,source=excluded.source,content=excluded.content,content_hash=excluded.content_hash", (doc_id.strip(), title.strip(), source.strip(), content, content_hash.strip()))
    def search_knowledge(self, query: str) -> list[dict[str, str]]:
        terms = [term.lower() for term in query.split() if term.strip()]
        with self._connect() as db:
            rows = db.execute("SELECT doc_id,title,source,content,content_hash FROM knowledge").fetchall()
        return [{"doc_id": row[0], "title": row[1], "source": row[2], "content": row[3], "content_hash": row[4]} for row in rows if not terms or all(term in (row[1] + " " + row[3]).lower() for term in terms)]
