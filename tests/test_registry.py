"""server.json, what the MCP Registry would list: it says
what Team Desk is today. `mcp-publisher validate` checks its
shape; these check what it cannot. No network."""
import json
import re
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).parent.parent
LISTED = json.loads((ROOT / "server.json").read_text())
PROJECT = tomllib.loads(
    (ROOT / "pyproject.toml").read_text())["project"]
PUBLISH = (ROOT / ".github/workflows/publish-mcp.yml").read_text()


def test_the_name_is_the_repositorys_account():
    owner = urlsplit(LISTED["repository"]["url"]).path.split("/")[1]
    namespace, name = LISTED["name"].split("/")
    assert namespace == f"io.github.{owner}"
    assert name == PROJECT["name"]


def test_the_version_is_the_projects():
    assert LISTED["version"] == PROJECT["version"]


def test_the_description_fits():
    assert 1 <= len(LISTED["description"]) <= 100


def test_it_points_at_the_server_not_at_a_package():
    # no package: Team Desk is not on PyPI, and a listing
    # must never name something that is not there
    assert "packages" not in LISTED
    [remote] = LISTED["remotes"]
    assert remote["type"] == "streamable-http"
    url = urlsplit(remote["url"])
    assert url.scheme == "https" and url.path == "/mcp"


def test_it_holds_no_secret():
    # it is public for good: no header, no token, no address
    # of a person
    text = json.dumps(LISTED)
    assert "headers" not in text and "@" not in text
    assert not re.search(r"token|key|secret", text, re.I)


def test_publishing_is_started_by_hand_only():
    on = PUBLISH.split("\non:\n")[1].split("\njobs:")[0]
    assert "workflow_dispatch:" in on
    assert "push" not in on and "schedule" not in on
    assert f"inputs.confirm == '{LISTED['name']}'" in PUBLISH
