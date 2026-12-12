# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp==2.3.0"]
# ///
"""Three calls to Team Desk at one address.

    uv run calls.py            # the current protocol
    uv run calls.py legacy     # the old handshake

No GitHub request: tools/list and search_docs read
nothing from GitHub.
"""
import os
import sys

import anyio
from mcp import Client
from mcp.shared.exceptions import MCPError

URL = os.environ.get("TEAMDESK_URL",
                     "http://127.0.0.1:8000/team-desk/mcp")
MODE = sys.argv[1] if sys.argv[1:] else "auto"


async def main() -> None:
    async with Client(URL, mode=MODE) as client:
        print("protocol", client.protocol_version)
        tools = await client.list_tools()
        print(len(tools.tools), "tools")
        for text in ("VAT", "discount"):
            found = await client.call_tool("search_docs",
                                           {"text": text})
            first = found.content[0]
            print("search_docs", text, "->",
                  getattr(first, "uri", None) or first.text)


try:
    anyio.run(main)
except* MCPError as failed:
    while isinstance(failed, BaseExceptionGroup):
        failed = failed.exceptions[0]
    print("error:", failed)
