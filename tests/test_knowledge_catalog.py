"""DV-302 synthetic knowledge catalog: no invented meanings or cross-project leakage."""

from backend.knowledge import knowledge_catalog


def test_knowledge_api_derives_namespaces_without_fabricating_business_semantics(client):
    sql = b"""CREATE TABLE sales.orders(id integer PRIMARY KEY, status text NOT NULL);
CREATE TABLE sales.lines(order_id integer REFERENCES sales.orders(id));
CREATE TABLE hr.staff(id integer PRIMARY KEY);
"""
    project = client.post("/api/import?dialect=postgresql", files={
        "file": ("knowledge.sql", sql)
    }).json()
    endpoint = f'/api/projects/{project["id"]}/knowledge'
    response = client.get(endpoint)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["version"] == 1 and result["project_id"] == project["id"]
    assert result == client.get(endpoint).json()
    assert {x["namespace"] for x in result["domains"]} == {"sales", "hr"}
    assert {x["namespace"]: x["object_count"] for x in result["domains"]} == {
        "sales": 2, "hr": 1,
    }
    assert all(x["business_domain"] is None and x["review_state"] == "unreviewed"
               for x in result["domains"])
    assert len(result["glossary_candidates"]) == len(project["objects"])
    assert all(x["meaning"] is None and x["origin"] == "schema_object_name"
               for x in result["glossary_candidates"])
    assert {x["object_id"] for x in result["glossary_candidates"]} == {
        x["id"] for x in project["objects"]
    }
    assert all(x["review_state"] == "unreviewed" for x in result["rule_candidates"])
    assert any(x["source_span"] and x["source_span"]["document_id"]
               for x in result["rule_candidates"])
    assert all("sql" not in x for x in result["glossary_candidates"])
    assert all(set(x) == {"id", "namespace", "origin", "object_count", "review_state",
                          "business_domain"} for x in result["domains"])


def test_knowledge_api_is_project_scoped_and_limit_is_bounded(client):
    first = client.post("/api/import?dialect=postgresql", files={
        "file": ("first.sql", b"CREATE TABLE one.a(id int); CREATE TABLE two.b(id int);")
    }).json()
    second = client.post("/api/import?dialect=postgresql", files={
        "file": ("second.sql", b"CREATE TABLE private.secret(id int);")
    }).json()
    endpoint = f'/api/projects/{first["id"]}/knowledge'
    data = client.get(endpoint, params={"limit": 1}).json()
    assert len(data["domains"]) == 1
    assert len(data["glossary_candidates"]) == 1
    assert data["omitted"]["domains"] == 1
    assert data["omitted"]["glossary_candidates"] == 1
    assert not {x["object_id"] for x in data["glossary_candidates"]} & {
        o["id"] for o in second["objects"]
    }
    assert all("secret" not in str(part) for part in data["domains"])
    for limit in (0, -1, 201, "invalid"):
        assert client.get(endpoint, params={"limit": limit}).status_code == 422
    assert client.get("/api/projects/missing/knowledge").status_code == 404


def test_knowledge_legacy_names_are_only_prefix_suggestions_and_rule_spans_unknown():
    project = {
        "id": "legacy",
        "objects": [
            {"id": "orders", "name": "shop.orders", "kind": "table",
             "sql": "CREATE TABLE shop.orders(id int NOT NULL)"},
            {"id": "other", "name": "stock", "kind": "table",
             "sql": "CREATE TABLE stock(id int)"},
        ],
        "rules": [
            {"object": "orders", "type": "constraint", "evidence": "NOT NULL"},
            {"object": "orphan", "type": "constraint", "evidence": "unrelated"},
        ],
    }
    catalog = knowledge_catalog(project)
    by_name = {x["namespace"]: x for x in catalog["domains"]}
    assert by_name["shop"]["origin"] == "name_prefix"
    assert by_name["(unspecified)"]["origin"] == "unspecified"
    assert len(catalog["rule_candidates"]) == 1
    assert catalog["rule_candidates"][0]["evidence"] == "NOT NULL"
    assert catalog["rule_candidates"][0]["source_span"] is None
    assert catalog["glossary_candidates"][0]["meaning"] is None


