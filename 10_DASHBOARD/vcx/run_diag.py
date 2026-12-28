import socket, struct, sys, time
sys.path.insert(0, "/root/vcx")
from vcx_session import VcxClient, ENGINE_ISO15765, frame_build, VcxError

class T:
    def __init__(self):
        self.s = socket.create_connection(("127.0.0.1", 35002), timeout=5)
    def write(self, d): self.s.sendall(d)
    def read_some(self, t):
        self.s.settimeout(max(t, 0.05))
        try: return self.s.recv(4096)
        except socket.timeout: return b""

c = VcxClient(T())
msgs = []   # (rxstatus, canid, payload)

def pump(secs):
    end = time.time() + secs
    while time.time() < end:
        data = c.t.read_some(0.3)
        if not data: continue
        for content in c.parser.feed(data):
            if len(content) >= 10 and content[2] == 0x00 and content[1] in (0, 1):
                rxstatus = struct.unpack(">I", content[4:8])[0]
                ln = struct.unpack(">H", content[8:10])[0]
                body = content[10:10 + ln]
                if len(body) >= 4:
                    canid = struct.unpack(">I", body[:4])[0]
                    msgs.append((rxstatus, canid, body[4:]))
                else:
                    msgs.append((rxstatus, None, body))
            else:
                c.stray_frames.append(content)

def tx(canid, payload):
    data = struct.pack(">I", canid) + payload
    body = struct.pack(">I", 0) + struct.pack(">H", len(data)) + data
    c.t.write(frame_build(0x01, 0x00, 0, body))

def ask(canid, payload, wait=2.5, label=""):
    del msgs[:]
    tx(canid, payload)
    pump(wait)
    print("ASK %s -> 0x%03X:" % (label, canid))
    for st, cid, pl in msgs:
        print("  RX from %s: %s | ascii: %s" % (
            ("0x%03X" % cid) if cid is not None else "?",
            pl.hex(),
            "".join(chr(b) if 32 <= b < 127 else "." for b in pl)))
    return list(msgs)

try:
    c.get_info(); print("get_info OK")
    c.license_unlock(); print("license_unlock OK")
    c.open_channel(0, ENGINE_ISO15765, 500000); print("channel open OK")
    # flow-control filter: pattern=response id 7E8, mask=all, fc tx id 7E0
    rec = bytes([1, 0, 2, 2, 4]) + struct.pack(">I", 0x7E8) + \
        struct.pack(">I", 0xFFFFFFFF) + struct.pack(">I", 0x7E0)
    st, _ = c.xact(0x48, 0, rec)
    print("ADDFILT flow-control status:", st)
    r = ask(0x7DF, bytes([0x01, 0x0C]), label="Mode01 RPM 0C")
    for stt, cid, pl in r:
        if len(pl) >= 4 and pl[0] == 0x41 and pl[1] == 0x0C:
            print("RPM ==", (pl[2] * 256 + pl[3]) / 4.0)
    r = ask(0x7DF, bytes([0x01, 0x0D]), label="Mode01 speed 0D")
    for stt, cid, pl in r:
        if len(pl) >= 3 and pl[0] == 0x41 and pl[1] == 0x0D:
            print("SPEED ==", pl[2], "km/h")
    r = ask(0x7DF, bytes([0x01, 0x05]), label="Mode01 coolant 05")
    for stt, cid, pl in r:
        if len(pl) >= 3 and pl[0] == 0x41 and pl[1] == 0x05:
            print("COOLANT ==", pl[2] - 40, "C")
    r = ask(0x7DF, bytes([0x09, 0x02]), wait=3.5, label="Mode09 VIN 02")
    for stt, cid, pl in r:
        if len(pl) >= 3 and pl[0] == 0x49 and pl[1] == 0x02:
            vin = pl[3:].decode("ascii", "replace")
            print("VIN ==", vin)
    c.close_channel(0); print("channel closed")
    print("DIAG DONE")
except VcxError as e:
    print("DIAG STOPPED:", e)
except Exception as e:
    print("DIAG ERROR:", type(e).__name__, e)
