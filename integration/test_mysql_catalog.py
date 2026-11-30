"""Live isolated MySQL canonical metadata and restricted-account regression."""

import json
import os
import socket
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from threading import Event
from time import monotonic

import pymysql

import backend.mysql as mysql_connector
from integration.connector_metrics import ConnectorMetrics
from fastapi.testclient import TestClient

from backend.config import Configuration, Limits
from backend.main import create_app

DATABASE = "datavion_fixture"
READER = "dv_metadata_reader"
PASSWORD = "synthetic-ci-reader"


def test_mysql_84_catalog(tmp_path, monkeypatch):
    port = int(os.environ["DV_MYSQL_TEST_PORT"])
    assert version("PyMySQL") == "1.2.4"
    with pymysql.connect(host="127.0.0.1", port=port, user=READER, password=PASSWORD,
                         connect_timeout=5, read_timeout=5, ssl_disabled=True) as conn:
        with conn.cursor() as cursor:
            cursor.execute("SHOW GRANTS")
            grants = [row[0].split(" ON ")[0] for row in cursor]
            assert not any(word in grant for grant in grants for word in ("SELECT", "INSERT", "UPDATE", "DELETE", "ALL"))
            cursor.execute("SELECT VERSION(), @@lower_case_table_names")
            server, case_mode = cursor.fetchone()
            assert server.split("-")[0] == "8.4.13" and case_mode == 0
    print(f"MySQL {server}, PyMySQL {version('PyMySQL')}, lower_case_table_names={case_mode}")

    request = {"engine": "mysql", "host": "localhost", "port": port,
               "database": DATABASE, "user": READER, "password": PASSWORD}
    app = create_app(Configuration(tmp_path))
    path = tmp_path / "projects.sqlite"
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/api/projects").json() == []
        before = path.stat().st_size
        with monkeypatch.context() as patch:
            metrics = ConnectorMetrics(patch, pymysql, mysql_connector, "map_mysql_catalog")
            tracemalloc.start()
            try:
                for _ in range(5):
                    key = client.post("/api/import-jobs").json()["id"]
                    metrics.begin()
                    response = client.post("/api/connect", params={"job_id": key}, json=request)
                    metrics.end()
                    assert response.status_code == 200, response.text
                    assert PASSWORD not in response.text
                    project = response.json()
                    status = client.get("/api/import-jobs/" + key).json()
                    assert status["state"] == "completed_with_limitations" and status["catalog_rows"] > 10
                    assert status["project_id"] == project["id"]
                    assert client.get("/api/projects/" + project["id"]).json() == project
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
        metrics.report("MySQL", before, path.stat().st_size, peak)
        assert project["server_version"] == server and project["mysql_identifier_case_mode"] == "0"
        assert project["dialect"] == "mysql" and project["metadata_schema_version"] == 1
        objects = {obj["identity"]["name"]: obj for obj in project["objects"]}
        table = objects["Inventory"]
        assert table["identity"]["namespace"] == DATABASE
        assert table["display_name"] == "`datavion_fixture`.`Inventory`"
        assert objects["Summary"]["kind"] == "view"
        partial = objects["DescribeInventory"]
        assert partial["kind"] == "procedure" and not partial["attributes"]["definition_available"]
        assert "NormalizeScore" not in objects
        assert any("routine definition(s) were unavailable" in item["message"] for item in project["diagnostics"])
        visible = client.post("/api/connect", json={
            **request, "user": "dv_routine_reader", "password": "synthetic-ci-routine",
        })
        assert visible.status_code == 200, visible.text
        catalog = visible.json()
        definitions = {obj["identity"]["name"]: obj for obj in catalog["objects"]}
        procedure = definitions["DescribeInventory"]
        function = definitions["ScorePlus"]
        trigger = definitions["NormalizeScore"]
        assert procedure["id"] == partial["id"]
        assert procedure["kind"] == "procedure" and procedure["attributes"]["definition_available"]
        assert [(p["position"], p["mode"], p["name"], p["type"])
                for p in procedure["attributes"]["parameters"]] == [
            (1, "IN", "requested_id", "int"), (2, "OUT", "note", "varchar(20)"),
        ]
        assert function["kind"] == "function" and function["attributes"]["return_type"]["type"] == "int"
        assert [p["name"] for p in function["attributes"]["parameters"]] == ["base_value", "increment_by"]
        assert trigger["attributes"] == {"timing": "BEFORE", "event": "INSERT"}
        assert any(e["source"] == trigger["id"] and e["target"] == definitions["Inventory"]["id"]
                   and e["type"] == "trigger_on" for e in catalog["edges"])
        assert objects["score_idx"]["attributes"]["columns"] == ["score"]
        cols = {col["name"]["value"]: col for col in table["column_metadata"]}
        assert cols["score"]["type"] == "int" and not cols["score"]["nullable"] and cols["score"]["default"] == "7"
        assert cols["doubled"]["generated"] and cols["id"]["auto_increment"]
        assert {c["kind"] for c in table["constraints"]} == {"primary_key", "unique", "foreign_key", "check"}
        fk = next(c for c in table["constraints"] if c["kind"] == "foreign_key")
        assert fk["referenced_object"] == table["id"] and fk["resolution"] == "resolved"
        assert fk["referenced_columns"][0]["value"] == "id"
        assert "span" not in fk["evidence"] and fk["evidence"]["level"] == "catalog"
        assert any(e["source"] == table["id"] and e["target"] == table["id"] for e in project["edges"])
        failed = client.post("/api/connect", json={**request, "password": "wrong-synthetic-password"})
        assert failed.status_code == 422 and "wrong-synthetic-password" not in failed.text
        remote = client.post("/api/connect", json={**request, "host": "db.fixture.invalid"})
        assert remote.status_code == 422 and "loopback" in remote.json()["detail"]
        assert client.delete("/api/import-jobs/" + key).json()["project_id"] == project["id"]
        assert client.get("/api/projects/" + project["id"]).status_code == 200
    print(f"MySQL canonical project: {len(project['objects'])} objects; "
          f"{status['catalog_rows']} rows; {len(json.dumps(project).encode('utf-8'))} project JSON bytes")

    limited = create_app(Configuration(tmp_path / "limited", limits=Limits(objects=1)))
    with TestClient(limited, base_url="http://127.0.0.1") as client:
        failed = client.post("/api/connect", json=request)
        assert failed.status_code == 422 and "object limit" in failed.json()["detail"]
        assert client.get("/api/projects").json() == []


