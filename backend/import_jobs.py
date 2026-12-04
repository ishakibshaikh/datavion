"""Bounded, process-local import status without a worker pool."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import Event, Lock
from time import monotonic
from typing import Literal
from uuid import uuid4

from .errors import ImportCancelled, ImportJobBusy, ImportJobConflict, ImportJobNotFound
from .security_identity import PRINCIPAL

Stage = Literal[
    "queued", "validating", "preparing", "extracting", "persisting",
    "completed", "completed_with_limitations", "failed", "cancelling", "cancelled",
]
TERMINAL = {"completed", "completed_with_limitations", "failed", "cancelled"}


@dataclass
class ImportJob:
    id: str
    updated: float
    state: Stage = "queued"
    started: float | None = None
    bytes_processed: int = 0
    catalog_rows: int = 0
    bytes_received: int = 0
    objects: int = 0
    diagnostics: int = 0
    project_id: str | None = None
    error_code: str | None = None
    owner_id: str | None = None
    org_id: str | None = None
    cancelled: Event = field(default_factory=Event, repr=False)

    def snapshot(self, now: float) -> dict:
        end = self.updated if self.state in TERMINAL else now
        return {
            "id": self.id, "state": self.state, "bytes_received": self.bytes_received,
            "bytes_processed": self.bytes_processed, "objects": self.objects,
            "catalog_rows": self.catalog_rows, "diagnostics": self.diagnostics, "project_id": self.project_id,
            "error_code": self.error_code,
            "elapsed_seconds": round(end - self.started, 3) if self.started is not None else 0,
        }


_active: ContextVar[tuple["ImportJobs", ImportJob] | None] = ContextVar("active_import", default=None)


class ImportJobs:
    def __init__(self, capacity: int, retention: int):
        self.capacity = capacity
        self.retention = retention
        self.lock = Lock()
        self.records: dict[str, ImportJob] = {}

    def _prune(self, now: float) -> None:
        expired = [key for key, job in self.records.items()
                   if (job.state == "queued" or job.state in TERMINAL) and now - job.updated >= self.retention]
        for key in expired:
            del self.records[key]

    def _get(self, key: str) -> ImportJob:
        job = self.records.get(key)
        if job is None:
            raise ImportJobNotFound("Import job not found.")
        actor = PRINCIPAL.get()
        if job.owner_id is not None and (
                actor is None or actor.user_id != job.owner_id or actor.org_id != job.org_id):
            raise ImportJobNotFound("Import job not found.")
        return job

    def reserve(self) -> dict:
        with self.lock:
            now = monotonic()
            self._prune(now)
            if len(self.records) >= self.capacity:
                oldest = min(
                    (record for record in self.records.values() if record.state in TERMINAL),
                    key=lambda record: record.updated, default=None,
                )
                if oldest is not None:
                    del self.records[oldest.id]
            if len(self.records) >= self.capacity:
                raise ImportJobBusy("Import status capacity reached. Try again later.")
            actor = PRINCIPAL.get()
            job = ImportJob(uuid4().hex, now,
                            owner_id=actor.user_id if actor else None,
                            org_id=actor.org_id if actor else None)
            self.records[job.id] = job
            return job.snapshot(now)

    def status(self, key: str) -> dict:
        with self.lock:
            now = monotonic()
            self._prune(now)
            return self._get(key).snapshot(now)

    def cancel(self, key: str) -> dict:
        with self.lock:
            now = monotonic()
            self._prune(now)
            job = self._get(key)
            if job.state == "queued":
                job.state, job.updated, job.error_code = "cancelled", now, "import_cancelled"
            elif job.state in {"validating", "preparing", "extracting"}:
                job.state, job.updated = "cancelling", now
                job.cancelled.set()
            return job.snapshot(now)

    @contextmanager
    def run(self, key: str) -> Iterator[ImportJob]:
        with self.lock:
            now = monotonic()
            self._prune(now)
            job = self._get(key)
            if job.state != "queued":
                raise ImportJobConflict("Import job cannot be started again.")
            job.state, job.started, job.updated = "validating", now, now
        token = _active.set((self, job))
        try:
            yield job
        finally:
            _active.reset(token)
            with self.lock:
                if job.state not in TERMINAL:
                    cancelled = job.state == "cancelling"
                    job.state = "cancelled" if cancelled else "failed"
                    job.error_code = "import_cancelled" if cancelled else "import_failed"
                    job.updated = monotonic()

    def complete(self, job: ImportJob, project_id: str, partial: bool) -> None:
        with self.lock:
            if job.state != "persisting" or self.records.get(job.id) is not job:
                raise ImportJobConflict("Import job is not ready to complete.")
            job.state = "completed_with_limitations" if partial else "completed"
            job.project_id = project_id
            job.updated = monotonic()


def checkpoint(
    *, stage: Stage | None = None, received: int | None = None, processed: int = 0,
    objects: int | None = None, diagnostics: int | None = None, catalog_rows: int = 0,
) -> None:
    active = _active.get()
    if active is None:
        return
    jobs, job = active
    if job.cancelled.is_set():
        raise ImportCancelled("Import was cancelled.")
    if stage is None and received is None and not processed and not catalog_rows and objects is None and diagnostics is None:
        return
    with jobs.lock:
        if job.state == "cancelling":
            raise ImportCancelled("Import was cancelled.")
        if stage is not None:
            next_stage = {"validating": "preparing", "preparing": "extracting", "extracting": "persisting"}
            if next_stage.get(job.state) != stage:
                raise ImportJobConflict("Invalid import job stage transition.")
            job.state = stage
        if received is not None:
            job.bytes_received = received
        job.bytes_processed += processed
        job.catalog_rows += catalog_rows
        if objects is not None:
            job.objects = objects
        if diagnostics is not None:
            job.diagnostics = diagnostics
