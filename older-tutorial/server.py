# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp==2.3.0"]
# ///
"""An older tutorial's server: three tricks the way
tutorials taught them before the current spec.

    uv run server.py      # http://127.0.0.1:8000/mcp

Each tool asks the CLIENT to do something for it:
run a model call, say which folders it may read,
or take its log lines. The current spec deprecates
all three (SEP-2577). Kept here to be recognised,
not copied: replaced.py does the same jobs today.
"""
import os
import warnings
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import SamplingMessage, TextContent

PORT = int(os.environ.get("TUTORIAL_PORT", 8000))
# Team Desk's runbooks, one folder up
RUNBOOKS = Path(__file__).resolve().parent.parent / "runbooks"

# WARNING: no line for every HTTP request
mcp = MCPServer("Older Tutorial", log_level="WARNING")


@mcp.tool()
async def summarize(text: str, ctx: Context) -> str:
    """Summarize text with the client's own model."""
    # sampling: the server asks the client for a
    # model call, so the server needs no API key
    result = await ctx.session.create_message(
        messages=[SamplingMessage(
            role="user", content=TextContent(
                type="text", text=f"Summarize: {text}"))],
        max_tokens=100)
    return result.content.text


@mcp.tool()
async def project_folders(ctx: Context) -> list[str]:
    """The folders the user said this server may use."""
    # roots: the server asks the client for its
    # workspace folders
    roots = await ctx.session.list_roots()
    return [str(root.uri) for root in roots.roots]


@mcp.tool()
async def index_docs(ctx: Context) -> str:
    """Index the runbooks, telling the client how."""
    # logging: the server sends its log lines to
    # the client, at the level the client set
    names = sorted(RUNBOOKS.glob("*.md"))
    await ctx.info(f"indexing {len(names)} runbooks")
    return f"indexed {len(names)} runbooks"


if __name__ == "__main__":
    # this demo's own lines: each deprecation
    # warning once, on one line
    shown = set()

    def show(message, kind, *_):
        if str(message) not in shown:
            shown.add(str(message))
            print(f"{kind.__name__}: {message}", flush=True)

    warnings.showwarning = show
    print(f"Older Tutorial on http://127.0.0.1:{PORT}/mcp",
          flush=True)
    mcp.run(transport="streamable-http",
            host="127.0.0.1", port=PORT)
