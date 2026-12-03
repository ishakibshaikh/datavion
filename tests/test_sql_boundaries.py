"""Boundary tracking preserves lexical state across incoming pieces."""

import pytest

from backend.sql_boundaries import SqlBoundaries


@pytest.mark.parametrize(("dialect", "pieces"), [
    ("postgresql", ["CREATE FUNCTION f() RETURNS text AS $body$\n", "INSERT INTO not_data VALUES (1);\n",
                    "$body$ LANGUAGE sql;\n"]),
    ("postgresql", ["/* outer /* nested */\n", "COPY no FROM stdin;\n", "*/\n"]),
    ("mysql", ["DELIMITER $$\n", "CREATE PROCEDURE fixture() BEGIN\n", "INSERT INTO t VALUES ('a;');\n",
               "END$$\n", "DELIMITER ;\n"]),
])
def test_nested_constructs_cannot_start_bulk_data(dialect, pieces):
    state = SqlBoundaries(dialect, None)
    for line in pieces[:-1]:
        state.feed(line)
        assert not state.accepts_data_header
    state.feed(pieces[-1])
    assert state.accepts_data_header


def test_quote_and_escape_are_preserved_across_long_piece_boundary():
    state = SqlBoundaries("mysql", None)
    state.feed("INSERT INTO t VALUES ('" + "x" * 4096 + "\\")
    state.feed("';embedded\n")
    assert not state.accepts_data_header
    state.feed("closing');\n")
    assert state.accepts_data_header


def test_long_dollar_tag_disables_data_framing_without_rejecting_input():
    state = SqlBoundaries("postgresql", None)
    tag = "$" + "a" * 180 + "$"
    state.feed(f"CREATE FUNCTION fixture() RETURNS text AS {tag}\n")
    state.feed(f"SELECT 'safe';\n{tag} LANGUAGE sql;\n")
    assert not state.accepts_data_header
