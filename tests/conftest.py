"""The test stands where Claude stands: an MCP client,
in memory, with no model. Fakes stand where GitHub and
Jira stand. Every test that takes `client` runs twice,
once on each system.
"""
import os

os.environ["TEAMDESK_BACKEND"] = "github"
os.environ.pop("GITHUB_TOKEN", None)   # never write

import httpx2  # noqa: E402
import pytest  # noqa: E402
from mcp import Client  # noqa: E402
from mcp.types import ElicitResult  # noqa: E402

import audit  # noqa: E402
import fakes  # noqa: E402
import server  # noqa: E402
from github_backend import GitHub  # noqa: E402
from jira_backend import Jira  # noqa: E402

FAKE_JIRA = "https://fake-jira.invalid"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def audit_file(monkeypatch, tmp_path):
    """Every test's audit record is a file of its own."""
    monkeypatch.setattr(audit, "FILE", tmp_path / "audit.jsonl")
    return audit.FILE


@pytest.fixture(params=["github", "jira"])
def system(request, monkeypatch, tmp_path):
    """Team Desk's real backend, on a fake system."""
    if request.param == "github":
        backend, answer = GitHub("demo/repo", None), fakes.github
    else:
        backend = Jira(FAKE_JIRA, "demo", "demo", "TD", False)
        answer = fakes.jira
    real = httpx2.AsyncClient
    monkeypatch.setattr(httpx2, "AsyncClient", lambda **kw: real(
        transport=httpx2.MockTransport(answer), **kw))
    monkeypatch.setattr(server, "tickets", backend)
    # a dry run's writes go to a file of the test's own
    monkeypatch.setattr(server, "OUTBOX", tmp_path / "outbox.json")
    return request.param


async def the_user(context, params):
    """The user's answer to any form: priority high, and
    yes to a comment."""
    if params.message.startswith("Post this comment"):
        return ElicitResult(action="accept",
                            content={"post": True})
    return ElicitResult(action="accept",
                        content={"priority": "high"})


@pytest.fixture
async def client(system):
    async with Client(server.mcp, raise_exceptions=True,
                      elicitation_callback=the_user) as c:
        yield c
