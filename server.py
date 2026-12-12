"""Team Desk: an MCP server for your team's tickets.

The tickets are the GitHub issues of one repository.
"""
import hashlib
import json
import logging
import os
from pathlib import Path
from typing import Annotated, Literal

import httpx2
from mcp.server import MCPServer
from mcp.server.mcpserver import (
    AcceptedElicitation, Elicit, ElicitationResult, Resolve)
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

REPO = "ArchitLabs/demo-service"
API = f"https://api.github.com/repos/{REPO}"
# Writes need a token. Without one, they go to the
# outbox file instead: a dry run, nothing on GitHub.
TOKEN = os.environ.get("GITHUB_TOKEN")
OUTBOX = Path(__file__).with_name("outbox.json")

# stdout carries the protocol, so log to stderr
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("team-desk")

DRY_RUN = (" No GitHub token, so writes are a dry "
           "run: they go to outbox.json, numbered from "
           "101, and the reads show them.")
mcp = MCPServer(
    "Team Desk",
    instructions="The team's tickets: GitHub issues of "
    f"{REPO}. Find, read, file and comment on them."
    + ("" if TOKEN else DRY_RUN),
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


# ── Dry run: no token, so writes go to outbox.json ──

def outbox() -> list[dict]:
    """Everything a dry run wrote, oldest first."""
    if not OUTBOX.exists():
        return []
    return json.loads(OUTBOX.read_text())


def dry_run_issues() -> list[dict]:
    """The outbox's tickets shaped like GitHub's
    issues, newest first, so the reads see them."""
    items = outbox()
    return [{**i, "state": "open",
             "labels": [{"name": n} for n in i["labels"]],
             "comments": [c["body"] for c in items
                          if c["kind"] == "comment"
                          and c["number"] == i["number"]]}
            for i in reversed(items) if i["kind"] == "ticket"]


def to_outbox(item: dict) -> int:
    """Keep one write in outbox.json. Its tickets
    are numbered from 101."""
    items = outbox()
    if item["kind"] == "ticket":
        item["number"] = 1 + max(
            [i["number"] for i in items
             if i["kind"] == "ticket"], default=100)
    items.append(item)
    OUTBOX.write_text(json.dumps(items, indent=2))
    return item["number"]


async def issues(state: str, **params) -> list[dict]:
    """The repository's issues (GitHub lists pull
    requests as issues too: they are left out), and
    in a dry run the outbox's tickets first."""
    found = await github("/issues", state=state,
                         per_page=100, **params)
    found = [i for i in found if "pull_request" not in i]
    if TOKEN or state == "closed":
        return found
    label = params.get("labels")
    mine = [i for i in dry_run_issues() if not label
            or label in [lb["name"] for lb in i["labels"]]]
    return mine + found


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
    if not TOKEN and number > 100:   # a dry run's ticket
        for i in dry_run_issues():
            if i["number"] == number:
                return TicketDetail(
                    **ticket(i).model_dump(),
                    description=i["body"],
                    comments=i["comments"])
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
    if not TOKEN:   # and a dry run's comments on it
        comments += [c for c in outbox()
                     if c["kind"] == "comment"
                     and c["number"] == number]
    return TicketDetail(
        **ticket(issue).model_dump(),
        description=issue["body"] or "",
        comments=[c["body"] for c in comments],
    )


# ── Writes ─────────────────────────────────────────

# A hint for the client: these tools change things,
# only add (never delete or overwrite), and are safe
# to call twice with the same arguments
ADDS_ONCE = ToolAnnotations(
    read_only_hint=False,
    destructive_hint=False,
    idempotent_hint=True,
)
Label = Literal["bug", "documentation",
                "enhancement", "release-blocker"]
Priority = Literal["low", "medium", "high", "urgent"]


# ── Questions only the user can answer ─────────────

class PriorityForm(BaseModel):
    """The form: one question, four choices."""

    priority: Priority = Field(
        description="How soon should someone look at it?")


def ask_priority(title: str) -> Elicit[PriorityForm]:
    """Only a person knows how urgent a ticket is, so
    the tool asks the user instead of a model guessing."""
    return Elicit(f"Priority for \"{title}\"?", PriorityForm)


class BlockerForm(BaseModel):
    """The form: yes or no."""

    blocks_release: bool = Field(
        description="The release waits until it is closed")


def confirm_blocker(labels: list[Label],
                    ) -> BlockerForm | Elicit[BlockerForm]:
    """Asks only when it matters: a release-blocker
    holds the release until it is closed."""
    if "release-blocker" not in labels:
        return BlockerForm(blocks_release=False)  # no ask
    return Elicit("Label it release-blocker?", BlockerForm)


class Filed(BaseModel):
    """What a write made, or found already made."""

    number: int
    url: str = Field(
        description="On GitHub, or outbox.json (dry run)")
    new: bool = Field(
        description="False: the same write was done "
        "before, so nothing new was made")
    priority: Priority | None = Field(
        default=None,
        description="A new ticket's: the user's choice")
    labels: list[Label] | None = Field(
        default=None,
        description="A new ticket's, as filed")


def key_of(*request: object) -> str:
    """The idempotency key: the same request always
    gives the same key, so a repeat can be spotted."""
    text = json.dumps(request, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def marked(text: str, key: str) -> str:
    """The key rides in the text, hidden on GitHub."""
    return f"{text}\n\n<!-- team-desk-key: {key} -->"


async def post(path: str, body: dict) -> dict:
    """POST to the repository's GitHub API."""
    async with httpx2.AsyncClient(
        base_url=API,
        headers={"Authorization": f"Bearer {TOKEN}"},
    ) as client:
        response = await client.post(path, json=body)
        response.raise_for_status()
        return response.json()


async def made_before(key: str, number: int = 0):
    """What an earlier call with this key made: a
    ticket, or with a number, a comment on it."""
    if not TOKEN:
        items = [i for i in outbox()
                 if i["kind"] == ("comment" if number
                                  else "ticket")]
    elif number:
        items = await github(f"/issues/{number}/comments")
    else:
        items = await issues("all")
    for item in items:
        if key in (item["body"] or ""):
            return Filed(
                number=number or item["number"],
                url=item.get("html_url", "outbox.json"),
                new=False)
    return None


@mcp.tool(title="Create a ticket", annotations=ADDS_ONCE)
async def create_ticket(
    title: Annotated[str, Field(
        min_length=5, max_length=120)],
    description: Annotated[str, Field(
        min_length=1, max_length=5000)],
    priority: Annotated[PriorityForm, Resolve(ask_priority)],
    blocker: Annotated[ElicitationResult[BlockerForm],
                       Resolve(confirm_blocker)],
    labels: list[Label] = [],
) -> Filed:
    """File a new ticket.

    Use it when the user asks to file or open one.
    The user is asked for its priority. Returns the
    new ticket's number and address. Called again with
    the same title and description, it returns that
    ticket: never a duplicate.
    """
    match blocker:   # the user's answer, if asked
        case AcceptedElicitation(data=form):
            if not form.blocks_release:
                labels = [n for n in labels
                          if n != "release-blocker"]
        case _:   # declined or dismissed: file nothing
            raise ToolError(
                "Not filed: the user declined the "
                "release-blocker question. Ask them "
                "before filing it again.")
    chosen = priority.priority
    log.info("create_ticket %r %s", title, chosen)
    key = key_of("ticket", title.strip().lower(),
                 description.strip())
    if found := await made_before(key):
        log.info("create_ticket: already #%s", found.number)
        return found
    body = f"Priority: {chosen}\n\n{description}"
    issue = {"title": title, "labels": labels,
             "body": marked(body, key)}
    if not TOKEN:
        number = to_outbox({"kind": "ticket",
                            "priority": chosen, **issue})
        return Filed(number=number, url="outbox.json",
                     new=True, priority=chosen,
                     labels=labels)
    made = await post("/issues", issue)
    return Filed(number=made["number"],
                 url=made["html_url"], new=True,
                 priority=chosen, labels=labels)


@mcp.tool(title="Comment on a ticket", annotations=ADDS_ONCE)
async def add_comment(
    number: int,
    text: Annotated[str, Field(
        min_length=1, max_length=5000)],
) -> Filed:
    """Add a comment to one ticket, by its number.

    Use it to record news on a ticket, such as who
    is now working on it. The same comment twice on
    one ticket is added once.
    """
    log.info("add_comment %s", number)
    await get_ticket(number)   # no such ticket: a ToolError
    key = key_of("comment", number, text.strip())
    if found := await made_before(key, number):
        log.info("add_comment: already on #%s", number)
        return found
    body = marked(text, key)
    if not TOKEN:
        to_outbox({"kind": "comment", "number": number,
                   "body": body})
        return Filed(number=number, url="outbox.json",
                     new=True)
    made = await post(f"/issues/{number}/comments",
                      {"body": body})
    return Filed(number=number, url=made["html_url"],
                 new=True)

if __name__ == "__main__":
    log.info("Team Desk is running on stdio")
    mcp.run(transport="stdio")
