"""A triage agent that uses Team Desk.

`uv run triage.py` works through the release-blockers
on its own: the Claude Agent SDK runs the loop, Team
Desk is its hands, and only Team Desk's read tools
are allowed.
`uv run triage.py status` shows Team Desk's status,
with no model call.
"""
import json
import os
import sys
from pathlib import Path

import anyio
from claude_agent_sdk import (
    AssistantMessage, ClaudeAgentOptions, ClaudeSDKClient,
    ResultMessage, SystemMessage, ToolResultBlock,
    ToolUseBlock, UserMessage, query)

# Team Desk, one folder up, run as a subprocess: stdio
DESK = Path(__file__).resolve().parent.parent
READS = ["list_tickets", "search_tickets",
         "get_ticket", "search_docs"]

OPTIONS = ClaudeAgentOptions(
    mcp_servers={"team-desk": {
        "command": "uv",
        "args": ["run", "--directory", str(DESK),
                 "server.py"],
        # it inherits our environment, plus env
        "env": {"TEAMDESK_BACKEND": os.environ.get(
            "TEAMDESK_BACKEND", "github")}}},
    # approve the read tools, and nothing else
    allowed_tools=[f"mcp__team-desk__{t}" for t in READS],
    tools=[],               # no built-in tools at all
    strict_mcp_config=True,  # only the servers above
    setting_sources=[],      # no settings files
    model="claude-haiku-5-5",
    max_turns=30,
    max_budget_usd=0.05,
    # seven tools: load them up front, no tool search;
    # no claude.ai connectors from a login on this machine
    env={"ENABLE_TOOL_SEARCH": "false",
         "ENABLE_CLAUDEAI_MCP_SERVERS": "false"},
)

TASK = ("Triage the open tickets labelled "
        "release-blocker. Read each one in full and "
        "find the runbook that fits it. Leave a comment "
        "on each ticket with your triage. Then write one "
        "line per ticket: its number, what it is waiting "
        "on, and the runbook.")


def first_line(content) -> str:
    """The first line of a tool result's text."""
    if isinstance(content, list):
        content = " ".join(b.get("text", "")
                           for b in content)
    return (content or "").strip().splitlines()[0][:90]


def show(message) -> None:
    """Print the run, tool by tool."""
    if (isinstance(message, SystemMessage)
            and message.subtype == "init"):
        for s in message.data.get("mcp_servers", []):
            print(f"server {s['name']}: {s['status']}")
        seen = [t for t in message.data.get("tools", [])
                if t.startswith("mcp__")]
        print(f"Claude sees {len(seen)} tools,"
              f" {len(READS)} allowed")
    elif isinstance(message, AssistantMessage):
        for block in message.content:
            if isinstance(block, ToolUseBlock):
                print("Claude asks:", block.name,
                      json.dumps(block.input))
    elif (isinstance(message, UserMessage)
          and isinstance(message.content, list)):
        for block in message.content:
            if isinstance(block, ToolResultBlock):
                print("  refused:" if block.is_error
                      else "  Team Desk answered:",
                      first_line(block.content))
    elif isinstance(message, ResultMessage):
        print(message.result or "")
        for d in message.permission_denials or []:
            print("denied:", d["tool_name"])
        print(f"turns {message.num_turns}, cost"
              f" ${message.total_cost_usd or 0:.4f}")


async def triage() -> None:
    async for message in query(prompt=TASK,
                               options=OPTIONS):
        show(message)


async def status() -> None:
    """Each server's status, asked again while any is
    pending. Sends Claude nothing."""
    async with ClaudeSDKClient(OPTIONS) as agent:
        for _ in range(30):
            found = await agent.get_mcp_status()
            for s in found["mcpServers"]:
                print(f"server {s['name']}: {s['status']}",
                      s.get("error", ""))
            if all(s["status"] != "pending"
                   for s in found["mcpServers"]):
                break
            await anyio.sleep(1)
        for s in found["mcpServers"]:
            for t in s.get("tools", []):
                print("  tool", t["name"])


if __name__ == "__main__":
    anyio.run(status if sys.argv[1:2] == ["status"]
              else triage)
