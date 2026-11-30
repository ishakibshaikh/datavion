"""Unit tests for MySQL catalog resolution and destination policy."""

import pytest

from backend.config import Configuration, Limits
from backend.errors import ImportRejected, LimitExceeded
from backend.models import Connection
from backend.mysql import COLUMNS, INDEXES, KEYS, PARAMETERS, ROUTINES, TABLES, TRIGGERS, VIEWS, map_mysql_catalog, read_mysql_catalog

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
    PARAMETERS: [("f", "FUNCTION", 0, None, None, "int"), ("f", "FUNCTION", 1, "IN", "value", "int")],
    TRIGGERS: [("t", "Item", "SET NEW.id = NEW.id", "BEFORE", "INSERT")],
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
    assert objects["f"]["attributes"]["parameters"][0]["name"] == "value"
    assert not objects["f"]["attributes"]["definition_available"]
    assert objects["t"]["attributes"] == {"timing": "BEFORE", "event": "INSERT"}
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


@pytest.mark.parametrize(("limits", "expected"), [
    (Limits(), None),
    (Limits(catalog_rows=1), "catalog row limit"),
    (Limits(metadata_bytes=1), "catalog metadata byte limit"),
])
def test_mysql_driver_uses_pinned_options_and_closes(tmp_path, monkeypatch, limits, expected):
    from contextlib import nullcontext
    from types import SimpleNamespace

    calls = []
    closed = []

    class Cursor:
        def execute(self, statement, params=()):
            calls.append(statement)
            if statement.startswith("SET SESSION"):
                return
            assert statement.endswith(" LIMIT %s")
            self.result = rows(statement.removesuffix(" LIMIT %s"), *params[:-1])

        def fetchone(self):
            return next(self.result, None)

        def close(self):
            pass

    def connect(**options):
        assert options["host"] == "127.0.0.1" and options["port"] == 3306
        assert options["read_timeout"] == options["write_timeout"] == options["connect_timeout"] == 8
        assert options["local_infile"] is False
        return SimpleNamespace(
            open=True, _result=None, cursor=lambda *args: Cursor() if args else nullcontext(Cursor()),
            close=lambda: closed.append(True),
        )

    monkeypatch.setattr("pymysql.connect", connect)
    config = Configuration(tmp_path, limits=limits)
    if expected:
        with pytest.raises(LimitExceeded, match=expected):
            read_mysql_catalog(REQUEST, config)
    else:
        result, _deadline = read_mysql_catalog(REQUEST, config)
        assert result["objects"]
    assert calls[0] == "SET SESSION TRANSACTION READ ONLY"
    assert calls[1] == "SET SESSION MAX_EXECUTION_TIME = %s"
    assert closed == [True]


@pytest.mark.parametrize("failure", ["query", "read", "cancel"])
def test_abort_never_drains_an_unbuffered_result(tmp_path, monkeypatch, failure):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from backend.errors import ImportCancelled
    from backend.import_jobs import ImportJobs

    calls = []
    pending = SimpleNamespace(unbuffered_active=True, connection=object())

    class Cursor:
        connection = object()

        def execute(self, query, params=()):
            if query.startswith("SET SESSION"):
                return
            if failure == "query":
                raise RuntimeError("query failed")

        def fetchone(self):
            if failure == "read":
                raise TimeoutError("read stalled")
            jobs.cancel(key)
            return ("8.4.13", 0)

        def close(self):
            assert self.connection is None and not pending.unbuffered_active and pending.connection is None
            calls.append("cursor")

    connection = SimpleNamespace(open=True, _result=pending,
                                 cursor=lambda *args: Cursor() if args else nullcontext(Cursor()),
                                 close=lambda: calls.append("transport"))
    monkeypatch.setattr("pymysql.connect", lambda **_options: connection)
    jobs = ImportJobs(capacity=1, retention=30)
    key = jobs.reserve()["id"]
    expected = {"query": RuntimeError, "read": TimeoutError, "cancel": ImportCancelled}[failure]
    with pytest.raises(expected), jobs.run(key):
        from backend.import_jobs import checkpoint

        checkpoint(stage="preparing")
        checkpoint(stage="extracting")
        read_mysql_catalog(REQUEST, Configuration(tmp_path))
    assert calls == ["transport", "cursor"]
