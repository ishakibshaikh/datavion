"""Conservative routine-to-object workflow *candidates* from recorded metadata.

These are possible workflow steps, not extracted control-flow or business
processes. No rows, hidden SQL or AI interpretation are read.
"""
import hashlib
import json


def workflow_key(source: str, target: str, relation: str) -> str:
    record=json.dumps([source,target,relation],ensure_ascii=False,separators=(",",":"))
    return "workflow-"+hashlib.sha256(record.encode("utf-8")).hexdigest()


def workflow_candidates(project: dict) -> list[dict]:
    inventory={item["id"]:item for item in project["objects"]}
    candidates={}
    for edge in project.get("edges", []):
        source=inventory.get(edge.get("source"))
        target=inventory.get(edge.get("target"))
        if not source or not target or source["kind"] not in {"function","procedure","trigger"}:
            continue
        relation=edge.get("type")
        if relation not in {"read","write","call"}:
            continue
        raw=edge.get("source_evidence")
        if isinstance(raw, dict):
            raw=[raw]
        proof=next((item for item in raw if isinstance(item,dict)
                    and ("span" in item or "catalog" in item)),None) if isinstance(raw,list) else None
        # If the exact recorded source provenance is missing, do not claim a
        # workflow step. Older projects and unsupported statements stay unknown.
        if proof is None:
            continue
        identifier=workflow_key(source["id"],target["id"],relation)
        if identifier not in candidates:
            candidates[identifier]={
                "id":identifier,"object_id":source["id"],
                "related_object_id":target["id"],
                "object_name":source.get("display_name") or source.get("name") or source["id"],
                "related_name":target.get("display_name") or target.get("name") or target["id"],
                "relation":relation,"classification":"workflow_assumption",
                "review_state":"unreviewed","review_notes":None,
                "evidence":proof,"business_process":None,
            }
    return sorted(candidates.values(),key=lambda item:(
        item["object_name"].casefold(),item["related_name"].casefold(),item["relation"],item["id"]))
