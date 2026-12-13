#!/bin/sh
# A headersHelper for Claude Code: it prints the header Team Desk's service key
# goes in, read from the system keychain when Claude Code connects. The key is in
# no file and no environment variable: Claude Code runs a project's helper without
# the variables whose names look like credentials, so the helper reads a store.
# It runs only once you trust this folder (Claude Code's trust dialog).
key=$(security find-generic-password -s team-desk-service-key -w 2>/dev/null) || {
  echo "no keychain item team-desk-service-key" >&2; exit 1; }
printf '{"Authorization": "Bearer %s"}\n' "$key"
