"""Measure synthetic Datavion workloads and print reproducible release evidence."""

import argparse
import gzip
import io
import json
import os
import statistics
import sys
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.analysis import AnalysisCollector
from backend.config import Configuration, ProviderSettings
from backend.parser import analyze
from backend.repository import SQLiteProjectRepository
from backend.scanner import statements

FIXTURES = (
    ("airline.sql", Path("samples/airline.sql"), "bookings.flights"),
    ("banking.sql", Path("tests/fixtures/banking.sql"), "banking.account"),
    ("ecommerce.sql", Path("tests/fixtures/ecommerce.sql"), "shop.product"),
)


def synthetic_sql(tables: int) -> str:
    definitions = []
    for i in range(tables):
        parent = f", parent_id integer REFERENCES bench.table_{i - 1}(id)" if i else ""
        definitions.append(f"CREATE TABLE bench.table_{i} (id integer PRIMARY KEY, "
                           f"code varchar(30) UNIQUE NOT NULL, amount numeric DEFAULT 0 "
                           f"CHECK (amount >= 0){parent});")
        if i % 5 == 0:
            definitions.append(f"CREATE INDEX bench.idx_{i} ON bench.table_{i}(code);")
        if i % 10 == 0:
            definitions.append(f"CREATE VIEW bench.view_{i} AS SELECT id FROM bench.table_{i};")
    return "\n".join(definitions) + "\n"


def timed(operation):
    start = time.perf_counter()
    result = operation()
    return result, (time.perf_counter() - start) * 1000


@contextmanager
def synthetic_client(directory, repository=None):
    with patch.dict(os.environ, {"DATAVION_DATA": str(directory)}):
        from backend.main import create_app

    app = create_app(
        Configuration(directory), repository=repository,
        provider_settings=lambda: ProviderSettings("", None, "", None),
    )
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


def require_ok(response):
    response.raise_for_status()
    return response.json()


def fixture_report():
    result = {}
    with TemporaryDirectory() as tmp, synthetic_client(Path(tmp)) as client:
        for name, path, root in FIXTURES:
            blob = path.read_bytes()
            uploaded = require_ok(client.post("/api/import", files={"file": (name, blob)}))
            path = f"/api/projects/{uploaded['id']}"
            stored = require_ok(client.get(path))
            assert stored == uploaded
            checked = require_ok(client.get(path + "/impact", params={"object": root}))
            assert checked
            gzip_project = require_ok(client.post("/api/import", files={"file": (name + ".gz", gzip.compress(blob))}))
            for key in ("objects", "edges", "rules", "warnings"):
                assert stored[key] == gzip_project[key], (name, key)
            result[name] = {
                "object_kinds": Counter(o["kind"] for o in stored["objects"]),
                "object_ids": [o["id"] for o in stored["objects"]],
                "columns": sum(len(o["columns"]) for o in stored["objects"]),
                "edge_kinds": Counter(e["type"] for e in stored["edges"]),
                "rule_types": Counter(r["type"] for r in stored["rules"]),
                "rule_evidence_tokens": {token: sum(token in r["evidence"].upper() for r in stored["rules"])
                                         for token in ("PRIMARY KEY", "FOREIGN KEY", "NOT NULL", "UNIQUE", "CHECK", "IF", "RAISE EXCEPTION")},
                "impact_root": root,
                "impact": checked,
                "warnings": stored["warnings"],
            }
    return result


def benchmark(tables: int, repeats: int):
    sql = synthetic_sql(tables)
    observations = []
    inventory = {}
    for _ in range(repeats):
        timings = {"dependency_ms": 0.0, "rules_ms": 0.0}

        def measure_substep(key, original):
            def measured(*args):
                _, duration = timed(lambda: original(*args))
                timings[key] += duration
            return measured

        scanned, timings["scan_ms"] = timed(lambda: list(statements(io.StringIO(sql))))
        with patch.object(AnalysisCollector, "dependencies",
                          measure_substep("dependency_ms", AnalysisCollector.dependencies)), \
             patch.object(AnalysisCollector, "business_rules",
                          measure_substep("rules_ms", AnalysisCollector.business_rules)):
            analysis, timings["analyze_ms"] = timed(lambda: analyze(scanned))
        timings["metadata_and_overhead_ms"] = max(
            0.0, timings["analyze_ms"] - timings["dependency_ms"] - timings["rules_ms"]
        )
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            repo = SQLiteProjectRepository(directory)
            project, timings["persist_ms"] = timed(lambda: repo.create("Synthetic benchmark", analysis))
            stored_bytes = repo.path.stat().st_size
            with synthetic_client(directory, repo) as client:
                path = f"/api/projects/{project['id']}"
                _, timings["retrieve_ms"] = timed(lambda: require_ok(client.get(path)))
                impacted, timings["impact_ms"] = timed(lambda: require_ok(
                    client.get(path + "/impact", params={"object": "bench.table_0"})
                ))
                evidence, timings["ask_ms"] = timed(lambda: require_ok(
                    client.post(path + "/ask", json={"question": "amount table", "use_ai": False})
                ))
                imported, timings["import_ms"] = timed(lambda: require_ok(
                    client.post("/api/import", files={"file": ("benchmark.sql", sql.encode())})
                ))
            assert len(imported["objects"]) == len(analysis["objects"])
            assert len(impacted) == len(analysis["objects"]) - 1 and evidence["evidence"]
            inventory = {"input_bytes": len(sql.encode()), "stored_bytes": stored_bytes,
                         "objects": len(analysis["objects"]), "edges": len(analysis["edges"]),
                         "rules": len(analysis["rules"])}
        observations.append(timings)
    distributions = {}
    for name in observations[0]:
        values = [row[name] for row in observations]
        distributions[name] = {"median": round(statistics.median(values), 3),
                               "min": round(min(values), 3), "max": round(max(values), 3)}
    peak_rss_kib = None
    if sys.platform.startswith("linux"):
        import resource
        peak_rss_kib = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {"tables": tables, "repeats": repeats, **inventory, "times_ms": distributions,
            "linux_process_high_water_kib": peak_rss_kib}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tables", type=int, choices=[10, 50, 100, 250, 500])
    parser.add_argument("--repeats", type=int, choices=range(1, 11), default=5)
    arguments = parser.parse_args()
    result = benchmark(arguments.tables, arguments.repeats) if arguments.tables else fixture_report()
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
