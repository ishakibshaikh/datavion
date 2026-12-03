"""Measure a synthetic 9 MiB canonical COPY upload through the real ASGI app."""

import argparse
import gzip
import json
import os
import platform
import tempfile
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from threading import Barrier, Event
from time import perf_counter

from fastapi.testclient import TestClient

from backend.config import Configuration
from backend.main import create_app

HEADER = b"CREATE TABLE fixture(id text);\nCOPY fixture FROM stdin;\n"
FOOTER = b"\\.\nALTER TABLE fixture ADD CONSTRAINT fixture_check CHECK (id <> '');\n"
ROW = b"x" * 4095 + b"\n"


def temporary_bytes(directory: Path) -> int:
    entries = {}
    for path in Path("/proc/self/fd").iterdir():
        try:
            target = os.readlink(path)
            if target.startswith(str(directory) + "/"):
                info = path.stat()
                entries[(info.st_dev, info.st_ino)] = info.st_size
        except FileNotFoundError:
            continue
    for path in directory.rglob("*"):
        if path.is_file():
            info = path.stat()
            entries[(info.st_dev, info.st_ino)] = info.st_size
    return sum(entries.values())


def measure_overlap(raw: bytes) -> None:
    """Hold two real requests at staging and observe their combined footprint."""
    arrived = Barrier(2)
    sampled = Event()
    release = Event()
    readings = []
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)
        staging = path / "tmp"
        staging.mkdir()
        app = create_app(Configuration(path / "storage"))
        service = app.state.services.ingestion
        reader = service.read

        def measure_read(*args, **kwargs):
            index = arrived.wait(timeout=15)
            if index == 0:
                readings.append(temporary_bytes(staging))
                sampled.set()
            assert release.wait(15)
            return reader(*args, **kwargs)

        def submit(client):
            return client.post("/api/import", params={"dialect": "postgresql"},
                               files={"file": ("overlap.sql", raw)})

        service.read = measure_read
        previous = tempfile.tempdir
        tempfile.tempdir = str(staging)
        try:
            with TestClient(app, base_url="http://127.0.0.1") as client, ThreadPoolExecutor(max_workers=2) as workers:
                uploads = [workers.submit(submit, client) for _ in range(2)]
                try:
                    assert sampled.wait(15)
                    throttle = submit(client)
                    assert throttle.status_code == 503
                finally:
                    release.set()
                assert all(upload.result(timeout=20).status_code == 200 for upload in uploads)
                assert len(client.get("/api/projects").json()) == 2
            assert temporary_bytes(staging) == 0
        finally:
            tempfile.tempdir = previous
    print(json.dumps({"mode": "two-import overlap", "decoded_bytes_per_import": len(raw),
                      "observed_temp_bytes": readings[0], "third_import_status": throttle.status_code}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gzip", action="store_true")
    parser.add_argument("--mib", type=int, choices=(8, 9, 32, 128), default=9)
    parser.add_argument("--schema", action="store_true")
    parser.add_argument("--insert", choices=("postgresql", "mysql"))
    parser.add_argument("--mixed", action="store_true")
    parser.add_argument("--concurrent", action="store_true")
    args = parser.parse_args()
    import resource

    rows = args.mib * 256
    if args.schema:
        raw = b"CREATE TABLE t0(id int PRIMARY KEY);\n" + b"".join(
            f"CREATE TABLE t{i}(id int PRIMARY KEY, prior int REFERENCES t{i - 1}(id));\n".encode()
            for i in range(1, 300)
        )
    elif args.insert:
        item = b"('" + b"x" * 4090 + b";'),\n"
        raw = b"CREATE TABLE fixture(id text);\nINSERT INTO fixture VALUES " + item * (rows - 1)
        raw += item[:-2] + b";\nALTER TABLE fixture ADD CONSTRAINT fixture_check CHECK (id <> '');\n"
    elif args.mixed:
        routine = b"CREATE FUNCTION sample() RETURNS text AS $SELECT 'INSERT INTO fixture VALUES (1);'$ LANGUAGE sql;\n"
        raw = routine + HEADER + ROW * rows + FOOTER
    else:
        raw = HEADER + ROW * rows + FOOTER
    if args.concurrent:
        measure_overlap(raw)
        return
    wire = gzip.compress(raw, mtime=0) if args.gzip else raw
    filename = ("schema" if args.schema else args.insert or ("mixed" if args.mixed else "copy")) + (".sql.gz" if args.gzip else ".sql")
    samples, peaks, stages, stored = [], [], [], []
    with tempfile.TemporaryDirectory() as root:
        root_path = Path(root)
        for run in range(3):
            staging = root_path / f"tmp-{run}"
            staging.mkdir()
            storage = root_path / f"db-{run}"
            app = create_app(Configuration(storage))
            service = app.state.services.ingestion
            reader = service.read
            local_peak = 0

            def measured_read(*args, **kwargs):
                nonlocal local_peak
                # Both the request spool and completed private staging file
                # can be present immediately before source analysis.
                local_peak = max(local_peak, temporary_bytes(staging))
                return reader(*args, **kwargs)

            service.read = measured_read
            previous = tempfile.tempdir
            tempfile.tempdir = str(staging)
            try:
                with TestClient(app, base_url="http://127.0.0.1") as client:
                    tracemalloc.start()
                    started = perf_counter()
                    try:
                        response = client.post("/api/import", params={"dialect": args.insert or "postgresql"},
                                               files={"file": (filename, wire)})
                        samples.append(perf_counter() - started)
                        peaks.append(tracemalloc.get_traced_memory()[1])
                    finally:
                        tracemalloc.stop()
                    assert response.status_code == 200, response.text[:200]
                    project = response.json()
                    if args.schema:
                        assert len(project["objects"]) == 300 and len(project["edges"]) == 299
                    else:
                        table = next(obj for obj in project["objects"] if obj["kind"] == "table")
                        assert table["constraints"][0]["kind"] == "check"
                    assert client.get("/api/projects/" + project["id"]).status_code == 200
                assert temporary_bytes(staging) == 0
            finally:
                tempfile.tempdir = previous
            stored.append((storage / "projects.sqlite").stat().st_size)
            stages.append(local_peak)
    print(json.dumps({"mode": filename, "platform": platform.platform(), "python": platform.python_version(),
                      "decoded_bytes": len(raw), "upload_bytes": len(wire), "rows": 0 if args.schema else rows,
                      "median_seconds": round(median(samples), 4), "range_seconds": [min(samples), max(samples)],
                      "median_mib_per_second": round(len(raw) / (1 << 20) / median(samples), 3),
                      "peak_python_bytes": max(peaks), "rss_high_water_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      "temporary_bytes_before_parse": max(stages), "sqlite_file_bytes": max(stored),
                      "objects": len(project["objects"]), "dependencies": len(project["edges"]),
                      "metadata_json_bytes": len(json.dumps(project).encode())}))


if __name__ == "__main__":
    main()
