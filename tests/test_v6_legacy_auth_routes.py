"""Legacy single-user mode must not crash when V6-only endpoints are called."""
from fastapi.testclient import TestClient

from backend.config import Configuration
from backend.main import create_app


def test_legacy_identity_endpoints_fail_closed_without_internal_errors(tmp_path):
    with TestClient(create_app(Configuration(tmp_path / "legacy")),
                    base_url="http://127.0.0.1") as client:
        state = client.get("/api/auth/state")
        assert state.status_code == 200
        assert state.json() == {"required": False, "initialized": False}
        calls = [
            ("POST", "/api/auth/bootstrap", {
                "setup_token": "synthetic-bootstrap-token-for-tests-only-000000",
                "username": "owner", "password": "Synthetic-password-12345!",
                "organization": "Test organization",
            }),
            ("POST", "/api/auth/login", {
                "username": "owner", "password": "Synthetic-password-12345!",
            }),
            ("GET", "/api/auth/me", None),
            ("POST", "/api/auth/logout", None),
            ("GET", "/api/auth/orgs", None),
            ("POST", "/api/auth/orgs", {"name": "Other organization"}),
            ("POST", "/api/auth/switch", {"org_id": "synthetic-org"}),
            ("GET", "/api/auth/members", None),
            ("POST", "/api/auth/members", {
                "username": "member", "password": "Synthetic-password-12345!",
                "role": "viewer",
            }),
            ("POST", "/api/auth/members/invite", {
                "username": "member", "role": "viewer",
            }),
            ("PATCH", "/api/auth/members/synthetic-user", {"role": "viewer"}),
            ("DELETE", "/api/auth/members/synthetic-user", None),
            ("PUT", "/api/auth/password", {
                "current_password": "Synthetic-password-12345!",
                "new_password": "Synthetic-updated-password-12345!",
            }),
            ("GET", "/api/auth/audit", None),
            ("POST", "/api/auth/retention", {"days": 90}),
        ]
        for method, path, body in calls:
            response = client.request(method, path, json=body)
            assert response.status_code == 404, (method, path, response.text)
            assert response.json() == {"detail": "Authentication is not configured."}
        # The legacy schema service remains independently available.
        assert client.get("/api/projects").status_code == 200
