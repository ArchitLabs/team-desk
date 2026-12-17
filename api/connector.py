"""Team Desk from the Claude API, through its MCP connector.

`uv run connector.py "Which release blockers are open?"` sends one request
to the Claude API with Team Desk's address in it. Anthropic's servers
connect to Team Desk, read its tools and make every call Claude asks for.
This script has no MCP client and makes no tool call: the calls come back
inside the response, an `mcp_tool_use` block for each call and an
`mcp_tool_result` block for each result.

So Team Desk must be on the internet, at an https address
(TEAMDESK_URL, by default https://teamdesk.skillii.com/mcp). Anthropic's
servers cannot reach a server on your machine, and cannot start a stdio
one.

Signing in is yours to do. Team Desk takes only tokens Keycloak made for
it, and the API never signs in for you. This script gets a token of its
own from Keycloak (the client credentials grant, with TEAMDESK_CLIENT_ID
and TEAMDESK_CLIENT_SECRET), gets a new one before it runs out, and passes
it on as `authorization_token`.

Only the tools in ALLOWED are on; the others are switched off.
`uv run connector.py pin` records Team Desk's tool list in
pinned-tools.json. After that, every request sends that list, so a change
to Team Desk's tools does not change what Claude is given.
"""
import json
import os
import sys
import time
from pathlib import Path

import httpx2
from anthropic import Anthropic, BadRequestError

TEAM_DESK = os.environ.get("TEAMDESK_URL",
                           "https://teamdesk.skillii.com/mcp")
MODEL = "claude-haiku-5-5"
# its price a million tokens (platform.claude.com, 13 Dec 2026)
IN, OUT = 0.10, 0.50

# The tools Claude may use: Team Desk's reads. Every other
# tool, the writes included, is switched off (an allowlist).
ALLOWED = ["list_tickets", "search_tickets", "get_ticket"]
PINNED = Path(__file__).with_name("pinned-tools.json")

# mcp-client-2026-09-15 is mcp-client-2025-11-20 plus a
# pinned tool list (and the listing it is copied from)
BETA = "mcp-client-2025-11-20"
BETA_PIN = "mcp-client-2026-09-15"


# ── Sign-in: a token of this script's own ────────────
def token_endpoint() -> str | None:
    """Where to ask for a token, found as any MCP client
    finds it: Team Desk's metadata names its sign-in
    server, and that server's metadata names the endpoint.
    None if Team Desk asks for no sign-in."""
    scheme, _, rest = TEAM_DESK.partition("://")
    host, _, path = rest.partition("/")
    meta = httpx2.get(f"{scheme}://{host}/.well-known/"
                      f"oauth-protected-resource/{path}")
    if meta.status_code == 404:
        return None
    issuer = meta.raise_for_status().json()[
        "authorization_servers"][0]
    scheme, _, rest = issuer.partition("://")
    host, _, path = rest.partition("/")
    server = httpx2.get(f"{scheme}://{host}/.well-known/"
                        f"oauth-authorization-server/{path}")
    return server.raise_for_status().json()["token_endpoint"]


_token = {"value": None, "until": 0.0}


def token() -> str | None:
    """A token for Team Desk. Keycloak's last only minutes,
    and nobody refreshes this one for you: ask again when
    less than a minute is left. Never printed."""
    if _token["value"] and time.time() < _token["until"] - 60:
        return _token["value"]
    where = token_endpoint()
    if where is None:
        return None
    got = httpx2.post(where, data={
        "grant_type": "client_credentials",
        "scope": "mcp:tools"},
        auth=(os.environ["TEAMDESK_CLIENT_ID"],
              os.environ["TEAMDESK_CLIENT_SECRET"]))
    got = got.raise_for_status().json()
    _token.update(value=got["access_token"],
                  until=time.time() + got["expires_in"])
    print(f"signed in: a Keycloak token for this script, "
          f"good for {got['expires_in']} s")
    return _token["value"]


# ── What the request says about Team Desk ────────────
def server() -> dict:
    """Where Team Desk is, and the token to show it."""
    s = {"type": "url", "url": TEAM_DESK, "name": "team-desk"}
    t = token()
    if t:
        s["authorization_token"] = t
    return s


def toolset(pinned: list | None) -> dict:
    """Which of Team Desk's tools Claude gets: all of them
    off by default, then the allowed ones on. With a
    pinned list, exactly those tools: Team Desk is not
    asked for its list."""
    ts = {"type": "mcp_toolset", "mcp_server_name": "team-desk",
          "default_config": {"enabled": False},
          "configs": {name: {"enabled": True}
                      for name in ALLOWED}}
    if pinned is not None:
        ts["tools"] = pinned
    return ts


def short(content) -> str:
    """The start of a tool result: what fits on one line."""
    text = content if isinstance(content, str) else " ".join(
        b.text for b in content)
    text = " ".join(text.split())
    return text[:72] + ("…" if len(text) > 72 else "")


def bill(usage, so_far: float) -> float:
    so_far += (usage.input_tokens * IN
               + usage.output_tokens * OUT) / 1e6
    print(f"bill ${so_far:.6f} ({usage.input_tokens:,} in, "
          f"{usage.output_tokens:,} out)")
    return so_far


def ask(question: str, record: bool = False) -> None:
    claude = Anthropic()   # reads ANTHROPIC_API_KEY
    pinned = (json.loads(PINNED.read_text())
              if PINNED.exists() and not record else None)
    beta = BETA_PIN if (pinned is not None or record) else BETA
    print(f"Team Desk at {TEAM_DESK}")
    print("tools on:", ", ".join(ALLOWED), "(the rest off)")
    if pinned is not None:
        print(f"tools pinned: {len(pinned)} from {PINNED.name} "
              "(Team Desk is not asked for its list)")
    messages = [{"role": "user", "content": question}]
    sent = listings = 0
    cost = 0.0
    while sent < 5:
        try:
            reply = claude.beta.messages.create(
                model=MODEL, max_tokens=4000, betas=[beta],
                mcp_servers=[server()],
                tools=[toolset(pinned)],
                messages=messages)
        except BadRequestError as e:
            print("the API refused:", e.body["error"]["message"])
            return
        sent += 1
        print(f"request {sent} to Claude (beta {beta})")
        for b in reply.content:
            if b.type == "mcp_tool_listing":
                listings += 1
                names = [t.name for t in b.tools]
                print(f"  mcp_tool_listing {b.mcp_server_name}: "
                      f"{len(names)} tools: {', '.join(names)}")
                if record:
                    PINNED.write_text(json.dumps(
                        [t.model_dump(exclude_none=True)
                         for t in b.tools], indent=1) + "\n")
                    print(f"  pinned {len(names)} tools in "
                          f"{PINNED.name}")
            elif b.type == "mcp_tool_use":
                print(f"  mcp_tool_use     {b.server_name} "
                      f"{b.name} {json.dumps(b.input)}")
            elif b.type == "mcp_tool_result":
                ok = "error" if b.is_error else "ok"
                print(f"  mcp_tool_result  {ok}: "
                      f"{short(b.content)}")
            elif b.type == "text":
                print(b.text)
        cost = bill(reply.usage, cost)
        # a long turn can pause: send it back to go on
        if reply.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant",
                         "content": reply.content})
    print(f"tool listings in the response: {listings}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["pin"]:
        ask("Which tools do you have on Team Desk? "
            "One line each.", record=True)
    else:
        ask(" ".join(sys.argv[1:]))
