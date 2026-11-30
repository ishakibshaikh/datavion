"""Read a single MySQL namespace through bounded, loopback-only catalog queries."""

import json
import time

from .canonical_models import CatalogEvidence, Identifier, Identity, object_id
from .config import Configuration
from .errors import ImportRejected, LimitExceeded
from .import_jobs import checkpoint
from .models import AnalysisResult, Connection, DatabaseObject, Edge, RuleCandidate
from .scanner import deadline_check
from .security import LOCAL_HOSTS, postgres_target

TABLES = """
SELECT TABLE_NAME,TABLE_TYPE FROM information_schema.TABLES
WHERE BINARY TABLE_SCHEMA=BINARY %s AND TABLE_TYPE IN ('BASE TABLE','VIEW') ORDER BY TABLE_NAME
"""
COLUMNS = """
SELECT TABLE_NAME,COLUMN_NAME,COLUMN_TYPE,IS_NULLABLE,COLUMN_DEFAULT,EXTRA,GENERATION_EXPRESSION
FROM information_schema.COLUMNS WHERE BINARY TABLE_SCHEMA=BINARY %s ORDER BY TABLE_NAME,ORDINAL_POSITION
"""
KEYS = """
SELECT c.TABLE_NAME,c.CONSTRAINT_NAME,c.CONSTRAINT_TYPE,k.COLUMN_NAME,k.REFERENCED_TABLE_SCHEMA,
       k.REFERENCED_TABLE_NAME,k.REFERENCED_COLUMN_NAME,r.UPDATE_RULE,r.DELETE_RULE,ch.CHECK_CLAUSE
FROM information_schema.TABLE_CONSTRAINTS c
LEFT JOIN information_schema.KEY_COLUMN_USAGE k ON BINARY k.CONSTRAINT_SCHEMA=BINARY c.CONSTRAINT_SCHEMA
    AND BINARY k.TABLE_NAME=BINARY c.TABLE_NAME AND BINARY k.CONSTRAINT_NAME=BINARY c.CONSTRAINT_NAME
LEFT JOIN information_schema.REFERENTIAL_CONSTRAINTS r ON c.CONSTRAINT_TYPE='FOREIGN KEY'
    AND BINARY r.CONSTRAINT_SCHEMA=BINARY c.CONSTRAINT_SCHEMA
    AND BINARY r.TABLE_NAME=BINARY c.TABLE_NAME AND BINARY r.CONSTRAINT_NAME=BINARY c.CONSTRAINT_NAME
LEFT JOIN information_schema.CHECK_CONSTRAINTS ch ON c.CONSTRAINT_TYPE='CHECK'
    AND BINARY ch.CONSTRAINT_SCHEMA=BINARY c.CONSTRAINT_SCHEMA AND BINARY ch.CONSTRAINT_NAME=BINARY c.CONSTRAINT_NAME
WHERE BINARY c.TABLE_SCHEMA=BINARY %s ORDER BY c.TABLE_NAME,c.CONSTRAINT_NAME,k.ORDINAL_POSITION
"""
INDEXES = """
SELECT TABLE_NAME,INDEX_NAME,COLUMN_NAME,NON_UNIQUE FROM information_schema.STATISTICS
WHERE BINARY TABLE_SCHEMA=BINARY %s ORDER BY TABLE_NAME,INDEX_NAME,SEQ_IN_INDEX
"""
VIEWS = """
SELECT TABLE_NAME,VIEW_DEFINITION FROM information_schema.VIEWS WHERE BINARY TABLE_SCHEMA=BINARY %s
"""
ROUTINES = """
SELECT ROUTINE_NAME,ROUTINE_TYPE,ROUTINE_DEFINITION FROM information_schema.ROUTINES
WHERE BINARY ROUTINE_SCHEMA=BINARY %s ORDER BY ROUTINE_NAME,ROUTINE_TYPE
"""
PARAMETERS = """
SELECT SPECIFIC_NAME,ROUTINE_TYPE,ORDINAL_POSITION,PARAMETER_MODE,PARAMETER_NAME,DTD_IDENTIFIER
FROM information_schema.PARAMETERS WHERE BINARY SPECIFIC_SCHEMA=BINARY %s
ORDER BY SPECIFIC_NAME,ROUTINE_TYPE,ORDINAL_POSITION
"""
TRIGGERS = """
SELECT TRIGGER_NAME,EVENT_OBJECT_TABLE,ACTION_STATEMENT,ACTION_TIMING,EVENT_MANIPULATION
FROM information_schema.TRIGGERS
WHERE BINARY TRIGGER_SCHEMA=BINARY %s ORDER BY TRIGGER_NAME
"""
KEY_KINDS = {"PRIMARY KEY": "primary_key", "FOREIGN KEY": "foreign_key", "UNIQUE": "unique", "CHECK": "check"}


