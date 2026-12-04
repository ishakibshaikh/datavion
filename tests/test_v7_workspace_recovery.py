"""V7 synthetic local workspace disaster-recovery tests.

Never use real customer databases or credentials in this suite.
"""
import json
import sqlite3

import pytest

from scripts.workspace_backup import (
    BackupError, backup_workspace, restore_workspace, verify_backup,
)


def make_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    with sqlite3.connect(workspace / "projects.sqlite") as db:
        db.execute("CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT, created REAL, analysis TEXT)")
        db.execute("INSERT INTO projects VALUES ('synthetic-1', 'Synthetic', 1.0, '{}')")
        db.execute("CREATE TABLE auth_users (id TEXT, password_hash BLOB)")
        db.execute("INSERT INTO auth_users VALUES ('fake-user', X'010203')")
    return workspace


def test_snapshot_verify_restore_in_new_directory(tmp_path):
    workspace = make_workspace(tmp_path)
    backup = tmp_path / "private-backup"
    manifest = backup_workspace(workspace, backup)
    assert manifest["format"] == "datavion-workspace-backup-v1"
    assert manifest["bytes"] > 0
    assert len(manifest["sha256"]) == 64
    assert verify_backup(backup) == manifest
    restored = tmp_path / "restored"
    assert restore_workspace(backup, restored) == manifest
    with sqlite3.connect(restored / "projects.sqlite") as db:
        assert db.execute("SELECT name FROM projects").fetchone() == ("Synthetic",)
        assert db.execute("SELECT id FROM auth_users").fetchone() == ("fake-user",)


def test_snapshot_is_independent_of_subsequent_live_writes(tmp_path):
    workspace = make_workspace(tmp_path)
    backup = tmp_path / "backup"
    backup_workspace(workspace, backup)
    with sqlite3.connect(workspace / "projects.sqlite") as db:
        db.execute("INSERT INTO projects VALUES ('synthetic-2', 'Later', 2.0, '{}')")
    restored = tmp_path / "restore"
    restore_workspace(backup, restored)
    with sqlite3.connect(restored / "projects.sqlite") as db:
        assert db.execute("SELECT COUNT(*) FROM projects").fetchone() == (1,)


def test_corrupt_backup_rejected_without_destination_creation(tmp_path):
    workspace = make_workspace(tmp_path)
    backup = tmp_path / "backup"
    backup_workspace(workspace, backup)
    with (backup / "projects.sqlite").open("ab") as stream:
        stream.write(b"synthetic-corruption")
    with pytest.raises(BackupError, match="checksum"):
        verify_backup(backup)
    restored = tmp_path / "not-created"
    with pytest.raises(BackupError, match="checksum"):
        restore_workspace(backup, restored)
    assert not restored.exists()


def test_existing_destination_is_never_overwritten(tmp_path):
    workspace = make_workspace(tmp_path)
    backup = tmp_path / "backup"
    backup_workspace(workspace, backup)
    with pytest.raises(BackupError, match="already exist"):
        backup_workspace(workspace, backup)
    destination = tmp_path / "existing"
    destination.mkdir()
    sentinel = destination / "do-not-overwrite.txt"
    sentinel.write_text("unchanged")
    with pytest.raises(BackupError, match="already exist"):
        restore_workspace(backup, destination)
    assert sentinel.read_text() == "unchanged"


def test_invalid_or_fake_backup_denied(tmp_path):
    fake = tmp_path / "fake"
    fake.mkdir()
    (fake / "projects.sqlite").write_bytes(b"not a real SQLite database")
    (fake / "manifest.json").write_text(json.dumps({
        "format": "datavion-workspace-backup-v1",
        "database_file": "projects.sqlite",
        "bytes": 1,
        "sha256": "0" * 64,
    }))
    with pytest.raises(BackupError):
        verify_backup(fake)
    with pytest.raises(BackupError, match="No existing"):
        backup_workspace(tmp_path / "missing", tmp_path / "unused")



def test_interrupted_restore_keeps_target_absent(tmp_path, monkeypatch):
    import shutil

    workspace = make_workspace(tmp_path)
    backup = tmp_path / "backup"
    backup_workspace(workspace, backup)
    original = shutil.copyfileobj

    def interrupt_copy(source, target, length):
        original(source, target, length)
        raise OSError("synthetic interrupted copy")

    monkeypatch.setattr("scripts.workspace_backup.shutil.copyfileobj", interrupt_copy)
    restored = tmp_path / "restored"
    with pytest.raises(OSError, match="interrupted"):
        restore_workspace(backup, restored)
    assert not restored.exists()
    assert not list(tmp_path.glob(".datavion-restore-*"))



