"""Cross-check bounded windows against the verified parser at arbitrary boundaries."""

from hashlib import sha256
from io import BytesIO

import pytest

from backend.canonical import CanonicalParser, parse_canonical
from backend.config import Limits
from backend.copy_stream import read_data_stream, restore_evidence
from backend.sql_boundaries import StatementWindows


FIXTURES = [
    ("postgresql", '-- α\r\nALTER TABLE "Îtem" ADD CHECK (id > 0);\r\n'
     '/* nested /* marker; */ comment */ CREATE TABLE "Îtem"(id integer);\r\n'
     "CREATE FUNCTION f() RETURNS text AS $tag$\r\nSELECT 'INSERT INTO t VALUES (1);';\n"
     "$tag$ LANGUAGE sql;\r\nCREATE VIEW joined AS SELECT id FROM \"Îtem\";"),
    ("mysql", "CREATE DATABASE fixture;\r\nUSE fixture;\nCREATE TABLE \x60a\x60\x60b\x60(id int);\r\n"
     "DELIMITER $$\r\nCREATE PROCEDURE one() BEGIN SELECT 'skip;'; SELECT 'escaped\\'quote'; END$$\r\n"
     "DELIMITER ;\n/*! code */\nCREATE VIEW preview AS SELECT id FROM \x60a\x60\x60b\x60;"),
    ("postgresql", "CREATE TABLE a(id int);\r\nCREATE TABLE b(id text DEFAULT 'unfinished"),
    ("postgresql", "CREATE TABLE a(id int);\n/* trailing /* nested */ comment"),
    ("postgresql", "CREATE TABLE a(id int);\nCREATE FUNCTION f() RETURNS text AS $end$ SELECT 1;"),
]


@pytest.mark.parametrize(("dialect", "text"), FIXTURES)
@pytest.mark.parametrize("chunk", [1, 3, 37, 256])
def test_window_boundaries_match_original_canonical_result(dialect, text, chunk):
    limits = Limits()
    reader = StatementWindows(dialect, limits, None)

    def frames():
        for start in range(0, len(text), chunk):
            yield from reader.feed(text[start:start + chunk])
        yield from reader.feed("", final=True)

    result = CanonicalParser(None, dialect, limits, None).read_windows(frames())
    digest = sha256(text.encode()).hexdigest()
    restore_evidence(result, [], [], digest, None)
    result["source_document"]["id"] = digest
    assert result == parse_canonical(text, dialect, limits)


@pytest.mark.parametrize(("dialect", "text"), FIXTURES)
def test_real_stream_matches_original_canonical_result(dialect, text):
    limits = Limits()
    assert read_data_stream(BytesIO(text.encode("utf-8-sig")), limits, None, dialect) == parse_canonical(
        text, dialect, limits,
    )
