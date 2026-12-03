"""DV-203 SQLite extension: safe schema coverage and explicit unknowns."""

import sqlite3

import pytest

from backend.config import Configuration, Limits
from backend.errors import ImportRejected, LimitExceeded
from backend.ingestion import read_file


def make_database(path):
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE customer(id INTEGER PRIMARY KEY, note TEXT);
            CREATE UNIQUE INDEX customer_note ON customer(note);
            CREATE VIEW customer_list AS SELECT id FROM customer;
            CREATE TRIGGER customer_audit AFTER INSERT ON customer
              BEGIN UPDATE customer SET note = 'from trigger' WHERE id = NEW.id; END;
            INSERT INTO customer VALUES(1, 'never-copy-row-marker');
        """)


def test_sqlite_inventory_has_explicit_engine_and_preserves_legacy_objects(tmp_path):
    source = tmp_path / "example.sqlite"
    make_database(source)
    before = source.read_bytes()
    result = read_file(source, source.name, config=Configuration(tmp_path))
    assert result["dialect"] == "sqlite"
    assert result["partial_analysis"] is False
    assert result["diagnostics"] == []
    by_kind = {obj["kind"]: obj for obj in result["objects"]}
    assert {"table", "view", "index", "trigger"} <= by_kind.keys()
    assert by_kind["table"]["name"] == "customer"
    assert "never-copy-row-marker" not in str(result)
    assert source.read_bytes() == before


def test_virtual_table_is_diagnosed_and_shadow_tables_are_not_falsely_imported(tmp_path):
    source = tmp_path / "fts.sqlite3"
    with sqlite3.connect(source) as db:
        try:
            db.execute("CREATE VIRTUAL TABLE documents USING fts5(content)")
        except sqlite3.OperationalError:
            pytest.skip("SQLite FTS5 is not built into this test interpreter")
        db.execute("INSERT INTO documents(content) VALUES ('never-read-private-row')")
        db.execute("CREATE TABLE ordinary(id integer PRIMARY KEY)")
        db.commit()
    before = source.read_bytes()
    output = read_file(source, source.name, config=Configuration(tmp_path))
    assert output["dialect"] == "sqlite"
    assert output["partial_analysis"] is True
    assert [o["name"] for o in output["objects"]] == ["ordinary"]
    assert any(x["code"] == "unsupported_sqlite_virtual_table" for x in output["diagnostics"])
    assert all(d["dialect"] == "sqlite" and d["incomplete"] for d in output["diagnostics"])
    assert "never-read-private-row" not in str(output)
    assert source.read_bytes() == before


def test_sqlite_row_content_never_enters_saved_api_metadata(client, tmp_path):
    source = tmp_path / "private.db"
    make_database(source)
    response = client.post("/api/import", files={"file": ("private.db", source.read_bytes())})
    assert response.status_code == 200, response.text
    project = response.json()
    assert project["dialect"] == "sqlite"
    assert "never-copy-row-marker" not in response.text
    assert project["partial_analysis"] is False
    assert client.get("/api/projects/" + project["id"]).json() == project


def test_sqlite_schema_limit_rejects_without_partial_persistence(client, application, tmp_path):
    source = tmp_path / "many.sqlite"
    make_database(source)
    application.state.services.ingestion.config.limits = Limits(statements=1)
    response = client.post("/api/import", files={"file": ("many.sqlite", source.read_bytes())})
    assert response.status_code == 422
    assert "statement limit" in response.text
    assert client.get("/api/projects").json() == []


def test_sqlite_requires_valid_database_signature(tmp_path):
    source = tmp_path / "bad.sqlite"
    source.write_bytes(b"SQLite format 3\x00" + b"invalid-schema" * 30)
    with pytest.raises(ImportRejected, match="SQLite"):
        read_file(source, source.name, config=Configuration(tmp_path))
