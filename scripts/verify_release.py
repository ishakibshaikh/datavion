"""Run V1.0 storage and API compatibility checks against the built release."""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SPEC = "import json; from backend.main import app; print(json.dumps(app.openapi(), sort_keys=True))"
SEED = (
    "import json; from fastapi.testclient import TestClient; from backend.main import app; "
    "c=TestClient(app, base_url='http://127.0.0.1'); "
    "r=c.post('/api/sample'); r.raise_for_status(); print(json.dumps(r.json()))"
)
READ = (
    "import json,sys; from fastapi.testclient import TestClient; from backend.main import app; "
    "r=TestClient(app, base_url='http://127.0.0.1').get('/api/projects/'+sys.argv[1]); "
    "r.raise_for_status(); print(json.dumps(r.json()))"
)


def environment(workspace):
    return {**os.environ, "DATAVION_DATA": str(workspace), "ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": ""}


def isolated_command(source, workspace, code, *args):
    process = subprocess.run(
        [sys.executable, "-c", code, *args], cwd=source, env=environment(workspace),
        check=True, capture_output=True, text=True, timeout=30,
    )
    return json.loads(process.stdout)


def request(base, path, *, method="GET", data=None, content_type="application/json", expected=200):
    req = Request(base + path, method=method, data=data, headers={"Content-Type": content_type})
    try:
        response = urlopen(req, timeout=5)
    except HTTPError as error:
        response = error
    with response:
        assert response.status == expected, (path, response.status, expected)
        return json.load(response) if "application/json" in response.headers.get("Content-Type", "") else response.read()


@contextmanager
def running_application(workspace):
    with socket.socket() as port_probe:
        port_probe.bind(("127.0.0.1", 0))
        port = port_probe.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1",
             "--port", str(port), "--no-proxy-headers"],
            cwd=ROOT, env=environment(workspace), stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 10
            while proc.poll() is None and time.monotonic() < deadline:
                try:
                    assert request(base, "/api/health") == {"status": "ok", "ai": False}
                    break
                except URLError:
                    time.sleep(0.05)
            else:
                log.seek(0)
                raise RuntimeError(f"Loopback startup failed: {log.read(4096).decode(errors='replace')}")
            yield base
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)


def compare_contract(legacy, base, current):
    assert current["info"]["version"] == "1.1.0"
    assert base["info"]["version"] == legacy["info"]["version"] == "1.0.0"
    normalized = {**current, "info": {**current["info"], "version": base["info"]["version"]}}
    assert normalized == base

    def operations(document):
        return {(path, method): config["operationId"] for path, methods in document["paths"].items()
                for method, config in methods.items()}

    assert operations(legacy) == operations(current)
    old_schemas = legacy["components"]["schemas"]
    new_schemas = current["components"]["schemas"]
    return sorted(key for key in old_schemas.keys() | new_schemas.keys()
                  if old_schemas.get(key) != new_schemas.get(key))


def verify_downloads(base, project):
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        context = browser.new_context(accept_downloads=True)
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base + "/") else route.abort())
        page = context.new_page()
        page.goto(base)
        page.get_by_role("combobox", name="Project").select_option(project["id"])
        expect(page.get_by_role("heading", name=project["name"], exact=True)).to_be_visible()
        page.get_by_role("button", name="Documentation").click()
        with page.expect_download() as md:
            page.get_by_role("button", name="Download Markdown").click()
        assert "bookings.flights" in md.value.path().read_text(encoding="utf-8")
        with page.expect_download() as data:
            page.get_by_role("button", name="Download JSON").click()
        assert json.loads(data.value.path().read_text(encoding="utf-8")) == project
        context.close()


def verify(legacy_source, base_source):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        workspace = root / "workspace"
        legacy = isolated_command(legacy_source, root / "legacy-spec", SPEC)
        base_spec = isolated_command(base_source, root / "base-spec", SPEC)
        old_project = isolated_command(legacy_source, workspace, SEED)
        backup = root / "v100-backup.sqlite"
        shutil.copy2(workspace / "projects.sqlite", backup)
        path = "/api/projects/" + old_project["id"]
        with running_application(workspace) as base:
            spec = request(base, "/openapi.json")
            schema_changes = compare_contract(legacy, base_spec, spec)
            assert b"Swagger UI" in request(base, "/docs")
            page = request(base, "/").decode()
            assets = re.findall(r'["\'](/assets/[^"\']+)["\']', page)
            assert any(asset.endswith(".js") for asset in assets) and any(asset.endswith(".css") for asset in assets)
            assert all(request(base, asset) for asset in assets)
            assert any(project["id"] == old_project["id"] for project in request(base, "/api/projects"))
            assert request(base, path) == old_project
            assert {r["object"]: r["distance"] for r in request(base, path + "/impact?object=bookings.flights")}["bookings.baggage"] == 2
            answer = request(base, path + "/ask", method="POST", data=b'{"question":"flights"}')
            assert answer["mode"] == "Local evidence search"
            assert answer["evidence"] and {i["id"] for i in answer["evidence"]} <= {o["id"] for o in old_project["objects"]}
            body = (b'--dv106\r\nContent-Disposition: form-data; name="file"; filename="broken.sql"\r\n\r\n'
                    b'CREATE TABLE broken (\r\n--dv106--\r\n')
            error = request(base, "/api/import", method="POST", data=body,
                            content_type="multipart/form-data; boundary=dv106", expected=422)
            assert error["detail"] and request(base, path) == old_project
            assert len(request(base, "/api/projects")) == 1
            verify_downloads(base, old_project)

        with running_application(workspace) as base:
            assert request(base, path) == old_project
            assert request(base, path, method="DELETE") == {"deleted": True}
            assert request(base, path, expected=404)["detail"] == "Project not found"
            assert request(base, "/api/projects") == []

        restored = root / "restored"
        restored.mkdir()
        shutil.copy2(backup, restored / "projects.sqlite")
        assert isolated_command(legacy_source, restored, READ, old_project["id"]) == old_project

        print(json.dumps({
            "release_version": spec["info"]["version"], "api_paths": len(spec["paths"]),
            "base_openapi_changes": ["info.version"], "v1.0_schema_changes": schema_changes,
            "legacy_inventory": len(old_project["objects"]), "legacy_edges": len(old_project["edges"]),
            "legacy_rules": len(old_project["rules"]), "restart_restore_and_legacy_browser_exports": "passed",
        }, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("legacy", type=Path)
    parser.add_argument("base", type=Path)
    args = parser.parse_args()
    verify(args.legacy.resolve(), args.base.resolve())
