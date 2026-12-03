"""Real Linux namespace and PostgreSQL archive checks; explicitly opt-in CI fixture.

No customer data or credentials. These tests must run on a host configured
with bubblewrap and pg_restore, not be silently treated as synthetic proofs.
"""

import io
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from backend import archive as archive_adapter
from backend.archive import archive_schema
from backend.archive_sandbox import ARCHIVE_ENV, isolated_archive_command
from backend.errors import ImportRejected, LimitExceeded
from backend.config import Limits
from backend.config import Configuration
from backend.main import create_app
from fastapi.testclient import TestClient


pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux archive isolation only")


def configured(tmp_path):
    archive = os.getenv("DV_NATIVE_ARCHIVE_FIXTURE")
    tool = os.getenv("DV_NATIVE_ARCHIVE_TOOL")
    bwrap = os.getenv("DV_NATIVE_ARCHIVE_SANDBOX")
    if not all((archive, tool, bwrap)):
        pytest.skip("Real archive isolation fixture/tool paths not configured")
    return Path(archive), Configuration(
        tmp_path, archive_tool=Path(tool), archive_sandbox=Path(bwrap),
    )


def test_real_pg_restore_is_schema_only_inside_linux_sandbox(tmp_path):
    archive, config = configured(tmp_path)
    output = io.BytesIO()
    archive_schema(archive, output, config)
    sql = output.getvalue()
    assert b"CREATE TABLE" in sql
    assert b"dv_archive_fixture" in sql
    assert b"never-copy-this-synthetic-data-row" not in sql
    assert b"INSERT INTO" not in sql
    assert b"COPY " not in sql


def test_real_namespace_blocks_host_files_and_loopback_network(tmp_path):
    archive, config = configured(tmp_path)
    # Probe the exact isolation options used by the native parser, replacing
    # only the final executable with the system Python inside the namespace.
    command = isolated_archive_command(archive, config)
    sandbox = command[:command.index("--")]
    denied = tmp_path / "host-secret-fixture"
    denied.write_text("not-readable-in-sandbox")

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        script = (
            "import os,socket,sys;"
            f"assert not os.path.exists({str(denied)!r});"
            "assert not os.path.exists('/etc/passwd');"
            "s=socket.socket();s.settimeout(1);"
            f"code=s.connect_ex(('127.0.0.1',{port}));"
            "s.close();"
            "sys.exit(0 if code else 17)"
        )
        completed = subprocess.run(
            sandbox + ["--", "/usr/bin/python3", "-c", script],
            env=ARCHIVE_ENV.copy(), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            check=False, timeout=15,
        )
    assert completed.returncode == 0, (
        f"Real sandbox denial probe failed (exit={completed.returncode}); "
        f"stderr tail={completed.stderr[-500:]!r}"
    )


@pytest.mark.parametrize(("script", "archive_seconds", "archive_bytes", "error"), [
    ("#!/bin/sh\nwhile :; do printf 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'; done\n", 5, 128, LimitExceeded),
    ("#!/bin/sh\nexec /bin/sleep 20\n", 1, 1024, LimitExceeded),
    ("#!/bin/sh\nprintf 'STARTED'\nexec /usr/bin/python3 -c 'bytearray(1 << 30)'\n", 5, 1024, ImportRejected),
])
def test_real_sandbox_enforces_output_time_and_address_space(
    tmp_path, script, archive_seconds, archive_bytes, error,
):
    archive, config = configured(tmp_path)
    fake_restore = tmp_path / "pg_restore"
    fake_restore.write_text(script)
    fake_restore.chmod(0o700)
    config.archive_tool = fake_restore
    config.limits = Limits(archive_seconds=archive_seconds, archive_bytes=archive_bytes)
    output = io.BytesIO()
    with pytest.raises(error):
        archive_schema(archive, output, config)
    if error is ImportRejected:
        assert b"STARTED" in output.getvalue(), "Memory-limit fixture did not execute"


