"""V5 full-phase deterministic versioning, what-if and modernization tests."""
import json

from fastapi.testclient import TestClient

from backend.canonical import parse_canonical
from backend.change_reports import markdown_report, report_data
from backend.change_scenarios import impact_paths, preview_change
from backend.config import Limits
from backend.main import create_app
from backend.modernization import health_catalog
from backend.schema_diff import compare_snapshots


BEFORE = """
CREATE TABLE sales.customer(id integer PRIMARY KEY, name text);
CREATE TABLE sales.order_entry(id integer, customer_id integer REFERENCES sales.customer(id));
CREATE TABLE sales.old_record(id integer);
CREATE VIEW sales.customer_report AS SELECT id AS customer_id FROM sales.customer;
CREATE VIEW sales.dashboard AS SELECT customer_id FROM sales.customer_report;
"""
AFTER = """
-- whitespace and source offsets intentionally differ
CREATE TABLE sales.customer (id integer PRIMARY KEY, name varchar(160), status integer);
CREATE TABLE sales.order_entry(id integer, customer_id integer REFERENCES sales.customer(id));
CREATE VIEW sales.customer_report AS SELECT id AS customer_id FROM sales.customer;
CREATE VIEW sales.dashboard AS SELECT customer_id FROM sales.customer_report;
CREATE TABLE sales.shipments(id integer);
"""


def inventory(sql, project_id):
    value = parse_canonical(sql, "postgresql", Limits())
    value["id"] = project_id
    value["name"] = project_id
    return value


def by_name(project):
    return {obj["identity"]["name"]: obj for obj in project["objects"]}


def test_v5_version_diff_tracks_add_drop_column_type_constraints_and_provenance():
    before = inventory(BEFORE, "before")
    after = inventory(AFTER, "after")
    result = compare_snapshots(before, after)
    assert result["counts"] == {"added": 1, "removed": 1, "modified": 1, "unchanged": 3}
    by_label = {row["label"]: row for row in result["changes"]}
    assert by_label["sales.shipments"]["status"] == "added"
    assert by_label["sales.old_record"]["status"] == "removed"
    modified = by_label["sales.customer"]
    assert modified["status"] == "modified"
    columns = next(x for x in modified["changes"] if x["kind"] == "columns")
    assert columns["added"] == ["status"]
    assert columns["removed"] == []
    assert any(item["name"] == "name" for item in columns["modified"])
    assert modified["before_object"] == by_name(before)["customer"]["id"]
    assert modified["after_object"] == by_name(after)["customer"]["id"]
    assert modified["before_evidence"]["span"]["document_id"]
    assert compare_snapshots(before, after) == result
    assert compare_snapshots(before, after, 1)["omitted_changes"] == 2
    assert result["certainty"] == "recorded_metadata_delta_not_runtime_behavior"


def test_v5_does_not_infer_renames_quoted_case_or_formatting_equivalence():
    left = inventory('CREATE TABLE app."Account"(id integer); '
                     'CREATE TABLE app."account"(id integer);', "left")
    right = inventory('CREATE TABLE app."account" (id integer); '
                      'CREATE TABLE app."ACCount" (id integer);', "right")
    result = compare_snapshots(left, right)
    assert result["counts"]["added"] == 1
    assert result["counts"]["removed"] == 1
    assert result["counts"]["unchanged"] == 1
    assert all(item["status"] != "modified" for item in result["changes"])
    formatted = inventory(' -- comment\n CREATE TABLE app."Account" (id integer);', "format")
    a = inventory('CREATE TABLE app."Account"(id integer);', "original")
    assert compare_snapshots(a, formatted)["counts"]["unchanged"] == 1


def test_v5_explainable_impact_and_no_execution_hypothesis():
    project = inventory(BEFORE, "p")
    ids = by_name(project)
    customer = ids["customer"]["id"]
    trace = impact_paths(project, customer)
    deps = {row["object"]: row for row in trace["dependents"]}
    assert deps[ids["order_entry"]["id"]]["distance"] == 1
    assert deps[ids["customer_report"]["id"]]["distance"] == 1
    deep = deps[ids["dashboard"]["id"]]
    assert deep["distance"] == 2
    assert [(step["dependent"], step["dependency"]) for step in deep["path"]] == [
        (ids["dashboard"]["id"], ids["customer_report"]["id"]),
        (ids["customer_report"]["id"], customer)]
    assert all(step["evidence"] for step in deep["path"])
    result = preview_change(project, "drop_object", customer)
    assert result["scenario_only"] is True
    assert result["executed"] is False and result["persisted"] is False
    assert result["object_impact"]["total_dependents"] >= 3
    assert "not confirmed runtime failures" in result["object_impact"]["notice"]
    assert all(row["certainty"] == "review_required_not_confirmed_breakage"
               for row in result["object_impact"]["dependents"])
    assert impact_paths(project, customer, 1)["omitted_dependents"] >= 2


