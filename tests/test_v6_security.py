"""V6 synthetic security acceptance: organization isolation across every workflow."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.config import Configuration
from backend.main import create_app

SETUP = "synthetic-v6-bootstrap-token-for-ci-only-000000000000"
PASSWORD = "Synthetic-Only-Password-123!"


def secure_client(tmp_path):
    app = create_app(Configuration(
        tmp_path / "secured", auth_required=True, bootstrap_token=SETUP))
    return TestClient(app, base_url="http://127.0.0.1")


def authorized(token: str) -> dict:
    return {"Authorization": "Bearer " + token}


def login(client, username="owner", password=PASSWORD) -> str:
    response = client.post("/api/auth/login",
                           json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def bootstrap(client):
    response=client.post("/api/auth/bootstrap",json={
        "setup_token":SETUP,"username":"owner","password":PASSWORD,
        "organization":"North organization"})
    assert response.status_code == 201,response.text
    return response.json()["organization_id"]


def make_project(client, headers, name="table.sql", sql=None):
    sql=sql or b"CREATE TABLE public.orders(id integer PRIMARY KEY,total numeric);"
    response=client.post("/api/import?dialect=postgresql",
                         headers=headers,files={"file":(name,sql)})
    assert response.status_code==200,response.text
    return response.json()


def test_secure_bootstrap_authentication_and_no_unprotected_api(tmp_path):
    with secure_client(tmp_path) as client:
        assert client.get("/api/auth/state").json()=={
            "required":True,"initialized":False}
        assert client.get("/api/health").status_code==200
        assert client.get("/api/projects").status_code==401
        assert client.post("/api/sample").status_code==401
        assert client.post("/api/auth/bootstrap",json={
            "setup_token":"wrong","username":"owner","password":PASSWORD,
            "organization":"North"}).status_code==403
        org=bootstrap(client)
        assert client.get("/api/auth/state").json()["initialized"] is True
        assert client.post("/api/auth/bootstrap",json={
            "setup_token":SETUP,"username":"evil","password":PASSWORD,
            "organization":"Other"}).status_code==409
        token=login(client)
        h=authorized(token)
        me=client.get("/api/auth/me",headers=h).json()
        assert me["organization_id"]==org and me["role"]=="owner"
        assert client.get("/api/projects",headers=h).json()==[]
        assert client.get("/api/projects",headers={
            "Authorization":"Bearer wrong"}).status_code==401
        assert client.get("/api/projects",headers={
            "Authorization":token}).status_code==401
        assert client.post("/api/auth/logout",headers=h).json()=={"revoked":True}
        assert client.get("/api/projects",headers=h).status_code==401


def test_two_organizations_roles_and_cross_project_boundaries(tmp_path):
    with secure_client(tmp_path) as client:
        org_a=bootstrap(client)
        owner=authorized(login(client))
        project_a=make_project(client,owner)
        a=project_a["id"]
        assert {p["id"] for p in client.get("/api/projects",headers=owner).json()}=={a}
        new_user=client.post("/api/auth/members",headers=owner,json={
            "username":"editor","password":PASSWORD,"role":"editor"})
        assert new_user.status_code==201,new_user.text
        user_editor=new_user.json()["id"]
        viewer_response=client.post("/api/auth/members",headers=owner,json={
            "username":"viewer","password":PASSWORD,"role":"viewer"})
        assert viewer_response.status_code==201
        viewer_id=viewer_response.json()["id"]
        editor=authorized(login(client,"editor"))
        viewer=authorized(login(client,"viewer"))
        assert client.get(f"/api/projects/{a}",headers=viewer).status_code==200
        assert client.post("/api/sample",headers=viewer).status_code==403
        assert client.delete(f"/api/projects/{a}",headers=editor).status_code==403
        assert client.post(f"/api/projects/{a}/ask",headers=viewer,json={
            "question":"orders","use_ai":True}).status_code==403
        assert client.post(f"/api/projects/{a}/ask",headers=viewer,json={
            "question":"orders","use_ai":False}).status_code==200
        assert client.put(f"/api/projects/{a}/knowledge/review",headers=viewer,json={
            "kind":"glossary","candidate_id":"missing","state":"confirmed"}).status_code==403
        assert client.get(f"/api/projects/{a}/health",headers=viewer).status_code==200
        assert client.get(f"/api/projects/{a}/lineage",headers=viewer,
                          params={"object":project_a["objects"][0]["id"]}).status_code==200

        org_b=client.post("/api/auth/orgs",headers=owner,json={
            "name":"South organization"}).json()["id"]
        switch=client.post("/api/auth/switch",headers=owner,json={
            "org_id":org_b})
        assert switch.status_code==200
        south=authorized(switch.json()["access_token"])
        assert client.get("/api/projects",headers=south).json()==[]
        project_b=make_project(client,south,"south.sql",
            b"CREATE TABLE public.south_only(secret_col integer);")
        b=project_b["id"]
        assert client.get(f"/api/projects/{a}",headers=south).status_code==404
        assert client.get(f"/api/projects/{b}",headers=owner).status_code==404
        assert client.get(f"/api/projects/{b}",headers=editor).status_code==404
        assert client.get(f"/api/projects/{b}",headers=viewer).status_code==404

        protected_a=[
            (f"/api/projects/{a}/graph",{"object":project_a["objects"][0]["id"]}),
            (f"/api/projects/{a}/graph-search",{"q":"orders"}),
            (f"/api/projects/{a}/knowledge",{}),
            (f"/api/projects/{a}/lineage",{"object":project_a["objects"][0]["id"]}),
            (f"/api/projects/{a}/health",{}),
            (f"/api/projects/{a}/impact",{"object":project_a["objects"][0]["id"]}),
            (f"/api/projects/{a}/modernization/report",{"format":"markdown"}),
        ]
        for path,query in protected_a:
            assert client.get(path,headers=south,params=query).status_code==404,path
        assert client.post(f"/api/projects/{a}/ask",headers=south,json={
            "question":"orders"}).status_code==404
        assert client.post(f"/api/projects/{a}/what-if",headers=south,json={
            "operation":"drop_object","object_id":project_a["objects"][0]["id"]
        }).status_code==404
        assert client.get(f"/api/projects/{b}/diff",headers=south,
                          params={"baseline":a}).status_code==404
        assert client.get(f"/api/projects/{b}/modernization/report",headers=south,
                          params={"baseline":a}).status_code==404
        assert client.put(f"/api/projects/{a}/modernization/review",headers=south,json={
            "candidate_id":"forged","state":"confirmed"}).status_code==404

        # Session role is joined against current membership on every request.
        demote=client.patch(f"/api/auth/members/{user_editor}",headers=owner,
                           json={"role":"viewer"})
        assert demote.status_code==200,demote.text
        assert client.post("/api/sample",headers=editor).status_code==403
        assert client.get("/api/auth/me",headers=editor).json()["role"]=="viewer"
        assert client.delete(f"/api/auth/members/{viewer_id}",headers=owner).status_code==200
        assert client.get("/api/projects",headers=viewer).status_code==401
        owner_id=client.get("/api/auth/me",headers=owner).json()["id"]
        assert client.patch(f"/api/auth/members/{owner_id}",
                            headers=owner,json={"role":"viewer"}).status_code==409
        assert client.get("/api/auth/audit",headers=owner).status_code==200
        assert client.get("/api/auth/audit",headers=editor).status_code==403
        assert client.get("/api/auth/audit",headers=south).status_code==200
        for report in client.get("/api/auth/audit",headers=owner).json():
            assert report["action"] and "CREATE TABLE" not in str(report)
            assert PASSWORD not in str(report)


def test_import_job_actor_binding_and_review_audit(tmp_path):
    with secure_client(tmp_path) as client:
        bootstrap(client)
        owner=authorized(login(client))
        client.post("/api/auth/members",headers=owner,json={
            "username":"editor","password":PASSWORD,"role":"editor"})
        editor=authorized(login(client,"editor"))
        reserved=client.post("/api/import-jobs",headers=owner).json()["id"]
        assert client.get(f"/api/import-jobs/{reserved}",headers=editor).status_code==404
        assert client.delete(f"/api/import-jobs/{reserved}",headers=editor).status_code==404
        assert client.get(f"/api/import-jobs/{reserved}",headers=owner).status_code==200
        assert client.delete(f"/api/import-jobs/{reserved}",headers=owner).status_code==200
        p=make_project(client,owner)
        assert client.get(f"/api/projects/{p['id']}/knowledge",headers=editor).status_code==200
        audit=client.get("/api/auth/audit",headers=owner).json()
        assert any(e["action"]=="create_project" and e["target"]==p["id"] for e in audit)


def test_credentials_restart_retention_and_legacy_unclaimed_projects(tmp_path):
    from backend.main import create_app
    root=tmp_path/"shared"
    with TestClient(create_app(Configuration(root)),
                    base_url="http://127.0.0.1") as old:
        old_id=old.post("/api/sample").json()["id"]
    secure=Configuration(root,auth_required=True,bootstrap_token=SETUP)
    with TestClient(create_app(secure),base_url="http://127.0.0.1") as client:
        bootstrap(client)
        owner=authorized(login(client))
        assert old_id not in {p["id"] for p in
                              client.get("/api/projects",headers=owner).json()}
        assert client.get(f"/api/projects/{old_id}",headers=owner).status_code==404
        p=make_project(client,owner)
        report=client.post("/api/auth/retention",headers=owner,json={"days":90})
        assert report.status_code==200,report.text
        assert report.json()["retention_days"]==90
        assert client.post("/api/auth/retention",headers=owner,
                           json={"days":0}).status_code==422
        changed=client.put("/api/auth/password",headers=owner,json={
            "current_password":PASSWORD,"new_password":"Synthetic-Updated-Password-456!"})
        assert changed.status_code==200
        assert client.get("/api/projects",headers=owner).status_code==401
    with TestClient(create_app(Configuration(root,auth_required=True)),
                    base_url="http://127.0.0.1") as restarted:
        token=authorized(login(restarted,"owner","Synthetic-Updated-Password-456!"))
        assert restarted.get(f"/api/projects/{p['id']}",headers=token).status_code==200
        with sqlite3.connect(root/"projects.sqlite") as db:
            rows=db.execute("SELECT token_hash FROM auth_sessions").fetchall()
            assert rows and all(len(r[0])==64 and r[0]!=token["Authorization"][7:]
                                for r in rows)
            salts=db.execute("SELECT salt,password_hash FROM auth_users").fetchall()
            assert salts and all(len(r[0])==32 and len(r[1])==32 for r in salts)


def test_secure_mode_fails_closed_on_missing_bootstrap_secret(tmp_path):
    from backend.main import create_app
    with pytest.raises(RuntimeError,match="BOOTSTRAP_TOKEN"):
        create_app(Configuration(tmp_path/"uninitialized",auth_required=True))
    with pytest.raises(RuntimeError,match="at least 32"):
        create_app(Configuration(tmp_path/"uninitialized",auth_required=True,
                                 bootstrap_token="weak"))


def test_session_expiry_revocation_and_login_throttle(tmp_path):
    with secure_client(tmp_path) as client:
        bootstrap(client)
        for _ in range(5):
            response=client.post("/api/auth/login",json={
                "username":"owner","password":"not-the-owner-password"})
            assert response.status_code==401
        assert client.post("/api/auth/login",json={
            "username":"owner","password":PASSWORD}).status_code==429
        client.app.state.identity.failures.clear()
        token=login(client)
        with sqlite3.connect(tmp_path/"secured"/"projects.sqlite") as db:
            db.execute("UPDATE auth_sessions SET expires=0")
            db.commit()
        assert client.get("/api/auth/me",headers=authorized(token)).status_code==401


def test_scoped_audit_retention_does_not_prune_other_org_security_events(tmp_path):
    with secure_client(tmp_path) as client:
        first=bootstrap(client)
        owner=authorized(login(client))
        second=client.post("/api/auth/orgs",headers=owner,json={
            "name":"Second organization"}).json()["id"]
        switch=client.post("/api/auth/switch",headers=owner,json={
            "org_id":second}).json()["access_token"]
        south=authorized(switch)
        with sqlite3.connect(tmp_path/"secured"/"projects.sqlite") as db:
            db.execute("UPDATE auth_audit SET created=1 WHERE action='organization_bootstrap'")
            db.execute("UPDATE auth_audit SET created=1 WHERE org_id=?",
                       (second,))
            db.execute("UPDATE auth_sessions SET expires=1 WHERE org_id=?",
                       (second,))
            db.commit()
        before=client.get("/api/auth/audit",headers=owner).json()
        assert any(x["action"]=="organization_bootstrap" for x in before)
        done=client.post("/api/auth/retention",headers=owner,json={"days":90})
        assert done.status_code==200,done.text
        with sqlite3.connect(tmp_path/"secured"/"projects.sqlite") as db:
            assert db.execute("SELECT COUNT(*) FROM auth_audit WHERE org_id=?",
                              (second,)).fetchone()[0]>=1
            assert db.execute("SELECT COUNT(*) FROM auth_sessions WHERE org_id=?",
                              (second,)).fetchone()[0]>=1
            assert db.execute("SELECT COUNT(*) FROM auth_audit WHERE org_id=? AND created=1",
                              (first,)).fetchone()[0]==0


def test_secure_environment_requires_explicit_mode_and_token(monkeypatch,tmp_path):
    from backend.config import Configuration
    monkeypatch.setenv("DATAVION_DATA",str(tmp_path/"environment"))
    monkeypatch.setenv("DATAVION_AUTH_REQUIRED","true")
    with pytest.raises(RuntimeError,match="must be 0 or 1"):
        Configuration.from_environment()
    monkeypatch.setenv("DATAVION_AUTH_REQUIRED","1")
    monkeypatch.setenv("DATAVION_BOOTSTRAP_TOKEN",SETUP)
    assert Configuration.from_environment().auth_required is True
    monkeypatch.setenv("DATAVION_AUTH_REQUIRED","0")
    assert Configuration.from_environment().auth_required is False


def test_secure_workspace_cannot_be_downgraded_to_unauthenticated_mode(tmp_path):
    from backend.main import create_app
    workspace=tmp_path/"cannot-downgrade"
    with TestClient(create_app(Configuration(workspace,auth_required=True,
                    bootstrap_token=SETUP)),base_url="http://127.0.0.1") as client:
        bootstrap(client)
        token=authorized(login(client))
        p=make_project(client,token)
        assert client.get(f"/api/projects/{p['id']}",headers=token).status_code==200
    with pytest.raises(RuntimeError,match="AUTH_REQUIRED=1 is mandatory"):
        create_app(Configuration(workspace,auth_required=False))
    with TestClient(create_app(Configuration(workspace,auth_required=True)),
                    base_url="http://127.0.0.1") as restored:
        token=authorized(login(restored))
        assert restored.get(f"/api/projects/{p['id']}",headers=token).status_code==200
        assert restored.get(f"/api/projects/{p['id']}").status_code==401


def test_admin_project_deletion_member_admission_and_cross_org_job_denial(tmp_path):
    with secure_client(tmp_path) as client:
        org_a=bootstrap(client)
        owner=authorized(login(client))
        admin_response=client.post("/api/auth/members",headers=owner,json={
            "username":"administrator","password":PASSWORD,"role":"admin"})
        assert admin_response.status_code==201
        admin=authorized(login(client,"administrator"))
        editor_response=client.post("/api/auth/members",headers=owner,json={
            "username":"contributor","password":PASSWORD,"role":"editor"})
        assert editor_response.status_code==201
        assert client.patch("/api/auth/members/"+client.get(
            "/api/auth/me",headers=owner).json()["id"],
            headers=admin,json={"role":"viewer"}).status_code==403
        project=make_project(client,owner)
        job=client.post("/api/import-jobs",headers=owner).json()["id"]
        org_b=client.post("/api/auth/orgs",headers=owner,json={
            "name":"Separate org"}).json()["id"]
        switched=client.post("/api/auth/switch",headers=owner,
                            json={"org_id":org_b}).json()["access_token"]
        south=authorized(switched)
        assert client.get(f"/api/import-jobs/{job}",headers=south).status_code==404
        assert client.delete(f"/api/import-jobs/{job}",headers=south).status_code==404
        assert client.delete(f"/api/projects/{project['id']}",headers=south).status_code==404
        invited=client.post("/api/auth/members/invite",headers=south,json={
            "username":"contributor","role":"viewer"})
        assert invited.status_code==201,invited.text
        assert any(member["id"]==editor_response.json()["id"] for member in
                   client.get("/api/auth/members",headers=south).json())
        assert client.delete(f"/api/projects/{project['id']}",headers=admin).status_code==200
        assert client.get(f"/api/projects/{project['id']}",headers=owner).status_code==404
        with client.app.state.identity.connection() as db:
            assert db.execute("SELECT 1 FROM auth_project_scope WHERE project_id=?",
                              (project["id"],)).fetchone() is None
        assert any(row["action"]=="delete_project" and row["target"]==project["id"]
                   for row in client.get("/api/auth/audit",headers=admin).json())
        assert client.delete(f"/api/import-jobs/{job}",headers=owner).status_code==200
