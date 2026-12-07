"""Run a fully offline, disposable API acceptance journey for Datavion.

Never connects to customer databases, makes external AI calls, or touches the
configured DATAVION_DATA directory. Results report assertions only, not SQL,
tokens, account names, or credentials. For live integrations use the established
CI database and browser jobs separately.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import Configuration
from scripts.workspace_backup import backup_workspace, restore_workspace, verify_backup

SCHEMA_BEFORE = b"""CREATE TABLE public.orders(id integer PRIMARY KEY, total integer);
CREATE TABLE public.payments(id integer PRIMARY KEY,
  order_id integer REFERENCES public.orders(id));
CREATE VIEW public.order_summary AS SELECT id AS order_id FROM public.orders;
"""
SCHEMA_AFTER = b"""CREATE TABLE public.orders(id integer PRIMARY KEY,
  total numeric, status integer);
CREATE TABLE public.payments(id integer PRIMARY KEY,
  order_id integer REFERENCES public.orders(id));
CREATE VIEW public.order_summary AS SELECT id AS order_id FROM public.orders;
CREATE TABLE public.shipments(id integer PRIMARY KEY);
"""
SETUP = "synthetic-acceptance-bootstrap-token-only-000000000000"
PASSWORD = "Synthetic-Acceptance-Password-Not-For-Use-123!"


class AcceptanceFailure(RuntimeError):
    """A synthetic product feature failed an executable acceptance assertion."""


def _require(response, expected: int, feature: str):
    if response.status_code != expected:
        # Do not leak response bodies or identity/data-bearing payloads.
        raise AcceptanceFailure(f"{feature}: HTTP {response.status_code}, expected {expected}")
    return response.json()


def _import(client, sql: bytes, name: str, headers=None):
    return _require(
        client.post("/api/import?dialect=postgresql", files={"file": (name, sql)},
                    headers=headers or {}),
        200, "schema_import",
    )


def run_acceptance(root: Path) -> list[str]:
    """Run against disposable workspaces, even when env points to real data."""
    # backend.main exports an eagerly constructed module-level ASGI app.
    # Isolate that import so this CLI cannot initialize the operator's DB.
    keys = ("DATAVION_DATA", "DATAVION_AUTH_REQUIRED", "DATAVION_BOOTSTRAP_TOKEN")
    previous = {key: os.environ.get(key) for key in keys}
    os.environ["DATAVION_DATA"] = str(root / "module-import-only")
    os.environ["DATAVION_AUTH_REQUIRED"] = "0"
    os.environ.pop("DATAVION_BOOTSTRAP_TOKEN", None)
    try:
        from backend.main import create_app
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    return _run_acceptance(root, create_app)


def _run_acceptance(root: Path, create_app) -> list[str]:
    """Exercise real handlers with only synthetic data and isolated storage."""
    checks: list[str] = []
    legacy = root / "legacy"
    with TestClient(create_app(Configuration(legacy)),
                    base_url="http://127.0.0.1") as client:
        assert _require(client.get("/api/ready"), 200, "local_readiness") == {
            "status": "ready",
        }
        before = _import(client, SCHEMA_BEFORE, "before.sql")
        after = _import(client, SCHEMA_AFTER, "after.sql")
        checks.append("schema_import_and_readiness")

        project = after["id"]
        path = f"/api/projects/{project}"
        ids = {obj["identity"]["name"]: obj["id"] for obj in after["objects"]}
        assert {"orders", "payments", "order_summary", "shipments"} <= set(ids)
        assert len(_require(client.get("/api/projects"), 200, "project_list")) == 2
        assert _require(client.get(path), 200, "project_read")["id"] == project
        graph = _require(client.get(path + "/graph", params={"object": ids["orders"]}),
                         200, "dependency_graph")
        assert graph["project_id"] == project and graph["nodes"]
        assert _require(client.get(path + "/graph-search", params={"q": "orders"}),
                        200, "graph_search")
        checks.append("explorer_and_graph")

        catalog = _require(client.get(path + "/knowledge"), 200, "knowledge")
        assert catalog["project_id"] == project
        assert _require(client.get(path + "/lineage", params={"object": ids["order_summary"]}),
                        200, "lineage")["project_id"] == project
        checks.append("knowledge_and_lineage")

        answer = _require(client.post(path + "/ask", json={
            "question": "orders", "use_ai": False,
        }), 200, "local_ai_evidence")
        assert "evidence" in answer
        checks.append("provider_free_ai_evidence")

        delta = _require(client.get(path + "/diff", params={"baseline": before["id"]}),
                         200, "version_diff")
        assert delta["counts"]["added"] >= 1
        _require(client.post(path + "/what-if", json={
            "operation": "drop_object", "object_id": ids["orders"],
        }), 200, "what_if")
        _require(client.get(path + "/impact", params={"object": ids["orders"]}),
                 200, "impact")
        _require(client.get(path + "/health"), 200, "health")
        _require(client.get(path + "/modernization/report", params={"format": "json"}),
                 200, "report")
        assert client.get(path + "/modernization/report",
                          params={"format": "markdown"}).status_code == 200
        checks.append("change_impact_health_and_reports")

    secured = root / "secured"
    with TestClient(create_app(Configuration(
        secured, auth_required=True, bootstrap_token=SETUP,
    )), base_url="http://127.0.0.1") as client:
        assert _require(client.get("/api/ready"), 503, "secure_before_bootstrap") == {
            "status": "not_ready",
        }
        organization = _require(client.post("/api/auth/bootstrap", json={
            "setup_token": SETUP, "username": "owner",
            "password": PASSWORD, "organization": "Synthetic North",
        }), 201, "secure_bootstrap")["organization_id"]
        assert _require(client.get("/api/ready"), 200, "secure_ready") == {
            "status": "ready",
        }
        token = _require(client.post("/api/auth/login", json={
            "username": "owner", "password": PASSWORD,
        }), 200, "secure_login")["access_token"]
        headers = {"Authorization": "Bearer " + token}
        north_id = _import(client, SCHEMA_BEFORE, "north.sql", headers)["id"]
        south = _require(client.post("/api/auth/orgs", json={
            "name": "Synthetic South",
        }, headers=headers), 201, "organization_create")["id"]
        south_token = _require(client.post("/api/auth/switch", json={
            "org_id": south,
        }, headers=headers), 200, "organization_switch")["access_token"]
        south_headers = {"Authorization": "Bearer " + south_token}
        south_id = _import(client, SCHEMA_AFTER, "south.sql", south_headers)["id"]
        assert _require(client.get("/api/projects", headers=headers),
                        200, "north_list")[0]["id"] == north_id
        assert _require(client.get("/api/projects", headers=south_headers),
                        200, "south_list")[0]["id"] == south_id
        assert client.get(f"/api/projects/{north_id}", headers=south_headers).status_code == 404
        assert client.get(f"/api/projects/{south_id}", headers=headers).status_code == 404
        assert _require(client.get("/api/auth/operations", headers=headers),
                        200, "operations_metrics")
        checks.append("secure_auth_tenant_isolation_and_metrics")

        archive = root / "private-backup"
        backup_workspace(secured, archive)
        verify_backup(archive)
        checks.append("online_backup_integrity")

    restored = root / "restored"
    restore_workspace(root / "private-backup", restored)
    with TestClient(create_app(Configuration(restored, auth_required=True)),
                    base_url="http://127.0.0.1") as recovered:
        new_token = _require(recovered.post("/api/auth/login", json={
            "username": "owner", "password": PASSWORD,
        }), 200, "recovered_login")["access_token"]
        initial = {"Authorization": "Bearer " + new_token}
        back_north = _require(recovered.post("/api/auth/switch", json={
            "org_id": organization,
        }, headers=initial), 200, "recovered_switch")["access_token"]
        north_headers = {"Authorization": "Bearer " + back_north}
        assert {p["id"] for p in _require(recovered.get(
            "/api/projects", headers=north_headers), 200, "recovered_projects")} == {north_id}
        assert recovered.get(f"/api/projects/{south_id}", headers=north_headers).status_code == 404
        checks.append("restored_workspace_isolation")

    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Disposable offline Datavion acceptance check")
    parser.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory(prefix="datavion-acceptance-") as work:
            checks = run_acceptance(Path(work))
    except (AcceptanceFailure, AssertionError, OSError, RuntimeError) as exc:
        # Never print an exception's payload, which could contain private data.
        print(json.dumps({"status": "failed", "check": type(exc).__name__}))
        return 1
    print(json.dumps({"status": "passed", "checks": checks, "count": len(checks)},
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
