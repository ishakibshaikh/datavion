"""Persist existing project JSON in the original SQLite layout."""

import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Protocol

from .models import AnalysisResult, Project, ProjectSummary


class ProjectRepository(Protocol):
    def create(self, name: str, analysis: AnalysisResult) -> Project: ...
    def get(self, key: str) -> Project | None: ...
    def list(self) -> list[ProjectSummary]: ...
    def delete(self, key: str) -> None: ...


class SQLiteProjectRepository:
    def __init__(self, directory: Path):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = directory / "projects.sqlite"

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT,created REAL,analysis TEXT)"
            )
            yield connection

    def create(self, name: str, analysis: AnalysisResult) -> Project:
        key = str(uuid.uuid4())
        with self.connection() as connection:
            connection.execute(
                "INSERT INTO projects VALUES(?,?,?,?)", (key, name, time.time(), json.dumps(analysis))
            )
        return {"id": key, "name": name, **analysis}

    def get(self, key: str) -> Project | None:
        with self.connection() as connection:
            row = connection.execute("SELECT name,analysis FROM projects WHERE id=?", (key,)).fetchone()
        if row is None:
            return None
        return {"id": key, "name": row[0], **json.loads(row[1])}

    def list(self) -> list[ProjectSummary]:
        with self.connection() as connection:
            return [{"id": key, "name": name, "created": created} for key, name, created in connection.execute(
                "SELECT id,name,created FROM projects ORDER BY created DESC"
            )]

    def delete(self, key: str) -> None:
        with self.connection() as connection:
            connection.execute("DELETE FROM projects WHERE id=?", (key,))
