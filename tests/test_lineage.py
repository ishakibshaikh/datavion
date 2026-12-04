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
    # The neighboring single-source audit view now has provable direct
    # projection lineage. That does not turn the FK itself into dataflow.
    assert result["dataflow_status"] == "direct_projection_only"
    assert result["direct_column_projections"][0]["source"] == objects["audit"]["id"]
    assert result["direct_column_projections"][0]["target"] == objects["child"]["id"]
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
    assert result["dataflow_status"] == "bounded_projection_or_expression"
    assert len(result["direct_column_projections"]) == 1
    row = result["direct_column_projections"][0]
    assert row["lineage_level"] == "join_direct_projection"
    assert row["source_column"] == "id"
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


def test_single_source_direct_view_projections_keep_real_token_evidence():
    sql = """CREATE TABLE public.accounts(id integer, status text, amount integer);
CREATE VIEW public.account_export AS SELECT id AS account_id, status FROM public.accounts;
"""
    project = parse_canonical(sql, "postgresql", Limits())
    project["id"] = "p"
    inventory = {o["identity"]["name"]: o for o in project["objects"]}
    view, base = inventory["account_export"], inventory["accounts"]
    result = lineage_view(project, view["id"])
    assert result["dataflow_status"] == "direct_projection_only"
    assert [(row["output_column"], row["source_column"]) for row in result["direct_column_projections"]] == [
        ("account_id", "id"), ("status", "status")
    ]
    assert all(row["source"] == view["id"] and row["target"] == base["id"]
               for row in result["direct_column_projections"])
    for row in result["direct_column_projections"]:
        span = row["evidence"]["span"]
        excerpt = sql[span["start_offset"]:span["end_offset"]]
        assert excerpt == row["evidence"]["excerpt"]
        assert span["document_id"] == view["evidence"]["span"]["document_id"]
        assert row["lineage_level"] == "direct_projection"
    reversed_lineage = lineage_view(project, base["id"])
    assert reversed_lineage["direct_column_projections"] == result["direct_column_projections"]
    assert lineage_view(project, view["id"]) == result


def test_views_with_joins_expressions_literals_wildcards_or_filters_do_not_invent_flow():
    examples = [
        "SELECT 'id' AS value FROM public.a",
        "SELECT * FROM public.a",
        "SELECT id FROM public.a WHERE id > 1",
        "SELECT DISTINCT id FROM public.a",
        "SELECT id FROM public.a UNION SELECT id FROM public.a",
        "WITH x AS (SELECT id FROM public.a) SELECT id FROM x",
        "SELECT id, missing FROM public.a",
    ]
    for query in examples:
        sql = ("CREATE TABLE public.a(id integer); "
               "CREATE TABLE public.b(id integer); "
               f"CREATE VIEW public.v AS {query};")
        project = parse_canonical(sql, "postgresql", Limits())
        project["id"] = "p"
        view = next(obj for obj in project["objects"] if obj["kind"] == "view")
        result = lineage_view(project, view["id"])
        assert result["direct_column_projections"] == [], query
        assert result["dataflow_status"] == "not_derived", query


def test_ambiguous_source_and_non_postgresql_or_legacy_never_forge_view_projections():
    project = parse_canonical(
        "CREATE TABLE public.a(id integer); "
        "CREATE VIEW public.v AS SELECT id FROM public.a;", "postgresql", Limits())
    project["id"] = "p"
    view = next(o for o in project["objects"] if o["kind"] == "view")
    original = lineage_view(project, view["id"])
    assert len(original["direct_column_projections"]) == 1
    duplicate = dict(project["edges"][0])
    duplicate["type"] = "read"
    project["edges"].append(duplicate)
    assert lineage_view(project, view["id"])["direct_column_projections"] == []
    project["edges"].pop()
    view["evidence"] = None
    assert lineage_view(project, view["id"])["direct_column_projections"] == []
    view["evidence"] = {"level": "statement", "span": {
        "document_id": "unsupported", "start_offset": 0, "end_offset": 1,
        "start_line": 1, "start_column": 1}}
    assert lineage_view(project, view["id"])["direct_column_projections"] == []
    project["objects"][1]["identity"]["dialect"] = "mysql"
    assert lineage_view(project, view["id"])["direct_column_projections"] == []


def test_direct_projection_endpoint_never_returns_unrelated_project_objects(client):
    sql = b"CREATE TABLE public.a(id integer); CREATE VIEW public.v AS SELECT id FROM public.a;"
    first = client.post("/api/import?dialect=postgresql", files={
        "file": ("views.sql", sql)}).json()
    second = client.post("/api/import?dialect=postgresql", files={
        "file": ("private.sql", b"CREATE TABLE private.secret(id integer);")}).json()
    v = next(o for o in first["objects"] if o["kind"] == "view")
    response = client.get(f'/api/projects/{first["id"]}/lineage', params={"object": v["id"]})
    assert response.status_code == 200
    result = response.json()
    assert len(result["direct_column_projections"]) == 1
    assert result["omitted_direct_column_projections"] == 0
    assert all(item["source"] == v["id"] for item in result["direct_column_projections"])
    assert not {item["target"] for item in result["direct_column_projections"]} & {
        o["id"] for o in second["objects"]}


