#!/usr/bin/env python
"""
ACS Auto-Comment Framework - Annotate disassembly with plain-English HYPOTHESES
Purpose: Generate commented disassembly for firmware reverse-engineering education
Usage:   python acs_auto_comment.py <firmware.bin> <start_hex> [count] [--output file.md]

IMPORTANT: All annotations are HYPOTHESES unless explicitly marked CONFIRMED.
  - Instruction decoding is from our partial VLE decoder, NOT a validated disassembler
  - Peripheral register identifications assume MPC5674F (LIKELY, not CONFIRMED)
  - Structural labels (function entry, return, etc.) are pattern-based guesses
  - Verify all annotations in Ghidra before relying on them

Comment types (all hypothetical unless stated otherwise):
  - Instruction-level: what each instruction PROBABLY does
  - Structural: POSSIBLE function entry/exit based on byte patterns
  - Hardware: POSSIBLE peripheral access based on address range (assumes MPC5674F)

Safety: Read-only analysis. Does not modify firmware. Does not claim tuning purposes.
"""

import sys
import struct
from acs_vle_disassembler import VLEDecoder

# MPC5674F peripheral base addresses (from datasheet)
PERIPHERAL_MAP = {
    0xC3F00000: ('FMPLL', 'Frequency-Modulated Phase-Locked Loop (clock control)'),
    0xC3F80000: ('EBI', 'External Bus Interface'),
    0xC3F88000: ('FLASH', 'Flash Memory Controller (C90FL/C90LC)'),
    0xC3F90000: ('SIU', 'System Integration Unit (pins, reset, device ID)'),
    0xC3F94000: ('WKUP', 'Wakeup Unit'),
    0xC3FA0000: ('EMIOS_0', 'Enhanced Modular IO Subsystem 0 (timers/PWM)'),
    0xC3FA4000: ('EMIOS_1', 'Enhanced Modular IO Subsystem 1'),
    0xFFF00000: ('XBAR', 'Crossbar Switch (bus arbitration)'),
    0xFFF04000: ('MPU', 'Memory Protection Unit'),
    0xFFF08000: ('SEMA4', 'Semaphore Unit (inter-core sync)'),
    0xFFF0C000: ('SWT', 'Software Watchdog Timer'),
    0xFFF10000: ('STM', 'System Timer Module'),
    0xFFF38000: ('PIT', 'Periodic Interrupt Timer'),
    0xFFF3C000: ('PIT_RTI', 'PIT Real-Time Interrupt'),
    0xFFF40000: ('ECSM', 'Error Correction Status Module'),
    0xFFF44000: ('ADC_0', 'Analog-to-Digital Converter 0'),
    0xFFF48000: ('ADC_1', 'Analog-to-Digital Converter 1'),
    0xFFF4C000: ('DSPI_0', 'Deserial SPI 0'),
    0xFFF4C000: ('DSPI_1', 'Deserial SPI 1'),
    0xFFF50000: ('DSPI_2', 'Deserial SPI 2'),
    0xFFF7C000: ('FlexCAN_A', 'CAN Controller A'),
    0xFFF80000: ('FlexCAN_B', 'CAN Controller B'),
    0xFFF84000: ('FlexCAN_C', 'CAN Controller C'),
    0xFFF90000: ('DMA', 'Direct Memory Access Controller (eDMA)'),
    0xFFF94000: ('INTC', 'Interrupt Controller'),
    0xFFFC0000: ('eSCI_A', 'Enhanced Serial Communication Interface A (UART)'),
    0xFFFC4000: ('eSCI_B', 'eSCI B (UART)'),
}

# SIU register offsets (within SIU base 0xC3F90000)
SIU_REGISTERS = {
    0x0000: 'MIDR (Module ID Register - identifies exact chip)',
    0x0004: 'RSR (Reset Status Register)',
    0x0008: 'SRCR (System Reset Control)',
    0x000C: 'EISR (External Interrupt Status)',
    0x0010: 'DIRER (DMA/IRQ Enable)',
    0x0014: 'DIRSR (DMA/IRQ Select)',
    0x0018: 'OSR (Overrun Status)',
    0x001C: 'ORER (Overrun Request Enable)',
    0x0040: 'PCR[0] (Pad Configuration - first GPIO)',
}

FMPLL_REGISTERS = {
    0x0000: 'FMPLL_CR (Control - multiplier, divider, clock source)',
    0x0004: 'FMPLL_MR (Modulation)',
}