def test_driver_handshake_read_timeout_and_cooperative_cancellation(tmp_path):
    accepted = Event()
    app = create_app(Configuration(tmp_path, limits=Limits(connect_seconds=2)))

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(5)
        port = listener.getsockname()[1]

        def wait_for_timeout():
            with listener.accept()[0] as peer:
                accepted.set()
                peer.settimeout(5)
                # Keep the connection stalled until the driver's handshake read times out.
                return peer.recv(1)

        with TestClient(app, base_url="http://127.0.0.1") as client, ThreadPoolExecutor(max_workers=2) as workers:
            peer = workers.submit(wait_for_timeout)
            key = client.post("/api/import-jobs").json()["id"]
            job = "/api/import-jobs/" + key
            start = monotonic()
            request = workers.submit(client.post, "/api/connect", params={"job_id": key}, json={
                "engine": "mysql", "host": "127.0.0.1", "port": port, "database": DATABASE,
                "user": READER, "password": PASSWORD,
            })
            assert accepted.wait(5)
            assert client.delete(job).json()["state"] == "cancelling"
            assert not request.done()
            response = request.result(timeout=5)
            elapsed = monotonic() - start
            assert response.status_code == 409 and PASSWORD not in response.text
            assert 1.5 <= elapsed <= 5
            assert peer.result(timeout=5) == b""
            assert client.get(job).json()["state"] == "cancelled"
            assert client.get("/api/projects").json() == []
            print(f"PyMySQL blocked handshake returned and closed after {elapsed:.3f}s")
