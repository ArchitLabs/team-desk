"""The two packages, a desktop extension (manifest.json)
and a Claude Code plugin (.claude-plugin/): both say what
Team Desk is today, and neither holds a secret. No network."""
import json
import re
import tomllib
from pathlib import Path

import pytest

import server

ROOT = Path(__file__).parent.parent
EXTENSION = json.loads((ROOT / "manifest.json").read_text())
PLUGIN = json.loads(
    (ROOT / ".claude-plugin/plugin.json").read_text())
PROJECT = tomllib.loads(
    (ROOT / "pyproject.toml").read_text())["project"]
PACKED = {line[2:] for line in
          (ROOT / ".mcpbignore").read_text().splitlines()
          if line.startswith("!/")}


def test_both_have_the_projects_version():
    assert EXTENSION["version"] == PROJECT["version"]
    assert PLUGIN["version"] == PROJECT["version"]


def test_both_start_the_same_server():
    bundle = EXTENSION["server"]["mcp_config"]
    plugin = PLUGIN["mcpServers"]["team-desk"]
    assert bundle["command"] == plugin["command"] == "uv"
    assert bundle["env"] == plugin["env"]
    assert [a.replace("${__dirname}", "HERE")
            for a in bundle["args"]] == [
        a.replace("${CLAUDE_PLUGIN_ROOT}", "HERE")
        for a in plugin["args"]]


def test_the_extension_lets_the_host_install_python():
    # compiled packages (pydantic) can't travel in a bundle
    assert EXTENSION["server"]["type"] == "uv"
    assert {"pyproject.toml", "uv.lock"} <= PACKED


@pytest.mark.anyio
async def test_the_extension_names_every_tool():
    tools = {t.name for t in await server.mcp.list_tools()}
    assert {t["name"] for t in EXTENSION["tools"]} == tools


def test_everything_the_server_needs_is_packed():
    modules = {p.name for p in ROOT.glob("*.py")}
    todo, needed = ["server.py"], set()
    while todo:
        name = todo.pop()
        needed.add(name)
        found = re.findall(r"^\s*(?:import|from) (\w+)",
                           (ROOT / name).read_text(), re.M)
        todo += [f"{m}.py" for m in found
                 if f"{m}.py" in modules - needed]
    assert needed | {"runbooks"} <= PACKED


def test_every_page_the_server_reads_is_packed():
    """A missing page gives no warning when the bundle is
    packed, and the server it holds does not start."""
    code = "".join((ROOT / name).read_text()
                   for name in PACKED if name.endswith(".py"))
    pages = set(re.findall(r"[\"']([\w-]+\.html)[\"']", code))
    assert "board.html" in pages   # show_board's view
    assert pages <= PACKED


def test_no_package_holds_a_secret():
    for settings in (EXTENSION["user_config"],
                     PLUGIN["userConfig"]):
        token = settings["github_token"]
        assert token["sensitive"] is True
        # empty, so a missing token is a dry run
        assert token["default"] == ""
    assert not PACKED & {".env", "secrets", "outbox.json",
                         "audit.jsonl", ".venv"}
