"""Recorded COPY data is skipped before canonical parsing and never persisted."""

import gzip
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic
from hashlib import sha256
from io import BytesIO

import pytest

from backend import copy_stream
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


def test_cancel_during_copy_aborts_before_persistence_and_removes_staging(client, application, monkeypatch):
    entered, release = Event(), Event()
    service = application.state.services.ingestion
    original_read = service.read
    original_checkpoint = copy_stream.checkpoint
    staged = []
    decoded_bytes = 0

    def observe_read(path, *args, **kwargs):
        staged.append(path)
        return original_read(path, *args, **kwargs)

    def pause_during_copy(*, processed):
        nonlocal decoded_bytes
        original_checkpoint(processed=processed)
        decoded_bytes += processed
        if decoded_bytes >= 1 << 20 and not entered.is_set():
            entered.set()
            assert release.wait(5)

    monkeypatch.setattr(service, "read", observe_read)
    monkeypatch.setattr(copy_stream, "checkpoint", pause_during_copy)
    key = client.post("/api/import-jobs").json()["id"]
    uri = "/api/import-jobs/" + key
    body = HEADER + (b"x" * 4095 + b"\n") * 2304 + FOOTER
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(client.post, "/api/import", params={"dialect": "postgresql", "job_id": key},
                              files={"file": ("fixture.sql.gz", gzip.compress(body))})
        try:
            assert entered.wait(5)
            assert staged[0].exists()
            assert client.get(uri).json()["bytes_processed"] >= 1 << 20
            started = monotonic()
            assert client.delete(uri).json()["state"] == "cancelling"
        finally:
            release.set()
        assert pending.result(timeout=5).status_code == 409
        print(f"Tracked COPY cancellation and cleanup: {monotonic() - started:.4f} seconds")
    assert not staged[0].exists()
    assert client.get(uri).json()["state"] == "cancelled"
    assert client.get("/api/projects").json() == []


def test_quoted_qualified_copy_upload(client):
    header = ('CREATE SCHEMA "Mixed";\r\nCREATE TABLE "Mixed"."Stock" ("Key" text);\r\n'
              'COPY "Mixed"."Stock" ("Key") FROM stdin;\r\n').encode()
    row = ("é" + "x" * 4094 + "\r\n").encode()
    footer = b'\\.\r\nALTER TABLE "Mixed"."Stock" ADD CHECK ("Key" <> \'\');\r\n'
    raw = header + row * 2300 + footer
    assert len(raw) > 8 << 20
    response = client.post("/api/import", params={"dialect": "postgresql"},
                           files={"file": ("qualified.sql.gz", gzip.compress(raw))})
    assert response.status_code == 200, response.text[:1000]
    result = response.json()
    assert result["source_document"]["id"] == sha256(raw).hexdigest()
    span = result["objects"][0]["constraints"][0]["evidence"]["span"]
    assert span["start_offset"] == raw.decode().index("CHECK")
    assert span["start_line"] == 2305


def test_multiline_quoted_copy_matches_canonical_spans():
    sql = ('CREATE TABLE "Wide" ("I" text);\r\n'
           'COPY "Wide"\r\n   ("I")\r\nFROM stdin;\r\n'
           'é\r\n\\.\r\nALTER TABLE "Wide" ADD CHECK ("I" <> \'\');\r\n')
    raw = sql.encode()
    assert read_postgres_copy_stream(BytesIO(raw), Limits(), None) == parse_canonical(sql, "postgresql", Limits())


def test_unsupported_copy_csv_cannot_swallow_following_sql():
    sql = 'CREATE TABLE t(i text);\nCOPY t FROM stdin WITH (FORMAT csv);\nCREATE TABLE second(i int);\n'
    with pytest.raises(ImportRejected, match="Unsupported PostgreSQL COPY"):
        read_postgres_copy_stream(BytesIO(sql.encode()), Limits(), None)


@pytest.mark.parametrize("header", [
    "CREATE TABLE t(i text); COPY t FROM STDIN;",
    "/* preceding comment */ COPY t FROM STDIN;",
    "COPY t FROM /* embedded comment */ STDIN;",
])
def test_unrecognized_copy_header_cannot_expose_rows_as_schema(header):
    sql = f"{header}\nCREATE TABLE row_content(i int);\n\\.\n"
    with pytest.raises(ImportRejected, match="Unsupported PostgreSQL COPY FROM STDIN"):
        read_postgres_copy_stream(BytesIO(sql.encode()), Limits(), None)


def test_copy_from_named_file_keeps_canonical_diagnostic():
    sql = "COPY t FROM 'name FROM STDIN.txt';\nCREATE TABLE t(i text);\n"
    assert read_postgres_copy_stream(BytesIO(sql.encode()), Limits(), None) == parse_canonical(
        sql, "postgresql", Limits(),
    )


def test_copy_expanded_and_retained_limits_use_distinct_byte_counts(monkeypatch):
    retained = HEADER + FOOTER
    raw = HEADER + "é\r\n".encode() * 20 + FOOTER
    monkeypatch.setattr(copy_stream, "SOURCE_BYTES", len(retained))
    result = read_postgres_copy_stream(BytesIO(raw), Limits(expanded_bytes=len(raw)), None)
    assert result["source_document"]["id"] == sha256(raw).hexdigest()
    span = result["objects"][0]["constraints"][0]["evidence"]["span"]
    decoded = raw.decode()
    first = decoded.index("CONSTRAINT")
    last = decoded.index(");", first) + 1
    assert (span["start_offset"], span["end_offset"]) == (first, last)
    assert (span["start_line"], span["end_line"]) == (24, 24)
    assert (span["start_column"], span["end_column"]) == (27, 27 + last - first)
    with pytest.raises(LimitExceeded, match="Expanded SQL"):
        read_postgres_copy_stream(BytesIO(raw), Limits(expanded_bytes=len(raw) - 1), None)
    monkeypatch.setattr(copy_stream, "SOURCE_BYTES", len(retained) - 1)
    with pytest.raises(LimitExceeded, match="Canonical SQL"):
        read_postgres_copy_stream(BytesIO(raw), Limits(), None)
