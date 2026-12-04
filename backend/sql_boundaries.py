"""Resumable SQL lexical boundary state used before framing dump data."""

import re
from array import array
from dataclasses import dataclass

from .canonical_scanner import DIRECTIVE, DOLLAR, PENDING_DOCUMENT_ID, Dialect, EvidenceWindow, LINE, Span, Statement, scan
from .errors import ImportRejected, LimitExceeded
from .scanner import deadline_check

LOOKAHEAD = 128
DOLLAR_PREFIX = re.compile(r"\$[A-Za-z_][A-Za-z_0-9]*\Z")


@dataclass(frozen=True)
class Boundary:
    end: int
    terminator: str = ""


class SqlBoundaries:
    """Track statement scope without storing or replaying preceding SQL."""

    def __init__(self, dialect: Dialect, deadline: float | None):
        self.dialect = dialect
        self.deadline = deadline
        self.pending = ""
        self.position = 0
        self.executable = False
        self.delimiter = ";"
        self.started = False
        self.line_start = True
        self.previous = ""
        self.before_previous = ""
        self.quote = ""
        self.escape = False
        self.comment = 0
        self.line_comment = False

    @property
    def accepts_data_header(self) -> bool:
        return (not self.started and not self.quote and not self.comment
                and not self.line_comment and not self.pending and self.delimiter == ";")

    def feed(self, chunk: str, *, final: bool = False) -> list[Boundary]:
        text = self.pending + chunk
        complete_line = final or text.endswith(("\r", "\n"))
        end = len(text) if complete_line else max(0, len(text) - max(LOOKAHEAD, len(self.quote)))
        boundaries = []
        i = 0
        while i < end:
            if i % 4096 == 0:
                deadline_check(self.deadline)
            char = text[i]
            size = 1
            if self.line_comment:
                self.line_comment = char not in "\r\n"
            elif self.comment:
                if text.startswith("*/", i):
                    self.comment -= 1
                    size = 2
                    if not self.comment and self.executable:
                        boundaries.append(Boundary(self.position + i + size))
                        self.executable = False
                elif self.dialect in {"postgresql", "oracle"} and text.startswith("/*", i):
                    self.comment += 1
                    size = 2
            elif self.quote:
                if self.quote.startswith("$"):
                    if text.startswith(self.quote, i):
                        size = len(self.quote)
                        self.quote = ""
                elif self.escape and char == "\\":
                    size = min(2, len(text) - i)
                elif char == self.quote:
                    if text.startswith(char * 2, i):
                        size = 2
                    else:
                        self.quote = ""
            elif self.dialect in {"mysql", "mariadb"} and self.line_start and not self.started and (directive := DIRECTIVE.match(text, i)):
                value = directive[1].strip()
                if re.fullmatch(r"[;/$!~@%^|&*+=:<>?.-]{1,12}", value):
                    self.delimiter = value
                if not complete_line and directive.end() == len(text):
                    break
                size = directive.end() - i
                boundaries.append(Boundary(self.position + i + size))
            elif self.dialect == "sqlserver" and self.line_start and re.match(
                r"(?i:GO)[ \t]+[0-9]+(?:[ \t]|\r|\n|$)", text[i:]
            ):
                # sqlcmd GO N repeats a batch. Never silently drop or replay it.
                raise ImportRejected("SQL Server GO repetition is unsupported.")
            elif self.dialect == "sqlserver" and self.line_start and (
                batch := re.match(r"(?i:GO)[ \t]*(?:\r\n|\n|\r|$)", text[i:])
            ):
                # GO is a sqlcmd batch separator, not executable T-SQL. Keep
                # original source coordinates; never substitute a fake ';'.
                boundaries.append(Boundary(self.position + i))
                size = len(batch[0])
                boundaries.append(Boundary(self.position + i + size))
                self.started = False
            elif self.dialect == "oracle" and self.line_start and (
                slash := re.match(r"/[ \\t]*(?:\\r\\n|\\n|\\r|$)", text[i:])
            ):
                # SQL*Plus' slash runs the previous buffer in a client. Here
                # it is only a separator: never replay or execute uploaded SQL.
                boundaries.append(Boundary(self.position + i))
                size = len(slash[0])
                boundaries.append(Boundary(self.position + i + size))
                self.started = False
            elif text.startswith(self.delimiter, i):
                self.started = False
                size = len(self.delimiter)
                boundaries.append(Boundary(self.position + i + size, self.delimiter))
            elif (text.startswith("--", i) and (self.dialect in {"postgresql", "oracle"} or i + 2 == len(text)
                  or text[i + 2].isspace())) or (self.dialect in {"mysql", "mariadb"} and char == "#"):
                self.line_comment = True
            elif text.startswith("/*", i):
                self.comment = 1
                self.executable = self.dialect in {"mysql", "mariadb"} and not self.started and (text.startswith("/*!", i) or self.dialect == "mariadb" and text.startswith("/*M!", i))
                size = 2
            elif char in "'\"\x60" or self.dialect == "sqlserver" and char == "[":
                self.started = True
                self.quote = "]" if char == "[" else char
                self.escape = (self.dialect in {"mysql", "mariadb"} and char != "\x60") or (
                    char == "'" and self.previous in {"e", "E"}
                    and not (self.before_previous.isalnum() or self.before_previous in {"_", "$"})
                )
            elif self.dialect == "postgresql" and char == "$" and not (
                    self.previous.isalnum() or self.previous in {"_", "$"}):
                match = DOLLAR.match(text, i)
                if match:
                    self.quote = match[0]
                    size = len(self.quote)
                    if not complete_line:
                        end = min(end, max(i + size, len(text) - size))
                elif not complete_line and DOLLAR_PREFIX.fullmatch(text[i:]):
                    break
                self.started = True
            elif not char.isspace():
                self.started = True

            last = text[i + size - 1]
            self.line_start = last in "\r\n"
            self.before_previous = text[i + size - 2] if size > 1 else self.previous
            self.previous = last
            i += size
        self.pending = text[i:]
        self.position += i
        if final:
            boundaries.append(Boundary(self.position))
        return boundaries


