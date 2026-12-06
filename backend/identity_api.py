"""Authenticated local organization administration and audit API."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from .security_identity import current, require

router = APIRouter()


def _store(request: Request):
    """Reject V6 account routes in unauthenticated legacy workspaces."""
    store = request.app.state.identity
    if store is None:
        raise HTTPException(404, "Authentication is not configured.")
    return store


class Bootstrap(BaseModel):
    setup_token: str = Field(min_length=1,max_length=256)
    username: str = Field(min_length=3,max_length=64)
    password: str = Field(min_length=12,max_length=128)
    organization: str = Field(min_length=1,max_length=80)


class Credentials(BaseModel):
    username: str = Field(min_length=1,max_length=64)
    password: str = Field(min_length=1,max_length=128)


class Org(BaseModel):
    name: str = Field(min_length=1,max_length=80)


class Switch(BaseModel):
    org_id: str = Field(min_length=1,max_length=128)


class User(BaseModel):
    username: str = Field(min_length=3,max_length=64)
    password: str = Field(min_length=12,max_length=128)
    role: Literal["admin","editor","viewer"]


class Invite(BaseModel):
    username: str = Field(min_length=3,max_length=64)
    role: Literal["admin","editor","viewer"]


class RoleChange(BaseModel):
    role: Literal["owner","admin","editor","viewer"]


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=12,max_length=128)


class Retention(BaseModel):
    days: int = Field(90,ge=7,le=365)


@router.get("/api/auth/state")
def state(request: Request):
    auth = request.app.state.identity
    return {"required": auth is not None,
            "initialized": auth.has_users() if auth is not None else False}


@router.post("/api/auth/bootstrap",status_code=201)
def bootstrap(request: Request, body: Bootstrap):
    if request.app.state.identity is None:
        raise HTTPException(404, "Authentication is not configured.")
    return _store(request).bootstrap(
        body.setup_token,body.username,body.password,body.organization)


@router.post("/api/auth/login")
def login(request: Request, body: Credentials):
    if request.app.state.identity is None:
        raise HTTPException(404, "Authentication is not configured.")
    return _store(request).login(body.username,body.password)


@router.get("/api/auth/me")
def me(request: Request):
    _store(request)
    actor=current()
    return {"id":actor.user_id,"username":actor.username,
            "organization_id":actor.org_id,"role":actor.role}


@router.post("/api/auth/logout")
def logout(request: Request):
    _store(request).logout()
    return {"revoked":True}


@router.get("/api/auth/orgs")
def orgs(request: Request):
    return _store(request).user_orgs()


@router.post("/api/auth/orgs",status_code=201)
def create_org(request: Request, body: Org):
    return _store(request).create_org(body.name)


@router.post("/api/auth/switch")
def switch_org(request: Request, body: Switch):
    return _store(request).switch(body.org_id)


@router.get("/api/auth/members")
def members(request: Request):
    return _store(request).members()


@router.post("/api/auth/members",status_code=201)
def create_member(request: Request, body: User):
    return _store(request).create_user(
        body.username,body.password,body.role)


@router.post("/api/auth/members/invite",status_code=201)
def invite_member(request: Request, body: Invite):
    return _store(request).invite_existing(body.username,body.role)


@router.patch("/api/auth/members/{user_id}")
def update_member(request: Request, user_id: str, body: RoleChange):
    return _store(request).change_member(user_id,body.role)


@router.delete("/api/auth/members/{user_id}")
def remove_member(request: Request, user_id: str):
    return _store(request).change_member(user_id,None)


@router.put("/api/auth/password")
def change_password(request: Request, body: PasswordChange):
    _store(request).change_password(body.current_password,body.new_password)
    return {"revoked_all_sessions":True}


@router.get("/api/auth/operations")
def operational_counters(request: Request):
    """Admin-only local aggregate; no request labels, paths or credentials."""
    _store(request)
    require("admin")
    return request.app.state.operational_counters.snapshot()


@router.get("/api/auth/audit")
def audit(request: Request, limit: int = Query(100,ge=1,le=200)):
    return _store(request).audit_events(limit)


@router.post("/api/auth/retention")
def retention(request: Request, body: Retention):
    store = _store(request)
    require("admin")
    return store.prune(body.days)
