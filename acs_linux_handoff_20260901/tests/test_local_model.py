import json

import pytest

from acs_agent.local_model import LocalModelError, complete, discover_model


class _Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


def test_discover_model_preserves_served_identity_and_metadata(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append((request.full_url, timeout))
        return _Response({
            "data": [{
                "id": "/var/lib/justinmobile/models/Qwen3-14B-Q4_K_M.gguf",
                "owned_by": "llamacpp",
                "meta": {"n_params": 14768307200, "ftype": "Q4_K - Medium"},
            }]
        })

    monkeypatch.setattr("acs_agent.local_model.urlopen", fake_urlopen)
    identity = discover_model("http://127.0.0.1:8080/v1/models")

    assert identity["model"] == "/var/lib/justinmobile/models/Qwen3-14B-Q4_K_M.gguf"
    assert identity["owned_by"] == "llamacpp"
    assert identity["meta"]["ftype"] == "Q4_K - Medium"
    assert calls == [("http://127.0.0.1:8080/v1/models", 30.0)]


def test_complete_uses_discovered_model_identity_when_model_is_omitted(monkeypatch):
    requests = []

    def fake_urlopen(request, timeout):
        if request.full_url.endswith("/models"):
            return _Response({"data": [{"id": "served-model.gguf"}]})
        requests.append(json.loads(request.data.decode()))
        return _Response({"choices": [{"message": {"content": "evidence-only"}}]})

    monkeypatch.setattr("acs_agent.local_model.urlopen", fake_urlopen)
    result = complete({"case_state": "evidence_collection"}, endpoint="http://127.0.0.1:8080/v1/chat/completions")

    assert result == "evidence-only"
    assert requests == [{"model": "served-model.gguf", "messages": [{"role": "system", "content": "You are the ACS diagnostic assistant. Explain validated evidence only. Do not claim a repair, safety, or code clearing without proof."}, {"role": "user", "content": '{"case_state":"evidence_collection"}'}], "temperature": 0.2, "stream": False}]


def test_discover_model_rejects_missing_identity(monkeypatch):
    monkeypatch.setattr(
        "acs_agent.local_model.urlopen",
        lambda request, timeout: _Response({"data": []}),
    )

    with pytest.raises(LocalModelError, match="no served model identity"):
        discover_model("http://127.0.0.1:8080/v1/models")
