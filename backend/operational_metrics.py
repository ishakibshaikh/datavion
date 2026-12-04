"""V7 process-local operational counters with fixed low-cardinality labels.

No routes, query strings, IDs, usernames, SQL, headers, prompts or bodies
are captured. This is not distributed metrics, tracing or production logging.
"""
from __future__ import annotations

import time
from collections import Counter
from threading import Lock

CATEGORIES = ("auth", "ingestion", "projects", "analysis", "other")
STATUS_CLASSES = ("2xx", "3xx", "4xx", "5xx")
LATENCY_BUCKETS = (0.05, 0.25, 1.0, 5.0)


def _category(path: str) -> str:
    if path.startswith("/api/auth/"):
        return "auth"
    if path in {"/api/import", "/api/connect", "/api/sample", "/api/import-jobs"} or (
        path.startswith("/api/import-jobs/")
    ):
        return "ingestion"
    if path == "/api/projects":
        return "projects"
    if path.startswith("/api/projects/"):
        return "analysis"
    return "other"


class OperationalCounters:
    def __init__(self):
        self._lock = Lock()
        self._responses: Counter[tuple[str, str]] = Counter()
        self._buckets: Counter[str] = Counter()
        self._count = 0

    def record(self, path: str, status: int, elapsed: float) -> None:
        category = _category(path)
        status_class = f"{status // 100}xx"
        if status_class not in STATUS_CLASSES:
            status_class = "5xx"
        bucket = next((str(bound) for bound in LATENCY_BUCKETS
                       if elapsed <= bound), "over_5")
        with self._lock:
            self._count += 1
            self._responses[(category, status_class)] += 1
            self._buckets[bucket] += 1

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "scope": "local_process",
                "requests": self._count,
                "by_category_and_status": [
                    {"category": category, "status": klass,
                     "count": self._responses[(category, klass)]}
                    for category in CATEGORIES for klass in STATUS_CLASSES
                    if self._responses[(category, klass)]
                ],
                "latency_seconds": {
                    key: self._buckets[key]
                    for key in ("0.05", "0.25", "1.0", "5.0", "over_5")
                },
            }


class CountRequests:
    def __init__(self, app, counters: OperationalCounters):
        self.app = app
        self.counters = counters

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.monotonic()
        status = 500

        async def counting_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, counting_send)
        finally:
            self.counters.record(scope.get("path", ""), status,
                                 max(0.0, time.monotonic() - started))
