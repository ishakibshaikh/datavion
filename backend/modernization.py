"""V5 evidence-backed schema health signals and reviewable modernization advice.

These are deterministic metadata observations, not live diagnostic, performance,
security certification or proven optimization outcomes. No SQL execution.
"""
import hashlib
import json
from collections import Counter

from .schema_diff import _name


def _proof(raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    span = raw.get("span")
    if isinstance(span, dict) and all(k in span for k in (
            "document_id", "start_offset", "end_offset")):
        return {"level": "source_span", "span": span}
    if raw.get("level") == "catalog" or "catalog" in raw:
        return {"level": "catalog", "catalog": str(raw.get("catalog", ""))[:100]}
    return None


def _id(kind: str, object_id: str, detail: str) -> str:
    encoded = json.dumps([kind, object_id, detail], ensure_ascii=False, separators=(",", ":"))
    return "h5_" + hashlib.sha256(encoded.encode()).hexdigest()[:24]


ADVICE = {
    "unrecorded_primary_key": (
        "Review primary-key documentation and confirm a stable identifier where needed.",
        "Inspect the source definition and verify application and write-path requirements "
        "before proposing any constraint change."),
    "unresolved_dependency": (
        "Resolve this dependency reference against the actual database catalog.",
        "Check owner schema, case/quoting and deployed object names; rerun a read-only metadata extraction."),
    "partial_metadata": (
        "Investigate parser diagnostics and complete schema coverage.",
        "Use a supported schema-only export or read-only catalog for the reported object/dialect."),
    "high_dependency_coupling": (
        "Review high-coupling object changes with downstream owners.",
        "Verify dependent services, jobs and view definitions before planning a migration."),
    "legacy_metadata": (
        "Use canonical metadata for higher-confidence change analysis.",
        "Re-import with an explicit verified dialect or a supported read-only catalog connector."),
}


def health_catalog(project: dict, limit: int = 100,
                   reviews: dict[tuple[str, str], dict] | None = None) -> dict:
    inventory = {obj["id"]: obj for obj in project["objects"]}
    findings = []
    incoming = Counter()
    for edge in project.get("edges", []):
        if edge.get("source") in inventory and edge.get("target") in inventory:
            incoming[edge["target"]] += 1

    def emit(kind: str, object_id: str, detail: str, evidence: object,
             severity: str, certainty: str):
        label = _name(inventory[object_id]) if object_id in inventory else object_id
        action, verification = ADVICE[kind]
        findings.append({
            "id": _id(kind, object_id, detail), "kind": kind,
            "object": object_id, "label": label, "severity": severity,
            "certainty": certainty, "detail": detail[:240],
            "evidence": _proof(evidence),
            "recommendation": action, "verify_before_action": verification,
            "review_state": "unreviewed",
            "classification": "metadata_derived_candidate",
        })

    for obj in project["objects"]:
        if obj.get("kind") != "table":
            continue
        if isinstance(obj.get("column_metadata"), list):
            if not any(c.get("kind") == "primary_key"
                       for c in obj.get("constraints", [])):
                emit("unrecorded_primary_key", obj["id"],
                     "No explicit primary-key constraint appears in the retained canonical metadata.",
                     obj.get("evidence"), "review", "schema_inventory_observation")
        elif obj.get("identity") is None:
            emit("legacy_metadata", obj["id"],
                 "Legacy heuristic metadata does not prove complete constraints.",
                 obj.get("evidence"), "information", "coverage_unknown")

    for reference in project.get("references", []):
        if reference.get("resolution") not in {"unresolved", "ambiguous"}:
            continue
        source = reference.get("source")
        if source not in inventory:
            continue
        parts = reference.get("name", [])
        label = ".".join(part.get("display", part.get("value", ""))
                         for part in parts if isinstance(part, dict))[:120]
        emit("unresolved_dependency", source, "Unresolved/ambiguous reference: " + label,
             reference.get("evidence"), "review", "parser_uncertainty")

    for oid, count in incoming.items():
        if count >= 8:
            emit("high_dependency_coupling", oid,
                 f"{count} recorded incoming dependencies (not runtime traffic).",
                 inventory[oid].get("evidence"), "review", "recorded_graph_count")

    if project.get("partial_analysis") or project.get("diagnostics"):
        seen = set()
        for entry in project.get("diagnostics", []):
            code = str(entry.get("code", "unknown"))[:80]
            if code in seen:
                continue
            seen.add(code)
            obj = next(iter(project["objects"]), None)
            if obj:
                emit("partial_metadata", obj["id"],
                     f"Diagnostic {code} recorded; inventory may be incomplete.",
                     obj.get("evidence"), "review", "diagnostic_reported")
        if not seen and project["objects"]:
            obj = project["objects"][0]
            emit("partial_metadata", obj["id"], "Partial analysis was reported.",
                 obj.get("evidence"), "review", "partial_analysis_reported")

    # Human decisions are scoped, persisted annotations—not extracted facts.
    for finding in findings:
        review = (reviews or {}).get(("modernization", finding["id"]))
        if review:
            finding["review_state"] = review["state"]
            finding["review_notes"] = review["meaning"]
    findings.sort(key=lambda row: (row["kind"], row["object"], row["detail"], row["id"]))
    return {
        "version": 1, "project_id": project["id"],
        "findings": findings[:limit], "total_findings": len(findings),
        "omitted_findings": max(0, len(findings)-limit),
        "limit": limit,
        "summary": dict(sorted(Counter(row["kind"] for row in findings).items())),
        "assessment": "schema_metadata_review_not_runtime_health",
        "notice": "These are unreviewed candidates, not measured outages, performance defects, compliance claims or deployment advice.",
    }
