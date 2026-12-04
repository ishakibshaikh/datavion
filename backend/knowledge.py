"""DV-302 read-only knowledge catalog derived from persisted project metadata.

This is a candidate inventory, not business-semantic inference or a review database.
No SQL content, data rows, or external AI are accessed or returned.
"""
from collections import Counter
import hashlib
import json

from .workflows import workflow_candidates, workflow_key


def domain_key(namespace: str, origin: str) -> str:
    value = json.dumps([namespace, origin], ensure_ascii=False, separators=(",", ":"))
    return "domain-" + hashlib.sha256(value.encode("utf-8")).hexdigest()


def object_namespace(obj: dict) -> tuple[str, str]:
    identity = obj.get("identity")
    if isinstance(identity, dict) and identity.get("namespace"):
        return str(identity["namespace"]), "recorded_namespace"
    raw_name = obj.get("name") or obj["id"]
    if "." in raw_name:
        return raw_name.rsplit(".", 1)[0], "name_prefix"
    return "(unspecified)", "unspecified"


def candidate_exists(project: dict, kind: str, candidate_id: str) -> bool:
    """Validate candidate membership against a single project's persisted facts."""
    if kind == "glossary":
        return any(obj["id"] == candidate_id for obj in project["objects"])
    if kind == "rule":
        if not candidate_id.startswith("rule-") or not candidate_id[5:].isdigit():
            return False
        number = int(candidate_id[5:])
        rules = project["rules"]
        return (0 <= number < len(rules)
                and any(obj["id"] == rules[number]["object"] for obj in project["objects"]))
    if kind == "workflow":
        return any(candidate["id"] == candidate_id for candidate in workflow_candidates(project))
    if kind == "domain":
        return any(domain_key(*object_namespace(obj)) == candidate_id
                   for obj in project["objects"])
    return False


def knowledge_catalog(project: dict, limit: int = 100,
                      reviews: dict[tuple[str, str], dict] | None = None) -> dict:
    objects = project["objects"]
    by_id = {obj["id"]: obj for obj in objects}
    domains: Counter[tuple[str, str]] = Counter()
    entries: list[dict] = []

    for obj in objects:
        namespace, source = object_namespace(obj)

        domains[(namespace, source)] += 1
        entries.append({
            "object_id": obj["id"],
            "term": obj.get("display_name") or obj.get("name") or obj["id"],
            "kind": obj["kind"],
            "namespace": namespace,
            "review_state": "unreviewed",
            "meaning": None,
            "origin": "schema_object_name",
        })

    domain_list = sorted((
        {"id": domain_key(namespace, origin),
         "namespace": namespace, "origin": origin, "object_count": count,
         "review_state": "unreviewed", "business_domain": None}
        for (namespace, origin), count in domains.items()
    ), key=lambda item: (item["namespace"].casefold(), item["origin"]))
    entries.sort(key=lambda item: (item["term"].casefold(), item["object_id"]))
    rules: list[dict] = []
    for index, rule in enumerate(project["rules"]):
        if rule["object"] not in by_id:
            continue
        rules.append({
            "id": f"rule-{index}",
            "object_id": rule["object"],
            "type": rule["type"],
            "evidence": rule["evidence"][:500],
            "review_state": "unreviewed",
            "classification": "stored_rule_candidate",
            # Use only parser-provided source coordinates; never calculate
            # synthetic offsets for legacy or catalog-only evidence.
            "source_span": (
                rule.get("source_evidence", {}).get("span")
                if isinstance(rule.get("source_evidence"), dict)
                and isinstance(rule["source_evidence"].get("span"), dict)
                and all(k in rule["source_evidence"]["span"]
                        for k in ("document_id", "start_offset", "end_offset"))
                else None
            ),
        })
    rules.sort(key=lambda item: (item["object_id"], item["id"]))

    workflows = workflow_candidates(project)

    # Human reviews are local annotations, not newly extracted database facts.
    reviews = reviews or {}
    for kind, candidates in (("domain", domain_list), ("glossary", entries), ("rule", rules), ("workflow", workflows)):
        for candidate in candidates:
            key = candidate["id"] if kind != "glossary" else candidate["object_id"]
            review = reviews.get((kind, key))
            if review:
                candidate["review_state"] = review["state"]
                if kind == "domain":
                    candidate["business_domain"] = review["meaning"]
                elif kind == "glossary":
                    candidate["meaning"] = review["meaning"]
                else:
                    candidate["review_notes"] = review["meaning"]

    return {
        "version": 1,
        "project_id": project["id"],
        "domains": domain_list[:limit],
        "glossary_candidates": entries[:limit],
        "rule_candidates": rules[:limit],
        "workflow_candidates": workflows[:limit],
        "omitted": {
            "domains": max(0, len(domain_list) - limit),
            "glossary_candidates": max(0, len(entries) - limit),
            "rule_candidates": max(0, len(rules) - limit),
            "workflow_candidates": max(0, len(workflows) - limit),
        },
        "limit": limit,
        "notice": "Names, constraints and routine dependencies are recorded metadata. Workflow candidates are reviewable assumptions, not verified business processes.",
    }
