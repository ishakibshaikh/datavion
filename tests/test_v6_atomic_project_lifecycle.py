"""SQLite V6 project lifecycle must preserve tenant ownership on failures.

These direct repository tests are deterministic and use synthetic metadata only.
"""
import sqlite3

import pytest

from backend.errors import ProjectNotFound
from backend.repository import SQLiteProjectRepository
from backend.secured_repository import SecuredProjectRepository
from backend.security_identity import Identity, IdentityStore, PRINCIPAL


ANALYSIS = {"objects": [], "edges": [], "rules": [], "warnings": []}
ORG_A = "11111111-1111-4111-8111-111111111111"
ORG_B = "22222222-2222-4222-8222-222222222222"
USER_A = "33333333-3333-4333-8333-333333333333"


@pytest.fixture
def scoped(tmp_path):
    base = SQLiteProjectRepository(tmp_path / "workspace")
    identity = IdentityStore(tmp_path / "workspace", "")
    secured = SecuredProjectRepository(base, identity)
    token = PRINCIPAL.set(Identity(USER_A, "synthetic", ORG_A, "owner", "synthetic-session"))
    try:
        yield base, identity, secured
    finally:
        PRINCIPAL.reset(token)


def rows(base, table):
    with base.connection() as db:
        return db.execute(f"SELECT * FROM {table}").fetchall()


def test_scope_insert_failure_rolls_back_entire_project(scoped):
    base, _, secured = scoped
    with base.connection() as db:
        db.execute("""
            CREATE TRIGGER reject_scope BEFORE INSERT ON auth_project_scope
            BEGIN SELECT RAISE(ABORT, 'synthetic scope failure'); END
        """)
    with pytest.raises(sqlite3.IntegrityError, match="synthetic scope failure"):
        secured.create("fail.sql", ANALYSIS)
    assert rows(base, "projects") == []
    assert rows(base, "auth_project_scope") == []
    assert rows(base, "auth_audit") == []


def test_audit_insert_failure_rolls_back_project_and_ownership(scoped):
    base, _, secured = scoped
    with base.connection() as db:
        db.execute("""
            CREATE TRIGGER reject_create_audit
            BEFORE INSERT ON auth_audit
            WHEN NEW.action = 'create_project'
            BEGIN SELECT RAISE(ABORT, 'synthetic audit failure'); END
        """)
    with pytest.raises(sqlite3.IntegrityError, match="synthetic audit failure"):
        secured.create("fail.sql", ANALYSIS)
    assert rows(base, "projects") == []
    assert rows(base, "auth_project_scope") == []
    assert rows(base, "auth_audit") == []


def test_delete_rolls_back_reviews_project_scope_on_audit_failure(scoped):
    base, _, secured = scoped
    project = secured.create("ok.sql", ANALYSIS)
    key = project["id"]
    with base.connection() as db:
        db.execute(
            "INSERT INTO knowledge_reviews VALUES (?,?,?,?,?,?)",
            (key, "glossary", "synthetic", "confirmed", "Test review", 1.0),
        )
        db.execute("""
            CREATE TRIGGER reject_delete_audit
            BEFORE INSERT ON auth_audit
            WHEN NEW.action = 'delete_project'
            BEGIN SELECT RAISE(ABORT, 'synthetic audit failure'); END
        """)
    with pytest.raises(sqlite3.IntegrityError, match="synthetic audit failure"):
        secured.delete(key)
    assert secured.get(key) is not None
    assert len(rows(base, "projects")) == 1
    assert len(rows(base, "knowledge_reviews")) == 1
    assert len(rows(base, "auth_project_scope")) == 1

    with base.connection() as db:
        db.execute("DROP TRIGGER reject_delete_audit")
    secured.delete(key)
    assert rows(base, "projects") == []
    assert rows(base, "knowledge_reviews") == []
    assert rows(base, "auth_project_scope") == []
    actions = [r[4] for r in rows(base, "auth_audit")]
    assert actions == ["create_project", "delete_project"]


def test_cross_org_delete_is_denied_before_any_mutation(scoped):
    base, _, secured = scoped
    project = secured.create("north.sql", ANALYSIS)
    token = PRINCIPAL.set(Identity(USER_A, "synthetic", ORG_B, "owner", "synthetic-other"))
    try:
        with pytest.raises(ProjectNotFound):
            secured.delete(project["id"])
        with pytest.raises(ProjectNotFound):
            secured.get(project["id"])
    finally:
        PRINCIPAL.reset(token)
    assert len(rows(base, "projects")) == 1
    assert len(rows(base, "auth_project_scope")) == 1
    assert len(rows(base, "auth_audit")) == 1