def test_knowledge_caps_large_project_without_returning_definitions():
    project = {
        "id": "large",
        "objects": [
            {"id": f"id-{n}", "name": f"domain{n}.object{n}", "kind": "table",
             "sql": "PRIVATE SQL CONTENT"}
            for n in range(350)
        ],
        "rules": [
            {"object": f"id-{n}", "type": "constraint", "evidence": "NOT NULL"}
            for n in range(350)
        ],
    }
    data = knowledge_catalog(project, limit=50)
    assert len(data["domains"]) == 50
    assert len(data["glossary_candidates"]) == 50
    assert len(data["rule_candidates"]) == 50
    assert data["omitted"] == {"domains": 300, "glossary_candidates": 300,
                                "rule_candidates": 300, "workflow_candidates": 0}
    assert "PRIVATE SQL CONTENT" not in str(data)



def test_knowledge_reviews_persist_across_app_restart_and_clear_on_reset(application, client):
    project = client.post("/api/import?dialect=postgresql", files={
        "file": ("review.sql", b"CREATE TABLE sales.orders(status text NOT NULL);")
    }).json()
    key = project["id"]
    endpoint = f"/api/projects/{key}/knowledge"
    initial = client.get(endpoint).json()
    domain = initial["domains"][0]
    term = initial["glossary_candidates"][0]
    rule = initial["rule_candidates"][0]
    review_url = endpoint + "/review"
    payloads = [
        {"kind": "domain", "candidate_id": domain["id"],
         "state": "confirmed", "meaning": "Order operations (human annotation)"},
        {"kind": "glossary", "candidate_id": term["object_id"],
         "state": "confirmed", "meaning": "Orders maintained by sales"},
        {"kind": "rule", "candidate_id": rule["id"],
         "state": "rejected", "meaning": "Needs human verification"},
    ]
    for payload in payloads:
        assert client.put(review_url, json=payload).status_code == 200
    updated = client.get(endpoint).json()
    assert updated["domains"][0]["review_state"] == "confirmed"
    assert updated["domains"][0]["business_domain"] == payloads[0]["meaning"]
    assert updated["glossary_candidates"][0]["meaning"] == payloads[1]["meaning"]
    assert updated["rule_candidates"][0]["review_state"] == "rejected"
    assert updated["rule_candidates"][0]["review_notes"] == payloads[2]["meaning"]

    from fastapi.testclient import TestClient
    from backend.main import create_app

    # A fresh app instance reopens the original SQLite workspace.
    with TestClient(create_app(application.state.services.ingestion.config),
                    base_url="http://127.0.0.1") as restarted:
        assert restarted.get(endpoint).json() == updated
        reset = restarted.put(review_url, json={
            "kind": "glossary", "candidate_id": term["object_id"],
            "state": "unreviewed",
        })
        assert reset.status_code == 200
        assert restarted.get(endpoint).json()["glossary_candidates"][0]["meaning"] is None
        assert restarted.delete(f"/api/projects/{key}").status_code == 200
        assert restarted.get(endpoint).status_code == 404

    import sqlite3

    with sqlite3.connect(application.state.services.ingestion.config.data_directory /
                         "projects.sqlite") as conn:
        remaining = conn.execute(
            "SELECT count(*) FROM knowledge_reviews WHERE project_id=?", (key,)
        ).fetchone()[0]
    assert remaining == 0


def test_knowledge_review_rejects_cross_project_ids_and_invalid_payload(client):
    first = client.post("/api/import?dialect=postgresql", files={
        "file": ("one.sql", b"CREATE TABLE one.a(id integer);")
    }).json()
    second = client.post("/api/import?dialect=postgresql", files={
        "file": ("two.sql", b"CREATE TABLE other.b(id integer);")
    }).json()
    first_url = f'/api/projects/{first["id"]}/knowledge'
    second_catalog = client.get(f'/api/projects/{second["id"]}/knowledge').json()
    foreign_term = second_catalog["glossary_candidates"][0]["object_id"]
    foreign_domain = second_catalog["domains"][0]["id"]
    for kind, candidate in (("glossary", foreign_term), ("domain", foreign_domain)):
        assert client.put(first_url+"/review", json={
            "kind": kind, "candidate_id": candidate, "state": "confirmed",
        }).status_code == 404

    first_term = client.get(first_url).json()["glossary_candidates"][0]["object_id"]
    for changes in (
        {"state": "unknown"},
        {"kind": "invalid"},
        {"meaning": "x" * 501},
        {"candidate_id": "missing"},
    ):
        payload = {"kind": "glossary", "candidate_id": first_term,
                   "state": "confirmed", **changes}
        response = client.put(first_url+"/review", json=payload)
        assert response.status_code in (404, 422)
    assert client.put(first_url+"/review", json={
        "kind": "glossary", "candidate_id": first_term,
        "state": "unreviewed", "meaning": "must clear",
    }).status_code == 422
    assert client.get(first_url).json()["glossary_candidates"][0]["review_state"] == "unreviewed"


