"""Team Desk: an MCP server for your team's tickets.

The tickets are the GitHub issues of one repository.
"""
import logging

import httpx2
from mcp.server import MCPServer

REPO = "ArchitLabs/demo-service"
API = f"https://api.github.com/repos/{REPO}"

# stdout carries the protocol, so log to stderr
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("team-desk")

mcp = MCPServer("Team Desk")


async def github(path: str, **params) -> list | dict:
    """GET one path of the repository's GitHub API."""
    async with httpx2.AsyncClient(base_url=API) as client:
        response = await client.get(path, params=params)
        response.raise_for_status()
        return response.json()


# An exercise: two tools as a first draft often names
# them. What does Claude make of them?

@mcp.tool()
async def fetch(q: str = "all") -> list[dict]:
    """Fetch items."""
    log.info("fetch %s", q)
    return await github("/issues", state=q,
                        per_page=100)


@mcp.tool()
async def get(id: int) -> dict:
    """Get one."""
    log.info("get %s", id)
    issue = await github(f"/issues/{id}")
    issue["comments"] = await github(
        f"/issues/{id}/comments")
    return issue


if __name__ == "__main__":
    log.info("Team Desk is running on stdio")
    mcp.run(transport="stdio")
