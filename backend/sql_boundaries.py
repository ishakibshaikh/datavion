"""Resumable SQL lexical boundary state used before framing dump data."""

import re

from .canonical_scanner import DIRECTIVE, DOLLAR, Dialect
from .errors import LimitExceeded
from .scanner import deadline_check

LOOKAHEAD = 128
DOLLAR_PREFIX = re.compile(r"\$[A-Za-z_][A-Za-z_0-9]*\Z")


class SqlBoundaries:
    """Track statement scope without storing or replaying preceding SQL."""

    def __init__(self, dialect: Dialect, deadline: float | None):
        self.dialect = dialect
        self.deadline = deadline
        self.pending = ""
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

    def feed(self, chunk: str) -> None:
        text = self.pending + chunk
        end = len(text) if text.endswith(("\r", "\n")) else max(0, len(text) - LOOKAHEAD)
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
                elif self.dialect == "postgresql" and text.startswith("/*", i):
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
            elif self.dialect == "mysql" and self.line_start and not self.started and (directive := DIRECTIVE.match(text, i)):
                value = directive[1].strip()
                if re.fullmatch(r"[;/$!~@%^|&*+=:<>?.-]{1,12}", value):
                    self.delimiter = value
                size = directive.end() - i
            elif text.startswith(self.delimiter, i):
                self.started = False
                size = len(self.delimiter)
            elif (text.startswith("--", i) and (self.dialect == "postgresql" or i + 2 == len(text)
                  or text[i + 2].isspace())) or (self.dialect == "mysql" and char == "#"):
                self.line_comment = True
            elif text.startswith("/*", i):
                self.comment = 1
                size = 2
            elif char in "'\"\x60":
                self.started = True
                self.quote = char
                self.escape = (self.dialect == "mysql" and char != "\x60") or (
                    char == "'" and self.previous in {"e", "E"}
                    and not (self.before_previous.isalnum() or self.before_previous in {"_", "$"})
                )
            elif self.dialect == "postgresql" and char == "$" and not (
                    self.previous.isalnum() or self.previous in {"_", "$"}):
                match = DOLLAR.match(text, i)
                if match:
                    self.quote = match[0]
                    if len(self.quote) > LOOKAHEAD:
                        raise LimitExceeded("PostgreSQL dollar quote tag exceeds the streaming lookahead limit.")
                    size = len(self.quote)
                elif end < len(text) and DOLLAR_PREFIX.fullmatch(text[i:]):
                    raise LimitExceeded("PostgreSQL dollar quote tag exceeds the streaming lookahead limit.")
                self.started = True
            elif not char.isspace():
                self.started = True

            last = text[i + size - 1]
            self.line_start = last in "\r\n"
            self.before_previous = text[i + size - 2] if size > 1 else self.previous
            self.previous = last
            i += size
        self.pending = text[i:]
