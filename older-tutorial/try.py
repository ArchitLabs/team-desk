# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp==2.3.0"]
# ///
"""Call the older tutorial's three tools.

    uv run try.py           # the current protocol
    uv run try.py legacy    # the older protocol

On the older protocol this client offers what a
client like Claude Code offers: its folders (roots)
and a place for log lines. It runs no model, so it
offers no sampling.
"""
import os
import sys

import anyio
from mcp import Client
from mcp.shared.exceptions import MCPError
from mcp.types import ListRootsResult, Root

URL = os.environ.get("TUTORIAL_URL",
                     "http://127.0.0.1:8000/mcp")
MODE = sys.argv[1] if sys.argv[1:] else "auto"
CALLS = [("summarize", {"text": "The checkout button "
                        "covers the order total."}),
         ("project_folders", {}),
         ("index_docs", {})]


async def folders(context) -> ListRootsResult:
    """The user's folders, when the server asks."""
    return ListRootsResult(roots=[Root(
        uri="file:///work/team-desk", name="team-desk")])


async def show_log(params) -> None:
    """A log line the server sent."""
    print("  log:", params.level, params.data)


async def main() -> None:
    async with Client(URL, mode=MODE,
                      list_roots_callback=folders,
                      logging_callback=show_log) as client:
        print("protocol", client.protocol_version)
        for tool, args in CALLS:
            try:
                result = await client.call_tool(tool, args)
                print(tool, "->", ", ".join(
                    block.text for block in result.content))
            except MCPError as refused:
                print(tool, "-> error:", refused)


anyio.run(main)
