"""Step 4 — DEFINITIONS BRIDGE.

Converts the ACS calibration library (calset + 4 WinOLS cluster records,
Dell 05_KNOWLEDGE_BASE/calibration_library — read-only source) into
editor-agnostic JSON + TunerPro XDF.

HONEST SCOPE: the library on the Dell/Kelii holds the 853 addresses only
in aggregate (per-cluster counts, address ranges, name prefixes). The
per-address WinOLS CSV that ACS clustered from was NOT found on the Dell
(C:/E: searched 2026-12-19) or on Kelii — it lived at a G:\\Downloads path
on the original analysis machine. The bridge therefore emits REGION-level
definitions (4 cluster regions covering all 853 addresses) and reports
the loss explicitly instead of inventing addresses. If the CSV is later
recovered, `convert()` accepts it via `csv_path` and emits per-address
entries with zero code changes to the XDF writer.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

CLUSTER_FILES = [
    "calreg_winols_cluster_1.yaml",
    "calreg_winols_cluster_2.yaml",
    "calreg_winols_cluster_3.yaml",
    "calreg_winols_cluster_4.yaml",
]


def _yaml_field(text: str, key: str):
    m = re.search(rf"^\s*{re.escape(key)}:\s*(.+)$", text, re.M)
    return m.group(1).strip().strip('"') if m else None


def parse_cluster(path: Path) -> dict:
    text = Path(path).read_text(errors="replace")
    rng = re.search(r"address_range:\s*\n\s*start:\s*(0x[0-9A-Fa-f]+)\s*\n\s*end:\s*(0x[0-9A-Fa-f]+)", text)
    prefixes = []
    for m in re.finditer(r"-\s*prefix:\s*(\S+)\s*\n\s*count:\s*(\d+)\s*\n\s*description:\s*(.+)", text):
        prefixes.append({"prefix": m.group(1), "count": int(m.group(2)),
                         "description": m.group(3).strip()})
    return {
        "id": _yaml_field(text, "id"),
        "display_name": _yaml_field(text, "display_name"),
        "confidence": _yaml_field(text, "confidence"),
        "start": int(rng.group(1), 16) if rng else None,
        "end": int(rng.group(2), 16) if rng else None,
        "count": int(_yaml_field(text, "count") or 0),
        "content_type": _yaml_field(text, "content_type"),
        "prefixes": prefixes,
        "level": "REGION",
    }


def parse_winols_csv(csv_path: Path) -> list:
    """Per-address entries, if the original WinOLS CSV is ever recovered."""
    entries = []
    with open(csv_path, newline="", encoding="utf-8-sig", errors="replace") as f:
        sample = f.read(2048)
        f.seek(0)
        delim = ";" if sample.count(";") > sample.count(",") else ","
        for row in csv.DictReader(f, delimiter=delim):
            addr = (row.get("Address") or "").strip()
            if addr:
                entries.append({
                    "address": int(addr, 16) if addr.lower().startswith("0x") else int(addr),
                    "name": (row.get("Name") or "").strip(),
                    "size": (row.get("Size") or "").strip(),
                    "level": "ADDRESS",
                })
    return entries


def convert(calibration_library: Path, out_dir: Path, csv_path: Path | None = None) -> dict:
    calibration_library = Path(calibration_library)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    clusters = [parse_cluster(calibration_library / f) for f in CLUSTER_FILES]
    addresses = parse_winols_csv(csv_path) if csv_path else []
    total_claimed = sum(c["count"] for c in clusters)

    model = {
        "calset": "calset:stock_55543455",
        "firmware": "fw:stock_dump_55543455",
        "controller_family": "ACDelco E98 (MPC5674F)",
        "claimed_addresses_total": total_claimed,
        "regions": clusters,
        "addresses": addresses,
    }
    (out_dir / "acs_e98_definitions.json").write_text(json.dumps(model, indent=2))
    (out_dir / "acs_e98_definitions.xdf").write_text(to_xdf(model))

    report = {
        "clusters_in": len(clusters),
        "addresses_claimed_in_library": total_claimed,
        "region_entries_out": len(clusters),
        "individual_addresses_out": len(addresses),
        "losses": [] if addresses else [
            "Individual address/name/size rows: source WinOLS CSV not present on Dell or Kelii "
            "(searched 2026-12-19); library holds them in aggregate only. "
            "853 addresses are covered as 4 region definitions, not 853 map definitions."
        ],
        "notes": "Region entries are labelled REGION level in both outputs; no address was invented.",
    }
    (out_dir / "conversion_report.json").write_text(json.dumps(report, indent=2))
    return report


def to_xdf(model: dict) -> str:
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<XDFFORMAT version=\"1.70\">",
             "  <XDFHEADER>", "    <flags>0x1</flags>",
             "    <description>ACS E98 (MPC5674F) definitions — REGION level, "
             "converted from ACS calibration_library 2026-12-19. "
             "Individual WinOLS addresses not present in source library.</description>",
             "    <BASEOFFSET offset=\"0\" subtract=\"0\" />",
             "  </XDFHEADER>"]
    for i, c in enumerate(model["regions"], 1):
        lines += [
            "  <XDFCONSTANT>",
            f"    <title>{c['id']} — {c['content_type']} (REGION, {c['count']} WinOLS items)</title>",
            f"    <description>Range {hex(c['start'])}-{hex(c['end'])}; confidence {c['confidence']}; "
            "region-level placeholder converted from ACS cluster record — not an individual map.</description>",
            "    <CATEGORYMEM index=\"0\" category=\"17\" />",
            f"    <EMBEDDEDDATA mmedaddress=\"{hex(c['start'])}\" mmedelementsizebits=\"16\" />",
            "    <units>region</units>",
            "    <outputtype>3</outputtype>",
            "    <MATH equation=\"X\">", "      <VAR id=\"X\" />", "    </MATH>",
            "  </XDFCONSTANT>",
        ]
    for a in model["addresses"]:
        lines += [
            "  <XDFCONSTANT>",
            f"    <title>{a['name']}</title>",
            "    <CATEGORYMEM index=\"0\" category=\"17\" />",
            f"    <EMBEDDEDDATA mmedaddress=\"{hex(a['address'])}\" mmedelementsizebits=\"16\" />",
            "    <MATH equation=\"X\">", "      <VAR id=\"X\" />", "    </MATH>",
            "  </XDFCONSTANT>",
        ]
    lines.append("</XDFFORMAT>")
    return "\n".join(lines) + "\n"
