"""Bounded source framing for explicit dump dialects; uploaded SQL is never executed."""

from __future__ import annotations

import re
from array import array
from codecs import getincrementaldecoder
from bisect import bisect_right
from dataclasses import dataclass
from hashlib import sha256
from typing import BinaryIO, Iterator, Literal, TypedDict

from .config import Limits
from .errors import ImportRejected, LimitExceeded
from .import_jobs import checkpoint
from .scanner import deadline_check

Dialect = Literal["postgresql", "mysql", "mariadb", "sqlserver", "oracle"]
SOURCE_BYTES = 8 << 20
TOKEN_LIMIT = 24_000
PENDING_DOCUMENT_ID = "0" * 64
WORD = re.compile(r"[\w$]+", re.UNICODE)
DOLLAR = re.compile(r"\$(?:[A-Za-z_][A-Za-z_0-9]*)?\$")
BLOCK = re.compile(r"/\*|\*/")
LINE = re.compile(r"\r\n|[\r\n]")
DIRECTIVE = re.compile(r"[ \t]*DELIMITER[ \t]+([^\r\n]+)", re.I)


class Span(TypedDict):
    document_id: str
    statement: int
    start_offset: int
    end_offset: int
    start_line: int
    start_column: int
    end_line: int
    end_column: int


@dataclass(frozen=True)
class Token:
    text: str
    start: int
    end: int
    kind: str

    @property
    def keyword(self) -> str:
        return self.text.upper() if self.kind == "word" else ""


@dataclass(frozen=True)
class Statement:
    number: int
    tokens: list[Token]
    start: int
    end: int
    issue: str | None = None


class Source:
    def __init__(self, text: str, limits: Limits, deadline: float | None):
        data = text.encode("utf-8")
        if len(data) > min(limits.expanded_bytes, SOURCE_BYTES):
            raise LimitExceeded("Canonical SQL exceeds the decoded source byte limit.")
        if "\x00" in text:
            raise ImportRejected("SQL must be plain text.")
        self._initialize(text, sha256(data).hexdigest(), deadline)

    @classmethod
    def from_binary(cls, stream: BinaryIO, limits: Limits, deadline: float | None,
                    *, chunk_size: int = 64 << 10) -> "Source":
        """Decode and hash bounded chunks while preserving the original text coordinates."""
        decoder = getincrementaldecoder("utf-8-sig")()
        digest = sha256()
        pieces: list[str] = []
        received = 0
        budget = min(limits.expanded_bytes, SOURCE_BYTES)
        try:
            while True:
                deadline_check(deadline)
                chunk = stream.read(min(chunk_size, budget + 1 - received))
                received += len(chunk)
                if received > budget:
                    raise LimitExceeded("Canonical SQL exceeds the decoded source byte limit.")
                checkpoint(processed=len(chunk))
                text = decoder.decode(chunk, final=not chunk)
                if "\x00" in text:
                    raise ImportRejected("SQL must be plain text.")
                if text:
                    digest.update(text.encode("utf-8"))
                    pieces.append(text)
                if not chunk:
                    break
        except UnicodeError:
            raise ImportRejected("SQL must be UTF-8 text.") from None
        source = cls.__new__(cls)
        text = "".join(pieces)
        pieces.clear()
        source._initialize(text, digest.hexdigest(), deadline)
        return source

    def _initialize(self, text: str, document_id: str, deadline: float | None) -> None:
        self.text = text
        self.id = document_id
        self.lines = array("I", [0])
        for index, match in enumerate(LINE.finditer(text)):
            if index % 4096 == 0:
                deadline_check(deadline)
            self.lines.append(match.end())

    def excerpt(self, start: int, end: int) -> str:
        return self.text[start:end]

    def span(self, statement: Statement, start: int | None = None, end: int | None = None) -> Span:
        low = statement.start if start is None else start
        high = statement.end if end is None else end
        first, last = bisect_right(self.lines, low), bisect_right(self.lines, high)
        return {"document_id": self.id, "statement": statement.number, "start_offset": low, "end_offset": high,
                "start_line": first, "start_column": low - self.lines[first - 1] + 1,
                "end_line": last, "end_column": high - self.lines[last - 1] + 1}


