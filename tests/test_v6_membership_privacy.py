"""V6: membership rosters must not leak usernames to low-privilege users."""
from fastapi.testclient import TestClient

from backend.config import Configuration
from backend.main import create_app


def test_member_roster_is_admin_only(tmp_path):
    secret = "synthetic-test-bootstrap-secret-at-least-32-characters"
    password = "Synthetic-only-strong-password-123!"
    app = create_app(Configuration(tmp_path / "secure", auth_required=True,
                                   bootstrap_token=secret))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/api/auth/bootstrap", json={
            "setup_token": secret, "username": "owner",
            "password": password, "organization": "Synthetic org",
        })
        assert response.status_code == 201, response.text

        def auth(username):
            response = client.post("/api/auth/login", json={
                "username": username, "password": password,
            })
            assert response.status_code == 200, response.text
            return {"Authorization": "Bearer " + response.json()["access_token"]}

        owner = auth("owner")
        for username, role in [("viewer", "viewer"), ("editor", "editor"),
                               ("admin", "admin")]:
            response = client.post("/api/auth/members", headers=owner, json={
                "username": username, "password": password, "role": role,
            })
            assert response.status_code == 201, response.text

        for username in ("viewer", "editor"):
            response = client.get("/api/auth/members", headers=auth(username))
            assert response.status_code == 403
            assert "owner" not in response.text
        for role_header in (owner, auth("admin")):
            response = client.get("/api/auth/members", headers=role_header)
            assert response.status_code == 200, response.text
            assert {member["username"] for member in response.json()} == {
                "owner", "viewer", "editor", "admin",
            }
