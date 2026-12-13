"""Team Desk's tickets as the work items of one Jira
project (Jira Cloud's REST API, version 3).

From the environment: JIRA_URL (https://<site>.atlassian.net),
JIRA_EMAIL and JIRA_API_TOKEN (basic auth; the token may
be a file, JIRA_API_TOKEN_FILE), JIRA_PROJECT
(its key, by default TD). Jira's token reads and writes
alike, so writes are a dry run until JIRA_WRITES=yes.
"""
import os
import sys

import httpx2

import telemetry
from credentials import secret

from tickets import State, TicketDetail, TicketText

FIELDS = "summary,status,labels,description"


def text_of(node: dict | None) -> str:
    """Jira keeps rich text as a document (Atlassian
    Document Format): a tree of nodes. Its plain text:
    each paragraph, heading or list item on its line."""
    if not node:
        return ""
    kind = node.get("type")
    if kind == "text":
        return node["text"]
    if kind == "hardBreak":
        return "\n"
    inner = "".join(text_of(n)
                    for n in node.get("content", []))
    if kind == "listItem":
        return "- " + inner.strip() + "\n"
    if kind in ("paragraph", "heading", "codeBlock"):
        return inner + "\n"
    return inner


def doc_of(text: str) -> dict:
    """Plain text as a document: one paragraph a line."""
    return {"type": "doc", "version": 1, "content": [
        {"type": "paragraph",
         "content": [{"type": "text", "text": line}]}
        for line in text.splitlines() if line.strip()]}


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
        found = {"JIRA_URL": os.environ.get("JIRA_URL"),
                 "JIRA_EMAIL": os.environ.get("JIRA_EMAIL"),
                 # or JIRA_API_TOKEN_FILE (credentials.py)
                 "JIRA_API_TOKEN": secret("JIRA_API_TOKEN")}
        missing = [n for n, v in found.items() if not v]
        if missing:
            sys.exit("Jira needs " + ", ".join(missing))
        return cls(found["JIRA_URL"], found["JIRA_EMAIL"],
                   found["JIRA_API_TOKEN"],
                   os.environ.get("JIRA_PROJECT", "TD"),
                   os.environ.get("JIRA_WRITES") == "yes")

    async def call(self, method: str, path: str, **kw):
        host = self.url.split("://")[-1].split("/")[0]
        with telemetry.outbound("Jira", host, method,
                                path) as span:
            async with httpx2.AsyncClient(
                base_url=f"{self.url}/rest/api/3",
                auth=self.auth,
            ) as client:
                response = await client.request(method, path,
                                                **kw)
            span.set_attribute("http.response.status_code",
                               response.status_code)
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
            description=text_of(f["description"]).strip(),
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
        return TicketDetail(
            **self.text(issue).model_dump(),
            comments=await self.comments(number))

    async def comments(self, number: int) -> list[str]:
        found = await self.call(
            "GET", f"/issue/{self.key(number)}/comment",
            params={"orderBy": "created"})
        return [text_of(c["body"]).strip()
                for c in found["comments"]]

    async def file(self, title: str, body: str,
                   labels: list[str]) -> int:
        made = await self.call("POST", "/issue", json={
            "fields": {
                "project": {"key": self.project},
                "issuetype": {"name": "Task"},
                "summary": title,
                "labels": labels,
                "description": doc_of(body),
            }})
        return int(made["key"].split("-")[1])

    async def comment(self, number: int,
                      body: str) -> None:
        await self.call(
            "POST", f"/issue/{self.key(number)}/comment",
            json={"body": doc_of(body)})

    def address(self, number: int) -> str:
        return f"{self.url}/browse/{self.key(number)}"
