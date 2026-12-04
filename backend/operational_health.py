"""Local-only V7 readiness: deliberately no schema, actor or secret disclosure."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from urllib.parse import quote

from .config import Configuration


def workspace_ready(config: Configuration) -> bool:
    path = config.data_directory / "projects.sqlite"
    if not path.is_file() or path.is_symlink():
        return False
    uri = "file:" + quote(path.resolve().as_posix(), safe="/:") + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            # A minimal bounded schema query, not a full integrity check.
            # Use the offline backup utility for integrity verification.
            db.execute("SELECT 1 FROM projects LIMIT 1").fetchone()
            if config.auth_required:
                return db.execute(
                    "SELECT 1 FROM auth_users LIMIT 1"
                ).fetchone() is not None
            return True
    except (sqlite3.DatabaseError, sqlite3.OperationalError, OSError):
        return False
