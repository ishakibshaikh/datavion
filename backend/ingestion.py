"""Dispatch bounded input streams to the existing analysis parser."""

import gzip
import tempfile
import time
import zlib
from pathlib import Path

from .archive import archive_schema
from .canonical import parse_canonical
from .canonical_scanner import SOURCE_BYTES, Dialect
from .config import Configuration
from .errors import ImportRejected, LimitExceeded
from .models import AnalysisResult
from .parser import Parser, analyze
from .scanner import bounded_lines, statements
from .sqlite_source import read_sqlite

SQLITE_HEADER = b"SQLite format 3\x00"
ARCHIVE_SUFFIXES = (".dump", ".backup", ".tar")
SQLITE_SUFFIXES = (".sqlite", ".sqlite3", ".db")
SUPPORTED_SUFFIXES = (".sql", ".sql.gz", *ARCHIVE_SUFFIXES, *SQLITE_SUFFIXES)


def read_file(path: Path, name: str, *, config: Configuration | None = None,
              parser: Parser = analyze, dialect: Dialect | None = None) -> AnalysisResult:
    config = config if config is not None else Configuration.from_environment()
    limits = config.limits
    path = Path(path)
    name = name.lower()
    if not name.endswith(SUPPORTED_SUFFIXES):
        raise ImportRejected("Unsupported format. Export schema-only SQL from the original database engine.")
    if dialect is not None and not name.endswith((".sql", ".sql.gz")):
        raise ImportRejected("Explicit dialect selection requires SQL or SQL.GZ.")
    with path.open("rb") as source:
        header = source.read(512)
        signature = header[:16]
    if not signature:
        raise ImportRejected("No supported schema objects found. The file is empty.")
    if name.endswith(SQLITE_SUFFIXES):
        if signature != SQLITE_HEADER:
            raise ImportRejected("Invalid or unsupported SQLite database.")
        return read_sqlite(path, time.monotonic() + limits.parse_seconds, limits, parser)
    if name.endswith(ARCHIVE_SUFFIXES):
        if not signature.startswith(b"PGDMP") and header[257:262] != b"ustar":
            raise ImportRejected("Invalid PostgreSQL archive.")
        with tempfile.TemporaryFile() as output:
            archive_schema(path, output, config)
            output.seek(0)
            deadline = time.monotonic() + limits.parse_seconds
            return parser(statements(bounded_lines(output, deadline, limits), deadline=deadline, strict=True, limits=limits),
                          deadline=deadline, limits=limits)
    if name.endswith(".gz") and not signature.startswith(b"\x1f\x8b"):
        raise ImportRejected("Invalid gzip file.")
    if name.endswith(".sql") and (signature.startswith((b"\x1f\x8b", b"PGDMP", SQLITE_HEADER)) or b"\x00" in signature):
        raise ImportRejected("File content does not match the SQL format.")
    opener = gzip.open if name.endswith(".gz") else open
    deadline = time.monotonic() + limits.parse_seconds
    try:
        with opener(path, "rb") as source:
            if dialect is not None:
                cap = min(limits.expanded_bytes, SOURCE_BYTES)
                data = source.read(cap + 1)
                if len(data) > cap:
                    raise LimitExceeded("Canonical SQL exceeds the decoded source byte limit.")
                try:
                    text = data.decode("utf-8-sig")
                except UnicodeError:
                    raise ImportRejected("SQL must be UTF-8 text.") from None
                return parse_canonical(text, dialect, limits, deadline)
            return parser(statements(bounded_lines(source, deadline, limits), deadline=deadline, strict=True, limits=limits),
                          deadline=deadline, limits=limits)
    except (OSError, EOFError, zlib.error):
        raise ImportRejected("Invalid gzip file." if name.endswith(".gz") else "SQL file could not be read.") from None


