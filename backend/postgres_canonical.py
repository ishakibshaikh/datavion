"""Map PostgreSQL system catalog rows to the versioned analysis contract."""

import json
from collections.abc import Callable, Iterable
from typing import Any

from .canonical_models import CatalogEvidence, Identifier, Identity, object_id
from .config import Limits
from .errors import LimitExceeded
from .models import AnalysisResult, Connection, DatabaseObject, Edge, RuleCandidate
from .scanner import deadline_check

Rows = Callable[..., Iterable[tuple[Any, ...]]]
KINDS = {"r": "table", "p": "table", "v": "view", "m": "materialized_view", "S": "sequence", "i": "index", "I": "index"}
CONSTRAINTS = {"p": "primary_key", "f": "foreign_key", "u": "unique", "c": "check"}
ACTIONS = {"a": "NO ACTION", "r": "RESTRICT", "c": "CASCADE", "n": "SET NULL", "d": "SET DEFAULT"}

RELATIONS = """
SELECT c.oid, c.relname, c.relkind,
       CASE WHEN c.relkind IN ('v','m') THEN pg_catalog.pg_get_viewdef(c.oid,false)
            WHEN c.relkind IN ('i','I') THEN pg_catalog.pg_get_indexdef(c.oid) END
FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname=%s AND c.relkind IN ('r','p','v','m','S','i','I') ORDER BY c.relname
"""
COLUMNS = """
SELECT c.oid, a.attname, pg_catalog.format_type(a.atttypid,a.atttypmod), a.attnotnull,
       pg_catalog.pg_get_expr(d.adbin,d.adrelid), a.attidentity, a.attgenerated
FROM pg_catalog.pg_attribute a JOIN pg_catalog.pg_class c ON c.oid=a.attrelid
JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
LEFT JOIN pg_catalog.pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
WHERE n.nspname=%s AND c.relkind IN ('r','p','v','m') AND a.attnum>0 AND NOT a.attisdropped
ORDER BY c.oid,a.attnum
"""
KEYS = """
SELECT co.conrelid, co.conname, co.contype, co.confrelid,
       tn.nspname, tc.relname, co.confupdtype, co.confdeltype,
       ARRAY(SELECT a.attname::text FROM unnest(co.conkey) WITH ORDINALITY k(num,ord)
             JOIN pg_catalog.pg_attribute a ON a.attrelid=co.conrelid AND a.attnum=k.num ORDER BY k.ord),
       ARRAY(SELECT a.attname::text FROM unnest(co.confkey) WITH ORDINALITY k(num,ord)
             JOIN pg_catalog.pg_attribute a ON a.attrelid=co.confrelid AND a.attnum=k.num ORDER BY k.ord),
       pg_catalog.pg_get_constraintdef(co.oid,false)
FROM pg_catalog.pg_constraint co JOIN pg_catalog.pg_class c ON c.oid=co.conrelid
JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
LEFT JOIN pg_catalog.pg_class tc ON tc.oid=co.confrelid
LEFT JOIN pg_catalog.pg_namespace tn ON tn.oid=tc.relnamespace
WHERE n.nspname=%s AND co.contype IN ('p','f','u','c') ORDER BY co.conrelid,co.conname
"""
ROUTINES = """
SELECT p.oid,p.proname,p.prokind,pg_catalog.pg_get_functiondef(p.oid),
       ARRAY(SELECT pg_catalog.format_type(arg.oid,NULL)
             FROM unnest(p.proargtypes::oid[]) WITH ORDINALITY arg(oid,ord) ORDER BY arg.ord)
FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
WHERE n.nspname=%s AND p.prokind IN ('f','p') ORDER BY p.proname,p.oid
"""
TRIGGERS = """
SELECT t.oid,t.tgname,t.tgrelid,t.tgfoid,pg_catalog.pg_get_triggerdef(t.oid,false)
FROM pg_catalog.pg_trigger t JOIN pg_catalog.pg_class c ON c.oid=t.tgrelid
JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname=%s AND NOT t.tgisinternal ORDER BY c.relname,t.tgname
"""
RELATION_EDGES = """
SELECT i.indexrelid,i.indrelid,'index_on'
FROM pg_catalog.pg_index i JOIN pg_catalog.pg_class c ON c.oid=i.indexrelid
JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=%s
UNION
SELECT r.ev_class,d.refobjid,'view_reads'
FROM pg_catalog.pg_rewrite r JOIN pg_catalog.pg_class c ON c.oid=r.ev_class
JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
JOIN pg_catalog.pg_depend d ON d.classid='pg_catalog.pg_rewrite'::regclass AND d.objid=r.oid
WHERE n.nspname=%s AND c.relkind IN ('v','m') AND r.rulename='_RETURN'
  AND d.refclassid='pg_catalog.pg_class'::regclass AND d.refobjid<>r.ev_class
ORDER BY 1,2,3
"""


