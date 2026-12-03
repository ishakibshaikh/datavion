"""Bounded data framing ahead of the canonical SQL scanner."""

import json
import re
from bisect import bisect_right
from codecs import getincrementaldecoder
from dataclasses import dataclass
from hashlib import sha256
from typing import BinaryIO

from .canonical import CanonicalParser
from .canonical_scanner import SOURCE_BYTES, Dialect
from .config import Limits
from .errors import ImportRejected, LimitExceeded
from .import_jobs import checkpoint
from .insert_stream import InsertValues
from .scanner import deadline_check
from .sql_boundaries import StatementWindows

CHUNK = 64 << 10
NAME = r"[a-zA-Z_][a-zA-Z_0-9$]*"
PG_NAME = rf"(?:{NAME}|\"(?:\"\"|[^\"\r\n])+\")"
COPY_HEADER = re.compile(
    rf"[ \t]*COPY\s+{PG_NAME}(?:\s*\.\s*{PG_NAME})?(?:\s*\(\s*{PG_NAME}(?:\s*,\s*{PG_NAME})*\s*\))?"
    r"\s+FROM\s+STDIN\s*;[ \t]*\r?\n", re.I | re.ASCII,
)

INSERT_HEADER = re.compile(
    rf"INSERT[ \t]+INTO[ \t]+{NAME}(?:\.{NAME})?(?:[ \t]*\([ \t]*{NAME}(?:[ \t]*,[ \t]*{NAME})*[ \t]*\))?"
    r"[ \t]+VALUES[ \t]*(?=\()", re.I | re.ASCII,
)


@dataclass(frozen=True)
class Gap:
    offset: int
    characters: int
    lines: int


def restore_evidence(value, gaps: list[Gap], offsets: list[int], document_id: str, deadline: float) -> None:
    if isinstance(value, dict):
        if "document_id" in value and "start_offset" in value:
            if value["document_id"] == document_id:
                return
            for side in ("start", "end"):
                offset = value[side + "_offset"]
                gap_index = bisect_right(offsets, offset) - 1
                if gap_index >= 0:
                    value[side + "_offset"] += gaps[gap_index].characters
                    value[side + "_line"] += gaps[gap_index].lines
            value["document_id"] = document_id
        else:
            for item in value.values():
                restore_evidence(item, gaps, offsets, document_id, deadline)
    elif isinstance(value, list):
        for item in value:
            deadline_check(deadline)
            restore_evidence(item, gaps, offsets, document_id, deadline)


