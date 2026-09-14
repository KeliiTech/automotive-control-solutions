#!/usr/bin/env python
"""
ACS Function Discovery - Find CANDIDATE functions in PowerPC VLE firmware by pattern scanning
Purpose: Identify possible function entry points for validation in Ghidra
Usage:   python acs_function_discovery.py <firmware.bin> [--yaml output.yaml] [--json output.json]
Output:  Candidate list with addresses, confidence tiers, and region classification

IMPORTANT: This is HEURISTIC pattern matching, not confirmed disassembly.
  - Byte pattern 0x1821 + SCI8(F=1) LOOKS LIKE e_stwu r1,-N(r1) but could be
    data that happens to match, or a misaligned instruction boundary.
  - Byte pattern 0x0004 LOOKS LIKE se_blr but could be data or padding.
  - Results are CANDIDATES until validated by a real disassembler (Ghidra).

Confidence tiers:
  CONFIRMED — vector table branch targets (hardware-defined entry points)
  LIKELY    — prologue pattern + called by e_bl from another candidate
  POSSIBLE  — prologue pattern only (no call-site corroboration)
  UNKNOWN   — branch target or code chunk with no prologue pattern

Safety: Read-only analysis. Does not modify firmware.
"""

import sys
import struct
import json

def scan_prologues(data):
    """Find byte patterns matching e_stwu r1,-N(r1). These are CANDIDATES, not confirmed functions."""
    prologues = []
    for i in range(0, len(data) - 4, 2):
        if data[i] == 0x18 and data[i+1] == 0x21:
            hw2 = (data[i+2] << 8) | data[i+3]
            f = (hw2 >> 10) & 1
            scl = (hw2 >> 8) & 3
            ui8 = hw2 & 0xFF
            if f == 1:
                filled = 0xFFFFFF00 | ui8
                disp = (filled << scl) & 0xFFFFFFFF
                if disp >= 0x80000000:
                    disp = disp - 0x100000000
                frame_size = int(-disp)
                prologues.append({
                    'address': i,
                    'frame_size': frame_size,
                    'raw': '%02X%02X%02X%02X' % (data[i], data[i+1], data[i+2], data[i+3]),
                })
    return prologues


def scan_epilogues(data):
    """Find byte patterns matching se_blr (0x0004). CANDIDATES - could be data."""
    epilogues = []
    for i in range(0, len(data) - 2, 2):
        if data[i] == 0x00 and data[i+1] == 0x04:
            epilogues.append(i)
    return epilogues


def scan_call_sites(data):
    """Find byte patterns matching e_bl (branch and link). CANDIDATES - alignment not verified."""
    calls = []
    for i in range(0, len(data) - 4, 2):
        val = struct.unpack_from('>I', data, i)[0]
        opcode = (val >> 26) & 0x3F
        if opcode == 0x1E:  # e_b/e_bl
            lk = val & 1
            if lk:  # e_bl (call)
                bd = val & 0x03FFFFFE
                if bd & 0x02000000:
                    bd = bd - 0x04000000
                target = i + bd
                if 0 <= target < len(data):
                    calls.append({
                        'caller': i,
                        'target': target & 0xFFFFFFFF,
                    })
    return calls


def estimate_function_sizes(prologues, epilogues, data_size):
    """Estimate function end addresses using nearest epilogue after each prologue."""
    epilogue_set = sorted(epilogues)
    functions = []

    for idx, p in enumerate(prologues):
        start = p['address']
        # End is either next prologue or nearest epilogue, whichever comes first
        next_prologue = prologues[idx + 1]['address'] if idx + 1 < len(prologues) else data_size

        # Find first epilogue (se_blr) after this prologue
        end = next_prologue
        for ep in epilogue_set:
            if ep > start and ep < next_prologue:
                end = ep + 2  # +2 for the se_blr instruction itself
                break

        functions.append({
            'address': start,
            'address_hex': '0x%06X' % start,
            'end': end,
            'end_hex': '0x%06X' % end,
            'size': end - start,
            'frame_size': p['frame_size'],
        })

    return functions


