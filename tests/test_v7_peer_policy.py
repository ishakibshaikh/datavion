"""Local ASGI peer boundary is independent of user-controlled Host."""
import asyncio

import httpx

from backend.config import Configuration
from backend.main import create_app


def request_as_peer(app, peer, host="127.0.0.1"):
    async def run():
        transport = httpx.ASGITransport(app=app, client=(peer, 41000))
        async with httpx.AsyncClient(
            transport=transport, base_url=f"http://{host}"
        ) as client:
            return await client.get("/api/health", headers={"Host": host})
    return asyncio.run(run())


def test_public_peer_with_spoofed_localhost_host_is_rejected(tmp_path):
    app = create_app(Configuration(tmp_path / "test"))
    for peer in ["203.0.113.7", "192.0.2.1", "198.51.100.11"]:
        response = request_as_peer(app, peer)
        assert response.status_code == 403
        assert response.json()["detail"] == "Only local connections are accepted."


def test_actual_loopback_peer_remains_supported(tmp_path):
    app = create_app(Configuration(tmp_path / "test"))
    assert request_as_peer(app, "127.0.0.1").status_code == 200
    assert request_as_peer(app, "::1").status_code == 200
