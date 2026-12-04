"""Source-proven bounded view-to-view column ancestry.

Every hop is independently verified against an actual persisted read reference
and retained SQL token evidence. Foreign keys are never traversed as dataflow.
"""
import hashlib
import json

from .lineage_join import qualified_view_projections
from .lineage_projection import direct_view_projections


def column_paths(project: dict, center: str, limit: int = 50, max_hops: int = 8) -> dict:
    inventory={obj["id"]:obj for obj in project["objects"]}
    dependencies={}
    for edge in project.get("edges",[]):
        if edge.get("type")=="read" and edge.get("source") in inventory and edge.get("target") in inventory:
            dependencies.setdefault(edge["source"],[]).append(edge)
    cache={}
    unresolved=[0]

    def resolve(view_id: str, visiting: frozenset[str], depth: int) -> list[dict]:
        if view_id in visiting or depth>max_hops:
            unresolved[0]+=1
            return []
        if view_id in cache:
            return cache[view_id]
        view=inventory.get(view_id)
        if not view or view.get("kind")!="view":
            return []
        outgoing=dependencies.get(view_id,[])
        if len(outgoing)>2:
            unresolved[0]+=1
            return []
        # Do not forge table metadata. Derived view output columns are only
        # admitted when all of their prior projection steps are proven.
        candidate_inventory=dict(inventory)
        children={}
        for edge in outgoing:
            ref=inventory[edge["target"]]
            if ref.get("kind")!="view":
                continue
            paths=resolve(ref["id"],visiting|{view_id},depth+1)
            if not paths:
                unresolved[0]+=1
                return []
            outputs={item["output_column"] for item in paths}
            if len(outputs)!=len(paths):
                unresolved[0]+=1
                return []
            candidate_inventory[ref["id"]]={
                **ref,"kind":"table",
                "column_metadata":[{"name":{"value":name}} for name in sorted(outputs)]
            }
            children[ref["id"]]=paths
        # Narrow the edge inventory to this view's own resolved, persisted
        # read edges for a bounded parser workload.
        local={"edges":outgoing}
        direct=direct_view_projections(local,view,candidate_inventory)
        complex_rows=qualified_view_projections(local,view,candidate_inventory)
        records=direct+complex_rows
        output_names=[row["output_column"] for row in records]
        if len(output_names)!=len(set(output_names)) or len(records)>100:
            unresolved[0]+=1
            return []
        found=[]
        for row in records:
            step={
                "view":view_id,"output_column":row["output_column"],
                "source":row["target"],"source_column":row["source_column"],
                "lineage_level":row["lineage_level"],"evidence":row["evidence"],
            }
            if row["target"] not in children:
                found.append({
                    "output_column":row["output_column"],"base_object":row["target"],
                    "base_column":row["source_column"],"steps":[step],
                })
            else:
                matches=[child for child in children[row["target"]]
                         if child["output_column"]==row["source_column"]]
                if not matches:
                    unresolved[0]+=1
                for child in matches:
                    found.append({
                        "output_column":row["output_column"],
                        "base_object":child["base_object"],
                        "base_column":child["base_column"],
                        "steps":[step,*child["steps"]],
                    })
            if len(found)>1000:
                unresolved[0]+=1
                break
        cache[view_id]=found
        return found

    ancestry=resolve(center,frozenset(),0) if inventory.get(center,{}).get("kind")=="view" else []
    ancestry.sort(key=lambda row:(
        row["output_column"],row["base_object"],row["base_column"],
        len(row["steps"])))
    results=[]
    for entry in ancestry[:limit]:
        if len(entry["steps"])>max_hops:
            continue
        digest=hashlib.sha256(json.dumps([
            center,entry["output_column"],entry["base_object"],entry["base_column"],
            [[step["view"],step["source"],step["output_column"],
              step["source_column"]] for step in entry["steps"]],
        ],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
        results.append({
            "id":"lp1_"+digest,"view":center,
            "output_column":entry["output_column"],
            "base_object":entry["base_object"],"base_column":entry["base_column"],
            "hop_count":len(entry["steps"]),
            "lineage_level":"verified_bounded_column_ancestry",
            "resolution":"resolved",
            "steps":entry["steps"],
        })
    return {
        "column_paths":results,
        "omitted_column_paths":max(0,len(ancestry)-limit),
        "unresolved_path_candidates":unresolved[0],
        "max_hops":max_hops,
    }
