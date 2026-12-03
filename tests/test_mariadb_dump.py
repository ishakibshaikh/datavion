"""DV-203 first slice: conservative, offline MariaDB schema-only SQL compatibility."""

import gzip
from pathlib import Path

import pytest

from backend.canonical import parse_canonical
from backend.config import Configuration, Limits
from backend.errors import ImportRejected
from backend.ingestion import read_file

FIXTURE = Path(__file__).parent / "fixtures" / "dv203_mariadb.sql"


def parse(sql: str):
    return parse_canonical(sql, "mariadb", Limits())


def test_mariadb_schema_only_inventory_dependencies_and_identity():
    result = parse(FIXTURE.read_text(encoding="utf-8"))
    objects = result["objects"]
    assert result["dialect"] == "mariadb"
    assert result["metadata_schema_version"] == 1
    assert result["mysql_identifier_case_mode"] == "unknown"
    assert len(objects) == 3
    assert {o["identity"]["name"] for o in objects} == {"Customer", "Purchase", "purchase_customers"}
    assert {o["identity"]["dialect"] for o in objects} == {"mariadb"}
    assert all(o["identity"]["namespace"] == "shop" for o in objects)
    assert any(edge["type"] == "foreign key" for edge in result["edges"])
    assert all(o["evidence"]["span"]["document_id"] == result["source_document"]["id"] for o in objects)


def test_mariadb_identity_is_not_alias_for_mysql_identity():
    source = "USE `db`; CREATE TABLE `items`(`id` int);"
    maria, mysql = parse(source), parse_canonical(source, "mysql", Limits())
    assert maria["objects"][0]["id"] != mysql["objects"][0]["id"]
    assert maria["objects"][0]["identity"]["dialect"] == "mariadb"


def test_mariadb_dump_file_and_gzip_are_equivalent(tmp_path):
    data = FIXTURE.read_bytes()
    plain, compressed = tmp_path / "shop.sql", tmp_path / "shop.sql.gz"
    plain.write_bytes(data)
    compressed.write_bytes(gzip.compress(data))
    config = Configuration(tmp_path)
    original = read_file(plain, plain.name, config=config, dialect="mariadb")
    zipped = read_file(compressed, compressed.name, config=config, dialect="mariadb")
    assert original == zipped
    assert len(zipped["objects"]) == 3


@pytest.mark.parametrize("comment", [
    "/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE */;",
    "/*M!100100 SET @mariadb_only=1 */;",
])
def test_mariadb_executable_comments_are_not_executed_or_interpreted(comment):
    output = parse(comment + "\nCREATE TABLE safe(id int);")
    assert len(output["objects"]) == 1
    assert output["objects"][0]["identity"]["name"] == "safe"
    assert output["partial_analysis"]
    assert any(d["code"] == "unsupported_executable_comment" for d in output["diagnostics"])


def test_mariadb_client_delimiter_routine_is_not_split_at_inner_semicolon():
    result = parse("DELIMITER //\nCREATE PROCEDURE `p`() BEGIN SELECT 1; SELECT 2; END//\n"
                   "DELIMITER ;\nCREATE TABLE `after`(id int);")
    assert {o["identity"]["name"] for o in result["objects"]} == {"p", "after"}
    assert "SELECT 1; SELECT 2;" in next(o["sql"] for o in result["objects"] if o["identity"]["name"] == "p")


def test_mariadb_explicit_api_import_and_non_sql_rejection(client, tmp_path):
    response = client.post("/api/import", params={"dialect": "mariadb"},
                           files={"file": ("shop.sql", FIXTURE.read_bytes())})
    assert response.status_code == 200, response.text
    project = response.json()
    assert project["dialect"] == "mariadb"
    assert len(project["objects"]) == 3
    assert client.get("/api/projects/" + project["id"]).json() == project
    unsupported = client.post("/api/import", params={"dialect": "mariadb"},
                              files={"file": ("other.sqlite", b"SQLite format 3\\x00")})
    assert unsupported.status_code == 422
    assert "Explicit dialect" in unsupported.text


def test_invalid_mariadb_dump_does_not_create_project(client):
    response = client.post("/api/import", params={"dialect": "mariadb"},
                           files={"file": ("bad.sql", b"CREATE TABLE unfinished (")})
    assert response.status_code == 422
    assert client.get("/api/projects").json() == []
