"""Is a secret in the repository? Run it before every push:

    uv run tools/check_secrets.py            the files git tracks
    uv run tools/check_secrets.py --history  every commit, too

It looks for three things, and prints where each is and
what kind it is, never the value:
- in any .mcp.json, a server's `env` or `headers` value
  for a credential that is written out instead of read
  from a variable (`${NAME}` or `${NAME:-default}`);
- a URL that carries a credential in its query string
  (`?token=`, `?key=`, ...): URLs are logged everywhere;
- a string shaped like a known token (GitHub, Atlassian,
  Slack, AWS, Anthropic, a private key).

A secret found in history is still a secret: removing
the line does not remove the commit. Revoke the token
and make a new one, then fix the file.
"""
import json
import re
import subprocess
import sys

SHAPES = {
    "a GitHub token": r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_\w{20,}",
    "an Atlassian token": r"\bATATT[A-Za-z0-9_\-=]{20,}",
    "a Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "an AWS key": r"\bAKIA[0-9A-Z]{16}\b",
    "an Anthropic key": r"\bsk-ant-[A-Za-z0-9_\-]{6,}",
    "a private key": r"-----BEGIN [A-Z ]*PRIVATE KEY",
}
IN_QUERY = re.compile(r"https?://[^\s\"']*[?&](?:access_)?(?:token|key|api_?key|secret|password)=", re.I)
REFERENCE = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*(?::-[^}]*)?\}")
# a name that holds a credential
CREDENTIAL = re.compile(r"(?i)token|secret|password|key|auth")
# what may stay around a reference: an auth scheme
SCHEME = {"", "Bearer", "Basic", "Token"}
# this file names the shapes, and the tests feed it examples
SKIP = ("tools/check_secrets.py", "tests/")


def mcp_json(path: str, text: str) -> list[str]:
    """A credential written out in a .mcp.json server's env
    or headers."""
    try:
        servers = json.loads(text).get("mcpServers", {})
    except (ValueError, AttributeError):
        return [f"{path}: not valid JSON, so not checked"]
    found = []
    for name, server in servers.items():
        for field in ("env", "headers"):
            for key, value in (server.get(field) or {}).items():
                rest = REFERENCE.sub("", str(value)).strip()
                if CREDENTIAL.search(key) and rest not in SCHEME:
                    found.append(f"{path}: server {name}, {field} {key} is written out, "
                                 "not read from a variable")
    return found


def kinds(line: str) -> list[str]:
    """What kinds of secret one line holds."""
    found = ["a credential in a URL's query string"] if IN_QUERY.search(line) else []
    return found + [kind for kind, shape in SHAPES.items() if re.search(shape, line)]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def tracked() -> list[str]:
    """The files git tracks, as they are now."""
    found = []
    for path in git("ls-files").splitlines():
        if path.startswith(SKIP):
            continue
        try:
            text = open(path, encoding="utf-8").read()
        except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
            continue
        if path.endswith(".mcp.json"):
            found += mcp_json(path, text)
        for n, line in enumerate(text.splitlines(), 1):
            found += [f"{path}:{n}: {kind}" for kind in kinds(line)]
    return found


def history() -> list[str]:
    """Every commit on every branch and tag: each .mcp.json
    as that commit left it, and every line it added."""
    found = set()
    for commit in git("log", "--all", "--format=%H", "--", "*.mcp.json").split():
        for path in git("show", "--name-only", "--format=", commit).splitlines():
            if not path.endswith(".mcp.json"):
                continue
            try:
                text = git("show", f"{commit}:{path}")
            except subprocess.CalledProcessError:
                continue   # the commit deleted it
            found |= {f"commit {commit[:7]}, {f}" for f in mcp_json(path, text)}
    commit = path = ""
    for line in git("log", "--all", "-p", "--no-color", "--format=commit %H").splitlines():
        if line.startswith("commit "):
            commit = line.split()[1][:7]
        elif line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
        elif line.startswith("+") and path and not path.startswith(SKIP):
            found |= {f"commit {commit}, {path}: {kind}" for kind in kinds(line[1:])}
    return sorted(found)


def main() -> int:
    whole = "--history" in sys.argv[1:]
    found = history() if whole else tracked()
    for f in found:
        print(f)
    where = "in any commit" if whole else "in the files git tracks"
    print(f"{len(found)} secret(s) found {where}" if found else f"no secrets found {where}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