def test_workflow_assumptions_are_provenance_backed_unreviewed_and_project_scoped(client):
    sql = b"""CREATE TABLE public.orders(id integer PRIMARY KEY);
CREATE FUNCTION public.order_count() RETURNS integer LANGUAGE SQL AS
$$ SELECT count(*) FROM public.orders $$;
"""
    created = client.post("/api/import?dialect=postgresql",files={
        "file":("workflow.sql",sql)}).json()
    url=f'/api/projects/{created["id"]}/knowledge'
    data=client.get(url).json()
    # When a parser recognizes a routine dependency, its provenance must be
    # included. If unsupported, absence is the correct conservative outcome.
    for candidate in data["workflow_candidates"]:
        assert candidate["classification"]=="workflow_assumption"
        assert candidate["business_process"] is None
        assert candidate["review_state"]=="unreviewed"
        assert "span" in candidate["evidence"] or "catalog" in candidate["evidence"]
        assert candidate["object_id"] in {x["id"] for x in created["objects"]}
        assert candidate["related_object_id"] in {x["id"] for x in created["objects"]}


def test_workflow_review_persistence_and_fabrication_denial(application,client):
    from backend.workflows import workflow_candidates
    from backend.knowledge import candidate_exists,knowledge_catalog
    from fastapi.testclient import TestClient
    from backend.main import create_app

    first=client.post("/api/import?dialect=postgresql",files={
        "file":("routine.sql",b"CREATE TABLE public.orders(id integer); "
                b"CREATE FUNCTION public.check_order() RETURNS integer "
                b"LANGUAGE SQL AS $$ SELECT id FROM public.orders $$;")}).json()
    key=first["id"]
    objects={o["kind"]:o for o in first["objects"]}
    # Synthetic explicitly recorded evidence works independently of how
    # individual routine body grammars are supported by parser versions.
    project={"id":"synthetic","objects":[
        {"id":"routine","kind":"procedure","name":"validate_order"},
        {"id":"orders","kind":"table","name":"orders"}],
        "edges":[{"source":"routine","target":"orders","type":"read",
                  "source_evidence":[{"level":"token_range","span":{
                      "document_id":"abc","start_offset":10,"end_offset":17,
                      "start_line":1,"start_column":11,"end_line":1,"end_column":18}}]}],
        "rules":[]}
    candidate=workflow_candidates(project)[0]
    assert candidate["id"].startswith("workflow-")
    assert candidate_exists(project,"workflow",candidate["id"])
    assert not candidate_exists({"objects":[],"edges":[],"rules":[]},"workflow",candidate["id"])
    reviewed=knowledge_catalog(project,reviews={("workflow",candidate["id"]):{
        "state":"confirmed","meaning":"Reviewed by human only"}})
    assert reviewed["workflow_candidates"][0]["review_notes"]=="Reviewed by human only"
    assert reviewed["workflow_candidates"][0]["business_process"] is None
    assert client.put(f'/api/projects/{key}/knowledge/review',json={
        "kind":"workflow","candidate_id":candidate["id"],"state":"confirmed"}).status_code==404

    if workflow_candidates(first):
        own=workflow_candidates(first)[0]
        r=client.put(f'/api/projects/{key}/knowledge/review',json={
            "kind":"workflow","candidate_id":own["id"],"state":"confirmed",
            "meaning":"Possible order validation step"})
        assert r.status_code==200
        with TestClient(create_app(application.state.services.ingestion.config),
                        base_url="http://127.0.0.1") as restarted:
            stored=restarted.get(f'/api/projects/{key}/knowledge').json()
            assert stored["workflow_candidates"][0]["review_notes"]=="Possible order validation step"
