"""Measure real connector phases in isolated integration fixtures."""

import resource
from statistics import median
from time import perf_counter

from backend.repository import SQLiteProjectRepository


class ConnectorMetrics:
    def __init__(self, patch, driver, adapter, mapper_name, connection_name="connect"):
        self.samples = []
        original_connect = getattr(driver, connection_name)
        original_mapper = getattr(adapter, mapper_name)
        original_save = SQLiteProjectRepository.create

        def connect(*args, **kwargs):
            started = perf_counter()
            try:
                return original_connect(*args, **kwargs)
            finally:
                self.current["connection"] += perf_counter() - started

        def map_catalog(request, rows, limits, deadline):
            def observed_rows(*args):
                source = iter(rows(*args))
                while True:
                    started = perf_counter()
                    try:
                        row = next(source)
                    except StopIteration:
                        return
                    finally:
                        self.current["extraction"] += perf_counter() - started
                    yield row

            started = perf_counter()
            try:
                return original_mapper(request, observed_rows, limits, deadline)
            finally:
                self.current["mapping"] = perf_counter() - started - self.current["extraction"]

        def save(repository, name, analysis):
            started = perf_counter()
            try:
                return original_save(repository, name, analysis)
            finally:
                self.current["persistence"] += perf_counter() - started

        patch.setattr(driver, connection_name, connect)
        patch.setattr(adapter, mapper_name, map_catalog)
        patch.setattr(SQLiteProjectRepository, "create", save)

    def begin(self):
        self.current = dict.fromkeys(("connection", "extraction", "mapping", "persistence"), 0.0)
        self.started = perf_counter()

    def end(self):
        self.current["total"] = perf_counter() - self.started
        self.samples.append(self.current)

    def report(self, engine, db_before, db_after, peak):
        timing = ", ".join(f"{key}={median(sample[key] for sample in self.samples)*1000:.1f} ms"
                           for key in self.samples[0])
        print(f"{engine} phase medians (five tracked requests): {timing}; "
              f"Python allocation peak={peak} bytes; process RSS high-water="
              f"{resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} KiB; SQLite {db_before} -> {db_after} bytes")
