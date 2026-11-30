"""Typed dispatch for bounded, read-only file ingestion."""

import gzip
import tempfile
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .archive import archive_schema
from .canonical import parse_canonical
from .canonical_scanner import SOURCE_BYTES, Dialect
from .config import Configuration
from .errors import ImportRejected, LimitExceeded
from .import_jobs import checkpoint
from .models import AnalysisResult
from .parser import Parser, analyze
from .scanner import bounded_lines, deadline_check, statements
from .sqlite_source import read_sqlite

SQLITE_HEADER = b"SQLite format 3\x00"
GZIP_HEADER = b"\x1f\x8b"
ARCHIVE_SUFFIXES = (".dump", ".backup", ".tar")
SQLITE_SUFFIXES = (".sqlite", ".sqlite3", ".db")


@dataclass(frozen=True)
class FileSource:
    path: Path
    header: bytes
    dialect: Dialect | None


@dataclass(frozen=True)
class FileAdapter:
    suffixes: tuple[str, ...]
    extract: Callable[[FileSource, Configuration, Parser], AnalysisResult]
    sql_dialect: bool = False


def _sql(upload: FileSource, config: Configuration, parser: Parser, *, compressed: bool) -> AnalysisResult:
    path, dialect = upload.path, upload.dialect
    limits = config.limits
    opener = gzip.open if compressed else open
    deadline = time.monotonic() + limits.parse_seconds
    try:
        with opener(path, "rb") as source:
            if dialect is not None:
                cap = min(limits.expanded_bytes, SOURCE_BYTES)
                data = bytearray()
                while len(data) <= cap:
                    deadline_check(deadline)
                    chunk = source.read(min(64 << 10, cap + 1 - len(data)))
                    if not chunk:
                        break
                    data.extend(chunk)
                    checkpoint(processed=len(chunk))
                deadline_check(deadline)
                if len(data) > cap:
                    raise LimitExceeded("Canonical SQL exceeds the decoded source byte limit.")
                try:
                    text = data.decode("utf-8-sig")
                except UnicodeError:
                    raise ImportRejected("SQL must be UTF-8 text.") from None
                del data
                return parse_canonical(text, dialect, limits, deadline)
            return parser(statements(bounded_lines(source, deadline, limits), deadline=deadline, strict=True, limits=limits),
                          deadline=deadline, limits=limits)
    except (OSError, EOFError, zlib.error):
        raise ImportRejected("Invalid gzip file." if compressed else "SQL file could not be read.") from None


def plain_sql(upload: FileSource, config: Configuration, parser: Parser) -> AnalysisResult:
    if (upload.header.startswith((GZIP_HEADER, b"PGDMP", SQLITE_HEADER, b"PK\x03\x04", b"\x7fELF"))
            or b"\x00" in upload.header):
        raise ImportRejected("File content does not match the SQL format.")
    return _sql(upload, config, parser, compressed=False)


def gzip_sql(upload: FileSource, config: Configuration, parser: Parser) -> AnalysisResult:
    if not upload.header.startswith(GZIP_HEADER):
        raise ImportRejected("Invalid gzip file.")
    return _sql(upload, config, parser, compressed=True)


def sqlite_file(upload: FileSource, config: Configuration, parser: Parser) -> AnalysisResult:
    if not upload.header.startswith(SQLITE_HEADER):
        raise ImportRejected("Invalid or unsupported SQLite database.")
    limits = config.limits
    return read_sqlite(upload.path, time.monotonic() + limits.parse_seconds, limits, parser)


def postgres_archive(upload: FileSource, config: Configuration, parser: Parser) -> AnalysisResult:
    if not upload.header.startswith(b"PGDMP") and upload.header[257:262] != b"ustar":
        raise ImportRejected("Invalid PostgreSQL archive.")
    limits = config.limits
    with tempfile.TemporaryFile() as output:
        archive_schema(upload.path, output, config)
        output.seek(0)
        deadline = time.monotonic() + limits.parse_seconds
        stream = statements(bounded_lines(output, deadline, limits), deadline=deadline, strict=True, limits=limits)
        return parser(stream, deadline=deadline, limits=limits)


FILE_ADAPTERS = (
    FileAdapter((".sql.gz",), gzip_sql, sql_dialect=True),
    FileAdapter((".sql",), plain_sql, sql_dialect=True),
    FileAdapter(SQLITE_SUFFIXES, sqlite_file),
    FileAdapter(ARCHIVE_SUFFIXES, postgres_archive),
)
SUPPORTED_SUFFIXES = tuple(suffix for adapter in FILE_ADAPTERS for suffix in adapter.suffixes)


def read_file(path: Path, name: str, *, config: Configuration | None = None,
              parser: Parser = analyze, dialect: Dialect | None = None) -> AnalysisResult:
    config = config if config is not None else Configuration.from_environment()
    path = Path(path)
    adapter = next((item for item in FILE_ADAPTERS if name.lower().endswith(item.suffixes)), None)
    if adapter is None:
        raise ImportRejected("Unsupported format. Export schema-only SQL from the original database engine.")
    if dialect is not None and not adapter.sql_dialect:
        raise ImportRejected("Explicit dialect selection requires SQL or SQL.GZ.")
    with path.open("rb") as source:
        header = source.read(512)
    if not header:
        raise ImportRejected("No supported schema objects found. The file is empty.")
    return adapter.extract(FileSource(path, header, dialect), config, parser)
