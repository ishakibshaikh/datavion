"""Compare DV-202B input preparation with incremental decoding at the existing cap."""

import argparse
import gzip
import json
import platform
import tempfile
import tracemalloc
from pathlib import Path
from statistics import median
from time import perf_counter

from backend.canonical_scanner import SOURCE_BYTES, Source
from backend.config import Limits


def build_fixture(path: Path, size: int, compressed: bool) -> None:
    opener = gzip.open if compressed else open
    header = b"CREATE TABLE fixture(id int);\nCOPY fixture FROM stdin;\n"
    footer = b"\\.\nCREATE TABLE final(id int);\n"
    line = b"123456789012345\n"
    padding = size - len(header) - len(footer)
    count, remaining = divmod(padding, len(line))
    with opener(path, "wb") as stream:
        stream.write(header)
        while count:
            batch = min(count, 4096)
            stream.write(line * batch)
            count -= batch
        if remaining:
            stream.write(b"x" * (remaining - 1) + b"\n")
        stream.write(footer)


def legacy(stream, limits):
    data = bytearray()
    while len(data) <= SOURCE_BYTES:
        chunk = stream.read(min(64 << 10, SOURCE_BYTES + 1 - len(data)))
        if not chunk:
            break
        data.extend(chunk)
    text = data.decode("utf-8-sig")
    del data
    return Source(text, limits, None)


def incremental(stream, limits):
    return Source.from_binary(stream, limits, None)


def measure(path, compressed, reader, size):
    opener = gzip.open if compressed else open
    durations, peaks = [], []
    limits = Limits()
    for _ in range(3):
        tracemalloc.start()
        started = perf_counter()
        try:
            with opener(path, "rb") as stream:
                source = reader(stream, limits)
            durations.append(perf_counter() - started)
            peaks.append(tracemalloc.get_traced_memory()[1])
            assert len(source.text) == size
            del source
        finally:
            tracemalloc.stop()
    return {"median_seconds": round(median(durations), 6),
            "seconds_range": [round(min(durations), 6), round(max(durations), 6)],
            "median_mib_per_second": round(size / (1 << 20) / median(durations), 3),
            "median_python_peak_bytes": median(peaks)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mib", type=int, choices=(1, 8), default=1)
    args = parser.parse_args()
    size = args.mib << 20
    with tempfile.TemporaryDirectory() as folder:
        for compressed in (False, True):
            path = Path(folder) / ("fixture.sql.gz" if compressed else "fixture.sql")
            build_fixture(path, size, compressed)
            print(json.dumps({"platform": platform.platform(), "python": platform.python_version(),
                              "compressed": compressed, "decoded_bytes": size, "file_bytes": path.stat().st_size,
                              "baseline": measure(path, compressed, legacy, size),
                              "incremental": measure(path, compressed, incremental, size)}))


if __name__ == "__main__":
    main()
