import socket, sys
sys.path.insert(0, "/root/vcx")
from vcx_session import VcxClient, ENGINE_ISO15765, VcxError
class T:
    def __init__(self):
        self.s = socket.create_connection(("127.0.0.1", 35002), timeout=5)
    def write(self, d): self.s.sendall(d)
    def read_some(self, t):
        self.s.settimeout(max(t, 0.05))
        try: return self.s.recv(4096)
        except socket.timeout: return b""
c = VcxClient(T())
try:
    info = c.get_info()
    print("STEP get_info: OK")
    c.license_unlock()
    print("STEP license_unlock: OK - SESSION INSTALLED")
    c.open_channel(0, ENGINE_ISO15765, 500000)
    print("STEP open_channel ISO15765 500k: OK")
    c.close_channel(0)
    print("STEP close_channel: OK")
    print("RESULT: FULL PASS")
except VcxError as e:
    print("RESULT: STOPPED -", e)
except Exception as e:
    print("RESULT: ERROR -", type(e).__name__, e)