def test_v5_column_hypothesis_evidence_fk_view_and_unknown():
    project = inventory(BEFORE, "p")
    ids = by_name(project)
    root = ids["customer"]["id"]
    scenario = preview_change(project, "drop_column", root, column="id")
    refs = scenario["column_impact"]["verified_references"]
    assert any(row["kind"] == "foreign_key_reference_not_dataflow"
               and row["object"] == ids["order_entry"]["id"] for row in refs)
    assert any(row["kind"] == "verified_view_projection_or_expression"
               and row["object"] == ids["customer_report"]["id"] for row in refs)
    assert scenario["before"] is not None and scenario["after"] == {"exists": False}
    assert "unknown" in scenario["warnings"][1]
    changed = preview_change(project, "change_column_type", root,
                             column="name", new_type="varchar(128)")
    assert changed["after"]["proposed_type"] == "varchar(128)"
    added = preview_change(project, "add_column", root, column="new_flag",
                           new_type="integer")
    assert added["column_impact"]["verified_references"] == []


def test_v5_health_findings_are_candidates_with_provenance_and_no_fake_metrics():
    project = inventory(
        "CREATE TABLE app.unkeyed(id integer, note text);"
        "CREATE TABLE app.root(id integer PRIMARY KEY);"
        "CREATE TABLE app.bad(id integer REFERENCES app.missing(id));", "health")
    result = health_catalog(project)
    assert result["project_id"] == "health"
    assert result["total_findings"] >= 2
    assert all(x["classification"] == "metadata_derived_candidate" for x in result["findings"])
    assert all(x["review_state"] == "unreviewed" for x in result["findings"])
    assert all(x["recommendation"] and x["verify_before_action"] for x in result["findings"])
    assert any(x["kind"] == "unrecorded_primary_key" for x in result["findings"])
    assert any(x["kind"] == "unresolved_dependency" for x in result["findings"])
    assert health_catalog(project) == result
    assert health_catalog(project, 1)["omitted_findings"] == result["total_findings"] - 1
    assert not any("milliseconds" in json.dumps(x) for x in result["findings"])


def test_v5_json_markdown_report_escapes_untrusted_names_and_never_emits_sql():
    before = inventory(BEFORE, "before")
    after = inventory(AFTER, "after")
    after["name"] = '<script>alert("pwn")</script> | hostile'
    data = report_data(after, health_catalog(after),
                       compare_snapshots(before, after))
    markdown = markdown_report(data)
    assert "<script>" not in markdown
    assert "&lt;" in markdown
    assert "## Version comparison" in markdown
    assert "## Schema health and modernization candidates" in markdown
    assert "DROP TABLE" not in markdown
    assert markdown == markdown_report(data)
    assert len(markdown) < 64000


