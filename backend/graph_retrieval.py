"""Experimental, provenance-only graph expansion for offline GraphRAG evaluation.

Not enabled in Ask retrieval: a dependency alone is not proof that an
otherwise unrelated object supports a user's question or an AI claim.
"""
def graph_neighbors(project: dict, seeds: list[str], limit: int = 20) -> list[dict]:
    if not 1 <= limit <= 20:
        raise ValueError("Graph neighbor result limit must be 1..20")
    inventory={obj["id"] for obj in project.get("objects",[])}
    accepted=set(seeds)&inventory
    seen=set()
    result=[]
    for edge in project.get("edges",[]):
        source,target=edge.get("source"),edge.get("target")
        if source not in accepted and target not in accepted:
            continue
        if source not in inventory or target not in inventory:
            continue
        if edge.get("type") not in {"read","write","call","foreign key"}:
            continue
        proof=edge.get("source_evidence")
        if isinstance(proof,dict):
            proof=[proof]
        if not isinstance(proof,list):
            continue
        documented=next((e for e in proof if isinstance(e,dict) and (
            isinstance(e.get("span"),dict) and e["span"].get("document_id")
            or e.get("level")=="catalog")),None)
        if documented is None:
            continue
        other=target if source in accepted else source
        if other in accepted or other in seen:
            continue
        seen.add(other)
        result.append({
            "id":other,"via":edge["type"],"source":source,
            "target":target,"provenance":"recorded_edge_only",
        })
    result.sort(key=lambda item:(item["id"],item["via"],item["source"]))
    return result[:limit]
