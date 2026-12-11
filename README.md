# Team Desk

An MCP server that gives Claude your team's tickets.

Ask Claude "what is blocking the release?" and it reads the real tickets to answer.

Team Desk is one Python file, `server.py`, built on the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
v2. It has two read-only tools over the GitHub issues of the public repository `ArchitLabs/demo-service`:

| Tool | What it does |
|---|---|
| `list_tickets` | Lists tickets, newest first; filter by state or by a label such as `release-blocker` |
| `get_ticket` | Gets one ticket with its description and comments |

Each tool is a Python function: its type hints become the tool's input schema and its docstring becomes the tool's
description.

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