class StatementWindows:
    """Drain retained data as bounded, coordinate-aware canonical statement windows."""

    def __init__(self, dialect, limits, deadline):
        self.boundaries = SqlBoundaries(dialect, deadline)
        self.dialect = dialect
        self.limits = limits
        self.deadline = deadline
        self.buffer = ""
        self.offset = 0
        self.line = self.column = 1
        self.number = 0

    def feed(self, text: str, *, final: bool = False):
        self.buffer += text
        consumed = 0
        for boundary in self.boundaries.feed(text, final=final):
            size = boundary.end - self.offset
            window = self.buffer[consumed:consumed + size]
            if window:
                yield from self.tokenize(window, boundary.terminator)
            consumed += size
        self.buffer = self.buffer[consumed:]
        if len(self.buffer) > self.limits.statement_bytes:
            raise LimitExceeded("SQL statement exceeds the byte limit.")

    def tokenize(self, text, terminator):
        offsets = array("I", [0])
        offsets.extend(match.end() for match in LINE.finditer(text))
        end_line = self.line + len(offsets) - 1
        end_column = 1 + len(text) - offsets[-1] if len(offsets) > 1 else self.column + len(text)
        origin: Span = {
            "document_id": PENDING_DOCUMENT_ID, "statement": 0,
            "start_offset": self.offset, "end_offset": self.offset + len(text),
            "start_line": self.line, "start_column": self.column, "end_line": end_line, "end_column": end_column,
        }
        source = EvidenceWindow(text, origin, offsets)
        for item in scan(text, self.dialect, self.limits, self.deadline, offset=self.offset,
                         framed_terminator=terminator):
            self.number += 1
            if self.number > self.limits.statements:
                raise LimitExceeded("SQL statement count limit reached.")
            yield Statement(self.number, item.tokens, item.start, item.end, item.issue), source
        self.offset += len(text)
        self.line, self.column = end_line, end_column