def identifier(value: str) -> Identifier:
    return {"display": "`" + value.replace("`", "``") + "`", "value": value, "quoted": True}


def map_mysql_catalog(request, rows, limits, deadline) -> AnalysisResult:
    [(version, case_mode)] = list(rows("SELECT VERSION(), @@lower_case_table_names"))
    if "mariadb" in version.lower() or not version.startswith("8.4.") or case_mode not in (0, 1, 2):
        raise ImportRejected("This connector requires MySQL 8.4 and a known identifier case mode.")
    predicate = "BINARY SCHEMA_NAME=BINARY %s" if case_mode == 0 else "LOWER(SCHEMA_NAME)=LOWER(%s)"
    databases = list(rows("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE " + predicate, request.database))
    if len(databases) != 1:
        raise ImportRejected("The selected MySQL namespace is unavailable to this account.")
    namespace = databases[0][0]
    objects: list[DatabaseObject] = []
    edges: list[Edge] = []
    rules: list[RuleCandidate] = []
    warnings = ["Catalog visibility depends on account privileges. Routine bodies, trigger visibility, view dependencies, "
                "and index expressions may be incomplete."]

    def evidence(key, catalog, attribute) -> CatalogEvidence:
        return {"level": "catalog", "engine": "mysql", "database": namespace, "namespace": namespace,
                "catalog": "information_schema." + catalog, "attribute": attribute, "object": key}

    def create(name, kind, catalog, definition="", signature=None):
        deadline_check(deadline)
        if len(objects) >= limits.objects:
            raise LimitExceeded("MySQL catalog object limit reached.")
        identity: Identity = {"dialect": "mysql", "catalog": namespace, "namespace": namespace,
                              "name": name, "kind": kind, "signature": signature or []}
        key = object_id(identity)
        identifiers = [identifier(namespace), identifier(name)]
        display = ".".join(part["display"] for part in identifiers)
        obj = {"id": key, "name": display, "display_name": display, "kind": kind, "identity": identity,
               "identifiers": identifiers, "sql": definition or "", "columns": [], "column_metadata": [],
               "constraints": [], "attributes": {}, "evidence": evidence(key, catalog, "object")}
        objects.append(obj)
        return obj

    def edge(source, target, kind, catalog, attribute):
        if len(edges) >= limits.catalog_rows:
            raise LimitExceeded("MySQL catalog dependency limit reached.")
        item = {"source": source["id"], "target": target["id"], "type": kind, "evidence": catalog + "." + attribute,
                "source_evidence": [evidence(source["id"], catalog, attribute)]}
        edges.append(item)
        return item

    tables = {}
    for name, kind in rows(TABLES, namespace):
        tables[name] = create(name, "view" if kind == "VIEW" else "table", "TABLES")
    for table, name, data_type, nullable, default, extra, generated in rows(COLUMNS, namespace):
        obj = tables.get(table)
        if obj is None:
            continue
        obj["columns"].append({"name": name, "definition": data_type})
        obj["column_metadata"].append({
            "name": identifier(name), "type": data_type, "definition": data_type, "nullable": nullable == "YES",
            "default": default, "generated": {"expression": generated, "mode": extra} if generated else None,
            "auto_increment": "auto_increment" in extra, "evidence": evidence(obj["id"], "COLUMNS", name),
        })
    for name, definition in rows(VIEWS, namespace):
        if name in tables:
            tables[name]["sql"] = definition or ""
    constraints = {}
    for table, name, kind, column, target_ns, target_table, target_col, update, delete, check in rows(KEYS, namespace):
        obj = tables.get(table)
        if obj is None:
            continue
        item = constraints.get((table, name))
        if item is None:
            fact = evidence(obj["id"], "TABLE_CONSTRAINTS", name)
            item = {"kind": KEY_KINDS[kind], "name": identifier(name), "columns": [], "evidence": fact}
            if kind == "CHECK":
                item["expression"] = check
            if kind == "FOREIGN KEY":
                item.update({"referenced_name": [identifier(target_ns), identifier(target_table)],
                             "referenced_columns": [], "on_update": update, "on_delete": delete})
            obj["constraints"].append(item)
            constraints[(table, name)] = item
            rules.append({"object": obj["id"], "type": "constraint", "evidence": check or name, "source_evidence": fact})
        if column:
            item["columns"].append(identifier(column))
        if target_col:
            item["referenced_columns"].append(identifier(target_col))
    lookup = {name if case_mode == 0 else name.lower(): obj for name, obj in tables.items()}
    foreign_edges = {}
    unresolved = 0
    for (table, name), item in constraints.items():
        deadline_check(deadline)
        if item["kind"] != "foreign_key":
            continue
        target_ns, target_table = (part["value"] for part in item["referenced_name"])
        same_scope = target_ns == namespace if case_mode == 0 else target_ns.lower() == namespace.lower()
        target = lookup.get(target_table if case_mode == 0 else target_table.lower()) if same_scope else None
        item["resolution"] = "resolved" if target else "unresolved"
        item["referenced_object"] = target["id"] if target else None
        if not target:
            unresolved += 1
            continue
        source = tables[table]
        pair = (source["id"], target["id"])
        if pair in foreign_edges:
            foreign_edges[pair]["source_evidence"].append(item["evidence"])
        else:
            foreign_edges[pair] = edge(source, target, "foreign_key", "TABLE_CONSTRAINTS", name)
    if unresolved:
        warnings.append(f"{unresolved} foreign key reference(s) could not be resolved within this catalog scope.")
    indexes = {}
    for table, name, column, non_unique in rows(INDEXES, namespace):
        if table not in tables:
            continue
        obj = indexes.get((table, name))
        if obj is None:
            obj = create(name, "index", "STATISTICS", signature=[table])
            obj["display_name"] = tables[table]["display_name"] + "." + identifier(name)["display"]
            obj["name"] = obj["display_name"]
            obj["attributes"]["unique"] = not non_unique
            obj["attributes"]["columns"] = []
            indexes[(table, name)] = obj
            edge(obj, tables[table], "index_on", "STATISTICS", "TABLE_NAME")
        obj["attributes"]["columns"].append(column)
    signatures = {}
    returns = {}
    for name, kind, ordinal, mode, parameter, type_name in rows(PARAMETERS, namespace):
        key = (name, kind)
        fact = evidence(None, "PARAMETERS", str(ordinal))
        if ordinal == 0 and kind == "FUNCTION":
            returns[key] = {"type": type_name, "evidence": fact}
        else:
            signatures.setdefault(key, []).append({"position": ordinal, "mode": mode, "name": parameter,
                                                   "type": type_name, "evidence": fact})
    missing = 0
    for name, kind, definition in rows(ROUTINES, namespace):
        obj = create(name, kind.lower(), "ROUTINES", definition)
        key = (name, kind)
        parameters = signatures.get(key, [])
        for parameter in parameters:
            parameter["evidence"]["object"] = obj["id"]
        returned = returns.get(key)
        if returned:
            returned["evidence"]["object"] = obj["id"]
        obj["attributes"].update({"parameters": parameters, "return_type": returned,
                                  "definition_available": definition is not None})
        # MySQL overloads are not supported, so parameters describe the signature
        # without making the identity depend on catalog visibility.
        if definition is None:
            missing += 1
    if missing:
        warnings.append(f"{missing} visible routine definition(s) were unavailable to this account.")
    for name, table, definition, timing, event in rows(TRIGGERS, namespace):
        trigger = create(name, "trigger", "TRIGGERS", definition)
        trigger["attributes"].update({"timing": timing, "event": event})
        if table in tables:
            edge(trigger, tables[table], "trigger_on", "TRIGGERS", "EVENT_OBJECT_TABLE")
    result: AnalysisResult = {"objects": objects, "rules": rules, "edges": edges, "warnings": warnings,
                              "metadata_schema_version": 1, "dialect": "mysql", "partial_analysis": True,
                              "mysql_identifier_case_mode": str(case_mode), "server_version": version,
                              "catalog_evidence": evidence(None, "SCHEMATA", "SCHEMA_NAME"),
                              "diagnostics": [{"code": "partial_catalog_coverage", "severity": "warning",
                                               "dialect": "mysql", "message": warning, "incomplete": True}
                                              for warning in warnings]}
    size = 0
    for chunk in json.JSONEncoder().iterencode(result):
        deadline_check(deadline)
        size += len(chunk)
        if size > limits.metadata_bytes:
            raise LimitExceeded("Canonical catalog metadata exceeds the serialized byte limit.")
    return result


