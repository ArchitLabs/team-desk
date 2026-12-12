# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp==2.3.0", "anthropic==2.20.0"]
# ///
"""The older tutorial's three jobs, the supported way.

    uv run replaced.py    # http://127.0.0.1:8000/mcp

Nothing here asks the client for anything:
summarize calls the model provider's API itself,
with the server's own key; the folders come from
the server's configuration or a tool parameter;
log lines go to stderr, for whoever runs it.
"""
import logging
import os
from pathlib import Path

import anthropic
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.shared.path_security import safe_join

# log lines: to stderr, never to the client
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("replaced")
logging.getLogger("mcp").setLevel(logging.WARNING)

PORT = int(os.environ.get("TUTORIAL_PORT", 8000))
TEAM_DESK = Path(__file__).resolve().parent.parent

# the folders: the server's own configuration
FOLDERS = os.environ.get("PROJECT_FOLDERS", "runbooks")

# WARNING: no line for every HTTP request
mcp = MCPServer("Older Tutorial, replaced",
                log_level="WARNING")


@mcp.tool()
def summarize(text: str) -> str:
    """Summarize text with a model the server calls."""
    # the server's own key: sampling needed none
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise ToolError("summarize needs the server's "
                        "own ANTHROPIC_API_KEY")
    reply = anthropic.Anthropic().messages.create(
        model="claude-haiku-5-5", max_tokens=100,
        messages=[{"role": "user",
                   "content": f"Summarize: {text}"}])
    return reply.content[0].text


@mcp.tool()
def project_folders() -> list[str]:
    """The folders this server is set up to use."""
    return FOLDERS.split(",")


@mcp.tool()
def index_docs(folder: str = "runbooks") -> str:
    """Index the runbooks in the folder you name."""
    # a path from the caller: refuse one that leaves
    names = sorted(safe_join(TEAM_DESK, folder).glob("*.md"))
    log.info("indexing %d runbooks in %s",
             len(names), folder)
    return f"indexed {len(names)} runbooks"


if __name__ == "__main__":
    log.info("on http://127.0.0.1:%d/mcp", PORT)
    mcp.run(transport="streamable-http",
            host="127.0.0.1", port=PORT)
