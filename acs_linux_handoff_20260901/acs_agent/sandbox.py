"""Capability boundary for the embedded ACS agent.

The ACS agent is an application component, not a computer operator. This
module intentionally exposes no shell, subprocess, OS-control, or arbitrary
filesystem tool. Application code supplies approved callables and storage.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Callable

class CapabilityDenied(PermissionError):
    pass

@dataclass
class SandboxPolicy:
    allowed_capabilities: set[str] = field(default_factory=set)
    def permits(self, capability: str) -> bool:
        return capability in self.allowed_capabilities
    def require(self, capability: str) -> None:
        if not self.permits(capability):
            raise CapabilityDenied(f"ACS capability denied: {capability}")

@dataclass
class AppTool:
    name: str
    capability: str
    handler: Callable[..., Any]

class AppSandbox:
    """Registry for application-owned tools only."""
    def __init__(self, policy: SandboxPolicy | None = None) -> None:
        self.policy = policy or SandboxPolicy()
        self._tools: dict[str, AppTool] = {}
    def register(self, name: str, capability: str, handler: Callable[..., Any]) -> None:
        if not name or not capability or not callable(handler):
            raise ValueError("name, capability, and callable handler are required")
        self._tools[name] = AppTool(name, capability, handler)
    def names(self) -> list[str]:
        return sorted(self._tools)
    def invoke(self, name: str, **kwargs: Any) -> Any:
        tool = self._tools.get(name)
        if tool is None:
            raise KeyError(f"unknown ACS application tool: {name}")
        self.policy.require(tool.capability)
        return tool.handler(**kwargs)

DEFAULT_DENIED_CAPABILITIES = frozenset({
    "shell", "subprocess", "os_control", "arbitrary_filesystem",
    "arbitrary_network", "credentials", "vehicle_write", "dtc_clear",
})
