"""
ACS Medium-Scope Validation - cross-references medium-scope Ghidra functions
against ACS candidates and produces medium_validation_results.json.

Usage:
    python acs_medium_validate.py <medium_export.json> <candidates.json> <output.json>
"""
import json
import sys
import os

def main():
    if len(sys.argv) < 4:
        print("Usage: python acs_medium_validate.py <medium_export.json> <candidates.json> <output.json>")
        sys.exit(1)

    medium_path = sys.argv[1]
    candidates_path = sys.argv[2]
    output_path = sys.argv[3]

    with open(medium_path, "r", encoding="utf-8") as f:
        medium = json.load(f)

    with open(candidates_path, "r", encoding="utf-8") as f:
        candidates_data = json.load(f)

    candidates = candidates_data.get("candidates", [])
    cand_by_addr = {}
    for c in candidates:
        cand_by_addr[int(c["address"], 16)] = c

    upgrade_map = {
        "POSSIBLE": "LIKELY",
        "UNKNOWN": "LIKELY",
        "LIKELY": "LIKELY-STRONG",
        "LIKELY-STRONG": "LIKELY-STRONG",
        "CONFIRMED": "CONFIRMED",
    }

    validated = []
    ghidra_only = []
    by_category = {}

    for func in medium["functions"]:
        addr = int(func["address"], 16)
        categories = func.get("categories", [])
        reasons = func.get("discovery_reasons", [])

        for cat in categories:
            by_category[cat] = by_category.get(cat, 0) + 1

        if addr in cand_by_addr:
            cand = cand_by_addr[addr]
            old_conf = cand.get("confidence", "UNKNOWN")
            new_conf = upgrade_map.get(old_conf, "LIKELY")

            validated.append({
                "address": func["address"],
                "ghidra_name": func["name"],
                "categories": categories,
                "discovery_reasons": reasons,
                "acs_confidence": old_conf,
                "new_confidence": new_conf,
                "ghidra_size": func["size"],
                "ghidra_instruction_count": func["instruction_count"],
                "is_thunk": func["is_thunk"],
                "callee_count": len(func.get("callees", [])),
                "caller_count": func.get("caller_count", 0),
                "has_decompiled_c": "decompiled_c" in func,
                "peripheral_refs": [p["peripheral"] for p in func.get("peripheral_references", [])],
            })
        else:
            near_cand = None
            for delta in range(-16, 17, 2):
                check = addr + delta
                if check in cand_by_addr and delta != 0:
                    near_cand = {"delta": delta, "acs_addr": "0x%06X" % check,
                                 "acs_conf": cand_by_addr[check].get("confidence", "UNKNOWN")}
                    break

            entry = {
                "address": func["address"],
                "ghidra_name": func["name"],
                "categories": categories,
                "discovery_reasons": reasons,
                "ghidra_size": func["size"],
                "ghidra_instruction_count": func["instruction_count"],
                "is_thunk": func["is_thunk"],
                "callee_count": len(func.get("callees", [])),
                "caller_count": func.get("caller_count", 0),
                "note": "ACS scan blind spot - no prologue candidate at this address",
            }
            if near_cand:
                entry["near_miss"] = near_cand
            ghidra_only.append(entry)

    val_by_category = {}
    for v in validated:
        for cat in v["categories"]:
            val_by_category[cat] = val_by_category.get(cat, 0) + 1

    go_by_category = {}
    for g in ghidra_only:
        for cat in g["categories"]:
            go_by_category[cat] = go_by_category.get(cat, 0) + 1

    val_by_tier = {}
    for v in validated:
        tier = v["acs_confidence"]
        val_by_tier[tier] = val_by_tier.get(tier, 0) + 1

    total_medium = len(medium["functions"])
    stats = {
        "medium_scope_total": total_medium,
        "acs_corroborated": len(validated),
        "ghidra_only": len(ghidra_only),
        "corroboration_rate_pct": round(float(len(validated)) / max(total_medium, 1) * 100, 1),
        "category_totals": by_category,
        "validated_by_category": val_by_category,
        "ghidra_only_by_category": go_by_category,
        "validated_by_acs_tier": val_by_tier,
    }

    output = {
        "disclaimer": "Ghidra output is EVIDENCE, not ground truth. "
                      "Corroborated candidates upgrade one confidence tier.",
        "scope": "medium",
        "stats": stats,
        "validated": validated,
        "ghidra_only": ghidra_only,
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)

    print("")
    print("=" * 60)
    print("  MEDIUM-SCOPE VALIDATION RESULTS")
    print("=" * 60)
    print("  Functions in medium scope: %d" % total_medium)
    print("  ACS corroborated:          %d" % len(validated))
    print("  Ghidra-only (ACS missed):  %d" % len(ghidra_only))
    print("  Corroboration rate:        %.1f%%" % stats["corroboration_rate_pct"])
    print("")
    print("  By category:")
    for cat in sorted(by_category.keys()):
        v = val_by_category.get(cat, 0)
        g = go_by_category.get(cat, 0)
        print("    %-25s total=%d  acs=%d  ghidra_only=%d" % (cat, by_category[cat], v, g))
    print("")
    print("  By ACS tier (corroborated only):")
    for tier in ["CONFIRMED", "LIKELY-STRONG", "LIKELY", "POSSIBLE", "UNKNOWN"]:
        if tier in val_by_tier:
            new_tier = upgrade_map.get(tier, "LIKELY")
            print("    %-15s %d -> %s" % (tier, val_by_tier[tier], new_tier))
    print("")
    print("  Output: %s" % output_path)


if __name__ == "__main__":
    main()
