from io import StringIO
from pathlib import Path

import pytest

from backend.engine import analyze, read_file, statements

FIXTURES = Path(__file__).parent / "fixtures"


def parse(sql):
    return analyze(statements(StringIO(sql)))


def test_banking_inventory_and_rule_evidence():
    analysis = read_file(FIXTURES / "banking.sql", "banking.sql")
    objects = {o["id"]: o for o in analysis["objects"]}
    assert {o["kind"] for o in objects.values()} == {
        "table", "sequence", "view", "index", "function", "procedure", "trigger",
    }
    assert {f"banking.{name}" for name in (
        "branch", "customer", "account", "card", "loan", "loan_type", "transaction",
    )} <= objects.keys()
    account = objects["banking.account"]
    assert [c["name"] for c in account["columns"]] == ["id", "customer_id", "branch_id", "balance"]
    assert "DEFAULT 0" in account["columns"][-1]["definition"]
    for source, target, kind in (
        ("banking.account_balances", "banking.account", "read"),
        ("banking.account_customer_idx", "banking.account", "attached to"),
        ("banking.account.minimum_balance", "banking.account", "attached to"),
        ("banking.account.minimum_balance", "banking.minimum_balance()", "call"),
        ("banking.review_accounts()", "banking.account", "read"),
    ):
        assert any((e["source"], e["target"], e["type"]) == (source, target, kind)
                   and e["evidence"] for e in analysis["edges"])

    for object_id, kind, tokens in (
        ("banking.account", "constraint", ["PRIMARY KEY", "NOT NULL", "CHECK"]),
        ("banking.branch", "constraint", ["UNIQUE"]),
        ("banking.minimum_balance()", "logic candidate", ["IF", "RAISE EXCEPTION"]),
    ):
        for token in tokens:
            assert any(r["object"] == object_id and r["type"] == kind and token in r["evidence"]
                       for r in analysis["rules"])
    assert any(r["object"] == "banking.account" and "FOREIGN KEY" in r["evidence"]
               for r in parse("CREATE TABLE banking.account (id int, FOREIGN KEY (id) REFERENCES parent(id));")["rules"])


def test_mysql_backticks_reserved_name_and_dependency_chain():
    analysis = read_file(FIXTURES / "ecommerce.sql", "ecommerce.sql")
    assert {o["id"] for o in analysis["objects"]} == {
        "shop.customer", "shop.category", "shop.product", "shop.inventory", "shop.order",
        "shop.orderitem", "shop.payment", "shop.shipment", "shop.return", "shop.refund",
        "shop.pendingshipment",
    }
    assert any(e["source"] == "shop.refund" and e["target"] == "shop.return"
               and e["type"] == "foreign key" for e in analysis["edges"])


def test_scanner_comments_multiline_doubled_quotes_and_dollar_bodies():
    sql = """
    -- User-facing label includes a delimiter
    CREATE TABLE notes (
        label text DEFAULT 'owner''s; note'
    );
    /* ignored ; CREATE TABLE unused (id int); */
    CREATE FUNCTION get_notes() RETURNS void AS $body$
    BEGIN PERFORM label FROM notes; END;
    $body$ LANGUAGE plpgsql;
    """
    parsed = list(statements(StringIO(sql)))
    assert len(parsed) == 2
    assert "'owner''s; note'" in parsed[0]
    assert "FROM notes; END;" in parsed[1]
    assert any(e["source"] == "get_notes()" and e["target"] == "notes"
               for e in analyze(parsed)["edges"])


def test_duplicate_object_is_reported_and_unresolved_target_is_not_an_edge():
    result = parse("CREATE TABLE a (id int); CREATE TABLE a (id int REFERENCES missing(id));")
    assert any("Duplicate object key: a" in warning for warning in result["warnings"])
    assert all(edge["target"] != "missing" for edge in result["edges"])


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="DV-201: PostgreSQL quoted identifiers lose case distinctions")
def test_postgres_preserves_distinct_quoted_names():
    result = parse('CREATE TABLE "Account" (id int); CREATE TABLE "account" (id int);')
    assert len(result["objects"]) == 2


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="DV-201: unsupported DDL and unresolved targets have no specific diagnostics")
@pytest.mark.parametrize(("sql", "diagnostic"), [
    ("CREATE SCHEMA omitted;", "omitted"),
    ("CREATE TABLE a (id int REFERENCES missing(id));", "missing"),
    ("CREATE TABLE a (", "malformed"),
])
def test_reports_specific_parser_diagnostics(sql, diagnostic):
    assert any(diagnostic in warning.lower() for warning in parse(sql)["warnings"])


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="DV-201: MySQL DELIMITER directives are unsupported")
def test_mysql_delimiter_preserves_procedure_and_following_table():
    result = parse("""
    DELIMITER //
    CREATE PROCEDURE p() BEGIN SELECT 1; END//
    DELIMITER ;
    CREATE TABLE after_routine (id int);
    """)
    objects = {o["id"]: o for o in result["objects"]}
    assert {"p()", "after_routine"} <= objects.keys()
    assert "SELECT 1; END" in objects["p()"]["sql"]


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="DV-201: regex can infer dependencies from string literals")
def test_string_literal_does_not_create_dependency():
    result = parse("CREATE TABLE phantom (id int); CREATE VIEW v AS SELECT 'FROM phantom';")
    assert not result["edges"]

@pytest.mark.xfail(strict=True, raises=AssertionError, reason="DV-201: self-referential foreign keys are dropped")
def test_preserves_self_referencing_foreign_key_evidence():
    result = parse("CREATE TABLE tree (parent_id int REFERENCES tree(id));")
    assert any(e["source"] == e["target"] == "tree" and e["type"] == "foreign key"
               for e in result["edges"])
