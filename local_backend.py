"""Team Desk's tickets from a local file (TEAMDESK_TICKETS,
by default demo/tickets.json): a ticket system that never
leaves this machine.

For trying things against Team Desk that should not touch
a real tracker, such as a ticket written to attack it.
Writes always go to the outbox (a dry run).
"""
import json
import os
from pathlib import Path

from tickets import State, TicketDetail, TicketText

DEFAULT = Path(__file__).with_name("demo") / "tickets.json"


class Local:
    """The Tickets interface on a JSON file."""

    writes = False   # writes go to outbox.json

    def __init__(self, path: Path):
        self.path = path

    @classmethod
    def from_env(cls) -> "Local":
        return cls(Path(os.environ.get("TEAMDESK_TICKETS",
                                       DEFAULT)))

    def all(self) -> list[dict]:
        return json.loads(self.path.read_text())

    def text(self, t: dict) -> TicketText:
        # the file keeps a description as its lines
        return TicketText(number=t["number"], title=t["title"],
                          state=t["state"], labels=t["labels"],
                          description="\n".join(t["body"]),
                          author=t.get("author", ""),
                          from_team=t.get("team", False))

    async def tickets(self, state: State | str,
                      label: str | None = None,
                      ) -> list[TicketText]:
        return [self.text(t) for t in self.all()
                if state in ("all", t["state"])
                and (not label or label in t["labels"])]

    async def ticket(self, number: int,
                     ) -> TicketDetail | None:
        for t in self.all():
            if t["number"] == number:
                return TicketDetail(
                    **self.text(t).model_dump(),
                    comments=list(t["comments"]))
        return None

    async def comments(self, number: int) -> list[str]:
        found = await self.ticket(number)
        return found.comments if found else []

    async def file(self, title: str, body: str,
                   labels: list[str]) -> int:
        raise NotImplementedError("a dry run: the outbox")

    async def comment(self, number: int,
                      body: str) -> None:
        raise NotImplementedError("a dry run: the outbox")

    def address(self, number: int) -> str:
        return f"{self.path.name}#{number}"
