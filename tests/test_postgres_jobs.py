"""Tracked catalog imports preserve cleanup and project atomicity."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event

from backend.import_jobs import checkpoint


def test_tracked_catalog_cancel_waits_for_reader_cleanup(client, application, monkeypatch):
    entered, release, closed = Event(), Event(), Event()

    def read_catalog(request, config):
        try:
            entered.set()
            assert release.wait(5)
            checkpoint()
            raise AssertionError("Cancelled catalog import continued")
        finally:
            closed.set()

    monkeypatch.setattr(application.state.services.ingestion, "read_catalog", read_catalog)
    job_id = client.post("/api/import-jobs").json()["id"]
    url = "/api/import-jobs/" + job_id
    with ThreadPoolExecutor(max_workers=1) as pool:
        result = pool.submit(client.post, "/api/connect", params={"job_id": job_id}, json={
            "database": "fixture", "user": "metadata_reader", "password": "synthetic",
        })
        try:
            assert entered.wait(5)
            assert client.delete(url).json()["state"] == "cancelling"
            assert not closed.is_set()
        finally:
            release.set()
        assert result.result(timeout=5).status_code == 409
    assert closed.is_set()
    assert client.get(url).json()["state"] == "cancelled"
    assert client.get("/api/projects").json() == []
