"""Deployed: the health check, and the public name.
In memory (no port, no proxy), with the modern protocol's
headers on every request."""
import httpx2
import pytest

import server

pytestmark = pytest.mark.anyio

NAME = "teamdesk.example.com"
META = {"io.modelcontextprotocol/protocolVersion":
        "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {}}
LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list",
        "params": {"_meta": META}}
HEADERS = {"Accept": "application/json, text/event-stream",
           "MCP-Protocol-Version": "2026-07-28",
           "Mcp-Method": "tools/list"}


@pytest.fixture
async def deployed():
    app = server.mcp.streamable_http_app(
        transport_security=server.public([NAME]))
    asgi = httpx2.ASGITransport(app=app)
    async with server.mcp.session_manager.run():
        async with httpx2.AsyncClient(transport=asgi) as c:
            yield c


@pytest.mark.parametrize("host, status", [
    (NAME, 200),                 # what Caddy passes on
    (f"{NAME}:443", 200),        # the same, port written
    ("127.0.0.1:8000", 421),     # not Team Desk's name
    ("evil.example", 421),
])
async def test_only_its_public_name(deployed, host, status):
    reply = await deployed.post(f"http://{host}/mcp", json=LIST,
                                headers=HEADERS)
    assert reply.status_code == status


async def test_health_needs_no_token(deployed):
    # the container's check calls 127.0.0.1, not the name
    reply = await deployed.get("http://127.0.0.1:8000/health")
    assert reply.status_code == 200
    assert reply.json() == {"status": "ok", "copy": server.COPY}
