"""VCX Nano (VXDIAG NX500PRO) session client — desk skeleton.

Implements, from the OpenVCX source (dll/device_vcx.c, dll/vcx_transport.c),
the wire framing, the GetInfo key capture, the A0/84/A0/A1/A2 licence
handshake, and the OPEN -> PARAMS -> FILTINIT -> START channel bring-up.

This module performs NO device I/O on its own. The caller supplies a
transport object with:

    write(data: bytes) -> None
    read_some(timeout_s: float) -> bytes   (b"" on timeout)

e.g. a socket to the tablet's USB bridge app. Anything the source does not
settle is a TODO constant below, never a guess. See HANDSHAKE-NOTES.md in
this folder for the grounded sequence and the unknowns list.

Safety line (same as OpenVCX): this client never emits device reset 0x8D,
bootloader 0xF0, serial rewrite 0xF7, or config-flash 0xA3.
"""

import struct
import time

# --------------------------------------------------------------------------
# Opcodes (device_vcx.c defines). cmd_hi 0x00 = control, 0x01 = message TX.
# --------------------------------------------------------------------------
OP_MSG = 0x00
OP_OPEN = 0x40
OP_CLOSE = 0x41
OP_START = 0x42
OP_STOP = 0x43
OP_PARAMS = 0x45
OP_FILTINIT = 0x47
OP_ADDFILT = 0x48
OP_GETINFO = 0x8C
OP_LICENSE_QUERY = 0x84
OP_LICENSE_DH = 0xA0
OP_LICENSE_SET = 0xA1
OP_LICENSE_GET = 0xA2

STATUS_OK = 0x00
STATUS_SESSION_ABSENT = 0xFE   # OPEN gate: run the licence handshake, retry
STATUS_ENGINE_UNAVAILABLE = 0x9A

DELIM = 0xBB
ESCAPE = 0xDD
ESCAPED_BYTES = (0xBB, 0xEE, 0xDD)

REQ_TIMEOUT_S = 3.0            # DEV_REQ_TIMEOUT_MS 3000 (device.h)
GETINFO_TIMEOUT_S = 0.8        # sync_is_vcx() probe wait

# --------------------------------------------------------------------------
# Licence constants (device_vcx.c, licence comment block + license_unlock).
# DH: g=5 over p=2^64-59 per the firmware comment. OpenVCX never performs a
# real exponentiation: it sends public value 1, which the firmware accepts,
# so the shared secret is 1 for any device private exponent. This client
# does exactly the same; other public values are UNPROVEN (see notes §6.2).
# --------------------------------------------------------------------------
DH_G = 5
DH_P = (1 << 64) - 59
DH_PUBLIC_ONE = struct.pack("<Q", 1)
SHARED_SECRET_LE64 = struct.pack("<Q", 1)

PASSTHRU_NAME = b"PASSTHRU"
PASSTHRU_ID = 0xDFB986A5       # VCX_PASSTHRU_ID
OUTER_MARKER = 0xA567A567      # VCX_OUTER_MARKER, seal trailer check word
XXTEA_DELTA = 0x9E3779B9
XXTEA_MAX_BLOCK = 160          # their cipher buffer: 40 words

# Comm-param ids for opcode 0x45 (device_vcx.c).
PID_BUS_PIN = 0x0002           # value = pin1<<24 | pin2<<16
PID_BAUDRATE = 0x0003
PID_CAN_BUS = 0x0100
PID_UART_CHECKSUM = 0x0021
PID_ISO15765_BS = 0x8005
PID_ISO15765_STMIN = 0x8006

# Engine ids (proto_to_engine, device_vcx.c).
ENGINE_ISO15765 = 0x8001
ENGINE_CAN = 0x8101
ENGINE_ISO14230 = 0x9004
ENGINE_ISO9141 = 0x9104
ENGINE_J1850VPW = 0x8505
ENGINE_J1850PWM = 0x8606

# TODO(unknown): the firmware's tolerance for the seal trailer's FILETIME /
# tick fields is not visible in host source (notes §6.1). We fill real,
# plausible values exactly as OpenVCX does; acceptance is unproven until a
# live test.
# TODO(unknown): GetInfo block fields other than raw[16:24] are not decoded
# in the source (notes §6.4) — the block is kept verbatim below.
# TODO(unknown): A1 selector offset 0x80 semantics beyond "accept the device
# record's own validity" (notes §6.5). Only the value 0 is used.


class VcxError(Exception):
    pass


# --------------------------------------------------------------------------
# Framing — vcx_transport.c, byte for byte.
# --------------------------------------------------------------------------
def checksum(content_without_check: bytes) -> int:
    return sum(content_without_check) & 0xFF


