"""Dependency evidence, candidate rules, and reverse-graph impact."""

import re
from collections import defaultdict, deque

from .config import Limits
from .errors import LimitExceeded
from .identifiers import IDENT, norm
from .models import AnalysisResult, DatabaseObject, Edge, ImpactResult, RuleCandidate
from .scanner import deadline_check


class AnalysisCollector:
    """Gather bounded results while preserving per-object traversal order."""

    def __init__(self, objects: dict[str, DatabaseObject], limits: Limits, deadline: float | None):
        self.objects = objects
        self.limits = limits
        self.deadline = deadline
        self.edges: list[Edge] = []
        self.rules: list[RuleCandidate] = []
        self.aliases: dict[str, set[str]] = defaultdict(set)
        self.edge_keys: set[tuple[str, str, str]] = set()
        for key, obj in objects.items():
            self.aliases[obj["name"]].add(key)
            self.aliases[obj["name"].split(".")[-1]].add(key)

    def resolve(self, name: str, source: str) -> str | None:
        name = norm(name)
        schema = source.rsplit(".", 1)[0] if "." in source else ""
        if name in self.objects:
            return name
        if schema + "." + name in self.objects:
            return schema + "." + name
        matches = self.aliases.get(name, ())
        return next(iter(matches)) if len(matches) == 1 else None

    def dependencies(self, obj: DatabaseObject) -> None:
        k, s, kind = obj["id"], obj["sql"], obj["kind"]
        patterns=[('foreign key',r'\bREFERENCES\s+('+IDENT+')'),('read',r'\b(?:FROM|JOIN)\s+('+IDENT+')'),('write',r'\b(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+('+IDENT+')'),('call',r'\b(?:CALL|PERFORM|EXECUTE\s+FUNCTION|EXECUTE\s+PROCEDURE)\s+('+IDENT+')')]
        if kind in ('trigger','index'):patterns.append(('attached to',r'\bON\s+('+IDENT+')'))
        for typ,pat in patterns:
            for m in re.finditer(pat,s,re.I):
                target=self.resolve(m[1], obj["name"])
                deadline_check(self.deadline)
                edge_key = (k, target, typ)
                if target and target != k and edge_key not in self.edge_keys:
                    if len(self.edges) >= self.limits.objects * 10:
                        raise LimitExceeded("Database dependency count limit reached.")
                    self.edge_keys.add(edge_key)
                    self.edges.append({'source': k, 'target': target, 'type': typ, 'evidence': m[0]})

    def business_rules(self, obj: DatabaseObject) -> None:
        k, s, kind = obj["id"], obj["sql"], obj["kind"]
        for m in re.finditer(r'\b(?:CHECK\s*\([^;\n]+|NOT NULL\b|UNIQUE\b|PRIMARY KEY\b|FOREIGN KEY\b|IF\s+[^\n;]+|RAISE\s+EXCEPTION[^;\n]+)',s,re.I):
            deadline_check(self.deadline)
            if len(self.rules) >= self.limits.objects * 10:
                raise LimitExceeded("Database rule count limit reached.")
            self.rules.append({'object':k,'evidence':m[0][:500],'type':'constraint' if kind=='table' else 'logic candidate'})


def impact(data: AnalysisResult, key: str) -> list[ImpactResult]:
    incoming = defaultdict(list)
    for edge in data['edges']:
        incoming[edge['target']].append(edge['source'])
    seen = {key: 0}
    queue = deque([key])
    while queue:
        target = queue.popleft()
        for source in incoming[target]:
            if source not in seen:
                seen[source] = seen[target] + 1
                queue.append(source)
    return [{'object': object_id, 'distance': distance} for object_id, distance in seen.items() if distance]
