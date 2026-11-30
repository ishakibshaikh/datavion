"""Catalog mapping regressions without a driver or business rows."""

import pytest

from backend.config import Limits
from backend.errors import LimitExceeded
from backend.models import Connection
from backend.postgres_canonical import COLUMNS, KEYS, RELATION_EDGES, RELATIONS, ROUTINES, TRIGGERS, map_catalog

REQUEST = Connection(database="synthetic", schema_name="fixture", user="reader", password="synthetic")
DATA = {
    RELATIONS: [(1, "Quoted.Table", "p", None), (2, "report", "v", "SELECT id FROM fixture.items")],
    COLUMNS: [(1, "id", "integer", True, None, "a", ""), (1, "label", "text", False, "'x'", "", "")],
    KEYS: [
        (1, "own", "f", 1, "fixture", "Quoted.Table", "a", "c", ["id"], ["id"], "FOREIGN KEY (id)"),
        (1, "own2", "f", 1, "fixture", "Quoted.Table", "a", "d", ["id"], ["id"], "FOREIGN KEY (id)"),
        (1, "other", "f", 42, "other", "table", "r", "n", ["id"], ["id"], "FOREIGN KEY (id)"),
    ],
    ROUTINES: [(3, "fn", "f", "function definition", ["integer"])],
    TRIGGERS: [(4, "sample_trigger", 1, 3, "trigger definition")],
    RELATION_EDGES: [(2, 1, "view_reads")],
}


def rows(statement, *schemas):
    assert schemas and set(schemas) == {"fixture"}
    return iter(DATA[statement])


def test_catalog_deduplication_and_evidence():
    result = map_catalog(REQUEST, rows, Limits(), None)
    table, view, routine, trigger = result["objects"]
    assert table["identity"]["name"] == "Quoted.Table"
    assert table["attributes"]["partitioned"]
    assert table["column_metadata"][0]["auto_increment"]
    assert table["column_metadata"][1]["default"] == "'x'"
    edges = {(edge["source"], edge["target"]): edge for edge in result["edges"]}
    assert len(edges[(table["id"], table["id"])]["source_evidence"]) == 2
    assert edges[(view["id"], table["id"])]["source_evidence"][0]["catalog"] == "pg_depend"
    assert edges[(trigger["id"], routine["id"])]["type"] == "trigger_executes"
    assert table["constraints"][-1]["resolution"] == "unresolved"
    assert "span" not in table["evidence"]
    assert result["partial_analysis"] and result["diagnostics"]


@pytest.mark.parametrize(("budget", "message"), [
    (Limits(objects=3), "catalog object limit"),
    (Limits(metadata_bytes=1), "serialized byte limit"),
    (Limits(catalog_rows=1), "catalog dependency limit"),
])
def test_catalog_budget_is_enforced(budget, message):
    with pytest.raises(LimitExceeded, match=message):
        map_catalog(REQUEST, rows, budget, None)