def classify_regions(functions):
    """Classify functions into code regions."""
    regions = {}
    for f in functions:
        block = f['address'] >> 16
        key = '0x%02X0000' % block
        if key not in regions:
            regions[key] = {'start': f['address'], 'end': f['end'], 'count': 0}
        regions[key]['end'] = max(regions[key]['end'], f['end'])
        regions[key]['count'] += 1
    return regions


def build_call_graph(calls, prologues):
    """Map call sites to source/target functions."""
    prologue_addrs = set(p['address'] for p in prologues)
    graph = {}  # target_addr -> list of caller_addrs

    for c in calls:
        target = c['target']
        if target in prologue_addrs:
            if target not in graph:
                graph[target] = []
            graph[target].append(c['caller'])

    return graph


def main():
    if len(sys.argv) < 2:
        print("Usage: python acs_function_discovery.py <firmware.bin> [--yaml out.yaml] [--json out.json]")
        sys.exit(1)

    firmware_path = sys.argv[1]
    yaml_path = None
    json_path = None

    i = 2
    while i < len(sys.argv):
        if sys.argv[i] == '--yaml' and i + 1 < len(sys.argv):
            yaml_path = sys.argv[i + 1]
            i += 2
        elif sys.argv[i] == '--json' and i + 1 < len(sys.argv):
            json_path = sys.argv[i + 1]
            i += 2
        else:
            i += 1

    with open(firmware_path, 'rb') as f:
        data = f.read()

    print("ACS Function Candidate Discovery")
    print("=" * 60)
    print("Firmware: %s (%d bytes / %s)" % (firmware_path, len(data),
          '%.1f MB' % (len(data) / 1048576)))
    print()
    print("NOTE: All results are CANDIDATES from byte-pattern heuristics.")
    print("      Confirm in Ghidra before treating any entry as a real function.")
    print()

    # Step 1: Find prologue-like patterns
    print("[1/5] Scanning for prologue-like byte patterns (0x1821 + SCI8 F=1)...")
    prologues = scan_prologues(data)
    print("  Found: %d prologue candidates" % len(prologues))

    # Step 2: Find epilogue-like patterns
    print("[2/5] Scanning for epilogue-like byte patterns (0x0004)...")
    epilogues = scan_epilogues(data)
    print("  Found: %d epilogue candidates" % len(epilogues))

    # Step 3: Estimate candidate boundaries
    print("[3/5] Estimating candidate boundaries (heuristic, not validated)...")
    functions = estimate_function_sizes(prologues, epilogues, len(data))

    # Step 4: Find call-site-like patterns
    print("[4/5] Scanning for call-site-like byte patterns (e_bl with LK=1)...")
    calls = scan_call_sites(data)
    print("  Found: %d call-site candidates" % len(calls))

    call_graph = build_call_graph(calls, prologues)

    # Step 5: Assign confidence tiers
    print("[5/5] Assigning confidence tiers...")

    # Known CONFIRMED vector targets (hardware-defined, from RCHW/vector table)
    confirmed_vectors = set()
    for v_off in range(0x10, 0x120, 0x10):
        if v_off + 3 < len(data):
            val = struct.unpack_from('>I', data, v_off)[0]
            opcode = (val >> 26) & 0x3F
            if opcode == 0x1E:  # e_b
                bd = val & 0x03FFFFFE
                if bd & 0x02000000:
                    bd -= 0x04000000
                target = v_off + bd
                if 0 <= target < len(data):
                    confirmed_vectors.add(target & 0xFFFFFFFF)

    prologue_addrs = set(p['address'] for p in prologues)
    called_addrs = set(call_graph.keys())

    tier_confirmed = []  # vector table targets
    tier_likely = []     # prologue + called by e_bl
    tier_possible = []   # prologue only, not called
    tier_unknown = []    # branch targets with no prologue

    for f in functions:
        addr = f['address']
        if addr in confirmed_vectors:
            f['confidence'] = 'CONFIRMED'
            f['evidence'] = 'exception vector table branch target'
            tier_confirmed.append(f)
        elif addr in called_addrs:
            f['confidence'] = 'LIKELY'
            f['evidence'] = 'prologue pattern + called by %d e_bl site(s)' % len(call_graph[addr])
            tier_likely.append(f)
        else:
            f['confidence'] = 'POSSIBLE'
            f['evidence'] = 'prologue byte pattern only (no call-site corroboration)'
            tier_possible.append(f)

    # Branch targets that don't have a prologue pattern
    for c in calls:
        target = c['target']
        if target not in prologue_addrs and 0 < target < len(data):
            tier_unknown.append({
                'address': target,
                'address_hex': '0x%06X' % target,
                'confidence': 'UNKNOWN',
                'evidence': 'e_bl target with no prologue pattern (could be mid-function or tail call)',
            })

    # Deduplicate unknown targets
    seen_unknown = set()
    deduped_unknown = []
    for u in tier_unknown:
        if u['address'] not in seen_unknown:
            seen_unknown.add(u['address'])
            deduped_unknown.append(u)
    tier_unknown = deduped_unknown

    # Statistics
    print()
    print("=" * 60)
    print("CANDIDATE RESULTS (not confirmed functions)")
    print("=" * 60)
    print()
    print("Confidence tier breakdown:")
    print("  CONFIRMED (vector targets):        %5d" % len(tier_confirmed))
    print("  LIKELY (prologue + called by BL):   %5d" % len(tier_likely))
    print("  POSSIBLE (prologue pattern only):   %5d" % len(tier_possible))
    print("  UNKNOWN (BL target, no prologue):   %5d" % len(tier_unknown))
    print("  -------")
    print("  Total prologue candidates:          %5d" % len(functions))
    print("  Total branch targets w/o prologue:  %5d" % len(tier_unknown))
    print()
    print("Supporting pattern counts:")
    print("  Prologue-like patterns (0x1821):  %d" % len(prologues))
    print("  Epilogue-like patterns (0x0004):  %d" % len(epilogues))
    print("  Call-site-like patterns (e_bl):   %d" % len(calls))
    print()

    # Frame size distribution
    frame_sizes = {}
    for f in functions:
        fs = f['frame_size']
        frame_sizes[fs] = frame_sizes.get(fs, 0) + 1
    print("Frame size distribution (of prologue candidates):")
    for fs in sorted(frame_sizes.keys())[:15]:
        print("  %4d bytes: %d candidates" % (fs, frame_sizes[fs]))
    if len(frame_sizes) > 15:
        print("  ... and %d more sizes" % (len(frame_sizes) - 15))

    print()
    print("Estimated size statistics (heuristic, boundaries not validated):")
    sizes = [f['size'] for f in functions]
    print("  Smallest: %d bytes" % min(sizes))
    print("  Largest:  %d bytes" % max(sizes))
    print("  Median:   %d bytes" % sorted(sizes)[len(sizes)//2])
    print("  Average:  %d bytes" % (sum(sizes) // len(sizes)))

    # Region distribution
    regions = classify_regions(functions)
    print()
    print("Code region distribution (candidate density by 64K block):")
    total_code = 0
    for key in sorted(regions.keys()):
        r = regions[key]
        span = r['end'] - r['start']
        total_code += span
        print("  %s: %4d candidates, span=%6d bytes" % (key, r['count'], span))
    print("  Total candidate code span: %d bytes (%.1f KB)" % (total_code, total_code / 1024))

    # Most-referenced candidates
    print()
    print("Most-referenced candidates (top 20 by BL call-site count):")
    sorted_targets = sorted(call_graph.items(), key=lambda x: -len(x[1]))[:20]
    for target, callers in sorted_targets:
        conf = 'CONFIRMED' if target in confirmed_vectors else 'LIKELY'
        print("  0x%06X: %d call sites [%s]" % (target, len(callers), conf))

    print()
    print("HOW TO VERIFY in Ghidra:")
    print("  1. Import firmware with PowerPC:BE:32:e200, run Auto Analyze")
    print("  2. Compare Ghidra's function list with these candidates")
    print("  3. Candidates Ghidra also finds = higher confidence")
    print("  4. Candidates Ghidra misses = check if real or false positive")
    print("  5. Functions Ghidra finds that we missed = different prologue pattern")

    # Output files
    result = {
        'disclaimer': 'All entries are CANDIDATES from byte-pattern heuristics. Validate in Ghidra.',
        'firmware_size': len(data),
        'candidate_counts': {
            'prologue_candidates': len(functions),
            'epilogue_candidates': len(epilogues),
            'call_site_candidates': len(calls),
            'branch_targets_no_prologue': len(tier_unknown),
        },
        'confidence_tiers': {
            'CONFIRMED': len(tier_confirmed),
            'LIKELY': len(tier_likely),
            'POSSIBLE': len(tier_possible),
            'UNKNOWN': len(tier_unknown),
        },
        'code_regions': {k: {'count': v['count'], 'start': '0x%06X' % v['start'],
                             'end': '0x%06X' % v['end']}
                         for k, v in regions.items()},
        'candidates': [{'address': '0x%06X' % f['address'],
                        'estimated_size': f.get('size', 0),
                        'frame_size': f.get('frame_size', 0),
                        'confidence': f.get('confidence', 'POSSIBLE'),
                        'evidence': f.get('evidence', ''),
                        'call_site_count': len(call_graph.get(f['address'], []))}
                       for f in functions],
        'branch_targets_no_prologue': [{'address': '0x%06X' % u['address'],
                                         'confidence': 'UNKNOWN',
                                         'evidence': u['evidence']}
                                        for u in tier_unknown[:100]],
        'top_referenced': [{'address': '0x%06X' % t, 'call_site_count': len(c),
                            'confidence': 'CONFIRMED' if t in confirmed_vectors else 'LIKELY'}
                           for t, c in sorted_targets],
    }

    if json_path:
        with open(json_path, 'w') as f:
            json.dump(result, f, indent=2)
        print("\nJSON output: %s" % json_path)

    if yaml_path:
        with open(yaml_path, 'w') as f:
            f.write("# ACS Function Candidate Discovery Results\n")
            f.write("# WARNING: All entries are CANDIDATES. Validate in Ghidra.\n")
            f.write("disclaimer: All entries are candidates from byte-pattern heuristics\n")
            f.write("firmware_size: %d\n" % len(data))
            f.write("prologue_candidates: %d\n" % len(functions))
            f.write("epilogue_candidates: %d\n" % len(epilogues))
            f.write("call_site_candidates: %d\n" % len(calls))
            f.write("confidence_tiers:\n")
            f.write("  CONFIRMED: %d\n" % len(tier_confirmed))
            f.write("  LIKELY: %d\n" % len(tier_likely))
            f.write("  POSSIBLE: %d\n" % len(tier_possible))
            f.write("  UNKNOWN: %d\n" % len(tier_unknown))
            f.write("code_regions:\n")
            for k in sorted(regions.keys()):
                v = regions[k]
                f.write("  %s:\n    count: %d\n    start: 0x%06X\n    end: 0x%06X\n" % (
                    k, v['count'], v['start'], v['end']))
            f.write("top_20_referenced:\n")
            for t, c in sorted_targets:
                conf = 'CONFIRMED' if t in confirmed_vectors else 'LIKELY'
                f.write("  - address: 0x%06X\n    call_site_count: %d\n    confidence: %s\n" % (
                    t, len(c), conf))
        print("YAML output: %s" % yaml_path)


if __name__ == '__main__':
    main()
