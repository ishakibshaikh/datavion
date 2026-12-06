"""V6 local SQLite identity and organization security boundary.

Bearer secrets are never persisted: SHA-256 digests and expiration only.
Passwords use per-user PBKDF2-HMAC-SHA256 with a random 256-bit salt.
"""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from fastapi import HTTPException

ROLES = {"owner": 4, "admin": 3, "editor": 2, "viewer": 1}
USERNAME = re.compile(r"[a-z][a-z0-9_.-]{2,63}\Z")
PRINCIPAL: ContextVar["Identity | None"] = ContextVar("datavion_identity", default=None)
SESSION_SECONDS = 12 * 3600
HASH_ROUNDS = 260_000
# Bound process-local login accounting even with many distinct invalid usernames.
MAX_TRACKED_LOGIN_FAILURES = 1024


@dataclass(frozen=True)
class Identity:
    user_id: str
    username: str
    org_id: str
    role: str
    session_hash: str


def current() -> Identity:
    actor = PRINCIPAL.get()
    if actor is None:
        raise HTTPException(401, "Authentication required.")
    return actor


def require(min_role: str) -> Identity:
    actor = current()
    if ROLES[actor.role] < ROLES[min_role]:
        raise HTTPException(403, "Insufficient organization permissions.")
    return actor


def _digest(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ROUNDS)


def _username(value: str) -> str:
    normal = value.strip().lower()
    if not USERNAME.fullmatch(normal):
        raise HTTPException(422, "Invalid account username.")
    return normal


