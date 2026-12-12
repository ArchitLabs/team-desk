# Team Desk

An MCP server that gives Claude your team's tickets.

Ask Claude "what is blocking the release?" and it reads the real tickets to answer.

Team Desk is built on the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) v2. It has five tools,
three that read and two that write, over a team's tickets in one of two systems: the GitHub issues of a repository
(by default the public `ArchitLabs/demo-service`), or the work items of a Jira project.

| Tool | What it does |
|---|---|
| `list_tickets` | Lists tickets, newest first: by state, or every ticket with one label such as `release-blocker` |
| `search_tickets` | Finds tickets, open or closed, whose title or description contains some words, such as `VAT` |
| `get_ticket` | Reads one ticket in full: its labels, description and every comment |
| `create_ticket` | Files a new ticket, with a title, a description and labels, and asks the user for its priority |
| `add_comment` | Adds a comment to one ticket |

Each tool is a Python function: its type hints become the tool's input schema and its docstring becomes the tool's
description.

## How the tools are designed

A model picks a tool by reading its name and description, so each one says what it does and when to use it, and
each argument that needs it has a description (`Field(description=...)`). The lists return only the fields a model
needs (number, title, state, labels) and at most `limit` tickets; `get_ticket` returns one ticket in full. Every tool
is marked `readOnlyHint` (`ToolAnnotations(read_only_hint=True)`): it changes nothing, so a client such as Claude Code
may run several calls at once. A hint is only a hint: a client should trust it only from a server it trusts.

The commit before the tag `tool-design` is an exercise: the same server with two vague tools, `fetch` and `get`,
that pass GitHub's raw issues straight through. Check it out (`git checkout tool-design~1`) and ask Claude Code
"Is there a ticket about VAT? What is it waiting on?" to see what vague tools cost.

## What the tools send back

Every tool declares its result's type: `list_tickets` and `search_tickets` return `list[Ticket]`, and `get_ticket`
returns `TicketDetail` (a `Ticket` plus its description and comments). Both are Pydantic models, so the SDK
publishes each tool's `outputSchema` in `tools/list`, sends the value as `structuredContent`, and sends the same
JSON as text in `content`, for clients that read only text. What a tool returns is checked against its schema
before it leaves the server.

When a call was wrong, the tool says so: `get_ticket` with a number GitHub does not have raises a `ToolError`, so
the result is marked `isError: true` and carries the message, which the model reads and can act on (search by words
instead). A pull request's number gets the same kind of error. Anything else that fails, such as GitHub being down,
is left as a crash: the model learns only that the call failed (`Error executing tool get_ticket`), and the reason
goes to the server's log.

Try both from the command line:

```bash
npx @modelcontextprotocol/inspector --cli uv run server.py \
  --method tools/call --tool-name get_ticket --tool-arg number=8

npx @modelcontextprotocol/inspector --cli uv run server.py \
  --method tools/call --tool-name get_ticket --tool-arg number=80
```

The tag before this one, `tool-design`, returns plain dicts and lets the missing ticket crash: ask Claude Code
"Ticket 80 is the VAT one, I think. What is it waiting on?" on both to see the difference.

## Writes: honest hints, safe to repeat

`create_ticket` and `add_comment` change the tracker, so they are not marked read-only. Their annotations say what
they do: `destructive_hint=False` (they only add: nothing is deleted or overwritten) and `idempotent_hint=True`
(calling one again with the same arguments changes nothing more). A client may use the hints, for example Claude
Code repeats an idempotent call to an HTTP server once when the connection drops. A hint is not a permission: the
client's approval is what lets a write run, and in Claude Code's Manual mode you are asked before every call.

A call can be repeated: the answer was slow, the client gave up, and the model (or a person) tried again while the
first call was still on its way. So each write carries an **idempotency key** made from the request itself (a hash
of the title and description, or of the ticket and the comment) and kept in the text, hidden as an HTML comment.
Before writing, the tool looks for that key; if an earlier call already made the ticket, it returns that ticket with
`new: false` instead of filing a second one.

The tools also check their arguments before anything is written: a title of 5 to 120 characters, labels from the
repository's own list, a comment on a ticket that exists.

**Without a token, writes are a dry run.** Writing to GitHub needs a token with access to the repository
(`GITHUB_TOKEN`). Without one, the tools write to `outbox.json` beside `server.py` instead, numbering its tickets from
101, and the reads show the outbox's tickets with GitHub's. Nothing reaches GitHub.

The commit before the tag `write-tools` is an exercise: the same two tools with no hints, no checks and no key. Run
it through a slow link and a ticket can be filed twice.

## Asking the user: elicitation

`create_ticket` needs a priority, and only a person knows how urgent a ticket is. So the model cannot pass one: the
tool asks the user. Its `priority` parameter is filled by a **resolver**, `Resolve(ask_priority)`, which returns
`Elicit(...)`: a question with a one-field form (low, medium, high, urgent). A resolved parameter is not in the tool's
input schema, so the model never sees it and cannot invent it.

