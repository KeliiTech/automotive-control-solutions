#!/usr/bin/env python
"""
ACS VLE Disassembler - PARTIAL PowerPC VLE instruction decoder for e200 core firmware
Purpose: Educational decoding for validation against Ghidra output
Usage:   python acs_vle_disassembler.py <firmware.bin> <start_offset_hex> [count]
Output:  Disassembly listing to stdout, instruction summary to stderr

IMPORTANT: This is a PARTIAL decoder. It does NOT handle all VLE instructions.
  - Many 16-bit SE_ instructions are unrecognized (shown as .short 0xNNNN)
  - SCI8 immediate decoding may have edge cases
  - Instruction boundary detection can drift after unrecognized opcodes
  - This decoder is for EDUCATIONAL USE and Ghidra validation, not authoritative analysis
  - All decoded output should be treated as HYPOTHESIS until confirmed in Ghidra

Coverage: ~60-70% of VLE instruction set (major branches, loads, stores, SPR ops)
Missing: many 16-bit arithmetic/logic, all floating-point, some extended opcodes
Safety: Read-only analysis. Does not modify firmware.
"""

import sys
import struct
import json

class VLEDecoder:
    """Decode PowerPC VLE (Variable-Length Encoding) instructions."""

    def __init__(self, data):
        self.data = data
        self.size = len(data)

    def read16(self, offset):
        if offset + 1 >= self.size:
            return None
        return (self.data[offset] << 8) | self.data[offset + 1]

    def read32(self, offset):
        if offset + 3 >= self.size:
            return None
        return struct.unpack_from('>I', self.data, offset)[0]

    def is_32bit(self, hw):
        """Check if first halfword indicates a 32-bit VLE instruction."""
        top4 = (hw >> 12) & 0xF
        top5 = (hw >> 11) & 0x1F
        top6 = (hw >> 10) & 0x3F
        if top4 in (0x1, 0x3, 0x7):
            return True
        if top5 in (0x1C, 0x1D, 0x1E, 0x1F):
            return True
        return False

    def sign_extend(self, value, bits):
        if value & (1 << (bits - 1)):
            return value - (1 << bits)
        return value

    def decode_sci8(self, field):
        """Decode SCI8 immediate: F(1) SCL(2) UI8(8)."""
        f = (field >> 10) & 1
        scl = (field >> 8) & 3
        ui8 = field & 0xFF
        if f == 0:
            return ui8 << scl
        else:
            return ((0xFFFFFF00 | ui8) << scl) & 0xFFFFFFFF

    def decode_sci8_signed(self, field):
        val = self.decode_sci8(field)
        if val & 0x80000000:
            return val - 0x100000000
        return val

    def decode_at(self, pc):
        """Decode one instruction at pc. Returns (length, mnemonic, operands, comment)."""
        hw1 = self.read16(pc)
        if hw1 is None:
            return (2, '.short', '???', '')

        if self.is_32bit(hw1):
            return self._decode_32(pc, hw1)
        else:
            return self._decode_16(pc, hw1)

    def _decode_16(self, pc, hw):
        """Decode 16-bit (SE_) instruction."""
        top8 = (hw >> 8) & 0xFF
        top4 = (hw >> 12) & 0xF
        rx = (hw >> 4) & 0xF  # rx field
        ry = hw & 0xF          # ry field

        if hw == 0x0000:
            return (2, 'se_illegal', '', 'trap/breakpoint')
        if hw == 0x0001:
            return (2, 'se_isync', '', 'instruction sync')
        if hw == 0x0002:
            return (2, 'se_sc', '', 'system call')
        if hw == 0x0004:
            return (2, 'se_blr', '', 'branch to link register (return)')
        if hw == 0x0005:
            return (2, 'se_blrl', '', 'branch to LR and link')
        if hw == 0x0006:
            return (2, 'se_bctr', '', 'branch to count register')
        if hw == 0x0007:
            return (2, 'se_bctrl', '', 'branch to CTR and link')
        if hw == 0x0008:
            return (2, 'se_rfi', '', 'return from interrupt')
        if hw == 0x0009:
            return (2, 'se_rfci', '', 'return from critical interrupt')
        if hw == 0x000A:
            return (2, 'se_rfdi', '', 'return from debug interrupt')

        if top8 == 0x00 and (hw & 0xF0) == 0x80:
            rd = hw & 0xF
            return (2, 'se_mflr', 'r%d' % (rd + 24 if rd < 8 else rd), 'move from LR')

        if top8 == 0x00 and (hw & 0xF0) == 0x90:
            rd = hw & 0xF
            return (2, 'se_mtlr', 'r%d' % (rd + 24 if rd < 8 else rd), 'move to LR')

        if top8 == 0x00 and (hw & 0xF0) == 0xA0:
            rd = hw & 0xF
            return (2, 'se_mfctr', 'r%d' % (rd + 24 if rd < 8 else rd), 'move from CTR')

        if top8 == 0x00 and (hw & 0xF0) == 0xB0:
            rd = hw & 0xF
            return (2, 'se_mtctr', 'r%d' % (rd + 24 if rd < 8 else rd), 'move to CTR')

        # se_mr rX, rY
        if top8 == 0x01:
            return (2, 'se_mr', 'r%d, r%d' % (rx, ry), 'register move')

        # se_not rX, rY
        if top8 == 0x02 and (hw & 0xF0) == 0x00:
            return (2, 'se_not', 'r%d, r%d' % (rx, ry), 'bitwise NOT')

        # se_neg rX
        if top8 == 0x02 and (hw & 0xF0) == 0x10:
            return (2, 'se_neg', 'r%d' % ry, 'negate')

        # se_add rX, rY
        if top8 == 0x04:
            return (2, 'se_add', 'r%d, r%d' % (rx, ry), 'add registers')

        # se_sub rX, rY (rX = rX - rY)
        if top8 == 0x06:
            return (2, 'se_sub', 'r%d, r%d' % (rx, ry), 'subtract registers')

        # se_cmp rX, rY
        if top8 == 0x0C:
            return (2, 'se_cmp', 'r%d, r%d' % (rx, ry), 'compare signed')

        # se_cmpl rX, rY
        if top8 == 0x0D:
            return (2, 'se_cmpl', 'r%d, r%d' % (rx, ry), 'compare unsigned')

        # se_cmpi UI5
        if top4 == 0x2 and ((hw >> 8) & 0xF) < 8:
            rx_mapped = ((hw >> 8) & 0x7)
            ui5 = hw & 0x1F
            return (2, 'se_cmpi', 'r%d, %d' % (rx_mapped, ui5), 'compare immediate')

        # se_cmpli OIM5
        if top4 == 0x2 and ((hw >> 8) & 0xF) >= 8:
            rx_mapped = ((hw >> 8) & 0x7)
            oim5 = (hw & 0x1F) + 1
            return (2, 'se_cmpli', 'r%d, %d' % (rx_mapped, oim5), 'compare logical immediate')

        # se_li rX, UI7
        if top4 == 0x4 and ((hw >> 11) & 1) == 0:
            rd = (hw >> 8) & 0x7
            ui7 = hw & 0x7F
            return (2, 'se_li', 'r%d, %d' % (rd, ui7), 'load immediate')

        # se_bmaski rX, UI5
        if top8 in range(0x2C, 0x30):
            rd = (hw >> 5) & 0x1F
            ui5 = hw & 0x1F
            return (2, 'se_bmaski', 'r%d, %d' % (rd, ui5), 'bit mask immediate')

        # se_addi OIM5 (rX = rX + OIM5, where OIM5 = UI5+1)
        if top4 == 0x2 and ((hw >> 11) & 1) == 0 and ((hw >> 8) & 0x7) < 4:
            pass  # handled above as cmpi

        # se_lwz rZ, d(rX)  -- 0xC0-0xCF
        if top4 == 0xC:
            rz = (hw >> 4) & 0xF
            sd4 = (hw & 0xF) << 2
            rx_field = (hw >> 8) & 0xF
            return (2, 'se_lwz', 'r%d, %d(r%d)' % (rz, sd4, rx_field), 'load word')

        # se_stw rZ, d(rX)  -- 0xD0-0xDF
        if top4 == 0xD:
            rz = (hw >> 4) & 0xF
            sd4 = (hw & 0xF) << 2
            rx_field = (hw >> 8) & 0xF
            return (2, 'se_stw', 'r%d, %d(r%d)' % (rz, sd4, rx_field), 'store word')

        # se_lhz / se_sth
        if top8 in range(0xA0, 0xA8):
            rz = (hw >> 4) & 0xF
            sd4 = (hw & 0xF) << 1
            rx_field = top8 & 0x7
            return (2, 'se_lhz', 'r%d, %d(r%d)' % (rz, sd4, rx_field), 'load halfword zero')

        if top8 in range(0xB0, 0xB8):
            rz = (hw >> 4) & 0xF
            sd4 = (hw & 0xF) << 1
            rx_field = top8 & 0x7
            return (2, 'se_sth', 'r%d, %d(r%d)' % (rz, sd4, rx_field), 'store halfword')

        # se_lbz / se_stb
        if top8 in range(0x80, 0x88):
            rz = (hw >> 4) & 0xF
            sd4 = hw & 0xF
            rx_field = top8 & 0x7
            return (2, 'se_lbz', 'r%d, %d(r%d)' % (rz, sd4, rx_field), 'load byte zero')

        if top8 in range(0x90, 0x98):
            rz = (hw >> 4) & 0xF
            sd4 = hw & 0xF
            rx_field = top8 & 0x7
            return (2, 'se_stb', 'r%d, %d(r%d)' % (rz, sd4, rx_field), 'store byte')

        # se_b BD8
        if top8 == 0xE8:
            bd8 = self.sign_extend(hw & 0xFF, 8)
            target = pc + bd8 * 2
            return (2, 'se_b', '0x%06X' % (target & 0xFFFFFFFF), 'short branch')

        # se_bl BD8
        if top8 == 0xE9:
            bd8 = self.sign_extend(hw & 0xFF, 8)
            target = pc + bd8 * 2
            return (2, 'se_bl', '0x%06X' % (target & 0xFFFFFFFF), 'short branch and link')

        # se_bc BO, BD8
        if top4 == 0xE and ((hw >> 8) & 0xF) < 8:
            bo = (hw >> 8) & 0x3
            bi_bits = (hw >> 10) & 0x3
            bd8 = self.sign_extend(hw & 0xFF, 8)
            target = pc + bd8 * 2
            cond_names = {0: 'ge/ns', 1: 'le/ng', 2: 'ne/nz', 3: 'nu/so'}
            cond = cond_names.get(bi_bits, '?')
            return (2, 'se_bc', '%s, 0x%06X' % (cond, target & 0xFFFFFFFF),
                    'conditional branch (if %s)' % cond)

        # se_slwi / se_srwi
        if top8 == 0x70:
            sh = hw & 0x1F
            return (2, 'se_slwi', 'r%d, %d' % (rx, sh), 'shift left immediate')
        if top8 == 0x71:
            sh = hw & 0x1F
            return (2, 'se_srwi', 'r%d, %d' % (rx, sh), 'shift right immediate')

        # Padding check
        if hw == 0x4444:
            return (2, '.pad', '0x4444', 'padding (0x44)')

        return (2, '.short', '0x%04X' % hw, 'unknown 16-bit')

    def _decode_32(self, pc, hw1):
        """Decode 32-bit (E_) instruction."""
        hw2 = self.read16(pc + 2)
        if hw2 is None:
            return (4, '.long', '0x%04X????' % hw1, '')
        val = (hw1 << 16) | hw2
        opcode = (val >> 26) & 0x3F

        # e_b / e_bl (BD24 format, opcode 0x1E = 30)
        if opcode == 0x1E:
            lk = val & 1
            bd = val & 0x03FFFFFE
            bd = self.sign_extend(bd, 25)
            target = pc + bd
            mnem = 'e_bl' if lk else 'e_b'
            return (4, mnem, '0x%06X' % (target & 0xFFFFFFFF),
                    'branch%s' % (' and link (call)' if lk else ''))

        # e_bc / e_bcl (BD15 format, opcode 0x1E is handled above)
        if opcode == 0x1C:
            bo = (val >> 21) & 0x1F
            bi = (val >> 16) & 0x1F
            lk = val & 1
            bd = val & 0xFFFE
            bd = self.sign_extend(bd, 16)
            target = pc + bd
            mnem = 'e_bcl' if lk else 'e_bc'
            return (4, mnem, 'BO=%d, BI=%d, 0x%06X' % (bo, bi, target & 0xFFFFFFFF),
                    'conditional branch')

        # e_li (LI20 format, opcode 0x06 = 6)
        if opcode == 0x06:
            rd = (val >> 21) & 0x1F
            li20_hi = (val >> 16) & 0x1F
            li20_lo = val & 0x7FF
            li20_mid = (val >> 11) & 0x1F
            li = (li20_hi << 16) | (li20_mid << 11) | li20_lo
            return (4, 'e_li', 'r%d, 0x%05X' % (rd, li), 'load 20-bit immediate')

        # e_lis (opcode 0x06 variant)

        # e_stwu rD, d(rA) - stack push
        # opcode group 0x06 (bits 0-4 = 00011), look at full prefix
        top5 = (val >> 27) & 0x1F
        if top5 == 0x03:  # 00011 = group of e_add/e_stw/e_lwz etc with SCI8
            rd = (val >> 21) & 0x1F
            ra = (val >> 16) & 0x1F
            rc = (val >> 11) & 1
            xo = (val >> 11) & 0x1F
            sci8_field = val & 0x7FF

            sub_op = (hw1 >> 10) & 0x3  # bits 4-5 of first halfword after top5

            if hw1 & 0xFC00 == 0x1800:  # e_stwu / e_stw / e_addi etc
                # Disambiguate by bits 11-15 of word (XO field in second halfword)
                xo2 = (hw2 >> 11) & 0x1F

                disp = self.decode_sci8_signed(val & 0x7FF)

                if xo2 == 0x03:  # e_stwu
                    return (4, 'e_stwu', 'r%d, %d(r%d)' % (rd, disp, ra),
                            'store word with update' + (' (stack push)' if ra == 1 and disp < 0 else ''))

                if xo2 == 0x01:  # e_stw
                    return (4, 'e_stw', 'r%d, %d(r%d)' % (rd, disp, ra), 'store word')

                if xo2 == 0x00:  # e_addi
                    return (4, 'e_addi', 'r%d, r%d, %d' % (rd, ra, disp), 'add immediate')

                if xo2 == 0x02:  # e_lwz? or e_add2i.
                    return (4, 'e_add2i.', 'r%d, %d' % (rd, disp), 'add 2-operand immediate')

            if hw1 & 0xFC00 == 0x1C00:  # e_lwz
                disp = self.decode_sci8_signed(val & 0x7FF)
                return (4, 'e_lwz', 'r%d, %d(r%d)' % (rd, disp, ra), 'load word')

        # e_lwz D-form (opcode 0x0C/0x0D/0x14/0x15)
        if opcode in (0x0C, 0x0D):
            rd = (val >> 21) & 0x1F
            ra = (val >> 16) & 0x1F
            d = self.sign_extend(val & 0xFFFF, 16)
            mnem = 'e_lwz' if opcode == 0x0C else 'e_stw'
            return (4, mnem, 'r%d, %d(r%d)' % (rd, d, ra), '')

        if opcode == 0x14:
            rd = (val >> 21) & 0x1F
            ra = (val >> 16) & 0x1F
            d = self.sign_extend(val & 0xFFFF, 16)
            return (4, 'e_lhz', 'r%d, %d(r%d)' % (rd, d, ra), 'load halfword zero')

        if opcode == 0x15:
            rd = (val >> 21) & 0x1F
            ra = (val >> 16) & 0x1F
            d = self.sign_extend(val & 0xFFFF, 16)
            return (4, 'e_sth', 'r%d, %d(r%d)' % (rd, d, ra), 'store halfword')

        # Book E SPR instructions (opcode 0x1F = 31)
        if opcode == 0x1F:
            xo = (val >> 1) & 0x3FF
            rd = (val >> 21) & 0x1F
            ra = (val >> 16) & 0x1F
            rb = (val >> 11) & 0x1F

            spr_names = {
                8: 'LR', 9: 'CTR', 26: 'SRR0', 27: 'SRR1',
                58: 'CSRR0', 59: 'CSRR1', 256: 'SPRG0', 272: 'SPRG4',
                1: 'XER', 22: 'DEC', 54: 'DECAR', 340: 'TBL', 341: 'TBU',
                570: 'MCSRR0', 571: 'MCSRR1', 574: 'DSRR0', 575: 'DSRR1',
                62: 'ESR', 63: 'DEAR', 1023: 'SVR',
            }

            if xo == 0x153:  # mfspr
                spr_enc = ((ra & 0x1F) << 5) | (rb & 0x1F)
                spr_name = spr_names.get(spr_enc, 'SPR%d' % spr_enc)
                return (4, 'mfspr', 'r%d, %s' % (rd, spr_name),
                        'move from special register')

            if xo == 0x1D3:  # mtspr
                spr_enc = ((ra & 0x1F) << 5) | (rb & 0x1F)
                spr_name = spr_names.get(spr_enc, 'SPR%d' % spr_enc)
                return (4, 'mtspr', '%s, r%d' % (spr_name, rd),
                        'move to special register')

            if xo == 0x013:  # mfcr
                return (4, 'mfcr', 'r%d' % rd, 'move from condition register')

            if xo == 0x090:  # mtcrf
                return (4, 'mtcrf', 'CRM, r%d' % rd, 'move to CR fields')

            if xo == 0x096:  # isync
                return (4, 'isync', '', 'instruction synchronize')

            if xo == 0x256:  # sync / msync
                return (4, 'msync', '', 'memory synchronize')

            if xo == 0x014:  # lwarx
                return (4, 'lwarx', 'r%d, r%d, r%d' % (rd, ra, rb), 'load word and reserve')

            if xo == 0x096:  # stwcx.
                return (4, 'stwcx.', 'r%d, r%d, r%d' % (rd, ra, rb), 'store word conditional')

            if xo == 0x017:  # lwzx
                return (4, 'lwzx', 'r%d, r%d, r%d' % (rd, ra, rb), 'load word indexed')

            if xo == 0x097:  # stwx
                return (4, 'stwx', 'r%d, r%d, r%d' % (rd, ra, rb), 'store word indexed')

            if xo == 0x10A:  # add
                return (4, 'add', 'r%d, r%d, r%d' % (rd, ra, rb), 'add registers')

            if xo == 0x028:  # subf
                return (4, 'subf', 'r%d, r%d, r%d' % (rd, ra, rb), 'subtract from')

            if xo == 0x01C:  # and
                return (4, 'and', 'r%d, r%d, r%d' % (rd, ra, rb), 'bitwise AND')

            if xo == 0x1BC:  # or
                if ra == rb:
                    return (4, 'mr', 'r%d, r%d' % (rd, ra), 'register move')
                return (4, 'or', 'r%d, r%d, r%d' % (rd, ra, rb), 'bitwise OR')

            if xo == 0x13C:  # xor
                return (4, 'xor', 'r%d, r%d, r%d' % (rd, ra, rb), 'bitwise XOR')

            if xo == 0x000:  # cmp
                return (4, 'cmp', 'cr%d, r%d, r%d' % (rd >> 2, ra, rb), 'compare signed')

            if xo == 0x020:  # cmpl
                return (4, 'cmpl', 'cr%d, r%d, r%d' % (rd >> 2, ra, rb), 'compare unsigned')

            if xo == 0x2AC:  # dcbst
                return (4, 'dcbst', 'r%d, r%d' % (ra, rb), 'data cache block store')

            if xo == 0x3AC:  # icbi
                return (4, 'icbi', 'r%d, r%d' % (ra, rb), 'instruction cache block invalidate')

            return (4, '[op31]', 'XO=%d, r%d,r%d,r%d' % (xo, rd, ra, rb), '')

        # e_ori / e_andi / e_xori
        if opcode == 0x18:
            rd = (val >> 21) & 0x1F
            ra = (val >> 16) & 0x1F
            ui = val & 0xFFFF
            return (4, 'e_ori', 'r%d, r%d, 0x%04X' % (rd, ra, ui), 'OR immediate')

        if opcode == 0x19:
            rd = (val >> 21) & 0x1F
            ra = (val >> 16) & 0x1F
            ui = val & 0xFFFF
            return (4, 'e_andi', 'r%d, r%d, 0x%04X' % (rd, ra, ui), 'AND immediate')

        # e_rlwinm
        if opcode == 0x17:
            rd = (val >> 21) & 0x1F
            ra = (val >> 16) & 0x1F
            sh = (val >> 11) & 0x1F
            mb = (val >> 6) & 0x1F
            me = (val >> 1) & 0x1F
            return (4, 'e_rlwinm', 'r%d, r%d, %d, %d, %d' % (rd, ra, sh, mb, me),
                    'rotate left and mask')

        # e_stmw / e_lmw
        if opcode == 0x09:
            rd = (val >> 21) & 0x1F
            ra = (val >> 16) & 0x1F
            d = self.sign_extend(val & 0xFFFF, 16)
            return (4, 'e_stmw', 'r%d, %d(r%d)' % (rd, d, ra),
                    'store multiple words (save r%d-r31)' % rd)

        if opcode == 0x08:
            rd = (val >> 21) & 0x1F
            ra = (val >> 16) & 0x1F
            d = self.sign_extend(val & 0xFFFF, 16)
            return (4, 'e_lmw', 'r%d, %d(r%d)' % (rd, d, ra),
                    'load multiple words (restore r%d-r31)' % rd)

        # e_cmpi
        if opcode == 0x0A:
            bf = (val >> 23) & 0x7
            ra = (val >> 16) & 0x1F
            sci8 = self.decode_sci8_signed(val & 0x7FF)
            return (4, 'e_cmpi', 'cr%d, r%d, %d' % (bf, ra, sci8),
                    'compare signed immediate')

        # e_cmpli
        if opcode == 0x0B:
            bf = (val >> 23) & 0x7
            ra = (val >> 16) & 0x1F
            sci8 = self.decode_sci8(val & 0x7FF)
            return (4, 'e_cmpli', 'cr%d, r%d, %d' % (bf, ra, sci8),
                    'compare unsigned immediate')

        return (4, '.long', '0x%08X' % val, 'unrecognized 32-bit (op=%d)' % opcode)

    def disassemble(self, start, count=50):
        """Disassemble count instructions starting at offset."""
        results = []
        pc = start
        for _ in range(count):
            if pc >= self.size - 1:
                break
            length, mnem, operands, comment = self.decode_at(pc)
            raw_bytes = ' '.join('%02X' % self.data[pc + i] for i in range(length))
            results.append({
                'offset': pc,
                'length': length,
                'raw': raw_bytes,
                'mnemonic': mnem,
                'operands': operands,
                'comment': comment,
            })
            pc += length
        return results


