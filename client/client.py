"""A client of Team Desk's own.

`uv run client.py` starts Team Desk, lists its tools
and calls one: no model anywhere.
`uv run client.py ask "..."` puts Claude in the loop,
by hand: the tools go to Claude, Claude asks for a
call, this script makes it.
"""
import json
import sys
from pathlib import Path

import anyio
from anthropic import Anthropic
from mcp import Client, StdioServerParameters
from mcp.types import TextContent

# Team Desk, one folder up, run as a subprocess: stdio
TEAM_DESK = StdioServerParameters(
    command="uv", args=["run", "server.py"],
    cwd=Path(__file__).resolve().parent.parent)


async def tour() -> None:
    async with Client(TEAM_DESK) as client:
        print("protocol", client.protocol_version)
        listed = await client.list_tools()
        for tool in listed.tools:
            print("tool", tool.name)
        result = await client.call_tool(
            "search_tickets", {"text": "VAT"})
        print("is_error", result.is_error)
        for t in result.structured_content["result"]:
            print(f"#{t['number']} {t['title']}")


MODEL = "claude-haiku-5-5"
# its price a million tokens (platform.claude.com, 12 Dec 2026)
IN, OUT = 0.10, 0.50


def bill(usage, so_far: float) -> float:
    """The running bill: what the requests cost so far."""
    so_far += (usage.input_tokens * IN
               + usage.output_tokens * OUT) / 1e6
    print(f"  bill so far ${so_far:.6f} ({usage.input_tokens}"
          f" in, {usage.output_tokens} out)")
    return so_far


async def ask(question: str) -> None:
    claude = Anthropic()   # reads ANTHROPIC_API_KEY
    async with Client(TEAM_DESK) as client:
        listed = await client.list_tools()
        tools = [{"name": t.name,
                  "description": t.description,
                  "input_schema": t.input_schema}
                 for t in listed.tools]
        reply = claude.messages.create(
            model=MODEL, max_tokens=10000, tools=tools,
            messages=[{"role": "user", "content": question}])
        bill(reply.usage, 0.0)
        print("stop_reason", reply.stop_reason)
        for block in reply.content:
            if block.type == "text":
                print(block.text)
            elif block.type == "tool_use":
                print("tool_use", block.name,
                      json.dumps(block.input))


if __name__ == "__main__":
    if sys.argv[1:2] == ["ask"]:
        anyio.run(ask, " ".join(sys.argv[2:]))
    else:
        anyio.run(tour)
