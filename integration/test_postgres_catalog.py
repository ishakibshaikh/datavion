"""Live regression for PostgreSQL server cursors and restricted catalog access."""

import os
from time import monotonic

import psycopg
from fastapi.testclient import TestClient

from backend.config import Configuration
from backend.main import create_app

DATABASE = "datavion_fixture"
READER = "dv_metadata_reader"
READER_PASSWORD = "synthetic-ci-reader"


def test_restricted_loopback_catalog_import(tmp_path):
    port = int(os.environ["DV_PG_TEST_PORT"])
    options = {"host": "127.0.0.1", "port": port, "dbname": DATABASE, "connect_timeout": 5}
    # Only trusted test setup uses the temporary bootstrap account.
    with psycopg.connect(**options, user="postgres", password="synthetic-ci-bootstrap") as owner:
        version = owner.execute("SHOW server_version").fetchone()[0]
        print("PostgreSQL server:", version)
        assert version.split()[0] == "16.13"
        owner.execute("CREATE SCHEMA fixtures")
        owner.execute('CREATE TABLE fixtures."Inventory" (id int PRIMARY KEY, parent int REFERENCES fixtures."Inventory"(id))')
        owner.execute('CREATE VIEW fixtures.summary AS SELECT id FROM fixtures."Inventory"')
        owner.execute("CREATE ROLE dv_metadata_reader LOGIN PASSWORD 'synthetic-ci-reader'")
        owner.execute("GRANT USAGE ON SCHEMA fixtures TO dv_metadata_reader")

    with psycopg.connect(**options, user=READER, password=READER_PASSWORD) as reader:
        role = reader.execute(
            "SELECT rolsuper, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname = current_user"
        ).fetchone()
        assert role == (False, False, False)
        permissions = reader.execute(
            "SELECT has_table_privilege(%s, 'SELECT'), has_table_privilege(%s, 'INSERT')",
            ('fixtures."Inventory"', 'fixtures."Inventory"'),
        ).fetchone()
        assert permissions == (False, False)

    request = {"host": "127.0.0.1", "port": port, "database": DATABASE, "user": READER,
               "password": READER_PASSWORD, "schema_name": "fixtures"}
    app = create_app(Configuration(tmp_path))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        job_id = client.post("/api/import-jobs").json()["id"]
        start = monotonic()
        response = client.post("/api/connect", params={"job_id": job_id}, json=request)
        print(f"Single tracked import: {monotonic() - start:.3f} seconds")
        assert response.status_code == 200, response.text
        assert READER_PASSWORD not in response.text
        project = response.json()
        names = {obj["name"].lower() for obj in project["objects"]}
        assert any("inventory" in name for name in names)
        assert any("summary" in name for name in names)
        status = client.get("/api/import-jobs/" + job_id).json()
        assert status["state"] == "completed"
        assert status["catalog_rows"] >= 4
        assert status["project_id"] == project["id"]
        assert client.get("/api/projects/" + project["id"]).json() == project

        bad = {**request, "password": "wrong-synthetic-password"}
        failure = client.post("/api/connect", json=bad)
        assert failure.status_code == 422
        assert bad["password"] not in failure.text
        assert len(client.get("/api/projects").json()) == 1
