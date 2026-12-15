#!/bin/bash
# Call the test gateway's issue-radar-ee API as the dashboard owner.
#
#   GW_HOME=<home> [PORT=5499] bash testenv/api.sh <METHOD> <path> [json]
#
# Signs in with $GW_HOME/token (from `gw.sh token`) into a cookie jar, then calls
# /api/apps/issue-radar-ee<path>. Example:
#   bash testenv/api.sh POST /connect '{"url":"https://<gitlab-host>/ee-probe/calc"}'
set -u
: "${GW_HOME:?}"
B=http://127.0.0.1:${PORT:-5499}
J="$GW_HOME/cookies"
# The sign-in token goes through a curl config file (mode 0600), never the command line where
# the process list would show it (#634; install.sh does the same).
C="$GW_HOME/curlrc"; (umask 077; printf 'url = "%s/?token=%s"\n' "$B" "$(cat "$GW_HOME/token")" > "$C")
curl -s -m 15 -L -c "$J" -b "$J" -o /dev/null -K "$C"; rm -f "$C"
curl -s -m 120 -b "$J" -X "$1" -H "Origin: $B" -H "Content-Type: application/json" \
  ${3:+-d "$3"} "$B/api/apps/issue-radar-ee$2"
echo