def identify_peripheral_access(address):
    """Check if an address MIGHT correspond to a known MPC5674F peripheral register.
    Returns a hypothesis string - peripheral map assumes MPC5674F which is LIKELY not CONFIRMED."""
    for base, (name, desc) in PERIPHERAL_MAP.items():
        if base <= address < base + 0x4000:
            offset = address - base
            if name == 'SIU' and offset in SIU_REGISTERS:
                return '[LIKELY if MPC5674F] %s: %s' % (name, SIU_REGISTERS[offset])
            if name == 'FMPLL' and offset in FMPLL_REGISTERS:
                return '[LIKELY if MPC5674F] %s: %s' % (name, FMPLL_REGISTERS[offset])
            return '[LIKELY if MPC5674F] %s + 0x%04X (%s)' % (name, offset, desc)
    return None


def annotate_instruction(insn, context):
    """Generate plain-English annotation HYPOTHESES for a decoded instruction."""
    mnem = insn['mnemonic']
    ops = insn['operands']
    comment = insn.get('comment', '')
    annotations = []

    # Structural annotations (hypotheses based on byte patterns)
    if mnem == 'e_stwu' and 'r1' in ops and '-' in ops:
        annotations.append('[HYPOTHESIS] Probable function entry: allocate stack frame')
        annotations.append('If this IS a function start, the CPU saves the old stack pointer')
        annotations.append('Verify in Ghidra: does a call (e_bl) target this address?')

    if mnem == 'se_blr':
        annotations.append('[HYPOTHESIS] Probable function exit: return to caller')
        annotations.append('If decoded correctly, CPU jumps back to the calling function')

    if mnem == 'se_rfi':
        annotations.append('[LIKELY] Interrupt return: resume normal execution')
        annotations.append('se_rfi is a privileged instruction - unlikely to appear as data')

    if mnem in ('e_bl', 'se_bl'):
        annotations.append('[HYPOTHESIS] Probable function call: save return address and jump')
        annotations.append('If decoded correctly, this is like calling a subroutine')

    if mnem in ('e_b', 'se_b'):
        annotations.append('[HYPOTHESIS] Probable unconditional jump to target address')

    if mnem in ('e_bc', 'se_bc', 'e_bcl'):
        annotations.append('[HYPOTHESIS] Probable conditional branch')
        annotations.append('If decoded correctly: like if (condition) goto target')

    # Register annotations (these are well-defined by the ISA IF the decode is correct)
    if mnem == 'mtspr':
        if 'LR' in ops:
            annotations.append('[LIKELY] Set Link Register (return address for next call)')
        elif 'CTR' in ops:
            annotations.append('[LIKELY] Set Count Register (loops or indirect calls)')
        elif 'SRR0' in ops:
            annotations.append('[LIKELY] Set SRR0 (return address for interrupt)')
        elif 'SRR1' in ops:
            annotations.append('[LIKELY] Set SRR1 (saved machine state for interrupt)')
        elif 'IVPR' in ops:
            annotations.append('[LIKELY] Set Interrupt Vector Prefix Register')

    if mnem == 'mfspr':
        if 'LR' in ops:
            annotations.append('[LIKELY] Read Link Register (return address)')
        elif 'CTR' in ops:
            annotations.append('[LIKELY] Read Count Register')

    if mnem == 'se_mflr':
        annotations.append('[HYPOTHESIS] Save return address from LR to register')
        annotations.append('Common at function entry so LR can be reused for nested calls')

    if mnem == 'se_mtlr':
        annotations.append('[HYPOTHESIS] Restore return address to LR')
        annotations.append('Common at function exit before se_blr')

    # Data access annotations
    if mnem in ('e_lwz', 'se_lwz', 'lwzx'):
        annotations.append('Load 32-bit value from memory (if instruction decoded correctly)')
    if mnem in ('e_stw', 'se_stw', 'stwx'):
        annotations.append('Store 32-bit value to memory (if instruction decoded correctly)')
    if mnem in ('e_lhz', 'se_lhz'):
        annotations.append('Load 16-bit value from memory, zero-extended')
    if mnem in ('e_sth', 'se_sth'):
        annotations.append('Store lower 16 bits of register to memory')
    if mnem in ('e_lbz', 'se_lbz'):
        annotations.append('Load single byte from memory, zero-extended')
    if mnem in ('e_stb', 'se_stb'):
        annotations.append('Store lowest byte of register to memory')

    if mnem in ('e_stmw',):
        annotations.append('[HYPOTHESIS] Save multiple registers to stack')
        annotations.append('If correct, this preserves callee-saved registers')
    if mnem in ('e_lmw',):
        annotations.append('[HYPOTHESIS] Restore multiple registers from stack')

    # Immediate loads
    if mnem == 'e_li':
        annotations.append('Load constant value into register (if decoded correctly)')
        try:
            val_str = ops.split(',')[1].strip()
            if val_str.startswith('0x'):
                val = int(val_str, 16)
                periph = identify_peripheral_access(val)
                if periph:
                    annotations.append('Possible peripheral: %s' % periph)
        except (ValueError, IndexError):
            pass

    if mnem == 'se_li':
        annotations.append('Load small constant (0-127) into register')

    # Comparison and logic
    if mnem in ('e_cmpi', 'se_cmpi', 'cmp', 'se_cmp'):
        annotations.append('Compare values (sets condition flags for subsequent branch)')
    if mnem in ('e_cmpli', 'se_cmpli', 'cmpl', 'se_cmpl'):
        annotations.append('Compare unsigned (sets condition flags)')

    if mnem in ('and', 'e_andi'):
        annotations.append('Bitwise AND')
    if mnem in ('or', 'e_ori'):
        annotations.append('Bitwise OR')
    if mnem in ('xor', 'e_xori'):
        annotations.append('Bitwise XOR')

    # Sync/cache (privileged instructions - unlikely to appear as data)
    if mnem == 'msync':
        annotations.append('[LIKELY] Memory barrier: ensure prior memory ops complete')
    if mnem == 'isync':
        annotations.append('[LIKELY] Instruction barrier: flush pipeline')
    if mnem == 'dcbst':
        annotations.append('[LIKELY] Data cache block store')
    if mnem == 'icbi':
        annotations.append('[LIKELY] Instruction cache block invalidate')

    # If no specific annotation, use the decoder's comment
    if not annotations and comment:
        annotations.append('[HYPOTHESIS] %s' % comment)

    return annotations


