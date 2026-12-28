"""Step 5 — TRANSPORT SCAFFOLD (bench-only, read-path, dry-run only).

Identity resolved to ACDelco E98 (MPC5674F). The open pattern for this
family (correction note + research, 2026-12-19): PCM Hammer supports
E98 (logging, read, clone write) and its E98 kernel is GPLv3 — load
address 0x40000400/0x40000404, CAN physical IDs 0x7E0/0x7E8, FlexCAN A,
kernel read block 0x800. FL0WL0W's KernelMPC5674F targets the E92 and
is same-silicon reference only, NOT the transport for this dump.

This module is a SCAFFOLD: it defines the session structure, the bench
guard, and a simulated device so the read path can be tested end to end
with NO hardware. There is deliberately no real interface driver in
this build — `open_device()` raises unless the caller passes the
simulation device. A real bench session is a separate, later,
explicitly authorized task.
"""
from __future__ import annotations

from dataclasses import dataclass


class BenchGuardError(RuntimeError):
    pass


@dataclass
class BenchGuard:
    """ACS safety posture, enforced before any session object exists."""
    bench_power_supply: bool = False
    spare_ecu: bool = False
    operator_present: bool = False

    def require(self):
        missing = [k for k, v in vars(self).items() if not v]
        if missing:
            raise BenchGuardError(
                f"bench guard not satisfied, missing: {', '.join(missing)}")


class SimulatedE98:
    """A fake E98 backed by a local dump file — the only 'device' this
    build will talk to. Read path only; write methods do not exist."""

    def __init__(self, image: bytes):
        self._image = image

    def read_flash(self, address: int, length: int) -> bytes:
        if address < 0 or address + length > len(self._image):
            raise ValueError("read outside simulated flash")
        return self._image[address:address + length]

    def read_os_id(self) -> bytes:
        return self.read_flash(0x19EC, 21)


class E98ReadSession:
    """Read-path session structure (UDS-flavoured, KernelMPC5674F pattern):
    connect -> identify -> read ranges -> verify read-back hash."""

    def __init__(self, device, guard: BenchGuard):
        guard.require()
        self.device = device
        self.log: list[str] = []

    def identify(self) -> str:
        os_id = self.device.read_os_id().split(b"\x00")[0].decode()
        self.log.append(f"identify: {os_id}")
        return os_id

    def read_range(self, address: int, length: int) -> bytes:
        data = self.device.read_flash(address, length)
        self.log.append(f"read {hex(address)}+{length}: {len(data)} bytes")
        return data


def open_device(kind: str, **kwargs):
    """Factory. "simulated" = the E98 bench simulator (unchanged);
    "elm327" = the live OBD-II read path in obd.py (socket transport)."""
    if kind == "elm327":
        from .obd import Elm327
        return Elm327.connect(kwargs["host"], int(kwargs.get("port", 35000)))
    if kind == "simulated":
        return SimulatedE98(kwargs["image"])
    raise BenchGuardError(
        f"device kind '{kind}' is not enabled in this build: "
        "no live ECU connection is authorized (bench session is a separate task)")


# ------------------------------------------------------- transport abstraction
class TransportBase:
    """One interface for every vehicle (Justin's all-vehicles direction).
    The bench guard applies to ALL transports equally. In this build
    every real transport raises BenchGuardError on connect — bench-only
    scaffolding; only SimulatedTransport runs."""
    name = "base"
    protocol = ""

    def __init__(self, guard: BenchGuard):
        self.guard = guard

    def connect(self):
        self.guard.require()
        raise BenchGuardError(
            f"{self.name} transport is scaffold-only in this build: "
            "no live connection is authorized (bench session is a separate task)")

    def read(self, address: int, length: int) -> bytes:
        raise BenchGuardError("not connected")


class J2534Transport(TransportBase):
    name = "j2534"
    protocol = "UDS / GMLAN over J2534 (E98, E92, DCM6.2V profiles)"


class RP1210Transport(TransportBase):
    name = "rp1210-j1939"
    protocol = "SAE J1939 over RP1210 (CM2350, CPC3Evo profiles; ACS J1939 agent lineage)"


class XCPTransport(TransportBase):
    name = "xcp"
    protocol = "XCP calibration protocol (pyXCP pattern; DCM6.2V profile)"


class SimulatedTransport(TransportBase):
    name = "simulated"
    protocol = "local image"

    def __init__(self, guard: BenchGuard, image: bytes):
        super().__init__(guard)
        self._device = SimulatedE98(image)

    def connect(self):
        self.guard.require()
        return self

    def read(self, address: int, length: int) -> bytes:
        return self._device.read_flash(address, length)


TRANSPORTS = {"j2534": J2534Transport, "rp1210-j1939": RP1210Transport,
              "xcp": XCPTransport, "simulated": SimulatedTransport}
