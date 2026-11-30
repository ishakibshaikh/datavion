import json
import sys
from types import SimpleNamespace

import pytest


def sample_ask(client):
    project = client.post("/api/sample").json()
    return project, f"/api/projects/{project['id']}/ask"


def request_ai(client, path):
    return client.post(path, json={"question": "flights", "use_ai": True})


def test_local_evidence_is_ranked_and_matches_source(client):
    project, path = sample_ask(client)
    response = client.post(path, json={"question": "flight_manifest"})
    assert response.status_code == 200
    answer = response.json()
    assert answer["mode"] == "Local evidence search"
    assert answer["evidence"][0]["id"] == "bookings.flight_manifest"
    sources = {o["id"]: o["sql"] for o in project["objects"]}
    assert all(sources[e["id"]].startswith(e["sql"]) for e in answer["evidence"])


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="DV-401: zero-score excerpts are included")
def test_unrelated_question_returns_no_evidence(client):
    _, path = sample_ask(client)
    answer = client.post(path, json={"question": "zxqirrelevantword"}).json()
    assert answer["evidence"] == []


def test_no_api_keys_returns_configuration_error(client):
    _, path = sample_ask(client)
    response = request_ai(client, path)
    assert response.status_code == 400
    assert "Configure an AI API key and model" in response.json()["detail"]


def test_missing_model_uses_generic_provider_error(client, monkeypatch):
    _, path = sample_ask(client)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic")

    def stub(**kwargs):
        return SimpleNamespace(messages=SimpleNamespace(
            create=lambda **kwargs: pytest.fail("Provider request reached without a model")
        ))

    monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(Anthropic=stub))
    response = request_ai(client, path)
    assert response.status_code == 502
    assert "AI request failed" in response.json()["detail"]


@pytest.mark.parametrize("provider", ["anthropic", "openai"])
def test_provider_selection_precedence_payload_and_unverified_label(client, monkeypatch, provider):
    project, path = sample_ask(client)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")
    monkeypatch.setenv("OPENAI_MODEL", "synthetic-openai")
    if provider == "anthropic":
        monkeypatch.setenv("ANTHROPIC_API_KEY", "synthetic")
        monkeypatch.setenv("ANTHROPIC_MODEL", "synthetic-anthropic")
    received = []

    def create(**kwargs):
        received.append(kwargs)
        message = SimpleNamespace(content="Mock explanation")
        if provider == "anthropic":
            return SimpleNamespace(content=[SimpleNamespace(type="text", text="Mock explanation")])
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    if provider == "anthropic":
        monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(
            Anthropic=lambda **kwargs: SimpleNamespace(messages=SimpleNamespace(create=create))
        ))
    else:
        monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(
            OpenAI=lambda **kwargs: SimpleNamespace(chat=SimpleNamespace(
                completions=SimpleNamespace(create=create)
            ))
        ))

    response = request_ai(client, path)
    assert response.status_code == 200
    assert response.json()["mode"] == "LLM (unverified interpretation)"
    assert response.json()["answer"] == "Mock explanation"
    assert len(received) == 1 and received[0]["model"] == f"synthetic-{provider}"
    payload = json.loads(received[0]["messages"][-1]["content"])
    assert payload["question"] == "flights"
    assert payload["evidence"] == response.json()["evidence"]
    assert {e["id"] for e in payload["evidence"]} <= {o["id"] for o in project["objects"]}


class SyntheticAuthenticationError(Exception):
    pass


class SyntheticRateLimitError(Exception):
    pass


@pytest.mark.parametrize("failure", [
    SyntheticAuthenticationError, TimeoutError, SyntheticRateLimitError, None,
], ids=["authentication", "timeout", "rate-limit", "malformed-response"])
def test_provider_errors_are_sanitized(client, monkeypatch, failure):
    _, path = sample_ask(client)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")
    monkeypatch.setenv("OPENAI_MODEL", "synthetic-model")

    def create(**kwargs):
        if failure:
            raise failure("internal provider detail")
        return SimpleNamespace(choices=[])

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(
        OpenAI=lambda **kwargs: SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(create=create)
        ))
    ))
    response = request_ai(client, path)
    assert response.status_code == 502
    assert "AI request failed" in response.json()["detail"]
    assert "internal provider detail" not in response.text
