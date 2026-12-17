"""Who may do what, over HTTP the way Claude Code calls
Team Desk: tokens signed here (no Keycloak, no network),
each with the roles Keycloak would put in it, and every
tool call checked on its own."""
import importlib
import logging
import time

import httpx2
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import access
import fakes
import server
from github_backend import GitHub

pytestmark = pytest.mark.anyio

ISSUER = "http://127.0.0.1:8180/realms/team-desk"
URL = "http://127.0.0.1:8000/mcp"
KEY = rsa.generate_private_key(public_exponent=65537,
                               key_size=2048)
META = {"io.modelcontextprotocol/protocolVersion":
        "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {
            "elicitation": {"form": {}}}}


class Keys:
    """Stands where Keycloak's published keys stand."""

    def get_signing_key_from_jwt(self, token):
        return KEY.public_key()


def token(user, roles):
    """A token as Keycloak signs it for Team Desk."""
    now = int(time.time())
    return jwt.encode({"iss": ISSUER, "aud": URL, "sub": f"id-{user}",
                       "azp": "claude-code", "scope": "mcp:tools",
                       "preferred_username": user, "roles": roles,
                       "iat": now, "exp": now + 300},
                      KEY, algorithm="RS256")


DEV = token("demo-developer", ["developer"])
VIEWER = token("demo-viewer", ["viewer"])
NOBODY = token("demo-new", [])


@pytest.fixture
async def http(monkeypatch, tmp_path):
    """Team Desk as server.py builds it with
    TEAMDESK_ISSUER set, on fake GitHub, with a fresh
    budget of calls."""
    monkeypatch.setenv("TEAMDESK_ISSUER", ISSUER)
    signed_in = importlib.reload(server)
    signed_in.mcp._token_verifier._keys = Keys()
    real = httpx2.AsyncClient
    monkeypatch.setattr(httpx2, "AsyncClient", lambda **kw: real(
        transport=httpx2.MockTransport(fakes.github), **kw))
    monkeypatch.setattr(signed_in, "tickets",
                        GitHub("demo/repo", None))
    monkeypatch.setattr(signed_in, "OUTBOX",
                        tmp_path / "outbox.json")
    monkeypatch.setattr(access, "budget", access.Budget(30))
    app = signed_in.mcp.streamable_http_app(
        transport_security=signed_in.LOCAL)
    asgi = httpx2.ASGITransport(app=app)
    async with signed_in.mcp.session_manager.run():
        async with real(transport=asgi) as c:
            yield c
    monkeypatch.delenv("TEAMDESK_ISSUER")
    importlib.reload(server)


async def call(http, bearer, tool, **arguments):
    """One tools/call, with this person's token."""
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments,
                       "_meta": META}}
    reply = await http.post(URL, json=body, headers={
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2026-07-28",
        "Mcp-Method": "tools/call", "Mcp-Name": tool,
        "Authorization": f"Bearer {bearer}"})
    assert reply.status_code == 200, reply.text
    return reply.json()["result"]


def text(result):
    return " ".join(c.get("text", "") for c in result["content"])


FILE = dict(title="VAT export times out",
            description="Large invoices time out.")


async def test_both_roles_read(http):
    for who in (DEV, VIEWER):
        result = await call(http, who, "list_tickets")
        assert not result.get("isError"), text(result)
        assert "quote() is slow" in text(result)


async def test_the_developer_may_file(http):
    """Allowed: create_ticket runs, and asks the user for
    the priority (a form), as it always has."""
    result = await call(http, DEV, "create_ticket", **FILE)
    assert not result.get("isError"), result
    assert result.get("resultType") == "input_required", result


async def test_the_viewer_is_refused_before_any_form(http):
    result = await call(http, VIEWER, "create_ticket", **FILE)
    assert result["isError"] is True
    assert "resultType" not in result or \
        result["resultType"] != "input_required"
    assert text(result) == (
        "Refused: create_ticket needs the developer role. "
        "demo-viewer has viewer. Ask a Team Desk admin for "
        "the role; signing in again won't change it.")
    assert not (server.OUTBOX.exists())   # nothing filed


