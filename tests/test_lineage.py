"""DV-303 object dependency and evidence-backed FK column relationship contracts."""

from backend.canonical import parse_canonical
from backend.config import Limits
from backend.lineage import lineage_view


def test_resolved_composite_fk_emits_column_relationships_not_dataflow():
    sql = """CREATE TABLE sales.parent(id integer, region integer, PRIMARY KEY(id,region));
CREATE TABLE sales.child(parent_id integer, region integer,
 FOREIGN KEY(parent_id,region) REFERENCES sales.parent(id,region));
CREATE VIEW sales.audit AS SELECT child.parent_id FROM sales.child;
"""
    project = parse_canonical(sql, "postgresql", Limits())
    project["id"] = "synthetic"
    objects = {obj["identity"]["name"]: obj for obj in project["objects"]}
    result = lineage_view(project, objects["child"]["id"])
    assert result["version"] == 1
    assert result["dataflow_status"] == "not_derived"
    assert result["center"] == objects["child"]["id"]
    pairs = result["column_relationships"]
    assert [(p["source_column"], p["target_column"]) for p in pairs] == [
        ("parent_id", "id"), ("region", "region")
    ]
    assert all(p["target"] == objects["parent"]["id"] for p in pairs)
    assert all(p["lineage_level"] == "column_relationship_not_dataflow" for p in pairs)
    assert all(p["evidence"]["span"]["document_id"] for p in pairs)
    assert any(e["type"] == "foreign key" for e in result["object_dependencies"])
    assert "audit" not in str(pairs)
    assert all("sql" not in p for p in pairs)
    assert result == lineage_view(project, objects["child"]["id"])


def test_lineage_does_not_infer_column_flow_through_join_or_view():
    sql = """CREATE TABLE public.account(id integer);
CREATE TABLE public.activity(account_id integer);
CREATE VIEW public.account_activity AS
 SELECT a.id FROM public.account a JOIN public.activity b ON a.id=b.account_id;
"""
    project = parse_canonical(sql, "postgresql", Limits())
    project["id"] = "p"
    view = next(obj for obj in project["objects"] if obj["kind"] == "view")
    result = lineage_view(project, view["id"])
    assert result["column_relationships"] == []
    assert result["dataflow_status"] == "not_derived"
    assert any(x["type"] == "read" for x in result["object_dependencies"])


def test_unresolved_foreign_key_is_explicit_and_has_no_invented_pair():
    sql = "CREATE TABLE unresolved(child_id integer REFERENCES missing(id));"
    project = parse_canonical(sql, "postgresql", Limits())
    project["id"] = "p"
    result = lineage_view(project, project["objects"][0]["id"])
    assert result["column_relationships"] == []
    assert result["unresolved_foreign_key_candidates"] >= 1
    assert result["object_dependencies"] == []


def test_legacy_edges_have_no_fabricated_source_spans():
    project = {"id": "legacy", "objects": [
        {"id": "a", "name": "a", "kind": "table"},
        {"id": "b", "name": "b", "kind": "view"},
    ], "edges": [{"source": "b", "target": "a", "type": "read", "evidence": "FROM a"}]}
    result = lineage_view(project, "b")
    assert result["object_dependencies"][0]["evidence"] is None
    assert result["column_relationships"] == []
    assert result["dataflow_status"] == "not_derived"


def test_lineage_api_is_project_scoped_and_validated(client):
    sql = b"""CREATE TABLE public.parent(id integer PRIMARY KEY);
CREATE TABLE public.child(parent_id integer REFERENCES public.parent(id));
"""
    first = client.post("/api/import?dialect=postgresql", files={"file": ("a.sql", sql)}).json()
    second = client.post("/api/import?dialect=postgresql", files={
        "file": ("b.sql", b"CREATE TABLE other.hidden(id int);")}).json()
    center = next(obj["id"] for obj in first["objects"] if obj["identity"]["name"] == "child")
    endpoint = f'/api/projects/{first["id"]}/lineage'
    response = client.get(endpoint, params={"object": center})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["project_id"] == first["id"] and body["center"] == center
    assert len(body["column_relationships"]) == 1
    assert {p["source"] for p in body["column_relationships"]} == {center}
    assert not {p["target"] for p in body["column_relationships"]}.intersection(
        {o["id"] for o in second["objects"]})
    assert client.get(endpoint, params={"object": second["objects"][0]["id"]}).status_code == 404
    assert client.get("/api/projects/unknown/lineage", params={"object": center}).status_code == 404
    for limit in (0, 101, "bad"):
        assert client.get(endpoint, params={"object": center, "limit": limit}).status_code == 422


def test_lineage_is_bounded_and_reports_omissions():
    objects = [{"id": "center", "name": "center", "kind": "table"}] + [
        {"id": f"node-{i:03}", "name": f"node-{i:03}", "kind": "view"} for i in range(120)]
    project = {"id": "p", "objects": objects, "edges": [
        {"source": obj["id"], "target": "center", "type": "read", "evidence": "FROM center"}
        for obj in objects[1:]]}
    result = lineage_view(project, "center", 20)
    assert len(result["object_dependencies"]) == 20
    assert result["omitted_object_dependencies"] == 100
    assert result["omitted_column_relationships"] == 0
    assert len(result["column_relationships"]) == 0
