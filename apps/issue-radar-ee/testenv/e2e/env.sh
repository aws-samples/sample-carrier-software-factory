# Common settings and helpers for the v0.1 e2e on a seeded GitLab stand.
# Source it:  . testenv/e2e/env.sh
#
# Settings (environment, with defaults):
#   E2E_ROOT     ~/ir-ee-e2e         everything of one run: home/, run/ (logs, evidence)
#   STAND        ~/issue-radar-ee-stand/<host>   the seed's output folder (testenv/stand-seed.sh)
#   GITLAB_URL   required            the stand GitLab web address; install-gw.sh alone runs
#                                    without it (a trial gateway on GitHub), then STAND is required
#   TRIAL_RUN    unset               a life-cycle trial's run folder (docs/designs/lifecycle-stand.md):
#                                    gw() passes it on, the open shim writes <TRIAL_RUN>/opened
#   REDMINE_URL  http://127.0.0.1:13000   the stand Redmine, through an SSM port-forward
#   E2E_PORT     5515                the test gateway's port (127.0.0.1 only)
#   KIRO_API_KEY_FILE  $E2E_ROOT/kiro-api-key   0600 file: the Kiro API key the crews sign in with
#   E2E_PROFILE  standalone          Kiro Crew's KIROCREW_PROFILE inside the test machine
#                                    (standalone: the open-source edition a user installs)
#
# Nothing here prints a secret. Tokens are read from the run's own copy of
# secrets.yaml into variables and passed to curl through a header file
# descriptor, never as an argument.

# A scenario needs the stand GitLab; install-gw.sh sets E2E_GITLAB_OPTIONAL before sourcing
# this, because a trial gateway on GitHub has none (lifecycle-stand.md, step 5).
if [ -n "${GITLAB_URL:-}" ]; then
  E2E_HOST=$(printf '%s' "$GITLAB_URL" | sed -E 's#^[a-z]+://([^/:]+).*#\1#')
  STAND=${STAND:-$HOME/issue-radar-ee-stand/$E2E_HOST}
elif [ -n "${E2E_GITLAB_OPTIONAL:-}" ]; then
  : "${STAND:?without GITLAB_URL, set STAND to the stand folder}"
  GITLAB_URL="" E2E_HOST=""
else
  : "${GITLAB_URL:?set GITLAB_URL to the stand GitLab web address}"
