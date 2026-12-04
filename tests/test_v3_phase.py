"""V3 complete-phase synthetic integration acceptance, not customer certification."""

from fastapi.testclient import TestClient

from backend.main import create_app


def test_v3_import_graph_business_review_column_lineage_and_restart(application,client):
    sql=b"""CREATE TABLE operations.orders(id integer PRIMARY KEY,total integer CHECK(total >= 0));
CREATE TABLE operations.payments(order_id integer REFERENCES operations.orders(id),amount integer);
CREATE VIEW operations.order_payment_summary AS SELECT o.id AS order_id,
 p.amount + 1 AS adjusted_payment
 FROM operations.orders o JOIN operations.payments p ON o.id=p.order_id;
CREATE FUNCTION operations.order_audit() RETURNS integer LANGUAGE SQL AS
$$ SELECT id FROM operations.orders $$;
"""
    imported=client.post("/api/import?dialect=postgresql",files={
        "file":("v3-integrated.sql",sql)})
    assert imported.status_code==200,imported.text
    first=imported.json()
    project_id=first["id"]
    names={obj["identity"]["name"]:obj for obj in first["objects"]}
    assert {"orders","payments","order_payment_summary","order_audit"} <= set(names)
    base=f"/api/projects/{project_id}"
    graph=client.get(base+"/graph",params={"object":names["orders"]["id"]}).json()
    assert graph["nodes"][0]["id"]==names["orders"]["id"]
    assert any(x["type"]=="foreign key" for x in graph["edges"])
    assert graph["project_id"]==project_id
    assert graph["omitted_nodes"]>=0
    assert all(x["source_evidence"] for x in graph["edges"] if x["type"]=="foreign key")

    lineage=client.get(base+"/lineage",params={"object":names["order_payment_summary"]["id"]})
    assert lineage.status_code==200,lineage.text
    result=lineage.json()
    assert result["dataflow_status"]=="bounded_projection_or_expression"
    rows=result["direct_column_projections"]
    assert {(x["output_column"],x["lineage_level"]) for x in rows}=={
        ("order_id","join_direct_projection"),
        ("adjusted_payment","expression_dependency")}
    assert len(result["column_paths"])==2
    assert all(x["resolution"]=="resolved" for x in result["column_paths"])
    assert all(x["evidence"]["span"]["document_id"] for x in rows)

    catalog=client.get(base+"/knowledge").json()
    assert catalog["project_id"]==project_id
    assert catalog["rule_candidates"]
    assert len(catalog["workflow_candidates"]) >= 1
    assert all(x["classification"]=="workflow_assumption"
               for x in catalog["workflow_candidates"])
    # A recognized routine read dependency produces only a candidate, not
    # an asserted sequence of business steps.
    if catalog["workflow_candidates"]:
        candidate=catalog["workflow_candidates"][0]
        assert candidate["business_process"] is None
        review=client.put(base+"/knowledge/review",json={
            "kind":"workflow","candidate_id":candidate["id"],"state":"confirmed",
            "meaning":"Human confirmation of dependency, not workflow order"})
        assert review.status_code==200,review.text
    term=catalog["glossary_candidates"][0]
    assert client.put(base+"/knowledge/review",json={
        "kind":"glossary","candidate_id":term["object_id"],"state":"confirmed",
        "meaning":"Customer-maintained local definition"}).status_code==200

    with TestClient(create_app(application.state.services.ingestion.config),
                    base_url="http://127.0.0.1") as restarted:
        after=restarted.get(base+"/knowledge").json()
        entry=next(x for x in after["glossary_candidates"] if x["object_id"]==term["object_id"])
        assert entry["meaning"]=="Customer-maintained local definition"
        assert restarted.get(base+"/lineage",params={
            "object":names["order_payment_summary"]["id"]}).json()==result


def test_v3_import_same_schema_preserves_graph_node_and_column_ancestry_identity(client):
    sql=b"""CREATE TABLE public.inventory(id integer);
CREATE VIEW public.inventory_ref AS SELECT id AS inventory_id FROM public.inventory;
"""
    first=client.post("/api/import?dialect=postgresql",files={
        "file":("same.sql",sql)}).json()
    second=client.post("/api/import?dialect=postgresql",files={
        "file":("same.sql",sql)}).json()
    ids1={o["id"] for o in first["objects"]}
    ids2={o["id"] for o in second["objects"]}
    assert ids1==ids2
    for left,right in ((first,second),):
        a=next(o["id"] for o in left["objects"] if o["kind"]=="view")
        b=next(o["id"] for o in right["objects"] if o["kind"]=="view")
        g1=client.get(f'/api/projects/{left["id"]}/graph',params={"object":a}).json()
        g2=client.get(f'/api/projects/{right["id"]}/graph',params={"object":b}).json()
        assert [(e["id"],e["type"]) for e in g1["edges"]]==[
            (e["id"],e["type"]) for e in g2["edges"]]
        l1=client.get(f'/api/projects/{left["id"]}/lineage',params={"object":a}).json()
        l2=client.get(f'/api/projects/{right["id"]}/lineage',params={"object":b}).json()
        assert l1["column_paths"]==l2["column_paths"]
        assert l1["direct_column_projections"]==l2["direct_column_projections"]
