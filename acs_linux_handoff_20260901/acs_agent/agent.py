"""Small ACS-native agent foundation: profile, tools, policy, and local model boundary."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Callable

@dataclass
class AgentProfile:
    user_id: str
    preferences: dict[str, Any] = field(default_factory=dict)
    enabled_tools: set[str] = field(default_factory=set)
    remembered_facts: list[str] = field(default_factory=list)

@dataclass
class ToolRegistry:
    tools: dict[str, Callable[..., Any]] = field(default_factory=dict)
    def register(self, name: str, function: Callable[..., Any]) -> None:
        if not name or not callable(function): raise ValueError("tool name and callable are required")
        self.tools[name] = function
    def names(self) -> list[str]: return sorted(self.tools)
    def call(self, name: str, **kwargs: Any) -> Any:
        if name not in self.tools: raise KeyError(f"unknown ACS tool: {name}")
        return self.tools[name](**kwargs)

class ACSAgent:
    """Deterministic tool coordinator; model calls are an explicit future adapter."""
    def __init__(self, profile: AgentProfile, registry: ToolRegistry | None = None) -> None:
        self.profile = profile
        self.registry = registry or ToolRegistry()
        self.safety_policy = {"vehicle_commands": False, "dtc_clear": False, "live_can": False}
    def tool_catalog(self) -> list[str]:
        return [name for name in self.registry.names() if not self.profile.enabled_tools or name in self.profile.enabled_tools]
    def build_model_context(self, evidence: dict[str, Any]) -> dict[str, Any]:
        return {"profile": {"user_id": self.profile.user_id, "preferences": dict(self.profile.preferences)}, "evidence": evidence, "safety_policy": dict(self.safety_policy), "instruction": "Explain evidence; do not claim repair, safety, or code clearing without proof."}
