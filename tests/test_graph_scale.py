"""DV-301 reproducible synthetic 10k-object graph neighborhood performance gate."""

import time
import tracemalloc

from backend.graph_view import graph_neighborhood


def test_ten_thousand_objects_twenty_thousand_edges_are_bounded():
    # Synthetic graph only: no customer rows, connections, or generated SQL.
    objects = [{"id": f"node-{i:05}", "name": f"table_{i}",
                "kind": "table"} for i in range(10_000)]
    edges = []
    for i in range(1, 10_000):
        edges.append({"source": f"node-{i:05}", "target": "node-00000",
                      "type": "read", "evidence": "FROM root"})
        edges.append({"source": f"node-{i:05}", "target": f"node-{i-1:05}",
                      "type": "foreign key", "evidence": "REFERENCES previous"})
    project = {"id": "bench", "objects": objects, "edges": edges}
    tracemalloc.start()
    start = time.perf_counter()
    graph = graph_neighborhood(project, "node-00000", 40)
    elapsed = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"DV-301 graph 10k objects, {len(edges)} edges: "
          f"{elapsed * 1000:.1f} ms, {peak / (1 << 20):.1f} MiB peak transient allocations")
    assert len(graph["nodes"]) == 40
    assert len(graph["edges"]) <= 200
    assert graph["omitted_nodes"] >= 9_000
    assert graph["omitted_edges"] > 0
    assert graph["nodes"][0]["id"] == "node-00000"
    assert elapsed < 8.0, "Graph lookup exceeded conservative CI budget"
    assert peak < 64 << 20, "Transient graph allocation exceeded 64 MiB"
