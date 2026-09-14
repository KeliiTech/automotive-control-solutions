"""
ACS Function Explanation Generator — turns Ghidra-validated functions into
beginner-friendly reverse-engineering lessons.

Reads the JSON export from acs_export_functions.py (Ghidra) and produces
a Markdown teaching document that explains what each function does,
how to read the disassembly, and what patterns to look for.

Usage:
    python acs_explain_functions.py <function_export.json> [--output report.md]

Input:  JSON from acs_export_functions.py
Output: Markdown report in 06_REPORTS/
"""

import json
import sys
import os
import argparse

ACS_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# PowerPC VLE instruction reference for explanations
VLE_PATTERNS = {
    "e_stwu": {
        "meaning": "Store Word with Update — pushes the stack pointer down to make room for local variables",
        "beginner": "This is like a function opening a filing cabinet drawer. The negative number tells you how much space it needs.",
        "pattern": "function_prologue",
    },
    "e_stw": {
        "meaning": "Store Word — saves a register value to memory (often to the stack)",
        "beginner": "Saving a value for later. When you see r0 being stored, it's usually saving the return address.",
    },
    "e_lwz": {
        "meaning": "Load Word and Zero — reads a 32-bit value from memory into a register",
        "beginner": "Reading a value from memory. Could be loading a variable, a configuration value, or a peripheral register.",
    },
    "e_bl": {
        "meaning": "Branch and Link — calls another function (saves return address in LR)",
        "beginner": "This is a function call. The address it jumps to is another function. 'Link' means it remembers where to come back.",
    },
    "se_blr": {
        "meaning": "Branch to Link Register — returns from a function",
        "beginner": "This is 'return' — the function is done and jumps back to whoever called it.",
    },
    "se_rfi": {
        "meaning": "Return From Interrupt — returns from an exception/interrupt handler",
        "beginner": "Like 'return' but for interrupt handlers. Restores the processor state to what it was before the interrupt.",
    },
    "mfspr": {
        "meaning": "Move From Special Purpose Register — reads a processor control register",
        "beginner": "Reading a special processor register. Common ones: LR (return address), CTR (counter), SRR0/SRR1 (interrupt state).",
    },
    "mtspr": {
        "meaning": "Move To Special Purpose Register — writes to a processor control register",
        "beginner": "Writing to a special processor register. Often used to set up interrupt handling or configure the processor.",
    },
    "e_b": {
        "meaning": "Branch — unconditional jump to another address",
        "beginner": "A 'goto' — execution jumps to the target address. No conditions, no coming back.",
    },
    "e_bc": {
        "meaning": "Branch Conditional — jump only if a condition is true",
        "beginner": "An 'if' statement in assembly. Checks a condition flag and jumps only if it matches.",
    },
    "e_li": {
        "meaning": "Load Immediate — put a constant number directly into a register",
        "beginner": "Setting a register to a specific number. Like writing 'x = 42' in code.",
    },
    "e_lis": {
        "meaning": "Load Immediate Shifted — load a constant into the upper 16 bits of a register",
        "beginner": "Loading the 'top half' of a 32-bit address or value. Usually followed by e_ori to fill in the bottom half.",
    },
    "e_cmp": {
        "meaning": "Compare — compare two values and set condition flags",
        "beginner": "Checks if two values are equal, greater, or less. The result is used by the next branch instruction.",
    },
    "e_cmpi": {
        "meaning": "Compare Immediate — compare a register against a constant",
        "beginner": "Like 'if (x == 5)' — compares a register to a fixed number.",
    },
    "e_addi": {
        "meaning": "Add Immediate — add a constant to a register",
        "beginner": "Simple addition: register = register + constant.",
    },
    "wrteei": {
        "meaning": "Write External Enable Immediate — enable or disable interrupts",
        "beginner": "Turns interrupts on (1) or off (0). Critical for protecting shared data.",
    },
}

