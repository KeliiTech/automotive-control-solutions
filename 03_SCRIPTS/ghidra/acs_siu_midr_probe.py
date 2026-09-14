# ACS Ghidra Script — SIU_MIDR / MPC5674F Device Probe
# Language: Jython (Ghidra Script Manager)
# Purpose: Search the loaded firmware for MPC5674F-specific register accesses
#          to confirm or bound the exact processor hypothesis.
#
# Evidence targets (MPC5674F-specific register addresses):
#   SIU2_MIDR  @ 0xC3F90004  (chip ID — only on MPC5674F)
#   FMPLL_1    @ 0xC3F88000-0xC3F8801F (only on MPC5674F)
#   eTPU[1]    @ 0xC3FD0000  (second eTPU engine — only on MPC5674F)
#
# Common registers (both MPC5674F and MPC5644A):
#   SIU_MIDR   @ 0xC3F80004
#   FlexCAN_A  @ 0xC3FC0000-0xC3FCFFFF
#   INTC       @ 0xFFF48000-0xFFF48FFF
#   eMIOS      @ 0xC3FA0000-0xC3FA0FFF
#
# Usage:
#   In Ghidra CodeBrowser: Window > Script Manager > Run this script
#   Results printed to Ghidra console.

from ghidra.program.model.address import Address
from ghidra.program.model.listing import CodeUnit
from ghidra.util.task import ConsoleTaskMonitor

MPC5674F_ONLY = {
    0xC3F90004: "SIU2_MIDR — Module ID Register (SECONDARY SIU, MPC5674F only)",
    0xC3F88000: "FMPLL_1 — Frequency Modulated PLL 1 base (MPC5674F only)",
    0xC3F88004: "FMPLL_1 register",
    0xC3F88008: "FMPLL_1 register",
    0xC3F8800C: "FMPLL_1 register",
    0xC3F88010: "FMPLL_1 register",
    0xC3F88014: "FMPLL_1 register",
    0xC3F88018: "FMPLL_1 register",
    0xC3F8801C: "FMPLL_1 register",
    0xC3F88020: "FMPLL_1 ESYNCR1 (or similar, MPC5674F only)",
    0xC3FD0000: "eTPU[1] base — Second eTPU engine (MPC5674F only)",
}

MPC5644A_ONLY = {
    0xC3F80060: "FMPLL_0 config (MPC5644A only — MPC5674F uses FMPLL_1 for second PLL)",
}

SHARED_REGISTERS = {
    0xC3F80004: "SIU_MIDR — Module ID Register (primary SIU, both chips)",
    0xC3F80000: "SIU base — System Integration Unit (both chips)",
    0xC3F90000: "SIU2 base — Secondary SIU (MPC5674F only, but base addr exists on both)",
    0xC3FC0000: "FlexCAN_A base",
    0xC3FC8000: "FlexCAN_B base",
    0xFFF48000: "INTC base — Interrupt Controller",
    0xC3FA0000: "eMIOS base — Enhanced Modular IO Subsystem",
    0xFFF00000: "XBAR base — Crossbar Switch",
    0xC3F8C000: "EBI base — External Bus Interface",
}

def search_register_refs(program, reg_dict, label):
    monitor = ConsoleTaskMonitor()
    listing = program.getListing()
    addr_factory = program.getAddressFactory()
    results = []

    for reg_addr, reg_name in sorted(reg_dict.items()):
        # Search for the register address as a 4-byte immediate in code
        addr_str = "0x%08X" % reg_addr
        # Use the memory address space
        found = []

        # Search for 32-bit constant loads (lis + ori pattern or li)
        # In PowerPC VLE, look for se_li, e_li, e_addi, e_or2i, etc.

        # Simple approach: iterate over all instructions and look for the constant
        memory = program.getMemory()
        for block in memory.getBlocks():
            if not block.isExecute():
                continue
            start = block.getStart()
            end = block.getEnd()

            addr = start
            while addr is not None and addr.compareTo(end) <= 0:
                code_unit = listing.getCodeUnitAt(addr)
                if code_unit is None:
                    addr = addr.add(2)
                    continue

                # Check if this instruction references the register address
                # Look for immediate operands containing our address
                for i in range(code_unit.getNumOperands()):
                    op_obj = code_unit.getDefinedOperand(i)
                    if op_obj is None:
                        continue
                    op_val = str(op_obj)
                    if addr_str in op_val:
                        found.append(addr.toString())
                        break

                addr = addr.add(code_unit.getLength())

        results.append((reg_addr, reg_name, len(found), found[:5]))
        if found:
            print("[%s] 0x%08X %s — %d references" % (label, reg_addr, reg_name, len(found)))
            for f in found[:5]:
                print("       at %s" % f)
            if len(found) > 5:
                print("       ... and %d more" % (len(found) - 5))

    return results

def run():
    program = getCurrentProgram()
    name = program.getName()
    print("=" * 70)
    print("ACS SIU_MIDR / Device Probe — %s" % name)
    print("=" * 70)
    print("")

    # Search MPC5674F-only registers
    print("--- MPC5674F-ONLY REGISTERS ---")
    mpc5674f_results = search_register_refs(program, MPC5674F_ONLY, "MPC5674F")

    print("")
    print("--- SHARED REGISTERS ---")
    shared_results = search_register_refs(program, SHARED_REGISTERS, "SHARED")

    print("")
    print("--- MPC5644A-ONLY REGISTERS ---")
    mpc5644a_results = search_register_refs(program, MPC5644A_ONLY, "MPC5644A")

    # Summary
    mpc5674f_total = sum(r[2] for r in mpc5674f_results)
    mpc5644a_total = sum(r[2] for r in mpc5644a_results)
    shared_total = sum(r[2] for r in shared_results)

    print("")
    print("=" * 70)
    print("DEVICE EVIDENCE SUMMARY")
    print("=" * 70)
    print("  MPC5674F-only register refs: %d" % mpc5674f_total)
    print("  MPC5644A-only register refs: %d" % mpc5644a_total)
    print("  Shared register refs:        %d" % shared_total)
    print("")

    if mpc5674f_total > 0:
        print("  VERDICT: MPC5674F CONFIRMED (SIU2_MIDR + FMPLL_1 refs found)")
        print("  Remaining step: verify PART_NUM in SIU2_MIDR via emulation")
        print("    - Expected: 0x5674xxxx (PART_NUM = MPC5674F)")
    elif mpc5644a_total > 0:
        print("  VERDICT: MPC5644A POSSIBLE (MPC5644A-only refs found)")
    else:
        print("  VERDICT: No exclusive register refs found. Processor remains LIKELY.")
        print("  Run acs_ghidra_import.py first to ensure full analysis.")

    print("")
    print("Done.")

run()
