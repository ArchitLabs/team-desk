# Team Desk

An MCP server that gives Claude your team's tickets.

Ask Claude "what is blocking the release?" and it reads the real tickets to answer.

Today Team Desk has two read-only tools over the GitHub issues of one repository:

| Tool | What it does |
|---|---|
| `list_tickets` | Lists tickets, newest first; filter by state or by a label such as `release-blocker` |
| `get_ticket` | Gets one ticket with its description and comments |

## Run it

You need Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/ArchitLabs/team-desk.git
cd team-desk
uv sync
```

Add it to Claude Code (it runs as a local process over stdio):

```bash
claude mcp add team-desk -- uv run --directory "$PWD" server.py
```

Then ask Claude about your tickets, or check the connection with `/mcp`.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `TEAM_DESK_REPO` | `ArchitLabs/demo-service` | The repository whose issues are the tickets (`owner/name`) |
| `GITHUB_TOKEN` | unset | Optional. Raises GitHub's rate limit; a public repository works without it |

Never put a token in a file you commit.

## Versions

Each tag is a working state of the project, from the first two tools to a deployed, secured server.

## License

MIT
