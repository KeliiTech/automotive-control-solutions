#!/usr/bin/env python
"""
ACS Call-Flow Extractor - Trace HYPOTHETICAL execution paths through PowerPC VLE firmware
Purpose: Generate candidate call trees for validation in Ghidra
Usage:   python acs_callflow_extractor.py <firmware.bin> <start_hex> [--depth N] [--output file.md]

IMPORTANT: This tracer uses a PARTIAL VLE decoder. Results are HYPOTHESES.
  - Branch targets may be wrong if instruction boundaries are misaligned
  - The linear trace follows our decoder's interpretation, not confirmed flow
  - Call trees show POSSIBLE relationships, not confirmed call graphs
  - Only the vector table structure is hardware-defined (CONFIRMED)
  - Verify all flow paths in Ghidra before relying on them

Modes:
  Linear trace: follows HYPOTHETICAL sequential execution (default)
  Call tree:    shows POSSIBLE call relationships (--tree)
  Boot trace:   traces from reset vector - vector table is CONFIRMED, flow is HYPOTHETICAL (--boot)

Safety: Read-only analysis. Does not modify firmware. Does not claim function purposes.
"""

import sys
import struct

class CallFlowTracer:

    def __init__(self, data):
        self.data = data
        self.size = len(data)
        self.visited = set()

    def read32(self, offset):
        if offset + 3 >= self.size:
            return None
        return struct.unpack_from('>I', self.data, offset)[0]

    def decode_branch(self, pc):
        """Decode branch instruction at pc. Returns (type, target, is_link) or None."""
        if pc + 3 >= self.size:
            return None

        val = self.read32(pc)
        hw1 = (val >> 16) & 0xFFFF

        # 32-bit e_b/e_bl
        opcode = (val >> 26) & 0x3F
        if opcode == 0x1E:
            lk = val & 1
            bd = val & 0x03FFFFFE
            if bd & 0x02000000:
                bd -= 0x04000000
            target = pc + bd
            return ('e_bl' if lk else 'e_b', target & 0xFFFFFFFF, lk)

        # 32-bit e_bc/e_bcl
        if opcode == 0x1C:
            lk = val & 1
            bd = val & 0xFFFE
            if bd & 0x8000:
                bd -= 0x10000
            target = pc + bd
            return ('e_bcl' if lk else 'e_bc', target & 0xFFFFFFFF, lk)

        # 16-bit se_b/se_bl
        hw = (self.data[pc] << 8) | self.data[pc+1]
        top8 = (hw >> 8) & 0xFF
        if top8 == 0xE8:
            bd8 = hw & 0xFF
            if bd8 & 0x80:
                bd8 -= 0x100
            target = pc + bd8 * 2
            return ('se_b', target & 0xFFFFFFFF, False)
        if top8 == 0xE9:
            bd8 = hw & 0xFF
            if bd8 & 0x80:
                bd8 -= 0x100
            target = pc + bd8 * 2
            return ('se_bl', target & 0xFFFFFFFF, True)

        # se_blr
        if hw == 0x0004:
            return ('se_blr', None, False)
        # se_bctr
        if hw == 0x0006:
            return ('se_bctr', None, False)
        # se_rfi
        if hw == 0x0008:
            return ('se_rfi', None, False)

        return None

    def is_32bit_at(self, pc):
        """Check if instruction at pc is 32-bit."""
        if pc + 1 >= self.size:
            return False
        hw = (self.data[pc] << 8) | self.data[pc+1]
        top5 = (hw >> 11) & 0x1F
        return top5 in (0b00010, 0b00011, 0b00100, 0b00101, 0b00110, 0b00111,
                        0b01100, 0b01101, 0b01110, 0b01111,
                        0b11100, 0b11101, 0b11110, 0b11111)

    def trace_linear(self, start, max_insns=200):
        """Trace linear execution from start, following unconditional branches."""
        trace = []
        pc = start
        seen = set()

        for _ in range(max_insns):
            if pc in seen or pc >= self.size - 1:
                trace.append({'offset': pc, 'action': 'LOOP_OR_END'})
                break
            seen.add(pc)

            br = self.decode_branch(pc)
            insn_len = 4 if self.is_32bit_at(pc) else 2

            if br:
                btype, target, is_link = br
                entry = {
                    'offset': pc,
                    'branch_type': btype,
                    'target': target,
                    'is_call': is_link,
                }

                if btype in ('se_blr', 'se_bctr', 'se_rfi'):
                    entry['action'] = 'RETURN' if btype == 'se_blr' else btype.upper()
                    trace.append(entry)
                    break
                elif is_link:
                    entry['action'] = 'CALL'
                    trace.append(entry)
                    pc += insn_len  # continue after the call
                elif btype in ('e_b', 'se_b'):
                    entry['action'] = 'JUMP'
                    trace.append(entry)
                    pc = target  # follow unconditional branch
                elif btype in ('e_bc', 'se_bc'):
                    entry['action'] = 'COND_BRANCH'
                    trace.append(entry)
                    pc += insn_len  # follow fall-through
                else:
                    pc += insn_len
            else:
                pc += insn_len

        return trace

    def build_call_tree(self, start, max_depth=5, _depth=0):
        """Build a call tree from start address."""
        if _depth >= max_depth or start in self.visited:
            return {'address': '0x%06X' % start, 'depth': _depth,
                    'truncated': True, 'calls': []}
        self.visited.add(start)

        trace = self.trace_linear(start, max_insns=500)
        calls = []
        for entry in trace:
            if entry.get('is_call') and entry.get('target') is not None:
                target = entry['target']
                if 0 < target < self.size:
                    child = self.build_call_tree(target, max_depth, _depth + 1)
                    calls.append({
                        'call_site': '0x%06X' % entry['offset'],
                        'target': child,
                    })

        return {
            'address': '0x%06X' % start,
            'depth': _depth,
            'instruction_count': len(trace),
            'calls': calls,
            'truncated': False,
        }

    def trace_boot_sequence(self):
        """Special trace for boot sequence from RCHW reset vector."""
        # Read reset vector
        if self.size < 8:
            return {'error': 'File too small'}

        rchw = self.read32(0)
        boot_vector_ptr = self.read32(4)

        result = {
            'rchw': '0x%08X' % rchw,
            'rchw_valid': (self.data[1] == 0x5A),
            'boot_vector': '0x%08X' % boot_vector_ptr,
        }

        # Decode vector table
        vectors = []
        for v in range(0x10, 0x120, 0x10):
            br = self.decode_branch(v)
            if br and br[1] is not None:
                vectors.append({
                    'vector_offset': '0x%04X' % v,
                    'handler': '0x%06X' % br[1],
                    'type': br[0],
                })
        result['exception_vectors'] = vectors

        # Trace boot entry
        boot_entry = boot_vector_ptr
        br = self.decode_branch(boot_entry)
        if br and br[0] in ('e_b', 'se_b') and br[1] is not None:
            boot_entry = br[1]

        result['boot_entry'] = '0x%06X' % boot_entry
        result['boot_trace'] = self.trace_linear(boot_entry, max_insns=100)

        # Build shallow call tree from boot
        self.visited.clear()
        result['boot_call_tree'] = self.build_call_tree(boot_entry, max_depth=3)

        return result


