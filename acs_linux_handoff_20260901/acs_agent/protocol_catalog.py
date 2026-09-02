"""Typed, local-only schemas for validated J1939 diagnostic evidence."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Any, Mapping

SUPPORTED_MESSAGES = frozenset({"DM1", "DM2"})
MAX_SPN = 0x7FFFF
MAX_FMI = 0x1F
MAX_OCCURRENCE = 0x7F


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-blank string")
    return value.strip()


def _integer(value: Any, field: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{field} must be an integer from {low} through {high}")
    return value


def _captured_at(value: Any) -> str:
    value = _text(value, "captured_at")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("captured_at must be timezone-aware ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("captured_at must be timezone-aware ISO-8601")
    return value


@dataclass(frozen=True)
class ProtocolEvidence:
    """A validated, immutable view of an existing parser record."""

    parser_version: str
    message_type: str
    captured_at: str
    source: str
    raw_payload_hex: str
    lamp_status: Mapping[str, Mapping[str, int]]
    dtcs: tuple[Mapping[str, Any], ...]
    provenance: Mapping[str, Any]

    @classmethod
    def from_record(cls, record: Mapping[str, Any]) -> "ProtocolEvidence":
        if not isinstance(record, Mapping):
            raise ValueError("evidence record must be a mapping")
        message = _text(record.get("message_type"), "message_type").upper()
        if message not in SUPPORTED_MESSAGES:
            raise ValueError("message_type must be DM1 or DM2")
        parser_version = _text(record.get("parser_version"), "parser_version")
        source = _text(record.get("source"), "source")
        captured_at = _captured_at(record.get("captured_at"))
        raw = _text(record.get("raw_payload_hex"), "raw_payload_hex").upper()
        if len(raw) % 2 or any(char not in "0123456789ABCDEF" for char in raw):
            raise ValueError("raw_payload_hex must be complete-byte hexadecimal")
        if "pgn" in record and record["pgn"] is not None:
            _integer(record["pgn"], "pgn", 0, 0x3FFFF)
        if "source_address" in record and record["source_address"] is not None:
            _integer(record["source_address"], "source_address", 0, 0xFF)
        lamps = record.get("lamp_status")
        if not isinstance(lamps, Mapping):
            raise ValueError("lamp_status is required")
        frozen_lamps: dict[str, Mapping[str, int]] = {}
        for bank, values in lamps.items():
            bank_name = _text(bank, "lamp_status key")
            if not isinstance(values, Mapping):
                raise ValueError("lamp status banks must be mappings")
            frozen_lamps[bank_name] = MappingProxyType({
                _text(name, "lamp name"): _integer(value, "lamp status", 0, 3)
                for name, value in values.items()
            })
        raw_dtcs = record.get("dtcs")
        if not isinstance(raw_dtcs, (list, tuple)):
            raise ValueError("dtcs must be a list or tuple")
        dtcs: list[Mapping[str, Any]] = []
        for index, dtc in enumerate(raw_dtcs):
            if not isinstance(dtc, Mapping):
                raise ValueError(f"dtcs[{index}] must be a mapping")
            normalized = dict(dtc)
            normalized["spn"] = _integer(dtc.get("spn"), "spn", 0, MAX_SPN)
            normalized["fmi"] = _integer(dtc.get("fmi"), "fmi", 0, MAX_FMI)
            normalized["occurrence_count"] = _integer(dtc.get("occurrence_count"), "occurrence_count", 0, MAX_OCCURRENCE)
            normalized["raw_hex"] = _text(dtc.get("raw_hex"), "dtc raw_hex").upper()
            if len(normalized["raw_hex"]) != 8 or any(char not in "0123456789ABCDEF" for char in normalized["raw_hex"]):
                raise ValueError(f"dtcs[{index}].raw_hex must be one complete four-byte value")
            dtcs.append(MappingProxyType(normalized))
        provenance = {key: value for key, value in record.items() if key not in {"dtcs", "lamp_status"}}
        return cls(parser_version, message, captured_at, source, raw,
                   MappingProxyType(frozen_lamps), tuple(dtcs), MappingProxyType(provenance))


@dataclass(frozen=True)
class ProtocolCatalogEntry:
    """An app-supplied local definition; absent definitions stay unknown."""

    protocol: str
    message_type: str
    identifier: str
    meaning: str
    source: str

    def __post_init__(self) -> None:
        protocol = _text(self.protocol, "protocol").upper()
        message = _text(self.message_type, "message_type").upper()
        identifier = _text(self.identifier, "identifier")
        meaning = _text(self.meaning, "meaning")
        source = _text(self.source, "source")
        if protocol != "J1939" or message not in SUPPORTED_MESSAGES:
            raise ValueError("unsupported protocol or message_type")
        object.__setattr__(self, "protocol", protocol)
        object.__setattr__(self, "message_type", message)
        object.__setattr__(self, "identifier", identifier)
        object.__setattr__(self, "meaning", meaning)
        object.__setattr__(self, "source", source)


class ProtocolCatalog:
    """Deterministic lookup over caller-supplied entries only."""

    def __init__(self, entries: Any = ()) -> None:
        normalized = tuple(entries)
        if any(not isinstance(entry, ProtocolCatalogEntry) for entry in normalized):
            raise TypeError("catalog entries must be ProtocolCatalogEntry values")
        self._entries = tuple(sorted(normalized, key=lambda entry: (entry.protocol, entry.message_type, entry.identifier, entry.source)))
        self._by_key = {(entry.protocol, entry.message_type, entry.identifier): entry for entry in self._entries}

    def lookup(self, *, message_type: str, spn: int) -> ProtocolCatalogEntry | None:
        message = _text(message_type, "message_type").upper()
        if message not in SUPPORTED_MESSAGES:
            raise ValueError("message_type must be DM1 or DM2")
        identifier = f"SPN:{_integer(spn, 'spn', 0, MAX_SPN)}"
        return self._by_key.get(("J1939", message, identifier)) or self._by_key.get(("J1939", message, str(spn)))

    @property
    def entries(self) -> tuple[ProtocolCatalogEntry, ...]:
        return self._entries
