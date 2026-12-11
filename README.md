# Team Desk

An MCP server that gives Claude your team's tickets.

Ask Claude "what is blocking the release?" and it reads the real tickets to answer.

Team Desk is one Python file, `server.py`, built on the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
v2. It has three read-only tools over the GitHub issues of the public repository `ArchitLabs/demo-service`:

| Tool | What it does |
|---|---|
| `list_tickets` | Lists tickets, newest first: by state, or every ticket with one label such as `release-blocker` |
| `search_tickets` | Finds tickets, open or closed, whose title or description contains some words, such as `VAT` |
| `get_ticket` | Reads one ticket in full: its labels, description and every comment |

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

Then ask Claude about the tickets, or check the connection with `/mcp`.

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
