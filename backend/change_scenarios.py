"""V5 metadata-only hypothetical changes and bounded evidence-backed impact.

No DDL generation or execution. Recorded dependencies indicate review scope,
not guaranteed breaks. Column references need independent proven metadata.
"""
from collections import defaultdict, deque

from .errors import ImportRejected, ObjectNotFound
from .lineage import lineage_view
from .schema_diff import _columns

MAX_IMPACT = 100
MAX_PATH = 12


def _proof(edge: dict) -> dict | None:
    raw = edge.get("source_evidence")
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        return None
    for candidate in raw:
        if not isinstance(candidate, dict):
            continue
        span = candidate.get("span")
        if isinstance(span, dict) and all(k in span for k in
                                           ("document_id", "start_offset", "end_offset")):
            return {"level": "source_span", "span": span}
        if candidate.get("level") == "catalog" or "catalog" in candidate:
            return {"level": "catalog",
                    "catalog": str(candidate.get("catalog", ""))[:80]}
    return None


def impact_paths(project: dict, root: str, limit: int = 100) -> dict:
    inventory = {obj["id"]: obj for obj in project["objects"]}
    if root not in inventory:
        raise ObjectNotFound("Object not found")
    reverse = defaultdict(list)
    for edge in project.get("edges", []):
        source, target = edge.get("source"), edge.get("target")
        if source in inventory and target in inventory and source != target:
            reverse[target].append(edge)
    for edges in reverse.values():
        edges.sort(key=lambda x: (x["source"], x.get("type", ""), x.get("evidence", "")))
    discovered = {root: (0, [])}
    queue = deque([root])
    while queue:
        target = queue.popleft()
        distance, prior = discovered[target]
        for edge in reverse[target]:
            source = edge["source"]
            if source in discovered:
                continue
            step = {
                "dependent": source, "dependency": target,
                "type": edge.get("type", "unknown"),
                "evidence": _proof(edge),
                "certainty": ("recorded_source_dependency" if _proof(edge)
                              else "legacy_dependency_unverified_span"),
            }
            path = [step, *prior] if distance < MAX_PATH else []
            discovered[source] = (distance + 1, path)
            queue.append(source)
    results = [{
        "object": oid, "label": inventory[oid].get("display_name")
        or inventory[oid].get("name") or oid,
        "distance": record[0], "path": record[1],
        "path_omitted": record[0] > MAX_PATH,
        "impact_class": "possible_transitive_dependent",
        "certainty": "review_required_not_confirmed_breakage",
    } for oid, record in discovered.items() if oid != root]
    results.sort(key=lambda row: (row["distance"], row["object"]))
    return {
        "project_id": project["id"], "object": root, "dependents": results[:limit],
        "omitted_dependents": max(0, len(results)-limit),
        "limit": limit, "total_dependents": len(results),
        "notice": "These are recorded dependency review paths, not confirmed runtime failures.",
    }


