"""Team Desk: an MCP server that gives Claude your team's tickets.

The tickets are the GitHub issues of one repository, named by TEAM_DESK_REPO (owner/name).
A GITHUB_TOKEN in the environment raises GitHub's rate limit; a public repository works without one.
"""
import logging
import os
from typing import Literal

import httpx
from mcp.server import MCPServer

logging.getLogger("httpx").setLevel(logging.WARNING)  # stderr is the server's log: keep it to warnings

REPO = os.environ.get("TEAM_DESK_REPO", "ArchitLabs/demo-service")

mcp = MCPServer("Team Desk")


async def github(path: str, **params) -> list | dict:
    """GET one GitHub REST path under the repository."""
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    async with httpx.AsyncClient(base_url=f"https://api.github.com/repos/{REPO}", timeout=15) as client:
        response = await client.get(path, params=params, headers=headers)
        response.raise_for_status()
        return response.json()


def ticket(issue: dict) -> dict:
    """The fields of a GitHub issue that a ticket needs."""
    return {
        "number": issue["number"],
        "title": issue["title"],
        "state": issue["state"],
        "labels": [label["name"] for label in issue["labels"]],
        "assignee": (issue.get("assignee") or {}).get("login"),
        "url": issue["html_url"],
    }


@mcp.tool()
async def list_tickets(state: Literal["open", "closed", "all"] = "open", label: str | None = None) -> list[dict]:
    """List the team's tickets, newest first. Pass a label (for example "release-blocker") to keep only those tickets."""
    params = {"state": state, "per_page": 50}
    if label:
        params["labels"] = label
    issues = await github("/issues", **params)
    return [ticket(issue) for issue in issues if "pull_request" not in issue]


@mcp.tool()
async def get_ticket(number: int) -> dict:
    """Get one ticket by its number, with its description and comments."""
    issue = await github(f"/issues/{number}")
    comments = await github(f"/issues/{number}/comments") if issue["comments"] else []
    return {
        **ticket(issue),
        "description": issue["body"] or "",
        "comments": [{"author": c["user"]["login"], "text": c["body"]} for c in comments],
    }


if __name__ == "__main__":
    mcp.run()