def test_join_and_expression_lineage_is_bounded_provenance_backed_and_deterministic():
    sql="""CREATE TABLE public.accounts(id integer, amount integer);
CREATE TABLE public.transactions(account_id integer, total integer);
CREATE VIEW public.transaction_summary AS SELECT a.id AS account_id,
 t.total AS amount, t.total + 1 AS adjusted
 FROM public.accounts a JOIN public.transactions t ON a.id = t.account_id;
"""
    project=parse_canonical(sql,"postgresql",Limits())
    project["id"]="fixture"
    view=next(o for o in project["objects"] if o["kind"]=="view")
    response=lineage_view(project,view["id"])
    items=response["direct_column_projections"]
    assert response["dataflow_status"]=="bounded_projection_or_expression"
    assert [(x["output_column"],x["source_column"],x["lineage_level"]) for x in items]==[
        ("account_id","id","join_direct_projection"),
        ("adjusted","total","expression_dependency"),
        ("amount","total","join_direct_projection")]
    assert all(x["evidence"]["span"]["document_id"]==view["evidence"]["span"]["document_id"] for x in items)
    for item in items:
        span=item["evidence"]["span"]
        assert sql[span["start_offset"]:span["end_offset"]]==item["evidence"]["excerpt"]
    assert lineage_view(project,view["id"])==response
    short=lineage_view(project,view["id"],1)
    assert len(short["direct_column_projections"])==1
    assert short["omitted_direct_column_projections"]==2


def test_strict_expression_subsets_and_unsupported_negative_cases():
    cases={
        "SELECT id + 1 AS next_id FROM public.a":("next_id","id","expression_dependency"),
        "SELECT a.id AS id FROM public.a a JOIN public.b b ON a.id=b.id":
            ("id","id","join_direct_projection"),
    }
    for query,expected in cases.items():
        project=parse_canonical(
            "CREATE TABLE public.a(id integer);CREATE TABLE public.b(id integer);"
            f"CREATE VIEW public.v AS {query};","postgresql",Limits())
        project["id"]="scope"
        view=next(o for o in project["objects"] if o["kind"]=="view")
        items=lineage_view(project,view["id"])["direct_column_projections"]
        assert [(x["output_column"],x["source_column"],x["lineage_level"]) for x in items]==[expected],query

    unsupported=(
        "SELECT a.id FROM public.a a JOIN public.b b ON a.id=b.id WHERE b.id>0",
        "SELECT a.id FROM public.a a LEFT JOIN public.b b ON a.id=b.id",
        "SELECT a.id FROM public.a a JOIN public.b b ON a.id=b.missing",
        "SELECT a.id + b.id AS sum_id FROM public.a a JOIN public.b b ON a.id=b.id",
        "SELECT id + 'secret' AS unsafe FROM public.a",
        "SELECT COALESCE(id, 0) AS value FROM public.a",
        "SELECT id + 1 AS bad FROM public.a WHERE id>1",
        "SELECT a.id FROM public.a a JOIN public.b b ON a.id=b.id JOIN public.c c ON c.id=a.id",
    )
    for query in unsupported:
        project=parse_canonical("CREATE TABLE public.a(id integer);"
            "CREATE TABLE public.b(id integer);CREATE TABLE public.c(id integer);"
            f"CREATE VIEW public.v AS {query};","postgresql",Limits())
        project["id"]="scope"
        view=next(o for o in project["objects"] if o["kind"]=="view")
        assert lineage_view(project,view["id"])["direct_column_projections"]==[],query


def test_multihop_view_column_ancestry_is_proven_and_stable():
    sql="""CREATE TABLE public.accounts(id integer, amount integer);
CREATE VIEW public.base_view AS SELECT id AS account_id, amount FROM public.accounts;
CREATE VIEW public.second_view AS SELECT account_id AS identifier FROM public.base_view;
CREATE VIEW public.third_view AS SELECT identifier AS final_id FROM public.second_view;
"""
    project=parse_canonical(sql,"postgresql",Limits())
    project["id"]="project"
    objects={o["identity"]["name"]:o for o in project["objects"]}
    result=lineage_view(project,objects["third_view"]["id"],10)
    paths=result["column_paths"]
    assert len(paths)==1
    path=paths[0]
    assert path["output_column"]=="final_id"
    assert path["base_object"]==objects["accounts"]["id"]
    assert path["base_column"]=="id"
    assert path["hop_count"]==3
    assert path["resolution"]=="resolved"
    assert path["id"].startswith("lp1_")
    assert [x["source"] for x in path["steps"]]==[
        objects["second_view"]["id"],objects["base_view"]["id"],objects["accounts"]["id"]]
    for step in path["steps"]:
        span=step["evidence"]["span"]
        assert step["evidence"]["excerpt"]==sql[span["start_offset"]:span["end_offset"]]
    assert result==lineage_view(project,objects["third_view"]["id"],10)


