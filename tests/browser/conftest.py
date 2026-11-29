"""Serve the production bundle on loopback and isolate each browser workspace."""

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

        server = ReadyServer(uvicorn.Config(application.app, log_level="warning"))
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


@pytest.fixture
def page(chromium, base_url):
    context = chromium.new_context(base_url=base_url, accept_downloads=True)
    context.route("**/*", lambda route: (
        route.continue_() if route.request.url.startswith(base_url + "/") else route.abort()
    ))
    context.set_default_timeout(5000)
    try:
        yield context.new_page()
    finally:
        context.close()
