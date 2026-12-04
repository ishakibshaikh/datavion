"""V6 project authorization wrapper around unchanged legacy repository.

All callers (including analysis, diffs, exports and provider retrieval) enter
through ProjectService; this wrapper checks every project ID at storage access.
"""
from .security_identity import IdentityStore, current, require
from .repository import ProjectRepository, SQLiteProjectRepository
from .errors import ProjectNotFound


class SecuredProjectRepository:
    def __init__(self, underlying: ProjectRepository, identity: IdentityStore):
        self.underlying = underlying
        self.identity = identity

    def create(self, name, analysis):
        actor = require("editor")
        if isinstance(self.underlying, SQLiteProjectRepository):
            return self.underlying.create_for_org(
                name, analysis, actor.org_id, actor.user_id
            )
        # Fallback for injected non-SQLite repositories in existing tests.
        result = self.underlying.create(name, analysis)
        try:
            self.identity.assign_project(result["id"])
        except Exception:
            self.underlying.delete(result["id"])
            raise
        return result

    def get(self, key):
        self.identity.assert_project(key)
        if isinstance(self.underlying, SQLiteProjectRepository):
            return self.underlying.get_for_org(key, current().org_id)
        return self.underlying.get(key)

    def list(self):
        if isinstance(self.underlying, SQLiteProjectRepository):
            return self.underlying.list_for_org(current().org_id)
        scoped = self.identity.list_project_ids()
        return [item for item in self.underlying.list() if item["id"] in scoped]

    def delete(self, key):
        actor = require("admin")
        if isinstance(self.underlying, SQLiteProjectRepository):
            # Re-check ownership under the SQLite write lock, eliminating
            # cross-org TOCTOU and partial deletion on audit failure.
            self.underlying.delete_for_org(key, actor.org_id, actor.user_id)
            return
        self.identity.assert_project(key)
        self.underlying.delete(key)
        self.identity.delete_project(key)

    def list_reviews(self, key):
        self.identity.assert_project(key)
        return self.underlying.list_reviews(key)

    def set_review(self, key, kind, candidate_id, state, meaning):
        require("editor")
        self.identity.assert_project(key)
        result = self.underlying.set_review(key, kind, candidate_id, state, meaning)
        self.identity.audit_action("review_metadata", key)
        return result
