"""The team's runbooks: Markdown files in runbooks/.

server.py serves them as resources at
docs://runbooks/{name}, searches them, and picks
the one that fits a ticket. Adding a runbook is
adding a file: no code changes.
"""
import re
from pathlib import Path

from mcp.shared.path_security import safe_join

RUNBOOKS = Path(__file__).with_name("runbooks")


def names() -> list[str]:
    """Every runbook's name: its file name without .md."""
    return sorted(p.stem for p in RUNBOOKS.glob("*.md"))


def text(name: str) -> str | None:
    """One runbook's Markdown, or None if there is none.
    safe_join refuses a name that leaves the folder."""
    path = safe_join(RUNBOOKS, f"{name}.md")
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")


def title(name: str) -> str:
    """The runbook's first heading."""
    return text(name).splitlines()[0].lstrip("# ")


def keywords(name: str) -> list[str]:
    """The words its Keywords: line lists."""
    found = re.search(r"^Keywords: (.+)$", text(name), re.M)
    return [k.strip() for k in found.group(1).split(",")] if found else []


def search(words: str) -> list[str]:
    """Runbooks whose text holds every word, best first:
    a word in the Keywords: line counts most."""
    want = words.lower().split()
    hits = []
    for name in names():
        body = text(name).lower()
        if all(w in body for w in want):
            score = sum(w in keywords(name) for w in want)
            hits.append((-score, name))
    return [name for _, name in sorted(hits)]


def best_for(ticket: str) -> str | None:
    """The runbook whose keywords a ticket's text holds
    most often, or None when no keyword appears."""
    words = set(re.findall(r"[a-z0-9-]+", ticket.lower()))
    joined = " ".join(re.findall(r"[a-z0-9-]+", ticket.lower()))
    def score(name: str) -> int:
        return sum((k in words) if " " not in k
                   else (k in joined) for k in keywords(name))
    best = max(names(), key=score, default=None)
    return best if best and score(best) > 0 else None
