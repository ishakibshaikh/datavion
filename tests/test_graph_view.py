"""DV-301 graph views are deterministic, bounded, scoped and provenance-honest."""

import pytest

from backend.errors import ObjectNotFound
from backend.graph_view import graph_neighborhood


def test_graph_endpoint_returns_only_project_objects_with_real_evidence(client):
    sql = b"""CREATE TABLE public.customers(id INTEGER PRIMARY KEY);
CREATE TABLE public.orders(customer_id INTEGER REFERENCES public.customers(id));
CREATE VIEW public.order_list AS SELECT o.customer_id FROM public.orders o;
"""
    created = client.post("/api/import?dialect=postgresql", files={"file": ("graph.sql", sql)})
    assert created.status_code == 200, created.text
    project = created.json()
    by_name = {obj["identity"]["name"]: obj for obj in project["objects"]}
    center = by_name["orders"]["id"]
    result = client.get(f'/api/projects/{project["id"]}/graph', params={"object": center})
    assert result.status_code == 200, result.text
    graph = result.json()
    assert graph["version"] == 1
    assert graph["center"] == center
    assert graph["project_id"] == project["id"]
    assert {n["id"] for n in graph["nodes"]} <= {o["id"] for o in project["objects"]}
    assert graph["nodes"][0]["id"] == center
    assert any(e["type"] == "foreign key" for e in graph["edges"])
    for node in graph["nodes"]:
        obj = next(x for x in project["objects"] if x["id"] == node["id"])
        assert node["evidence"] == obj.get("evidence")
    for edge in graph["edges"]:
        assert edge["source"] in {n["id"] for n in graph["nodes"]}
        assert edge["target"] in {n["id"] for n in graph["nodes"]}
        assert edge["source_evidence"] == next(
            original.get("source_evidence") for original in project["edges"]
            if all(original[k] == edge[k] for k in ("source", "target", "type"))
        )
        assert edge["id"].startswith("g1_")
    assert client.get(f'/api/projects/{project["id"]}/graph',
                      params={"object": center}).json() == graph


def test_bounded_graph_is_stable_and_explicit_about_omission():
    center = {"id": "c", "name": "center", "kind": "table", "sql": ""}
    leaves = [{"id": f"l{i:03}", "name": f"leaf{i}", "kind": "view", "sql": ""}
              for i in range(120)]
    project = {
        "id": "project1", "objects": [center, *reversed(leaves)],
        "edges": [
            {"source": leaf["id"], "target": "c", "type": "read", "evidence": "FROM center"}
            for leaf in reversed(leaves)
        ],
    }
    first = graph_neighborhood(project, "c", 7)
    assert len(first["nodes"]) == 7
    assert len(first["edges"]) == 6
    assert first["omitted_nodes"] == 114
    assert first["omitted_edges"] == 114
    assert first["nodes"][1]["id"] == "l000"
    assert graph_neighborhood(project, "c", 7) == first
    assert "sql" not in first["nodes"][0]


def test_many_incident_edges_are_capped():
    project = {
        "id": "p", "objects": [{"id": "c", "name": "c", "kind": "table"}],
        "edges": [{"source": "c", "target": "c", "type": "foreign key", "evidence": str(i)}
                  for i in range(241)],
    }
    result = graph_neighborhood(project, "c")
    assert len(result["edges"]) == 200
    assert result["omitted_edges"] == 41
    assert result["omitted_nodes"] == 0
    assert len({e["id"] for e in result["edges"]}) == 200


def test_graph_view_does_not_invent_legacy_source_spans():
    project = {
        "id": "legacy", "objects": [
            {"id": "a", "name": "a", "kind": "table"},
            {"id": "b", "name": "b", "kind": "view"},
        ],
        "edges": [{"source": "b", "target": "a", "type": "read", "evidence": "FROM a"}],
    }
    graph = graph_neighborhood(project, "a")
    assert all(n["evidence"] is None for n in graph["nodes"])
    assert graph["edges"][0]["source_evidence"] is None
    assert graph["edges"][0]["evidence"] == "FROM a"


def test_graph_endpoint_does_not_leak_other_project_or_allow_invalid_limits(client):
    first = client.post("/api/import?dialect=postgresql", files={
        "file": ("one.sql", b"CREATE TABLE alpha(id integer);")}).json()
    second = client.post("/api/import?dialect=postgresql", files={
        "file": ("two.sql", b"CREATE TABLE beta(id integer);")}).json()
    foreign_id = second["objects"][0]["id"]
    own_id = first["objects"][0]["id"]
    assert client.get(f'/api/projects/{first["id"]}/graph',
                      params={"object": foreign_id}).status_code == 404
    assert client.get('/api/projects/no-such-project/graph',
                      params={"object": own_id}).status_code == 404
    for limit in (0, -1, 101, "not-a-number"):
        assert client.get(f'/api/projects/{first["id"]}/graph',
                          params={"object": own_id, "limit": limit}).status_code == 422
    assert client.get(f'/api/projects/{first["id"]}/graph',
                      params={"object": own_id, "limit": 1}).json()["nodes"][0]["id"] == own_id


def test_missing_center_is_rejected_without_guessing():
    with pytest.raises(ObjectNotFound):
        graph_neighborhood({"id": "p", "objects": [], "edges": []}, "missing")
