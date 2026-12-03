"""State machine for a narrow, top-level INSERT VALUES streaming subset."""

import re

from .errors import ImportRejected

NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:e[+-]?[0-9]+)?", re.I | re.ASCII)
WORDS = {"NULL", "TRUE", "FALSE", "DEFAULT"}


class InsertValues:
    def __init__(self, mysql: bool):
        self.mysql = mysql
        self.state = "row"
        self.quote = ""
        self.escaped = False
        self.token = ""

    def feed(self, text: str) -> int | None:
        """Return the delimiter index, or continue with the next decoded chunk."""
        for index, char in enumerate(text):
            if self.state == "literal":
                if self.escaped:
                    self.escaped = False
                elif char == "\\" and self.mysql:
                    self.escaped = True
                elif char == self.quote:
                    self.state = "quote_closed"
                continue
            if self.state == "quote_closed":
                if char == self.quote:
                    self.state = "literal"
                    continue
                self.state = "after_value"
            if self.state == "token":
                if char.isascii() and (char.isalnum() or char in ".+-"):
                    if len(self.token) < 128:
                        self.token += char
                        continue
                    self.reject()
                if self.token.upper() not in WORDS and NUMBER.fullmatch(self.token) is None:
                    self.reject()
                self.state = "after_value"
            if char in " \t\r\n":
                continue
            if self.state == "row" and char == "(":
                self.state = "value"
            elif self.state == "value" and (char == "'" or self.mysql and char == '"'):
                self.quote = char
                self.state = "literal"
            elif self.state == "value" and char.isascii() and (char.isalnum() or char in ".+-"):
                self.token = char
                self.state = "token"
            elif self.state == "after_value" and char == ",":
                self.state = "value"
            elif self.state == "after_value" and char == ")":
                self.state = "after_row"
            elif self.state == "after_row" and char == ",":
                self.state = "row"
            elif self.state == "after_row" and char == ";":
                return index
            else:
                self.reject()
        return None

    @staticmethod
    def reject() -> None:
        raise ImportRejected("Malformed or unsupported streamed INSERT VALUES statement.")