def generate_annotated_listing(firmware_path, start, count=50, output_path=None):
    """Generate a fully annotated disassembly listing."""
    with open(firmware_path, 'rb') as f:
        data = f.read()

    decoder = VLEDecoder(data)
    insns = decoder.disassemble(start, count)

    lines = []
    lines.append('# ACS Annotated Disassembly (HYPOTHESES - verify in Ghidra)')
    lines.append('')
    lines.append('Firmware: %s' % firmware_path)
    lines.append('Region: 0x%06X - 0x%06X (%d instructions)' % (
        start, insns[-1]['offset'] + insns[-1]['length'] if insns else start, len(insns)))
    lines.append('Generated by ACS Auto-Comment Framework')
    lines.append('')
    lines.append('WARNING: This output is from a PARTIAL VLE decoder, not a validated disassembler.')
    lines.append('  - Instruction boundaries may be wrong (especially after unrecognized opcodes)')
    lines.append('  - Operand decoding may have errors in the SCI8 immediate format')
    lines.append('  - All annotations are HYPOTHESES until verified in Ghidra')
    lines.append('  - Peripheral register names assume MPC5674F (LIKELY, not CONFIRMED)')
    lines.append('')
    lines.append('Legend:')
    lines.append('  ## [HYPOTHESIS] = educated guess from byte pattern, not confirmed')
    lines.append('  ## [LIKELY]     = strong pattern match, but verify in Ghidra')
    lines.append('  ## [CONFIRMED]  = hardware-defined (RCHW, vector table structure)')
    lines.append('')
    lines.append('---')
    lines.append('')

    context = {'prev_mnem': None, 'in_function': False}

    for insn in insns:
        annotations = annotate_instruction(insn, context)

        # Format the instruction line
        addr_str = '0x%06X' % insn['offset']
        raw_str = insn['raw']
        mnem_str = insn['mnemonic']
        ops_str = insn['operands']

        # Main instruction line
        line = '  %s:  %-15s  %-10s %s' % (addr_str, raw_str, mnem_str, ops_str)
        lines.append(line)

        # Annotation lines
        for ann in annotations:
            lines.append('    ## %s' % ann)

        # Blank line after branches and returns for readability
        if mnem_str in ('e_b', 'se_b', 'e_bl', 'se_bl', 'se_blr', 'se_rfi',
                         'e_bc', 'se_bc'):
            lines.append('')

        context['prev_mnem'] = mnem_str

    output = '\n'.join(lines)
    print(output)

    if output_path:
        with open(output_path, 'w') as f:
            f.write(output)
        print('\n[Output written to %s]' % output_path)


def main():
    if len(sys.argv) < 3:
        print("Usage: python acs_auto_comment.py <firmware.bin> <start_hex> [count] [--output file.md]")
        print("  start_hex: hex offset (e.g. 0x9184)")
        print("  count: instructions to decode (default 50)")
        print("  --output: write annotated listing to file")
        sys.exit(1)

    firmware_path = sys.argv[1]
    start = int(sys.argv[2].replace('0x', '').replace('0X', ''), 16)
    count = 50
    output_path = None

    i = 3
    while i < len(sys.argv):
        if sys.argv[i] == '--output' and i + 1 < len(sys.argv):
            output_path = sys.argv[i + 1]
            i += 2
        elif not sys.argv[i].startswith('--'):
            count = int(sys.argv[i])
            i += 1
        else:
            i += 1

    generate_annotated_listing(firmware_path, start, count, output_path)


if __name__ == '__main__':
    main()
