"""Fail-closed Linux native archive sandbox command construction.

This planner does not establish that the host permits user namespaces. Runtime
execution and OS-level isolation must be verified with real disposable archives
before native import is considered supported. No upload SQL is executed.
"""

import os
import sys
from pathlib import Path

from .config import Configuration
from .errors import ImportRejected

SANDBOX_ARCHIVE = "/sandbox/input.archive"
SANDBOX_RESTORE = "/sandbox/pg_restore"
SANDBOX_PRLIMIT = "/usr/bin/prlimit"


def isolated_archive_command(path: Path, config: Configuration) -> list[str]:
    """Return fixed bubblewrap/prlimit arguments; reject unsandboxed execution."""
    launcher, tool = config.archive_sandbox, config.archive_tool
    if launcher is None or tool is None:
        raise ImportRejected("Native archive conversion requires configured OS isolation.")
    if os.name != "posix" or not sys.platform.startswith("linux"):
        raise ImportRejected("Native archive sandbox is supported only on Linux.")
    if not launcher.is_absolute() or launcher.name != "bwrap":
        raise ImportRejected("Invalid native archive sandbox configuration.")
    if not tool.is_absolute() or tool.name != "pg_restore":
        raise ImportRejected("Invalid native archive tool configuration.")
    if not path.is_absolute() or not path.is_file() or path.is_symlink():
        raise ImportRejected("Archive staging file is unavailable.")
    if not launcher.is_file() or not tool.is_file() or not Path(SANDBOX_PRLIMIT).is_file():
        raise ImportRejected("Native archive sandbox dependencies are unavailable.")
    if launcher.is_symlink() or tool.is_symlink():
        raise ImportRejected("Native archive sandbox binaries must be regular files.")

    # Explicit read-only system roots supply the dynamic loader and libraries.
    # No /home, repository, user configuration, credentials or network mounts.
    roots = [root for root in ("/usr", "/bin", "/lib", "/lib64") if Path(root).is_dir()]
    # The parent starts a private process session; keep sandbox descendants in
    # that process group so cancellation can kill the complete tree.
    command = [str(launcher), "--unshare-all", "--die-with-parent",
               "--clearenv", "--setenv", "PATH", "/usr/bin:/bin",
               "--setenv", "HOME", "/nonexistent", "--setenv", "LC_ALL", "C"]
    for root in roots:
        command += ["--ro-bind", root, root]
    command += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
                "--dir", "/sandbox",
                "--ro-bind", str(tool), SANDBOX_RESTORE,
                "--ro-bind", str(path), SANDBOX_ARCHIVE,
                "--chdir", "/tmp",
                "--", SANDBOX_PRLIMIT,
                f"--as={512 << 20}",
                f"--cpu={max(1, config.limits.archive_seconds)}",
                "--nofile=64",
                "--", SANDBOX_RESTORE,
                "--schema-only", "--no-owner", "--no-privileges",
                "--file=-", SANDBOX_ARCHIVE]
    return command


ARCHIVE_ENV = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "LC_ALL": "C"}
