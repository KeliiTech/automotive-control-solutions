"""
ACS Graph Updater - feeds Ghidra validation results back into the knowledge graph.

Reads the JSON output from acs_validate_candidates.py (Ghidra) and:
  1. Updates function_candidates.json with CONFIRMED status for validated entries
  2. Appends new evidence records to evidence_ledger.yaml
  3. Writes a validation summary entity to the firmware library
  4. Prints a change report

Usage:
    python acs_graph_updater.py <validation_results.json>

Input:  JSON from acs_validate_candidates.py (run inside Ghidra)
Output: Updated files in 04_ANALYSIS/ and 05_KNOWLEDGE_BASE/
"""

import json
import sys
import os
from datetime import datetime

ACS_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CANDIDATES_PATH = os.path.join(ACS_ROOT, "04_ANALYSIS", "firmware_structure", "function_candidates.json")
EVIDENCE_PATH = os.path.join(ACS_ROOT, "05_KNOWLEDGE_BASE", "_graph", "evidence_ledger.yaml")
VALIDATION_ENTITY_DIR = os.path.join(ACS_ROOT, "05_KNOWLEDGE_BASE", "firmware_library")


def load_validation(path):
    with open(path, "r") as f:
        return json.load(f)


def update_candidates(validation):
    """Update function_candidates.json: mark validated entries as GHIDRA_CORROBORATED.

    TRUST MODEL: Ghidra output is EVIDENCE, not automatic truth.
    - ACS POSSIBLE + Ghidra match -> LIKELY (two independent signals agree)
    - ACS LIKELY + Ghidra match -> LIKELY-STRONG (prologue + call-site + Ghidra)
    - ACS CONFIRMED + Ghidra match -> CONFIRMED (hardware-defined + Ghidra)
    - Only hardware-defined entries (vector targets) stay CONFIRMED.
    - Everything else requires firmware byte verification before CONFIRMED.
    """
    if not os.path.exists(CANDIDATES_PATH):
        print("[ERROR] function_candidates.json not found at %s" % CANDIDATES_PATH)
        return 0

    with open(CANDIDATES_PATH, "r") as f:
        candidates_data = json.load(f)

    validated_addrs = {v["address"] for v in validation.get("validated", [])}
    upgrade_map = {
        "POSSIBLE": "LIKELY",
        "UNKNOWN": "LIKELY",
        "LIKELY": "LIKELY-STRONG",
        "CONFIRMED": "CONFIRMED",
    }
    updated_count = 0

    for cand in candidates_data.get("candidates", []):
        if cand["address"] in validated_addrs:
            old_conf = cand["confidence"]
            cand["confidence"] = upgrade_map.get(old_conf, "LIKELY")
            cand["evidence"] = "ACS %s + Ghidra auto-analysis corroboration" % old_conf
            cand["ghidra_corroborated"] = True
            updated_count += 1

    # Update tier counts
    tiers = {"CONFIRMED": 0, "LIKELY": 0, "POSSIBLE": 0, "UNKNOWN": 0}
    for cand in candidates_data.get("candidates", []):
        tier = cand.get("confidence", "UNKNOWN")
        if tier in tiers:
            tiers[tier] += 1
    candidates_data["confidence_tiers"] = tiers

    # Add validation metadata
    candidates_data["last_ghidra_validation"] = {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "ghidra_function_count": validation["stats"]["ghidra_functions_total"],
        "validated_matches": validation["stats"]["validated_matches"],
        "false_positives": validation["stats"]["false_positives"],
        "precision_pct": validation["stats"]["acs_precision"],
        "recall_pct": validation["stats"]["acs_recall"],
    }

    with open(CANDIDATES_PATH, "w") as f:
        json.dump(candidates_data, f, indent=2)

    print("[UPDATED] function_candidates.json: %d candidates upgraded (one tier via Ghidra corroboration)" % updated_count)
    return updated_count


def append_evidence(validation):
    """Append a validation evidence record to evidence_ledger.yaml."""
    stats = validation["stats"]
    date_str = datetime.now().strftime("%Y-%m-%d")

    record = """
  - id: ev:ghidra_validation_001
    claim: "Ghidra auto-analysis corroborated {validated} of {total} ACS function candidates (precision {precision}%%, recall {recall}%%)"
    source: "Ghidra {lang} auto-analysis + acs_validate_candidates.py ({date})"
    confidence: LIKELY
    reasoning: >
      Ghidra discovered {ghidra_count} functions via its own analysis engine.
      {validated} ACS prologue candidates matched Ghidra function entry points exactly.
      {fp} ACS candidates were false positives (byte patterns in non-code data).
      {near} near-misses (ACS within 16 bytes of Ghidra entry).
      {ghidra_only} functions found by Ghidra that ACS missed (blind spots in prologue scan).
      NOTE: Ghidra output is EVIDENCE, not ground truth. Corroborated candidates are
      upgraded one tier (POSSIBLE->LIKELY, LIKELY->LIKELY-STRONG), not auto-CONFIRMED.
      Only hardware-defined entries (vector table targets) remain CONFIRMED.
""".format(
        validated=stats["validated_matches"],
        total=stats["acs_candidates_total"],
        precision=stats["acs_precision"],
        recall=stats["acs_recall"],
        ghidra_count=stats["ghidra_functions_total"],
        fp=stats["false_positives"],
        near=stats["near_misses"],
        ghidra_only=stats["ghidra_only"],
        lang=validation.get("ghidra_language", "PowerPC:BE:32:e200"),
        date=date_str,
    )

    with open(EVIDENCE_PATH, "a", encoding="utf-8") as f:
        f.write("\n  # ---- Ghidra validation evidence (%s) ----" % date_str)
        f.write(record)

    print("[UPDATED] evidence_ledger.yaml: appended ev:ghidra_validation_001")


