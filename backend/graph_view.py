"""Project-scoped, deterministic, bounded graph neighborhood views.

This adapter returns persisted facts and evidence only. It never infers an edge
from similar names, parses or executes SQL, or manufactures provenance.
"""

import hashlib
import json

from .errors import ObjectNotFound


def graph_neighborhood(project: dict, center: str, limit: int = 40) -> dict:
    """Return at most `limit` nodes and 200 incident edges; center is mandatory."""
    inventory = {obj["id"]: obj for obj in project["objects"]}
    if center not in inventory:
        raise ObjectNotFound("Object not found")

    incident = [
        (index, edge) for index, edge in enumerate(project["edges"])
        if (edge["source"] == center or edge["target"] == center)
        and edge["source"] in inventory and edge["target"] in inventory
    ]
    incident.sort(key=lambda item: (
        item[1]["source"], item[1]["target"], item[1]["type"],
        item[1].get("evidence", ""), item[0],
    ))
    neighbors = sorted({
        end for _, edge in incident for end in (edge["source"], edge["target"])
        if end != center
    })
    included = {center, *neighbors[:limit - 1]}
    selected = [(position, edge) for position, edge in incident
                if edge["source"] in included and edge["target"] in included]
    visible = selected[:200]

    def node(obj: dict) -> dict:
        return {
            "id": obj["id"],
            "label": obj.get("display_name") or obj.get("name") or obj["id"],
            "kind": obj["kind"],
            "evidence": obj.get("evidence"),
        }

    def link(position: int, edge: dict) -> dict:
        digest = hashlib.sha256(json.dumps(
            [position, edge["source"], edge["target"], edge["type"]],
            separators=(",", ":"), ensure_ascii=False,
        ).encode()).hexdigest()
        return {
            "id": "g1_" + digest,
            "source": edge["source"],
            "target": edge["target"],
            "type": edge["type"],
            "evidence": edge.get("evidence", "")[:500],
            "source_evidence": edge.get("source_evidence"),
        }

    return {
        "version": 1,
        "project_id": project["id"],
        "center": center,
        "nodes": [node(inventory[key]) for key in [center, *neighbors[:limit - 1]]],
        "edges": [link(position, edge) for position, edge in visible],
        "limit": limit,
        "omitted_nodes": len(neighbors) - (len(included) - 1),
        "omitted_edges": len(selected) - len(visible) + sum(
            1 for _, edge in incident
            if edge["source"] not in included or edge["target"] not in included
        ),
    }
