"""Bounded project-local lineage evidence over persisted canonical metadata.

An object dependency is NOT automatically column dataflow. A resolved foreign
key provides a column *reference relationship*, not a transformation path.
"""
import hashlib
import json

from .errors import ObjectNotFound
from .lineage_projection import direct_view_projections
from .lineage_join import qualified_view_projections
from .lineage_paths import column_paths


def _provenance(raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    if isinstance(raw.get("span"), dict):
        span = raw["span"]
        required = ("document_id", "start_offset", "end_offset")
        if all(key in span for key in required):
            return {"level": raw.get("level", "token_range"),
                    "span": span, "excerpt": str(raw.get("excerpt", ""))[:500]}
    if raw.get("level") == "catalog" or "catalog" in raw:
        return {"level": "catalog",
                "catalog": str(raw.get("catalog", ""))[:128],
                "attribute": str(raw.get("attribute", ""))[:128]}
    return None


def lineage_view(project: dict, center: str, limit: int = 50) -> dict:
    """Return recorded incident object references and resolved FK column pairs."""
    inventory = {obj["id"]: obj for obj in project["objects"]}
    if center not in inventory:
        raise ObjectNotFound("Object not found")
    raw_links = []
    for index, edge in enumerate(project["edges"]):
        source, target = edge.get("source"), edge.get("target")
        if (source != center and target != center) or source not in inventory or target not in inventory:
            continue
        proofs = edge.get("source_evidence")
        if isinstance(proofs, dict):
            proofs = [proofs]
        evidence = next((_provenance(p) for p in proofs if _provenance(p)),
                        None) if isinstance(proofs, list) else None
        raw_links.append({
            "id": "l1_" + hashlib.sha256(json.dumps(
                [index, source, target, edge.get("type")], ensure_ascii=False,
                separators=(",", ":")).encode()).hexdigest(),
            "source": source, "target": target,
            "type": edge.get("type", "unknown"),
            "lineage_level": "object_dependency",
            "evidence": evidence,
            "excerpt": str(edge.get("evidence", ""))[:500],
        })
    raw_links.sort(key=lambda x: (x["source"], x["target"], x["type"], x["id"]))

    pairs = []
    unresolved_fk = 0
    for obj in project["objects"]:
        if obj["id"] != center and not any(c.get("referenced_object") == center
                                          for c in obj.get("constraints", [])
                                          if c.get("kind") == "foreign_key"):
            continue
        for constraint in obj.get("constraints", []):
            if constraint.get("kind") != "foreign_key":
                continue
            target = constraint.get("referenced_object")
            if obj["id"] != center and target != center:
                continue
            source_columns = constraint.get("columns")
            target_columns = constraint.get("referenced_columns")
            proof = _provenance(constraint.get("evidence"))
            if (constraint.get("resolution") != "resolved" or target not in inventory
                    or not isinstance(source_columns, list)
                    or not isinstance(target_columns, list)
                    or not source_columns or len(source_columns) != len(target_columns)
                    or not proof):
                unresolved_fk += 1
                continue
            source_meta = {c.get("name", {}).get("value") for c in obj.get("column_metadata", [])
                           if isinstance(c.get("name"), dict)}
            target_meta = {c.get("name", {}).get("value") for c in inventory[target].get("column_metadata", [])
                           if isinstance(c.get("name"), dict)}
            # Foreign keys only produce column relationships if both endpoints
            # actually occur in the persisted canonical column inventory.
            for start, end in zip(source_columns, target_columns, strict=True):
                if not isinstance(start, dict) or not isinstance(end, dict):
                    unresolved_fk += 1
                    continue
                s, t = start.get("value"), end.get("value")
                if s not in source_meta or t not in target_meta:
                    unresolved_fk += 1
                    continue
                pairs.append({
                    "source": obj["id"], "source_column": s,
                    "target": target, "target_column": t,
                    "relation": "foreign_key_reference",
                    "lineage_level": "column_relationship_not_dataflow",
                    "evidence": proof,
                })
    pairs.sort(key=lambda x: (x["source"], x["source_column"], x["target"], x["target_column"]))
    # Index recorded reads once; on a high-fan-in object avoid quadratic
    # edge scans and cap SQL parser work. Omitted candidate views are explicit.
    reads_by_source = {}
    incoming_views = {center}
    for edge in project["edges"]:
        if edge.get("type") != "read":
            continue
        reads_by_source.setdefault(edge["source"], []).append(edge)
        if edge.get("target") == center:
            incoming_views.add(edge["source"])
    view_candidates = sorted(
        (obj for obj in project["objects"]
         if obj["id"] in incoming_views and obj.get("kind") == "view"),
        key=lambda obj: obj["id"],
    )
    if center in incoming_views:
        view_candidates.sort(key=lambda obj: (obj["id"] != center, obj["id"]))
    omitted_view_candidates = max(0, len(view_candidates) - 100)
    projections = []
    for obj in view_candidates[:100]:
        local_project = {"edges": reads_by_source.get(obj["id"], [])}
        projections.extend(direct_view_projections(local_project, obj, inventory))
        projections.extend(qualified_view_projections(local_project, obj, inventory))
    projections = [item for item in projections
                   if item["source"] == center or item["target"] == center]
    projections.sort(key=lambda item: (
        item["source"], item["output_column"], item["target"], item["source_column"]))
    paths = column_paths(project, center, limit)
    return {
        "version": 1, "project_id": project["id"], "center": center,
        "object_dependencies": raw_links[:limit],
        "column_relationships": pairs[:limit],
        "direct_column_projections": projections[:limit],
        **paths,
        "omitted_direct_column_projections": max(0, len(projections)-limit),
        "omitted_source_view_candidates": omitted_view_candidates,
        "omitted_object_dependencies": max(0, len(raw_links)-limit),
        "omitted_column_relationships": max(0, len(pairs)-limit),
        "unresolved_foreign_key_candidates": unresolved_fk,
        "limit": limit,
        "dataflow_status": ("bounded_projection_or_expression" if any(
            item["lineage_level"] != "direct_projection" for item in projections)
            else "direct_projection_only" if projections else "not_derived"),
        "notice": "Only source-verified PostgreSQL direct selections, strictly scoped two-table joins and bounded single-column arithmetic dependencies are modeled. Foreign keys are not dataflow. Other SQL expressions, CTEs, wildcards and dynamic SQL remain unknown.",
    }
