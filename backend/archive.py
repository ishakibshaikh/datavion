"""Opt-in, bounded native PostgreSQL schema extraction."""

import os
import signal
import subprocess
import time
from pathlib import Path
from threading import Thread
from typing import BinaryIO

from .archive_sandbox import ARCHIVE_ENV, isolated_archive_command
from .config import Configuration
from .errors import ImportRejected, LimitExceeded
from .import_jobs import checkpoint


def archive_schema(path: Path, output: BinaryIO, config: Configuration) -> None:
    tool = config.archive_tool
    if tool is None:
        raise ImportRejected("Archive imports are disabled. Configure pg_restore or export schema-only SQL.")
    limits = config.limits
    # Fail closed before starting any native parser on an untrusted archive.
    command = isolated_archive_command(path, config)
    try:
        process = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, shell=False,
            env=ARCHIVE_ENV.copy(), start_new_session=True,
        )
    except OSError:
        raise ImportRejected("Could not start the configured archive tool.") from None
    failures = []

    def copy_output():
        total = 0
        try:
            while chunk := process.stdout.read1(64 * 1024):
                total += len(chunk)
                if total > limits.archive_bytes:
                    raise LimitExceeded("Archive schema output exceeds the byte limit.")
                output.write(chunk)
        except LimitExceeded as error:
            failures.append(error)
        except Exception:
            failures.append(ImportRejected("Could not read archive schema output."))

    reader = Thread(target=copy_output, daemon=True)
    expires = time.monotonic() + limits.archive_seconds
    try:
        reader.start()
        while reader.is_alive():
            checkpoint()
            remaining = expires - time.monotonic()
            if remaining <= 0:
                raise LimitExceeded("Archive schema extraction exceeded the time limit.")
            reader.join(min(0.1, remaining))
        checkpoint()
        if failures:
            raise failures[0]
        while True:
            checkpoint()
            remaining = expires - time.monotonic()
            if remaining <= 0:
                raise LimitExceeded("Archive schema extraction exceeded the time limit.")
            try:
                result = process.wait(timeout=min(0.1, remaining))
                break
            except subprocess.TimeoutExpired:
                # The process has not exited. Check cancellation and wall time.
                continue
        if result:
            raise ImportRejected("Archive could not be read. Check its format and tool version.")
    finally:
        if process.poll() is None:
            # Popen(start_new_session=True) owns a dedicated process group.
            # Kill its entire group, not just bwrap: a child holding stdout
            # open would otherwise keep the reader thread blocked on join().
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except (AttributeError, OSError):
                # Mock processes have no pid; on platforms without killpg the
                # sandbox never launches because command validation fails.
                process.kill()
            process.wait()
        if reader.ident is not None:
            reader.join(timeout=2)
            if reader.is_alive():
                # Never acknowledge cancellation or commit while output
                # draining is still running; retain a bounded shutdown wait.
                raise ImportRejected("Native archive cleanup could not be confirmed.")
        process.stdout.close()


