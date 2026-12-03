"""Conservative PostgreSQL/MySQL/MariaDB schema-only metadata extraction and deferred resolution."""

import json
from collections import defaultdict
from dataclasses import dataclass, field

from .canonical_models import ColumnMetadata, Constraint, Diagnostic, Evidence, Identifier, Identity, identifier, object_id
from .canonical_scanner import PENDING_DOCUMENT_ID, Dialect, EvidenceWindow, Source, Statement, Token, scan
from .config import Limits
from .errors import LimitExceeded
from .scanner import deadline_check

KINDS = {"TABLE", "VIEW", "MATERIALIZED VIEW", "SEQUENCE", "INDEX", "FUNCTION", "PROCEDURE", "TRIGGER"}
RELATIONS = {"table", "view", "materialized view"}
ROUTINES = {"function", "procedure"}
MODES = {"IN", "OUT", "INOUT", "VARIADIC"}
TYPES = {"INT", "INTEGER", "SMALLINT", "BIGINT", "TEXT", "VARCHAR", "CHAR", "NUMERIC", "DECIMAL", "BOOLEAN",
         "INT4", "INT2", "INT8", "BOOL", "TIMESTAMP", "TIME", "DATE", "DOUBLE", "REAL", "FLOAT", "CHARACTER", "JSON", "JSONB", "BYTEA"}
COLUMN_MARKERS = {"PRIMARY", "REFERENCES", "UNIQUE", "CHECK", "NOT", "NULL", "DEFAULT", "GENERATED",
                  "AUTO_INCREMENT", "CONSTRAINT", "COLLATE", "COMMENT"}
TYPE_ALIASES = {"int": "integer", "int4": "integer", "int2": "smallint", "int8": "bigint",
                "bool": "boolean", "decimal": "numeric", "character varying": "varchar"}


def word(tokens, i):
    return tokens[i].keyword if 0 <= i < len(tokens) else ""


def symbol(tokens, i, value):
    return 0 <= i < len(tokens) and tokens[i].text == value and tokens[i].kind == "punctuation"


def name_at(tokens, i, dialect):
    parts = []
    while i < len(tokens) and tokens[i].kind in {"word", "quoted"}:
        if len(parts) == 3:
            return [], i
        parts.append(identifier(tokens[i], dialect))
        i += 1
        if not symbol(tokens, i, "."):
            return parts, i
        i += 1
    return [], i


def group(tokens, start):
    if not symbol(tokens, start, "("):
        return [], start
    level = 0
    for i in range(start, len(tokens)):
        if symbol(tokens, i, "("):
            level += 1
        if symbol(tokens, i, ")"):
            level -= 1
            if not level:
                return tokens[start + 1:i], i + 1
    return [], start


def comma_groups(tokens):
    start = depth = 0
    for i in range(len(tokens)):
        if symbol(tokens, i, "("):
            depth += 1
        elif symbol(tokens, i, ")"):
            depth -= 1
        elif not depth and symbol(tokens, i, ","):
            yield tokens[start:i]
            start = i + 1
    if start < len(tokens):
        yield tokens[start:]


@dataclass
class Entry:
    id: str
    identity: Identity
    identifiers: list[Identifier]
    statement: Statement
    sql: str
    evidence: Evidence
    columns: list[ColumnMetadata] = field(default_factory=list)
    constraints: list[Constraint] = field(default_factory=list)
    constraint_excerpts: list[str] = field(default_factory=list)
    attributes: dict = field(default_factory=dict)


@dataclass
class Reference:
    owner: Entry
    parts: list[Identifier]
    kinds: set[str]
    relation: str
    evidence: Evidence
    context: tuple[str | None, ...]
    constraint: Constraint | None = None


