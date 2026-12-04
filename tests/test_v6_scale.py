"""V6 scope-budget regression over 10k synthetic ownership records."""
import json
import time
import tracemalloc

from fastapi.testclient import TestClient

from backend.config import Configuration
from backend.main import create_app
SETUP = 'synthetic-v6-bootstrap-token-for-ci-only-000000000000'
PASSWORD = 'Synthetic-Only-Password-123!'


def test_ten_thousand_scoped_projects_and_org_denial(tmp_path):
    directory=tmp_path/"secure-scale"
    with TestClient(create_app(Configuration(directory,auth_required=True,
                    bootstrap_token=SETUP)),
                    base_url="http://127.0.0.1") as client:
        first=client.post("/api/auth/bootstrap",json={
            "setup_token":SETUP,"username":"owner","password":PASSWORD,
            "organization":"First"}).json()["organization_id"]
        token=client.post("/api/auth/login",json={
            "username":"owner","password":PASSWORD}).json()["access_token"]
        h={"Authorization":"Bearer "+token}
        second=client.post("/api/auth/orgs",headers=h,json={
            "name":"Second"}).json()["id"]
        assert client.get("/api/projects",headers=h).json()==[]
        with client.app.state.identity.connection() as db:
            # Inject synthetic schema metadata directly: do not load rows or SQL.
            body=json.dumps({"objects":[],"edges":[],"rules":[],"warnings":[]})
            db.executemany("INSERT INTO projects(id,name,created,analysis)"
                           " VALUES (?,?,?,?)",
                           [(f"synthetic-{i:05}",f"Test {i}",float(i),body)
                            for i in range(10_000)])
            db.executemany("INSERT INTO auth_project_scope VALUES (?,?)",
                           [(f"synthetic-{i:05}",first if i%2 else second)
                            for i in range(10_000)])
        tracemalloc.start()
        started=time.perf_counter()
        ids=client.get("/api/projects",headers=h)
        elapsed=time.perf_counter()-started
        _,peak=tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(f"V6 org-scoped 10k projects, 5k visible: {elapsed*1000:.1f} ms, "
              f"{peak/(1<<20):.1f} MiB peak transient")
        assert ids.status_code==200,ids.text[:200]
        assert len(ids.json())==5000
        assert all(int(x["id"].split("-")[1])%2==1 for x in ids.json())
        assert client.get("/api/projects/synthetic-00000",headers=h).status_code==404
        assert client.get("/api/projects/synthetic-00001",headers=h).status_code==200
        assert elapsed<8.0
        assert peak<64<<20
