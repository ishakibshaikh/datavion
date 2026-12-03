"""Inspect uploaded SQLite schema in immutable read-only mode.

SQLite files use the legacy metadata parser; unsupported constructs are
reported instead of silently being presented as fully understood.
"""

import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .config import Limits
from .errors import ImportRejected, LimitExceeded
from .models import AnalysisResult
from .parser import Parser
from .scanner import deadline_check

SUPPORTED = re.compile(r"^\s*CREATE\s+(?:UNIQUE\s+)?(?:TABLE|VIEW|INDEX|TRIGGER)\b", re.I)
VIRTUAL = re.compile(r"^\s*CREATE\s+VIRTUAL\s+TABLE\b", re.I)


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

            # SQLite >=3.37 distinguishes internal virtual-table shadow tables.
            # Keep the compatibility fallback for older builds; never query
            # virtual-table contents or execute SQL taken from sqlite_schema.
            shadow_names = set()
            for _, name, kind, *_ in database.execute("PRAGMA table_list"):
                deadline_check(deadline)
                if kind == "shadow":
                    shadow_names.add(name)
                if len(shadow_names) > limits.objects:
                    raise LimitExceeded("SQLite shadow table count exceeds the object limit.")

            rows = database.execute(
                "SELECT type, name, sql FROM sqlite_master "
                "WHERE sql IS NOT NULL AND name NOT GLOB 'sqlite_*' ORDER BY rowid"
            )
            consumed = inspected = 0
            diagnostics = []

            def unsupported(code: str, message: str) -> None:
                if len(diagnostics) >= limits.statements:
                    raise LimitExceeded("SQLite diagnostics exceed the statement limit.")
                diagnostics.append({
                    "code": code, "severity": "warning", "dialect": "sqlite",
                    "message": message, "incomplete": True,
                })

            def definitions():
                nonlocal consumed, inspected
                for kind, name, definition in rows:
                    deadline_check(deadline)
                    inspected += 1
                    if inspected > limits.statements:
                        raise LimitExceeded("SQLite schema object count exceeds the statement limit.")
                    consumed += len(definition.encode("utf-8"))
                    if consumed > limits.expanded_bytes:
                        raise LimitExceeded("SQLite schema exceeds the byte limit.")
                    if name in shadow_names:
                        # Virtual-table implementation details are not independent
                        # business-schema objects, and must not become graph nodes.
                        continue
                    if VIRTUAL.match(definition):
                        unsupported("unsupported_sqlite_virtual_table",
                                    "SQLite virtual-table definitions require a dedicated adapter.")
                        continue
                    if kind not in {"table", "view", "index", "trigger"} or not SUPPORTED.match(definition):
                        unsupported("unsupported_sqlite_construct",
                                    "A SQLite schema construct was not extracted.")
                        continue
                    yield definition

            result = parser(definitions(), deadline=deadline, limits=limits)
            # Keep the existing object/edge/rule JSON contract and legacy IDs.
            # This is NOT the canonical parser or SQLite column-level lineage.
            result["dialect"] = "sqlite"
            result["partial_analysis"] = bool(diagnostics)
            result["diagnostics"] = diagnostics
            result["warnings"].extend(item["message"] for item in diagnostics)
            return result
    except sqlite3.Error:
        deadline_check(deadline)
        raise ImportRejected("Invalid or unsupported SQLite database.") from None
