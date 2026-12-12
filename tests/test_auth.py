"""Sign-in, in memory: no Keycloak, no network. The tests
sign their own tokens with a key made here and give
Team Desk that key in place of Keycloak's published ones,
then call Team Desk over HTTP the way Claude Code does."""
import importlib
import time

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import server

pytestmark = pytest.mark.anyio

ISSUER = "http://127.0.0.1:8180/realms/team-desk"
URL = "http://127.0.0.1:8000/mcp"
WIKI = "http://127.0.0.1:8100/mcp"
KEY = rsa.generate_private_key(public_exponent=65537,
                               key_size=2048)
META = {"io.modelcontextprotocol/protocolVersion":
        "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {}}
LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list",
        "params": {"_meta": META}}
HEADERS = {"Accept": "application/json, text/event-stream",
           "MCP-Protocol-Version": "2026-07-28",
           "Mcp-Method": "tools/list"}


class Keys:
    """Stands where Keycloak's published keys stand."""

    def get_signing_key_from_jwt(self, token):
        return KEY.public_key()


def token(aud=URL, iss=ISSUER, scope="mcp:tools",
          key=KEY, exp=300):
    now = int(time.time())
    return jwt.encode({"iss": iss, "aud": aud, "sub": "u1",
                       "azp": "client", "scope": scope,
                       "iat": now, "exp": now + exp},
                      key, algorithm="RS256")


@pytest.fixture
async def http(monkeypatch):
    """Team Desk as server.py builds it with
    TEAMDESK_ISSUER set."""
    monkeypatch.setenv("TEAMDESK_ISSUER", ISSUER)
    signed_in = importlib.reload(server)
    signed_in.mcp._token_verifier._keys = Keys()
    app = signed_in.mcp.streamable_http_app(
        transport_security=signed_in.LOCAL)
    asgi = httpx2.ASGITransport(app=app)
    async with signed_in.mcp.session_manager.run():
        async with httpx2.AsyncClient(transport=asgi) as c:
            yield c
    monkeypatch.delenv("TEAMDESK_ISSUER")
    importlib.reload(server)


async def call(http, bearer=None):
    extra = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    return await http.post(URL, json=LIST,
                           headers=HEADERS | extra)


async def test_no_token_is_refused_with_a_pointer(http):
    reply = await call(http)
    assert reply.status_code == 401
    assert ('resource_metadata="http://127.0.0.1:8000/'
            '.well-known/oauth-protected-resource/mcp"'
            in reply.headers["www-authenticate"])


async def test_metadata_names_keycloak(http):
    reply = await http.get("http://127.0.0.1:8000/.well-known/"
                           "oauth-protected-resource/mcp")
    meta = reply.json()
    assert meta["resource"] == URL
    assert meta["authorization_servers"] == [ISSUER]
    assert meta["scopes_supported"] == ["mcp:tools"]


async def test_a_token_for_team_desk_works(http):
    reply = await call(http, token())
    assert reply.status_code == 200
    names = [t["name"] for t in reply.json()["result"]["tools"]]
    assert "search_docs" in names


@pytest.mark.parametrize("bad, status", [
    # signed by Keycloak, for the wiki: not for Team Desk
    (dict(aud=WIKI), 401),
    # another realm (or another Keycloak)
    (dict(iss="http://127.0.0.1:8180/realms/other"), 401),
    # expired a minute ago
    (dict(exp=-60), 401),
    # signed with someone else's key
    (dict(key=rsa.generate_private_key(
        public_exponent=65537, key_size=2048)), 401),
    # for Team Desk, but without the scope it requires
    (dict(scope="profile"), 403),
], ids=["for-the-wiki", "another-realm", "expired",
        "another-key", "without-mcp-tools"])
async def test_other_tokens_are_refused(http, bad, status):
    reply = await call(http, token(**bad))
    assert reply.status_code == status


async def test_the_audience_may_be_a_list(http):
    reply = await call(http, token(aud=[WIKI, URL]))
    assert reply.status_code == 200
