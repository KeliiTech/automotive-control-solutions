# ACS Ghidra Headless Validation Script
# Runs via analyzeHeadless as a postScript
#
# Usage (called by pipeline, not directly):
#   analyzeHeadless ... -postScript acs_validate_headless.py <candidates_json> <output_json>

import json
import os
from ghidra.program.model.symbol import SourceType
from ghidra.program.model.listing import Function

def run():
    program = getCurrentProgram()
    listing = program.getListing()
    funcMgr = program.getFunctionManager()
    refMgr = program.getReferenceManager()
    space = program.getAddressFactory().getDefaultAddressSpace()

    args = getScriptArgs()
    if len(args) < 2:
        print("[ACS ERROR] Need 2 args: <candidates_json_path> <output_json_path>")
        return

    candidates_path = args[0]
    output_path = args[1]

    def addr(offset):
        return space.getAddress(offset)

    def get_offset(address):
        return address.getOffset()

    # Load ACS candidates
    with open(candidates_path, "r") as f:
        acs_data = json.loads(f.read())

    acs_candidates = acs_data.get("candidates", [])
    print("[ACS] Loaded %d ACS candidates" % len(acs_candidates))

    # Collect Ghidra functions
    ghidra_functions = {}
    for func in funcMgr.getFunctions(True):
        entry = get_offset(func.getEntryPoint())
        body = func.getBody()
        size = 0
        for rng in body:
            size += rng.getLength()

        call_count = 0
        refs = refMgr.getReferencesTo(func.getEntryPoint())
        for ref in refs:
            if ref.getReferenceType().isCall():
                call_count += 1

        ghidra_functions[entry] = {
            "name": func.getName(),
            "size": size,
            "call_count": call_count,
            "is_thunk": func.isThunk(),
            "stack_frame_size": func.getStackFrame().getFrameSize(),
            "param_count": func.getParameterCount(),
            "has_custom_name": not func.getName().startswith("FUN_"),
        }

    ghidra_count = len(ghidra_functions)
    print("[ACS] Ghidra has %d functions" % ghidra_count)

    # Cross-reference
    validated = []
    false_positive = []
    ghidra_only = []
    near_miss = []

    upgrade_map = {
        "POSSIBLE": "LIKELY",
        "UNKNOWN": "LIKELY",
        "LIKELY": "LIKELY-STRONG",
        "CONFIRMED": "CONFIRMED",
    }

    acs_addresses = set()
    for cand in acs_candidates:
        cand_addr = int(cand["address"], 16)
        acs_addresses.add(cand_addr)

        if cand_addr in ghidra_functions:
            gf = ghidra_functions[cand_addr]
            old_conf = cand["confidence"]
            new_conf = upgrade_map.get(old_conf, "LIKELY")

            validated.append({
                "address": cand["address"],
                "acs_confidence": old_conf,
                "acs_evidence": cand["evidence"],
                "acs_frame_size": cand.get("frame_size", 0),
                "acs_estimated_size": cand.get("estimated_size", 0),
                "ghidra_name": gf["name"],
                "ghidra_size": gf["size"],
                "ghidra_call_count": gf["call_count"],
                "ghidra_stack_frame": gf["stack_frame_size"],
                "ghidra_param_count": gf["param_count"],
                "ghidra_is_thunk": gf["is_thunk"],
                "new_confidence": new_conf,
                "confidence_reasoning": "ACS %s + Ghidra corroboration = %s" % (old_conf, new_conf),
            })
        else:
            found_near = None
            for delta in range(-16, 17, 2):
                check = cand_addr + delta
                if check in ghidra_functions and delta != 0:
                    found_near = (delta, check)
                    break
            if found_near:
                delta, nearby_addr = found_near
                gf = ghidra_functions[nearby_addr]
                near_miss.append({
                    "acs_address": cand["address"],
                    "ghidra_address": "0x%06X" % nearby_addr,
                    "offset_delta": delta,
                    "acs_confidence": cand["confidence"],
                    "ghidra_name": gf["name"],
                    "ghidra_size": gf["size"],
                })
            else:
                false_positive.append({
                    "address": cand["address"],
                    "acs_confidence": cand["confidence"],
                    "acs_evidence": cand["evidence"],
                    "reason": "no_ghidra_function_at_address",
                })

    for gaddr, gf in ghidra_functions.items():
        if gaddr not in acs_addresses:
            is_near_acs = False
            for delta in range(-16, 17, 2):
                if (gaddr + delta) in acs_addresses:
                    is_near_acs = True
                    break
            if not is_near_acs:
                ghidra_only.append({
                    "address": "0x%06X" % gaddr,
                    "ghidra_name": gf["name"],
                    "ghidra_size": gf["size"],
                    "ghidra_call_count": gf["call_count"],
                    "note": "ACS scan blind spot",
                })

    # Stats
    total_acs = len(acs_candidates)
    fp_by_tier = {}
    for fp in false_positive:
        tier = fp["acs_confidence"]
        fp_by_tier[tier] = fp_by_tier.get(tier, 0) + 1
    val_by_tier = {}
    for v in validated:
        tier = v["acs_confidence"]
        val_by_tier[tier] = val_by_tier.get(tier, 0) + 1

    stats = {
        "acs_candidates_total": total_acs,
        "ghidra_functions_total": ghidra_count,
        "validated_matches": len(validated),
        "false_positives": len(false_positive),
        "near_misses": len(near_miss),
        "ghidra_only": len(ghidra_only),
        "acs_precision": round(float(len(validated)) / max(total_acs, 1) * 100, 1),
        "acs_recall": round(float(len(validated)) / max(ghidra_count, 1) * 100, 1),
        "false_positives_by_tier": fp_by_tier,
        "validated_by_tier": val_by_tier,
    }

    # Teaching candidates: exception handlers + top called + smallest
    teaching_candidates = []
    handler_addrs = [0x4488, 0x6C80, 0x6CB0, 0x6CC8, 0x6CE0, 0x6CF8,
                     0x6D10, 0x6D40, 0x6D58, 0x6D70, 0x6D88, 0x6DA0,
                     0x6DB8, 0x9184, 0xA32C, 0xA406]
    for ha in handler_addrs:
        if ha in ghidra_functions:
            gf = ghidra_functions[ha]
            teaching_candidates.append({
                "address": "0x%06X" % ha,
                "category": "exception_handler",
                "ghidra_name": gf["name"],
                "ghidra_size": gf["size"],
                "why_interesting": "Hardware-defined entry point.",
            })

    by_calls = sorted(ghidra_functions.items(), key=lambda x: x[1]["call_count"], reverse=True)
    for gaddr, gf in by_calls[:20]:
        if gf["call_count"] > 5:
            teaching_candidates.append({
                "address": "0x%06X" % gaddr,
                "category": "highly_referenced",
                "ghidra_name": gf["name"],
                "ghidra_size": gf["size"],
                "call_count": gf["call_count"],
                "why_interesting": "Called %d times." % gf["call_count"],
            })

    non_thunks = [(a, f) for a, f in ghidra_functions.items() if not f["is_thunk"] and f["size"] > 4]
    by_size = sorted(non_thunks, key=lambda x: x[1]["size"])
    for gaddr, gf in by_size[:10]:
        teaching_candidates.append({
            "address": "0x%06X" % gaddr,
            "category": "small_function",
            "ghidra_name": gf["name"],
            "ghidra_size": gf["size"],
            "why_interesting": "Only %d bytes." % gf["size"],
        })

    # Write output
    output = {
        "disclaimer": "Ghidra output is EVIDENCE, not automatic truth. Corroborated candidates upgrade one confidence tier, not to CONFIRMED.",
        "firmware": program.getName(),
        "ghidra_language": str(program.getLanguage()),
        "stats": stats,
        "validated": validated,
        "false_positives": false_positive[:200],
        "false_positive_count_full": len(false_positive),
        "near_misses": near_miss,
        "ghidra_only": ghidra_only[:200],
        "ghidra_only_count_full": len(ghidra_only),
        "teaching_candidates": teaching_candidates,
    }

    with open(output_path, "w") as f:
        f.write(json.dumps(output, indent=2))

    print("")
    print("=" * 60)
    print("[ACS] VALIDATION COMPLETE")
    print("=" * 60)
    print("  ACS candidates:   %d" % stats["acs_candidates_total"])
    print("  Ghidra functions:  %d" % stats["ghidra_functions_total"])
    print("  Corroborated:      %d" % stats["validated_matches"])
    print("  False positives:   %d" % stats["false_positives"])
    print("  Near misses:       %d" % stats["near_misses"])
    print("  Ghidra-only:       %d" % stats["ghidra_only"])
    print("  Precision: %.1f%%" % stats["acs_precision"])
    print("  Recall:    %.1f%%" % stats["acs_recall"])
    print("  Teaching cands:    %d" % len(teaching_candidates))
    print("  Output: %s" % output_path)

run()
