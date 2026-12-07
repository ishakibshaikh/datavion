"""The offline product acceptance command must never touch operator workspaces."""
from __future__ import annotations

import json
import os
import subprocess
import sys


def test_local_acceptance_cli_is_disposable_and_offline(tmp_path):
    configured = tmp_path / "real-operator-workspace-must-not-be-created"
    env = os.environ.copy()
    env["DATAVION_DATA"] = str(configured)
    # A real secure workspace's environment must not be used by the smoke test.
    env["DATAVION_AUTH_REQUIRED"] = "1"
    env.pop("DATAVION_BOOTSTRAP_TOKEN", None)
    env["OPENAI_API_KEY"] = ""
    env["ANTHROPIC_API_KEY"] = ""
    result = subprocess.run(
        [sys.executable, "-m", "scripts.local_acceptance"],
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    assert result.returncode == 0, (
        "Synthetic acceptance failed: " + result.stdout[-1000:]
    )
    output = json.loads(result.stdout)
    assert output["status"] == "passed"
    assert output["count"] == 8
    assert "restored_workspace_isolation" in output["checks"]
    assert not configured.exists()