fi
E2E_ROOT=${E2E_ROOT:-$HOME/ir-ee-e2e}
TRIAL_RUN=${TRIAL_RUN:-}
REDMINE_URL=${REDMINE_URL:-http://127.0.0.1:13000}
E2E_PORT=${E2E_PORT:-5515}
KIRO_API_KEY_FILE=${KIRO_API_KEY_FILE:-$E2E_ROOT/kiro-api-key}
H=$E2E_ROOT/home                 # the test machine's HOME: nothing of the real one is used
RUN=$E2E_ROOT/run                # step log, ledger, evidence
CFG=$H/stand                     # the configs and secrets.yaml the gateway reads (0700/0600)
E2E_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export E2E_ROOT STAND REDMINE_URL E2E_PORT KIRO_API_KEY_FILE H RUN CFG E2E_DIR GITLAB_URL E2E_HOST TRIAL_RUN

case "$E2E_ROOT/" in "$HOME/.kiro/crew/"*|/tmp/*|/private/tmp/*)
  echo "E2E_ROOT must be outside ~/.kiro/crew and /tmp" >&2; return 2 2>/dev/null || exit 2 ;; esac

# PATH of the test machine: the open and xdg-open shim first (install-gw.sh writes it:
# a page the agent opens is written down, not opened), its own ~/.local/bin (Kiro Crew,
# kiro-cli), its own bin/ (the real glab or gh), its python3 with PyYAML (the factory
# merger step), then the system. No other `kirocrew` on PATH, no real-home folders.
E2E_SHELL=${E2E_SHELL:-$( [ "$(uname)" = Darwin ] && echo /bin/zsh || echo /bin/bash )}
E2E_OPEN_SHIM=$H/open-shim
E2E_PATH="$E2E_OPEN_SHIM:$H/.local/bin:$H/bin:$H/py/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

# gw <cmd...>: run a command as the test machine's user would, from scratch.
gw() {
  env -i HOME="$H" USER="$USER" LOGNAME="$USER" SHELL="$E2E_SHELL" LANG=en_US.UTF-8 \
    PATH="$E2E_PATH" TMPDIR="$H/tmp/" KIROCREW_PORT="$E2E_PORT" \
    KIROCREW_PROFILE="${E2E_PROFILE:-standalone}" KIRO_NO_AUTO_UPDATE=1 \
    KIROCREW_SKIP_MODEL_DOWNLOAD=1 KAK="$KIRO_API_KEY_FILE" TRIAL_RUN="$TRIAL_RUN" \
    bash -c '[ -r "$KAK" ] && export KIRO_API_KEY="$(cat "$KAK")"; unset KAK; exec "$@"' _ "$@"
}

# tok <key>: one value of the run's secrets.yaml (never printed by callers).
tok() { awk -v k="$1" -F': ' '$1==k{v=$2; gsub(/^"|"[[:space:]]*(#.*)?$/,"",v); print v}' "$CFG/secrets.yaml"; }

# gl <secrets key> <METHOD> <api path> [curl args...]: GitLab REST call as that role.
gl() {
  local k=$1 m=$2 p=$3; shift 3
  curl -sS -m 60 -X "$m" -H @<(printf 'PRIVATE-TOKEN: %s\n' "$(tok "$k")") "$GITLAB_URL/api/v4/$p" "$@"
}

# rmq <secrets key> <METHOD> <path> [json]: Redmine REST call as that role.
rmq() {
  local k=$1 m=$2 p=$3
  curl -sS -m 60 -X "$m" -H @<(printf 'X-Redmine-API-Key: %s\n' "$(tok "$k")") \
    -H 'Content-Type: application/json' ${4:+-d "$4"} "$REDMINE_URL$p"
}

# api <METHOD> <path> [json]: the app API as the dashboard owner (cookie session).
api() {
  local B="http://127.0.0.1:$E2E_PORT" J="$RUN/cookies"
  if [ ! -s "$J" ] || ! grep -q kirocrew "$J" 2>/dev/null; then
    # The sign-in URL goes through a config on a file descriptor, not argv (ps).
    curl -s -m 15 -L -c "$J" -b "$J" -o /dev/null -K <(printf 'url = "%s/?token=%s"\n' "$B" "$(cat "$RUN/gw-token")")
  fi
  curl -s -m 180 -b "$J" -X "$1" -H "Origin: $B" -H "Content-Type: application/json" \
    ${3:+-d "$3"} "$B/api/apps/issue-radar-ee$2"
}

# mint_token: a dashboard sign-in token into $RUN/gw-token (0600), not printed.
mint_token() {
  local u; u=$(gw kirocrew token --port "$E2E_PORT" 2>/dev/null | grep -oE 'https?://[^ ]+token=[^ &]+' | tail -1)
  [ -n "$u" ] || { echo "no token from kirocrew token" >&2; return 1; }
  (umask 077; printf '%s' "${u##*token=}" > "$RUN/gw-token"); rm -f "$RUN/cookies"
}

# step <id> <status> <expected> <actual> [account_expected] [account_actual]
step() {
  [ -s "$RUN/steps.jsonl" ] || uv run --no-project --quiet python "$E2E_DIR/step.py" init "$RUN" "$E2E_DIR/scenario.v0.1.md"
  uv run --no-project --quiet python "$E2E_DIR/step.py" log "$RUN" "$@"; }

# login_of <secrets key>: the forge username of a role (read from GitLab).
login_of() { gl "$1" GET user | jq -r .username; }

# poll <seconds> <interval> <cmd...>: run cmd until it succeeds or time is up.
poll() {
  local end=$(( $(date +%s) + $1 )) iv=$2; shift 2
  while :; do "$@" && return 0; [ "$(date +%s)" -ge "$end" ] && return 1; sleep "$iv"; done
}

now() { date -u +%Y-%m-%dT%H:%M:%SZ; }
enc() { jq -rn --arg v "$1" '$v|@uri'; }