async def test_the_viewer_may_not_comment(http):
    result = await call(http, VIEWER, "add_comment",
                        number=8, text="On it.")
    assert result["isError"] is True
    assert "needs the developer role" in text(result)


async def test_no_role_reads_nothing(http):
    result = await call(http, NOBODY, "list_tickets")
    assert result["isError"] is True
    assert "demo-new has no Team Desk role" in text(result)


async def test_whoami_reads_the_token(http):
    result = await call(http, VIEWER, "whoami")
    me = result["structuredContent"]
    assert me["user"] == "demo-viewer"
    assert me["roles"] == ["viewer"]
    assert "create_ticket" not in me["may_use"]
    assert "list_tickets" in me["may_use"]


async def test_checked_on_every_call(http):
    """The same tool, two people, one after the other: each
    call is decided by its own token."""
    assert (await call(http, VIEWER, "create_ticket", **FILE))["isError"]
    assert not (await call(http, DEV, "create_ticket", **FILE)).get("isError")
    assert (await call(http, VIEWER, "create_ticket", **FILE))["isError"]


async def test_the_log_says_who(http, caplog):
    caplog.set_level(logging.INFO, logger="team-desk.access")
    await call(http, VIEWER, "create_ticket", **FILE)
    assert "demo-viewer (viewer): create_ticket refused" in caplog.text


async def test_each_caller_has_a_budget(http, monkeypatch):
    monkeypatch.setattr(access, "budget", access.Budget(3))
    for _ in range(3):
        assert not (await call(http, VIEWER, "whoami")).get("isError")
    over = await call(http, VIEWER, "whoami")
    assert over["isError"] is True
    assert text(over).startswith(
        "Slow down: demo-viewer may make 3 tool calls a minute.")
    # someone else's budget is their own
    assert not (await call(http, DEV, "whoami")).get("isError")


def test_the_budget_frees_up_after_a_minute():
    b = access.Budget(2)
    assert b.wait("a", now=0) == 0
    assert b.wait("a", now=10) == 0
    assert b.wait("a", now=20) == 41      # the first ends at 60
    assert b.wait("a", now=60) == 0       # it has


async def test_every_tool_has_a_rule():
    names = {t.name for t in await server.mcp.list_tools()}
    assert names == set(access.TOOLS), names ^ set(access.TOOLS)


def test_github_gets_team_desks_own_token():
    """Never the caller's: GitHub sees Team Desk's token,
    whoever asked (token passthrough is forbidden)."""
    gh = GitHub("demo/repo", "team-desks-own-token")
    assert gh.client().headers["Authorization"] == \
        "Bearer team-desks-own-token"
    assert GitHub("demo/repo", None).client().headers.get(
        "Authorization") is None


def test_the_realm_puts_the_roles_in_the_token():
    """keycloak/team-desk-realm.json: the two roles, and the
    scope whose mapper writes them as `roles`, for every
    client."""
    import json
    from pathlib import Path
    realm = json.loads(Path("keycloak/team-desk-realm.json").read_text())
    assert {r["name"] for r in realm["roles"]["realm"]} == {"developer", "viewer"}
    scope = next(s for s in realm["clientScopes"] if s["name"] == "team-desk-roles")
    mapper = scope["protocolMappers"][0]
    assert mapper["protocolMapper"] == "oidc-usermodel-realm-role-mapper"
    assert mapper["config"]["claim.name"] == "roles"
    assert mapper["config"]["access.token.claim"] == "true"
    assert "team-desk-roles" in realm["defaultDefaultClientScopes"]
    assert realm["scopeMappings"] == [{"clientScope": "team-desk-roles",
                                       "roles": ["developer", "viewer"]}]


def test_the_api_client_gets_its_roles_in_the_token():
    """team-desk-api names its own client scopes, so the
    realm's default list does not reach it."""
    import json
    from pathlib import Path
    realm = json.loads(Path("keycloak/team-desk-realm.json").read_text())
    api = next(c for c in realm["clients"] if c["clientId"] == "team-desk-api")
    assert {"mcp:tools", "team-desk-roles"} <= set(api["defaultClientScopes"])
