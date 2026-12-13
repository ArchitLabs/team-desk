# Three ways to send Team Desk's service key

Team Desk over HTTP, without sign-in, refuses any request to `/mcp` that does not carry its service key:
`Authorization: Bearer <the key>`. This folder's `.mcp.json` declares the same local Team Desk three times:

| Server | Its header | What happens |
|---|---|---|
| `team-desk-env` | `Bearer ${TEAMDESK_SERVICE_KEY}` | connects once that variable is set in your shell |
| `team-desk-npm` | `Bearer ${NPM_TOKEN}` | never connects: Claude Code reads `NPM_TOKEN` as empty in a remote server's headers |
| `team-desk-keychain` | from `key-header.sh`, a `headersHelper` | connects once you trust this project, with the key read from the keychain |

Try it, with a key you make up for the purpose:

```bash
# the key: a file for the server, an item in the keychain for the client
openssl rand -hex 24 > /tmp/team-desk-key && chmod 600 /tmp/team-desk-key
security add-generic-password -s team-desk-service-key -a "$USER" -w "$(cat /tmp/team-desk-key)"

# Team Desk, on this machine only
TEAMDESK_SERVICE_KEY_FILE=/tmp/team-desk-key TEAMDESK_BACKEND=local TEAMDESK_PORT=19029 uv run server.py --http

# in another terminal, here
claude mcp list
```

Remove the item afterwards: `security delete-generic-password -s team-desk-service-key`.
