"""Team Desk: an MCP server for your team's tickets.

The tickets are the GitHub issues of one repository.
"""
import logging
from typing import Literal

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


def ticket(issue: dict) -> dict:
    """The ticket fields of one GitHub issue."""
    return {
        "number": issue["number"],
        "title": issue["title"],
        "state": issue["state"],
        "labels": [lb["name"] for lb in issue["labels"]],
        "url": issue["html_url"],
    }


@mcp.tool()
async def list_tickets(
    state: Literal["open", "closed", "all"] = "open",
    label: str | None = None,
) -> list[dict]:
    """List the team's tickets, newest first.

    Pass a label to keep only the tickets with it.
    """
    log.info("list_tickets %s %s", state, label)
    params = {"state": state, "per_page": 50}
    if label:
        params["labels"] = label
    issues = await github("/issues", **params)
    # GitHub lists pull requests as issues too
    return [ticket(i) for i in issues
            if "pull_request" not in i]


@mcp.tool()
async def get_ticket(number: int) -> dict:
    """Get one ticket, with its description and comments."""
    log.info("get_ticket %s", number)
    issue = await github(f"/issues/{number}")
    comments = await github(f"/issues/{number}/comments")
    return {
        **ticket(issue),
        "description": issue["body"] or "",
        "comments": [c["body"] for c in comments],
    }


if __name__ == "__main__":
    log.info("Team Desk is running on stdio")
    mcp.run(transport="stdio")
