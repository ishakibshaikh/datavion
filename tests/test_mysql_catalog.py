"""Unit tests for MySQL catalog resolution and destination policy."""

import pytest

from backend.config import Configuration, Limits
from backend.errors import ImportRejected, LimitExceeded
from backend.models import Connection
from backend.mysql import COLUMNS, INDEXES, KEYS, ROUTINES, TABLES, TRIGGERS, VIEWS, map_mysql_catalog, read_mysql_catalog

REQUEST = Connection(engine="mysql", database="fixture", user="reader", password="synthetic")
DATA = {
    TABLES: [("Item", "BASE TABLE"), ("Overview", "VIEW")],
    COLUMNS: [("Item", "id", "int", "NO", None, "auto_increment", ""),
              ("Item", "count_twice", "int", "YES", None, "STORED GENERATED", "id * 2")],
    KEYS: [("Item", "PRIMARY", "PRIMARY KEY", "id", None, None, None, None, None, None),
           ("Item", "self_fk", "FOREIGN KEY", "id", "fixture", "Item", "id", "CASCADE", "RESTRICT", None),
           ("Item", "outside", "FOREIGN KEY", "id", "other", "Unknown", "id", "CASCADE", "RESTRICT", None),
           ("Item", "check_id", "CHECK", None, None, None, None, None, None, "id > 0")],
    INDEXES: [("Item", "key1", "id", 0)],
    VIEWS: [("Overview", "select id from fixture.Item")],
    ROUTINES: [("f", "FUNCTION", None)],
    TRIGGERS: [("t", "Item", "SET NEW.id = NEW.id")],
}


def rows(sql, *params):
    if sql.startswith("SELECT VERSION"):
        return iter([("8.4.13", 0)])
    assert params == ("fixture",)
    if "information_schema.SCHEMATA" in sql:
        return iter([("fixture",)])
    return iter(DATA[sql])


def test_mysql_metadata_and_catalog_evidence():
    result = map_mysql_catalog(REQUEST, rows, Limits(), None)
    objects = {item["identity"]["name"]: item for item in result["objects"]}
    table = objects["Item"]
    assert table["column_metadata"][0]["auto_increment"]
    assert table["column_metadata"][1]["generated"]["expression"] == "id * 2"
    assert objects["key1"]["attributes"]["unique"]
    assert objects["f"]["sql"] == ""
    assert objects["Overview"]["sql"].startswith("select")
    constraints = {item["name"]["value"]: item for item in table["constraints"]}
    assert constraints["self_fk"]["referenced_object"] == table["id"]
    assert constraints["self_fk"]["on_update"] == "CASCADE"
    assert constraints["outside"]["resolution"] == "unresolved"
    assert constraints["check_id"]["expression"] == "id > 0"
    assert all("span" not in obj["evidence"] for obj in objects.values())
    assert {edge["type"] for edge in result["edges"]} == {"foreign_key", "index_on", "trigger_on"}


@pytest.mark.parametrize(("limits", "message"), [
    (Limits(objects=1), "object limit"),
    (Limits(catalog_rows=1), "dependency limit"),
    (Limits(metadata_bytes=1), "serialized byte limit"),
])
def test_mysql_canonical_budgets(limits, message):
    with pytest.raises(LimitExceeded, match=message):
        map_mysql_catalog(REQUEST, rows, limits, None)


@pytest.mark.parametrize("host", ["example.invalid", "0.0.0.0", "127.0.0.2", "::ffff:127.0.0.1"])
def test_mysql_rejects_nonapproved_addresses_before_connect(tmp_path, monkeypatch, host):
    def forbidden(**kwargs):
        pytest.fail("driver called for rejected destination")

    monkeypatch.setattr("pymysql.connect", forbidden)
    request = REQUEST.model_copy(update={"host": host})
    with pytest.raises(ImportRejected, match="loopback"):
        read_mysql_catalog(request, Configuration(tmp_path))
