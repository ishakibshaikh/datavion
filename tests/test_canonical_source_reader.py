"""Incremental canonical source decoding keeps original document coordinates."""

import gzip
from io import BytesIO

import pytest

from backend.canonical import parse_canonical
from backend.canonical_scanner import Source
from backend.config import Limits
from backend.errors import ImportRejected, LimitExceeded


@pytest.mark.parametrize("chunk_size", [1, 2, 3, 7, 65536])
@pytest.mark.parametrize("compressed", [False, True])
def test_boundaries_keep_exact_metadata(chunk_size, compressed):
    text = '-- prêt\r\nCREATE TABLE "Ångström" (id int);\r\nCREATE VIEW café AS SELECT id FROM "Ångström";\r\n'
    raw = text.encode("utf-8-sig")
    stream = gzip.GzipFile(fileobj=BytesIO(gzip.compress(raw[:5]) + gzip.compress(raw[5:]))) if compressed else BytesIO(raw)
    limits = Limits()
    with stream:
        got = parse_canonical(Source.from_binary(stream, limits, None, chunk_size=chunk_size), "postgresql", limits)
    assert got == parse_canonical(text, "postgresql", limits)
    span = got["objects"][0]["evidence"]["span"]
    assert span["start_offset"] == text.index("CREATE TABLE")
    assert (span["start_line"], span["start_column"]) == (2, 1)


@pytest.mark.parametrize("raw", [b"CREATE TABLE x(id int);\xc3", b"\x00", b"\xff"])
def test_invalid_input_is_rejected(raw):
    with pytest.raises(ImportRejected):
        Source.from_binary(BytesIO(raw), Limits(), None, chunk_size=1)


def test_exact_workload_byte_limit():
    raw = "\ufeffCREATE TABLE café(id int);".encode()
    accepted = Source.from_binary(BytesIO(raw), Limits(expanded_bytes=len(raw)), None, chunk_size=1)
    assert accepted.text == "CREATE TABLE café(id int);"
    with pytest.raises(LimitExceeded):
        Source.from_binary(BytesIO(raw), Limits(expanded_bytes=len(raw)-1), None, chunk_size=1)