class CanonicalParser:
    def __init__(self, text: str | Source | None, dialect: Dialect, limits: Limits, deadline: float | None):
        self.dialect, self.limits, self.deadline = dialect, limits, deadline
        self.source: Source | EvidenceWindow | None = Source(text, limits, deadline) if isinstance(text, str) else text
        self.document_id = self.source.id if isinstance(self.source, Source) else PENDING_DOCUMENT_ID
        self.path: tuple[str | None, ...] = ("dbo",) if dialect == "sqlserver" else (None,)
        self.namespaces: dict[str, dict] = {}
        self.mysql_spellings: dict[tuple, set[str]] = defaultdict(set)
        self.objects: dict[str, Entry] = {}
        self.registry: dict[tuple, list[Entry]] = defaultdict(list)
        self.unqualified: dict[tuple, list[Entry]] = defaultdict(list)
        self.references: list[Reference] = []
        self.routine_rules: list[dict] = []
        self.alters: list[tuple] = []
        self.diagnostics: list[Diagnostic] = []
        self.resources = 0

    def consume(self, amount=1):
        self.resources += amount
        if self.resources > self.limits.metadata_bytes:
            raise LimitExceeded("Canonical metadata exceeds the processing budget.")

    def diagnostic(self, code, message, statement, *, span=None):
        self.consume(256)
        if len(self.diagnostics) >= self.limits.statements:
            raise LimitExceeded("Canonical diagnostic count limit reached.")
        self.diagnostics.append({"code": code, "severity": "error" if code == "malformed_statement" else "warning", "dialect": self.dialect,
                                 "message": message, "span": span or self.source.span(statement),
                                 "incomplete": True})

    def excerpt(self, tokens):
        assert self.source is not None
        return self.source.excerpt(tokens[0].start, tokens[-1].end) if tokens else ""

    def evidence(self, statement, tokens=None):
        if not tokens:
            return {"level": "statement", "span": self.source.span(statement)}
        return {"level": "token_range", "span": self.source.span(statement, tokens[0].start, tokens[-1].end)}

    def read(self):
        assert isinstance(self.source, Source)
        for statement in scan(self.source.text, self.dialect, self.limits, self.deadline):
            self.statement(statement)
        return self.finish()

    def read_windows(self, windows):
        for statement, source in windows:
            self.source = source
            self.statement(statement)
        return self.finish()

    def finish(self):
        self.source = None
        for statement, parts, items, context, window in self.alters:
            self.source = window
            deadline_check(self.deadline)
            candidates = self.lookup(parts, {"table"}, context)
            if len(candidates) == 1:
                used = self.constraint(candidates[0], statement, items, None, context)
                if used < len(items) and not symbol(items, used, ";"):
                    self.diagnostic("partial_extraction", "Trailing ALTER TABLE clauses were not interpreted.", statement)
            else:
                self.diagnostic("ambiguous_reference" if candidates else "unresolved_reference",
                                "ALTER TABLE target could not be uniquely resolved.", statement)
        self.source = None
        self.alters.clear()
        return self.results()

    def statement(self, statement):
        if statement.issue:
            self.diagnostic("unsupported_executable_comment" if statement.issue == "executable_comment"
                            else "malformed_statement", "Statement omitted: " + statement.issue.replace("_", " "), statement)
            return
        tokens = statement.tokens
        if not tokens:
            return
        first = word(tokens, 0)
        if first == "GO" and self.dialect == "sqlserver":
            return
        if first == "USE" and self.dialect in {"mysql", "mariadb"}:
            parts, end = name_at(tokens, 1, self.dialect)
            if len(parts) == 1:
                self.path = (parts[0]["value"],)
                return
        if first == "SET" and self.dialect == "postgresql" and word(tokens, 1) == "SEARCH_PATH":
            parts = tokens[3:]
            if parts and all(t.kind in {"quoted", "word"} or t.text == "," for t in parts):
                values = tuple(identifier(t, self.dialect)["value"] for t in parts if t.text != ",")
                if values and "$user" not in values:
                    self.path = values
                    return
            self.path = (None,)
            self.diagnostic("unknown_schema_context", "Search path could not be determined.", statement)
            return
        if first in {"INSERT", "COPY", "SET", "BEGIN", "COMMIT", "ROLLBACK", "LOCK", "UNLOCK"}:
            return
        if first == "ALTER" and word(tokens, 1) == "TABLE":
            index = 3 if word(tokens, 2) == "ONLY" else 2
            parts, end = name_at(tokens, index, self.dialect)
            if parts and word(tokens, end) == "ADD":
                self.consume(statement.end - statement.start)
                assert self.source is not None
                window = EvidenceWindow.capture(self.source, statement)
                self.alters.append((statement, parts, tokens[end + 1:], self.path, window))
                return
        if first == "CREATE":
            self.create(statement)
            return
        self.diagnostic("unsupported_statement", "Metadata-bearing or unknown statement was not extracted.", statement)

    def create(self, statement):
        tokens = statement.tokens
        index = 1
        if word(tokens, index) == "OR" and word(tokens, index + 1) == "REPLACE":
            index += 2
        unique = word(tokens, index) == "UNIQUE"
        if unique or word(tokens, index) == "UNLOGGED":
            index += 1
        kind = word(tokens, index)
        if kind == "MATERIALIZED" and word(tokens, index + 1) == "VIEW":
            kind = "MATERIALIZED VIEW"
            index += 1
        index += 1
        if [word(tokens, index + j) for j in range(3)] == ["IF", "NOT", "EXISTS"]:
            index += 3
        parts, end = name_at(tokens, index, self.dialect)
        if kind in {"SCHEMA", "DATABASE"} and (kind == "SCHEMA" or self.dialect in {"mysql", "mariadb"}):
            if len(parts) == 1 and parts[0]["value"].upper() != "AUTHORIZATION":
                name = parts[0]["value"]
                if name in self.namespaces:
                    self.diagnostic("duplicate_identity", "Namespace already declared.", statement)
                else:
                    self.consume(256 + len(name.encode("utf-8")))
                    self.namespaces[name] = {"name": parts[0], "evidence": self.evidence(statement)}
                if end < len(tokens) and not symbol(tokens, end, ";"):
                    self.diagnostic("partial_extraction", "Namespace suffix was retained without interpretation.", statement)
                return
        if kind not in KINDS or self.dialect in {"mysql", "mariadb"} and kind in {"MATERIALIZED VIEW", "SEQUENCE"}:
            self.diagnostic("unsupported_construct", "CREATE construct is outside the supported subset.", statement)
            return
        if not parts or len(parts) > (3 if self.dialect == "postgresql" else 2):
            self.diagnostic("malformed_statement", "Missing or invalid object name.", statement)
            return
        kind = kind.lower()
        if self.dialect == "postgresql" and kind in {"index", "trigger"} and len(parts) != 1:
            self.diagnostic("malformed_statement", "PostgreSQL index and trigger names must be unqualified.", statement)
            return
        parameters, after = group(tokens, end)
        if kind in ROUTINES | {"table"} and after == end:
            self.diagnostic("unsupported_construct", "Parenthesized definitions are required.", statement)
            return
        view_query = None
        if kind in {"view", "materialized view"}:
            _, query_start = group(tokens, end)
            query_start = next((i + 1 for i in range(query_start, len(tokens)) if word(tokens, i) == "AS"), None)
            if query_start is None or not word(tokens, query_start):
                self.diagnostic("malformed_statement", "View definition has no supported query marker.", statement)
                return
            view_query = tokens[query_start:]
        routine = self.parameters(parameters, statement) if kind in ROUTINES else []
        if routine is None:
            return
        namespace = parts[-2]["value"] if len(parts) > 1 else self.path[0]
        catalog = parts[-3]["value"] if len(parts) > 2 else None
        attachment, target_end = self.attachment(tokens, end) if kind in {"index", "trigger"} else ([], end)
        if len(attachment) > 1 and (namespace is None or self.dialect == "postgresql"):
            namespace = attachment[-2]["value"]
        elif attachment and self.dialect == "postgresql" and len(self.path) > 1:
            namespace = None
            self.diagnostic("unknown_schema_context", "Attachment namespace depends on search-path resolution.", statement)
        signature = [p["identity_type"] for p in routine if p["mode"] != "OUT"] if self.dialect == "postgresql" else []
        if kind == "trigger" and attachment:
            signature = [p["value"] for p in attachment]
        identity = Identity(dialect=self.dialect, catalog=catalog, namespace=namespace, name=parts[-1]["value"],
                            kind=kind, signature=signature)
        key = object_id(identity)
        if key in self.objects:
            self.diagnostic("duplicate_identity", "Duplicate definition was not substituted.", statement)
            return
        if len(self.objects) >= self.limits.objects:
            raise LimitExceeded("Database object count limit reached.")
        self.consume((statement.end - statement.start) * 2 + 512)
        sql = self.source.excerpt(statement.start, statement.end)
        reference = self.evidence(statement)
        obj = Entry(key, identity, parts, Statement(statement.number, [], statement.start, statement.end), sql, reference)
        self.objects[key] = obj
        self.registry[catalog, namespace, identity["name"]].append(obj)
        self.unqualified[catalog, identity["name"]].append(obj)
        if self.dialect in {"mysql", "mariadb"}:
            spelling_key = (catalog, namespace.casefold() if namespace else None, identity["name"].casefold())
            variants = self.mysql_spellings[spelling_key]
            if variants and identity["name"] not in variants:
                self.diagnostic("unknown_mysql_case", "Case-distinct identifiers were kept separate; server case mode is unknown.", statement)
            variants.add(identity["name"])
        if kind == "table":
            self.table(obj, parameters, statement)
            if after < len(tokens) and not symbol(tokens, after, ";"):
                obj.attributes["table_options"] = self.excerpt(tokens[after:]).rstrip(";")
                if self.dialect == "postgresql":
                    self.diagnostic("partial_extraction", "Table suffix retained as SQL without interpretation.", statement)
        elif kind in ROUTINES:
            self.routine(obj, routine, tokens[after:], statement)
        elif kind in {"index", "trigger"}:
            if attachment:
                self.reference(obj, attachment, {"table", "view"}, "attached to", statement, tokens[end:target_end])
            else:
                self.diagnostic("partial_extraction", "Attachment target was not recognized.", statement)
            if kind == "index":
                obj.attributes["unique"] = unique
                opening = next((i for i in range(target_end, len(tokens)) if symbol(tokens, i, "(")), len(tokens))
                columns, _ = group(tokens, opening)
                obj.attributes["expressions"] = [self.excerpt(part) for part in comma_groups(columns)]
            else:
                clause = tokens[end:target_end]
                timings = {"BEFORE", "AFTER", "INSTEAD"}
                events = {"INSERT", "UPDATE", "DELETE", "TRUNCATE"}
                obj.attributes["timing"] = next((token.keyword for token in clause if token.keyword in timings), None)
                obj.attributes["events"] = [token.keyword for token in clause if token.keyword in events]
                obj.attributes["body_evidence"] = self.evidence(statement, tokens[target_end:])
                self.query_refs(obj, statement, tokens[target_end:])
        elif view_query is not None:
            if word(view_query, 0) not in {"SELECT", "WITH", "VALUES"}:
                self.diagnostic("unsupported_query_source", "View query form was retained without graph extraction.", statement)
            else:
                self.query_refs(obj, statement, view_query)

    def attachment(self, tokens, start):
        for i in range(start, len(tokens)):
            if word(tokens, i) == "ON":
                return name_at(tokens, i + 1, self.dialect)
        return [], start

    def parameters(self, tokens, statement):
        result = []
        for item in comma_groups(tokens):
            if not item:
                continue
            mode = word(item, 0)
            if mode in MODES:
                item = item[1:]
            else:
                mode = "IN"
            if not item:
                self.diagnostic("malformed_statement", "Routine parameter lacks a type.", statement)
                return None
            name = None
            if len(item) > 1 and (self.dialect in {"mysql", "mariadb"} or
                    word(item, 0) not in TYPES and item[1].kind in {"word", "quoted"}
                    and word(item, 1) != "DEFAULT"):
                name = identifier(item[0], self.dialect)
                item = item[1:]
            boundary = next((i for i, t in enumerate(item) if t.keyword == "DEFAULT" or t.text == "="), len(item))
            raw = self.excerpt(item[:boundary])
            if not raw:
                self.diagnostic("malformed_statement", "Routine parameter lacks a type.", statement)
                return None
            # Canonicalize common names and discard typmods, which do not define PG overloads.
            significant = []
            depth = 0
            for i, token in enumerate(item[:boundary]):
                if symbol(item, i, "("):
                    depth += 1
                elif symbol(item, i, ")"):
                    depth -= 1
                elif not depth:
                    significant.append(token.text.lower() if token.kind == "word" else token.text)
            identity_type = " ".join(significant).replace(" . ", ".").replace(" [ ]", "[]")
            identity_type = TYPE_ALIASES.get(identity_type, identity_type)
            if identity_type.endswith("[]"):
                identity_type = TYPE_ALIASES.get(identity_type[:-2], identity_type[:-2]) + "[]"
            result.append({"mode": mode, "name": name, "type": raw, "identity_type": identity_type})
        return result

    def routine(self, obj, parameters, remaining, statement):
        obj.attributes["parameters"] = parameters
        returns = next((i for i, token in enumerate(remaining) if token.keyword == "RETURNS"), None)
        if returns is not None:
            end = next((i for i in range(returns + 1, len(remaining))
                        if word(remaining, i) in {"AS", "LANGUAGE", "BEGIN", "DETERMINISTIC"}
                        or symbol(remaining, i, ";")), len(remaining))
            obj.attributes["returns"] = self.excerpt(remaining[returns + 1:end]) or None
        language = next((i for i, token in enumerate(remaining) if token.keyword == "LANGUAGE"), None)
        if language is not None and language + 1 < len(remaining):
            obj.attributes["language"] = remaining[language + 1].text
        body = next((t for t in remaining if t.kind == "body"), None)
        if body:
            tag_end = body.text.index("$", 1) + 1
            obj.attributes["body_evidence"] = self.evidence(statement, [body])
            if obj.attributes.get("language", "").lower() not in {"sql", "plpgsql"}:
                self.diagnostic("unsupported_routine_body", "Routine language is outside the supported subset.", statement)
                return
            for part in scan(body.text[tag_end:-tag_end], self.dialect, self.limits, self.deadline,
                             directives=False, offset=body.start + tag_end):
                if part.issue:
                    self.diagnostic("unsupported_routine_body", "Part of the routine body could not be framed.", statement)
                else:
                    self.query_refs(obj, statement, part.tokens)
                    self.routine_candidates(obj, statement, part.tokens)
        elif self.dialect in {"mysql", "mariadb"} and remaining:
            obj.attributes["body_evidence"] = self.evidence(statement, remaining)
            self.query_refs(obj, statement, remaining)
            self.routine_candidates(obj, statement, remaining)
        else:
            self.diagnostic("unsupported_routine_body", "Routine body form was retained only as source SQL.", statement)

    def routine_candidates(self, obj, statement, tokens):
        for i, token in enumerate(tokens):
            deadline_check(self.deadline)
            if token.keyword == "IF":
                end = next((j + 1 for j in range(i + 1, min(len(tokens), i + 64)) if word(tokens, j) == "THEN"), None)
            elif token.keyword == "RAISE" and word(tokens, i + 1) == "EXCEPTION":
                end = min(len(tokens), i + 3)
            else:
                continue
            if end is not None:
                self.consume(512)
                snippet = tokens[i:end]
                self.routine_rules.append({"object": obj.id, "type": "logic candidate",
                                           "evidence": self.excerpt(snippet)[:500],
                                           "source_evidence": self.evidence(statement, snippet)})

    def table(self, obj, items, statement):
        for item in comma_groups(items):
            deadline_check(self.deadline)
            if not item:
                continue
            if word(item, 0) in {"CONSTRAINT", "PRIMARY", "FOREIGN", "UNIQUE", "CHECK"}:
                self.constraint(obj, statement, item, None, self.path)
                continue
            if item[0].kind not in {"quoted", "word"} or word(item, 0) in {"LIKE", "KEY", "INDEX", "FULLTEXT", "SPATIAL"}:
                self.diagnostic("unsupported_construct", "Table member could not be extracted.", statement)
                continue
            col = identifier(item[0], self.dialect)
            boundary = 1
            depth = 0
            while boundary < len(item):
                if symbol(item, boundary, "("):
                    depth += 1
                elif symbol(item, boundary, ")"):
                    depth -= 1
                elif not depth and word(item, boundary) in COLUMN_MARKERS:
                    break
                boundary += 1
            definition = self.excerpt(item[1:])
            if boundary == 1:
                self.diagnostic("malformed_statement", "Table column lacks a type.", statement)
                continue
            column = {"name": col, "type": self.excerpt(item[1:boundary]), "definition": definition,
                      "nullable": None, "default": None, "generated": None, "auto_increment": False,
                      "evidence": self.evidence(statement, item)}
            self.consume(len(definition.encode("utf-8")) + 280)
            obj.columns.append(column)
            i = boundary
            while i < len(item):
                deadline_check(self.deadline)
                keyword = word(item, i)
                if keyword in {"PRIMARY", "REFERENCES", "UNIQUE", "CHECK", "CONSTRAINT"}:
                    i += max(1, self.constraint(obj, statement, item[i:], col, self.path))
                elif keyword == "NOT" and word(item, i + 1) == "NULL":
                    column["nullable"] = False
                    self.add_constraint(obj, "not_null", None, [col], statement, item[i:i + 2])
                    i += 2
                elif keyword == "NULL":
                    column["nullable"] = True
                    i += 1
                elif keyword == "DEFAULT":
                    end = i + 1
                    depth = 0
                    while end < len(item):
                        if symbol(item, end, "("):
                            depth += 1
                        elif symbol(item, end, ")"):
                            depth -= 1
                        elif end > i + 1 and not depth and word(item, end) in COLUMN_MARKERS:
                            break
                        end += 1
                    column["default"] = self.excerpt(item[i + 1:end])
                    self.add_constraint(obj, "default", None, [col], statement, item[i:end],
                                        expression=column["default"])
                    self.query_refs(obj, statement, item[i + 1:end])
                    i = end
                elif keyword == "AUTO_INCREMENT":
                    column["auto_increment"] = True
                    i += 1
                elif keyword == "GENERATED":
                    j = i + 1
                    while j < len(item) and word(item, j) not in {"AS", "IDENTITY"} and j - i <= 5:
                        j += 1
                    if word(item, j) == "AS":
                        j += 1
                    expression, end = group(item, j)
                    if end > j:
                        if word(item, end) in {"STORED", "VIRTUAL"}:
                            end += 1
                        column["generated"] = {"kind": "expression", "expression": self.excerpt(expression)}
                        i = end
                    elif word(item, j) == "IDENTITY":
                        _, end = group(item, j + 1)
                        column["generated"] = {"kind": "identity", "expression": None}
                        i = end
                    else:
                        self.diagnostic("unsupported_construct", "Generated column clause was not extracted.", statement)
                        break
                else:
                    self.diagnostic("unsupported_construct", "Column suffix was retained without interpretation.", statement)
                    break

    def column_names(self, tokens):
        result = []
        for part in comma_groups(tokens):
            name, end = name_at(part, 0, self.dialect)
            if len(name) != 1 or end != len(part):
                return []
            result.append(name[0])
        return result

    def add_constraint(self, obj, kind, name, columns, statement, tokens, **extra):
        self.consume(352 + sum(len(part["display"].encode("utf-8")) for part in columns) +
                     len(self.excerpt(tokens).encode("utf-8")))
        data = {"kind": kind, "name": name, "columns": columns,
                "evidence": self.evidence(statement, tokens), **extra}
        obj.constraints.append(data)
        span = data["evidence"]["span"]
        obj.constraint_excerpts.append(self.source.excerpt(span["start_offset"], min(span["end_offset"], span["start_offset"] + 500)))
        return data

    def constraint(self, obj, statement, tokens, column, context):
        start = 0
        name = None
        if word(tokens, 0) == "CONSTRAINT":
            names, start = name_at(tokens, 1, self.dialect)
            if len(names) != 1:
                self.diagnostic("malformed_statement", "Constraint name could not be read.", statement)
                return len(tokens)
            name = names[0]
        kind = word(tokens, start)
        end = start + 1
        columns = [column] if column else []
        if kind in {"PRIMARY", "FOREIGN", "UNIQUE"}:
            if word(tokens, end) == "KEY":
                end += 1
            members, end = group(tokens, end)
            if members:
                columns = self.column_names(members)
        if kind in {"PRIMARY", "UNIQUE"} and columns:
            self.add_constraint(obj, "primary_key" if kind == "PRIMARY" else "unique",
                                name, columns, statement, tokens[:end])
            return end
        if kind == "CHECK":
            expression, end = group(tokens, end)
            if expression:
                self.add_constraint(obj, "check", name, columns, statement, tokens[:end],
                                    expression=self.excerpt(expression))
                return end
        if kind == "REFERENCES":
            end = start
        if word(tokens, end) == "REFERENCES" and columns:
            target, boundary = name_at(tokens, end + 1, self.dialect)
            if target:
                members, boundary = group(tokens, boundary)
                actions = {"on_delete": None, "on_update": None}
                while word(tokens, boundary) == "ON" and word(tokens, boundary + 1) in {"DELETE", "UPDATE"}:
                    action = word(tokens, boundary + 2)
                    stop = boundary + 3
                    if action in {"NO", "SET"} and word(tokens, stop) in {"ACTION", "NULL", "DEFAULT"}:
                        action += " " + word(tokens, stop)
                        stop += 1
                    if action not in {"NO ACTION", "SET NULL", "SET DEFAULT", "CASCADE", "RESTRICT"}:
                        break
                    actions["on_" + word(tokens, boundary + 1).lower()] = action
                    boundary = stop
                data = self.add_constraint(obj, "foreign_key", name, columns, statement, tokens[:boundary],
                                           referenced_name=target, referenced_columns=self.column_names(members),
                                           referenced_object=None, resolution="unresolved", **actions)
                self.reference(obj, target, {"table"}, "foreign key", statement, tokens[end:boundary],
                               context=context, constraint=data)
                return boundary
        self.diagnostic("unsupported_construct", "Constraint could not be extracted.", statement)
        return len(tokens)

    def query_refs(self, obj, statement, tokens):
        # A one-part CTE name is local to the query; do not bind it to a project table.
        has_cte = any(t.keyword == "WITH" for t in tokens)
        if has_cte:
            # CTE visibility and nested shadowing need a query grammar.
            self.diagnostic("unsupported_cte", "References in CTE statements are left unresolved.", statement)
            return
        query_levels = [False]
        for i in range(len(tokens)):
            deadline_check(self.deadline)
            keyword = word(tokens, i)
            previous = word(tokens, i - 1) if i else ""
            if symbol(tokens, i, "("):
                query_levels.append(False)
            elif symbol(tokens, i, ")") and len(query_levels) > 1:
                query_levels.pop()
            elif symbol(tokens, i, ";"):
                query_levels[-1] = False
            elif keyword in {"SELECT", "PERFORM"}:
                query_levels[-1] = True
            kinds = RELATIONS
            if keyword in {"FROM", "JOIN"} and (query_levels[-1] or previous == "DELETE"):
                relation = "write" if previous == "DELETE" else "read"
            elif keyword == "UPDATE" and (i == 0 or previous in {"BEGIN", "THEN", "ELSE"}
                                          or symbol(tokens, i - 1, ";")):
                relation = "write"
            elif keyword == "INTO" and previous == "INSERT":
                relation = "write"
            elif keyword == "CALL" or keyword in {"FUNCTION", "PROCEDURE"} and previous == "EXECUTE":
                relation, kinds = "call", ROUTINES
            elif keyword == "EXECUTE" and word(tokens, i + 1) not in {"FUNCTION", "PROCEDURE"}:
                self.diagnostic("unsupported_dynamic_sql", "Dynamic SQL was not resolved.", statement)
                continue
            elif keyword == "NEXTVAL" and symbol(tokens, i + 1, "(") and i + 2 < len(tokens):
                literal = tokens[i + 2]
                if literal.kind == "literal" and literal.text.startswith("'"):
                    raw = literal.text[1:-1]
                    if all(part.isidentifier() for part in raw.split(".")):
                        parts = [identifier(Token(p, 0, 0, "word"), self.dialect) for p in raw.split(".")]
                        self.reference(obj, parts, {"sequence"}, "sequence usage", statement, [literal])
                continue
            else:
                continue
            start = i + 1
            if relation == "read" and word(tokens, start) == "ONLY":
                start += 1
            parts, end = name_at(tokens, start, self.dialect)
            if parts:
                if relation == "read" and symbol(tokens, end, "("):
                    self.diagnostic("unsupported_query_source", "Table-valued callable was not resolved.", statement)
                    continue
                if relation == "read" and symbol(tokens, end, ","):
                    self.diagnostic("partial_extraction", "Comma-joined sources after the first were not resolved.", statement)
                self.reference(obj, parts, kinds, relation, statement, tokens[i:end])

    def reference(self, owner, parts, kinds, relation, statement, tokens, *, context=None, constraint=None):
        evidence = self.evidence(statement, tokens)
        evidence["excerpt"] = self.excerpt(tokens)[:500]
        self.consume(384 + len(evidence["excerpt"].encode("utf-8")))
        if len(self.references) >= self.limits.objects * 10:
            raise LimitExceeded("Canonical reference count limit reached.")
        self.references.append(Reference(owner, parts, kinds, relation, evidence,
                                         self.path if context is None else context, constraint))

    def lookup(self, parts, kinds, context):
        values = [part["value"] for part in parts]
        if not values or len(values) > 3:
            return []
        catalog = values[-3] if len(values) > 2 else None
        name = values[-1]
        namespaces = (values[-2],) if len(values) > 1 else context
        for namespace in namespaces:
            found = [obj for obj in self.registry[catalog, namespace, name] if obj.identity["kind"] in kinds]
            if found:
                return found
        if len(values) == 1 and context == (None,):
            possibilities = [obj for obj in self.unqualified[catalog, name] if obj.identity["kind"] in kinds]
            if len(possibilities) > 1:
                return possibilities
        return []

    def results(self):
        edges, edge_index, references, rules, objects = [], {}, [], [], []
        for ref in self.references:
            deadline_check(self.deadline)
            candidates = self.lookup(ref.parts, ref.kinds, ref.context)
            target = candidates[0].id if len(candidates) == 1 else None
            status = "resolved" if target else "ambiguous" if candidates else "unresolved"
            if ref.constraint is not None:
                ref.constraint["resolution"] = status
                ref.constraint["referenced_object"] = target
            if target:
                key = (ref.owner.id, target, ref.relation)
                if key in edge_index:
                    edge_index[key]["source_evidence"].append(ref.evidence)
                else:
                    edge = {"source": ref.owner.id, "target": target, "type": ref.relation,
                            "evidence": ref.evidence["excerpt"], "resolution": status,
                            "source_evidence": [ref.evidence]}
                    edge_index[key] = edge
                    edges.append(edge)
            else:
                self.diagnostic(status + "_reference", "Reference was not uniquely resolved.",
                                ref.owner.statement, span=ref.evidence["span"])
            references.append({"source": ref.owner.id, "target": target, "type": ref.relation,
                               "name": ref.parts, "resolution": status, "evidence": ref.evidence})
        for obj in self.objects.values():
            deadline_check(self.deadline)
            display = ".".join(part["display"] for part in obj.identifiers)
            if len(obj.identifiers) == 1 and obj.identity["namespace"] is not None:
                display = obj.identity["namespace"] + "." + display
            if obj.identity["kind"] in ROUTINES:
                display += "(" + ", ".join(obj.identity["signature"]) + ")"
            objects.append({"id": obj.id, "name": display, "kind": obj.identity["kind"],
                            "sql": obj.sql,
                            "columns": [{"name": column["name"]["display"], "definition": column["definition"]}
                                        for column in obj.columns],
                            "identity": obj.identity, "identifiers": obj.identifiers, "display_name": display,
                            "column_metadata": obj.columns, "constraints": obj.constraints,
                            "attributes": obj.attributes, "evidence": obj.evidence})
            for constraint, excerpt in zip(obj.constraints, obj.constraint_excerpts, strict=True):
                rules.append({"object": obj.id, "type": "constraint", "evidence": excerpt,
                              "source_evidence": constraint["evidence"]})
        result = {"objects": objects, "edges": edges, "rules": rules + self.routine_rules,
                  "warnings": [item["message"] for item in self.diagnostics[:100]],
                  "metadata_schema_version": 1, "dialect": self.dialect, "partial_analysis": bool(self.diagnostics),
                  "source_document": {"id": self.document_id, "offset_unit": "decoded_character"},
                  "namespaces": list(self.namespaces.values()), "diagnostics": self.diagnostics,
                  "references": references,
                  "mysql_identifier_case_mode": "unknown" if self.dialect in {"mysql", "mariadb"} else None}
        # Measure records separately to avoid allocating the complete serialized project.
        # Default JSON encoding is ASCII, so len() measures the encoded byte count.
        total = 2
        for name, value in result.items():
            total += len(json.dumps(name)) + 4
            records = value if isinstance(value, list) else (value,)
            for record in records:
                deadline_check(self.deadline)
                total += len(json.dumps(record)) + 2
                if total > self.limits.metadata_bytes:
                    raise LimitExceeded("Canonical metadata exceeds the serialized byte limit.")
        return result


def parse_canonical(text: str | Source, dialect: Dialect, limits: Limits, deadline: float | None = None):
    return CanonicalParser(text, dialect, limits, deadline).read()
