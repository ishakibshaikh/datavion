"""DV-203 SQL Server: explicit bounded schema-only SQL compatibility."""

import gzip
from pathlib import Path

import pytest

from backend.canonical import parse_canonical
from backend.config import Configuration, Limits
from backend.errors import ImportRejected
from backend.ingestion import read_file

FIXTURE = Path(__file__).parent / "fixtures" / "dv203_sqlserver.sql"


def parse(text):
    return parse_canonical(text, "sqlserver", Limits())


def test_bracket_identifiers_and_sqlserver_identity_are_not_postgres_alias():
    text = "CREATE TABLE [dbo].[Case]]Name] ([Id] int);"
    result = parse(text)
    obj, = result["objects"]
    assert obj["identity"]["dialect"] == "sqlserver"
    assert obj["identity"]["namespace"] == "dbo"
    assert obj["identity"]["name"] == "Case]Name"
    assert obj["columns"][0]["name"] == "[Id]"
    assert obj["evidence"]["span"]["document_id"] == result["source_document"]["id"]
    assert not result["diagnostics"]


def test_go_batch_separators_keep_sqlserver_schema_objects_and_evidence(tmp_path):
    source = tmp_path / "sqlserver.sql"
    original = FIXTURE.read_bytes()
    source.write_bytes(original)
    result = read_file(source, source.name, dialect="sqlserver", config=Configuration(tmp_path))
    names = {o["identity"]["name"] for o in result["objects"]}
    assert {"Customers", "Orders", "OrderSummary", "GO Reference"} == names
    assert result["dialect"] == "sqlserver"
    assert all(o["identity"]["namespace"] == "sales" for o in result["objects"])
    assert any(edge["type"] == "foreign key" for edge in result["edges"])
    assert any(edge["type"] == "read" for edge in result["edges"])
    assert all("GO\n" not in o["sql"] for o in result["objects"])
    text = original.decode()
    for obj in result["objects"]:
        span = obj["evidence"]["span"]
        assert text[span["start_offset"]:span["end_offset"]] == obj["sql"]
        assert span["document_id"] == result["source_document"]["id"]


def test_sqlserver_gzip_matches_plain_and_is_persisted(client, tmp_path):
    data = FIXTURE.read_bytes()
    source = tmp_path / "schema.sql"
    compressed = tmp_path / "schema.sql.gz"
    source.write_bytes(data)
    compressed.write_bytes(gzip.compress(data))
    plain = read_file(source, source.name, dialect="sqlserver", config=Configuration(tmp_path))
    gz = read_file(compressed, compressed.name, dialect="sqlserver", config=Configuration(tmp_path))
    assert plain == gz
    response = client.post("/api/import?dialect=sqlserver",
                           files={"file": ("schema.sql.gz", compressed.read_bytes())})
    assert response.status_code == 200, response.text
    project = response.json()
    assert project["dialect"] == "sqlserver"
    assert len(project["objects"]) == 4
    assert client.get("/api/projects/" + project["id"]).json() == project


def test_go_inside_multiline_string_is_not_a_batch_separator():
    text = "CREATE TABLE [dbo].[Messages] ([Note] NVARCHAR(80) DEFAULT 'line1\nGO\nline3');\nGO\n"
    result = parse(text)
    assert len(result["objects"]) == 1
    assert "line1\nGO\nline3" in result["objects"][0]["sql"]


@pytest.mark.parametrize("line", ["GO 2\n", "GO 0\n", "go 100\r\n"])
def test_sqlserver_go_repetition_is_rejected_without_persistence(client, line):
    response = client.post("/api/import?dialect=sqlserver",
                           files={"file": ("schema.sql", ("CREATE TABLE dbo.x(id int);\n" + line).encode())})
    assert response.status_code == 422
    assert "GO repetition" in response.text
    assert client.get("/api/projects").json() == []


def test_sqlserver_import_does_not_execute_dml_or_treat_literals_as_tables(tmp_path):
    sql = ("CREATE TABLE [dbo].[Accounts] ([id] int);\nGO\n"
           "INSERT INTO [dbo].[Accounts] VALUES (1);\nGO\n"
           "CREATE VIEW [dbo].[Safe] AS SELECT 'FROM imaginary' AS message;\nGO\n")
    source = tmp_path / "no-data.sql"
    source.write_text(sql)
    result = read_file(source, source.name, dialect="sqlserver", config=Configuration(tmp_path))
    assert {o["identity"]["name"] for o in result["objects"]} == {"Accounts", "Safe"}
    assert not result["edges"]


def test_sqlserver_explicit_format_rejects_binary_archive(client):
    response = client.post("/api/import?dialect=sqlserver",
                           files={"file": ("db.bak", b"not a SQL script")})
    assert response.status_code == 422
    assert "Unsupported format" in response.text
