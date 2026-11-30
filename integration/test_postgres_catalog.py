"""Live regression for PostgreSQL server cursors and restricted catalog access."""

import gc
import json
import os
import socket
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep

import psycopg
from fastapi.testclient import TestClient

from backend.config import Configuration, Limits
from backend.main import create_app
from backend.security import pg_destinations
import backend.postgres as postgres_connector
from integration.connector_metrics import ConnectorMetrics

DATABASE = "datavion_fixture"
READER = "dv_metadata_reader"
READER_PASSWORD = "synthetic-ci-reader"


def test_restricted_loopback_catalog_import(tmp_path, monkeypatch):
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
        for index in range(24):
            query = psycopg.sql.SQL(
                'CREATE TABLE fixtures.{} (id int PRIMARY KEY, item_id int REFERENCES fixtures."Inventory"(id))'
            )
            owner.execute(query.format(psycopg.sql.Identifier(f"catalog_item_{index:02d}")))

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
        path = tmp_path / "projects.sqlite"
        before = path.stat().st_size
        with monkeypatch.context() as patch:
            metrics = ConnectorMetrics(patch, psycopg, postgres_connector, "map_catalog")
            tracemalloc.start()
            try:
                for _ in range(5):
                    key = client.post("/api/import-jobs").json()["id"]
                    metrics.begin()
                    saved = client.post("/api/connect", params={"job_id": key}, json={**request, "metadata_format": "canonical"})
                    metrics.end()
                    assert saved.status_code == 200
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
        metrics.report("PostgreSQL", before, path.stat().st_size, peak)
        terminal = client.get("/api/import-jobs/" + key).json()
        assert client.delete("/api/import-jobs/" + key).json()["project_id"] == terminal["project_id"]
        assert client.get("/api/projects/" + terminal["project_id"]).status_code == 200
        print(f"PostgreSQL canonical project: "
              f"{len(result['objects'])} objects; {terminal['catalog_rows']} rows; "
              f"{len(json.dumps(result).encode('utf-8'))} project JSON bytes")


    constrained = create_app(Configuration(tmp_path / "limited", limits=Limits(objects=1)))
    with TestClient(constrained, base_url="http://127.0.0.1") as client:
        limited = client.post("/api/connect", json={**request, "metadata_format": "canonical"})
        assert limited.status_code == 422
        assert "object limit" in limited.json()["detail"]
        assert client.get("/api/projects").json() == []


def test_verified_tls_pinned_to_approved_address(tmp_path, monkeypatch):
    port = int(os.environ["DV_PG_TEST_PORT"])
    address = os.environ["DV_PG_TLS_ADDRESS"]
    good_host, wrong_host = "catalog.fixture.invalid", "wrong.fixture.invalid"
    ca = os.environ["DV_PG_TLS_CERT"]
    with psycopg.connect(host="127.0.0.1", port=port, dbname=DATABASE, user="postgres",
                         password="synthetic-ci-bootstrap", connect_timeout=5) as owner:
        owner.execute("CREATE SCHEMA tls_fixture")
        owner.execute("CREATE TABLE tls_fixture.catalog_only(id int)")
        owner.execute("CREATE ROLE dv_tls_reader LOGIN PASSWORD 'synthetic-tls-reader'")
        owner.execute("GRANT USAGE ON SCHEMA tls_fixture TO dv_tls_reader")

    deadline = monotonic() + 15
    while True:
        try:
            with psycopg.connect(host=good_host, hostaddr=address, dbname=DATABASE, user="dv_tls_reader",
                                 password="synthetic-tls-reader", sslmode="verify-full", sslrootcert=ca,
                                 connect_timeout=2) as reader:
                assert reader.execute("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()").fetchone() == (True,)
            break
        except psycopg.OperationalError:
            if monotonic() >= deadline:
                raise
            sleep(0.25)

    monkeypatch.setenv("PGSSLROOTCERT", ca)
    destinations = pg_destinations(f"{good_host}={address},{wrong_host}={address}")
    app = create_app(Configuration(tmp_path, postgres_destinations=destinations))
    request = {"host": good_host, "database": DATABASE, "user": "dv_tls_reader",
               "password": "synthetic-tls-reader", "schema_name": "tls_fixture", "metadata_format": "canonical"}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        accepted = client.post("/api/connect", json=request)
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["objects"][0]["identity"]["name"] == "catalog_only"
        mismatch = client.post("/api/connect", json={**request, "host": wrong_host})
        assert mismatch.status_code == 422
        prohibited = client.post("/api/connect", json={**request, "host": "unapproved.fixture.invalid"})
        assert prohibited.status_code == 422
        monkeypatch.setenv("PGSSLROOTCERT", os.environ["DV_PG_TLS_UNTRUSTED"])
        untrusted = client.post("/api/connect", json=request)
        assert untrusted.status_code == 422
        assert all(request["password"] not in reply.text for reply in (mismatch, prohibited, untrusted))
        assert len(client.get("/api/projects").json()) == 1
    print("PostgreSQL verify-full accepted the trusted pinned destination and rejected mismatch and untrusted CA.")


