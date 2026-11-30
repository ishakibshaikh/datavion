"""Exercise a separately initialized MySQL case-insensitive server."""

import os

from fastapi.testclient import TestClient

from backend.config import Configuration
from backend.main import create_app


def test_case_mode_one_preserves_catalog_identity_and_resolves_foreign_key(tmp_path):
    request = {
        "engine": "mysql", "host": "127.0.0.1", "port": int(os.environ["DV_MYSQL_TEST_PORT"]),
        "database": "DATAVION_FIXTURE", "user": "dv_metadata_reader", "password": "synthetic-ci-reader",
    }
    with TestClient(create_app(Configuration(tmp_path)), base_url="http://127.0.0.1") as client:
        response = client.post("/api/connect", json=request)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["mysql_identifier_case_mode"] == "1"
        assert result["server_version"].split("-")[0] == "8.4.13"
        table = next(obj for obj in result["objects"] if obj["identity"]["name"] == "inventory")
        assert table["identity"]["namespace"] == "datavion_fixture"
        assert table["display_name"] == "`datavion_fixture`.`inventory`"
        fk = next(c for c in table["constraints"] if c["kind"] == "foreign_key")
        assert fk["resolution"] == "resolved"
        assert fk["referenced_object"] == table["id"]
        print("MySQL 8.4.13 lower_case_table_names=1 resolved the canonical self-reference.")