def test_backup_rejects_incompatible_project_table(tmp_path):
    workspace = tmp_path / "incompatible"
    workspace.mkdir()
    with sqlite3.connect(workspace / "projects.sqlite") as db:
        db.execute("CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT)")
    with pytest.raises(BackupError, match="Incompatible"):
        backup_workspace(workspace, tmp_path / "not-created")
    assert not (tmp_path / "not-created").exists()


def test_symlinked_backup_content_denied(tmp_path):
    workspace = make_workspace(tmp_path)
    backup = tmp_path / "backup"
    backup_workspace(workspace, backup)
    linked = tmp_path / "linked"
    try:
        linked.symlink_to(backup, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is unavailable on this host")
    with pytest.raises(BackupError, match="not valid"):
        verify_backup(linked)


def test_backup_outside_workspace_only(tmp_path):
    workspace = make_workspace(tmp_path)
    with pytest.raises(BackupError, match="outside the workspace"):
        backup_workspace(workspace, workspace / "inside")


def test_cli_returns_sanitized_status(tmp_path, capsys):
    from scripts.workspace_backup import main
    workspace = make_workspace(tmp_path)
    archive = tmp_path / "backup"
    assert main(["backup", "--workspace", str(workspace), "--output", str(archive)]) == 0
    captured = capsys.readouterr()
    assert "synthetic-1" not in captured.out
    assert json.loads(captured.out)["status"] == "ok"
    assert main(["verify", "--archive", str(archive)]) == 0


def test_real_v6_secure_workspace_recovers_organization_scope(tmp_path):
    from fastapi.testclient import TestClient

    from backend.config import Configuration
    from backend.main import create_app

    source = tmp_path / "secure-source"
    setup = "synthetic-recovery-bootstrap-secret-000000000000"
    password = "Synthetic-test-only-password-123!"
    with TestClient(create_app(Configuration(
        source, auth_required=True, bootstrap_token=setup,
    )), base_url="http://127.0.0.1") as client:
        boot = client.post("/api/auth/bootstrap", json={
            "setup_token": setup, "username": "owner",
            "password": password, "organization": "First org",
        })
        assert boot.status_code == 201, boot.text
        first = boot.json()["organization_id"]
        logged = client.post("/api/auth/login", json={
            "username": "owner", "password": password,
        })
        assert logged.status_code == 200, logged.text
        original = {"Authorization": "Bearer " + logged.json()["access_token"]}

        imported = client.post(
            "/api/import?dialect=postgresql", headers=original,
            files={"file": ("first.sql", b"CREATE TABLE public.first_table(id integer);")},
        )
        assert imported.status_code == 200, imported.text
        first_project = imported.json()["id"]
        other = client.post("/api/auth/orgs", headers=original,
                            json={"name": "Second org"})
        assert other.status_code == 201, other.text
        second = other.json()["id"]
        switched = client.post("/api/auth/switch", headers=original,
                               json={"org_id": second})
        assert switched.status_code == 200, switched.text
        southern = {"Authorization": "Bearer " + switched.json()["access_token"]}
        imported_second = client.post(
            "/api/import?dialect=postgresql", headers=southern,
            files={"file": ("second.sql", b"CREATE TABLE public.second_table(id integer);")},
        )
        assert imported_second.status_code == 200, imported_second.text
        second_project = imported_second.json()["id"]
        # SQLite online backup while this authorized source process is active.
        backup = tmp_path / "secure-backup"
        backup_workspace(source, backup)
        assert verify_backup(backup)["bytes"] > 0

    target = tmp_path / "secure-restored"
    restore_workspace(backup, target)
    with TestClient(create_app(Configuration(
        target, auth_required=True,
    )), base_url="http://127.0.0.1") as restored:
        relog = restored.post("/api/auth/login", json={
            "username": "owner", "password": password,
        })
        assert relog.status_code == 200, relog.text
        initial = {"Authorization": "Bearer " + relog.json()["access_token"]}

        def scoped(org_id):
            switched = restored.post("/api/auth/switch", headers=initial,
                                     json={"org_id": org_id})
            assert switched.status_code == 200, switched.text
            return {"Authorization": "Bearer " + switched.json()["access_token"]}

        north = scoped(first)
        south = scoped(second)
        north_ids = {p["id"] for p in restored.get(
            "/api/projects", headers=north).json()}
        south_ids = {p["id"] for p in restored.get(
            "/api/projects", headers=south).json()}
        assert north_ids == {first_project}
        assert south_ids == {second_project}
        assert restored.get(f"/api/projects/{first_project}",
                            headers=south).status_code == 404
        assert restored.get(f"/api/projects/{second_project}",
                            headers=north).status_code == 404
