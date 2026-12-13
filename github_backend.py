"""Team Desk's tickets as the GitHub issues of one
repository (GITHUB_REPO, by default the public
ArchitLabs/demo-service)."""
import os

import httpx2
from mcp.server.mcpserver.exceptions import ToolError

import telemetry
from credentials import secret
from tickets import State, TicketDetail, TicketText


# author_association values for people with a role in
# the repository; anyone else may still file an issue
TEAM = {"OWNER", "MEMBER", "COLLABORATOR"}


class GitHub:
    """The Tickets interface on GitHub Issues."""

    def __init__(self, repo: str, token: str | None):
        self.repo = repo
        self.api = f"https://api.github.com/repos/{repo}"
        self.token = token
        # Writes need a token. Without one, they go to
        # the outbox file instead: a dry run.
        self.writes = bool(token)

    @classmethod
    def from_env(cls) -> "GitHub":
        return cls(
            os.environ.get("GITHUB_REPO",
                           "ArchitLabs/demo-service"),
            secret("GITHUB_TOKEN"))

    def client(self) -> httpx2.AsyncClient:
        auth = ({"Authorization": f"Bearer {self.token}"}
                if self.token else {})
        return httpx2.AsyncClient(base_url=self.api,
                                  headers=auth)

    async def get(self, path: str, **params):
        # one span per request: it shows in the trace
        with telemetry.outbound("GitHub", "api.github.com",
                                "GET", path) as span:
            async with self.client() as client:
                response = await client.get(path, params=params)
            span.set_attribute("http.response.status_code",
                               response.status_code)
            response.raise_for_status()
            return response.json()

    async def post(self, path: str, body: dict) -> dict:
        with telemetry.outbound("GitHub", "api.github.com",
                                "POST", path) as span:
            async with self.client() as client:
                response = await client.post(path, json=body)
            span.set_attribute("http.response.status_code",
                               response.status_code)
            response.raise_for_status()
            return response.json()

    def text(self, issue: dict) -> TicketText:
        """One GitHub issue, in Team Desk's shape."""
        return TicketText(
            number=issue["number"],
            title=issue["title"],
            state=issue["state"],
            labels=[lb["name"] for lb in issue["labels"]],
            description=issue["body"] or "",
            author=(issue.get("user") or {}).get("login", ""),
            # GitHub's own word on who belongs to the repo
            from_team=issue.get("author_association") in TEAM,
        )

    async def tickets(self, state: State | str,
                      label: str | None = None,
                      ) -> list[TicketText]:
        extra = {"labels": label} if label else {}
        found = await self.get("/issues", state=state,
                               per_page=100, **extra)
        # GitHub lists pull requests as issues too
        return [self.text(i) for i in found
                if "pull_request" not in i]

    async def ticket(self, number: int,
                     ) -> TicketDetail | None:
        try:
            issue = await self.get(f"/issues/{number}")
        except httpx2.HTTPStatusError as e:
            if e.response.status_code != 404:
                raise  # not the caller's mistake: a crash
            return None
        if "pull_request" in issue:
            raise ToolError(
                f"#{number} is a pull request, not a ticket.")
        return TicketDetail(
            **self.text(issue).model_dump(),
            comments=await self.comments(number))

    async def comments(self, number: int) -> list[str]:
        found = await self.get(f"/issues/{number}/comments")
        return [c["body"] for c in found]

    async def file(self, title: str, body: str,
                   labels: list[str]) -> int:
        made = await self.post("/issues", {
            "title": title, "labels": labels, "body": body})
        return made["number"]

    async def comment(self, number: int,
                      body: str) -> None:
        await self.post(f"/issues/{number}/comments",
                        {"body": body})

    def address(self, number: int) -> str:
        return f"https://github.com/{self.repo}/issues/{number}"
