"""Inspect uploaded SQLite schema in immutable read-only mode."""

import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .config import Limits
from .errors import ImportRejected, LimitExceeded
from .models import AnalysisResult
from .parser import Parser
from .scanner import deadline_check


def read_sqlite(path: Path, deadline: float, limits: Limits, parser: Parser) -> AnalysisResult:
    uri = Path(path).resolve().as_uri() + "?mode=ro&immutable=1"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as database:
            database.execute("PRAGMA trusted_schema=OFF")
            database.execute("PRAGMA query_only=ON")
            database.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, max(4096, limits.statement_bytes))
            database.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
            if hasattr(database, "enable_load_extension"):
                database.enable_load_extension(False)
            rows = database.execute(
                "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT GLOB 'sqlite_*'"
            )
            consumed = 0

            def definitions():
                nonlocal consumed
                for (definition,) in rows:
                    consumed += len(definition.encode("utf-8"))
                    if consumed > limits.expanded_bytes:
                        raise LimitExceeded("SQLite schema exceeds the byte limit.")
                    yield definition

            return parser(definitions(), deadline=deadline, limits=limits)
    except sqlite3.Error:
        deadline_check(deadline)
        raise ImportRejected("Invalid or unsupported SQLite database.") from None


