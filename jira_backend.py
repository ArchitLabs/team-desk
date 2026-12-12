"""Team Desk's tickets as the work items of one Jira
project (Jira Cloud's REST API, version 3).

From the environment: JIRA_URL (https://<site>.atlassian.net),
JIRA_EMAIL and JIRA_API_TOKEN (basic auth), JIRA_PROJECT
(its key, by default TD). Jira's token reads and writes
alike, so writes are a dry run until JIRA_WRITES=yes.
"""
import os
import sys

import httpx2

from tickets import State, TicketDetail, TicketText

FIELDS = "summary,status,labels,description"


class Jira:
    """The Tickets interface on a Jira project."""

    def __init__(self, url: str, email: str, token: str,
                 project: str, writes: bool):
        self.url = url.rstrip("/")
        self.auth = (email, token)
        self.project = project
        self.writes = writes

    @classmethod
    def from_env(cls) -> "Jira":
        need = ["JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"]
        missing = [n for n in need if not os.environ.get(n)]
        if missing:
            sys.exit("Jira needs " + ", ".join(missing))
        return cls(os.environ["JIRA_URL"],
                   os.environ["JIRA_EMAIL"],
                   os.environ["JIRA_API_TOKEN"],
                   os.environ.get("JIRA_PROJECT", "TD"),
                   os.environ.get("JIRA_WRITES") == "yes")

    async def call(self, method: str, path: str, **kw):
        async with httpx2.AsyncClient(
            base_url=f"{self.url}/rest/api/3",
            auth=self.auth,
        ) as client:
            response = await client.request(method, path, **kw)
            response.raise_for_status()
            return response.json()

    def key(self, number: int) -> str:
        return f"{self.project}-{number}"   # 8 -> TD-8

    def text(self, issue: dict) -> TicketText:
        """One Jira work item, in Team Desk's shape."""
        f = issue["fields"]
        done = f["status"]["statusCategory"]["key"] == "done"
        return TicketText(
            number=int(issue["key"].split("-")[1]),
            title=f["summary"],
            state="closed" if done else "open",
            labels=f["labels"],
            description=f["description"] or "",
        )

    async def tickets(self, state: State | str,
                      label: str | None = None,
                      ) -> list[TicketText]:
        jql = f"project = {self.project}"
        if state == "open":
            jql += " AND statusCategory != Done"
        elif state == "closed":
            jql += " AND statusCategory = Done"
        if label:
            safe = label.replace("\\", "").replace('"', "")
            jql += f' AND labels = "{safe}"'
        found = await self.call("GET", "/search/jql", params={
            "jql": jql + " ORDER BY created DESC",
            "fields": FIELDS, "maxResults": 100})
        return [self.text(i) for i in found["issues"]]

    async def ticket(self, number: int,
                     ) -> TicketDetail | None:
        try:
            issue = await self.call(
                "GET", f"/issue/{self.key(number)}",
                params={"fields": FIELDS})
        except httpx2.HTTPStatusError as e:
            if e.response.status_code != 404:
                raise  # not the caller's mistake: a crash
            return None
        if issue["key"] != self.key(number):
            return None   # moved to another project
        found = await self.call(
            "GET", f"/issue/{self.key(number)}/comment",
            params={"orderBy": "created"})
        return TicketDetail(
            **self.text(issue).model_dump(),
            comments=[c["body"] for c in found["comments"]])

    async def file(self, title: str, body: str,
                   labels: list[str]) -> int:
        made = await self.call("POST", "/issue", json={
            "fields": {
                "project": {"key": self.project},
                "issuetype": {"name": "Task"},
                "summary": title,
                "labels": labels,
                "description": body,
            }})
        return int(made["key"].split("-")[1])

    async def comment(self, number: int,
                      body: str) -> None:
        await self.call(
            "POST", f"/issue/{self.key(number)}/comment",
            json={"body": body})

    def address(self, number: int) -> str:
        return f"{self.url}/browse/{self.key(number)}"
