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
    assert all(x["review_state"] == "unreviewed" and x["source_span"] is None
               for x in result["rule_candidates"])
    assert all("sql" not in x for x in result["glossary_candidates"])
    assert all(set(x) == {"namespace", "origin", "object_count", "review_state",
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
                                "rule_candidates": 300}
    assert "PRIVATE SQL CONTENT" not in str(data)