def format_trace(trace, indent=2):
    """Format a linear trace as readable text."""
    lines = []
    prefix = ' ' * indent
    for entry in trace:
        addr = entry.get('offset', 0)
        action = entry.get('action', '?')

        if action == 'CALL':
            lines.append('%s0x%06X: CALL -> 0x%06X (%s)' % (
                prefix, addr, entry['target'], entry['branch_type']))
        elif action == 'JUMP':
            lines.append('%s0x%06X: JUMP -> 0x%06X' % (prefix, addr, entry['target']))
        elif action == 'COND_BRANCH':
            lines.append('%s0x%06X: IF ... GOTO 0x%06X (else fall through)' % (
                prefix, addr, entry['target']))
        elif action == 'RETURN':
            lines.append('%s0x%06X: RETURN (se_blr)' % (prefix, addr))
        elif action in ('SE_RFI', 'SE_BCTR'):
            lines.append('%s0x%06X: %s' % (prefix, addr, action))
        elif action == 'LOOP_OR_END':
            lines.append('%s0x%06X: [end of trace / loop detected]' % (prefix, addr))
        else:
            lines.append('%s0x%06X: %s' % (prefix, addr, action))
    return '\n'.join(lines)


def format_call_tree(tree, indent=0):
    """Format a call tree as indented text."""
    lines = []
    prefix = '  ' * indent
    addr = tree['address']
    if tree.get('truncated'):
        lines.append('%s%s (truncated/recursive)' % (prefix, addr))
    else:
        n_calls = len(tree.get('calls', []))
        lines.append('%s%s (%d instructions, %d calls)' % (
            prefix, addr, tree.get('instruction_count', 0), n_calls))
        for call in tree.get('calls', []):
            site = call['call_site']
            lines.append('%s  call at %s:' % (prefix, site))
            lines.extend(format_call_tree(call['target'], indent + 2).split('\n'))
    return '\n'.join(lines)


