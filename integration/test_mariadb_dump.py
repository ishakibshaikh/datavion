"""Real MariaDB schema-only export compatibility, without a live Datavion connector."""

import gzip
import os
from pathlib import Path

import pytest

from backend.config import Configuration
from backend.ingestion import read_file


def test_real_mariadb_schema_only_dump_is_safe_and_conservative(tmp_path):
    dump = os.environ.get("DV_MARIADB_DUMP_FIXTURE")
    if not dump:
        pytest.skip("Disposable MariaDB dump path is not configured")
    source = Path(dump)
    sql = source.read_bytes()
    assert b"CREATE TABLE" in sql
    assert b"never-copy-this-synthetic-row" not in sql
    result = read_file(source, "mariadb.sql", config=Configuration(tmp_path), dialect="mariadb")
    assert result["dialect"] == "mariadb"
    objects = result["objects"]
    assert {"Customer", "Purchase"} <= {obj["identity"]["name"] for obj in objects}
    assert all(obj["identity"]["dialect"] == "mariadb" for obj in objects)
    assert all("never-copy-this-synthetic-row" not in obj["sql"] for obj in objects)
    assert any(edge["type"] == "foreign key" for edge in result["edges"])
    assert result["source_document"]["id"]
    assert all(obj["evidence"]["span"]["document_id"] == result["source_document"]["id"] for obj in objects)

    compressed = tmp_path / "mariadb.sql.gz"
    compressed.write_bytes(gzip.compress(sql))
    gzip_result = read_file(compressed, compressed.name, config=Configuration(tmp_path), dialect="mariadb")
    assert gzip_result == result


def test_real_mariadb_dump_is_rejected_without_explicit_dialect(tmp_path):
    dump = os.environ.get("DV_MARIADB_DUMP_FIXTURE")
    if not dump:
        pytest.skip("Disposable MariaDB dump path is not configured")
    # Generic legacy parsing is available for backward compatibility; this
    # test ensures that explicit MariaDB identity is never silently invented.
    generic = read_file(Path(dump), "mariadb.sql", config=Configuration(tmp_path))
    assert generic.get("dialect") != "mariadb"
