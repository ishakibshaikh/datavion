"""Keep API tests away from user projects and real AI provider clients."""

import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def offline_providers(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "OPENAI_API_KEY", "OPENAI_MODEL"):
        monkeypatch.delenv(name, raising=False)

    def blocked(*args, **kwargs):
        pytest.fail("External provider access is disabled in regression tests")

    monkeypatch.setitem(sys.modules, "anthropic", SimpleNamespace(Anthropic=blocked))
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAI=blocked))


@pytest.fixture
def application(monkeypatch, tmp_path):
    workspace = tmp_path / "workspace"
    monkeypatch.setenv("DATAVION_DATA", str(workspace))

    from backend.config import Configuration
    from backend.main import create_app

    return create_app(Configuration.from_environment())


@pytest.fixture
def client(application):
    with TestClient(application, base_url="http://127.0.0.1") as test_client:
        yield test_client
