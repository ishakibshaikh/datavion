"""V7 offline workspace backup, verification and guarded restore.

Local operator utility only. The generated SQLite snapshot contains raw schema
definitions, local auth password hashes, session hashes and audit history.
Store it privately; this tool does not encrypt, upload or schedule backups.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

FORMAT = "datavion-workspace-backup-v1"
DATABASE = "projects.sqlite"
MANIFEST = "manifest.json"
CHUNK = 1 << 20


class BackupError(ValueError):
    """Expected operator error, with no database content in messages."""


def _hash(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while block := stream.read(CHUNK):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def _read_connection(path: Path) -> sqlite3.Connection:
    # mode=ro never creates a missing database; do not accept URL parameters
    # or operate on untrusted archives. SQLite may use the existing WAL.
    uri = "file:" + quote(path.resolve().as_posix(), safe="/:") + "?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=5)


def _check_database(path: Path) -> None:
    if path.is_symlink() or not path.is_file():
        raise BackupError("Workspace snapshot must be an ordinary SQLite file.")
    try:
        with closing(_read_connection(path)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            check = db.execute("PRAGMA integrity_check").fetchone()
            if check != ("ok",):
                raise BackupError("SQLite integrity check failed.")
            table = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='projects'"
            ).fetchone()
            if table is None:
                raise BackupError("Not a Datavion workspace snapshot.")
            columns = {
                row[1] for row in db.execute("PRAGMA table_info(projects)")
            }
            if not {"id", "name", "created", "analysis"}.issubset(columns):
                raise BackupError("Incompatible Datavion project schema.")
    except sqlite3.DatabaseError as exc:
        raise BackupError("Workspace snapshot could not be validated.") from exc


def backup_workspace(workspace: Path, destination: Path) -> dict:
    """Create a consistent online SQLite backup in a NEW private directory."""
    workspace = Path(workspace).resolve()
    destination = Path(destination).absolute()
    source = workspace / DATABASE
    if source.is_symlink() or not source.is_file():
        raise BackupError("No existing Datavion workspace database found.")
    if destination.exists() or destination.is_symlink():
        raise BackupError("Backup destination must not already exist.")
    if not destination.parent.is_dir():
        raise BackupError("Backup destination parent directory does not exist.")
    # Never put the backup inside the active workspace; it would contain
    # credentials and might be picked up by unrelated workspace utilities.
    if destination == workspace or workspace in destination.parents:
        raise BackupError("Backup destination must be outside the workspace.")

    _check_database(source)
    staged = Path(tempfile.mkdtemp(prefix=".datavion-backup-", dir=destination.parent))
    try:
        staged.chmod(0o700)
        target = staged / DATABASE
        with closing(_read_connection(source)) as origin, closing(sqlite3.connect(target)) as output:
            origin.execute("PRAGMA trusted_schema=OFF")
            origin.backup(output)
        target.chmod(0o600)
        _check_database(target)
        checksum, size = _hash(target)
        manifest = {
            "format": FORMAT,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "database_file": DATABASE,
            "sha256": checksum,
            "bytes": size,
        }
        with (staged / MANIFEST).open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, sort_keys=True, indent=2)
            stream.write("\n")
        (staged / MANIFEST).chmod(0o600)
        if destination.exists() or destination.is_symlink():
            raise BackupError("Backup destination became occupied.")
        staged.rename(destination)
        return manifest
    finally:
        if staged.exists():
            shutil.rmtree(staged)


def verify_backup(archive: Path) -> dict:
    archive = Path(archive).absolute()
    db_path = archive / DATABASE
    manifest_path = archive / MANIFEST
    if archive.is_symlink() or not archive.is_dir():
        raise BackupError("Backup directory is not valid.")
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise BackupError("Backup manifest is missing.")
    if manifest_path.stat().st_size > 4096:
        raise BackupError("Backup manifest exceeds limit.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BackupError("Backup manifest is invalid.") from exc
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT or (
        manifest.get("database_file") != DATABASE
    ) or not isinstance(manifest.get("bytes"), int) or (
        manifest["bytes"] <= 0 or isinstance(manifest["bytes"], bool)
    ) or not isinstance(manifest.get("sha256"), str) or (
        len(manifest["sha256"]) != 64
    ):
        raise BackupError("Unsupported backup manifest.")
    if db_path.is_symlink() or not db_path.is_file():
        raise BackupError("Backup database is missing.")
    checksum, size = _hash(db_path)
    if checksum != manifest["sha256"] or size != manifest["bytes"]:
        raise BackupError("Backup checksum or size mismatch.")
    _check_database(db_path)
    return manifest


def restore_workspace(archive: Path, destination: Path) -> dict:
    """Restore into a NEW directory only; never replace an existing workspace.

    The operator must stop every Datavion process using the destination.
    """
    manifest = verify_backup(archive)
    destination = Path(destination).absolute()
    if destination.exists() or destination.is_symlink():
        raise BackupError("Restore destination must not already exist.")
    if not destination.parent.is_dir():
        raise BackupError("Restore destination parent directory does not exist.")
    if destination == Path(archive).absolute() or Path(archive).absolute() in destination.parents:
        raise BackupError("Restore destination must be outside the backup.")
    # Stage beside the destination and publish only after checksum/integrity
    # verification. Interrupted copies must not appear as usable workspaces.
    staged = Path(tempfile.mkdtemp(prefix=".datavion-restore-", dir=destination.parent))
    try:
        staged.chmod(0o700)
        restored = staged / DATABASE
        with (Path(archive) / DATABASE).open("rb") as source, restored.open("xb") as sink:
            shutil.copyfileobj(source, sink, CHUNK)
        restored.chmod(0o600)
        if _hash(restored) != (manifest["sha256"], manifest["bytes"]):
            raise BackupError("Restored database checksum mismatch.")
        _check_database(restored)
        if destination.exists() or destination.is_symlink():
            raise BackupError("Restore destination became occupied.")
        staged.rename(destination)
        return manifest
    finally:
        if staged.exists():
            shutil.rmtree(staged)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("backup", help="Snapshot a local workspace")
    create.add_argument("--workspace", type=Path, required=True)
    create.add_argument("--output", type=Path, required=True)
    verify = commands.add_parser("verify", help="Verify a backup and SQLite integrity")
    verify.add_argument("--archive", type=Path, required=True)
    restore = commands.add_parser("restore", help="Restore to a new offline directory")
    restore.add_argument("--archive", type=Path, required=True)
    restore.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        if args.command == "backup":
            result = backup_workspace(args.workspace, args.output)
        elif args.command == "verify":
            result = verify_backup(args.archive)
        else:
            result = restore_workspace(args.archive, args.destination)
    except (BackupError, OSError) as exc:
        # Never print database contents or authentication material.
        print(f"Datavion backup operation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"status": "ok", "format": result["format"],
                      "bytes": result["bytes"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
