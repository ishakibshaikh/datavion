"""Live regression for PostgreSQL server cursors and restricted catalog access."""

import os
from time import monotonic

import psycopg
from fastapi.testclient import TestClient

from backend.config import Configuration, Limits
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
        owner.execute("CREATE SCHEMA alternate")
        owner.execute("CREATE TABLE alternate.target (id int PRIMARY KEY)")
        owner.execute('ALTER TABLE fixtures."Inventory" ADD COLUMN score int DEFAULT 7 CHECK (score > 0)')
        owner.execute('ALTER TABLE fixtures."Inventory" ADD COLUMN foreign_id int REFERENCES alternate.target(id)')
        owner.execute("CREATE SEQUENCE fixtures.serial_items")
        owner.execute('CREATE MATERIALIZED VIEW fixtures.rollup AS SELECT id FROM fixtures."Inventory" WITH NO DATA')
        owner.execute('CREATE INDEX inventory_score_idx ON fixtures."Inventory"(score)')
        owner.execute('ALTER TABLE fixtures."Inventory" ADD CONSTRAINT unique_score UNIQUE (id,score)')
        owner.execute('ALTER TABLE fixtures."Inventory" ADD COLUMN doubled int GENERATED ALWAYS AS (score*2) STORED')
        owner.execute("CREATE FUNCTION fixtures.describe(integer) RETURNS integer LANGUAGE sql AS 'SELECT 1'")
        owner.execute("CREATE FUNCTION fixtures.describe(text) RETURNS integer LANGUAGE sql AS 'SELECT 2'")
        owner.execute("CREATE FUNCTION fixtures.keep_row() RETURNS trigger LANGUAGE plpgsql AS 'BEGIN RETURN NEW; END'")
        owner.execute("CREATE PROCEDURE fixtures.no_operation() LANGUAGE plpgsql AS 'BEGIN NULL; END'")
        owner.execute('CREATE TRIGGER keep_inventory BEFORE INSERT ON fixtures."Inventory" '
                      'FOR EACH ROW EXECUTE FUNCTION fixtures.keep_row()')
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

        canonical = client.post("/api/connect", json={**request, "metadata_format": "canonical"})
        assert canonical.status_code == 200, canonical.text
        result = canonical.json()
        assert result["dialect"] == "postgresql" and result["metadata_schema_version"] == 1
        assert result["catalog_evidence"]["catalog"] == "pg_namespace"
        assert result["partial_analysis"]
        by_name = {obj["identity"]["name"]: obj for obj in result["objects"]}
        assert {"Inventory", "summary", "serial_items", "rollup", "inventory_score_idx",
                "no_operation", "keep_inventory"} <= set(by_name)
        overloads = [obj for obj in result["objects"] if obj["identity"]["name"] == "describe"]
        assert {tuple(obj["identity"]["signature"]) for obj in overloads} == {("integer",), ("text",)}
        assert len({obj["id"] for obj in overloads}) == 2
        assert by_name["rollup"]["kind"] == "materialized_view"
        assert by_name["inventory_score_idx"]["kind"] == "index"
        assert by_name["no_operation"]["kind"] == "procedure"
        assert by_name["keep_inventory"]["kind"] == "trigger"
        item = by_name["Inventory"]
        assert item["identity"] == {
            "dialect": "postgresql", "catalog": DATABASE, "namespace": "fixtures",
            "kind": "table", "name": "Inventory", "signature": [],
        }
        assert item["display_name"] == '"fixtures"."Inventory"'
        assert by_name["summary"]["kind"] == "view"
        assert by_name["serial_items"]["kind"] == "sequence"
        score = next(col for col in item["column_metadata"] if col["name"]["value"] == "score")
        assert score["default"] == "7" and score["nullable"] and score["type"] == "integer"
        assert {constraint["kind"] for constraint in item["constraints"]} == {"primary_key", "foreign_key", "check", "unique"}
        foreign_keys = [constraint for constraint in item["constraints"] if constraint["kind"] == "foreign_key"]
        resolved = next(fk for fk in foreign_keys if fk["resolution"] == "resolved")
        unresolved = next(fk for fk in foreign_keys if fk["resolution"] == "unresolved")
        assert resolved["referenced_object"] == item["id"]
        assert unresolved["referenced_object"] is None
        assert [part["value"] for part in unresolved["referenced_name"]] == ["alternate", "target"]
        assert "span" not in resolved["evidence"]
        assert resolved["evidence"]["catalog"] == "pg_constraint"
        by_edge = {(edge["source"], edge["target"], edge["type"]): edge for edge in result["edges"]}
        self_edge = by_edge[(item["id"], item["id"], "foreign_key")]
        assert self_edge["source_evidence"] == [resolved["evidence"]]
        assert (by_name["summary"]["id"], item["id"], "view_reads") in by_edge
        assert (by_name["rollup"]["id"], item["id"], "view_reads") in by_edge
        assert (by_name["inventory_score_idx"]["id"], item["id"], "index_on") in by_edge
        assert (by_name["keep_inventory"]["id"], by_name["keep_row"]["id"], "trigger_executes") in by_edge
        impact = client.get("/api/projects/" + result["id"] + "/impact", params={"object": item["id"]})
        assert impact.status_code == 200
        assert any(row["object"] == by_name["summary"]["id"] for row in impact.json())
        assert client.get("/api/projects/" + result["id"]).json() == result


    constrained = create_app(Configuration(tmp_path / "limited", limits=Limits(objects=1)))
    with TestClient(constrained, base_url="http://127.0.0.1") as client:
        limited = client.post("/api/connect", json={**request, "metadata_format": "canonical"})
        assert limited.status_code == 422
        assert "object limit" in limited.json()["detail"]
        assert client.get("/api/projects").json() == []
