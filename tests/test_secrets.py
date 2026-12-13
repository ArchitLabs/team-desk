"""No secret in the repository, secrets read from the
environment or a file, and the service key checked."""
import importlib.util
import json
from pathlib import Path

import pytest

import credentials
import server

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "check_secrets", ROOT / "tools" / "check_secrets.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

# invented for these tests: never a real token
FAKE = "fake-value-for-a-test"


def test_mcp_json_reads_every_credential_from_a_variable():
    for path in ROOT.rglob(".mcp.json"):
        if ".venv" not in path.parts:
            assert check.mcp_json(str(path), path.read_text()) == []


def test_a_written_out_token_is_found():
    text = json.dumps({"mcpServers": {"s": {
        "env": {"GITHUB_TOKEN": FAKE, "JIRA_URL": "https://x.example"},
        "headers": {"Authorization": f"Bearer {FAKE}"}}}})
    found = check.mcp_json(".mcp.json", text)
    assert len(found) == 2
    assert all(FAKE not in f for f in found)   # never the value


def test_references_and_a_scheme_are_fine():
    text = json.dumps({"mcpServers": {"s": {
        "env": {"GITHUB_TOKEN": "${GITHUB_TOKEN:-}"},
        "headers": {"Authorization": "Bearer ${SERVICE_KEY}"}}}})
    assert check.mcp_json(".mcp.json", text) == []


def test_a_token_in_a_query_string_is_found():
    assert check.kinds("https://mcp.example.com/mcp?token=abc") == [
        "a credential in a URL's query string"]
    assert check.kinds("https://mcp.example.com/mcp?page=2") == []


def test_a_secret_from_the_environment_or_a_file(monkeypatch, tmp_path):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN_FILE", raising=False)
    assert credentials.secret("GITHUB_TOKEN") is None
    (tmp_path / "github_token").write_text(FAKE + "\n")
    monkeypatch.setenv("GITHUB_TOKEN_FILE", str(tmp_path / "github_token"))
    assert credentials.secret("GITHUB_TOKEN") == FAKE
    monkeypatch.setenv("GITHUB_TOKEN", "from-the-environment")
    assert credentials.secret("GITHUB_TOKEN") == "from-the-environment"


def test_the_report_never_prints_a_value(monkeypatch):
    monkeypatch.setenv("JIRA_API_TOKEN", FAKE)
    report = credentials.report()
    assert "JIRA_API_TOKEN" in report and "from the environment" in report
    assert FAKE not in report


async def call(app, headers):
    """One request to /mcp; the status the app answers."""
    sent = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        sent.append(message)
    scope = {"type": "http", "method": "POST", "path": "/mcp",
             "headers": headers, "query_string": b""}
    await app(scope, receive, send)
    return sent[0]["status"]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_the_service_key_is_checked():
    async def inner(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b""})
    app = server.ServiceKey(inner, FAKE)
    assert await call(app, []) == 401
    assert await call(app, [(b"authorization", b"Bearer wrong")]) == 401
    assert await call(app, [(b"authorization", f"Bearer {FAKE}".encode())]) == 200
