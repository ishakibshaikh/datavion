"""Workload limits remain enforced across tracked data and schema processing."""

import gzip

from backend.config import Limits


def test_gzip_copy_cannot_bypass_expansion_budget(client, application):
    application.state.services.ingestion.config.limits = Limits(expanded_bytes=1 << 20)
    body = b"CREATE TABLE fixture(id text);\nCOPY fixture FROM stdin;\n"
    body += (b"x" * 4095 + b"\n") * 300 + b"\\.\n"
    payload = gzip.compress(body)
    assert len(payload) < 4096 and len(body) > 1 << 20
    response = client.post("/api/import", params={"dialect": "postgresql"},
                           files={"file": ("large.sql.gz", payload)})
    assert response.status_code == 422 and "Expanded SQL" in response.json()["detail"]
    assert client.get("/api/projects").json() == []


def test_schema_heavy_upload_still_rejects_at_complexity_budget(client, application):
    application.state.services.ingestion.config.limits = Limits(objects=8)
    body = b"".join(f"CREATE TABLE t{i}(id int);\n".encode() for i in range(9))
    response = client.post("/api/import", params={"dialect": "mysql"}, files={"file": ("schema.sql", body)})
    assert response.status_code == 422 and "object count" in response.json()["detail"]
    assert client.get("/api/projects").json() == []


def test_truncated_large_insert_never_persists(client):
    body = b"CREATE TABLE fixture(id text);\nINSERT INTO fixture VALUES ('"
    body += b"x" * (128 << 10)
    response = client.post("/api/import", params={"dialect": "mysql"}, files={"file": ("truncated.sql", body)})
    assert response.status_code == 422
    assert response.json()["detail"] == "Unterminated streamed INSERT VALUES statement."
    assert client.get("/api/projects").json() == []
