#!/bin/bash
# Isolated local test gateway for issue-radar-ee, next to the operator's own one.
#
#   VENV=<venv> GW_HOME=<home> [PORT=5499] [APPROVAL=yolo] bash testenv/gw.sh <cmd>
#
#   setup            first run: write the gateway's own kiro-cli agent specs
#   start | stop     the gateway (loopback, PORT)
#   token            mint a dashboard token into $GW_HOME/token (0600, never printed)
#   cli <args...>    run `kirocrew <args>` against this home
#
# GW_HOME must NOT be under ~/.kiro/crew: kiro-cli refuses to start there.
# The environment is rebuilt from scratch (env -i) so nothing of the caller's
# session (TMPDIR, KIROCREW_*, GITLAB_*) leaks into the test gateway.
set -u
: "${VENV:?set VENV to the venv holding kirocrew and kirocrew-ee}"
: "${GW_HOME:?set GW_HOME, e.g. ~/.kirocrew-ee-test}"
P=${PORT:-5499}
mkdir -p "$GW_HOME/kiro" "$GW_HOME/tmp" "$GW_HOME/bin" "$GW_HOME/glab"
run() {
  # VENV first: otherwise another `kirocrew` earlier on PATH wins and the
  # gateway runs the wrong build. $GW_HOME/bin second: it holds the real glab.
  env -i HOME="$HOME" USER="$USER" \
    PATH="$VENV/bin:$GW_HOME/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
    TMPDIR="$GW_HOME/tmp/" KIROCREW_HOME="$GW_HOME" KIRO_HOME="$GW_HOME/kiro" \
    KIROCREW_PROFILE=standalone KIROCREW_SKIP_MODEL_DOWNLOAD=1 KIRO_NO_AUTO_UPDATE=1 \
    GLAB_CONFIG_DIR="$GW_HOME/glab" GIT_CONFIG_GLOBAL="$GW_HOME/gitconfig" "$@"
}
case "${1:-}" in
  setup) run kirocrew setup --agent-only >> "$GW_HOME/setup.log" 2>&1; echo "setup rc=$?" ;;
  start)
    run nohup kirocrew gateway --no-open --no-tunnel --port "$P" ${APPROVAL:+--approval "$APPROVAL"} \
      >> "$GW_HOME/gateway.out" 2>&1 < /dev/null & disown
    for _ in $(seq 1 30); do curl -s -m 3 "http://127.0.0.1:$P/api/health" | grep -q '"ok": true' && break; sleep 5; done
    lsof -nP -iTCP:"$P" -sTCP:LISTEN | awk 'NR>1{print "listening", $9}' ;;
  stop)
    PID=$(lsof -nP -tiTCP:"$P" -sTCP:LISTEN | head -1)
    if [ -n "$PID" ] && lsof -p "$PID" 2>/dev/null | grep -q "$GW_HOME"; then kill "$PID"; fi ;;
  token)
    U=$(run kirocrew token --port "$P" 2>/dev/null | grep -oE 'https?://[^ ]+token=[^ &]+' | tail -1)
    (umask 077; printf '%s' "${U##*token=}" > "$GW_HOME/token"); echo "token saved" ;;
  cli) shift; run kirocrew "$@" ;;
  *) sed -n 2,14p "$0"; exit 2 ;;
esac
