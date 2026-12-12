"""Fake GitHub and fake Jira: the same five tickets, each
in its own system's shape, answered in memory.

Team Desk's real backends (github_backend.py and
jira_backend.py) run against them unchanged: only the
HTTP is fake. Nothing leaves the machine.
"""
import httpx2

TICKETS = [   # newest first, as both systems list them
    dict(number=9, title="quote() is slow for large orders",
         state="open", labels=["bug", "release-blocker"],
         body="Pricing a quote of 500 lines takes seconds.",
         comments=[]),
    dict(number=8, title="EU catalog prices are missing VAT",
         state="open", labels=["release-blocker"],
         body="EU prices show without VAT.",
         comments=["Waiting on finance to confirm the "
                   "rate for each country."]),
    dict(number=7, title="Bulk discount applied twice "
         "when a quote is repriced", state="open",
         labels=["bug", "release-blocker"],
         body="Repricing applies the discount again.",
         comments=[]),
    dict(number=6, title="Add a currency to every quote",
         state="open", labels=["enhancement"],
         body="Show EUR, GBP or USD.", comments=[]),
    dict(number=5, title="Ship free at exactly $25.00",
         state="closed", labels=[],
         body="A quote of exactly $25.00 ships free.",
         comments=[]),
]


def find(number: int) -> dict | None:
    return next((t for t in TICKETS
                 if t["number"] == number), None)


# ── GitHub's REST API: issues ──────────────────────

def issue(t: dict) -> dict:
    return {"number": t["number"], "title": t["title"],
            "state": t["state"], "body": t["body"],
            "labels": [{"name": n} for n in t["labels"]]}


def github(request: httpx2.Request) -> httpx2.Response:
    parts = request.url.path.split("/")[4:]  # after the repo
    q = request.url.params
    if parts == ["issues"]:
        label = q.get("labels")
        return httpx2.Response(200, json=[
            issue(t) for t in TICKETS
            if q["state"] in ("all", t["state"])
            and (not label or label in t["labels"])])
    t = find(int(parts[1]))
    if t is None:
        return httpx2.Response(404, json={})
    if parts[2:] == ["comments"]:
        return httpx2.Response(200, json=[
            {"body": c} for c in t["comments"]])
    return httpx2.Response(200, json=issue(t))


# ── Jira's REST API v3: work items ─────────────────

def doc(text: str) -> dict:
    """Jira's rich text: a document, not a string."""
    return {"type": "doc", "version": 1, "content": [
        {"type": "paragraph",
         "content": [{"type": "text", "text": text}]}]}


def work_item(t: dict) -> dict:
    done = t["state"] == "closed"
    return {"key": f"TD-{t['number']}", "fields": {
        "summary": t["title"], "labels": t["labels"],
        "description": doc(t["body"]),
        "status": {"statusCategory": {
            "key": "done" if done else "new"}}}}


def jira(request: httpx2.Request) -> httpx2.Response:
    path = request.url.path.removeprefix("/rest/api/3")
    if path == "/search/jql":
        jql = request.url.params["jql"]
        return httpx2.Response(200, json={"issues": [
            work_item(t) for t in TICKETS
            if ("!= Done" not in jql or t["state"] == "open")
            and ("= Done" not in jql.replace("!= Done", "")
                 or t["state"] == "closed")]})
    key, *rest = path.removeprefix("/issue/").split("/")
    t = find(int(key.removeprefix("TD-")))
    if t is None:
        return httpx2.Response(404, json={})
    if rest == ["comment"]:
        return httpx2.Response(200, json={"comments": [
            {"body": doc(c)} for c in t["comments"]]})
    return httpx2.Response(200, json=work_item(t))
