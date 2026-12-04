"""V7 operational metrics must be bounded, privacy-safe and admin-only."""
from fastapi.testclient import TestClient

from backend.config import Configuration
from backend.main import create_app
from backend.operational_metrics import OperationalCounters


def test_aggregate_metrics_have_only_fixed_labels():
    counters = OperationalCounters()
    counters.record("/api/projects/private-tenant-object", 404, 0.01)
    counters.record("/api/auth/login?secret=never-store", 401, 0.12)
    counters.record("/api/import", 503, 6.0)
    snapshot = counters.snapshot()
    text = str(snapshot)
    assert snapshot["requests"] == 3
    assert "private-tenant-object" not in text
    assert "never-store" not in text
    assert all(item["category"] in
               {"auth", "ingestion", "projects", "analysis", "other"}
               for item in snapshot["by_category_and_status"])
    assert sum(snapshot["latency_seconds"].values()) == 3


def test_operations_route_admin_only_and_legacy_denied(tmp_path):
    legacy = create_app(Configuration(tmp_path / "legacy"))
    with TestClient(legacy, base_url="http://127.0.0.1") as client:
        assert client.get("/api/auth/operations").status_code == 404
    secret = "synthetic-v7-metrics-bootstrap-secret-00000000"
    secure = create_app(Configuration(tmp_path / "secure",
                                      auth_required=True,
                                      bootstrap_token=secret))
    with TestClient(secure, base_url="http://127.0.0.1") as client:
        assert client.get("/api/auth/operations").status_code == 401
        boot = client.post("/api/auth/bootstrap", json={
            "setup_token": secret, "username": "owner",
            "password": "Synthetic-password-for-v7-123!",
            "organization": "Synthetic org",
        })
        assert boot.status_code == 201, boot.text
        login = client.post("/api/auth/login", json={
            "username": "owner",
            "password": "Synthetic-password-for-v7-123!",
        })
        assert login.status_code == 200, login.text
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        created = client.post("/api/auth/members", headers=headers, json={
            "username": "viewer", "role": "viewer",
            "password": "Synthetic-password-for-v7-123!",
        })
        assert created.status_code == 201, created.text
        viewer_login = client.post("/api/auth/login", json={
            "username": "viewer",
            "password": "Synthetic-password-for-v7-123!",
        })
        assert viewer_login.status_code == 200
        viewer_headers = {"Authorization": "Bearer " + viewer_login.json()["access_token"]}
        assert client.get("/api/auth/operations", headers=viewer_headers).status_code == 403
        response = client.get("/api/auth/operations", headers=headers)
        assert response.status_code == 200, response.text
        assert response.json()["scope"] == "local_process"
        assert response.json()["requests"] >= 4
        assert "Synthetic org" not in response.text
        assert login.json()["access_token"] not in response.text


def test_high_cardinality_project_ids_do_not_expand_metric_labels():
    import tracemalloc

    counters = OperationalCounters()
    tracemalloc.start()
    for i in range(10_000):
        counters.record(f"/api/projects/synthetic-private-{i}/health", 200, 0.01)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    report = counters.snapshot()
    assert report["requests"] == 10_000
    assert report["by_category_and_status"] == [
        {"category": "analysis", "status": "2xx", "count": 10_000}
    ]
    assert peak < (2 << 20)