def test_v5_api_persistence_snapshot_scope_validation_and_repeatability(client, application):
    base = client.post("/api/import?dialect=postgresql",
                       files={"file": ("before.sql", BEFORE.encode())}).json()
    target = client.post("/api/import?dialect=postgresql",
                         files={"file": ("after.sql", AFTER.encode())}).json()
    root = f'/api/projects/{target["id"]}'
    diff = client.get(root + "/diff", params={"baseline": base["id"]})
    assert diff.status_code == 200, diff.text
    assert diff.json()["counts"]["modified"] == 1
    object_id = by_name(target)["customer"]["id"]
    what = client.post(root + "/what-if", json={"operation": "drop_object",
                                                "object_id": object_id})
    assert what.status_code == 200, what.text
    assert what.json()["persisted"] is False
    report = client.get(root + "/modernization/report", params={
        "baseline": base["id"], "format": "markdown"})
    assert report.status_code == 200, report.text
    scenario_report = client.get(root + "/modernization/report", params={
        "baseline": base["id"], "format": "markdown",
        "operation": "drop_object", "object_id": object_id})
    assert scenario_report.status_code == 200, scenario_report.text
    assert "Hypothetical change" in scenario_report.text
    assert "Recorded downstream objects" in scenario_report.text
    assert "CREATE TABLE" not in scenario_report.text
    scenario_json = client.get(root + "/modernization/report", params={
        "baseline": base["id"], "operation": "drop_object",
        "object_id": object_id}).json()
    assert scenario_json["scenario"]["scenario_only"] is True
    assert scenario_json["scenario"]["persisted"] is False
    assert report.headers["content-type"].startswith("text/markdown")
    assert "attachment" in report.headers["content-disposition"]
    assert "Version comparison" in report.text
    assert client.get(root + "/health").status_code == 200
    assert client.get(root + "/modernization/report", params={
        "baseline": base["id"]}).json()["comparison"] == diff.json()

    # Calling the API did not save a new project, mutate a schema, or alter
    # the original on-disk SQLite JSON.
    assert client.get(f'/api/projects/{target["id"]}').json() == target
    assert len(client.get("/api/projects").json()) == 2
    with TestClient(create_app(application.state.services.ingestion.config),
                    base_url="http://127.0.0.1") as restarted:
        assert restarted.get(root + "/diff", params={
            "baseline": base["id"]}).json() == diff.json()
        assert restarted.get(root + "/health").json() == client.get(root + "/health").json()

    assert client.get(root + "/diff", params={
        "baseline": "another-project"}).status_code == 404
    assert client.post(root + "/what-if", json={
        "operation": "drop_object", "object_id": "another-project-object"}).status_code == 404
    assert client.get("/api/projects/unavailable/health").status_code == 404
    assert client.post(root + "/what-if", json={
        "operation": "change_column_type", "object_id": object_id,
        "column": "id", "new_type": "integer; DROP TABLE app.root"}).status_code == 422
    assert client.post(root + "/what-if", json={
        "operation": "drop_column", "object_id": object_id,
        "column": "missing"}).status_code == 422
    assert client.get(root + "/modernization/report", params={
        "object_id": object_id}).status_code == 422
    assert client.get(root + "/modernization/report", params={
        "operation": "drop_column", "object_id": object_id,
        "column": "unrecorded"}).status_code == 422
    assert client.get(root + "/diff", params={
        "baseline": target["id"]}).status_code == 422
    assert client.get(root + "/diff", params={
        "baseline": base["id"], "limit": 101}).status_code == 422


def test_v5_cross_dialect_and_legacy_mixed_comparison_rejected(client):
    pg = client.post("/api/import?dialect=postgresql",
                     files={"file": ("same.sql", b"CREATE TABLE public.a(id integer);")}).json()
    mysql = client.post("/api/import?dialect=mysql",
                        files={"file": ("same.sql", b"CREATE TABLE a(id integer);")}).json()
    legacy = client.post("/api/import",
                         files={"file": ("same.sql", b"CREATE TABLE a(id integer);")}).json()
    path = f'/api/projects/{pg["id"]}/diff'
    assert client.get(path, params={"baseline": mysql["id"]}).status_code == 422
    assert client.get(path, params={"baseline": legacy["id"]}).status_code == 422


def test_v5_modernization_review_is_project_scoped_persistent_and_resettable(client, application):
    sql=b"CREATE TABLE public.audit_review_candidate(id integer, value text);"
    first=client.post("/api/import?dialect=postgresql",files={
        "file":("a.sql",sql)}).json()
    second=client.post("/api/import?dialect=postgresql",files={
        "file":("b.sql",sql)}).json()
    url=f'/api/projects/{first["id"]}/health'
    health=client.get(url).json()
    assert health["findings"]
    entry=next(x for x in health["findings"] if x["kind"]=="unrecorded_primary_key")
    review=f'/api/projects/{first["id"]}/modernization/review'
    response=client.put(review,json={"candidate_id":entry["id"],
        "state":"confirmed","meaning":"Review with schema owner; not a measured defect"})
    assert response.status_code==200,response.text
    confirmed=client.get(url).json()
    updated=next(x for x in confirmed["findings"] if x["id"]==entry["id"])
    assert updated["review_state"]=="confirmed"
    assert updated["review_notes"]=="Review with schema owner; not a measured defect"
    other=client.get(f'/api/projects/{second["id"]}/health').json()
    assert other["findings"][0]["review_state"]=="unreviewed"
    with TestClient(create_app(application.state.services.ingestion.config),
                    base_url="http://127.0.0.1") as restarted:
        assert restarted.get(url).json()==confirmed
        export=restarted.get(f'/api/projects/{first["id"]}/modernization/report').json()
        assert export["health"]["findings"][0]["review_state"]=="confirmed"
    assert client.put(review,json={"candidate_id":"foreign-candidate","state":"confirmed"}).status_code==404
    assert client.put(review,json={"candidate_id":entry["id"],
        "state":"unreviewed","meaning":"must be null"}).status_code==422
    assert client.put(review,json={"candidate_id":entry["id"],
        "state":"unreviewed","meaning":None}).status_code==200
    assert client.get(url).json()["findings"][0]["review_state"]=="unreviewed"
    assert client.put(review,json={"candidate_id":entry["id"],
        "state":"confirmed","meaning":"x"*501}).status_code==422
    assert client.get(f'/api/projects/{second["id"]}/health').json()==other


