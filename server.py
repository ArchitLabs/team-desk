"""Team Desk: an MCP server that gives Claude your team's tickets.

The tickets are the GitHub issues of one public repository.
"""
import logging
from typing import Literal

import httpx2
from mcp.server import MCPServer

REPO = "ArchitLabs/demo-service"

logging.basicConfig(level=logging.INFO)  # logging writes to stderr; stdout carries the protocol
log = logging.getLogger("team-desk")

mcp = MCPServer("Team Desk")


async def github(path: str, **params) -> list | dict:
    """GET one path of the repository's GitHub API."""
    async with httpx2.AsyncClient(base_url=f"https://api.github.com/repos/{REPO}") as client:
        response = await client.get(path, params=params)
        response.raise_for_status()
        return response.json()


def ticket(issue: dict) -> dict:
    """The fields of a GitHub issue that a ticket needs."""
    return {
        "number": issue["number"],
        "title": issue["title"],
        "state": issue["state"],
        "labels": [label["name"] for label in issue["labels"]],
        "url": issue["html_url"],
    }


@mcp.tool()
async def list_tickets(state: Literal["open", "closed", "all"] = "open", label: str | None = None) -> list[dict]:
    """List the team's tickets, newest first. Pass a label (for example "release-blocker") to keep only those."""
    log.info("list_tickets state=%s label=%s", state, label)
    params = {"state": state, "per_page": 50}
    if label:
        params["labels"] = label
    issues = await github("/issues", **params)
    return [ticket(issue) for issue in issues if "pull_request" not in issue]


@mcp.tool()
async def get_ticket(number: int) -> dict:
    """Get one ticket by its number, with its description and comments."""
    log.info("get_ticket number=%s", number)
    issue = await github(f"/issues/{number}")
    comments = await github(f"/issues/{number}/comments")
    return {
        **ticket(issue),
        "description": issue["body"] or "",
        "comments": [comment["body"] for comment in comments],
    }


if __name__ == "__main__":
    log.info("Team Desk is running on stdio")
    mcp.run(transport="stdio")
