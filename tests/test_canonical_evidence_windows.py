"""Deferred catalog-independent evidence retains original coordinates."""

from backend.canonical import parse_canonical
from backend.canonical_scanner import EvidenceWindow, Source, scan
from backend.config import Limits


def test_statement_window_preserves_spans_with_crlf_and_unicode():
    sql = '-- α\r\n  ALTER TABLE "Å" ADD\r\n  CONSTRAINT "é" CHECK (id > 0);\r\n'
    limits = Limits()
    source = Source(sql, limits, None)
    statement, = scan(sql, "postgresql", limits, None)
    window = EvidenceWindow.capture(source, statement)
    for token in statement.tokens:
        assert window.excerpt(token.start, token.end) == token.text
        assert window.span(statement, token.start, token.end) == source.span(statement, token.start, token.end)


def test_deferred_alter_uses_retained_text_before_reference_resolution():
    sql = ('-- α\r\n  ALTER TABLE "Å" ADD\r\n  CONSTRAINT "é" CHECK (id > 0);\r\n'
           'CREATE TABLE "Å"(id integer);\r\n')
    result = parse_canonical(sql, "postgresql", Limits())
    constraint = result["objects"][0]["constraints"][0]
    span = constraint["evidence"]["span"]
    assert span["start_offset"] == sql.index("CONSTRAINT")
    assert (span["start_line"], span["start_column"]) == (3, 3)
    assert result["rules"][0]["evidence"] == 'CONSTRAINT "é" CHECK (id > 0)'
    assert result["objects"][0]["sql"] == 'CREATE TABLE "Å"(id integer);'
