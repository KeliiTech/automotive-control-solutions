"""Import explicitly selected documents into the ACS-owned workspace."""
from __future__ import annotations
import hashlib
from pathlib import Path
from .file_access import ApprovedFileReader
from .storage import ACSDataStore

def import_text_document(reader: ApprovedFileReader, source_path: str | Path, store: ACSDataStore, *, doc_id: str, title: str) -> dict[str, str]:
    content = reader.read_text(source_path)
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    store.save_knowledge(doc_id, title, str(Path(source_path)), content, digest)
    return {"doc_id": doc_id, "title": title, "sha256": digest}
