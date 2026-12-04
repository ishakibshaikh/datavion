"""Serve the production bundle on loopback and isolate each browser workspace."""

import os
import re
import socket
from pathlib import Path
from threading import Event, Thread

import pytest
import uvicorn
from playwright.sync_api import sync_playwright


@pytest.fixture(scope="session")
def chromium():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def base_url(application):
    bundle = Path(__file__).resolve().parents[2] / "frontend" / "dist" / "index.html"
    if not bundle.is_file():
        pytest.fail("Build frontend with npm ci and npm run build before browser tests")

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        ready = Event()

        class ReadyServer(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets=sockets)
                ready.set()

        server = ReadyServer(uvicorn.Config(application, log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            if not ready.wait(timeout=10) or not server.started:
                pytest.fail("Loopback test server did not start")
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            if thread.is_alive():
                pytest.fail("Loopback test server did not stop")


CALL_REPORT = pytest.StashKey[pytest.TestReport]()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if report.when == "call":
        item.stash[CALL_REPORT] = report
    return report


@pytest.fixture
def page(chromium, base_url, request):
    context = chromium.new_context(base_url=base_url, accept_downloads=True)
    context.route("**/*", lambda route: (
        route.continue_() if route.request.url.startswith(base_url + "/") else route.abort()
    ))
    context.set_default_timeout(5000)
    artifacts = os.getenv("DATAVION_BROWSER_ARTIFACT_DIR")
    try:
        if artifacts:
            context.tracing.start(screenshots=True, snapshots=True, sources=False)
        page = context.new_page()
        yield page
        if artifacts:
            report = request.node.stash.get(CALL_REPORT, None)
            if report is not None and report.failed:
                directory = Path(artifacts)
                directory.mkdir(parents=True, exist_ok=True)
                name = re.sub(r"[^A-Za-z0-9_.-]", "_", request.node.name)
                context.tracing.stop(path=directory / f"{name}.zip")
            else:
                context.tracing.stop()
    finally:
        context.close()


@pytest.fixture
def secure_page(chromium, tmp_path):
    """Real production UI against a separately isolated secure V6 app."""
    from backend.config import Configuration
    from backend.main import create_app

    bundle = Path(__file__).resolve().parents[2] / "frontend" / "dist" / "index.html"
    if not bundle.is_file():
        pytest.fail("Build frontend before V6 secure browser tests")
    app = create_app(Configuration(
        tmp_path / "secure-browser", auth_required=True,
        bootstrap_token="synthetic-v6-bootstrap-token-for-ci-only-000000000000"))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1",0))
        port=listener.getsockname()[1]
        ready=Event()
        class ReadyServer(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets=sockets)
                ready.set()
        server=ReadyServer(uvicorn.Config(app,log_level="warning"))
        thread=Thread(target=server.run,kwargs={"sockets":[listener]},daemon=True)
        thread.start()
        if not ready.wait(timeout=10) or not server.started:
            pytest.fail("V6 secure loopback server did not start")
        base=f"http://127.0.0.1:{port}"
        context=chromium.new_context(base_url=base)
        context.route("**/*",lambda route: (
            route.continue_() if route.request.url.startswith(base + "/") else route.abort()))
        context.set_default_timeout(5000)
        try:
            page=context.new_page()
            yield page
        finally:
            context.close()
            server.should_exit=True
            thread.join(timeout=10)
            if thread.is_alive():
                pytest.fail("V6 secure server did not stop")
