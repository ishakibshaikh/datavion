"""Isolate the server RSS from a file-streaming HTTP client at 128 MiB."""

import json
import multiprocessing
import socket
import tempfile
import tracemalloc
from pathlib import Path
from statistics import median
from threading import Thread
from time import perf_counter

import httpx
import uvicorn

from backend.config import Configuration
from backend.main import create_app
from scripts.canonical_copy_workload import FOOTER, HEADER, ROW, temporary_bytes


def serve(channel, root):
    import resource

    workspace = Path(root)
    staging = workspace / "staging"
    staging.mkdir()
    tempfile.tempdir = str(staging)
    app = create_app(Configuration(workspace / "storage"))
    service = app.state.services.ingestion
    reader = service.read
    staged = 0

    def inspect_staging(*args, **kwargs):
        nonlocal staged
        staged = temporary_bytes(staging)
        return reader(*args, **kwargs)

    service.read = inspect_staging
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

        class ReadyServer(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets=sockets)
                tracemalloc.start()
                channel.send(port)

        server = ReadyServer(uvicorn.Config(app, log_level="error"))

        def stop():
            try:
                channel.recv()
            except EOFError:
                pass
            finally:
                server.should_exit = True

        Thread(target=stop, daemon=True).start()
        server.run(sockets=[listener])
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        channel.send({
            "server_peak_python_bytes": peak,
            "server_rss_high_water_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "temporary_bytes_before_parse": staged,
            "temporary_bytes_after_response": temporary_bytes(staging),
            "sqlite_file_bytes": (workspace / "storage" / "projects.sqlite").stat().st_size,
        })


def main():
    context = multiprocessing.get_context("spawn")
    samples = []
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        fixture = root / "fixture.sql"
        with fixture.open("wb") as output:
            output.write(HEADER)
            for _ in range(512):
                output.write(ROW * 64)
            output.write(FOOTER)
        fixture_size = fixture.stat().st_size
        for index in range(3):
            run = root / str(index)
            run.mkdir()
            parent, child = context.Pipe()
            process = context.Process(target=serve, args=(child, run))
            process.start()
            child.close()
            try:
                assert parent.poll(15), "Isolated ASGI server did not start."
                port = parent.recv()
                with fixture.open("rb") as data, httpx.Client(
                    base_url=f"http://127.0.0.1:{port}", timeout=90, trust_env=False,
                ) as client:
                    started = perf_counter()
                    response = client.post("/api/import", params={"dialect": "postgresql"},
                                           files={"file": ("fixture.sql", data)})
                    elapsed = perf_counter() - started
                    assert response.status_code == 200, response.text[:200]
                    project = response.json()
                    assert project["objects"][0]["constraints"][0]["kind"] == "check"
                parent.send("stop")
                assert parent.poll(15), "Isolated server did not return measurements."
                sample = parent.recv()
                assert sample["temporary_bytes_after_response"] == 0
                samples.append({**sample, "seconds": elapsed})
            finally:
                parent.close()
                process.join(timeout=5)
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=5)
            assert process.exitcode == 0
    print(json.dumps({"decoded_bytes": fixture_size, "samples": samples, "median_seconds": median(
        item["seconds"] for item in samples), "median_mib_per_second": 128 / median(item["seconds"] for item in samples)}))


if __name__ == "__main__":
    main()
