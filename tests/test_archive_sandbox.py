"""DV-202S archive sandbox policy and command-construction regressions.

These synthetic tests validate the command contract, NOT actual namespace,
filesystem, CPU/memory isolation, or pg_restore compatibility on a host.
"""

from pathlib import Path

import pytest

from backend import archive_sandbox, security
from backend.config import Configuration, Limits
from backend.errors import ImportRejected


def fixture(tmp_path, monkeypatch):
    launcher = tmp_path / "bwrap"
    tool = tmp_path / "pg_restore"
    prlimit = tmp_path / "prlimit"
    archive = tmp_path / "upload"
    for path in (launcher, tool, prlimit, archive):
        path.write_bytes(b"synthetic only")
    monkeypatch.setattr(archive_sandbox, "SANDBOX_PRLIMIT", str(prlimit))
    return archive, Configuration(
        tmp_path, archive_tool=tool, archive_sandbox=launcher,
        limits=Limits(archive_seconds=7),
    )


def test_archive_plan_is_namespaced_readonly_and_resource_bounded(tmp_path, monkeypatch):
    archive, config = fixture(tmp_path, monkeypatch)
    command = archive_sandbox.isolated_archive_command(archive, config)
    assert command[0] == str(config.archive_sandbox)
    for required in ("--unshare-all", "--die-with-parent",
                     "--clearenv", "--ro-bind", "--proc", "--dev", "--tmpfs", "--chdir"):
        assert required in command
    assert ("--ro-bind", str(archive), "/sandbox/input.archive") == tuple(
        command[command.index(str(archive)) - 1:command.index(str(archive)) + 2]
    )
    assert ("--ro-bind", str(config.archive_tool), "/sandbox/pg_restore") == tuple(
        command[command.index(str(config.archive_tool)) - 1:command.index(str(config.archive_tool)) + 2]
    )
    assert "--as=536870912" in command and "--cpu=7" in command and "--nofile=64" in command
    assert command[-5:] == ["--schema-only", "--no-owner", "--no-privileges",
                            "--file=-", "/sandbox/input.archive"]
    assert "--new-session" not in command
    assert "--bind" not in command and "--share-net" not in command
    assert "/home" not in command and "--bind" not in command
    assert archive_sandbox.ARCHIVE_ENV == {
        "PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "LC_ALL": "C",
    }


def test_absent_sandbox_or_tool_fails_closed(tmp_path, monkeypatch):
    archive, config = fixture(tmp_path, monkeypatch)
    config.archive_sandbox = None
    with pytest.raises(ImportRejected, match="requires configured OS isolation"):
        archive_sandbox.isolated_archive_command(archive, config)
    config.archive_sandbox = tmp_path / "bwrap"
    config.archive_tool = None
    with pytest.raises(ImportRejected, match="requires configured OS isolation"):
        archive_sandbox.isolated_archive_command(archive, config)


def test_bad_launcher_and_unavailable_dependencies_fail_closed(tmp_path, monkeypatch):
    archive, config = fixture(tmp_path, monkeypatch)
    config.archive_sandbox = tmp_path / "not-bwrap"
    with pytest.raises(ImportRejected, match="Invalid native archive sandbox configuration"):
        archive_sandbox.isolated_archive_command(archive, config)
    config.archive_sandbox = tmp_path / "bwrap"
    config.archive_sandbox.unlink()
    with pytest.raises(ImportRejected, match="dependencies are unavailable"):
        archive_sandbox.isolated_archive_command(archive, config)


def test_archive_staging_symlink_is_rejected(tmp_path, monkeypatch):
    archive, config = fixture(tmp_path, monkeypatch)
    symlink = tmp_path / "upload-link"
    symlink.symlink_to(archive)
    with pytest.raises(ImportRejected, match="staging file"):
        archive_sandbox.isolated_archive_command(symlink, config)


@pytest.mark.parametrize("value", ["bwrap", "../bwrap", "/bin/sh", ""])
def test_sandbox_configuration_rejects_unapproved_paths(value):
    if value:
        with pytest.raises(RuntimeError, match="DATAVION_BWRAP"):
            security.archive_sandbox_executable(value)
    else:
        assert security.archive_sandbox_executable(value) is None


def test_absolute_bwrap_configuration_is_explicit():
    assert security.archive_sandbox_executable("/usr/bin/bwrap") == Path("/usr/bin/bwrap")


def test_unsupported_os_rejects_native_archive(tmp_path, monkeypatch):
    archive, config = fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(archive_sandbox.sys, "platform", "win32")
    with pytest.raises(ImportRejected, match="supported only on Linux"):
        archive_sandbox.isolated_archive_command(archive, config)


def test_archive_cancellation_checkpoint_kills_native_sandbox(tmp_path, monkeypatch):
    import io
    from types import SimpleNamespace

    from backend import archive
    from backend.errors import ImportCancelled

    tool = tmp_path / "pg_restore"
    file = tmp_path / "input.dump"
    file.write_bytes(b"PGDMP")
    process = SimpleNamespace(stdout=io.BytesIO(b"CREATE TABLE x(id integer);"),
                              code=None, killed=False)

    def wait(timeout=None):
        process.code = 0
        return 0

    process.poll = lambda: process.code
    process.wait = wait
    process.kill = lambda: setattr(process, "killed", True)
    monkeypatch.setattr(archive, "isolated_archive_command", lambda *_: ["sandbox", "pg_restore"])
    monkeypatch.setattr(archive.subprocess, "Popen", lambda *_args, **_kwargs: process)

    def cancel():
        raise ImportCancelled("Import was cancelled.")

    monkeypatch.setattr(archive, "checkpoint", cancel)
    with pytest.raises(ImportCancelled, match="cancelled"):
        archive.archive_schema(file, io.BytesIO(), Configuration(tmp_path, archive_tool=tool))
    assert process.killed
    assert process.stdout.closed


def test_archive_cancellation_terminates_full_process_group(tmp_path, monkeypatch):
    import io
    import signal
    from types import SimpleNamespace

    from backend import archive
    from backend.errors import ImportCancelled

    source = tmp_path / "fixture.dump"
    source.write_bytes(b"PGDMP")
    fake = SimpleNamespace(stdout=io.BytesIO(b"CREATE TABLE a(id int);"), code=None, pid=48151)
    fake.poll = lambda: fake.code
    fake.wait = lambda timeout=None: setattr(fake, "code", 0) or 0
    fake.kill = lambda: pytest.fail("Killed only the launcher instead of its process group")
    monkeypatch.setattr(archive, "isolated_archive_command", lambda *_: ["bwrap", "--"])
    monkeypatch.setattr(archive.subprocess, "Popen", lambda *_a, **_k: fake)
    killed = []
    monkeypatch.setattr(archive.os, "killpg", lambda pid, signum: killed.append((pid, signum)))

    def cancelled():
        raise ImportCancelled("Import was cancelled.")
    monkeypatch.setattr(archive, "checkpoint", cancelled)
    with pytest.raises(ImportCancelled):
        archive.archive_schema(source, io.BytesIO(), Configuration(tmp_path, archive_tool=tmp_path / "pg_restore"))
    assert killed == [(48151, signal.SIGKILL)]
    assert fake.stdout.closed