# Known peripheral address ranges for annotation
PERIPHERAL_RANGES = {
    (0xC3F80000, 0xC3F8FFFF): "FMPLL (clock/PLL configuration)",
    (0xC3F90000, 0xC3F9FFFF): "SIU (System Integration Unit — GPIO, pads, resets)",
    (0xC3FA0000, 0xC3FAFFFF): "eMIOS_0 (timer/PWM channels)",
    (0xC3FB0000, 0xC3FBFFFF): "eMIOS_1 / WKPU (timer/wakeup)",
    (0xC3FC0000, 0xC3FCFFFF): "SWT / STM / PIT (watchdog, system timer, periodic interrupt timer)",
    (0xC3FD0000, 0xC3FDFFFF): "eTPU (enhanced Timing Processing Unit — engine timing)",
    (0xFFF00000, 0xFFF0FFFF): "INTC / DMA (interrupt controller, DMA engine)",
    (0xFFF40000, 0xFFF4FFFF): "EBI (External Bus Interface)",
    (0xFFFC0000, 0xFFFCFFFF): "FlexCAN (CAN bus controllers)",
    (0xFFE40000, 0xFFE4FFFF): "DSPI (SPI communication)",
    (0xFFE60000, 0xFFE6FFFF): "eSCI (serial communication)",
}


def identify_peripheral(address_str):
    """Check if an address references a known peripheral."""
    try:
        addr = int(address_str, 16) if isinstance(address_str, str) else address_str
    except (ValueError, TypeError):
        return None
    for (lo, hi), name in PERIPHERAL_RANGES.items():
        if lo <= addr <= hi:
            return name
    return None


def classify_function(func_data):
    """Classify a function by its behavior patterns."""
    categories = []
    disasm = func_data.get("disassembly", [])
    callees = func_data.get("callees", [])
    callers = func_data.get("callers", [])
    name = func_data.get("name", "")
    size = func_data.get("size", 0)

    mnemonics = [line.get("mnemonic", "") for line in disasm]

    if "se_rfi" in mnemonics:
        categories.append("exception_handler")
    if func_data.get("is_thunk"):
        categories.append("thunk")
    if size <= 16:
        categories.append("tiny_wrapper")
    if len(callers) > 20:
        categories.append("utility_function")
    if any("wrteei" in m for m in mnemonics):
        categories.append("interrupt_management")

    # Check for peripheral access
    periph_accesses = set()
    for line in disasm:
        ops = line.get("operands", "")
        # Look for hex constants that could be peripheral addresses
        for token in ops.replace(",", " ").replace("(", " ").replace(")", " ").split():
            if token.startswith("0x"):
                p = identify_peripheral(token)
                if p:
                    periph_accesses.add(p)
    if periph_accesses:
        categories.append("hardware_access")
        func_data["_peripheral_accesses"] = list(periph_accesses)

    if not categories:
        categories.append("general")

    return categories


def explain_instruction(line):
    """Generate a beginner explanation for a single instruction."""
    mnemonic = line.get("mnemonic", "")
    operands = line.get("operands", "")

    # Check known patterns
    for pattern_key, info in VLE_PATTERNS.items():
        if mnemonic.lower().startswith(pattern_key.lower().replace("_", ".")):
            return info.get("beginner", info["meaning"])

    return None