def _column_links(project: dict, root: str, name: str, limit: int) -> dict:
    inventory = {obj["id"]: obj for obj in project["objects"]}
    relations = []
    for obj in project["objects"]:
        for constraint in obj.get("constraints", []):
            if constraint.get("kind") != "foreign_key" or constraint.get("resolution") != "resolved":
                continue
            referenced = constraint.get("referenced_object")
            if root not in {obj["id"], referenced} or referenced not in inventory:
                continue
            own = [col.get("value") for col in constraint.get("columns", [])
                   if isinstance(col, dict)]
            theirs = [col.get("value") for col in constraint.get("referenced_columns", [])
                      if isinstance(col, dict)]
            if len(own) != len(theirs) or not own:
                continue
            if obj["id"] == root and name not in own:
                continue
            if referenced == root and name not in theirs:
                continue
            evidence = constraint.get("evidence")
            if not isinstance(evidence, dict):
                continue
            relations.append({
                "object": obj["id"], "target": referenced,
                "kind": "foreign_key_reference_not_dataflow",
                "column": name,
                "evidence": {"level": evidence.get("level"),
                             "span": evidence.get("span"),
                             "catalog": evidence.get("catalog")},
                "assessment": "review_constraint_compatibility",
            })
    view_candidates = []
    for edge in project.get("edges", []):
        if edge.get("target") == root and edge.get("type") == "read":
            source = inventory.get(edge["source"])
            if source and source.get("kind") == "view":
                view_candidates.append(source["id"])
    view_candidates = sorted(set(view_candidates))
    # Reuse the V3 strict parser/provenance system, not name similarity.
    verified = lineage_view(project, root, limit=100)
    for row in verified["direct_column_projections"]:
        if row["target"] == root and row["source_column"] == name:
            proof = row.get("evidence")
            if isinstance(proof, dict) and isinstance(proof.get("span"), dict):
                relations.append({
                    "object": row["source"], "target": root,
                    "kind": "verified_view_projection_or_expression",
                    "column": name, "output_column": row["output_column"],
                    "lineage_level": row["lineage_level"],
                    "evidence": proof,
                    "assessment": "review_view_projection",
                })
    relations.sort(key=lambda row: (row["object"], row["kind"], row.get("output_column", "")))
    return {
        "verified_references": relations[:limit],
        "omitted_verified_references": max(0, len(relations)-limit),
        "unexamined_view_candidates": max(
            verified.get("omitted_source_view_candidates", 0),
            len(view_candidates)-100, 0),
        "notice": "Foreign keys indicate constraints, not column dataflow. Unsupported SQL stays unknown.",
    }


def preview_change(project: dict, operation: str, object_id: str,
                   *, column: str | None = None, new_type: str | None = None,
                   limit: int = 50) -> dict:
    inventory = {obj["id"]: obj for obj in project["objects"]}
    if object_id not in inventory:
        raise ObjectNotFound("Object not found")
    if operation not in {"drop_object", "drop_column", "change_column_type", "add_column"}:
        raise ImportRejected("Unsupported scenario operation.")
    obj = inventory[object_id]
    existing = _columns(obj)
    if operation == "drop_object":
        if column is not None or new_type is not None:
            raise ImportRejected("Drop-object scenarios cannot include column parameters.")
    else:
        if not isinstance(column, str) or not column or len(column) > 128:
            raise ImportRejected("Select one exact existing or proposed column name.")
        if operation == "add_column" and column in existing:
            raise ImportRejected("The proposed column already exists.")
        if operation != "add_column" and column not in existing:
            raise ImportRejected("Column not found in this object's persisted metadata.")
        if operation in {"add_column", "change_column_type"}:
            if (not isinstance(new_type, str) or not 1 <= len(new_type) <= 128
                    or not all(char.isascii() and (
                        char.isalnum() or char in " _(),") for char in new_type)):
                raise ImportRejected("Provide a bounded descriptive SQL type (no SQL statements).")
        elif new_type is not None:
            raise ImportRejected("Drop-column scenarios cannot include a new type.")
    paths = impact_paths(project, object_id, limit)
    links = (_column_links(project, object_id, column, limit)
             if column and operation != "add_column" else
             {"verified_references": [], "omitted_verified_references": 0,
              "unexamined_view_candidates": 0,
              "notice": "No existing column was changed."})
    existing_column = existing.get(column) if column else None
    return {
        "version": 1, "project_id": project["id"], "operation": operation,
        "object": object_id, "label": obj.get("display_name") or obj.get("name"),
        "column": column, "new_type": new_type,
        "before": existing_column if column else {"exists": True, "kind": obj["kind"]},
        "after": ({"exists": False} if operation in {"drop_object", "drop_column"}
                  else {"proposed_type": new_type, "hypothetical": True}),
        "scenario_only": True, "executed": False, "persisted": False,
        "object_impact": paths,
        "column_impact": links,
        "warnings": [
            "Predicted risk is review scope, not observed runtime failures.",
            "Unproven SQL, dynamic dependencies and column expressions remain unknown.",
        ],
    }
