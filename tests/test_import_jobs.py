"""Deterministic lifecycle and SQLite visibility checks."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event

import pytest

from backend.errors import ImportCancelled, ImportJobConflict, ImportJobNotFound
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


def test_queued_reservation_expires_at_capacity(client, application, monkeypatch):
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


def test_cancel_during_staging_waits_for_blocking_read(application):
    services = application.state.services
    jobs = services.import_jobs
    key = jobs.reserve()["id"]
    entered, release = Event(), Event()

    class DelayedRead(BytesIO):
        def read(self, size=-1):
            entered.set()
            assert release.wait(5)
            return super().read(size)

    def upload():
        with jobs.run(key):
            services.ingestion.upload(DelayedRead(SQL["file"][1]), "staging.sql")

    with ThreadPoolExecutor(max_workers=1) as pool:
        result = pool.submit(upload)
        try:
            assert entered.wait(5)
            assert jobs.status(key)["state"] == "preparing"
            assert jobs.cancel(key)["state"] == "cancelling"
            assert not result.done()
        finally:
            release.set()
        with pytest.raises(ImportCancelled):
            result.result(timeout=5)
    assert jobs.status(key)["state"] == "cancelled"
    assert services.projects.list_projects() == []


def test_cancel_after_extraction_before_persistence(client, application, monkeypatch):
    service = application.state.services.ingestion
    read = service.read
    paths = []
    entered, release = Event(), Event()

    def extracted(path, name):
        result = read(path, name)
        paths.append(path)
        entered.set()
        assert release.wait(5)
        return result

    monkeypatch.setattr(service, "read", extracted)
    key = client.post("/api/import-jobs").json()["id"]
    status_url = "/api/import-jobs/" + key
    with ThreadPoolExecutor(max_workers=1) as pool:
        upload = pool.submit(client.post, "/api/import", params={"job_id": key}, files=SQL)
        try:
            assert entered.wait(5)
            assert paths[0].exists()
            assert client.delete(status_url).json()["state"] == "cancelling"
        finally:
            release.set()
        assert upload.result(timeout=5).status_code == 409
    assert not paths[0].exists()
    assert client.get(status_url).json()["state"] == "cancelled"
    assert client.get("/api/projects").json() == []


def test_new_app_drops_job_status_but_recovers_committed_project(client, application):
    from fastapi.testclient import TestClient

    from backend.main import create_app

    key = client.post("/api/import-jobs").json()["id"]
    result = client.post("/api/import", params={"job_id": key}, files=SQL)
    assert result.status_code == 200
    project = result.json()
    queued = client.post("/api/import-jobs").json()["id"]
    with TestClient(create_app(application.state.services.ingestion.config), base_url="http://127.0.0.1") as fresh:
        for old_job in (key, queued):
            url = "/api/import-jobs/" + old_job
            assert fresh.get(url).status_code == 404
            assert fresh.delete(url).status_code == 404
        assert fresh.get("/api/projects/" + project["id"]).json() == project
