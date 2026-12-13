"""Where Team Desk's secrets come from: never a file in
the repository.

Each secret is read from the environment, `NAME`, or
from a file the environment names, `NAME_FILE`. The
file is how a container gets one (compose.yaml mounts
each secret at /run/secrets/<name>): a file is not in
`docker inspect`, nor in what a child process inherits.

`uv run server.py --credentials` says which secrets are
set, and from where. It never prints a value.
"""
import os
from pathlib import Path

# The secrets Team Desk can use, and what each is for
SECRETS = {
    "GITHUB_TOKEN": "writes to GitHub; without it, a dry run",
    "JIRA_API_TOKEN": "reads and writes Jira",
    "TEAMDESK_STATE_KEY": "seals a question's state across copies",
    "TEAMDESK_SERVICE_KEY": "lets a service call Team Desk over HTTP",
}


def secret(name: str) -> str | None:
    """The secret's value: from NAME, else from the file
    NAME_FILE names. None when neither is set."""
    if value := os.environ.get(name):
        return value
    if path := os.environ.get(f"{name}_FILE"):
        if not Path(path).is_file():
            raise SystemExit(f"{name}_FILE names {path}, "
                             "which is not a file")
        return Path(path).read_text().strip() or None
    return None


def source(name: str) -> str:
    """Where a secret comes from, in words: never its
    value."""
    if os.environ.get(name):
        return "set, from the environment"
    if path := os.environ.get(f"{name}_FILE"):
        if Path(path).is_file() and Path(path).read_text().strip():
            return f"set, from the file {path}"
        return f"MISSING: {name}_FILE names {path}, which is empty or absent"
    return "not set"


def report() -> str:
    """One line a secret: its name, where it comes from,
    and what it is for."""
    return "\n".join(f"{name:<21} {source(name)}  ({why})"
                     for name, why in SECRETS.items())