A second resolver asks only when the answer matters. A ticket labelled `release-blocker` holds the release, so the user
confirms the label: no, and the label is dropped; Decline, or closing the form, and nothing is filed.

On the current protocol (2026-07-28) the server never calls the client. It answers the `tools/call` with an
`input_required` result that carries the questions; the client asks the user, then calls the tool again with the
answers and the server's `requestState`, which the SDK seals so it cannot be changed on the way. On an older
connection the SDK sends the question as a request instead. The code is the same. Claude Code shows the form in the
terminal. A client that cannot ask, such as the Inspector's command line, gets an error, never a guess.

Never ask for a secret in a form: the spec keeps passwords, tokens and payment details for URL mode, which happens in
the browser and never passes through the client.

The commit before the tag `elicitation` is an exercise: `priority` is a required argument, so the model picks one.

## Two backends: GitHub or Jira

The tools in `server.py` never call GitHub or Jira themselves. They speak to one small interface, `Tickets`
(`tickets.py`): list the tickets, read one, file one, comment on one, and say where one lives. Each system
implements it in its own file and turns its own data into Team Desk's shapes (`Ticket`, `TicketText`,
`TicketDetail`):

| | GitHub (`github_backend.py`) | Jira (`jira_backend.py`) |
|---|---|---|
| A ticket's number | the issue's number | the number in its key: `TD-2` is 2 |
| Title | `title` | `fields.summary` |
| Open or closed | `state` | `fields.status.statusCategory`: closed when it is Done |
| Description, comments | Markdown text | documents (Atlassian Document Format), turned into plain text |
| Listing | `GET /issues` | JQL search: `GET /rest/api/3/search/jql` |

`Tickets` is a `typing.Protocol`: any class with those methods is one, without inheriting from it.

Choose the system with `TEAMDESK_BACKEND` when the server starts: `github` (the default) or `jira`. Anything else
stops the server with a message. Claude sees the same five tools, with the same schemas and the same server
instructions, either way, so the same question gets the same kind of answer from either system.

Jira needs `JIRA_URL` (`https://<your-site>.atlassian.net`), `JIRA_EMAIL` and `JIRA_API_TOKEN` (an
[Atlassian API token](https://id.atlassian.com/manage-profile/security/api-tokens), sent as basic auth), and
optionally `JIRA_PROJECT` (the project's key, `TD` by default). Without them the server stops and names what is
missing. The same token that reads can write, so Jira's writes are a dry run until you also set `JIRA_WRITES=yes`.

The commit before the tag `two-backends` is an exercise: the Jira backend reads a description as if it were text,
like GitHub's. Jira sends a document, so every read on Jira fails, and the reason is only in the server's log.

## Run it

You need [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/ArchitLabs/team-desk.git
cd team-desk
uv sync
```

Add it to Claude Code. It runs as a local process, and Claude Code talks to it over stdin and stdout (stdio):

```bash
claude mcp add --transport stdio team-desk -- uv run --directory "$PWD" server.py
```

Then ask Claude about the tickets, or check the connection with `/mcp`. To let the write tools reach GitHub, give the
server a token: `claude mcp add --transport stdio --env GITHUB_TOKEN=<token> team-desk -- uv run --directory "$PWD" server.py`.

For Jira, put its settings in the server's environment, for example in a project's `.mcp.json`, where Claude Code
expands `${VAR}` from your own environment when it starts the server:

```json
{
  "mcpServers": {
    "team-desk": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/team-desk", "server.py"],
      "env": {
        "TEAMDESK_BACKEND": "${TEAMDESK_BACKEND:-github}",
        "JIRA_URL": "${JIRA_URL:-}",
        "JIRA_EMAIL": "${JIRA_EMAIL:-}",
        "JIRA_API_TOKEN": "${JIRA_API_TOKEN:-}"
      }
    }
  }
}
```

Then `TEAMDESK_BACKEND=jira claude` asks Jira, and plain `claude` asks GitHub. Keep tokens out of files you commit.

The server logs to stderr. Never print to stdout in a stdio server: stdout carries the protocol's messages.

## Check it with the MCP Inspector

Before Claude sees a change, call the tools yourself. The
[MCP Inspector](https://modelcontextprotocol.io/docs/tools/inspector) is the
reference tool for testing MCP servers: a client with no model. It needs
Node.js 22.23.4+, 24.22.1+ or 26.12.1+.

Open it in your browser, from the project's folder:

```bash
npx @modelcontextprotocol/inspector uv run server.py
```

It prints an address with a token. Keep the token private: the Inspector
can start programs on your machine, and the token guards that.

Or check from the command line:

```bash
npx @modelcontextprotocol/inspector --cli uv run server.py \
  --method tools/list

npx @modelcontextprotocol/inspector --cli uv run server.py \
  --method tools/call --tool-name list_tickets \
  --tool-arg label=release-blocker
```

## Versions

Each tag is a working state of the project, from the first two tools to a deployed, secured server.

## License

MIT