def test_postgres_catalog_uses_server_statement_timeout(tmp_path, monkeypatch):
    port = int(os.environ["DV_PG_TEST_PORT"])
    with psycopg.connect(host="127.0.0.1", port=port, dbname=DATABASE, user="postgres",
                         password="synthetic-ci-bootstrap", connect_timeout=5) as owner:
        owner.execute("CREATE ROLE dv_timeout_reader LOGIN PASSWORD 'synthetic-timeout-reader'")
    app = create_app(Configuration(tmp_path, limits=Limits(connect_statement_ms=250)))

    def blocked_catalog(_request, rows, _limits, _deadline):
        # Exercise the real driver and server timeout through the catalog cursor.
        list(rows("SELECT pg_catalog.pg_sleep(%s)", 2))
        raise AssertionError("Server did not interrupt a statement over its budget")

    monkeypatch.setattr(postgres_connector, "map_catalog", blocked_catalog)
    request = {"host": "127.0.0.1", "port": port, "database": DATABASE, "user": "dv_timeout_reader",
               "password": "synthetic-timeout-reader", "schema_name": "fixtures", "metadata_format": "canonical"}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        started = monotonic()
        response = client.post("/api/connect", json=request)
        elapsed = monotonic() - started
        assert response.status_code == 422
        assert 0.15 <= elapsed < 1.8
        assert client.get("/api/projects").json() == []
        print(f"PostgreSQL catalog statement rejected after {elapsed:.3f}s with 250ms server timeout")


def test_postgres_stalled_handshake_has_driver_timeout(tmp_path):
    app = create_app(Configuration(tmp_path, limits=Limits(connect_seconds=2)))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(6)

        def wait_for_transport_close():
            with listener.accept()[0] as peer:
                peer.settimeout(6)
                while peer.recv(4096):
                    pass

        with ThreadPoolExecutor(max_workers=1) as pool:
            closed = pool.submit(wait_for_transport_close)
            with TestClient(app, base_url="http://127.0.0.1") as client:
                started = monotonic()
                response = client.post("/api/connect", json={
                    "host": "127.0.0.1", "port": listener.getsockname()[1], "database": DATABASE,
                    "user": READER, "password": READER_PASSWORD,
                })
                elapsed = monotonic() - started
                assert response.status_code == 422
                assert 1.5 <= elapsed < 6 and READER_PASSWORD not in response.text
                assert client.get("/api/projects").json() == []
                # Psycopg can retain the failed handshake until cyclic garbage collection.
                # Record response timeout separately from resource release.
                released_on_return = closed.done()
                gc.collect()
                closed.result(timeout=6)
                print(f"PostgreSQL stalled handshake returned after {elapsed:.3f}s; "
                      f"transport closed on return={released_on_return}, closed after collection=True")


def test_postgres_live_catalog_cancellation_waits_for_query_boundary(tmp_path, monkeypatch):
    port = int(os.environ["DV_PG_TEST_PORT"])
    app = create_app(Configuration(tmp_path, limits=Limits(connect_statement_ms=1200)))
    entered = Event()

    def delayed_catalog(_request, rows, _limits, _deadline):
        entered.set()
        list(rows("SELECT pg_catalog.pg_sleep(%s)", 4))
        raise AssertionError("PostgreSQL catalog query continued beyond the timeout")

    monkeypatch.setattr(postgres_connector, "map_catalog", delayed_catalog)
    request = {"host": "127.0.0.1", "port": port, "database": DATABASE, "user": READER,
               "password": READER_PASSWORD, "schema_name": "fixtures", "metadata_format": "canonical"}
    with TestClient(app, base_url="http://127.0.0.1") as client, ThreadPoolExecutor(max_workers=1) as pool:
        job_id = client.post("/api/import-jobs").json()["id"]
        job_path = "/api/import-jobs/" + job_id
        started = monotonic()
        pending = pool.submit(client.post, "/api/connect", params={"job_id": job_id}, json=request)
        assert entered.wait(5)
        with psycopg.connect(host="127.0.0.1", port=port, dbname=DATABASE, user="postgres",
                             password="synthetic-ci-bootstrap", autocommit=True, connect_timeout=2) as monitor:
            observed = monotonic() + 2
            while monitor.execute("SELECT count(*) FROM pg_stat_activity "
                                  "WHERE usename=%s AND wait_event='PgSleep'", (READER,)).fetchone()[0] == 0:
                assert monotonic() < observed, "Catalogue query did not enter PostgreSQL PgSleep"
                sleep(0.01)
        assert client.delete(job_path).json()["state"] == "cancelling"
        response = pending.result(timeout=6)
        elapsed = monotonic() - started
        assert response.status_code == 409 and READER_PASSWORD not in response.text
        assert 0 < elapsed < 5
        assert client.get(job_path).json()["state"] == "cancelled"
        assert client.get("/api/projects").json() == []
        print(f"PostgreSQL live catalog cancellation and cleanup after {elapsed:.3f}s")
