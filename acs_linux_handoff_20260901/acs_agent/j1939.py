"""Offline, transport-independent J1939 DM1/DM2 evidence parsing."""
from __future__ import annotations
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from typing import Any

PARSER_VERSION = "acs-j1939-dm-evidence.v1"

class J1939PayloadError(ValueError):
    pass

def _bytes(value: bytes | str) -> bytes:
    if isinstance(value, bytes):
        if not value: raise J1939PayloadError("payload must not be empty")
        return value
    if not isinstance(value, str): raise J1939PayloadError("payload must be bytes or hexadecimal text")
    text = "".join(value.split())
    if not text or len(text) % 2 or any(c not in "0123456789abcdefABCDEF" for c in text):
        raise J1939PayloadError("payload must be valid complete-byte hexadecimal text")
    return bytes.fromhex(text)

def _time(value: str) -> str:
    try: parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as exc: raise J1939PayloadError("captured_at must be timezone-aware ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None: raise J1939PayloadError("captured_at must be timezone-aware ISO-8601")
    return value

def _lamps(value: int) -> dict[str, int]:
    return {name: (value >> (i * 2)) & 3 for i, name in enumerate(("mil", "rsl", "awl", "pl"))}

def parse_payload(payload: bytes | str, *, message_type: str, source: str, captured_at: str, pgn: int | None = None, source_address: int | None = None) -> dict[str, Any]:
    message = str(message_type).strip().upper()
    if message not in {"DM1", "DM2"}: raise J1939PayloadError("message_type must be DM1 or DM2")
    if not isinstance(source, str) or not source.strip(): raise J1939PayloadError("source is required")
    raw = _bytes(payload)
    if len(raw) < 2 or (len(raw) - 2) % 4: raise J1939PayloadError("payload requires two lamp bytes and complete four-byte DTC records")
    dtcs = []
    for chunk in (raw[i:i+4] for i in range(2, len(raw), 4)):
        if chunk == b"\xff\xff\xff\xff": continue
        dtcs.append({"spn": chunk[0] | (chunk[1] << 8) | ((chunk[2] & 0xE0) << 11), "fmi": chunk[2] & 0x1F, "occurrence_count": chunk[3] & 0x7F, "conversion_method": (chunk[3] >> 7) & 1, "raw_hex": chunk.hex().upper()})
    result = {"parser_version": PARSER_VERSION, "message_type": message, "captured_at": _time(captured_at), "source": source.strip(), "raw_payload_hex": raw.hex().upper(), "payload_length": len(raw), "lamp_status": {"byte_0": _lamps(raw[0]), "byte_1": _lamps(raw[1])}, "dtcs": dtcs, "dtc_count": len(dtcs), "transport": "not_included; payload must already be reassembled", "clear_capability": False}
    if pgn is not None: result["pgn"] = pgn
    if source_address is not None: result["source_address"] = source_address
    return result

@dataclass
class DiagnosticEvidenceLedger:
    _records: list[dict[str, Any]]
    def __init__(self) -> None: self._records = []
    def append(self, record: dict[str, Any]) -> dict[str, Any]:
        required = {"parser_version", "message_type", "captured_at", "raw_payload_hex", "dtcs"}
        if not isinstance(record, dict) or not required.issubset(record): raise J1939PayloadError("evidence record is incomplete")
        stored = deepcopy(record); stored["sequence"] = len(self._records) + 1; self._records.append(stored); return deepcopy(stored)
    def records(self) -> list[dict[str, Any]]: return deepcopy(self._records)