class IdentityStore:
    def __init__(self, directory: Path, bootstrap_secret: str):
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = directory / "projects.sqlite"
        self.bootstrap_secret = bootstrap_secret
        self.failures: dict[str, tuple[int, float]] = {}
        self.lock = Lock()
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS auth_users(
                  id TEXT PRIMARY KEY,username TEXT NOT NULL UNIQUE,
                  salt BLOB NOT NULL, password_hash BLOB NOT NULL,created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS auth_orgs(
                  id TEXT PRIMARY KEY,name TEXT NOT NULL,created REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS auth_members(
                  org_id TEXT NOT NULL,user_id TEXT NOT NULL,
                  role TEXT NOT NULL CHECK(role IN ('owner','admin','editor','viewer')),
                  PRIMARY KEY(org_id,user_id));
                CREATE TABLE IF NOT EXISTS auth_sessions(
                  token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,
                  org_id TEXT NOT NULL,expires REAL NOT NULL,revoked INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS auth_project_scope(
                  project_id TEXT PRIMARY KEY,org_id TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS auth_project_scope_org
                  ON auth_project_scope(org_id,project_id);
                CREATE TABLE IF NOT EXISTS auth_audit(
                  id INTEGER PRIMARY KEY AUTOINCREMENT,created REAL NOT NULL,
                  org_id TEXT NOT NULL,actor_id TEXT NOT NULL,
                  action TEXT NOT NULL,target TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS auth_audit_org_time
                  ON auth_audit(org_id,created DESC);
            """)

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            yield db

    def has_users(self) -> bool:
        with self.connection() as db:
            return db.execute("SELECT 1 FROM auth_users LIMIT 1").fetchone() is not None

    def _add_user(self, db, username: str, password: str) -> str:
        username = _username(username)
        if not 12 <= len(password) <= 128:
            raise HTTPException(422, "Password must have 12–128 characters.")
        salt = secrets.token_bytes(32)
        uid = str(uuid.uuid4())
        try:
            db.execute("INSERT INTO auth_users VALUES (?,?,?,?,?)",
                       (uid, username, salt, _digest(password, salt), time.time()))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Account could not be created.") from None
        return uid

    def bootstrap(self, setup_token: str, username: str, password: str, name: str) -> dict:
        if not self.bootstrap_secret or not hmac.compare_digest(
                setup_token.encode(), self.bootstrap_secret.encode()):
            raise HTTPException(403, "Bootstrap denied.")
        if not 1 <= len(name.strip()) <= 80:
            raise HTTPException(422, "Invalid organization name.")
        with self.connection() as db:
            # SQLite serialized writer lock prevents concurrent bootstrap races.
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM auth_users LIMIT 1").fetchone():
                raise HTTPException(409, "Bootstrap already completed.")
            uid = self._add_user(db, username, password)
            oid = str(uuid.uuid4())
            db.execute("INSERT INTO auth_orgs VALUES (?,?,?)",
                       (oid, name.strip(), time.time()))
            db.execute("INSERT INTO auth_members VALUES (?,?,?)", (oid, uid, "owner"))
            self._audit(db, oid, uid, "organization_bootstrap", oid)
        return {"username": _username(username), "organization_id": oid}

    def _audit(self, db, org_id: str, actor_id: str, action: str, target: str):
        # Stable allowlisted action labels only. Targets are random IDs,
        # never schema SQL, usernames, provider prompts or credentials.
        db.execute("INSERT INTO auth_audit(created,org_id,actor_id,action,target)"
                   " VALUES (?,?,?,?,?)",
                   (time.time(), org_id, actor_id, action, target[:128]))

    def audit_action(self, action: str, target: str = ""):
        actor = current()
        if not re.fullmatch(r"[a-z_]{3,48}", action):
            raise ValueError("Unsafe audit action label")
        with self.connection() as db:
            self._audit(db, actor.org_id, actor.user_id, action, target)

    def login(self, username: str, password: str) -> dict:
        try:
            name = _username(username)
        except HTTPException:
            name = "invalid"
        with self.lock:
            count, until = self.failures.get(name, (0, 0.0))
            if until > time.monotonic():
                raise HTTPException(429, "Too many login attempts.")
        with self.connection() as db:
            row = db.execute("SELECT id,salt,password_hash FROM auth_users WHERE username=?",
                             (name,)).fetchone()
            # Hash a dummy salt even for missing users, reducing username timing.
            salt = row[1] if row else b"\0" * 32
            passed = _digest(password, salt)
            good = bool(row and hmac.compare_digest(passed, row[2]))
            if not good:
                with self.lock:
                    count, until = self.failures.get(name, (0, 0.0))
                    # A hostile client can submit unlimited distinct usernames.
                    # Evict the oldest observed entries before the map grows.
                    # This is memory safety, NOT a substitute for network-level
                    # distributed rate limiting in the future V7 deployment.
                    if name not in self.failures and len(self.failures) >= MAX_TRACKED_LOGIN_FAILURES:
                        oldest = next(iter(self.failures))
                        del self.failures[oldest]
                    self.failures[name] = (
                        count + 1 if until <= time.monotonic() else count,
                        time.monotonic() + 60 if count >= 4 else 0.0)
                raise HTTPException(401, "Invalid credentials.")
            org = db.execute(
                "SELECT org_id FROM auth_members WHERE user_id=? ORDER BY org_id LIMIT 1",
                (row[0],)).fetchone()
            if not org:
                raise HTTPException(401, "Invalid credentials.")
            token = self._new_session(db, row[0], org[0])
            self._audit(db, org[0], row[0], "login", row[0])
        with self.lock:
            self.failures.pop(name, None)
        return {"access_token": token, "token_type": "bearer",
                "expires_in": SESSION_SECONDS}

    def _new_session(self, db, uid: str, org: str) -> str:
        token = secrets.token_urlsafe(48)
        db.execute("INSERT INTO auth_sessions VALUES (?,?,?,?,0)",
                   (hashlib.sha256(token.encode()).hexdigest(), uid,
                    org, time.time() + SESSION_SECONDS))
        return token

    def authenticate(self, token: str) -> Identity:
        if not 32 <= len(token) <= 256 or not re.fullmatch(r"[A-Za-z0-9_-]+", token):
            raise HTTPException(401, "Authentication required.")
        hashed = hashlib.sha256(token.encode()).hexdigest()
        with self.connection() as db:
            row = db.execute("""
                SELECT u.id,u.username,s.org_id,m.role
                FROM auth_sessions s JOIN auth_users u ON u.id=s.user_id
                JOIN auth_members m ON m.user_id=s.user_id AND m.org_id=s.org_id
                WHERE s.token_hash=? AND s.revoked=0 AND s.expires>?
            """, (hashed, time.time())).fetchone()
        if not row:
            raise HTTPException(401, "Authentication required.")
        return Identity(row[0], row[1], row[2], row[3], hashed)

    def logout(self):
        actor = current()
        with self.connection() as db:
            db.execute("UPDATE auth_sessions SET revoked=1 WHERE token_hash=?",
                       (actor.session_hash,))
            self._audit(db, actor.org_id, actor.user_id, "logout", actor.user_id)

    def user_orgs(self) -> list[dict]:
        actor = current()
        with self.connection() as db:
            rows = db.execute("""
                SELECT o.id,o.name,m.role FROM auth_orgs o
                JOIN auth_members m ON m.org_id=o.id
                WHERE m.user_id=? ORDER BY o.name,o.id
            """, (actor.user_id,)).fetchall()
        return [{"id": oid, "name": name, "role": role} for oid,name,role in rows]

    def switch(self, org_id: str) -> dict:
        actor = current()
        with self.connection() as db:
            if not db.execute("SELECT 1 FROM auth_members WHERE org_id=? AND user_id=?",
                              (org_id, actor.user_id)).fetchone():
                raise HTTPException(404, "Organization not found.")
            token = self._new_session(db, actor.user_id, org_id)
            self._audit(db, org_id, actor.user_id, "switch_organization", org_id)
        return {"access_token": token, "token_type": "bearer",
                "expires_in": SESSION_SECONDS}

    def create_org(self, name: str) -> dict:
        actor = require("admin")
        if not 1 <= len(name.strip()) <= 80:
            raise HTTPException(422, "Invalid organization name.")
        org_id = str(uuid.uuid4())
        with self.connection() as db:
            db.execute("INSERT INTO auth_orgs VALUES (?,?,?)",
                       (org_id,name.strip(),time.time()))
            db.execute("INSERT INTO auth_members VALUES (?,?,?)",
                       (org_id,actor.user_id,"owner"))
            self._audit(db, actor.org_id, actor.user_id, "create_organization", org_id)
        return {"id": org_id, "name": name.strip()}

    def create_user(self, username: str, password: str, role: str) -> dict:
        actor = require("admin")
        if role not in {"admin", "editor", "viewer"}:
            raise HTTPException(422, "Invalid new member role.")
        with self.connection() as db:
            uid = self._add_user(db, username, password)
            db.execute("INSERT INTO auth_members VALUES (?,?,?)",
                       (actor.org_id,uid,role))
            self._audit(db, actor.org_id, actor.user_id, "add_member", uid)
        return {"id": uid, "username": _username(username), "role": role}

    def invite_existing(self, username: str, role: str) -> dict:
        actor = require("admin")
        if role not in {"admin","editor","viewer"}:
            raise HTTPException(422, "Invalid member role.")
        with self.connection() as db:
            row = db.execute("SELECT id FROM auth_users WHERE username=?",
                             (_username(username),)).fetchone()
            if not row:
                raise HTTPException(404, "Account not found.")
            try:
                db.execute("INSERT INTO auth_members VALUES (?,?,?)",
                           (actor.org_id,row[0],role))
            except sqlite3.IntegrityError:
                raise HTTPException(409, "Member already belongs to this organization.") from None
            self._audit(db, actor.org_id, actor.user_id, "invite_member", row[0])
        return {"id": row[0], "role": role}

    def members(self) -> list[dict]:
        # Membership rosters expose account names; only administrators may list them.
        actor = require("admin")
        with self.connection() as db:
            rows = db.execute("""
                SELECT u.id,u.username,m.role FROM auth_members m
                JOIN auth_users u ON u.id=m.user_id
                WHERE m.org_id=? ORDER BY u.username
            """, (actor.org_id,)).fetchall()
        return [{"id": uid,"username": name,"role": role} for uid,name,role in rows]

    def change_member(self, uid: str, role: str | None) -> dict:
        actor = require("admin")
        if role is not None and role not in {"owner","admin","editor","viewer"}:
            raise HTTPException(422, "Invalid member role.")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT role FROM auth_members WHERE user_id=? AND org_id=?",
                             (uid,actor.org_id)).fetchone()
            if not old:
                raise HTTPException(404, "Member not found.")
            # Permission denial takes priority over the last-owner invariant;
            # non-owners must not be able to probe or modify owner state.
            if role == "owner" and actor.role!="owner":
                raise HTTPException(403, "Only owners can grant ownership.")
            if old[0]=="owner" and actor.role!="owner":
                raise HTTPException(403, "Only owners can modify owners.")
            if old[0]=="owner" and (role is None or role!="owner"):
                count = db.execute("SELECT COUNT(*) FROM auth_members WHERE org_id=?"
                                   " AND role='owner'",(actor.org_id,)).fetchone()[0]
                if count <= 1:
                    raise HTTPException(409, "Cannot remove the last organization owner.")
            if role is None:
                db.execute("DELETE FROM auth_members WHERE user_id=? AND org_id=?",
                           (uid,actor.org_id))
                action="remove_member"
            else:
                db.execute("UPDATE auth_members SET role=? WHERE user_id=? AND org_id=?",
                           (role,uid,actor.org_id))
                action="change_member_role"
            self._audit(db,actor.org_id,actor.user_id,action,uid)
        return {"id":uid,"role":role}

    def change_password(self, current_password: str, new_password: str):
        actor = current()
        with self.connection() as db:
            row=db.execute("SELECT salt,password_hash FROM auth_users WHERE id=?",
                           (actor.user_id,)).fetchone()
            if not row or not hmac.compare_digest(_digest(current_password,row[0]),row[1]):
                raise HTTPException(403,"Password confirmation failed.")
            if not 12 <= len(new_password) <= 128:
                raise HTTPException(422,"Password must have 12–128 characters.")
            salt=secrets.token_bytes(32)
            db.execute("UPDATE auth_users SET salt=?,password_hash=? WHERE id=?",
                       (salt,_digest(new_password,salt),actor.user_id))
            db.execute("UPDATE auth_sessions SET revoked=1 WHERE user_id=?",
                       (actor.user_id,))
            self._audit(db,actor.org_id,actor.user_id,"password_changed",actor.user_id)

    def audit_events(self, limit: int = 100) -> list[dict]:
        actor = require("admin")
        with self.connection() as db:
            rows = db.execute(
                "SELECT id,created,actor_id,action,target FROM auth_audit"
                " WHERE org_id=? ORDER BY id DESC LIMIT ?",
                (actor.org_id,limit)).fetchall()
        return [{"id":iid,"created":ts,"actor_id":uid,"action":action,
                 "target":target} for iid,ts,uid,action,target in rows]

    def prune(self, days: int) -> dict:
        actor=require("admin")
        if not 7 <= days <= 365:
            raise HTTPException(422,"Retention window must be 7–365 days.")
        with self.connection() as db:
            old=db.execute("DELETE FROM auth_audit WHERE org_id=? AND created<?",
                           (actor.org_id,time.time()-days*86400)).rowcount
            expired=db.execute("DELETE FROM auth_sessions WHERE org_id=? AND expires<?",
                               (actor.org_id,time.time())).rowcount
            self._audit(db,actor.org_id,actor.user_id,"audit_retention",actor.org_id)
        return {"removed_audit_events":old,"removed_expired_sessions":expired,
                "retention_days":days}

    def assign_project(self, project_id: str):
        actor=require("editor")
        with self.connection() as db:
            db.execute("INSERT INTO auth_project_scope VALUES (?,?)",
                       (project_id,actor.org_id))
            self._audit(db,actor.org_id,actor.user_id,"create_project",project_id)

    def assert_project(self, project_id: str):
        actor=current()
        with self.connection() as db:
            ok=db.execute("SELECT 1 FROM auth_project_scope WHERE project_id=? AND org_id=?",
                          (project_id,actor.org_id)).fetchone()
        if not ok:
            from .errors import ProjectNotFound
            raise ProjectNotFound("Project not found")

    def list_project_ids(self) -> set[str]:
        actor=current()
        with self.connection() as db:
            return {row[0] for row in db.execute(
                "SELECT project_id FROM auth_project_scope WHERE org_id=?",
                (actor.org_id,))}

    def delete_project(self, project_id: str):
        actor=require("admin")
        with self.connection() as db:
            db.execute("DELETE FROM auth_project_scope WHERE project_id=? AND org_id=?",
                       (project_id,actor.org_id))
            self._audit(db,actor.org_id,actor.user_id,"delete_project",project_id)
