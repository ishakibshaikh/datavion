"""V5 deterministic, evidence-scoped comparison of persisted schema snapshots.

No SQL is executed. Canonical identity keeps dialect, namespace, signature
and quoted case. Source offsets, document IDs and statement positions are
not schema properties.
"""
import hashlib
import json
import re

from .errors import ImportRejected

MAX_DELTA = 100


def _serialized(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash(value: object) -> str:
    return hashlib.sha256(_serialized(value).encode("utf-8")).hexdigest()


def _identity(obj: dict) -> tuple:
    identity = obj.get("identity")
    if isinstance(identity, dict):
        return ("canonical", identity.get("dialect"), identity.get("catalog"),
                identity.get("namespace"), identity.get("kind"), identity.get("name"),
                tuple(identity.get("signature") or ()))
    return ("legacy", obj.get("kind"), obj["id"])


def _name(obj: dict) -> str:
    return (obj.get("display_name") or obj.get("name") or obj["id"])[:256]


def _columns(obj: dict) -> dict[str, dict]:
    if isinstance(obj.get("column_metadata"), list):
        columns = obj["column_metadata"]
        data = {}
        for col in columns:
            name = col.get("name")
            if not isinstance(name, dict) or not isinstance(name.get("value"), str):
                continue
            # Canonical quoted identifiers have different case-sensitive values.
            value = name["value"]
            if value in data:
                raise ImportRejected("Ambiguous canonical column identity in snapshot.")
            data[value] = {
                "type": col.get("type"),
                "definition": col.get("definition"),
                "nullable": col.get("nullable"),
                "default": col.get("default"),
                "generated": col.get("generated"),
                "auto_increment": col.get("auto_increment"),
            }
        return data
    data = {}
    for col in obj.get("columns", []):
        name = col.get("name")
        if not isinstance(name, str):
            continue
        if name in data:
            raise ImportRejected("Ambiguous legacy column identity in snapshot.")
        data[name] = {"definition": col.get("definition")}
    return data


def _constraints(obj: dict) -> list[str]:
    signatures = []
    for constraint in obj.get("constraints", []):
        stripped = {key: value for key, value in constraint.items()
                    if key not in {"evidence", "source_evidence"}}
        # Project-local resolved object IDs are stable for canonical identities.
        signatures.append(_serialized(stripped))
    return sorted(signatures)


def _definition(obj: dict) -> str:
    # Text change is an annotation, not a claim of semantic equivalence.
    sql = str(obj.get("sql", ""))[:64000]
    return _hash(re.sub(r"\s+", " ", sql).strip())


def _inventory(project: dict) -> dict[tuple, dict]:
    inventory = {}
    for obj in project["objects"]:
        key = _identity(obj)
        if key in inventory:
            raise ImportRejected("Ambiguous duplicate object identity in snapshot.")
        inventory[key] = obj
    return inventory


def _dialect(project: dict) -> tuple:
    identities = [obj.get("identity") for obj in project["objects"]]
    has_canonical = [isinstance(item, dict) for item in identities]
    if any(has_canonical) and not all(has_canonical):
        raise ImportRejected("Mixed canonical and legacy object identity cannot be compared.")
    if not any(has_canonical):
        return ("legacy", None)
    variants = {item.get("dialect") for item in identities}
    if len(variants) != 1:
        raise ImportRejected("Mixed dialects in one snapshot cannot be compared.")
    return ("canonical", variants.pop())


def compare_snapshots(before: dict, after: dict, limit: int = 100) -> dict:
    if before["id"] == after["id"]:
        raise ImportRejected("Select two distinct persisted snapshots.")
    if _dialect(before) != _dialect(after):
        raise ImportRejected("Snapshot dialect/identity formats differ; comparison is unsupported.")
    old, new = _inventory(before), _inventory(after)
    keys = sorted(set(old) | set(new), key=_serialized)
    events = []
    counts = {"added": 0, "removed": 0, "modified": 0, "unchanged": 0}
    for key in keys:
        a, b = old.get(key), new.get(key)
        if a is None or b is None:
            status = "added" if a is None else "removed"
            changes = []
        else:
            left, right = _columns(a), _columns(b)
            modified_columns = sorted(name for name in left.keys() & right.keys()
                                      if left[name] != right[name])
            columns = {
                "added": sorted(right.keys() - left.keys()),
                "removed": sorted(left.keys() - right.keys()),
                "modified": [{"name": name, "before": left[name], "after": right[name]}
                             for name in modified_columns[:20]],
                "omitted_modified": max(0, len(modified_columns)-20),
            }
            constraints_changed = _constraints(a) != _constraints(b)
            definition_changed = _definition(a) != _definition(b)
            structure_changed = (bool(columns["added"] or columns["removed"] or modified_columns)
                                 or constraints_changed)
            # A canonical table has parsed structural inventory; do not label
            # formatting/comment edits as schema changes in that case.
            definition_relevant = (definition_changed and (
                a.get("kind") != "table" or "column_metadata" not in a))
            status = "modified" if structure_changed or definition_relevant else "unchanged"
            changes = []
            if columns["added"] or columns["removed"] or modified_columns:
                changes.append({"kind": "columns", **columns})
            if constraints_changed:
                changes.append({"kind": "constraint_inventory_changed",
                                "notice": "Recorded constraint metadata changed; review original definitions."})
            if definition_relevant:
                changes.append({"kind": "definition_text_changed",
                                "notice": "Normalized SQL text differs; semantic effect is unverified."})
        counts[status] += 1
        if status != "unchanged":
            item = b if b is not None else a
            events.append({
                "id": "d5_" + _hash([key, status])[:24],
                "status": status,
                "label": _name(item),
                "kind": item["kind"],
                "before_object": a["id"] if a else None,
                "after_object": b["id"] if b else None,
                "changes": changes,
                "before_evidence": a.get("evidence") if a else None,
                "after_evidence": b.get("evidence") if b else None,
            })
    events.sort(key=lambda item: (item["label"].casefold(), item["status"], item["id"]))
    warnings = []
    for source, snapshot in (("before", before), ("after", after)):
        if snapshot.get("partial_analysis") or snapshot.get("diagnostics"):
            warnings.append(source + " snapshot has parser diagnostics or partial coverage.")
    if _dialect(before)[0] == "legacy":
        warnings.append("Legacy heuristic identity and SQL comparison may misclassify changes.")
    return {
        "version": 1, "before_project": before["id"], "after_project": after["id"],
        "dialect": _dialect(before)[1] or "legacy",
        "counts": counts, "changes": events[:limit],
        "omitted_changes": max(0, len(events)-limit), "limit": limit,
        "warnings": warnings,
        "certainty": "recorded_metadata_delta_not_runtime_behavior",
        "notice": "Renames appear as removal and addition, never inferred. SQL text changes are not proofs of semantic differences.",
    }