def read_mysql_catalog(request: Connection, config: Configuration) -> tuple[AnalysisResult, float]:
    import pymysql

    if request.host.lower() not in LOCAL_HOSTS:
        raise ImportRejected("MySQL is available only on approved loopback destinations.")
    address, _ = postgres_target(request.host, {})
    limits = config.limits
    deadline = time.monotonic() + limits.parse_seconds
    deadline_check(deadline)
    port = request.port if "port" in request.model_fields_set else 3306
    timeout = min(limits.connect_seconds, limits.parse_seconds)
    connection = pymysql.connect(
        host=address, port=port, user=request.user, password=request.password.get_secret_value(),
        connect_timeout=timeout, read_timeout=timeout, write_timeout=timeout, local_infile=False,
        ssl_disabled=True, autocommit=True, charset="utf8mb4",
    )
    count = size = 0
    active_cursor = None
    try:
        deadline_check(deadline)
        with connection.cursor() as settings:
            settings.execute("SET SESSION TRANSACTION READ ONLY")
            settings.execute("SET SESSION MAX_EXECUTION_TIME = %s", (limits.connect_statement_ms,))

        def rows(query, *params):
            nonlocal count, size, active_cursor
            deadline_check(deadline)
            cursor = connection.cursor(pymysql.cursors.SSCursor)
            active_cursor = cursor
            cursor.execute(query + " LIMIT %s", (*params, limits.catalog_rows - count + 1))
            while True:
                deadline_check(deadline)
                row = cursor.fetchone()
                if row is None:
                    cursor.close()
                    active_cursor = None
                    return
                count += 1
                if count > limits.catalog_rows:
                    raise LimitExceeded("MySQL catalog row limit reached.")
                size += sum(len(value.encode("utf-8")) for value in row if isinstance(value, str))
                if size > limits.metadata_bytes:
                    raise LimitExceeded("MySQL catalog metadata byte limit reached.")
                checkpoint(catalog_rows=1)
                yield row

        return map_mysql_catalog(request, rows, limits, deadline), deadline
    finally:
        try:
            if connection.open:
                connection.close()
        finally:
            if active_cursor is not None:
                # PyMySQL 1.2.4 has no public abort-result API. Prevent both
                # the cursor and result destructors from draining a dead socket.
                pending = connection._result
                if pending is not None and pending.unbuffered_active:
                    pending.unbuffered_active = False
                    pending.connection = None
                active_cursor.connection = None
                active_cursor.close()
