"""Team Desk from the Claude API, through its MCP connector: a first try.

`uv run connector.py "Which release blockers are open?"` sends one request
to the Claude API with Team Desk's address in it, and every one of Team
Desk's tools switched on. Anthropic's servers connect to Team Desk and
make the calls Claude asks for: this script has no MCP client.

It shows no token, so a Team Desk that asks for sign-in refuses it.
"""
import json
import os
import sys

from anthropic import Anthropic, BadRequestError

TEAM_DESK = os.environ.get("TEAMDESK_URL",
                           "https://teamdesk.skillii.com/mcp")
MODEL = "claude-haiku-5-5"
BETA = "mcp-client-2025-11-20"


def ask(question: str) -> None:
    claude = Anthropic()   # reads ANTHROPIC_API_KEY
    print(f"Team Desk at {TEAM_DESK}")
    try:
        reply = claude.beta.messages.create(
            model=MODEL, max_tokens=4000, betas=[BETA],
            mcp_servers=[{"type": "url", "url": TEAM_DESK,
                          "name": "team-desk"}],
            tools=[{"type": "mcp_toolset",
                    "mcp_server_name": "team-desk"}],
            messages=[{"role": "user", "content": question}])
    except BadRequestError as e:
        print("the API refused:", e.body["error"]["message"])
        return
    for b in reply.content:
        if b.type == "mcp_tool_use":
            print(f"  mcp_tool_use {b.name} {json.dumps(b.input)}")
        elif b.type == "text":
            print(b.text)


if __name__ == "__main__":
    ask(" ".join(sys.argv[1:]))