def write_validation_entity(validation):
    """Write a validation summary YAML entity."""
    stats = validation["stats"]
    date_str = datetime.now().strftime("%Y-%m-%d")

    yaml_content = """# ACS Ghidra Validation Summary (auto-generated by acs_graph_updater.py)
id: validation:ghidra_auto_analysis_001
canonical: true
type: validation_result
display_name: "Ghidra Validation of ACS Function Candidates"
date: {date}
confidence: CONFIRMED

stats:
  acs_candidates: {acs_total}
  ghidra_functions: {ghidra_total}
  validated_matches: {validated}
  false_positives: {fp}
  near_misses: {near}
  ghidra_only_discoveries: {ghidra_only}
  precision_pct: {precision}
  recall_pct: {recall}

interpretation: >
  ACS byte-pattern scanning found {acs_total} prologue candidates.
  Ghidra's disassembler confirmed {validated} of these as real function entry points.
  {fp} were false positives (calibration data matching prologue byte pattern).
  Ghidra found {ghidra_only} additional functions that ACS missed (different prologues,
  tail-called functions, or compiler-generated code with non-standard entry).
  Precision {precision}%% means ~{fp_pct_approx}%% of ACS candidates were noise.
  Recall {recall}%% means ACS found ~{recall}%% of all real functions.

false_positive_breakdown:
{fp_breakdown}

validated_breakdown:
{val_breakdown}

teaching_candidates_count: {teaching_count}

evidence: [ev:ghidra_validation_001]
""".format(
        date=date_str,
        acs_total=stats["acs_candidates_total"],
        ghidra_total=stats["ghidra_functions_total"],
        validated=stats["validated_matches"],
        fp=stats["false_positives"],
        near=stats["near_misses"],
        ghidra_only=stats["ghidra_only"],
        precision=stats["acs_precision"],
        recall=stats["acs_recall"],
        fp_pct_approx=round(100 - stats["acs_precision"], 1),
        teaching_count=len(validation.get("teaching_candidates", [])),
        fp_breakdown="\n".join(
            "  %s: %d" % (tier, count)
            for tier, count in sorted(stats.get("false_positives_by_tier", {}).items())
        ),
        val_breakdown="\n".join(
            "  %s: %d" % (tier, count)
            for tier, count in sorted(stats.get("validated_by_tier", {}).items())
        ),
    )

    out_path = os.path.join(VALIDATION_ENTITY_DIR, "ghidra_validation_summary.yaml")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(yaml_content)

    print("[CREATED] %s" % out_path)


def print_report(validation):
    """Print a human-readable change report."""
    stats = validation["stats"]
    print("")
    print("=" * 60)
    print("  ACS GRAPH UPDATE REPORT")
    print("=" * 60)
    print("")
    print("  Source: Ghidra validation of ACS function candidates")
    print("  Firmware: %s" % validation.get("firmware", "unknown"))
    print("")
    print("  ACCURACY:")
    print("    Precision: %.1f%% (ACS candidates that are real)" % stats["acs_precision"])
    print("    Recall:    %.1f%% (real functions ACS found)" % stats["acs_recall"])
    print("")
    print("  CHANGES APPLIED:")
    print("    - function_candidates.json: %d entries upgraded (one tier via Ghidra corroboration)" % stats["validated_matches"])
    print("    - evidence_ledger.yaml: ev:ghidra_validation_001 appended")
    print("    - ghidra_validation_summary.yaml: created")
    print("")
    print("  WHAT THIS MEANS:")
    if stats["acs_precision"] >= 80:
        print("    ACS prologue scanning is reasonably accurate.")
        print("    Most byte-pattern matches were real function entry points.")
    elif stats["acs_precision"] >= 50:
        print("    ACS prologue scanning has moderate accuracy.")
        print("    A significant fraction of candidates were false positives in data regions.")
    else:
        print("    ACS prologue scanning has low accuracy for this firmware.")
        print("    The calibration region likely contains many bytes matching prologue patterns.")
    print("")

    if stats["ghidra_only"] > 0:
        print("    Ghidra found %d functions ACS missed. These likely use:" % stats["ghidra_only"])
        print("      - Different prologue patterns (not e_stwu r1,-N(r1))")
        print("      - Leaf functions with no stack frame")
        print("      - Compiler-generated thunks or trampolines")
    print("")
    print("  NEXT STEP:")
    print("    Run acs_explain_functions.py to generate beginner-friendly")
    print("    explanations for the teaching candidate functions.")
    print("")


def main():
    if len(sys.argv) < 2:
        print("Usage: python acs_graph_updater.py <validation_results.json>")
        print("")
        print("  validation_results.json = output from acs_validate_candidates.py (Ghidra)")
        sys.exit(1)

    validation_path = sys.argv[1]
    if not os.path.exists(validation_path):
        print("[ERROR] File not found: %s" % validation_path)
        sys.exit(1)

    print("[ACS] Loading validation results from %s" % validation_path)
    validation = load_validation(validation_path)

    print("[ACS] Updating knowledge graph...")
    update_candidates(validation)
    append_evidence(validation)
    write_validation_entity(validation)
    print_report(validation)


if __name__ == "__main__":
    main()
