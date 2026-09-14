# ACS Ghidra Validation Script
# Language: Jython (runs inside Ghidra's Script Manager)
#
# PURPOSE: Cross-reference ACS function candidates against Ghidra's analysis.
# Produces a validation report that feeds back into the ACS knowledge graph.
#
# PREREQUISITES:
#   1. Import firmware with acs_ghidra_import.py
#   2. Run Analysis > Auto Analyze (accept defaults, wait for completion)
#   3. THEN run this script
#
# OUTPUT: Writes JSON to the path you choose when prompted.
#   The output file is consumed by acs_graph_updater.py (outside Ghidra).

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

    def addr(offset):
        return space.getAddress(offset)

    def get_offset(address):
        return address.getOffset()

    # ================================================================
    # STEP 1: Load ACS candidates
    # ================================================================
    candidates_path = askFile("Select ACS function_candidates.json", "Open")
    if candidates_path is None:
        print("[ACS] Cancelled.")
        return

    with open(candidates_path.getAbsolutePath(), "r") as f:
        acs_data = json.loads(f.read())

    acs_candidates = acs_data.get("candidates", [])
    print("[ACS] Loaded %d ACS candidates" % len(acs_candidates))

    # ================================================================
    # STEP 2: Collect all Ghidra-discovered functions
    # ================================================================
    ghidra_functions = {}
    func = funcMgr.getFunctionAt(program.getMinAddress())
    if func is None:
        func_iter = funcMgr.getFunctions(True)
    else:
        func_iter = funcMgr.getFunctions(True)

    ghidra_count = 0
    for func in func_iter:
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
        ghidra_count += 1

    print("[ACS] Ghidra has %d functions" % ghidra_count)

    # ================================================================
    # STEP 3: Cross-reference ACS candidates vs Ghidra functions
    # ================================================================
    validated = []       # ACS candidate confirmed by Ghidra
    false_positive = []  # ACS candidate NOT a Ghidra function
    ghidra_only = []     # Ghidra function NOT in ACS candidates
    near_miss = []       # ACS candidate within 16 bytes of a Ghidra function

    acs_addresses = set()
    for cand in acs_candidates:
        cand_addr = int(cand["address"], 16)
        acs_addresses.add(cand_addr)

        if cand_addr in ghidra_functions:
            gf = ghidra_functions[cand_addr]
            # Trust model: Ghidra match is corroboration, not automatic confirmation.
            # POSSIBLE + Ghidra = LIKELY, LIKELY + Ghidra = LIKELY-STRONG,
            # CONFIRMED stays CONFIRMED (hardware-defined only).
            upgrade_map = {
                "POSSIBLE": "LIKELY",
                "UNKNOWN": "LIKELY",
                "LIKELY": "LIKELY-STRONG",
                "CONFIRMED": "CONFIRMED",
            }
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
            # Check for near miss (ACS off by a few bytes)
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
                    "acs_frame_size": cand.get("frame_size", 0),
                    "reason": "no_ghidra_function_at_address",
                })

    # Functions Ghidra found that ACS missed entirely
    for gaddr, gf in ghidra_functions.items():
        if gaddr not in acs_addresses:
            # Check if it's near any ACS candidate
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
                    "note": "ACS scan blind spot - different prologue or non-standard entry",
                })

    # ================================================================
    # STEP 4: Compute accuracy stats
    # ================================================================
    total_acs = len(acs_candidates)
    stats = {
        "acs_candidates_total": total_acs,
        "ghidra_functions_total": ghidra_count,
        "validated_matches": len(validated),
        "false_positives": len(false_positive),
        "near_misses": len(near_miss),
        "ghidra_only": len(ghidra_only),
        "acs_precision": round(len(validated) / max(total_acs, 1) * 100, 1),
        "acs_recall": round(len(validated) / max(ghidra_count, 1) * 100, 1),
    }

    # Break down false positives by ACS confidence tier
    fp_by_tier = {}
    for fp in false_positive:
        tier = fp["acs_confidence"]
        fp_by_tier[tier] = fp_by_tier.get(tier, 0) + 1
    stats["false_positives_by_tier"] = fp_by_tier

    # Break down validated by ACS confidence tier
    val_by_tier = {}
    for v in validated:
        tier = v["acs_confidence"]
        val_by_tier[tier] = val_by_tier.get(tier, 0) + 1
    stats["validated_by_tier"] = val_by_tier

    # ================================================================
    # STEP 5: Identify interesting functions for beginner explanations
    # ================================================================
    # Pick functions that are good teaching examples:
    #   - Exception handlers (known purpose)
    #   - Boot entry (known purpose)
    #   - Most-called functions (likely utility/library)
    #   - Smallest functions (likely wrappers, easy to read)
    #   - Functions with custom names (user or Ghidra labeled)

    teaching_candidates = []

    # Exception handlers - always interesting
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
                "why_interesting": "Hardware-defined entry point. Good for learning PowerPC exception handling.",
            })

    # Top 20 most-called (utility functions)
    by_calls = sorted(ghidra_functions.items(), key=lambda x: x[1]["call_count"], reverse=True)
    for gaddr, gf in by_calls[:20]:
        if gf["call_count"] > 5:
            teaching_candidates.append({
                "address": "0x%06X" % gaddr,
                "category": "highly_referenced",
                "ghidra_name": gf["name"],
                "ghidra_size": gf["size"],
                "call_count": gf["call_count"],
                "why_interesting": "Called %d times. Likely a utility or library function." % gf["call_count"],
            })

    # Smallest non-thunk functions (easy to understand)
    non_thunks = [(a, f) for a, f in ghidra_functions.items() if not f["is_thunk"] and f["size"] > 4]
    by_size = sorted(non_thunks, key=lambda x: x[1]["size"])
    for gaddr, gf in by_size[:10]:
        teaching_candidates.append({
            "address": "0x%06X" % gaddr,
            "category": "small_function",
            "ghidra_name": gf["name"],
            "ghidra_size": gf["size"],
            "why_interesting": "Only %d bytes. Simple enough to read instruction-by-instruction." % gf["size"],
        })

    # ================================================================
    # STEP 6: Write output
    # ================================================================
    output = {
        "disclaimer": "Validation of ACS candidates against Ghidra auto-analysis. Ghidra is authoritative.",
        "firmware": program.getName(),
        "ghidra_language": str(program.getLanguage()),
        "stats": stats,
        "validated": validated,
        "false_positives": false_positive[:100],
        "false_positive_count_full": len(false_positive),
        "near_misses": near_miss,
        "ghidra_only": ghidra_only[:100],
        "ghidra_only_count_full": len(ghidra_only),
        "teaching_candidates": teaching_candidates,
    }

    out_path = askFile("Save validation results JSON", "Save")
    if out_path is None:
        print("[ACS] Save cancelled.")
        return

    with open(out_path.getAbsolutePath(), "w") as f:
        f.write(json.dumps(output, indent=2))

    # ================================================================
    # STEP 7: Print summary
    # ================================================================
    print("")
    print("=" * 60)
    print("[ACS] VALIDATION COMPLETE")
    print("=" * 60)
    print("")
    print("  ACS candidates:        %d" % stats["acs_candidates_total"])
    print("  Ghidra functions:      %d" % stats["ghidra_functions_total"])
    print("")
    print("  Validated (exact match): %d" % stats["validated_matches"])
    print("  False positives:         %d" % stats["false_positives"])
    print("  Near misses (<16 bytes): %d" % stats["near_misses"])
    print("  Ghidra-only (ACS missed):%d" % stats["ghidra_only"])
    print("")
    print("  ACS precision: %.1f%%" % stats["acs_precision"])
    print("    (what %% of ACS candidates are real functions)")
    print("  ACS recall:    %.1f%%" % stats["acs_recall"])
    print("    (what %% of real functions ACS found)")
    print("")
    print("  False positives by ACS tier:")
    for tier, count in sorted(fp_by_tier.items()):
        print("    %-12s: %d" % (tier, count))
    print("")
    print("  Validated by ACS tier:")
    for tier, count in sorted(val_by_tier.items()):
        print("    %-12s: %d" % (tier, count))
    print("")
    print("  Teaching candidates: %d" % len(teaching_candidates))
    print("")
    print("  Results saved to: %s" % out_path.getAbsolutePath())
    print("")
    print("[ACS] Next: run acs_graph_updater.py outside Ghidra to feed results into the knowledge graph.")

run()
