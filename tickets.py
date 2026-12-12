"""What Team Desk needs from a ticket system.

The tools in server.py speak only to `Tickets`, and
see only these shapes. GitHub (github_backend.py) and
Jira (jira_backend.py) each implement it.
"""
from typing import Literal, Protocol

from pydantic import BaseModel, Field

State = Literal["open", "closed"]


class Ticket(BaseModel):
    """One ticket, as a list or a search shows it."""

    number: int
    title: str
    state: State
    labels: list[str] = Field(
        description="Such as release-blocker")


class TicketText(Ticket):
    """A ticket and its description: what search reads."""

    description: str
    author: str = Field(
        default="", description="Who filed it, if known")
    from_team: bool = Field(
        default=False,
        description="Filed by someone on the team")


class TicketDetail(TicketText):
    """One ticket in full."""

    comments: list[str] = Field(
        description="Every comment, oldest first")


class Tickets(Protocol):
    """A ticket system, as the tools need it. Any class
    with these methods is one: no base class needed."""

    writes: bool   # False: writes go to the outbox

    async def tickets(
        self, state: State | Literal["all"],
        label: str | None = None,
    ) -> list[TicketText]:
        """Tickets newest first, with descriptions."""
        ...

    async def ticket(self, number: int,
                     ) -> TicketDetail | None:
        """One ticket in full; None if there is none."""
        ...

    async def comments(self, number: int) -> list[str]:
        """One ticket's comments, oldest first."""
        ...

    async def file(self, title: str, body: str,
                   labels: list[str]) -> int:
        """File a ticket; returns its number."""
        ...

    async def comment(self, number: int,
                      body: str) -> None:
        """Add a comment to one ticket."""
        ...

    def address(self, number: int) -> str:
        """Where a person opens the ticket."""
        ...