def generate_function_explanation(func_data, categories):
    """Generate a complete beginner explanation for one function."""
    lines = []
    addr = func_data["address"]
    name = func_data["name"]
    size = func_data["size"]
    callers = func_data.get("callers", [])
    callees = func_data.get("callees", [])
    disasm = func_data.get("disassembly", [])
    decompiled = func_data.get("decompiled_c", "")

    lines.append("### Function: `%s` at %s" % (name, addr))
    lines.append("")

    # Quick facts
    lines.append("**Quick Facts:**")
    lines.append("- Size: %d bytes (%d instructions)" % (size, func_data.get("instruction_count", len(disasm))))
    lines.append("- Called by: %d other functions" % len(callers))
    lines.append("- Calls: %d other functions" % len(callees))
    lines.append("- Stack frame: %d bytes" % func_data.get("stack_frame_size", 0))
    lines.append("- Type: %s" % ", ".join(categories))
    lines.append("")

    # What does it do? (high-level)
    if "exception_handler" in categories:
        lines.append("**What is this?**")
        lines.append("This is an exception handler -- code the processor jumps to automatically")
        lines.append("when something unexpected happens (like a math error, invalid memory access,")
        lines.append("or external interrupt). The processor saves its state, runs this code, then")
        lines.append("returns to what it was doing before.")
        lines.append("")
    elif "utility_function" in categories:
        lines.append("**What is this?**")
        lines.append("This function is called by %d other functions, making it a utility or" % len(callers))
        lines.append("library function. It likely performs a common operation that many parts")
        lines.append("of the firmware need (like reading a sensor, updating a timer, or")
        lines.append("converting a value).")
        lines.append("")
    elif "tiny_wrapper" in categories:
        lines.append("**What is this?**")
        lines.append("This is a very small function (%d bytes). It's probably a wrapper that" % size)
        lines.append("calls another function with specific parameters, or a simple accessor")
        lines.append("that reads/writes a single value.")
        lines.append("")

    # Peripheral access
    if "hardware_access" in categories:
        periphs = func_data.get("_peripheral_accesses", [])
        lines.append("**Hardware Access:**")
        lines.append("This function touches these hardware peripherals:")
        for p in periphs:
            lines.append("- %s" % p)
        lines.append("")

    # Decompiled C (if available)
    if decompiled:
        lines.append("**Decompiled C (Ghidra's best guess):**")
        lines.append("```c")
        # Truncate very long decompilations
        c_lines = decompiled.strip().split("\n")
        if len(c_lines) > 40:
            lines.extend(c_lines[:35])
            lines.append("// ... (%d more lines)" % (len(c_lines) - 35))
        else:
            lines.extend(c_lines)
        lines.append("```")
        lines.append("")

    # Annotated disassembly (first 30 instructions)
    lines.append("**Annotated Disassembly** (first %d instructions):" % min(30, len(disasm)))
    lines.append("")
    lines.append("```")
    lines.append("%-10s %-14s %-10s %-30s %s" % ("Offset", "Bytes", "Instr", "Operands", "Explanation"))
    lines.append("-" * 90)

    for i, inst in enumerate(disasm[:30]):
        offset = inst.get("offset", "")
        bytez = inst.get("bytes", "")
        mnemonic = inst.get("mnemonic", "")
        operands_raw = inst.get("operands", "")
        # Clean operands: remove duplicate mnemonic if Ghidra includes it
        operands = operands_raw
        if operands.startswith(mnemonic):
            operands = operands[len(mnemonic):].strip()

        explanation = explain_instruction(inst) or ""
        if inst.get("comment"):
            explanation = inst["comment"]

        lines.append("%-10s %-14s %-10s %-30s %s" % (
            offset, bytez[:14], mnemonic, operands[:30], explanation[:40]
        ))

    if len(disasm) > 30:
        lines.append("... (%d more instructions)" % (len(disasm) - 30))
    lines.append("```")
    lines.append("")

    # Call graph
    if callees:
        lines.append("**Functions this calls:**")
        for c in callees[:15]:
            lines.append("- `%s` at %s (called from %s)" % (c["name"], c["to"], c["from"]))
        if len(callees) > 15:
            lines.append("- ... and %d more" % (len(callees) - 15))
        lines.append("")

    if callers and len(callers) <= 10:
        lines.append("**Called by:**")
        for c in callers:
            lines.append("- `%s` from %s" % (c["caller"], c["from"]))
        lines.append("")
    elif callers:
        lines.append("**Called by:** %d functions (utility/library function)" % len(callers))
        lines.append("")

    # How to explore further
    lines.append("**How to explore this in Ghidra:**")
    lines.append("1. Press `G` and type `%s` to jump to this function" % addr)
    lines.append("2. Right-click the function name > Edit Function to see/rename parameters")
    lines.append("3. Double-click any called function to follow the call chain")
    lines.append("4. Press `Tab` to toggle between disassembly and decompiled C view")
    lines.append("5. Right-click any address > References > Show References To to see who calls it")
    lines.append("")
    lines.append("---")
    lines.append("")

    return "\n".join(lines)


