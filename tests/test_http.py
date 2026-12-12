"""Over HTTP: the same server, behind its Host and Origin
checks. In memory (no port), with the modern protocol's
headers on every request."""
import httpx2
import pytest

import server

pytestmark = pytest.mark.anyio

URL = "http://127.0.0.1:8000/mcp"
META = {"io.modelcontextprotocol/protocolVersion":
        "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {}}
LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list",
        "params": {"_meta": META}}
HEADERS = {"Accept": "application/json, text/event-stream",
           "MCP-Protocol-Version": "2026-07-28",
           "Mcp-Method": "tools/list"}


@pytest.fixture
async def http():
    app = server.mcp.streamable_http_app(
        transport_security=server.LOCAL)
    asgi = httpx2.ASGITransport(app=app)
    async with server.mcp.session_manager.run():
        async with httpx2.AsyncClient(transport=asgi) as c:
            yield c


@pytest.mark.parametrize("extra, status", [
    # no Origin: curl, Claude Code, the Python client
    ({}, 200),
    # a page served from this machine
    ({"Origin": "http://localhost:6274"}, 200),
    # another site's page, in your browser
    ({"Origin": "http://evil.example"}, 403),
    # a name pointed at 127.0.0.1 (DNS rebinding)
    ({"Host": "evil.example:8000"}, 421),
])
async def test_only_this_machine(http, extra, status):
    reply = await http.post(URL, json=LIST,
                            headers=HEADERS | extra)
    assert reply.status_code == status


async def test_no_session_on_the_modern_path(http):
    reply = await http.post(URL, json=LIST,
                            headers=HEADERS)
    assert reply.status_code == 200
    assert "mcp-session-id" not in reply.headers
    tools = reply.json()["result"]["tools"]
    assert "list_tickets" in [t["name"] for t in tools]


async def test_headers_must_match_the_body(http):
    wrong = HEADERS | {"Mcp-Method": "tools/call"}
    reply = await http.post(URL, json=LIST, headers=wrong)
    assert reply.status_code == 400
    assert reply.json()["error"]["code"] == -32020
