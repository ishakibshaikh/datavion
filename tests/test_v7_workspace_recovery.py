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