def frame_build(cmd_hi: int, opcode: int, chan: int, payload: bytes = b"") -> bytes:
    content = bytearray((0x80, cmd_hi, opcode, chan))
    content += payload
    content.append(checksum(content))
    out = bytearray((DELIM,))
    for b in content:
        if b in ESCAPED_BYTES:
            out += bytes((ESCAPE, (~b) & 0xFF))
        else:
            out.append(b)
    out.append(DELIM)
    return bytes(out)


class FrameParser:
    """Streaming BB..BB parser mirroring vcx_parser_push: a delimiter ends
    one frame and starts the next; a frame is yielded (content including its
    trailing check byte) only when the checksum verifies."""

    def __init__(self):
        self._buf = bytearray()
        self._started = False
        self._esc = False
        self.bad_csum = 0
        self.noise = 0

    def feed(self, data: bytes):
        frames = []
        for b in data:
            frame = self._push(b)
            if frame is not None:
                frames.append(frame)
        return frames

    def _push(self, b: int):
        if b == DELIM:
            frame = None
            if self._started and len(self._buf) >= 1:
                if checksum(self._buf[:-1]) == self._buf[-1]:
                    frame = bytes(self._buf)
                else:
                    self.bad_csum += 1
            self._buf = bytearray()
            self._started = True
            self._esc = False
            return frame
        if not self._started:
            self.noise += 1
            return None
        if self._esc:
            b = (~b) & 0xFF
            self._esc = False
        elif b == ESCAPE:
            self._esc = True
            return None
        self._buf.append(b)
        return None


# --------------------------------------------------------------------------
# Corrected Block TEA variant — xxtea_crypt()/xxtea_mix() from device_vcx.c.
# NOT textbook XXTEA: rounds = 64 + floor(52/n), n = word count.
# --------------------------------------------------------------------------
_M = 0xFFFFFFFF


def _mix(z, y, sum_, key, index, selector):
    a = (((z >> 5) ^ ((y << 2) & _M)) + ((y >> 3) ^ ((z << 4) & _M))) & _M
    b = ((y ^ sum_) + (z ^ key[(index & 3) ^ selector])) & _M
    return a ^ b


