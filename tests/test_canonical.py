"""Independent synthetic contracts for the explicit dialect path."""

import gzip
import json
from pathlib import Path

import pytest

from backend.canonical import parse_canonical
from backend.config import Limits
from backend.errors import LimitExceeded

FIXTURES = Path(__file__).parent / "fixtures"


def parse(text, dialect="postgresql", **limits):
    return parse_canonical(text, dialect, Limits(**limits))


def test_postgres_preserves_distinct_quoted_names():
    first = parse('CREATE TABLE "Account" (id int); CREATE TABLE "account" (id int);')
    second = parse(' -- changed formatting\nCREATE TABLE "account"(id INT);\nCREATE TABLE "Account"(id int);')
    assert {o["identity"]["name"] for o in first["objects"]} == {"Account", "account"}
    assert len({o["id"] for o in first["objects"]}) == 2
    assert {o["id"] for o in first["objects"]} == {o["id"] for o in second["objects"]}


@pytest.mark.parametrize(("sql", "code"), [
    ("CREATE EXTENSION omitted;", "unsupported_construct"),
    ("CREATE TABLE a (id int REFERENCES missing(id));", "unresolved_reference"),
    ("CREATE TABLE a (", "malformed_statement"),
])
def test_reports_specific_parser_diagnostics(sql, code):
    result = parse(sql)
    assert result["partial_analysis"]
    assert any(x["code"] == code and x["span"]["start_line"] == 1 for x in result["diagnostics"])


def test_create_schema_has_source_evidence():
    result = parse("CREATE SCHEMA app; CREATE TABLE app.entry(id int);")
    assert result["namespaces"][0]["name"]["value"] == "app"
    assert result["namespaces"][0]["evidence"]["span"]["end_offset"] == len("CREATE SCHEMA app;")
    assert result["objects"][0]["identity"]["namespace"] == "app"
    assert not result["diagnostics"]


def test_mysql_delimiter_preserves_procedure_and_following_table():
    result = parse("DELIMITER //\nCREATE PROCEDURE p() BEGIN SELECT 1; END//\nDELIMITER ;\n"
                   "CREATE TABLE after_routine(id int);", "mysql")
    objects = {o["name"]: o for o in result["objects"]}
    assert {"p()", "after_routine"} == objects.keys()
    assert "SELECT 1; END" in objects["p()"]["sql"]


def test_string_literal_does_not_create_dependency():
    result = parse("CREATE TABLE phantom (id int); CREATE VIEW v AS SELECT 'FROM phantom';")
    assert not result["edges"]
    assert not result["references"]


def test_preserves_self_referencing_foreign_key_evidence():
    result = parse("CREATE TABLE tree(parent_id int REFERENCES tree(id));")
    node = result["objects"][0]["id"]
    edge, = result["edges"]
    assert edge["source"] == edge["target"] == node
    assert edge["type"] == "foreign key"
    assert edge["source_evidence"][0]["excerpt"] == "REFERENCES tree(id)"


@pytest.mark.parametrize("dialect", ["postgresql", "mysql"])
def test_canonical_inventory_matches_independent_manifest(dialect):
    sql = (FIXTURES / f"dv201_{dialect}.sql").read_text(encoding="utf-8")
    expected = json.loads((FIXTURES / "dv201_expected.json").read_text(encoding="utf-8"))[dialect]
    result = parse(sql, dialect)
    assert len(result["objects"]) == expected["objects"]
    assert [n["name"]["value"] for n in result["namespaces"]] == expected["namespaces"]
    for kind, names in expected["must_include"].items():
        assert set(names) <= {o["display_name"] for o in result["objects"] if o["kind"] == kind}
    assert set(expected["diagnostic_codes"]) <= {x["code"] for x in result["diagnostics"]}
    assert {r["source"] for r in result["references"]} <= {o["id"] for o in result["objects"]}
    assert json.loads(json.dumps(result)) == result


def test_namespaces_mixed_quotes_and_unicode_offsets():
    sql = '-- \u2603\r\nCREATE TABLE "Case.Space"."One""Two" (id int);\r\n' \
          'CREATE TABLE "Case"."Space.One""Two" (id int);\r\n' \
          'CREATE TABLE "a b"."é"(id int);'
    result = parse(sql)
    objects = result["objects"]
    assert len({o["id"] for o in objects}) == 3
    assert objects[0]["identity"]["namespace"] == "Case.Space"
    assert objects[0]["identity"]["name"] == 'One"Two'
    positions = objects[0]["evidence"]["span"]
    assert (positions["start_line"], positions["start_column"]) == (2, 1)
    assert sql[positions["start_offset"]:positions["end_offset"]] == objects[0]["sql"]


