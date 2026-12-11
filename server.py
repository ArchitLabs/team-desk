"""Team Desk: an MCP server for your team's tickets.

The tickets are the GitHub issues of one repository.
"""
import logging
from typing import Annotated, Literal

import httpx2
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

REPO = "ArchitLabs/demo-service"
API = f"https://api.github.com/repos/{REPO}"

# stdout carries the protocol, so log to stderr
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("team-desk")

mcp = MCPServer(
    "Team Desk",
    instructions="The team's tickets: GitHub issues of "
    f"{REPO}. Find, list and read them here.",
)

# A hint for the client: these tools change nothing
READ_ONLY = ToolAnnotations(read_only_hint=True)


async def github(path: str, **params) -> list | dict:
    """GET one path of the repository's GitHub API."""
    async with httpx2.AsyncClient(base_url=API) as client:
        response = await client.get(path, params=params)
        response.raise_for_status()
        return response.json()


class Ticket(BaseModel):
    """One ticket, as a list or a search shows it."""

    number: int
    title: str
    state: Literal["open", "closed"]
    labels: list[str] = Field(
        description="Such as release-blocker")


class TicketDetail(Ticket):
    """One ticket in full."""

    description: str
    comments: list[str] = Field(
        description="Every comment, oldest first")


def ticket(issue: dict) -> Ticket:
    """What a model needs from one issue: no API noise."""
    return Ticket(
        number=issue["number"],
        title=issue["title"],
        state=issue["state"],
        labels=[lb["name"] for lb in issue["labels"]],
    )


async def issues(state: str, **params) -> list[dict]:
    """The repository's issues (GitHub lists pull
    requests as issues too: they are left out)."""
    found = await github("/issues", state=state,
                         per_page=100, **params)
    return [i for i in found if "pull_request" not in i]


@mcp.tool(title="List tickets", annotations=READ_ONLY)
async def list_tickets(
    state: Literal["open", "closed", "all"] = "open",
    label: Annotated[str | None, Field(
        description="Such as release-blocker")] = None,
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
) -> list[Ticket]:
    """List the team's tickets, newest first.

    Use it to see what is open, or every ticket with
    one label. Returns number, title, state and
    labels; get_ticket reads one in full.
    """
    log.info("list_tickets %s %s %s", state, label, limit)
    extra = {"labels": label} if label else {}
    return [ticket(i) for i in
            await issues(state, **extra)][:limit]


@mcp.tool(title="Search tickets", annotations=READ_ONLY)
async def search_tickets(
    text: Annotated[str, Field(
        description="Words to find, such as VAT")],
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
) -> list[Ticket]:
    """Find tickets, open or closed, by their words.

    Use it when you know what a ticket is about but
    not its number. Matches the title and description.
    """
    log.info("search_tickets %r %s", text, limit)
    words = text.lower()
    return [ticket(i) for i in await issues("all")
            if words in i["title"].lower()
            or words in (i["body"] or "").lower()][:limit]


@mcp.tool(title="Get a ticket", annotations=READ_ONLY)
async def get_ticket(number: int) -> TicketDetail:
    """Read one ticket in full, by its number.

    Returns its labels, description and every
    comment. Use it once a list or search finds it.
    """
    log.info("get_ticket %s", number)
    try:
        issue = await github(f"/issues/{number}")
    except httpx2.HTTPStatusError as e:
        if e.response.status_code != 404:
            raise  # not the caller's mistake: a crash
        raise ToolError(
            f"No ticket #{number} in {REPO}. To find "
            "it by its words, use search_tickets."
        ) from None
    if "pull_request" in issue:
        raise ToolError(
            f"#{number} is a pull request, not a ticket.")
    comments = await github(f"/issues/{number}/comments")
    return TicketDetail(
        **ticket(issue).model_dump(),
        description=issue["body"] or "",
        comments=[c["body"] for c in comments],
    )


if __name__ == "__main__":
    log.info("Team Desk is running on stdio")
    mcp.run(transport="stdio")
