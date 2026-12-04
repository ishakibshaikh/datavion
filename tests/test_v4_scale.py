"""Bounded V4 local-only retrieval benchmark; 10k synthetic schema objects."""
import time
import tracemalloc

from backend.config import Limits
from backend.hybrid import hybrid_rank


def test_ten_thousand_objects_hybrid_ranking_is_bounded_and_scoped():
    project={"id":"synthetic", "objects":[{
        "id":f"schema.item_{i:05}", "name":f"schema.item_{i:05}",
        "kind":"table", "columns":[{"name":"shared"}],
        "sql":f"CREATE TABLE schema.item_{i:05}(shared integer);",
    } for i in range(10_000)]}
    tracemalloc.start()
    start=time.perf_counter()
    result=hybrid_rank(project,"shared",Limits(evidence_count=8))
    elapsed=time.perf_counter()-start
    _, peak=tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"V4 10k-object hybrid ranking: {elapsed*1000:.1f} ms, "
          f"{peak/(1<<20):.1f} MiB transient memory")
    assert len(result["hits"]) == 8
    assert result["total_positive"] == 10_000
    assert result["omitted"] == 9_992
    assert result["scanned"] == 10_000
    assert all(h["id"].startswith("schema.item_") for h in result["hits"])
    assert elapsed < 20, "V4 local retrieval exceeded 20-second synthetic budget"
    assert peak < 64 << 20, "V4 retrieval exceeded 64-MiB transient allocation budget"
