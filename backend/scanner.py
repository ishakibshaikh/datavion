"""Bounded line and SQL statement scanning for the legacy parser."""

import re
import time
from collections.abc import Iterable, Iterator
from typing import BinaryIO

from .config import Limits, load_limits
from .errors import ImportRejected, LimitExceeded
from .import_jobs import checkpoint


def deadline_check(deadline: float | None) -> None:
    checkpoint()
    if deadline is not None and time.monotonic() >= deadline:
        raise LimitExceeded("Database processing time limit reached.")


def bounded_lines(source: BinaryIO, deadline: float, limits: Limits) -> Iterator[str]:
    consumed = 0
    while True:
        deadline_check(deadline)
        allowance = min(limits.statement_bytes, limits.expanded_bytes - consumed)
        line = source.readline(allowance + 1)
        if not line:
            return
        consumed += len(line)
        checkpoint(processed=len(line))
        if consumed > limits.expanded_bytes:
            raise LimitExceeded("Expanded database content exceeds the byte limit.")
        if len(line) > limits.statement_bytes:
            raise LimitExceeded("SQL line exceeds the statement byte limit.")
        try:
            yield line.decode("utf-8-sig" if consumed == len(line) else "utf-8")
        except UnicodeError:
            raise ImportRejected("SQL must be UTF-8 text.") from None

def statements(lines: Iterable[str], *, deadline: float | None = None, strict: bool = False,
               limits: Limits | None = None) -> Iterator[str]:
    limits = limits if limits is not None else load_limits()
    # Streaming dump reader: skip COPY payload and INSERT data; respect quoted strings and dollar bodies.
    buf=''; quote=None; copy=False; block=False
    count = depth = 0
    max_size = limits.statement_bytes
    for line in lines:
        deadline_check(deadline)
        if strict and '\x00' in line:
            raise ImportRejected("SQL must be plain text.")
        if copy:
            if line.strip()==r'\.': copy=False
            continue
        if not buf.strip() and (line.lstrip().startswith(('\\','--')) or not line.strip()): continue
        if not buf.strip() and re.match(r'\s*COPY\b.*FROM\s+stdin\s*;',line,re.I): copy=True; continue
        if not buf.strip() and re.match(r'\s*GO\s*$',line,re.I): continue
        i=0
        while i<len(line):
            if i % 4096 == 0:
                deadline_check(deadline)
            if len(buf) >= max_size and line[i] != ';':
                raise LimitExceeded("SQL statement exceeds the byte limit.")
            c=line[i]; pair=line[i:i+2]
            if block:
                if pair=='*/': block=False; i+=2; buf+=' '; continue
                i+=1; continue
            if quote:
                if line.startswith(quote,i):
                    if quote in ("'",'"') and line.startswith(quote*2,i): buf+=quote*2; i+=2; continue
                    buf+=quote; i+=len(quote); quote=None; continue
                buf+=c; i+=1; continue
            if pair=='--': buf+='\n'; break
            if pair=='/*': block=True; i+=2; continue
            if c in "'\"`": quote=c
            elif c=='$':
                m=re.match(r'\$[\w]*\$',line[i:]);
                if m: quote=m[0]; buf+=quote; i+=len(quote); continue
            if c==';' and not quote:
                if strict and depth:
                    raise ImportRejected("Unbalanced parentheses in SQL statement.")
                count += 1
                if count > limits.statements:
                    raise LimitExceeded("SQL statement count limit reached.")
                s=buf.strip(); buf=''; i+=1
                if len(s.encode('utf-8')) > max_size:
                    raise LimitExceeded("SQL statement exceeds the byte limit.")
                if re.match(r'CREATE\s|ALTER\s+TABLE|COMMENT\s+ON',s,re.I): yield s
                if re.match(r'COPY\b.*FROM\s+stdin',s,re.I|re.S): copy=True; break
                continue
            if not quote and c in '()':
                depth += 1 if c == '(' else -1
            buf+=c; i+=1
    if strict and (depth or quote or block or copy):
        raise ImportRejected("Incomplete SQL statement or COPY data.")
    if buf.strip():
        if count >= limits.statements:
            raise LimitExceeded("SQL statement count limit reached.")
        if len(buf.encode('utf-8')) > max_size:
            raise LimitExceeded("SQL statement exceeds the byte limit.")
    if buf.strip() and re.match(r'CREATE\s|ALTER\s+TABLE',buf.strip(),re.I): yield buf.strip()
