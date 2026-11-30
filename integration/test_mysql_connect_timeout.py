"""Test the actual PyMySQL TCP timeout with a disposable CI loopback rule."""

import os
from time import monotonic

from fastapi.testclient import TestClient

from backend.config import Configuration, Limits
from backend.main import create_app


def test_mysql_tcp_timeout(tmp_path):
    request = {"engine": "mysql", "host": "127.0.0.1", "port": int(os.environ["DV_MYSQL_TEST_PORT"]),
               "database": "datavion_fixture", "user": "dv_metadata_reader", "password": "synthetic-ci-reader"}
    app = create_app(Configuration(tmp_path, limits=Limits(connect_seconds=2)))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        started = monotonic()
        response = client.post("/api/connect", json=request)
        elapsed = monotonic() - started
        assert response.status_code == 422
        assert request["password"] not in response.text
        assert 1.5 <= elapsed < 5
        assert client.get("/api/projects").json() == []
        print(f"MySQL TCP connect timeout returned after {elapsed:.3f}s")