def main():
    if len(sys.argv) < 3:
        print("Usage: python acs_callflow_extractor.py <firmware.bin> <start_hex|--boot>")
        print("  Options:")
        print("    --depth N      Max call tree depth (default 3)")
        print("    --boot         Trace from reset vector")
        print("    --tree         Build call tree instead of linear trace")
        print("    --output F     Write report to file")
        sys.exit(1)

    firmware_path = sys.argv[1]
    mode = 'linear'
    start = 0
    max_depth = 3
    output_path = None

    i = 2
    while i < len(sys.argv):
        arg = sys.argv[i]
        if arg == '--boot':
            mode = 'boot'
        elif arg == '--tree':
            mode = 'tree'
        elif arg == '--depth' and i + 1 < len(sys.argv):
            max_depth = int(sys.argv[i + 1])
            i += 1
        elif arg == '--output' and i + 1 < len(sys.argv):
            output_path = sys.argv[i + 1]
            i += 1
        elif not arg.startswith('--'):
            start = int(arg.replace('0x', '').replace('0X', ''), 16)
        i += 1

    with open(firmware_path, 'rb') as f:
        data = f.read()

    tracer = CallFlowTracer(data)
    output_lines = []

    def out(line=''):
        print(line)
        output_lines.append(line)

    if mode == 'boot':
        out("ACS Boot Sequence Trace")
        out("=" * 60)
        result = tracer.trace_boot_sequence()

        out("\nRCHW: %s (valid=%s)" % (result['rchw'], result['rchw_valid']))
        out("Boot vector pointer: %s" % result['boot_vector'])
        out("Boot entry (after vector branch): %s" % result['boot_entry'])

        out("\nException Vector Table:")
        for v in result['exception_vectors']:
            out("  %s -> %s (%s)" % (v['vector_offset'], v['handler'], v['type']))

        out("\nBoot Entry Linear Trace:")
        out(format_trace(result['boot_trace']))

        out("\nBoot Call Tree (depth %d):" % max_depth)
        out(format_call_tree(result['boot_call_tree']))

    elif mode == 'tree':
        out("ACS Call Tree from 0x%06X" % start)
        out("=" * 60)
        tree = tracer.build_call_tree(start, max_depth)
        out(format_call_tree(tree))

    else:
        out("ACS Linear Trace from 0x%06X" % start)
        out("=" * 60)
        trace = tracer.trace_linear(start)
        out(format_trace(trace))

    if output_path:
        with open(output_path, 'w') as f:
            f.write('\n'.join(output_lines))
        print("\nOutput written to: %s" % output_path)


if __name__ == '__main__':
    main()
