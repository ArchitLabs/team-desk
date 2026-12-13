"""Who did what: one record for every write, kept.

The spec's tools page, under Security Considerations,
asks clients to log tool usage for audit purposes. Team
Desk keeps its own record as well, because it is the
only one that knows who asked: it files on GitHub with
its own key, so GitHub names Team Desk's account as the
author of every ticket, never the person.

Each write, done or refused, is one JSON line appended
to TEAMDESK_AUDIT_FILE (audit.jsonl beside the server by
default), and the same line goes to the log on stderr:

    at        when (UTC)
    user      who, from the token of that request
    roles     their Team Desk roles, from the same token
    client    the app they used, as it names itself in
              the request (its word, not proof)
    tool      create_ticket or add_comment
    ticket    the ticket's number
    outcome   filed, commented, already filed, refused...
    trace_id  the call's trace, in the tracing backend

Never the token, never a description or a comment.

Who filed ticket 101?

    uv run audit.py 101
"""
import json
import logging
import os
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

import telemetry

log = logging.getLogger("team-desk.audit")

FILE = Path(os.environ.get("TEAMDESK_AUDIT_FILE")
            or Path(__file__).with_name("audit.jsonl"))

# the client of THIS request, as it names itself
client: ContextVar[str | None] = ContextVar(
    "client", default=None)


def client_of(context) -> str | None:
    """The app's name and version from the request's
    clientInfo (`io.modelcontextprotocol/clientInfo` in
    its _meta); None when it sent none."""
    try:
        info = context.session.client_params.client_info
    except AttributeError:
        return None
    return f"{info.name} {info.version}".strip()


def record(tool: str, user: str, roles, outcome: str,
           ticket: int | None = None,
           title: str | None = None) -> dict:
    """Append one write to the record, and log it."""
    line = {"at": datetime.now(UTC).isoformat(
                timespec="seconds"),
            "user": user, "roles": sorted(roles),
            "client": client.get(), "tool": tool,
            "ticket": ticket, "title": title,
            "outcome": outcome,
            "trace_id": telemetry.trace_id()}
    text = json.dumps(line, ensure_ascii=False)
    # one write per line, appended: copies sharing the
    # file never overwrite each other's lines
    with FILE.open("a", encoding="utf-8") as f:
        f.write(text + "\n")
    log.info("%s", text)
    return line


def who_filed(ticket: int) -> list[dict]:
    """Every record about one ticket, oldest first."""
    if not FILE.exists():
        return []
    lines = [json.loads(t) for t in
             FILE.read_text(encoding="utf-8").splitlines()
             if t.strip()]
    return [r for r in lines if r.get("ticket") == ticket]


if __name__ == "__main__":
    number = int(sys.argv[1])
    found = who_filed(number)
    if not found:
        sys.exit(f"No record of ticket {number} in {FILE}")
    for r in found:
        print(f"#{number} {r['outcome']} by {r['user']} "
              f"({', '.join(r['roles']) or 'no role'}) "
              f"with {r['client'] or 'an unnamed client'}, "
              f"at {r['at']}, trace {r['trace_id'] or '-'}")
