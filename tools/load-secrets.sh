# Team Desk's secrets, from your system keychain into this shell's environment, for
# the ${NAME} references in .mcp.json. Source it, then start Claude Code:
#
#   source tools/load-secrets.sh && claude
#
# Each secret is a keychain item named team-desk-<name>. Add one once (macOS asks
# for the value, so it is never in your shell history):
#
#   security add-generic-password -s team-desk-github-token -a "$USER" -w
#
# On Linux, use `secret-tool store` and `secret-tool lookup` instead of `security`.
# It prints the names it set, never a value.
for pair in GITHUB_TOKEN:team-desk-github-token \
            JIRA_EMAIL:team-desk-jira-email \
            JIRA_API_TOKEN:team-desk-jira-token; do
  name=${pair%%:*} item=${pair#*:}
  if value=$(security find-generic-password -s "$item" -w 2>/dev/null); then
    export "$name=$value"
    echo "$name: set, from the keychain item $item"
  else
    echo "$name: no keychain item $item, left as it was"
  fi
done
unset pair name item value