def test_constraint_structure_and_ambiguous_calls():
    result = parse((FIXTURES / "dv201_postgresql.sql").read_text(encoding="utf-8"))
    objects = {o["display_name"]: o for o in result["objects"]}
    entry = objects["a.entry"]
    fk, = [c for c in entry["constraints"] if c["kind"] == "foreign_key"]
    assert [name["value"] for name in fk["columns"]] == ["id", "region"]
    assert [name["value"] for name in fk["referenced_columns"]] == ["id", "region"]
    assert fk["on_update"] == "RESTRICT" and fk["referenced_object"] == objects['a."Account"']["id"]
    assert fk["resolution"] == "resolved"
    assert any(e["type"] == "sequence usage" for e in result["edges"])
    runner = objects["a.runner()"]["id"]
    call, = [r for r in result["references"] if r["source"] == runner and r["type"] == "call"]
    assert call["resolution"] == "ambiguous" and call["target"] is None


def test_mysql_case_variants_are_not_merged():
    result = parse("USE fixture; CREATE TABLE A(id int); CREATE TABLE a(id int);", "mysql")
    assert result["mysql_identifier_case_mode"] == "unknown"
    assert len({x["id"] for x in result["objects"]}) == 2
    assert any(d["code"] == "unknown_mysql_case" for d in result["diagnostics"])


def test_copy_rows_and_comments_are_never_definitions():
    result = parse("CREATE TABLE test(id int);\nCOPY test FROM stdin;\n"
                   "CREATE TABLE phantom(id int);\n\\.\n/* CREATE TABLE hidden(id int); */"
                   "CREATE VIEW v AS SELECT * FROM test;")
    assert {o["name"] for o in result["objects"]} == {"test", "v"}
    assert len(result["edges"]) == 1


@pytest.mark.parametrize("configuration", [{"statement_bytes": 17}, {"objects": 1}, {"metadata_bytes": 32},
                                           {"statements": 1}, {"expanded_bytes": 30}])
def test_canonical_processing_keeps_legacy_limits(configuration):
    with pytest.raises(LimitExceeded):
        parse("CREATE TABLE a(id int); CREATE TABLE b(id int);", **configuration)


def test_explicit_gzip_import_and_storage_coexist_with_legacy(client):
    sql = b"CREATE TABLE a(id int REFERENCES b(id)); CREATE TABLE b(id int);"
    legacy = client.post("/api/import", files={"file": ("fixture.sql", sql)}).json()
    assert "metadata_schema_version" not in legacy
    result = client.post("/api/import?dialect=postgresql",
                         files={"file": ("fixture.sql.gz", gzip.compress(sql))})
    assert result.status_code == 200
    candidate = result.json()
    assert candidate["metadata_schema_version"] == 1 and candidate["dialect"] == "postgresql"
    base = f"/api/projects/{candidate['id']}"
    assert client.get(base).json() == candidate
    first, second = candidate["objects"]
    impacted = client.get(base + "/impact", params={"object": second["id"]}).json()
    assert impacted == [{"object": first["id"], "distance": 1}]
    assert client.delete(base).status_code == 200
    assert client.get(f"/api/projects/{legacy['id']}").json() == legacy


def test_query_expression_from_does_not_bind_an_object():
    result = parse("CREATE TABLE year_source(id int); CREATE TABLE actual(id int); "
                   "CREATE VIEW v AS SELECT EXTRACT(YEAR FROM year_source) FROM actual;")
    assert len(result["edges"]) == 1
    edge = result["edges"][0]
    assert edge["target"] == next(o["id"] for o in result["objects"] if o["name"] == "actual")


def test_unknown_mysql_executable_comment_is_diagnosed_without_binding():
    result = parse("/*!40101 CREATE TABLE hidden(id int) */; CREATE TABLE shown(id int);", "mysql")
    assert [o["name"] for o in result["objects"]] == ["shown"]
    assert result["diagnostics"][0]["code"] == "unsupported_executable_comment"


def test_cycle_and_duplicate_reference_evidence():
    from backend.analysis import impact

    data = parse("CREATE TABLE a(id int REFERENCES b(id)); CREATE TABLE b(id int REFERENCES a(id)); "
                 "ALTER TABLE a ADD CONSTRAINT extra FOREIGN KEY(id) REFERENCES b(id);")
    left, right = [o["id"] for o in data["objects"]]
    edge = next(e for e in data["edges"] if e["source"] == left and e["target"] == right)
    assert len(data["edges"]) == 2
    assert len({item["span"]["statement"] for item in edge["source_evidence"]}) == 2
    assert impact(data, left) == [{"object": right, "distance": 1}]


def test_cte_alias_never_binds_a_project_object():
    result = parse("CREATE TABLE shadow(id int); CREATE VIEW v AS "
                   "WITH shadow AS (SELECT 1) SELECT * FROM shadow;")
    assert not result["edges"]
    assert any(d["code"] == "unsupported_cte" for d in result["diagnostics"])


def test_malformed_views_and_wrong_quote_dialect_do_not_create_objects():
    result = parse('CREATE VIEW empty; CREATE TABLE `wrong`(id int); CREATE TABLE good(id int);')
    assert [item["name"] for item in result["objects"]] == ["good"]
    assert [item["code"] for item in result["diagnostics"]] == ["malformed_statement", "malformed_statement"]
