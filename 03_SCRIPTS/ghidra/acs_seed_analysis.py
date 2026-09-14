# ACS Ghidra Analysis Seed Script
# Runs as preScript AFTER acs_ghidra_import.py
#
# Seeds Ghidra's auto-analysis by disassembling at every ACS CONFIRMED and LIKELY
# candidate address. This gives Ghidra enough entry points to discover the full
# function set through its own control-flow analysis.
#
# Usage: analyzeHeadless ... -preScript acs_ghidra_import.py -preScript acs_seed_analysis.py <candidates_json>

import json
from ghidra.app.cmd.disassemble import DisassembleCommand
from ghidra.app.cmd.function import CreateFunctionCmd

def run():
    program = getCurrentProgram()
    space = program.getAddressFactory().getDefaultAddressSpace()

    def addr(offset):
        return space.getAddress(offset)

    args = getScriptArgs()
    if len(args) < 1:
        print("[ACS SEED] No candidates JSON provided. Seeding only from CONFIRMED vectors.")
        return

    candidates_path = args[0]
    with open(candidates_path, "r") as f:
        data = json.loads(f.read())

    candidates = data.get("candidates", [])

    # Only seed CONFIRMED and LIKELY candidates - these have the strongest evidence
    # POSSIBLE candidates are single-heuristic and many may be false positives
    seed_tiers = {"CONFIRMED", "LIKELY"}
    seeds = [c for c in candidates if c.get("confidence") in seed_tiers]

    print("[ACS SEED] Seeding %d entry points from %d total candidates (CONFIRMED + LIKELY only)" % (len(seeds), len(candidates)))

    seeded = 0
    for c in seeds:
        try:
            offset = int(c["address"], 16)
            a = addr(offset)
            cmd = DisassembleCommand(a, None, True)
            cmd.applyTo(program)
            seeded += 1
        except:
            pass

    print("[ACS SEED] Disassembled at %d seed points. Ghidra auto-analysis will follow control flow from here." % seeded)

run()
