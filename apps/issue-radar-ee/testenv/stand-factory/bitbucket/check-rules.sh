#!/bin/bash
# Live check of the branch rules on the seeded repository (EE/calc): a direct push to main must be refused
# for every account, the merger included. Runs as root on the stand; prints no secret.
set -uo pipefail
STATE=${BITBUCKET_STATE:-/root/ee-bitbucket}
PORT=${BITBUCKET_PORT:-7990}
PROJECT=${BITBUCKET_PROJECT:-EE}
REMOTE=http://127.0.0.1:$PORT/scm/${PROJECT,,}/${BITBUCKET_REPO:-calc}.git
FAIL=0
for who in ee-merger ee-crew-alpha ee-operator; do
  W=$(mktemp -d)
  AUTH=$(printf '%s:%s' "$who" "$(cat "$STATE/tokens/$who")" | base64 -w0)
  export HOME=/nonexistent GIT_TERMINAL_PROMPT=0 GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_COUNT=1 \
    GIT_CONFIG_KEY_0=http.extraHeader GIT_CONFIG_VALUE_0="Authorization: Basic $AUTH"
  if ! git clone -q "$REMOTE" "$W/r" 2>"$W/err"; then
    echo "error    $who cannot clone: $(tail -n 1 "$W/err" | cut -c1-160)"; FAIL=1; rm -rf "$W"; continue
  fi
  git -C "$W/r" -c user.name="$who" -c user.email="$who@example.invalid" commit -q --allow-empty -m "direct push probe"
  if git -C "$W/r" push -q origin main 2>"$W/err"; then
    echo "error    $who pushed to main directly"; FAIL=1
  else
    echo "ok       direct push to main refused for $who: $(grep -a -m1 -i -E 'pull request|read-only|permission|reject' "$W/err" | sed 's/^remote: *//' | cut -c1-110)"
  fi
  BR="probe/$who"
  if git -C "$W/r" push -q origin "HEAD:refs/heads/$BR" 2>"$W/err"; then
    echo "ok       $who can push a feature branch"
    git -C "$W/r" push -q origin ":refs/heads/$BR" 2>/dev/null
  else
    echo "error    $who cannot push a feature branch: $(tail -n 1 "$W/err" | cut -c1-160)"; FAIL=1
  fi
  rm -rf "$W"
done
exit $FAIL
