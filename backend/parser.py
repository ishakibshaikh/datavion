"""Existing regex parser behind a small typed extension point."""

import re
from collections.abc import Iterable
from typing import Protocol

from .analysis import AnalysisCollector
from .config import Limits, load_limits
from .errors import LimitExceeded
from .identifiers import IDENT, norm
from .models import AnalysisResult, DatabaseObject
from .scanner import deadline_check


class Parser(Protocol):
    def __call__(self, stmts: Iterable[str], *, deadline: float | None = None,
                 limits: Limits | None = None) -> AnalysisResult: ...


def analyze(stmts: Iterable[str], *, deadline: float | None = None,
            limits: Limits | None = None) -> AnalysisResult:
    limits = limits if limits is not None else load_limits()
    objects: dict[str, DatabaseObject] = {}
    alterations: list[str] = []
    warnings: list[str] = []
    retained_bytes = 0
    for count, s in enumerate(stmts, 1):
        deadline_check(deadline)
        if count > limits.statements:
            raise LimitExceeded("SQL statement count limit reached.")
        if len(s.encode("utf-8")) > limits.statement_bytes:
            raise LimitExceeded("SQL statement exceeds the byte limit.")
        m=re.match(r'CREATE\s+(?:OR\s+REPLACE\s+)?(?:UNIQUE\s+)?(?:UNLOGGED\s+)?(MATERIALIZED VIEW|TABLE|VIEW|FUNCTION|PROCEDURE|TRIGGER|INDEX|TYPE|SEQUENCE)\s+(?:IF\s+NOT\s+EXISTS\s+)?('+IDENT+')',s,re.I)
        if m or re.match(r'ALTER\s+TABLE', s, re.I):
            retained_bytes += len(s.encode("utf-8"))
            if retained_bytes > limits.metadata_bytes:
                raise LimitExceeded("Retained database schema exceeds the byte limit.")
        if m:
            kind=m[1].lower(); name=norm(m[2]); key=name
            if kind in ('function','procedure'): key=name+'('+s[m.end():].split(')',1)[0].lstrip('(').strip()+')'
            if kind=='trigger':
                on=re.search(r'\bON\s+('+IDENT+')',s,re.I); key=(norm(on[1])+'.' if on else '')+name
            if key not in objects and len(objects) >= limits.objects:
                raise LimitExceeded("Database object count limit reached.")
            if key in objects: warnings.append('Duplicate object key: '+key)
            objects[key]={'id':key,'name':name,'kind':kind,'sql':s,'columns':[]}
        elif re.match(r'ALTER\s+TABLE',s,re.I): alterations.append(s)
    for s in alterations:
        deadline_check(deadline)
        m=re.match(r'ALTER\s+TABLE\s+(?:ONLY\s+)?('+IDENT+')',s,re.I)
        if m and norm(m[1]) in objects: objects[norm(m[1])]['sql']+=';\n'+s
    collector = AnalysisCollector(objects, limits, deadline)
    for k,o in objects.items():
        deadline_check(deadline)
        s=o['sql']; kind=o['kind']
        if kind=='table':
            body=s[s.find('(')+1:]; depth=0; q=False; chunk=''; parts=[]
            for index, c in enumerate(body):
                if index % 4096 == 0:
                    deadline_check(deadline)
                if c=="'":q=not q
                if not q:
                    if c=='(':depth+=1
                    elif c==')':
                        if depth==0:parts.append(chunk);break
                        depth-=1
                    elif c==',' and depth==0:parts.append(chunk);chunk='';continue
                chunk+=c
            for p in parts:
                m=re.match(r'\s*('+IDENT+r')\s+(.+)',p,re.S)
                if m and norm(m[1]) not in ('constraint','primary','foreign','unique','check','exclude','like'):o['columns'].append({'name':norm(m[1]),'definition':m[2].strip()})
        collector.dependencies(o)
        collector.business_rules(o)
    return {'objects':list(objects.values()),'edges':collector.edges,'rules':collector.rules,'warnings':warnings+['Heuristic SQL extraction; dynamic SQL, overloads, column lineage and application-side logic may be incomplete.']}