def identifier(value: str) -> Identifier:
    return {"display": '"' + value.replace('"', '""') + '"', "value": value, "quoted": True}


def map_catalog(request: Connection, rows: Rows, limits: Limits, deadline: float | None) -> AnalysisResult:
    objects: dict[int, DatabaseObject] = {}
    edges: list[Edge] = []
    extra: list[DatabaseObject] = []
    rules: list[RuleCandidate] = []
    warnings = ["Live catalog coverage is partial. Routine body dependencies, inheritance and partition relationships are not resolved."]

    def evidence(object_key: str | None, catalog: str, attribute: str) -> CatalogEvidence:
        return {"level": "catalog", "engine": "postgresql", "database": request.database,
                "namespace": request.schema_name, "catalog": catalog, "attribute": attribute, "object": object_key}

    for oid, name, relation, definition in rows(RELATIONS, request.schema_name):
        deadline_check(deadline)
        if len(objects) >= limits.objects:
            raise LimitExceeded("PostgreSQL catalog object limit reached.")
        identity: Identity = {"dialect": "postgresql", "catalog": request.database, "namespace": request.schema_name,
                              "kind": KINDS[relation], "name": name, "signature": []}
        key = object_id(identity)
        identifiers = [identifier(request.schema_name), identifier(name)]
        display = ".".join(part["display"] for part in identifiers)
        objects[oid] = {"id": key, "name": display, "display_name": display, "kind": identity["kind"],
                        "identity": identity, "identifiers": identifiers, "sql": definition or "", "columns": [],
                        "column_metadata": [], "constraints": [], "attributes": {"partitioned": relation == "p"},
                        "evidence": evidence(key, "pg_class", "relkind")}
    for oid, name, data_type, required, expression, identity_mode, generated in rows(COLUMNS, request.schema_name):
        deadline_check(deadline)
        obj = objects.get(oid)
        if obj is None:
            continue
        obj["columns"].append({"name": name, "definition": data_type})
        obj["column_metadata"].append({
            "name": identifier(name), "type": data_type, "definition": data_type, "nullable": not required,
            "default": expression if not generated and not identity_mode else None,
            "generated": {"mode": generated or identity_mode, "expression": expression} if generated or identity_mode else None,
            "auto_increment": bool(identity_mode), "evidence": evidence(obj["id"], "pg_attribute", name),
        })
    edge_by_pair = {}
    unresolved = 0
    for oid, name, kind, target_oid, namespace, target_name, update, delete, cols, target_cols, definition in rows(
        KEYS, request.schema_name,
    ):
        deadline_check(deadline)
        obj = objects.get(oid)
        if obj is None:
            continue
        source = obj["id"]
        fact = evidence(source, "pg_constraint", name)
        constraint = {"kind": CONSTRAINTS[kind], "name": identifier(name), "columns": [identifier(c) for c in cols],
                      "evidence": fact}
        if kind == "c":
            constraint["expression"] = definition
        if kind == "f":
            target = objects.get(target_oid)
            constraint.update({
                "referenced_name": [identifier(namespace), identifier(target_name)] if namespace and target_name else [],
                "referenced_columns": [identifier(c) for c in target_cols],
                "referenced_object": target["id"] if target else None,
                "resolution": "resolved" if target else "unresolved",
                "on_update": ACTIONS.get(update), "on_delete": ACTIONS.get(delete),
            })
            if target:
                pair = (source, target["id"])
                if pair not in edge_by_pair:
                    edge = {"source": source, "target": target["id"], "type": "foreign_key", "evidence": definition,
                            "source_evidence": []}
                    edge_by_pair[pair] = edge
                    edges.append(edge)
                edge_by_pair[pair]["source_evidence"].append(fact)
            else:
                unresolved += 1
        obj["constraints"].append(constraint)
        rules.append({"object": source, "type": "constraint", "evidence": definition, "source_evidence": fact})
    def additional(name, kind, signature, definition, catalog):
        deadline_check(deadline)
        if len(objects) + len(extra) >= limits.objects:
            raise LimitExceeded("PostgreSQL catalog object limit reached.")
        identity: Identity = {"dialect": "postgresql", "catalog": request.database, "namespace": request.schema_name,
                              "kind": kind, "name": name, "signature": signature}
        key = object_id(identity)
        identifiers = [identifier(request.schema_name), identifier(name)]
        display = ".".join(part["display"] for part in identifiers)
        if signature or kind in {"function", "procedure"}:
            display += "(" + ", ".join(signature) + ")"
        obj: DatabaseObject = {"id": key, "name": display, "display_name": display, "kind": kind,
                               "sql": definition or "", "columns": [], "identity": identity,
                               "identifiers": identifiers, "evidence": evidence(key, catalog, "object")}
        extra.append(obj)
        return obj

    def dependency(source, target, relation, catalog, attribute):
        if len(edges) >= limits.catalog_rows:
            raise LimitExceeded("PostgreSQL catalog dependency limit reached.")
        fact = evidence(source["id"], catalog, attribute)
        edges.append({"source": source["id"], "target": target["id"], "type": relation,
                      "evidence": catalog + "." + attribute, "source_evidence": [fact]})

    routines = {}
    for oid, name, kind, definition, signature in rows(ROUTINES, request.schema_name):
        routines[oid] = additional(name, "function" if kind == "f" else "procedure", signature, definition, "pg_proc")
    for _oid, name, relation_oid, function_oid, definition in rows(TRIGGERS, request.schema_name):
        parent = objects.get(relation_oid)
        if parent is None:
            continue
        trigger = additional(name, "trigger", [parent["identity"]["name"]], definition, "pg_trigger")
        dependency(trigger, parent, "trigger_on", "pg_trigger", "tgrelid")
        if function_oid in routines:
            dependency(trigger, routines[function_oid], "trigger_executes", "pg_trigger", "tgfoid")
        else:
            unresolved += 1
    for source_oid, target_oid, kind in rows(RELATION_EDGES, request.schema_name, request.schema_name):
        deadline_check(deadline)
        if source_oid in objects and target_oid in objects:
            catalog, attribute = ("pg_index", "indrelid") if kind == "index_on" else ("pg_depend", "refobjid")
            dependency(objects[source_oid], objects[target_oid], kind, catalog, attribute)
        elif source_oid in objects:
            unresolved += 1
    if unresolved:
        warnings.append(f"{unresolved} catalog reference(s) target objects outside the imported scope.")
    result: AnalysisResult = {
        "objects": [*objects.values(), *extra], "edges": edges, "rules": rules, "warnings": warnings,
        "metadata_schema_version": 1, "dialect": "postgresql", "partial_analysis": True,
        "catalog_evidence": evidence(None, "pg_namespace", "schema scope"),
        "diagnostics": [
            {"code": "partial_catalog_coverage", "severity": "warning", "dialect": "postgresql",
             "message": warning, "incomplete": True}
            for warning in warnings
        ],
    }
    encoder = json.JSONEncoder()
    size = 0
    for chunk in encoder.iterencode(result):
        size += len(chunk)
        if size > limits.metadata_bytes:
            raise LimitExceeded("Canonical catalog metadata exceeds the serialized byte limit.")
        deadline_check(deadline)
    return result
