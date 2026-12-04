"""DV-203: synthetic Oracle schema-only SQL compatibility and safe rejects."""

import gzip
from pathlib import Path

import pytest

from backend.canonical import parse_canonical
from backend.config import Configuration, Limits
from backend.ingestion import read_file

FIXTURE = Path(__file__).parent / "fixtures" / "dv203_oracle.sql"


def parse(text: str):
    return parse_canonical(text, "oracle", Limits())


def test_oracle_uppercase_folding_and_preserved_quoted_case():
    sql = 'CREATE TABLE app.customers (id INTEGER); CREATE TABLE "App"."MiXeD" ("lowerCase" INTEGER);'
    parsed = parse(sql)
    assert parsed["dialect"] == "oracle"
    assert len(parsed["objects"]) == 2
    unquoted, quoted = parsed["objects"]
    assert (unquoted["identity"]["namespace"], unquoted["identity"]["name"]) == ("APP", "CUSTOMERS")
    assert (quoted["identity"]["namespace"], quoted["identity"]["name"]) == ("App", "MiXeD")
    assert unquoted["identity"]["dialect"] == "oracle"
    assert quoted["columns"][0]["name"]["value"] == "lowerCase"
    assert unquoted["id"] != quoted["id"]


def test_oracle_schema_only_inventory_links_and_evidence(tmp_path):
    source = tmp_path / "oracle.sql"
    original = FIXTURE.read_bytes()
    source.write_bytes(original)
    result = read_file(source, source.name, config=Configuration(tmp_path), dialect="oracle")
    assert result["dialect"] == "oracle"
    assert {o["identity"]["name"] for o in result["objects"]} == {
        "CUSTOMERS", "ORDERS", "ORDER_LOOKUP", "ORDER_IDS", "MiXeD"
    }
    assert {o["identity"]["kind"] for o in result["objects"]} == {"table", "view", "sequence"}
    assert any(edge["type"] == "foreign key" for edge in result["edges"])
    assert any(edge["type"] == "read" for edge in result["edges"])
    text = original.decode("utf-8")
    for obj in result["objects"]:
        span = obj["evidence"]["span"]
        assert span["document_id"] == result["source_document"]["id"]
        assert text[span["start_offset"]:span["end_offset"]] == obj["sql"]
        assert obj["identity"]["dialect"] == "oracle"


def test_oracle_plain_and_gzip_equal_and_api_persistence(tmp_path, client):
    original = FIXTURE.read_bytes()
    plain = tmp_path / "oracle.sql"
    packed = tmp_path / "oracle.sql.gz"
    plain.write_bytes(original)
    packed.write_bytes(gzip.compress(original))
    config = Configuration(tmp_path)
    one = read_file(plain, plain.name, config=config, dialect="oracle")
    two = read_file(packed, packed.name, config=config, dialect="oracle")
    assert one == two
    reply = client.post("/api/import?dialect=oracle",
                        files={"file": ("schema.sql.gz", packed.read_bytes())})
    assert reply.status_code == 200, reply.text
    project = reply.json()
    assert project["dialect"] == "oracle"
    assert len(project["objects"]) == 5
    assert client.get("/api/projects/" + project["id"]).json() == project


def test_slash_does_not_replay_previous_create(tmp_path):
    text = "CREATE TABLE APP.ONE (ID INTEGER);\n/\n/\nCREATE TABLE APP.TWO (ID INTEGER);\n/\n"
    path = tmp_path / "schema.sql"
    path.write_text(text)
    result = read_file(path, path.name, config=Configuration(tmp_path), dialect="oracle")
    assert [o["identity"]["name"] for o in result["objects"]] == ["ONE", "TWO"]
    assert not any(d["code"] == "duplicate_identity" for d in result["diagnostics"])


def test_slash_inside_literal_is_not_separator(tmp_path):
    text = "CREATE TABLE APP.NOTES (NOTE VARCHAR(80) DEFAULT 'first\n/\nthird');\n/\n"
    path = tmp_path / "notes.sql"
    path.write_text(text)
    result = read_file(path, path.name, config=Configuration(tmp_path), dialect="oracle")
    assert len(result["objects"]) == 1
    assert "first\n/\nthird" in result["objects"][0]["sql"]


def test_sqlplus_and_unsupported_oracle_objects_are_not_silently_claimed():
    result = parse("PROMPT hello; CREATE SYNONYM APP.X FOR APP.CUSTOMERS;")
    assert result["partial_analysis"]
    codes = {d["code"] for d in result["diagnostics"]}
    assert "unsupported_statement" in codes
    assert "unsupported_construct" in codes
    assert result["objects"] == []


@pytest.mark.parametrize("name", ["backup.dmp", "database.bak", "export.bacpac"])
def test_oracle_rejects_binary_backup_suffix(client, name):
    response = client.post("/api/import?dialect=oracle",
                           files={"file": (name, b"synthetic non-SQL archive")})
    assert response.status_code == 422
    assert "Unsupported format" in response.text


def test_oracle_dml_does_not_become_object():
    result = parse("CREATE TABLE APP.SAFE (ID INTEGER); INSERT INTO APP.SAFE VALUES (999);")
    assert [o["identity"]["name"] for o in result["objects"]] == ["SAFE"]