def read_data_stream(stream: BinaryIO, limits: Limits, deadline: float, dialect: Dialect):
    decoder = getincrementaldecoder("utf-8-sig")()
    digest = sha256()
    windows = StatementWindows(dialect, limits, deadline)
    boundaries = windows.boundaries
    gaps: list[Gap] = []
    expanded = retained_bytes = retained_chars = 0
    data_chars = data_lines = 0
    in_copy = continued = False
    trailing_escapes = 0
    previous_cr = False
    insert = None
    copy_header = ""

    def frame(text: str, *, final: bool = False):
        for statement, source in windows.feed(text, final=final):
            tokens = statement.tokens
            if dialect == "postgresql" and not in_copy and tokens and tokens[0].keyword == "COPY":
                depth = 0
                for current, following in zip(tokens, tokens[1:]):
                    if current.kind == "punctuation":
                        depth += (current.text == "(") - (current.text == ")")
                    if depth == 0 and current.keyword == "FROM" and following.keyword == "STDIN":
                        raise ImportRejected("Unsupported PostgreSQL COPY FROM STDIN format.")
            yield statement, source

    def retained_windows():
        nonlocal expanded, retained_bytes, retained_chars, data_chars, data_lines
        nonlocal in_copy, continued, trailing_escapes, previous_cr, insert, copy_header
        try:
            while True:
                deadline_check(deadline)
                raw = stream.readline(min(CHUNK, limits.expanded_bytes + 1 - expanded))
                if not raw:
                    tail = decoder.decode(b"", final=True)
                    if tail:
                        raise ImportRejected("SQL must be UTF-8 text.")
                    break
                expanded += len(raw)
                checkpoint(processed=len(raw))
                if expanded > limits.expanded_bytes:
                    raise LimitExceeded("Expanded SQL exceeds the decoded source byte limit.")
                text = decoder.decode(raw)
                if "\x00" in text:
                    raise ImportRejected("SQL must be plain text.")
                digest.update(text.encode("utf-8"))
                complete = raw.endswith(b"\n")
                copy_marker = False
                if dialect == "postgresql" and not in_copy and insert is None and (
                    copy_header or not continued and boundaries.accepts_data_header and re.match(r"[ \t]*COPY\b", text, re.I)
                ):
                    text = copy_header + text
                    if len(text) > 4096:
                        raise LimitExceeded("PostgreSQL COPY header exceeds the streaming limit.")
                    if not complete or not text.rstrip().endswith(";"):
                        copy_header = text
                        continue
                    copy_header = ""
                candidate = not complete or not text.rstrip().endswith(";")
                if not continued and candidate and not in_copy and insert is None and text[:6].upper() == "INSERT":
                    header = INSERT_HEADER.match(text)
                    if header and boundaries.accepts_data_header:
                        insert = InsertValues(mysql=dialect in {"mysql", "mariadb"})
                        yield from frame(header[0])
                        retained_chars += len(header[0])
                        retained_bytes += len(header[0].encode("utf-8"))
                        text = text[header.end():]
                        data_chars = data_lines = 0
                        previous_cr = False
                if insert is not None:
                    delimiter = insert.feed(text)
                    removed = text if delimiter is None else text[:delimiter]
                    data_chars += len(removed)
                    data_lines += removed.count("\r") + removed.count("\n") - removed.count("\r\n")
                    if previous_cr and removed.startswith("\n"):
                        data_lines -= 1
                    previous_cr = removed.endswith("\r")
                    if delimiter is None:
                        continue
                    text = text[delimiter:]
                    if not complete or text[1:].strip(" \t\r\n"):
                        raise ImportRejected("A streamed INSERT must end on its own line.")
                    prior = gaps[-1] if gaps else Gap(0, 0, 0)
                    gaps.append(Gap(retained_chars, data_chars + prior.characters, data_lines + prior.lines))
                    insert = None
                if in_copy:
                    if not continued and raw in (b"\\.\n", b"\\.\r\n", b"\\."):
                        prior = gaps[-1] if gaps else Gap(0, 0, 0)
                        gaps.append(Gap(retained_chars, data_chars + prior.characters, data_lines + prior.lines))
                        in_copy = False
                        copy_marker = True
                    else:
                        # Escaped physical line endings require a different COPY
                        # framing policy and are deliberately rejected.
                        ending = text.removesuffix("\n").removesuffix("\r")
                        backslashes = len(ending) - len(ending.rstrip("\\"))
                        trailing_escapes = trailing_escapes + backslashes if backslashes == len(ending) else backslashes
                        if complete and trailing_escapes % 2:
                            raise ImportRejected("Escaped physical line endings in streamed COPY data are unsupported.")
                        data_chars += len(text)
                        data_lines += text.count("\r") + text.count("\n") - text.count("\r\n")
                        if previous_cr and text.startswith("\n"):
                            data_lines -= 1
                        previous_cr = text.endswith("\r")
                        continued = not complete
                        if complete:
                            trailing_escapes = 0
                        continue
                elif (dialect == "postgresql" and not continued and complete and boundaries.accepts_data_header
                      and COPY_HEADER.fullmatch(text)):
                    in_copy = True
                    data_chars = data_lines = 0
                    previous_cr = False
                retained_bytes += len(text.encode("utf-8"))
                if retained_bytes > min(SOURCE_BYTES, limits.expanded_bytes):
                    raise LimitExceeded("Canonical SQL exceeds the decoded source byte limit.")
                retained_chars += len(text)
                if copy_marker:
                    text = text.replace("\\.", "  ", 1)
                yield from frame(text)
                continued = not complete
        except UnicodeError:
            raise ImportRejected("SQL must be UTF-8 text.") from None

        if copy_header:
            raise ImportRejected("Unterminated PostgreSQL COPY header.")
        if in_copy:
            raise ImportRejected("Unterminated PostgreSQL COPY data block.")
        if insert is not None:
            raise ImportRejected("Unterminated streamed INSERT VALUES statement.")
        yield from frame("", final=True)

    result = CanonicalParser(None, dialect, limits, deadline).read_windows(retained_windows())
    document_id = digest.hexdigest()
    restore_evidence(result, gaps, [gap.offset for gap in gaps], document_id, deadline)
    result["source_document"]["id"] = document_id
    if gaps:
        # The parser budget includes a same-width document ID placeholder.
        # Only offset/line restoration can increase the serialized size.
        rendered_bytes = 0
        for piece in json.JSONEncoder().iterencode(result):
            deadline_check(deadline)
            rendered_bytes += len(piece)
            if rendered_bytes > limits.metadata_bytes:
                raise LimitExceeded("Canonical metadata exceeds the serialized byte limit.")
    return result


def read_postgres_copy_stream(stream: BinaryIO, limits: Limits, deadline: float):
    return read_data_stream(stream, limits, deadline, "postgresql")