@dataclass(frozen=True)
class EvidenceWindow:
    """One retained statement with the coordinates of its original source."""

    text: str
    origin: Span
    lines: array

    @classmethod
    def capture(cls, source: Source | "EvidenceWindow", statement: Statement) -> "EvidenceWindow":
        text = source.excerpt(statement.start, statement.end)
        line_offsets = array("I", [0])
        line_offsets.extend(match.end() for match in LINE.finditer(text))
        return cls(text, source.span(statement), line_offsets)

    def excerpt(self, start: int, end: int) -> str:
        offset = self.origin["start_offset"]
        return self.text[start - offset:end - offset]

    def span(self, statement: Statement, start: int | None = None, end: int | None = None) -> Span:
        low = statement.start if start is None else start
        high = statement.end if end is None else end
        offset = self.origin["start_offset"]

        def coordinates(position: int) -> tuple[int, int]:
            local = position - offset
            line = bisect_right(self.lines, local) - 1
            column = local - self.lines[line] + (1 if line else self.origin["start_column"])
            return self.origin["start_line"] + line, column

        first, first_col = coordinates(low)
        last, last_col = coordinates(high)
        return {"document_id": self.origin["document_id"], "statement": statement.number,
                "start_offset": low, "end_offset": high, "start_line": first, "start_column": first_col,
                "end_line": last, "end_column": last_col}


def quoted_end(text: str, start: int, quote: str, escapes: bool, deadline: float | None) -> int | None:
    i = start + 1
    cycles = 0
    while i < len(text):
        cycles += 1
        if cycles % 4096 == 0:
            deadline_check(deadline)
        if escapes and text[i] == "\\":
            i += 2
        elif text[i] == quote:
            if text.startswith(quote * 2, i):
                i += 2
            else:
                return i + 1
        else:
            i += 1
    return None


def block_end(text: str, start: int, nested: bool, deadline: float | None) -> int | None:
    depth = 1
    for match in BLOCK.finditer(text, start + 2):
        deadline_check(deadline)
        if match[0] == "*/":
            depth -= 1
            if not depth:
                return match.end()
        elif nested:
            depth += 1
    return None


def skip_copy(text: str, offset: int, deadline: float | None) -> int | None:
    line = LINE.search(text, offset)
    while line:
        deadline_check(deadline)
        start = line.end()
        line = LINE.search(text, start)
        end = line.start() if line else len(text)
        if text[start:end] == r"\.":
            return line.end() if line else end
    return None


