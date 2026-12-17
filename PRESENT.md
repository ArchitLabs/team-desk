# Present Team Desk

Say only what you can show. Each line has its proof.

## On a resume: three lines

1. Built an MCP server in Python that lets Claude read and
   file a team's tickets, in GitHub or Jira.
   Proof: `tickets.py`, and `tests/test_tickets.py`, which
   runs every test on both.

2. Deployed it behind HTTPS as two copies, with Keycloak
   sign-in, a role check on every call and an audit record
   of every write.
   Proof: `/health` names two copies, `tests/test_access.py`,
   `audit.py`.

3. Traced every tool call with OpenTelemetry, and cut one
   search from 3.6 s to 1.2 s by overlapping its requests.
   Proof: `git log -1 --format=%s observability`.
   Seven demo tickets.
   Run it on your own and write your own numbers.

## In an interview: five questions

1. What stops a token made for another service?
   Its audience. Keycloak's signature is good, but the token
   names the other service, so it gets a 401. `auth.py`

2. A viewer asks Claude to file a ticket. What happens?
   The role in the token is checked before the tool runs, so
   no form shows and nothing is filed. `access.py`

3. There are two copies. What must they share?
   The key that seals a tool's question to the user, the
   server's name, and the audit record. `compose.yaml`

4. A tool is slow. How do you find out why?
   Open its trace. Seven requests, one after another: the
   queue was slow, not GitHub. `telemetry.py`

5. What happens between a question and the answer?
   The whole system, in order. `README.md`
