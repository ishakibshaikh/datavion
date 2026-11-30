"""File adapter boundaries exercised with synthetic input."""

import gzip

import pytest

from backend.config import Configuration, Limits
from backend.errors import ImportRejected, LimitExceeded
from backend.ingestion import FILE_ADAPTERS, SUPPORTED_SUFFIXES, read_file

SQL = b"CREATE TABLE inventory(id int);\r\n"


def test_adapter_suffixes_are_unique():
    assert len(SUPPORTED_SUFFIXES) == len(set(SUPPORTED_SUFFIXES))
    assert {suffix for item in FILE_ADAPTERS if item.sql_dialect for suffix in item.suffixes} == {".sql", ".sql.gz"}


@pytest.mark.parametrize("dialect", [None, "postgresql", "mysql"])
def test_multimember_gzip_matches_plain_input(tmp_path, dialect):
    plain = tmp_path / "seed.sql"
    archive = tmp_path / "seed.sql.gz"
    # Split both a SQL token and a multibyte character across gzip members.
    content = SQL + "CREATE TABLE café(id int);".encode()
    split = content.index(b"\xc3") + 1
    plain.write_bytes(content)
    archive.write_bytes(gzip.compress(content[:9]) + gzip.compress(content[9:split]) + gzip.compress(content[split:]))
    config = Configuration(tmp_path)
    expected = read_file(plain, plain.name, config=config, dialect=dialect)
    actual = read_file(archive, archive.name, config=config, dialect=dialect)
    assert expected == actual
    assert actual["objects"][0]["name"] == "inventory"


@pytest.mark.parametrize("dialect", [None, "postgresql"])
def test_expanded_limit_is_cumulative_across_members(tmp_path, dialect):
    archive = tmp_path / "seed.sql.gz"
    archive.write_bytes(gzip.compress(SQL[:12]) + gzip.compress(SQL[12:]))
    exact = Configuration(tmp_path, limits=Limits(expanded_bytes=len(SQL)))
    too_small = Configuration(tmp_path, limits=Limits(expanded_bytes=len(SQL) - 1))
    assert read_file(archive, archive.name, config=exact, dialect=dialect)["objects"]
    with pytest.raises(LimitExceeded):
        read_file(archive, archive.name, config=too_small, dialect=dialect)


@pytest.mark.parametrize("dialect", [None, "postgresql"])
@pytest.mark.parametrize("damage", ["truncated", "checksum"])
def test_gzip_integrity_failure_never_persists_a_project(client, dialect, damage):
    content = gzip.compress(SQL)
    damaged = content[:-2] if damage == "truncated" else content[:-8] + bytes([content[-8] ^ 1]) + content[-7:]
    response = client.post(
        "/api/import", params={"dialect": dialect} if dialect else {},
        files={"file": ("seed.sql.gz", damaged)},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "Invalid gzip file."
    assert client.get("/api/projects").json() == []


@pytest.mark.parametrize(("name", "body"), [
    ("seed.sql", b"PK\x03\x04" + SQL),
    ("seed.sql", b"\x7fELF" + SQL),
    ("seed.sql.gz", SQL),
    ("seed.db", SQL),
])
def test_inconsistent_signature_fails_before_parsing(tmp_path, name, body):
    source = tmp_path / name
    source.write_bytes(body)

    def unexpected_parser(*args, **kwargs):
        pytest.fail("Inconsistent input reached the parser")

    with pytest.raises(ImportRejected):
        read_file(source, name, config=Configuration(tmp_path), parser=unexpected_parser)
