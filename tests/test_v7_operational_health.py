"""V7 local readiness, including secure bootstrap and failure paths."""
from fastapi.testclient import TestClient

from backend.config import Configuration
from backend.main import create_app


def test_local_readiness_legacy_and_missing_database(tmp_path):
    config = Configuration(tmp_path / "legacy")
    with TestClient(create_app(config), base_url="http://127.0.0.1") as client:
        result = client.get("/api/ready")
        assert result.status_code == 200
        assert result.json() == {"status": "ready"}
        (config.data_directory / "projects.sqlite").unlink()
        result = client.get("/api/ready")
        assert result.status_code == 503
        assert result.json() == {"status": "not_ready"}
        assert "schema" not in result.text


def test_secure_mode_readiness_requires_bootstrap_not_bearer(tmp_path):
    secret = "synthetic-v7-bootstrap-token-for-ci-only-000000000"
    config = Configuration(
        tmp_path / "secure", auth_required=True, bootstrap_token=secret,
    )
    with TestClient(create_app(config), base_url="http://127.0.0.1") as client:
        result = client.get("/api/ready")
        assert result.status_code == 503
        assert result.json() == {"status": "not_ready"}
        bootstrap = client.post("/api/auth/bootstrap", json={
            "setup_token": secret,
            "username": "owner",
            "password": "synthetic-long-password-123!",
            "organization": "Synthetic organization",
        })
        assert bootstrap.status_code == 201, bootstrap.text
        result = client.get("/api/ready")
        assert result.status_code == 200
        assert result.json() == {"status": "ready"}
        assert client.get("/api/projects").status_code == 401


def test_readiness_rejects_nonlocal_host(tmp_path):
    config = Configuration(tmp_path / "legacy")
    with TestClient(create_app(config), base_url="http://127.0.0.1") as client:
        response = client.get("/api/ready", headers={"Host": "example.invalid"})
        assert response.status_code == 400
