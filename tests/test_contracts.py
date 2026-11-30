import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

FIXTURES = Path(__file__).parent / "fixtures"


def upload(client, name):
    fixture = FIXTURES / name
    response = client.post("/api/import", files={"file": (name, fixture.read_bytes())})
    assert response.status_code == 200
    return response.json()


def test_health_and_project_lifecycle(client, monkeypatch):
    assert client.get("/api/health").json() == {"status": "ok", "ai": False}
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")
    assert client.get("/api/health").json() == {"status": "ok", "ai": True}
    assert client.get("/api/projects").json() == []
    response = client.post("/api/sample")
    assert response.status_code == 200
    sample = response.json()
    assert isinstance(sample["id"], str)
    assert len(sample["objects"]) == 14
    assert all(isinstance(sample[k], list) for k in ("objects", "edges", "rules", "warnings"))
    listing = client.get("/api/projects").json()
    assert len(listing) == 1 and listing[0]["id"] == sample["id"]
    assert isinstance(listing[0]["created"], (float, int))
    path = f"/api/projects/{sample['id']}"
    assert client.get(path).json() == sample
    assert client.delete(path).json() == {"deleted": True}
    assert client.get("/api/projects").json() == []
    assert client.get(path).json() == {"detail": "Project not found"}


def test_sqlite_upload_returns_schema_only(client, tmp_path):
    # This creates the synthetic SQLite fixture. The application receives only the file.
    source = tmp_path / "fixture.sqlite"
    with sqlite3.connect(source) as database:
        database.execute("CREATE TABLE inventory (id integer PRIMARY KEY, quantity integer)")
        database.execute("INSERT INTO inventory VALUES (1, 763521)")
    result = client.post("/api/import", files={"file": (source.name, source.read_bytes())})
    assert result.status_code == 200
    assert [o["id"] for o in result.json()["objects"]] == ["inventory"]
    assert "763521" not in result.text


@pytest.mark.parametrize(("name", "body", "detail"), [
    ("empty.sql", b"", "No supported schema objects"),
    ("malformed.sql", b"CREATE TABL unfinished", "No supported schema objects"),
    ("unsupported.bak", b"fixture", "Unsupported format"),
    ("bad.sql.gz", b"fixture", "gzip"),
])
def test_import_error_contract(client, name, body, detail):
    response = client.post("/api/import", files={"file": (name, body)})
    assert response.status_code == 422
    assert detail.lower() in response.json()["detail"].lower()
    assert client.get("/api/projects").json() == []


def test_request_validation(client):
    project_id = client.post("/api/sample").json()["id"]
    path = f"/api/projects/{project_id}"
    assert client.get("/api/projects/missing").status_code == 404
    missing_object = client.get(path + "/impact", params={"object": "nonexistent"})
    assert missing_object.status_code == 404
    assert missing_object.json() == {"detail": "Object not found"}
    for response in (
        client.get(path + "/impact"),
        client.post(path + "/ask", json={"question": ""}),
        client.post(path + "/ask", content=b"{", headers={"Content-Type": "application/json"}),
        client.post("/api/import"),
        client.post("/api/connect", json={}),
    ):
        assert response.status_code == 422
        assert all(isinstance(e["loc"], list) and e["msg"] for e in response.json()["detail"])


def test_two_projects_preserve_scoped_inventory_edges_impact_and_evidence(client, application):
    bank, shop = (upload(client, fixture) for fixture in ("banking.sql", "ecommerce.sql"))
    assert bank["id"] != shop["id"]
    assert {p["id"] for p in client.get("/api/projects").json()} == {bank["id"], shop["id"]}

    for project, root, prefix in ((bank, "banking.account", "banking."), (shop, "shop.order", "shop.")):
        path = f"/api/projects/{project['id']}"
        saved = client.get(path).json()
        assert saved == project
        ids = {o["id"] for o in saved["objects"]}
        assert all({e["source"], e["target"]} <= ids for e in saved["edges"])
        assert saved["rules"] and all(rule["object"] in ids for rule in saved["rules"])
        impacted = client.get(path + "/impact", params={"object": root}).json()
        assert impacted and all(e["object"].startswith(prefix) for e in impacted)
        answer = client.post(path + "/ask", json={"question": "account order", "use_ai": False}).json()
        assert answer["mode"] == "Local evidence search"
        assert answer["evidence"] and {e["id"] for e in answer["evidence"]} <= ids

    # Read existing JSON rows through a fresh interpreter and app instance.
    result = subprocess.run(
        [sys.executable, "-c",
         "import json, sys; from fastapi.testclient import TestClient; "
         "from backend.main import app; "
         "print(json.dumps([TestClient(app, base_url='http://127.0.0.1').get('/api/projects/' + p).json() for p in sys.argv[1:]]))",
         bank["id"], shop["id"]],
        env={**os.environ, "DATAVION_DATA": str(application.state.services.ingestion.config.data_directory)},
        capture_output=True, text=True, check=True, timeout=20,
    )
    assert json.loads(result.stdout) == [bank, shop]
    assert client.delete(f"/api/projects/{bank['id']}").status_code == 200
    assert client.get(f"/api/projects/{bank['id']}").status_code == 404
    assert client.get(f"/api/projects/{shop['id']}").json() == shop


def test_existing_json_project_and_invalid_stored_json(application):
    stored = {"objects": [], "edges": [], "rules": [], "warnings": []}
    with application.state.services.projects.repository.connection() as database:
        database.executemany(
            "INSERT INTO projects VALUES (?, ?, ?, ?)",
            [("existing", "Synthetic legacy", 1.0, json.dumps(stored)),
             ("invalid", "Synthetic invalid", 2.0, "{")],
        )
    with TestClient(application, base_url='http://127.0.0.1', raise_server_exceptions=False) as client:
        assert client.get("/api/projects/existing").json() == {
            "id": "existing", "name": "Synthetic legacy", **stored,
        }
        assert client.get("/api/projects/invalid").status_code == 500
