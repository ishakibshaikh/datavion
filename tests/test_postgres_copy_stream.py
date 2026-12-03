"""Recorded COPY data is skipped before canonical parsing and never persisted."""

import gzip
from hashlib import sha256
from io import BytesIO

import pytest

from backend.canonical import parse_canonical
from backend.config import Limits
from backend.copy_stream import read_postgres_copy_stream
from backend.errors import ImportRejected, LimitExceeded

HEADER = b"CREATE TABLE inventory(id text);\r\nCOPY inventory (id) FROM stdin;\r\n"
FOOTER = b"\\.\r\nALTER TABLE inventory ADD CONSTRAINT content CHECK (id <> '');\r\n"


def test_streamed_copy_has_exact_small_fixture_equivalence():
    raw = HEADER + "prêt\r\nun autre\r\n".encode() + FOOTER
    assert read_postgres_copy_stream(BytesIO(raw), Limits(), None) == parse_canonical(
        raw.decode(), "postgresql", Limits(),
    )


@pytest.mark.parametrize("compressed", [False, True])
def test_large_copy_upload_persists_exact_evidence(client, compressed):
    # Generate over 8 MiB without a committed fixture or business records.
    row = ("é" + "x" * 4094 + "\r\n").encode()
    count = 2300
    body = HEADER + row * count + FOOTER
    assert len(body) > 8 << 20
    payload = gzip.compress(body) if compressed else body
    filename = "large.sql.gz" if compressed else "large.sql"
    response = client.post("/api/import", params={"dialect": "postgresql"}, files={"file": (filename, payload)})
    assert response.status_code == 200, response.text[:1000]
    project = response.json()
    document = body.decode()
    assert project["source_document"]["id"] == sha256(body).hexdigest()
    constraint = project["objects"][0]["constraints"][0]
    span = constraint["evidence"]["span"]
    assert span["start_offset"] == document.index("CONSTRAINT")
    assert (span["start_line"], span["start_column"]) == (count + 4, 27)
    assert constraint["kind"] == "check"
    assert "x" * 200 not in response.text
    assert client.get("/api/projects/" + project["id"]).json() == project


def test_copy_in_dollar_body_is_not_a_top_level_copy():
    sql = ("CREATE FUNCTION fixture() RETURNS text AS $$\nCOPY inventory FROM stdin;\n"
           "\\.\n$$ LANGUAGE sql;\nCREATE TABLE t(id int);")
    assert read_postgres_copy_stream(BytesIO(sql.encode()), Limits(), None) == parse_canonical(
        sql, "postgresql", Limits(),
    )


def test_copy_limits_and_missing_terminator():
    raw = HEADER + b"x" * (192 << 10) + b"\n"
    with pytest.raises(LimitExceeded):
        read_postgres_copy_stream(BytesIO(raw), Limits(expanded_bytes=1024), None)
    with pytest.raises(ImportRejected, match="Unterminated"):
        read_postgres_copy_stream(BytesIO(raw), Limits(), None)
