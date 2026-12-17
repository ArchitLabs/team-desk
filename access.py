"""Who may do what: Team Desk checks the caller's role on
every call.

Keycloak signs people in and puts their Team Desk roles
in the access token, as the claim `roles`. Team Desk
reads them from the token of each request (never from a
session, never from a choice made at sign-in), and
decides there and then:

    viewer      reads tickets and runbooks
    developer   reads, files tickets and comments

A tool with no rule below is refused: a new tool is
closed until someone says who may use it.

Each caller also has a budget of calls a minute, so one
person (or one runaway agent) can't use up the server or
its GitHub quota for everyone else.
"""
import logging
import os
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from mcp.server.auth.middleware.auth_context import (
    get_access_token)
from mcp.server.mcpserver.exceptions import ToolError

import audit

log = logging.getLogger("team-desk.access")

READ, WRITE = "read", "write"

# Which roles may do what
ROLES = {
    READ: {"viewer", "developer"},
    WRITE: {"developer"},
}

# What each tool does. None: anyone signed in
TOOLS = {
    "whoami": None,
    "list_tickets": READ,
    "show_board": READ,
    "search_tickets": READ,
    "search_all": READ,
    "get_ticket": READ,
    "search_docs": READ,
    "create_ticket": WRITE,
    "add_comment": WRITE,
}


@dataclass(frozen=True)
class Caller:
    """Who is calling, as the token says."""

    user: str
    roles: frozenset[str]

    def may(self, what: str | None) -> bool:
        return what is None or bool(self.roles & ROLES[what])


# No sign-in (stdio, or HTTP on this machine without
# TEAMDESK_ISSUER): the person who started Team Desk is
# the only caller, and may do everything
LOCAL = Caller("local", frozenset({"developer"}))


def caller() -> Caller:
    """The caller of THIS request, from its token."""
    access_token = get_access_token()
    if access_token is None:
        return LOCAL
    claims = access_token.claims or {}
    user = (claims.get("preferred_username")
            or access_token.subject or access_token.client_id)
    return Caller(user, frozenset(claims.get("roles", [])))


def refusal(tool: str, who: Caller) -> str | None:
    """Why `who` may not call `tool`; None: allowed."""
    if tool not in TOOLS:
        return f"Refused: {tool} has no access rule."
    what = TOOLS[tool]
    if who.may(what):
        return None
    need = " or ".join(sorted(ROLES[what]))
    has = ", ".join(sorted(who.roles)) or "no Team Desk role"
    return (f"Refused: {tool} needs the {need} role. "
            f"{who.user} has {has}. Ask a Team Desk admin "
            "for the role; signing in again won't change it.")


class Budget:
    """At most `per_minute` calls in any 60 s, per caller.
    In memory: each copy of Team Desk counts its own."""

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.calls: dict[str, deque[float]] = defaultdict(deque)

    def wait(self, user: str, now: float | None = None) -> int:
        """Seconds until `user` may call again; 0: now
        (and the call is counted)."""
        now = time.monotonic() if now is None else now
        calls = self.calls[user]
        while calls and now - calls[0] >= 60:
            calls.popleft()
        if len(calls) >= self.per_minute:
            return int(60 - (now - calls[0])) + 1
        calls.append(now)
        return 0


budget = Budget(int(os.environ.get(
    "TEAMDESK_CALLS_PER_MINUTE", "30")))


def check(tool: str) -> Caller:
    """Before ANY tool runs (and before it asks the user
    anything): the caller's role, then their budget.
    Refused: a ToolError, which the model reads and tells
    the user. Allowed: who is calling."""
    who = caller()
    roles = ", ".join(sorted(who.roles)) or "-"
    if why := refusal(tool, who):
        log.warning("%s (%s): %s refused", who.user, roles,
                    tool)
        if TOOLS.get(tool) == WRITE:   # a refused write too
            audit.record(tool, who.user, who.roles,
                         "refused: no role to write")
        raise ToolError(why)
    if who is not LOCAL and (wait := budget.wait(who.user)):
        log.warning("%s: %s refused, over %s calls a minute",
                    who.user, tool, budget.per_minute)
        if TOOLS.get(tool) == WRITE:
            audit.record(tool, who.user, who.roles,
                         "refused: over the budget")
        raise ToolError(
            f"Slow down: {who.user} may make "
            f"{budget.per_minute} tool calls a minute. "
            f"Try again in {wait} s.")
    log.info("%s (%s): %s", who.user, roles, tool)
    return who