def test_v5_cycle_duplicate_edge_and_self_reference_cannot_invent_impact():
    project={"id":"cycles","name":"cycles","objects":[
        {"id":"a","name":"a","kind":"table","sql":"","columns":[]},
        {"id":"b","name":"b","kind":"view","sql":"","columns":[]},
        {"id":"c","name":"c","kind":"view","sql":"","columns":[]},
    ],"edges":[
        {"source":"b","target":"a","type":"read","evidence":"FROM a"},
        {"source":"b","target":"a","type":"read","evidence":"FROM a"},
        {"source":"c","target":"b","type":"read","evidence":"FROM b"},
        {"source":"a","target":"c","type":"read","evidence":"FROM c"},
        {"source":"a","target":"a","type":"read","evidence":"FROM a"},
    ]}
    result=impact_paths(project,"a")
    assert [(row["object"],row["distance"]) for row in result["dependents"]]==[
        ("b",1),("c",2)]
    assert len(result["dependents"][1]["path"])==2
    assert all(step["certainty"]=="legacy_dependency_unverified_span"
               for row in result["dependents"] for step in row["path"])
    assert result==impact_paths(project,"a")


def test_v5_duplicate_identity_refuses_ambiguous_comparison():
    from backend.errors import ImportRejected

    left=inventory("CREATE TABLE app.a(id integer);","before")
    right=inventory("CREATE TABLE app.a(id integer);","after")
    right["objects"].append(dict(right["objects"][0]))
    try:
        compare_snapshots(left,right)
    except ImportRejected as error:
        assert "Ambiguous duplicate object identity" in str(error)
    else:
        raise AssertionError("Duplicate canonical identity was silently compared")


def test_v5_legacy_and_partial_diagnostics_are_prominent_uncertainty():
    project={"id":"legacy","name":"legacy","objects":[
        {"id":"legacy.a","name":"legacy.a","kind":"table",
         "sql":"CREATE TABLE legacy.a(id integer);",
         "columns":[{"name":"id","definition":"integer"}]},
    ],"edges":[],"rules":[],"warnings":[]}
    newer={**project,"id":"legacy2","name":"legacy2"}
    result=compare_snapshots(project,newer)
    assert result["counts"]["unchanged"]==1
    assert any("Legacy heuristic" in warning for warning in result["warnings"])
    partial=inventory("CREATE TABLE app.a(id integer);","partial")
    partial["partial_analysis"]=True
    partial["diagnostics"]=[{"code":"unsupported_construct","message":"Synthetic"}]
    other=inventory("CREATE TABLE app.a(id integer);","other")
    result=compare_snapshots(partial,other)
    assert result["warnings"] and "before" in result["warnings"][0]
    health=health_catalog(partial)
    assert any(row["kind"]=="partial_metadata" for row in health["findings"])


def test_v5_high_coupling_is_graph_count_observation_only():
    objects=[{"id":"root","name":"root","kind":"table",
              "sql":"CREATE TABLE root(id integer);","columns":[]}]
    objects.extend({"id":f"dep{i}","name":f"dep{i}","kind":"view",
                    "sql":"CREATE VIEW dep AS SELECT 1;","columns":[]}
                   for i in range(9))
    project={"id":"coupled","name":"coupled","objects":objects,
             "edges":[{"source":f"dep{i}","target":"root","type":"read"}
                      for i in range(9)],"rules":[],"warnings":[]}
    signals=health_catalog(project)
    coupling=next(x for x in signals["findings"]
                  if x["kind"]=="high_dependency_coupling")
    assert "9 recorded incoming dependencies" in coupling["detail"]
    assert "runtime" in coupling["detail"]
    assert coupling["review_state"]=="unreviewed"
