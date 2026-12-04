"""Verify app composition without sharing storage or calling integrations."""

import json
import sqlite3

from fastapi.testclient import TestClient

from backend.config import Configuration, Limits, ProviderSettings
from backend.providers import ProviderAdapters
from backend.repository import SQLiteProjectRepository


def test_factory_isolates_workspaces_and_request_budgets(application, tmp_path):
    from backend.main import create_app

    config = Configuration(tmp_path / "restricted", limits=Limits(upload_bytes=8))
    second = create_app(config)
    content = {"file": ("fixture.sql", b"CREATE TABLE example(id int);")}
    with TestClient(application, base_url="http://127.0.0.1") as first_client, \
         TestClient(second, base_url="http://127.0.0.1") as second_client:
        response = first_client.post("/api/import", files=content)
        assert response.status_code == 200
        assert second_client.post("/api/import", files=content).status_code == 413
        assert second_client.get("/api/projects/" + response.json()["id"]).status_code == 404
        assert second_client.get("/api/projects").json() == []


def test_factory_reads_pre_existing_sqlite_layout_without_migration(application, tmp_path):
    from backend.main import create_app

    path = tmp_path / "preexisting"
    path.mkdir()
    analysis = {
        "objects": [{"id": "legacy", "name": "legacy", "kind": "table", "sql": "CREATE TABLE legacy(id int)", "columns": []}],
        "edges": [], "rules": [], "warnings": [],
    }
    database = sqlite3.connect(path / "projects.sqlite")
    try:
        with database:
            database.execute("CREATE TABLE projects(id TEXT PRIMARY KEY,name TEXT,created REAL,analysis TEXT)")
            database.execute("INSERT INTO projects VALUES(?,?,?,?)", ("legacy-id", "Legacy", 1.0, json.dumps(analysis)))
    finally:
        database.close()

    instance = create_app(Configuration(path))
    with TestClient(instance, base_url="http://localhost") as client:
        assert client.get("/api/projects/legacy-id").json() == {"id": "legacy-id", "name": "Legacy", **analysis}
        assert client.delete("/api/projects/legacy-id").json() == {"deleted": True}
        assert client.get("/api/projects/legacy-id").status_code == 404


def test_injected_parser_repository_and_provider_are_used(application, tmp_path):
    from backend.main import create_app
    from backend.parser import analyze

    storage = SQLiteProjectRepository(tmp_path / "injected")
    calls = []

    def parser(statements, **options):
        calls.append("parser")
        return analyze(statements, **options)

    def provider(key, model, prompt, content, timeout):
        calls.append("provider")
        request = json.loads(content)
        assert request["evidence"] and key == "synthetic-key" and model == "synthetic-model"
        quote = request["evidence"][0]["sql"][:72]
        return json.dumps({"claims": [{"text": quote, "citations": [
            {"id": request["evidence"][0]["id"], "quote": quote}
        ]}]})

    instance = create_app(
        Configuration(tmp_path / "unused"), repository=storage, parser=parser,
        provider_settings=lambda: ProviderSettings("", None, "synthetic-key", "synthetic-model"),
        providers=ProviderAdapters(openai=provider),
    )
    with TestClient(instance, base_url="http://localhost") as client:
        assert client.get("/api/health").json()["ai"] is True
        project = client.post("/api/sample").json()
        assert storage.get(project["id"]) == project
        ask = client.post(f"/api/projects/{project['id']}/ask", json={"question": "flights", "use_ai": True})
        assert ask.status_code == 200
        assert ask.json()["mode"].startswith("LLM (validated")
        assert len(ask.json()["claims"]) == 1
        assert ask.json()["citations"][0]["id"] == ask.json()["evidence"][0]["id"]
    assert calls == ["parser", "provider"]
