from io import StringIO

from backend.engine import analyze, impact, statements


def test_impact_chooses_shortest_reverse_paths_and_terminates_on_cycle():
    sql = """
    CREATE TABLE core.root (id int REFERENCES other.leaf(id));
    CREATE TABLE core.middle (id int REFERENCES core.root(id), prior int REFERENCES core.root(id));
    CREATE TABLE other.leaf (id int REFERENCES core.middle(id), root_id int REFERENCES core.root(id));
    CREATE TABLE other.deep (id int REFERENCES other.leaf(id));
    CREATE TABLE core.independent (id int);
    CREATE TABLE core.self_ref (id int REFERENCES core.self_ref(id));
    """
    analysis = analyze(statements(StringIO(sql)))
    edges = [e for e in analysis["edges"]
             if e["source"] == "core.middle" and e["target"] == "core.root"]
    assert len(edges) == 1
    assert edges[0]["type"] == "foreign key" and "REFERENCES" in edges[0]["evidence"]
    assert {r["object"]: r["distance"] for r in impact(analysis, "core.root")} == {
        "core.middle": 1, "other.leaf": 1, "other.deep": 2,
    }
    assert impact(analysis, "core.self_ref") == []
    assert impact(analysis, "core.independent") == []
