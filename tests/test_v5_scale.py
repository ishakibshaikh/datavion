"""V5 synthetic 10k-object scenario/compare benchmark, no provider or row data."""
import time
import tracemalloc

from backend.change_scenarios import impact_paths
from backend.modernization import health_catalog
from backend.schema_diff import compare_snapshots


def test_v5_ten_thousand_schema_version_diff_impact_health_budgets():
    objects = [{
        "id": f"ops.table_{index:05}", "name": f"ops.table_{index:05}",
        "kind": "table",
        "columns": [{"name": "id", "definition": "integer"}],
        "sql": f"CREATE TABLE ops.table_{index:05}(id integer);",
    } for index in range(10_000)]
    edges = [{
        "source": objects[index + 1]["id"],
        "target": objects[index]["id"],
        "type": "read", "evidence": "FROM source",
    } for index in range(9_999)]
    before={"id":"before","name":"before","objects":objects,"edges":edges,
            "rules":[],"warnings":[]}
    after={"id":"after","name":"after","objects":objects.copy(),"edges":edges,
           "rules":[],"warnings":[]}
    tracemalloc.start()
    start=time.perf_counter()
    result=compare_snapshots(before,after)
    delta_ms=(time.perf_counter()-start)*1000
    assert result["counts"]["unchanged"]==10_000
    assert result["changes"]==[]
    start=time.perf_counter()
    impacted=impact_paths(before,objects[0]["id"])
    graph_ms=(time.perf_counter()-start)*1000
    assert impacted["total_dependents"]==9_999
    assert len(impacted["dependents"])==100
    assert impacted["omitted_dependents"]==9_899
    assert impacted["dependents"][0]["distance"]==1
    start=time.perf_counter()
    catalog=health_catalog(before)
    health_ms=(time.perf_counter()-start)*1000
    assert catalog["project_id"]=="before"
    assert catalog["total_findings"]==10_000
    assert catalog["omitted_findings"]==9_900
    _,peak=tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"V5 synthetic 10k diff: {delta_ms:.1f} ms; "
          f"impact: {graph_ms:.1f} ms; health: {health_ms:.1f} ms; "
          f"combined peak: {peak/(1<<20):.1f} MiB")
    assert delta_ms<12_000, "V5 10k snapshot comparison exceeded budget"
    assert graph_ms<12_000, "V5 10k impact traversal exceeded budget"
    assert health_ms<12_000, "V5 10k health inventory exceeded budget"
    assert peak<128<<20, "V5 10k phase transient allocation exceeded 128 MiB"
