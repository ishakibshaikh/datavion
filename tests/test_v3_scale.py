"""V3 large-schema budgets; synthetic identifiers only, no customer SQL/rows."""
import time
import tracemalloc

from backend.lineage import lineage_view


def test_ten_thousand_schema_objects_do_not_trigger_quadratic_lineage_parse():
    objects=[{"id":"root","name":"root","kind":"table","constraints":[]}]
    edges=[]
    for index in range(9999):
        name=f"v{index:05}"
        objects.append({
            "id":name,"name":name,"kind":"view",
            "sql":"CREATE VIEW public.ghost AS SELECT missing FROM public.root;",
            "constraints":[],
        })
        edges.append({"source":name,"target":"root","type":"read","evidence":"FROM root"})
    project={"id":"bench","objects":objects,"edges":edges}
    tracemalloc.start()
    started=time.perf_counter()
    result=lineage_view(project,"root",50)
    elapsed=time.perf_counter()-started
    _,peak=tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"V3 10k-object lineage: {elapsed*1000:.1f} ms, "
          f"{peak/(1<<20):.1f} MiB transient memory")
    assert result["center"]=="root"
    assert result["omitted_source_view_candidates"]==9899
    assert result["column_paths"]==[]
    assert result["direct_column_projections"]==[]
    assert elapsed<8.0, "Lineage query exceeded conservative CI budget"
    assert peak<64<<20, "Lineage transient allocation exceeded 64 MiB"