def test_multi_hop_rejects_view_cycles_and_missing_source_evidence():
    sql="""CREATE TABLE public.accounts(id integer);
CREATE VIEW public.first AS SELECT id FROM public.accounts;
CREATE VIEW public.second AS SELECT id FROM public.first;
"""
    project=parse_canonical(sql,"postgresql",Limits())
    project["id"]="p"
    by_name={x["identity"]["name"]:x for x in project["objects"]}
    second=by_name["second"]
    from backend.lineage_paths import column_paths
    assert len(column_paths(project,second["id"])["column_paths"])==1
    by_name["first"]["evidence"]=None
    assert column_paths(project,second["id"])["column_paths"]==[]
    assert column_paths(project,second["id"])["unresolved_path_candidates"]>0

    # A synthetic persisted graph with an unresolved cycle cannot fabricate
    # even one terminal table-column ancestry path.
    cyclic={"id":"p","objects":[
        {"id":"v1","identity":{"name":"v1","namespace":"public","dialect":"postgresql"},
         "kind":"view","sql":"CREATE VIEW public.v1 AS SELECT id FROM public.v2;"},
        {"id":"v2","identity":{"name":"v2","namespace":"public","dialect":"postgresql"},
         "kind":"view","sql":"CREATE VIEW public.v2 AS SELECT id FROM public.v1;"},
    ],"edges":[
        {"source":"v1","target":"v2","type":"read"},
        {"source":"v2","target":"v1","type":"read"},
    ]}
    assert column_paths(cyclic,"v1")["column_paths"]==[]


def test_multihop_lineage_keeps_own_project_and_has_bounded_response(client):
    sql=b"""CREATE TABLE public.parent(id integer);
CREATE VIEW public.first AS SELECT id FROM public.parent;
CREATE VIEW public.second AS SELECT id FROM public.first;
"""
    project=client.post("/api/import?dialect=postgresql",files={
        "file":("paths.sql",sql)}).json()
    view=next(o for o in project["objects"] if o.get("identity",{}).get("name")=="second")
    endpoint=f'/api/projects/{project["id"]}/lineage'
    result=client.get(endpoint,params={"object":view["id"],"limit":1})
    assert result.status_code==200,result.text
    body=result.json()
    assert len(body["column_paths"])==1
    assert body["column_paths"][0]["hop_count"]==2
    assert body["omitted_column_paths"]==0
    assert "sql" not in body["column_paths"][0]


def test_mysql_and_mariadb_direct_view_lineage_is_explicit_case_sensitive_subset():
    for dialect in ("mysql","mariadb"):
        sql="""USE commerce;
CREATE TABLE orders(id integer, total integer);
CREATE VIEW order_export AS SELECT id AS order_id, total FROM orders;
"""
        data=parse_canonical(sql,dialect,Limits())
        data["id"]="dialect"
        view=next(o for o in data["objects"] if o["kind"]=="view")
        response=lineage_view(data,view["id"])
        rows=response["direct_column_projections"]
        assert [(x["output_column"],x["source_column"]) for x in rows]==[
            ("order_id","id"),("total","total")
        ], (dialect,response)
        assert all(x["evidence"]["span"]["document_id"]==view["evidence"]["span"]["document_id"] for x in rows)
        assert len(response["column_paths"])==2
        # The subset uses exactly resolved canonical names. It never guesses
        # platform-specific case-folding behavior.
        unknown_sql="""USE commerce;
CREATE TABLE Customer(id integer);
CREATE VIEW report AS SELECT id FROM customer;"""
        other=parse_canonical(unknown_sql,dialect,Limits())
        other["id"]="dialect"
        report=next(o for o in other["objects"] if o["kind"]=="view")
        assert lineage_view(other,report["id"])["direct_column_projections"]==[]


def test_cross_schema_join_and_view_ancestry_never_bind_same_named_other_schema():
    sql="""CREATE TABLE alpha.orders(id integer, amount integer);
CREATE TABLE beta.orders(id integer, amount integer);
CREATE VIEW reports.order_join AS SELECT a.id AS alpha_id, b.amount AS beta_amount
 FROM alpha.orders a JOIN beta.orders b ON a.id=b.id;
CREATE VIEW reports.order_alias AS SELECT alpha_id FROM reports.order_join;
"""
    data=parse_canonical(sql,"postgresql",Limits())
    data["id"]="scope"
    inventory={obj["identity"]["name"]+":"+str(obj["identity"]["namespace"]):obj
               for obj in data["objects"]}
    joined=inventory["order_join:reports"]
    response=lineage_view(data,joined["id"])
    rows=response["direct_column_projections"]
    assert len(rows)==2
    assert {(item["output_column"],item["target"]) for item in rows}=={
        ("alpha_id",inventory["orders:alpha"]["id"]),
        ("beta_amount",inventory["orders:beta"]["id"])}
    alias=inventory["order_alias:reports"]
    paths=lineage_view(data,alias["id"])["column_paths"]
    assert len(paths)==1
    assert paths[0]["base_object"]==inventory["orders:alpha"]["id"]
    assert paths[0]["hop_count"]==2
    assert paths[0]["base_column"]=="id"