def main():
    if len(sys.argv) < 3:
        print("Usage: python acs_vle_disassembler.py <firmware.bin> <start_hex> [count]")
        print("  start_hex: hex offset (e.g. 0x9184 or 9184)")
        print("  count: number of instructions (default 50)")
        sys.exit(1)

    firmware_path = sys.argv[1]
    start_str = sys.argv[2].replace('0x', '').replace('0X', '')
    start = int(start_str, 16)
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 50

    with open(firmware_path, 'rb') as f:
        data = f.read()

    decoder = VLEDecoder(data)
    results = decoder.disassemble(start, count)

    print("ACS VLE Disassembly: 0x%06X - 0x%06X (%d instructions)" % (
        start, results[-1]['offset'] + results[-1]['length'] if results else start, len(results)))
    print("=" * 75)
    print()

    for r in results:
        comment_str = '  ; %s' % r['comment'] if r['comment'] else ''
        print("  0x%06X:  %-15s  %-8s %-30s%s" % (
            r['offset'], r['raw'], r['mnemonic'], r['operands'], comment_str))

    # Summary to stderr
    mnemonics = {}
    for r in results:
        m = r['mnemonic']
        mnemonics[m] = mnemonics.get(m, 0) + 1
    print("\n--- Instruction Summary ---")
    for m, c in sorted(mnemonics.items(), key=lambda x: -x[1]):
        print("  %-15s %d" % (m, c))


if __name__ == '__main__':
    main()