def test_real_pg_restore_rejects_malformed_binary_archive(tmp_path):
    _, config = configured(tmp_path)
    malformed = tmp_path / "malformed.dump"
    malformed.write_bytes(b"PGDMP" + b"malformed-native-archive")
    with pytest.raises(ImportRejected, match="Archive could not be read"):
        archive_schema(malformed, io.BytesIO(), config)


@pytest.mark.parametrize(("env_name", "filename"), [
    ("DV_NATIVE_ARCHIVE_FIXTURE", "synthetic.dump"),
    ("DV_NATIVE_ARCHIVE_TAR_FIXTURE", "synthetic.tar"),
])
def test_real_native_archive_upload_api_persists_only_schema(tmp_path, env_name, filename):
    _, config = configured(tmp_path)
    archive = os.getenv(env_name)
    if not archive:
        pytest.skip("Native archive fixture not configured")
    with TestClient(create_app(config), base_url="http://127.0.0.1") as client:
        response = client.post("/api/import", files={
            "file": (filename, Path(archive).read_bytes()),
        })
        assert response.status_code == 200, response.text[:500]
        project = response.json()
        assert any("dv_archive_fixture" in obj.get("name", "") for obj in project["objects"])
        assert "never-copy-this-synthetic-data-row" not in response.text
        assert client.get("/api/projects/" + project["id"]).json() == project


def test_native_sandbox_timeout_terminates_descendant_processes(tmp_path):
    archive, config = configured(tmp_path)
    fake_restore = tmp_path / "pg_restore"
    marker = "8.357919"
    fake_restore.write_text(f"#!/bin/sh\nprintf STARTED\n/bin/sleep {marker} &\nwait\n")
    fake_restore.chmod(0o700)
    config.archive_tool = fake_restore
    config.limits = Limits(archive_seconds=1)
    output = io.BytesIO()
    start = time.monotonic()
    with pytest.raises(LimitExceeded, match="time limit"):
        archive_schema(archive, output, config)
    elapsed = time.monotonic() - start
    assert b"STARTED" in output.getvalue()
    assert elapsed < 4, "Native child held stdout open after timeout"

    def descendants():
        found = []
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            try:
                command = (entry / "cmdline").read_bytes()
            except (OSError, PermissionError):
                continue
            if b"/bin/sleep" in command and marker.encode() in command:
                found.append(int(entry.name))
        return found

    leaked = []
    for _ in range(15):
        leaked = descendants()
        if not leaked:
            break
        time.sleep(0.1)
    assert not leaked, f"Sandbox descendants survived native timeout: {leaked}"


def test_real_tracked_archive_cancel_aborts_without_persistence(tmp_path, monkeypatch):
    archive, config = configured(tmp_path)
    fake_restore = tmp_path / "pg_restore"
    fake_restore.write_text("#!/bin/sh\nprintf STARTED\nexec /bin/sleep 15\n")
    fake_restore.chmod(0o700)
    config.archive_tool = fake_restore
    started, release = Event(), Event()
    original_checkpoint = archive_adapter.checkpoint

    def paused_checkpoint():
        started.set()
        assert release.wait(8), "Cancellation fixture never released"
        original_checkpoint()

    monkeypatch.setattr(archive_adapter, "checkpoint", paused_checkpoint)
    with TestClient(create_app(config), base_url="http://127.0.0.1") as client:
        job_id = client.post("/api/import-jobs").json()["id"]
        uri = "/api/import-jobs/" + job_id
        with ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(
                client.post, "/api/import", params={"job_id": job_id},
                files={"file": ("synthetic.dump", archive.read_bytes())},
            )
            try:
                assert started.wait(8), "Native archive processing never reached a checkpoint"
                response = client.delete(uri)
                assert response.status_code == 200, response.text
                assert response.json()["state"] in {"cancelling", "cancelled"}
            finally:
                release.set()
            cancelled = pending.result(timeout=12)
        assert cancelled.status_code == 409, cancelled.text
        assert client.get(uri).json()["state"] == "cancelled"
        assert client.get("/api/projects").json() == []
