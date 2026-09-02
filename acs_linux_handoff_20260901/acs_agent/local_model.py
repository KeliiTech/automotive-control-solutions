"""Explicit OpenAI-compatible local model boundary for ACS."""
from __future__ import annotations
import json
from urllib.request import Request, urlopen

class LocalModelError(RuntimeError):
    pass


def _models_endpoint(completions_endpoint: str) -> str:
    marker = "/chat/completions"
    if completions_endpoint.endswith(marker):
        return completions_endpoint[: -len(marker)] + "/models"
    return completions_endpoint.rstrip("/") + "/models"


def discover_model(models_endpoint: str = "http://127.0.0.1:8080/v1/models", *, timeout: float = 30.0) -> dict:
    """Read the OpenAI-compatible server's first served model identity."""
    request = Request(models_endpoint, headers={"Accept": "application/json"}, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode())
    except Exception as exc:
        raise LocalModelError(f"local model identity request failed: {exc}") from exc
    entries = data.get("data") or data.get("models") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries or not isinstance(entries[0], dict):
        raise LocalModelError("local model returned no served model identity")
    entry = entries[0]
    model = entry.get("id") or entry.get("name") or entry.get("model")
    if not isinstance(model, str) or not model.strip():
        raise LocalModelError("local model returned no served model identity")
    identity = dict(entry)
    identity["model"] = model.strip()
    return identity


def complete(context: dict, *, endpoint: str = "http://127.0.0.1:8080/v1/chat/completions", model: str | None = None, timeout: float = 30.0) -> str:
    served_model = model.strip() if isinstance(model, str) and model.strip() else discover_model(_models_endpoint(endpoint), timeout=timeout)["model"]
    payload = {"model": served_model, "messages": [{"role": "system", "content": "You are the ACS diagnostic assistant. Explain validated evidence only. Do not claim a repair, safety, or code clearing without proof."}, {"role": "user", "content": json.dumps(context, separators=(",", ":"))}], "temperature": 0.2, "stream": False}
    request = Request(endpoint, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode())
    except Exception as exc:
        raise LocalModelError(f"local model request failed: {exc}") from exc
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LocalModelError("local model returned an invalid completion response") from exc
