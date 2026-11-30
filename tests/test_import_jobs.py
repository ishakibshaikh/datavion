"""Deterministic lifecycle and SQLite visibility checks."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from backend.errors import ImportJobConflict, ImportJobNotFound
from backend.import_jobs import ImportJobs, checkpoint

SQL = {"file": ("fixture.sql", b"CREATE TABLE inventory(id int);")}


def test_tracked_upload_reports_actual_counters_and_commit(client):
    job = client.post("/api/import-jobs").json()
    assert job["state"] == "queued"
    key = "/api/import-jobs/" + job["id"]
    response = client.post("/api/import", params={"job_id": job["id"], "dialect": "postgresql"}, files=SQL)
    assert response.status_code == 200
    project_id = response.json()["id"]
    status = client.get(key).json()
    assert status["state"] == "completed"
    assert status["project_id"] == project_id
    assert status["objects"] == 1
    assert status["bytes_received"] == status["bytes_processed"] == len(SQL["file"][1])
    assert client.delete(key).json() == status
    assert client.get("/api/projects/" + project_id).status_code == 200
    assert client.post("/api/import", params={"job_id": job["id"]}, files=SQL).status_code == 409


def test_queued_cancellation_prevents_upload(client):
    job_id = client.post("/api/import-jobs").json()["id"]
    assert client.delete("/api/import-jobs/" + job_id).json()["state"] == "cancelled"
    assert client.post("/api/import", params={"job_id": job_id}, files=SQL).status_code == 409
    assert client.get("/api/projects").json() == []


def test_invalid_file_makes_job_terminal_without_storage(client):
    job_id = client.post("/api/import-jobs").json()["id"]
    response = client.post("/api/import", params={"job_id": job_id}, files={"file": ("bad.exe", b"bad")})
    assert response.status_code == 422
    status = client.get("/api/import-jobs/" + job_id).json()
    assert status["state"] == "failed" and status["error_code"] == "import_failed"
    assert status["project_id"] is None
    assert client.get("/api/projects").json() == []


def test_active_cancel_confirms_only_after_temporary_cleanup(client, application, monkeypatch):
    entered, release = Event(), Event()
    paths = []

    def read(path, name):
        paths.append(path)
        entered.set()
        assert release.wait(5)
        checkpoint()
        raise AssertionError("cancellation checkpoint should stop extraction")

    monkeypatch.setattr(application.state.services.ingestion, "read", read)
    job_id = client.post("/api/import-jobs").json()["id"]
    key = "/api/import-jobs/" + job_id
    with ThreadPoolExecutor(max_workers=1) as pool:
        upload = pool.submit(client.post, "/api/import", params={"job_id": job_id}, files=SQL)
        try:
            assert entered.wait(5)
            assert client.get(key).json()["state"] == "extracting"
            assert client.delete(key).json()["state"] == "cancelling"
            assert paths[0].exists()
            assert client.get("/api/projects").json() == []
        finally:
            release.set()
        assert upload.result(timeout=5).status_code == 409
    assert not paths[0].exists()
    assert client.get(key).json()["state"] == "cancelled"
    assert client.get("/api/projects").json() == []


def test_cancel_during_persisting_preserves_successful_commit(client, application, monkeypatch):
    entered, release = Event(), Event()
    repository = application.state.services.projects.repository
    create = repository.create

    def persist(name, analysis):
        entered.set()
        assert release.wait(5)
        return create(name, analysis)

    monkeypatch.setattr(repository, "create", persist)
    job_id = client.post("/api/import-jobs").json()["id"]
    key = "/api/import-jobs/" + job_id
    with ThreadPoolExecutor(max_workers=1) as pool:
        upload = pool.submit(client.post, "/api/import", params={"job_id": job_id}, files=SQL)
        try:
            assert entered.wait(5)
            assert client.delete(key).json()["state"] == "persisting"
            assert client.get("/api/projects").json() == []
        finally:
            release.set()
        project_id = upload.result(timeout=5).json()["id"]
    assert client.delete(key).json()["state"] == "completed"
    assert client.get("/api/projects/" + project_id).status_code == 200


def test_capacity_and_restart_are_workspace_local(client, application, monkeypatch):
    clock = [10.0]
    monkeypatch.setattr("backend.import_jobs.monotonic", lambda: clock[0])
    monkeypatch.setattr(application.state, "services", type(application.state.services)(
        application.state.services.projects, application.state.services.ingestion,
        application.state.services.assistant, ImportJobs(capacity=1, retention=5),
    ))
    first = client.post("/api/import-jobs").json()["id"]
    assert client.post("/api/import-jobs").status_code == 503
    clock[0] += 5
    second = client.post("/api/import-jobs").json()["id"]
    assert first != second
    assert client.get("/api/import-jobs/" + first).status_code == 404


def test_commit_failure_rolls_back_and_keeps_existing_project(client, application, monkeypatch):
    repository = application.state.services.projects.repository
    existing = client.post("/api/import", files=SQL).json()["id"]
    connect = repository.connection

    from contextlib import contextmanager

    @contextmanager
    def fail_before_commit():
        with connect() as connection:
            yield connection
            raise OSError("synthetic commit failure")

    job_id = client.post("/api/import-jobs").json()["id"]
    with monkeypatch.context() as patch:
        patch.setattr(repository, "connection", fail_before_commit)
        response = client.post("/api/import", params={"job_id": job_id}, files=SQL)
    assert response.status_code == 422
    assert "synthetic commit failure" not in response.text
    assert client.get("/api/import-jobs/" + job_id).json()["state"] == "failed"
    assert [item["id"] for item in client.get("/api/projects").json()] == [existing]


def test_terminal_status_does_not_block_next_reservation():
    jobs = ImportJobs(capacity=1, retention=300)
    first = jobs.reserve()["id"]
    jobs.cancel(first)
    assert jobs.reserve()["id"] != first
    with pytest.raises(ImportJobNotFound):
        jobs.status(first)


def test_terminal_status_cannot_be_overwritten():
    jobs = ImportJobs(capacity=1, retention=300)
    key = jobs.reserve()["id"]
    with jobs.run(key) as job:
        checkpoint(stage="preparing")
        checkpoint(stage="extracting")
        checkpoint(stage="persisting")
        jobs.complete(job, "committed", False)
        with pytest.raises(ImportJobConflict):
            jobs.complete(job, "wrong", False)
    assert jobs.status(key)["project_id"] == "committed"


def test_parser_limit_leaves_tracked_upload_failed(client):
    key = client.post("/api/import-jobs").json()["id"]
    payload = b"CREATE TABLE example(column_name text DEFAULT '" + b"a" * (8 << 20) + b"');"
    result = client.post("/api/import", params={"job_id": key, "dialect": "postgresql"},
                         files={"file": ("large.sql", payload)})
    assert result.status_code == 422
    assert "decoded source byte limit" in result.json()["detail"]
    assert client.get("/api/import-jobs/" + key).json()["state"] == "failed"
    assert client.get("/api/projects").json() == []