def scan(text: str, dialect: Dialect, limits: Limits, deadline: float | None,
         *, directives: bool = True, offset: int = 0, framed_terminator: str | None = None) -> Iterator[Statement]:
    i = number = 0
    start = None
    tokens: list[Token] = []
    delimiter = ";"
    depth = 0
    issue = None

    def frame(end: int, error: str | None = None) -> Statement:
        nonlocal number
        number += 1
        low = start if start is not None else i
        if number > limits.statements:
            raise LimitExceeded("SQL statement count limit reached.")
        if len(text[low:end].encode("utf-8")) > limits.statement_bytes:
            raise LimitExceeded("SQL statement exceeds the byte limit.")
        return Statement(number, tokens, low + offset, end + offset, error or issue)

    while i < len(text):
        deadline_check(deadline)
        if start is not None and i - start > limits.statement_bytes:
            raise LimitExceeded("SQL statement exceeds the byte limit.")
        if directives and dialect in {"mysql", "mariadb"} and not tokens and (i == 0 or text[i - 1] in "\r\n"):
            directive = DIRECTIVE.match(text, i)
            if directive:
                value = directive[1].strip()
                if not re.fullmatch(r"[;/$!~@%^|&*+=:<>?.-]{1,12}", value):
                    yield frame(directive.end(), "invalid_delimiter")
                else:
                    delimiter = value
                i = directive.end()
                continue
        char = text[i]
        if char.isspace():
            i += 1
            continue
        ends_frame = framed_terminator is not None and bool(framed_terminator) and i == len(text) - len(framed_terminator)
        if ends_frame or framed_terminator is None and text.startswith(delimiter, i):
            end = i + len(delimiter) if framed_terminator is None else len(text)
            if tokens:
                is_copy = framed_terminator is None and dialect == "postgresql" and tokens[0].keyword == "COPY" and any(
                    a.keyword == "FROM" and b.keyword == "STDIN" for a, b in zip(tokens, tokens[1:])
                )
                if is_copy:
                    destination = skip_copy(text, end, deadline)
                    if destination is None:
                        yield frame(end, "unterminated_copy")
                        return
                    yield frame(end)
                    end = destination
                else:
                    yield frame(end, "unbalanced_parentheses" if depth else None)
                tokens, start, depth, issue = [], None, 0, None
            i = end
            continue
        if (text.startswith("--", i) and (dialect in {"postgresql", "sqlserver", "oracle"} or i + 2 == len(text) or text[i + 2].isspace())
                or dialect in {"mysql", "mariadb"} and char == "#"):
            line = LINE.search(text, i)
            i = line.end() if line else len(text)
            continue
        if text.startswith("/*", i):
            end = block_end(text, i, dialect in {"postgresql", "sqlserver", "oracle"}, deadline)
            if end is None:
                yield frame(len(text), "unterminated_comment")
                return
            if dialect in {"mysql", "mariadb"} and (text.startswith("/*!", i) or dialect == "mariadb" and text.startswith("/*M!", i)):
                if not tokens:
                    yield frame(end, "executable_comment")
                else:
                    issue = "executable_comment"
            i = end
            continue
        if start is None:
            start = i
        dollar = DOLLAR.match(text, i) if dialect == "postgresql" and char == "$" else None
        if dollar:
            close = text.find(dollar[0], dollar.end())
            end = close + len(dollar[0]) if close >= 0 else None
            kind = "body"
        elif char in "'\"\x60" or dialect == "sqlserver" and char == "[":
            if char == "\x60" and dialect not in {"mysql", "mariadb"}:
                issue = "unexpected_dialect_identifier"
            escapes = dialect in {"mysql", "mariadb"} and char != "\x60" or (
                char == "'" and tokens and tokens[-1].keyword == "E" and tokens[-1].end == i + offset
            )
            end = quoted_end(text, i, "]" if char == "[" else char, bool(escapes), deadline)
            kind = "quoted" if char in {"\x60", "["} or char == '"' and dialect in {"postgresql", "sqlserver", "oracle"} else "literal"
        else:
            word = WORD.match(text, i)
            end, kind = (word.end(), "word") if word else (i + 1, "punctuation")
            if word and framed_terminator:
                end = min(end, len(text) - len(framed_terminator))
            elif word and delimiter != ";":
                embedded = text.find(delimiter, i + 1, end + len(delimiter) - 1)
                if embedded >= 0 and embedded < end:
                    end = embedded
            if char in "()":
                depth += 1 if char == "(" else -1
                if depth < 0:
                    issue = "unbalanced_parentheses"
        if end is None:
            yield frame(len(text), "unterminated_literal")
            return
        if end - start > limits.statement_bytes or len(tokens) >= TOKEN_LIMIT:
            raise LimitExceeded("Canonical SQL statement exceeds the size or token limit.")
        tokens.append(Token(text[i:end], i + offset, end + offset, kind))
        i = end
    if tokens:
        yield frame(len(text), "unbalanced_parentheses" if depth else None)
