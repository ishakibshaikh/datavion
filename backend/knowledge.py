"""DV-302 read-only knowledge catalog derived from persisted project metadata.

This is a candidate inventory, not business-semantic inference or a review database.
No SQL content, data rows, or external AI are accessed or returned.
"""
from collections import Counter


def knowledge_catalog(project: dict, limit: int = 100) -> dict:
    objects = project["objects"]
    by_id = {obj["id"]: obj for obj in objects}
    domains: Counter[tuple[str, str]] = Counter()
    entries: list[dict] = []

    for obj in objects:
        identity = obj.get("identity")
        if isinstance(identity, dict) and identity.get("namespace"):
            namespace = str(identity["namespace"])
            source = "recorded_namespace"
        else:
            raw_name = obj.get("name") or obj["id"]
            # The prefix is merely a naming convention, not a confirmed domain.
            namespace = raw_name.rsplit(".", 1)[0] if "." in raw_name else "(unspecified)"
            source = "name_prefix" if "." in raw_name else "unspecified"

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
        {"namespace": namespace, "origin": origin, "object_count": count,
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
            # Legacy candidates do not have reliable source-offset provenance.
            "source_span": None,
        })
    rules.sort(key=lambda item: (item["object_id"], item["id"]))

    return {
        "version": 1,
        "project_id": project["id"],
        "domains": domain_list[:limit],
        "glossary_candidates": entries[:limit],
        "rule_candidates": rules[:limit],
        "omitted": {
            "domains": max(0, len(domain_list) - limit),
            "glossary_candidates": max(0, len(entries) - limit),
            "rule_candidates": max(0, len(rules) - limit),
        },
        "limit": limit,
        "notice": "Names and constraints are metadata, not verified business meanings or workflows.",
    }
