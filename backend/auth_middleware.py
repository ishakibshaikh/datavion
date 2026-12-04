"""V6 bearer-only request gate. Never rely on browser UI for permission checks."""
from fastapi import HTTPException
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from .security_identity import PRINCIPAL, ROLES


class AuthRequests:
    def __init__(self, app, identity):
        self.app = app
        self.identity = identity

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        if path in {"/api/health", "/api/ready", "/api/auth/state",
                    "/api/auth/bootstrap", "/api/auth/login"}:
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        values = headers.getlist("authorization")
        try:
            if len(values) != 1 or not values[0].startswith("Bearer "):
                raise HTTPException(401, "Authentication required.")
            actor = self.identity.authenticate(values[0][7:])
            method = scope["method"]
            minimum = "viewer"
            if path in {"/api/import", "/api/sample", "/api/connect", "/api/import-jobs"}:
                if method == "POST":
                    minimum = "editor"
            if method == "DELETE" and path.startswith("/api/import-jobs/"):
                minimum = "editor"
            if method == "DELETE" and path.startswith("/api/projects/"):
                minimum = "admin"
            elif method == "PUT" and (
                    path.endswith("/knowledge/review") or
                    path.endswith("/modernization/review")):
                minimum = "editor"
            if ROLES[actor.role] < ROLES[minimum]:
                raise HTTPException(403, "Insufficient organization permissions.")
        except HTTPException as error:
            await JSONResponse({"detail": error.detail},
                               status_code=error.status_code,
                               headers={"WWW-Authenticate": "Bearer"} if error.status_code == 401
                               else None)(scope, receive, send)
            return
        token = PRINCIPAL.set(actor)
        try:
            await self.app(scope, receive, send)
        finally:
            PRINCIPAL.reset(token)