def generate_report(export_data, output_path):
    """Generate the full teaching report."""
    functions = export_data.get("functions", [])
    firmware_name = export_data.get("firmware", "unknown")

    report = []
    report.append("# ACS Firmware Reverse-Engineering Guide")
    report.append("")
    report.append("**Auto-generated from Ghidra-validated function analysis**")
    report.append("**Firmware:** %s" % firmware_name)
    report.append("**Functions explained:** %d" % len(functions))
    report.append("")
    report.append("> Every function in this guide has been validated by Ghidra's disassembler.")
    report.append("> The decompiled C and disassembly are Ghidra's output, not guesses.")
    report.append("> Peripheral register identifications assume MPC5674F (LIKELY-STRONG, not CONFIRMED).")
    report.append("")

    report.append("## How to Read This Guide")
    report.append("")
    report.append("Each function entry includes:")
    report.append("- **Quick Facts** — size, call count, stack usage")
    report.append("- **What is this?** — plain-English explanation of the function's role")
    report.append("- **Decompiled C** — Ghidra's attempt to reconstruct C source code")
    report.append("- **Annotated Disassembly** — the actual machine instructions with explanations")
    report.append("- **Call Graph** — what functions it calls and who calls it")
    report.append("- **How to explore** — step-by-step Ghidra navigation tips")
    report.append("")

    report.append("## Key PowerPC VLE Instructions")
    report.append("")
    report.append("| Instruction | What It Does | Beginner Analogy |")
    report.append("|-------------|-------------|------------------|")
    for key in ["e_stwu", "e_bl", "se_blr", "e_lwz", "e_stw", "e_li", "e_bc", "se_rfi", "wrteei"]:
        if key in VLE_PATTERNS:
            info = VLE_PATTERNS[key]
            report.append("| `%s` | %s | %s |" % (key, info["meaning"][:60], info["beginner"][:60]))
    report.append("")

    # Group functions by category
    categorized = {}
    for func in functions:
        cats = classify_function(func)
        primary = cats[0]
        if primary not in categorized:
            categorized[primary] = []
        categorized[primary].append((func, cats))

    category_order = [
        ("exception_handler", "Exception Handlers", "These run when the processor encounters an error or interrupt."),
        ("hardware_access", "Hardware Access Functions", "These read from or write to peripheral registers."),
        ("utility_function", "Utility / Library Functions", "Called by many other functions — common operations."),
        ("interrupt_management", "Interrupt Management", "Functions that enable, disable, or configure interrupts."),
        ("tiny_wrapper", "Tiny Wrappers", "Very small functions, often just forwarding a call."),
        ("thunk", "Thunks", "Compiler-generated trampolines."),
        ("general", "Other Functions", "Functions that don't fit a specific category."),
    ]

    for cat_key, cat_title, cat_desc in category_order:
        if cat_key not in categorized:
            continue
        funcs_in_cat = categorized[cat_key]

        report.append("## %s" % cat_title)
        report.append("")
        report.append(cat_desc)
        report.append("")

        for func, cats in funcs_in_cat:
            report.append(generate_function_explanation(func, cats))

    # Footer
    report.append("## What's Next?")
    report.append("")
    report.append("1. **Open Ghidra** and follow along with the disassembly")
    report.append("2. **Start with exception handlers** — they have a known structure")
    report.append("3. **Follow call chains** — double-click function calls to trace execution")
    report.append("4. **Look for peripheral access** — addresses starting with 0xC3F or 0xFFF are hardware registers")
    report.append("5. **Rename functions** as you understand them — Ghidra saves your annotations")
    report.append("6. **Don't guess** — if you're not sure what a function does, mark it UNKNOWN and move on")
    report.append("")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(report))

    print("[ACS] Report written to %s (%d functions, %d lines)" % (output_path, len(functions), len(report)))


def main():
    parser = argparse.ArgumentParser(description="ACS Function Explanation Generator")
    parser.add_argument("export_json", help="Path to function export JSON from Ghidra")
    parser.add_argument("--output", "-o", help="Output Markdown path",
                        default=os.path.join(ACS_ROOT, "06_REPORTS", "ACS_GHIDRA_FUNCTION_GUIDE.md"))
    args = parser.parse_args()

    if not os.path.exists(args.export_json):
        print("[ERROR] File not found: %s" % args.export_json)
        sys.exit(1)

    with open(args.export_json, "r") as f:
        export_data = json.load(f)

    print("[ACS] Loaded %d functions from %s" % (len(export_data.get("functions", [])), args.export_json))
    generate_report(export_data, args.output)


if __name__ == "__main__":
    main()
