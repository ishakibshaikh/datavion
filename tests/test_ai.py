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


def test_unrelated_question_returns_no_evidence(client):
    _, path = sample_ask(client)
    answer = client.post(path, json={"question": "zxqirrelevantword"}).json()
    assert answer["evidence"] == []
    assert answer["mode"] == "Insufficient evidence"
    assert "No matching schema evidence" in answer["answer"]


def test_unrelated_ai_question_abstains_without_provider_call(client, monkeypatch):
    _, path = sample_ask(client)
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")
    monkeypatch.setenv("OPENAI_MODEL", "synthetic-model")

    def forbidden(**kwargs):
        pytest.fail("No AI provider should be invoked without positive schema evidence")

    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(
        OpenAI=lambda **kwargs: SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(create=forbidden)
        ))
    ))
    response = client.post(path, json={"question": "zxqirrelevantword", "use_ai": True})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["mode"] == "Insufficient evidence"
    assert result["evidence"] == []
    assert "No external AI request was made" in result["answer"]


def test_mixed_question_returns_only_positive_evidence(client):
    project, path = sample_ask(client)
    response = client.post(path, json={"question": "flight_manifest"})
    assert response.status_code == 200
    hits = response.json()["evidence"]
    assert hits[0]["id"] == "bookings.flight_manifest"
    assert 0 < len(hits) <= 8
    assert all("flight_manifest" in next(
        o["sql"] for o in project["objects"] if o["id"] == hit["id"]
    ).lower() or "flight_manifest" in hit["id"].lower() for hit in hits)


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
        evidence = json.loads(kwargs["messages"][-1]["content"])["evidence"]
        assert evidence
        quote = evidence[0]["sql"][:80]
        assert len(quote) >= 12
        output = json.dumps({"claims": [{"text": quote, "citations": [
            {"id": evidence[0]["id"], "quote": quote}
        ]}]})
        message = SimpleNamespace(content=output)
        if provider == "anthropic":
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=output)])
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
    assert response.json()["mode"] == "LLM (validated source extracts; interpretation unverified)"
    assert len(response.json()["claims"]) == 1
    assert response.json()["citations"][0]["quote"] in response.json()["evidence"][0]["sql"]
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
