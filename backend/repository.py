"""Persist existing project JSON in the original SQLite layout."""

from __future__ import annotations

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
    def list_reviews(self, key: str) -> dict[tuple[str, str], dict]: ...
    def set_review(self, key: str, kind: str, candidate_id: str,
                   state: str, meaning: str | None) -> None: ...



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
            connection.execute(
                "CREATE TABLE IF NOT EXISTS knowledge_reviews("
                "project_id TEXT NOT NULL, kind TEXT NOT NULL, candidate_id TEXT NOT NULL,"
                "state TEXT NOT NULL, meaning TEXT, updated REAL NOT NULL,"
                "PRIMARY KEY(project_id,kind,candidate_id))"
            )
            yield connection

    def create(self, name: str, analysis: AnalysisResult) -> Project:
        key = str(uuid.uuid4())
        with self.connection() as connection:
            connection.execute(
                "INSERT INTO projects VALUES(?,?,?,?)", (key, name, time.time(), json.dumps(analysis))
            )
        return {"id": key, "name": name, **analysis}

    def create_for_org(self, name: str, analysis: AnalysisResult,
                       org_id: str, actor_id: str) -> Project:
        """Persist project, scope and audit as one SQLite transaction.

        Legacy create() is deliberately unchanged. Secure callers cannot
        observe an unclaimed project if scope/audit insertion fails.
        """
        key = str(uuid.uuid4())
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO projects VALUES(?,?,?,?)",
                (key, name, time.time(), json.dumps(analysis)),
            )
            db.execute(
                "INSERT INTO auth_project_scope(project_id,org_id) VALUES (?,?)",
                (key, org_id),
            )
            db.execute(
                "INSERT INTO auth_audit(created,org_id,actor_id,action,target)"
                " VALUES (?,?,?,?,?)",
                (time.time(), org_id, actor_id, "create_project", key),
            )
        return {"id": key, "name": name, **analysis}

    def delete_for_org(self, key: str, org_id: str, actor_id: str) -> None:
        """Guard and delete scoped project, reviews, mapping and audit atomically."""
        from .errors import ProjectNotFound

        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            owned = db.execute(
                "SELECT 1 FROM projects p JOIN auth_project_scope s"
                " ON p.id=s.project_id WHERE p.id=? AND s.org_id=?",
                (key, org_id),
            ).fetchone()
            if not owned:
                raise ProjectNotFound("Project not found")
            db.execute("DELETE FROM knowledge_reviews WHERE project_id=?", (key,))
            db.execute(
                "DELETE FROM auth_project_scope WHERE project_id=? AND org_id=?",
                (key, org_id),
            )
            db.execute("DELETE FROM projects WHERE id=?", (key,))
            db.execute(
                "INSERT INTO auth_audit(created,org_id,actor_id,action,target)"
                " VALUES (?,?,?,?,?)",
                (time.time(), org_id, actor_id, "delete_project", key),
            )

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


    def list_for_org(self, org_id: str) -> list[ProjectSummary]:
        """SQL join prevents other organization records entering this result."""
        with self.connection() as db:
            rows = db.execute(
                "SELECT p.id,p.name,p.created FROM projects p "
                "INNER JOIN auth_project_scope a ON a.project_id=p.id "
                "WHERE a.org_id=? ORDER BY p.created DESC", (org_id,)).fetchall()
        return [{"id": key, "name": name, "created": created}
                for key,name,created in rows]

    def get_for_org(self, key: str, org_id: str) -> Project | None:
        with self.connection() as db:
            row = db.execute(
                "SELECT p.name,p.analysis FROM projects p "
                "INNER JOIN auth_project_scope a ON a.project_id=p.id "
                "WHERE p.id=? AND a.org_id=?", (key,org_id)).fetchone()
        if row is None:
            return None
        return {"id": key, "name": row[0], **json.loads(row[1])}

    def delete(self, key: str) -> None:
        with self.connection() as connection:
            connection.execute("DELETE FROM knowledge_reviews WHERE project_id=?", (key,))
            connection.execute("DELETE FROM projects WHERE id=?", (key,))


    def list_reviews(self, key: str) -> dict[tuple[str, str], dict]:
        with self.connection() as connection:
            rows = connection.execute(
                "SELECT kind,candidate_id,state,meaning FROM knowledge_reviews "
                "WHERE project_id=?", (key,),
            ).fetchall()
        return {(kind, candidate_id): {"state": state, "meaning": meaning}
                for kind, candidate_id, state, meaning in rows}

    def set_review(self, key: str, kind: str, candidate_id: str,
                   state: str, meaning: str | None) -> None:
        with self.connection() as connection:
            # Same-transaction project existence guard prevents orphan review writes.
            exists = connection.execute("SELECT 1 FROM projects WHERE id=?", (key,)).fetchone()
            if not exists:
                from .errors import ProjectNotFound
                raise ProjectNotFound("Project not found")
            if state == "unreviewed":
                connection.execute(
                    "DELETE FROM knowledge_reviews WHERE project_id=? AND kind=? AND candidate_id=?",
                    (key, kind, candidate_id),
                )
            else:
                connection.execute(
                    "INSERT INTO knowledge_reviews(project_id,kind,candidate_id,state,meaning,updated)"
                    " VALUES(?,?,?,?,?,?) ON CONFLICT(project_id,kind,candidate_id)"
                    " DO UPDATE SET state=excluded.state,meaning=excluded.meaning,"
                    "updated=excluded.updated",
                    (key, kind, candidate_id, state, meaning, time.time()),
                )