def xxtea_crypt(data: bytes, key_bytes: bytes, decrypt: bool) -> bytes:
    if len(data) < 8 or len(data) % 4 or len(data) > XXTEA_MAX_BLOCK:
        raise VcxError("cipher block must be 8..160 bytes, multiple of 4")
    if len(key_bytes) != 16:
        raise VcxError("key must be 16 bytes")
    words = list(struct.unpack("<%dI" % (len(data) // 4), data))
    key = struct.unpack("<4I", key_bytes)
    n = len(words)
    rounds = 64 + 52 // n
    if not decrypt:
        sum_ = 0
        z = words[-1]
        for _ in range(rounds):
            sum_ = (sum_ + XXTEA_DELTA) & _M
            selector = (sum_ >> 2) & 3
            for i in range(n - 1):
                y = words[i + 1]
                words[i] = (words[i] + _mix(z, y, sum_, key, i, selector)) & _M
                z = words[i]
            y = words[0]
            words[-1] = (words[-1] + _mix(z, y, sum_, key, n - 1, selector)) & _M
            z = words[-1]
    else:
        sum_ = (rounds * XXTEA_DELTA) & _M
        y = words[0]
        while sum_ != 0:
            selector = (sum_ >> 2) & 3
            for i in range(n - 1, 0, -1):
                z = words[i - 1]
                words[i] = (words[i] - _mix(z, y, sum_, key, i, selector)) & _M
                y = words[i]
            z = words[-1]
            words[0] = (words[0] - _mix(z, y, sum_, key, 0, selector)) & _M
            y = words[0]
            sum_ = (sum_ - XXTEA_DELTA) & _M
    return struct.pack("<%dI" % n, *words)


def _filetime_now() -> int:
    # Windows FILETIME: 100-ns ticks since 1601-01-01 UTC.
    return int((time.time() + 11644473600) * 10_000_000)


def _tick_ms() -> int:
    # OpenVCX uses GetTickCount (host ms since boot). Monotonic ms is the
    # closest honest analogue here. TODO(unknown): firmware tolerance for
    # this field is unproven (notes §6.1).
    return int(time.monotonic() * 1000) & _M


def license_seal(plain: bytes, key: bytes) -> bytes:
    """license_seal(): plain || marker || FILETIME || tick, then encrypt.
    Total length must be a multiple of 4 and <= 160 bytes."""
    trailer = struct.pack("<I", OUTER_MARKER) + struct.pack("<Q", _filetime_now()) \
        + struct.pack("<I", _tick_ms())
    block = plain + trailer
    if len(block) % 4 or len(block) > XXTEA_MAX_BLOCK:
        raise VcxError("sealed block must be a multiple of 4 and <= 160 bytes")
    return xxtea_crypt(block, key, decrypt=False)


def license_open(sealed: bytes, plain_len: int, key: bytes) -> bytes:
    """license_open(): length must be plain_len+16; decrypt; the ONLY check
    is the marker word at offset plain_len. Returns the plaintext block."""
    if len(sealed) != plain_len + 16:
        raise VcxError("sealed reply length %d, expected %d"
                       % (len(sealed), plain_len + 16))
    plain = xxtea_crypt(sealed, key, decrypt=True)
    if struct.unpack_from("<I", plain, plain_len)[0] != OUTER_MARKER:
        raise VcxError("seal marker mismatch")
    return plain


# --------------------------------------------------------------------------
# Client
# --------------------------------------------------------------------------
class VcxClient:
    def __init__(self, transport):
        self.t = transport
        self.parser = FrameParser()
        self.stray_frames = []     # frames that matched no pending request
        self.rx_messages = []      # vehicle-message frames (cmd_lo == 0)
        self.devinfo = None        # 64-byte GetInfo block, verbatim
        self.key_prefix = None     # devinfo[16:24]
        self.session_ok = False

    # -- transport pump ----------------------------------------------------
    def _pump_until(self, opcode, chan, timeout_s):
        """Read until the control reply for (opcode, chan) arrives.
        Reply content: 80 <hi> <opcode> <chan> <status> [extras...]."""
        deadline = time.monotonic() + timeout_s
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise VcxError("timeout waiting for op=0x%02X ch=%d"
                               % (opcode, chan))
            data = self.t.read_some(remaining)
            if not data:
                continue
            for content in self.parser.feed(data):
                if len(content) < 5 or content[0] != 0x80:
                    self.stray_frames.append(content)
                    continue
                if content[2] == OP_MSG:
                    self.rx_messages.append(content)
                    continue
                if content[2] == opcode and content[3] == chan:
                    return content[4], content[5:-1]  # status, extras (no check byte)
                self.stray_frames.append(content)

    def xact(self, opcode, chan=0, payload=b"", timeout_s=REQ_TIMEOUT_S,
             cmd_hi=0x00):
        self.t.write(frame_build(cmd_hi, opcode, chan, payload))
        return self._pump_until(opcode, chan, timeout_s)

    # -- GetInfo ------------------------------------------------------------
    def get_info(self):
        """sync_is_vcx(): capture the 64-byte block and the key prefix."""
        status, extras = self.xact(OP_GETINFO, 0, b"",
                                   timeout_s=GETINFO_TIMEOUT_S)
        if status != STATUS_OK:
            raise VcxError("GetInfo status 0x%02X" % status)
        if len(extras) < 64:
            raise VcxError("GetInfo block short: %d bytes" % len(extras))
        self.devinfo = extras[:64]
        self.key_prefix = self.devinfo[16:24]
        return self.devinfo

    # -- Licence handshake ---------------------------------------------------
    def _key(self):
        if self.key_prefix is None:
            raise VcxError("GetInfo must run before the licence handshake")
        return self.key_prefix + SHARED_SECRET_LE64

    def _sealed_query(self, key):
        return license_seal(PASSTHRU_NAME + b"\x00" * 8, key)

    def _dh_phase(self):
        status, extras = self.xact(OP_LICENSE_DH, 0, DH_PUBLIC_ONE)
        if status != STATUS_OK or len(extras) != 8:
            raise VcxError("DH phase failed: status=%s extras=%d bytes"
                           % (status, len(extras)))
        # The device public value is length-checked only; with the shared
        # secret fixed at 1 it is not used (notes §6.3).
        return extras

    def _query_record(self, opcode, key):
        status, extras = self.xact(opcode, 0, self._sealed_query(key))
        if status != STATUS_OK:
            raise VcxError("op 0x%02X status 0x%02X" % (opcode, status))
        record = license_open(extras, 16, key)
        if record[:8] != PASSTHRU_NAME:
            raise VcxError("record does not start with PASSTHRU")
        return record

    def license_unlock(self):
        """The 5-transaction handshake: A0, 84, A0, A1, A2.
        Requires get_info() first (the key prefix comes from its block)."""
        key = self._key()
        self._dh_phase()                                   # 1: A0
        self._query_record(OP_LICENSE_QUERY, key)          # 2: 84
        self._dh_phase()                                   # 3: A0 (fresh exponent device-side)
        selector = bytearray(0x90)
        struct.pack_into("<I", selector, 0x80, 0)          # accept device record's validity
        struct.pack_into("<I", selector, 0x84, PASSTHRU_ID)
        selector[0x88:0x90] = PASSTHRU_NAME
        status, _ = self.xact(OP_LICENSE_SET, 0,
                              license_seal(bytes(selector), key))
        if status != STATUS_OK:                            # 4: A1
            raise VcxError("LICENSE_SET status 0x%02X" % status)
        self._query_record(OP_LICENSE_GET, key)            # 5: A2
        self.session_ok = True
        return True

    # -- Channel bring-up ------------------------------------------------------
    @staticmethod
    def _params_payload(entries):
        out = bytearray()
        for pid, value in entries:
            out += struct.pack(">HI", pid, value)
        return bytes(out)

    def set_params(self, chan, entries):
        status, _ = self.xact(OP_PARAMS, chan, self._params_payload(entries))
        if status != STATUS_OK:
            raise VcxError("PARAMS status 0x%02X" % status)

    def open_channel(self, chan, engine, baud, *, kline_pin=None,
                     uart_checksum=None):
        """chan_bring_up(): OPEN (with 0xFE recovery) -> PARAMS -> FILTINIT
        -> START. On later failure, unwind with STOP + CLOSE, as the source
        does. Call license_unlock() first (or let the 0xFE path do it)."""
        open_payload = struct.pack(">I", engine)  # 00 00 <engine_hi> <engine_lo>
        status, _ = self.xact(OP_OPEN, chan, open_payload)
        if status == STATUS_SESSION_ABSENT:
            self.license_unlock()
            status, _ = self.xact(OP_OPEN, chan, open_payload)
        if status != STATUS_OK:
            raise VcxError("OPEN status 0x%02X" % status)
        try:
            entries = [(PID_BAUDRATE, baud)]
            if kline_pin is not None:
                entries.append((PID_BUS_PIN, (kline_pin & 0xFF) << 24))
            if uart_checksum is not None:
                entries.append((PID_UART_CHECKSUM, 1 if uart_checksum else 0))
            self.set_params(chan, entries)
            status, _ = self.xact(OP_FILTINIT, chan, b"\x01")
            if status != STATUS_OK:
                raise VcxError("FILTINIT status 0x%02X" % status)
            status, _ = self.xact(OP_START, chan, bytes((chan,)))
            if status != STATUS_OK:
                raise VcxError("START status 0x%02X" % status)
        except Exception:
            for op in (OP_STOP, OP_CLOSE):
                try:
                    self.xact(op, chan, b"")
                except VcxError:
                    pass
            raise
        return chan

    def close_channel(self, chan):
        """do_disconnect(): STOP, then CLOSE."""
        self.xact(OP_STOP, chan, b"")
        status, _ = self.xact(OP_CLOSE, chan, b"")
        if status != STATUS_OK:
            raise VcxError("CLOSE status 0x%02X" % status)


# --------------------------------------------------------------------------
# Offline self-test (no device): the proven GetInfo request bytes, the real
# GetInfo reply frame captured from Justin's unit on 2026-12-26, and a
# seal/open round-trip. Run: python3 vcx_session.py
# --------------------------------------------------------------------------
_CAPTURED_GETINFO_WIRE = bytes.fromhex(
    "bb100616eebb"  # noise fragment ahead of the reply, as captured
    "bb80008c00005d78790000c0f04c1a94e807450300004e4541464d53"
    "dd224d120000005643582d4e414e4f000000110001016d564358412e"
    "42494e02040901001f0335000000009bbb"
)


def _self_test():
    # 1. The GetInfo request this client builds is the proven 7 bytes.
    assert frame_build(0x00, OP_GETINFO, 0) == bytes.fromhex("bb80008c000cbb")
    # 2. The captured reply parses to one good frame with the identity block.
    parser = FrameParser()
    frames = parser.feed(_CAPTURED_GETINFO_WIRE)
    assert len(frames) == 1, frames
    content = frames[0]
    assert content[:4] == bytes((0x80, 0x00, OP_GETINFO, 0x00))
    assert content[4] == STATUS_OK
    block = content[5:69]
    assert len(block) == 64 and b"VCX-NANO" in block and b"VCXA.BIN" in block
    key_prefix = block[16:24]
    assert len(key_prefix) == 8
    # 3. Seal/open round-trips under a key built the handshake way.
    key = key_prefix + SHARED_SECRET_LE64
    sealed = license_seal(PASSTHRU_NAME + b"\x00" * 8, key)
    assert len(sealed) == 32
    opened = license_open(sealed, 16, key)
    assert opened[:8] == PASSTHRU_NAME
    sel = license_seal(bytes(0x90), key)
    assert len(sel) == 160
    assert license_open(sel, 0x90, key)[:0x90] == bytes(0x90)
    print("vcx_session self-test OK")


if __name__ == "__main__":
    _self_test()
