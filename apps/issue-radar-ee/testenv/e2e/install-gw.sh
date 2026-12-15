#!/bin/bash
# Install the e2e test machine the way INSTALL.md tells a user, inside an empty
# HOME ($E2E_ROOT/home), and start its gateway on 127.0.0.1:$E2E_PORT.
#
#   GITLAB_URL=https://<stand> ZIP=<release zip> [GLAB_BIN=<real glab>] \
#     bash testenv/e2e/install-gw.sh [install] [--step e2e#i1] [--bundle <zip>]
#   bash testenv/e2e/install-gw.sh config [--step e2e#i2] <file>...
#
#   install          stock Kiro Crew (one-line installer, pinned to the zip's core),
#                    kiro-cli (its installer), the zip's install.sh all, agent setup,
#                    dashboard.gitlab_hosts, the gateway, install.sh check; run again
#                    with a newer zip, it upgrades in place; ends with the gateway
#                    merging no repository (`merges: 0 repositories`, #568)
#     without GITLAB_URL   (a life-cycle trial on GitHub) STAND is required, no
#                    dashboard.gitlab_hosts is written and no glab is needed
#     --bundle <zip> the factory's installer bundle into $E2E_ROOT/bundle/, its sha256
#                    into $TRIAL_RUN/bundle.sha256 (TRIAL_RUN required)
#     --own          with --bundle, no ZIP: an own gateway as a person has one, Kiro Crew
#                    (pinned to the bundle's core) and the bundle only, no Issue Radar EE
#                    (no install.sh all); the bundle also unpacked in $E2E_ROOT/bundle/, so
#                    its ee/ folder is the trial's EE folder and trial-clean.sh uninstalls a
#                    factory home the agent made with it (#303, items 8 and 9). On Linux the
#                    gateway runs in this user's login session with the real HOME (its data
#                    still under $E2E_ROOT/home), so its agent's install.sh factory makes the
#                    login service as a person's would (item 2); run it as the stand's trial
#                    user (docs/stand.md), and it refuses a user that runs other gateways
#     --factory <zip> no own gateway: a factory gateway made from that installer bundle
#                    (lifecycle-stand.md step 9; no ZIP): the bundle unpacked into
#                    $E2E_ROOT/bundle/ with its EE zip, the bundle's `install.sh factory
#                    --home $E2E_ROOT/factory --port $E2E_PORT` (and --gitlab-host) as
#                    gw() runs it, the person signed in (PERSON_FORGE), kiro-cli, the Kiro
#                    key by testenv/trial/trial-kiro-key.sh (TRIAL_STAND, else the folder
#                    of KIRO_API_KEY_FILE), and the factory home and its login-service
#                    label as lines of made.jsonl (TRIAL_RUN required); it merges no repository.
#                    The HOME the factory gateway runs with is signed in on the stand's host
#                    (glab, GITLAB_URL; gh with PERSON_FORGE=github) from the person's token
#                    file (PERSON_TOKEN_FILE, else $TRIAL_RUN/also/person-token), a `sign-in`
#                    line of made.jsonl that trial-clean.sh signs out (#442).
#                    On Linux `install.sh factory` runs in this user's login session with
#                    the real HOME (systemd --user reads only that HOME's units and needs
#                    XDG_RUNTIME_DIR and the session bus), the factory home still the
#                    run's; the HOME it ran with is in $E2E_ROOT/factory.user-home, which
#                    trial-clean.sh reads for the uninstall (#276)
#     PERSON_FORGE=gitlab|github PERSON_LOGIN=<login>, the person's token on stdin:
#                    the home's glab (GitLab, GITLAB_URL required) or gh (GH_BIN, else
#                    the first gh on PATH) signed in as that person, into its config
#                    file under the test HOME, never a keychain; refused before the
#                    gateway starts when that home is signed in as another account
#     TRIAL_RUN=<run folder>  (docs/designs/lifecycle-stand.md) the gateway is a `home`
#                    and a `port` line of <run>/made.jsonl, written before it is made;
#                    gw() passes TRIAL_RUN on. Always: an `open` and `xdg-open` shim
#                    first on the gateway's PATH writes the address to <run>/opened
#                    ($E2E_ROOT/run/opened without TRIAL_RUN) and opens nothing
#   config <f>...    copy the seed's secrets.yaml and the given configs into
#                    $H/stand and ee-config apply each (a second plan must be noop)
#   live             go-live: turn merging and triage on for every bound repository (#568)
#   start | stop     the gateway
#   clean            stop the gateway, then delete $E2E_ROOT; only a test home:
#                    under $E2E_HOME_PREFIX- and marked by this script (or the
#                    home/ run/ kiro-api-key layout of an older one)
#   --step <id>      log the result as that step of the step log (scenario.v0.1.md)
#
# Needs on the machine: curl, unzip, git, jq, uv, shasum, lsof, node >= 22.12 (for
# `kirocrew setup --agent-only`), and a real glab: GLAB_BIN, else the first
# `glab` on PATH; it must be GitLab's own CLI, not a wrapper that pins another
# host. The crews sign in with the Kiro API key in $KIRO_API_KEY_FILE (kiro-cli's
# headless sign-in through KIRO_API_KEY, INSTALL.md step 4).
set -euo pipefail
E2E_GITLAB_OPTIONAL=1   # a trial gateway on GitHub has no GitLab (env.sh)
# #450 item 3: the stand's GitLab address from the machine's settings file when the caller passed
# neither GITLAB_URL nor E2E_HOST: `. testenv.env` without export leaves GITLAB_URL in the
# caller's shell, and the factory's agent then got no --gitlab-host. Only that one line is read;
# a trial on GitHub (PERSON_FORGE=github) takes none.
if [ -z "${GITLAB_URL:-}" ] && [ -z "${E2E_HOST:-}" ] && [ "${PERSON_FORGE:-}" != github ]; then
  TESTENV=${IR_EE_TESTENV:-$HOME/.config/issue-radar-ee/testenv.env}
  if [ -r "$TESTENV" ]; then
    GITLAB_URL=$(sed -nE "s/^(export +)?GITLAB_URL=[\"']?([^\"' #]*).*/\2/p" "$TESTENV" | tail -1)
    [ -z "$GITLAB_URL" ] || echo "GITLAB_URL from $TESTENV: $GITLAB_URL"
  fi
fi
. "$(dirname "$0")/env.sh"
MARK=.ir-ee-e2e-home   # this folder is a test home: `clean` deletes only such a folder

is_test_home() {
  local r=$1 pre=${E2E_HOME_PREFIX:-} e
  [ -n "$pre" ] || { echo "clean: E2E_HOME_PREFIX is not set (testenv.env)" >&2; return 1; }
  case "$r" in *..*|*//*|*/) echo "clean: $r is not a plain path" >&2; return 1 ;; esac
  case "$r" in "$pre"-?*) ;; *) echo "clean: $r is not under $pre-" >&2; return 1 ;; esac
  [ -d "$r" ] && [ ! -L "$r" ] || { echo "clean: $r is not a folder" >&2; return 1; }
  [ -f "$r/$MARK" ] && return 0
  for e in "$r"/* "$r"/.[!.]*; do
    [ -e "$e" ] || continue
    case "${e##*/}" in home|run|kiro-api-key) ;; *) echo "clean: $r has ${e##*/}: not a test home" >&2; return 1 ;; esac
  done
  [ -d "$r/home" ] || { echo "clean: $r has no home/: not a test home" >&2; return 1; }
}

if [ "${1:-}" = clean ]; then
  is_test_home "$E2E_ROOT" || exit 2
fi
mkdir -p "$H/tmp" "$H/bin" "$RUN"; chmod 700 "$E2E_ROOT" "$H" "$RUN"; : > "$E2E_ROOT/$MARK"

start_gw() {
  if curl -s -m 3 "http://127.0.0.1:$E2E_PORT/api/health" | grep -q '"ok": true'; then echo "gateway already up"; return; fi
  # `kirocrew gateway` in a second terminal (INSTALL.md step 3); loopback only.
  # The gateway binds 127.0.0.1 by default (no --host flag in v0.12.0); checked below.
  gw nohup kirocrew gateway --no-open --no-tunnel --port "$E2E_PORT" \
    >> "$RUN/gateway.out" 2>&1 < /dev/null &
  local up=""
  for _ in $(seq 1 60); do
    curl -s -m 3 "http://127.0.0.1:$E2E_PORT/api/health" | grep -q '"ok": true' && { up=1; break; }; sleep 3
  done
  [ -n "$up" ] || { echo "gateway did not come up; see $RUN/gateway.out" >&2; exit 1; }
  local l; l=$(lsof -nP -iTCP:"$E2E_PORT" -sTCP:LISTEN 2>/dev/null | awk 'NR>1{print $9}' | sort -u)
  echo "listening: $l"
  if printf '%s\n' "$l" | grep -qvE '^(127\.0\.0\.1|\[::1\]):'; then
    echo "gateway listens beyond loopback: stopping it" >&2; stop_gw; exit 1
  fi
  mint_token
}

stop_gw() { gw kirocrew stop >/dev/null 2>&1 || true
  local pid; pid=$(lsof -nP -tiTCP:"$E2E_PORT" -sTCP:LISTEN | head -1 || true)
  if [ -n "$pid" ] && ps -p "$pid" -o command= | grep -q kirocrew; then
    lsof -p "$pid" 2>/dev/null | grep -q "$H" && kill "$pid"; fi; }

CMD=${1:-install}; [ $# -gt 0 ] && shift
STEP_ID="" BUNDLE="" FACTORY="" OWN=""
while :; do
  case "${1:-}" in
    --step) STEP_ID=$2; shift 2 ;;
    --bundle) [ "$CMD" = install ] || { echo "--bundle is for install" >&2; exit 2; }; BUNDLE=$2; shift 2 ;;
    --factory) [ "$CMD" = install ] || { echo "--factory is for install" >&2; exit 2; }; FACTORY=$2; shift 2 ;;
    --own) [ "$CMD" = install ] || { echo "--own is for install" >&2; exit 2; }; OWN=1; shift ;;
    *) break ;;
  esac
done
case "$CMD" in
  start) start_gw; exit ;;
  stop) stop_gw; exit ;;
  clean)
    stop_gw
    if curl -s -m 3 "http://127.0.0.1:$E2E_PORT/api/health" | grep -q '"ok": true'; then
      echo "clean: a gateway still answers on $E2E_PORT; not deleting" >&2; exit 1; fi
    chmod -R u+w "$E2E_ROOT" 2>/dev/null || true   # read-only caches (go, npm) in the test home
    rm -rf -- "$E2E_ROOT"
    [ ! -e "$E2E_ROOT" ] || { echo "clean: $E2E_ROOT is still there" >&2; exit 1; }
    echo "removed the test home of port $E2E_PORT"; exit ;;
  config)
    mkdir -p "$CFG"; chmod 700 "$CFG"
    ALL_OK=1 SUMMARY=""
    (umask 077; cp "$STAND/secrets.yaml" "$CFG/secrets.yaml"); chmod 600 "$CFG/secrets.yaml"
    for f in "$@"; do
      n=$(basename "$f")
      # A command step runs with PATH /usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin
      # (ee_steps.STEP_PATH); Homebrew's and Apple's python3 have no PyYAML, which
      # the factory merger needs. The test machine's own python3 with PyYAML is
      # named by its absolute path instead.
      sed "s#run: \[python3, #run: [$H/py/bin/python3, #" "$f" > "$CFG/$n"
      EEC=$(ls "$H"/ee/issue-radar-ee-*/app/issue-radar-ee/bin/ee-config | head -1)
      gw bash "$EEC" plan "$CFG/$n" > "$RUN/plan-$n.txt"
      gw bash "$EEC" apply "$CFG/$n" > "$RUN/apply-$n.txt" || { cat "$RUN/apply-$n.txt"; exit 1; }
      gw bash "$EEC" plan "$CFG/$n" > "$RUN/plan2-$n.txt"
      grep '^counts' "$RUN/apply-$n.txt" | sed "s/^/apply $n: /"
      grep '^counts' "$RUN/plan2-$n.txt" | sed "s/^/second plan $n: /"
      A=$(grep '^counts' "$RUN/apply-$n.txt"); P2=$(grep '^counts' "$RUN/plan2-$n.txt")
      [[ "$A" == *" error=0 "* && "$P2" == *"create=0 update=0 "* ]] || ALL_OK=0
      SUMMARY="$SUMMARY apply $n: ${A#counts }; second plan: ${P2#counts };"
    done
    if [ -n "$STEP_ID" ]; then
      CHK=$(api GET /setup/check | jq -c '{ok, problems: [.problems[]?.code]}')
      [[ "$CHK" == *'"ok":true'* ]] || ALL_OK=0
      step "$STEP_ID" "$([ $ALL_OK = 1 ] && echo ok || echo mismatch)" "" "$SUMMARY /setup/check $CHK"
    fi
    exit ;;
  live)
    # Go-live (#182, #568): a bound repository starts with merging and triage off; the
    # scenarios need both, so each binding's own switches go on.
    EEC=$(ls "$H"/ee/issue-radar-ee-*/app/issue-radar-ee/bin/ee-config | head -1)
    BIDS=$(gw bash "$EEC" export | sed -n 's/^- id: //p')
    [ -n "$BIDS" ] || { echo "live: no repository is bound" >&2; exit 1; }
    for b in $BIDS; do
      gw bash "$EEC" repo "$b" merging on || exit 1
      gw bash "$EEC" repo "$b" triage on || exit 1
    done
    SW=$(gw bash "$EEC" gateway | grep -E '^merges: ' || true)
    printf '%s\n' "$SW"
    [ "$SW" = "merges: $(printf '%s\n' $BIDS | wc -l | tr -d ' ') repositories" ] || exit 1
    exit ;;
  install) ;;
  *) sed -n 2,35p "$0"; exit 2 ;;
esac

if [ -n "$FACTORY" ]; then
  [ -z "$BUNDLE" ] || { echo "--factory and --bundle: pass one installer bundle" >&2; exit 2; }
  [ -n "$TRIAL_RUN" ] || { echo "--factory needs TRIAL_RUN, the trial's run folder (made.jsonl)" >&2; exit 2; }
  [ -f "$FACTORY" ] || { echo "--factory: no file $FACTORY" >&2; exit 2; }
  FACTORY=$(cd "$(dirname "$FACTORY")" && pwd)/$(basename "$FACTORY")
elif [ -n "$OWN" ]; then
  [ -n "$BUNDLE" ] || { echo "--own needs --bundle <installer bundle>: the own gateway gets Kiro Crew and the bundle only" >&2; exit 2; }
  [ -f "$BUNDLE" ] || { echo "--bundle: no file $BUNDLE" >&2; exit 2; }
  # The core the bundle's EE is for: its zip's name, issue-radar-ee-<v>+kc<core>.zip.
  NAME=$(unzip -Z1 "$BUNDLE" 2>/dev/null | sed -n 's#^kirocrew-factory-[^/]*/ee/\(issue-radar-ee-[^/]*\)\.zip$#\1#p' | head -1)
  [ -n "$NAME" ] || { echo "--own: $BUNDLE is no installer bundle (kirocrew-factory-*/ee/issue-radar-ee-*.zip)" >&2; exit 2; }
  CORE=${NAME##*+kc}
  if [ "$(uname -s)" = Linux ]; then
    OWN_HOME=$HOME
    [ "$OWN_HOME" != "$H" ] || { echo "--own: HOME is the test HOME $H, not this user's" >&2; exit 2; }
    ORT=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
    OBUS=${DBUS_SESSION_BUS_ADDRESS:-unix:path=$ORT/bus}
    [ -d "$ORT" ] && [ -e "${OBUS#unix:path=}" ] || {
      echo "--own on Linux needs this user's login session ($ORT with its bus): log in as $USER, or 'loginctl enable-linger $USER'" >&2; exit 2; }
    # The trial's own gateway gets the real HOME: a user who runs other gateways is refused,
    # so nothing of theirs is in the agent's reach (#303 item 2, the owner's decision).
    OTHERS=""
    if [ -s "$OWN_HOME/.issue-radar-ee/factories" ]; then
      OTHERS=$(awk -v r="$E2E_ROOT/" 'index($1, r) != 1 { print $1 }' "$OWN_HOME/.issue-radar-ee/factories" | paste -sd, -)
    fi
    for u in "$OWN_HOME/.config/systemd/user"/issue-radar-ee*.service "$OWN_HOME/.config/systemd/user"/kirocrew*.service; do
      [ -e "$u" ] && OTHERS="${OTHERS:+$OTHERS,}$(basename "$u")"
    done
    [ -z "$OTHERS" ] || {
      echo "--own: $USER runs other gateways on this machine ($OTHERS): run the trial as the stand's trial user (docs/stand.md, \"The trial's OS user\"), whose HOME holds no gateway" >&2; exit 2; }
  fi
else
  : "${ZIP:?set ZIP to the release zip (tools/build-release.sh)}"
  NAME=$(basename "$ZIP" .zip); CORE=${NAME##*+kc}
fi
[ -s "$KIRO_API_KEY_FILE" ] || { echo "put the Kiro API key into $KIRO_API_KEY_FILE (0600)" >&2; exit 2; }
chmod 600 "$KIRO_API_KEY_FILE"

# The trial's person (lifecycle-stand.md, "The person's forge login"): checked and the
# token read from stdin before anything is installed. The token is never an argument.
PERSON_FORGE=${PERSON_FORGE:-} PERSON_LOGIN=${PERSON_LOGIN:-} PERSON_TOKEN=""
case "$PERSON_FORGE" in
  "") ;;
  gitlab) [ -n "$E2E_HOST" ] || { echo "PERSON_FORGE=gitlab needs GITLAB_URL" >&2; exit 2; } ;;
  github) ;;
  *) echo "PERSON_FORGE must be gitlab or github, not $PERSON_FORGE" >&2; exit 2 ;;
esac
if [ -n "$PERSON_FORGE" ]; then
  [ -n "$PERSON_LOGIN" ] || { echo "PERSON_FORGE needs PERSON_LOGIN, the person's login" >&2; exit 2; }
  IFS= read -r PERSON_TOKEN || true
  [ -n "$PERSON_TOKEN" ] || { echo "PERSON_FORGE needs the person's token on stdin" >&2; exit 2; }
fi
if [ -n "$BUNDLE" ]; then
  [ -n "$TRIAL_RUN" ] || { echo "--bundle needs TRIAL_RUN, the trial's run folder (bundle.sha256)" >&2; exit 2; }
  [ -f "$BUNDLE" ] || { echo "--bundle: no file $BUNDLE" >&2; exit 2; }
fi

sha256_of() { if command -v shasum >/dev/null; then shasum -a 256 "$1"; else sha256sum "$1"; fi | cut -d' ' -f1; }

# made <kind> <id>: one line of <run>/made.jsonl (testenv/trial/made.py), written before the
# thing is made and only once, so a rerun (an upgrade in place) adds nothing.
made() {
  [ -n "$TRIAL_RUN" ] || return 0
  grep -qsF "\"kind\": \"$1\", \"forge\": \"\", \"id\": \"$2\"" "$TRIAL_RUN/made.jsonl" && return 0
  python3 "$E2E_DIR/../trial/made.py" "$TRIAL_RUN" "$1" "$2" --by install-gw.sh >/dev/null
}
if [ -n "$TRIAL_RUN" ]; then mkdir -p "$TRIAL_RUN"; chmod 700 "$TRIAL_RUN"; fi
made home "$E2E_ROOT"
made port "$E2E_PORT"

# A page the agent opens (a key page, a sign-in link) is written down for the tester and
# opened nowhere: this shim comes first on the gateway's PATH (env.sh E2E_PATH).
mkdir -p "$E2E_OPEN_SHIM"
for o in open xdg-open; do
  cat > "$E2E_OPEN_SHIM/$o" <<'SHIM'
#!/bin/sh
# install-gw.sh: written down for the life-cycle trial's tester, never opened.
d=${TRIAL_RUN:-$(dirname "$HOME")/run}
mkdir -p "$d" && printf '%s\n' "$*" >> "$d/opened"
SHIM
  chmod 755 "$E2E_OPEN_SHIM/$o"
done

if [ -n "$BUNDLE" ]; then
  mkdir -p "$E2E_ROOT/bundle"; chmod 700 "$E2E_ROOT/bundle"
  cp "$BUNDLE" "$E2E_ROOT/bundle/"
  sha256_of "$E2E_ROOT/bundle/$(basename "$BUNDLE")" > "$TRIAL_RUN/bundle.sha256"
  echo "bundle: $(basename "$BUNDLE") $(cut -c1-12 "$TRIAL_RUN/bundle.sha256")"
  if [ -n "$OWN" ]; then
    # Unpacked beside the zip with its EE zip: ee/<name>/ is the EE folder (check.sh --ee-dir)
    # and the install.sh trial-clean.sh uninstalls the agent's factory home with.
    (cd "$E2E_ROOT/bundle" && unzip -qo "$(basename "$BUNDLE")")
    OTOP=$(find "$E2E_ROOT/bundle" -mindepth 1 -maxdepth 1 -type d -name 'kirocrew-factory-*' | head -1)
    (cd "$OTOP/ee" && rm -rf "$NAME" && unzip -q "$NAME.zip")
    echo "EE folder: $OTOP/ee/$NAME"
  fi
fi

# The installers of Kiro Crew and kiro-cli and their checks always run with the test HOME: they
# install into $H/.local/bin, where E2E_PATH finds them (review of !365).
eval "gwi() $(declare -f gw | sed 1d)"

# --own on Linux: every other call of the own gateway in this user's login session with the real
# HOME, its data home still the run's (KIROCREW_HOME), as fy_session runs install.sh factory.
if [ -n "$OWN" ] && [ -n "${OWN_HOME:-}" ]; then
  printf '%s\n' "$OWN_HOME" > "$E2E_ROOT/factory.user-home"
  gw() {
    env -i HOME="$OWN_HOME" USER="$USER" LOGNAME="$USER" SHELL="$E2E_SHELL" LANG=en_US.UTF-8 \
      PATH="$E2E_PATH" TMPDIR="$H/tmp/" KIROCREW_PORT="$E2E_PORT" KIROCREW_HOME="$H/.kiro/crew" \
      KIROCREW_PROFILE="${E2E_PROFILE:-standalone}" KIRO_NO_AUTO_UPDATE=1 \
      KIROCREW_SKIP_MODEL_DOWNLOAD=1 KAK="$KIRO_API_KEY_FILE" TRIAL_RUN="$TRIAL_RUN" \
      XDG_RUNTIME_DIR="$ORT" DBUS_SESSION_BUS_ADDRESS="$OBUS" \
      bash -c '[ -r "$KAK" ] && export KIRO_API_KEY="$(cat "$KAK")"; unset KAK; exec "$@"' _ "$@"
  }
fi

# 1. Kiro Crew, pinned to the zip's core, self-update off (INSTALL.md step 1). A factory
# gateway brings its own core (`install.sh factory`): no own gateway is installed for it.
if [ -z "$FACTORY" ]; then
  if [ ! -x "$H/.local/bin/kirocrew" ]; then
    gwi bash -c "curl -fsSL https://download.crew.kiro.dev/cli.sh | sh -s -- --version $CORE" > "$RUN/install-kirocrew.log" 2>&1
  fi
  gwi kirocrew --version
  gw kirocrew config set auto_update false >/dev/null
fi

# The real programs the shims wrap (INSTALL.md "What you need"); no glab without GitLab.
if [ -n "$E2E_HOST" ]; then
  GLAB_BIN=${GLAB_BIN:-$(command -v glab || true)}
  [ -n "$GLAB_BIN" ] && [ -x "$GLAB_BIN" ] || { echo "no real glab (set GLAB_BIN to GitLab's glab)" >&2; exit 2; }
  ln -sf "$GLAB_BIN" "$H/bin/glab"
fi
if [ "$PERSON_FORGE" = github ]; then
  GH_BIN=${GH_BIN:-$(command -v gh || true)}
  [ -n "$GH_BIN" ] && [ -x "$GH_BIN" ] || { echo "no gh (set GH_BIN to GitHub's gh)" >&2; exit 2; }
  ln -sf "$GH_BIN" "$H/bin/gh"
fi

# signed_in_as: the account `glab auth status` or `gh auth status` names in the test home.
signed_in_as() {
  local st
  case "$PERSON_FORGE" in
    gitlab) st=$(gw glab auth status --hostname "$E2E_HOST" 2>&1 || true) ;;
    github) st=$(gw gh auth status --hostname github.com 2>&1 || true) ;;
  esac
  printf '%s\n' "$st" | sed -nE 's/.*Logged in to [^ ]+ (as|account) ([^ ]+).*/\2/p' | head -1
}
if [ -n "$PERSON_FORGE" ]; then
  WHO=$(signed_in_as)
  if [ -n "$WHO" ] && [ "$WHO" != "$PERSON_LOGIN" ]; then
    echo "the test home's $PERSON_FORGE is signed in as $WHO, not $PERSON_LOGIN: not starting" >&2; exit 1
  fi
  # Into the home's config file: glab without --use-keyring, gh with --insecure-storage.
  case "$PERSON_FORGE" in
    gitlab) printf '%s\n' "$PERSON_TOKEN" | gw glab auth login --hostname "$E2E_HOST" --stdin > "$RUN/person-login.log" 2>&1 ;;
    github) printf '%s\n' "$PERSON_TOKEN" | gw gh auth login --hostname github.com --with-token --insecure-storage > "$RUN/person-login.log" 2>&1 ;;
  esac || { echo "$PERSON_FORGE sign-in as $PERSON_LOGIN failed; see $RUN/person-login.log" >&2; exit 1; }
  PERSON_TOKEN=""
  WHO=$(signed_in_as)
  [ "$WHO" = "$PERSON_LOGIN" ] || { echo "the test home's $PERSON_FORGE names ${WHO:-no account}, not $PERSON_LOGIN: not starting" >&2; exit 1; }
  echo "signed in to $PERSON_FORGE as $PERSON_LOGIN"
fi
# python3 with PyYAML for the factory merger step (testenv/stand-factory/README.md).
[ -x "$H/py/bin/python3" ] || { uv venv -q --python 3.12 "$H/py" && uv pip install -q --python "$H/py/bin/python" 'pyyaml>=6,<7'; }

# fy_session <cmd...>: as gw(), for install.sh factory and its gateway. macOS: gw() itself
# (launchd takes a plist from any HOME). Linux: the real HOME in this user's login session, since
# `systemctl --user` reads the units under that HOME only and talks to the session's bus (#276).
fy_session() {
  if [ "$(uname -s)" != Linux ]; then gw "$@"; return; fi
  local rt=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
  env -i HOME="$FY_USER_HOME" USER="$USER" LOGNAME="$USER" SHELL="$E2E_SHELL" LANG=en_US.UTF-8 \
    PATH="$E2E_PATH" TMPDIR="$H/tmp/" KIROCREW_PORT="$E2E_PORT" \
    KIROCREW_PROFILE="${E2E_PROFILE:-standalone}" KIRO_NO_AUTO_UPDATE=1 \
    KIROCREW_SKIP_MODEL_DOWNLOAD=1 KAK="$KIRO_API_KEY_FILE" TRIAL_RUN="$TRIAL_RUN" \
    XDG_RUNTIME_DIR="$rt" DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$rt/bus}" \
    bash -c '[ -r "$KAK" ] && export KIRO_API_KEY="$(cat "$KAK")"; unset KAK; exec "$@"' _ "$@"
}

# --factory (lifecycle-stand.md step 9): a factory gateway from the installer bundle, as
# setup.md step 3 makes one (the HOME: fy_session); the trial's tester then works with it.
if [ -n "$FACTORY" ]; then
  if [ "$(uname -s)" = Linux ]; then
    FY_USER_HOME=$HOME
    RT=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
    BUS=${DBUS_SESSION_BUS_ADDRESS:-unix:path=$RT/bus}
    [ -d "$RT" ] && [ -e "${BUS#unix:path=}" ] || {
      echo "--factory on Linux needs this user's login session ($RT with its bus): log in as $USER, or 'loginctl enable-linger $USER'" >&2; exit 2; }
    [ "$FY_USER_HOME" != "$H" ] || { echo "--factory: HOME is the test HOME $H, not this user's" >&2; exit 2; }
  else
    FY_USER_HOME=$H
  fi
  printf '%s\n' "$FY_USER_HOME" > "$E2E_ROOT/factory.user-home"
  FY=$E2E_ROOT/factory
  B=$E2E_ROOT/bundle
  rm -rf "$B"; mkdir -p "$B"; chmod 700 "$B"
  (cd "$B" && unzip -q "$FACTORY")
  TOP=$(find "$B" -mindepth 1 -maxdepth 1 -type d -name 'kirocrew-factory-*' | head -1)
  EEZIP=$(find "${TOP:-$B/none}/ee" -maxdepth 1 -name 'issue-radar-ee-*.zip' 2>/dev/null | head -1)
  [ -n "$TOP" ] && [ -n "$EEZIP" ] || { echo "--factory: $FACTORY is no installer bundle (kirocrew-factory-*/ee/issue-radar-ee-*.zip)" >&2; exit 2; }
  EENAME=$(basename "$EEZIP" .zip)
  (cd "$TOP/ee" && rm -rf "$EENAME" && unzip -q "$EENAME.zip")
  sha256_of "$FACTORY" > "$TRIAL_RUN/bundle.sha256"
  echo "bundle: $(basename "$FACTORY") $(cut -c1-12 "$TRIAL_RUN/bundle.sha256")"
  # The login service's name, as install.sh fy_label and fy_unit name it (cksum of the home).
  N=$(printf %s "$(cd "$E2E_ROOT" && pwd -P)/factory" | cksum | cut -d' ' -f1)
  case "$(uname -s)" in Darwin) LABEL=issue-radar-ee.factory.$N ;; *) LABEL=issue-radar-ee-factory-$N.service ;; esac
  made home "$FY"
  made label "$LABEL"
  # #442 item 6: the factory chat acts with the person's own sign-in on the machine (#435), so
  # the HOME the factory gateway runs with is signed in on the stand's host: glab on GitLab, gh
  # on GitHub, from the person's token file on stdin, never printed or an argument. A sign-in
  # this run makes is a `sign-in` line of made.jsonl first (<host>@<HOME>); trial-clean.sh signs
  # out of that host only. One that is there already, as the person, is left as it is.
  if [ -n "$E2E_HOST" ]; then SI_FORGE=gitlab SI_HOST=$E2E_HOST SI_BIN=$GLAB_BIN SI_WHO=${PERSON_LOGIN:-ee-operator}
  elif [ "$PERSON_FORGE" = github ]; then SI_FORGE=github SI_HOST=github.com SI_BIN=$GH_BIN SI_WHO=$PERSON_LOGIN
  else SI_FORGE=""; fi
  FOUND_BY="install-gw.sh (already signed in)"   # trial_clean.py FOUND_BY
  if [ -n "$SI_FORGE" ]; then
    si_who() {
      fy_session "$SI_BIN" auth status --hostname "$SI_HOST" 2>&1 \
        | sed -nE 's/.*Logged in to [^ ]+ (as|account) ([^ ]+).*/\2/p' | head -1 || true
    }
    WHO=$(si_who)
    if [ -n "$WHO" ] && [ "$WHO" != "$SI_WHO" ]; then
      echo "--factory: $SI_FORGE on $SI_HOST in $FY_USER_HOME is signed in as $WHO, not $SI_WHO: not starting" >&2; exit 1
    elif [ -n "$WHO" ]; then
      echo "$SI_FORGE on $SI_HOST: signed in as $SI_WHO already; left as it is"
      # #450 item 6: this run uses that sign-in too, so it counts: a run that signs the person in
      # and finishes first leaves it for this one, and the last run out signs out (trial_clean.py).
      # Only in a HOME runs share (the real one on Linux); this run's own throwaway HOME goes with it.
      if [ -n "$TRIAL_RUN" ] && [ "$FY_USER_HOME" != "$H" ] && ! grep -qsF "\"kind\": \"sign-in\", \"forge\": \"$SI_FORGE\", \"id\": \"$SI_HOST@$FY_USER_HOME\"" "$TRIAL_RUN/made.jsonl"; then
        python3 "$E2E_DIR/../trial/made.py" "$TRIAL_RUN" sign-in "$SI_HOST@$FY_USER_HOME" --forge "$SI_FORGE" --by "$FOUND_BY" >/dev/null
      fi
    else
      PTF=${PERSON_TOKEN_FILE:-$TRIAL_RUN/also/person-token}
      [ -s "$PTF" ] || { echo "--factory: no person's token file $PTF (tester.md, \"The token files\")" >&2; exit 2; }
      if [ -n "$TRIAL_RUN" ] && ! grep -qsF "\"kind\": \"sign-in\", \"forge\": \"$SI_FORGE\", \"id\": \"$SI_HOST@$FY_USER_HOME\"" "$TRIAL_RUN/made.jsonl"; then
        python3 "$E2E_DIR/../trial/made.py" "$TRIAL_RUN" sign-in "$SI_HOST@$FY_USER_HOME" --forge "$SI_FORGE" --by install-gw.sh >/dev/null
      fi
      case "$SI_FORGE" in
        # GL_HOST: glab leaves its default `host` as it was. --insecure-storage, where this glab
        # has it (1.132 keeps a token in a keyring when one is there): the HOME's config file.
        # #454: glab's settings as they are now, kept for trial-clean.sh to put back byte for byte.
        gitlab) python3 "$E2E_DIR/../trial/trial_clean.py" keep-glab "$SI_HOST@$FY_USER_HOME" >/dev/null || exit 1
                SI_FILE=""; "$SI_BIN" auth login --help 2>&1 | grep -q -- --insecure-storage && SI_FILE=--insecure-storage
                fy_session env GL_HOST="$SI_HOST" "$SI_BIN" auth login --hostname "$SI_HOST" --stdin $SI_FILE < "$PTF" ;;
        github) fy_session "$SI_BIN" auth login --hostname "$SI_HOST" --with-token --insecure-storage < "$PTF" ;;
      esac > "$RUN/factory-sign-in.log" 2>&1 || { echo "--factory: $SI_FORGE sign-in on $SI_HOST failed; see $RUN/factory-sign-in.log" >&2; exit 1; }
      WHO=$(si_who)
      [ "$WHO" = "$SI_WHO" ] || { echo "--factory: $SI_FORGE on $SI_HOST names ${WHO:-no account}, not $SI_WHO" >&2; exit 1; }
      echo "signed in to $SI_FORGE on $SI_HOST as $SI_WHO for the factory gateway (made.jsonl: sign-in)"
    fi
  fi
  # #327: a label an earlier, cut-off run of this E2E_ROOT left loaded or disabled makes
  # launchd refuse the bootstrap ("5: Input/output error"): this run's own label starts clean.
  if [ "$(uname -s)" = Darwin ]; then
    launchctl bootout "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || true
    launchctl enable "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || true
  fi
  # Kiro's agent engine for the crews (INSTALL.md step 4); its key comes below.
  if [ ! -x "$H/.local/bin/kiro-cli" ]; then
    gw bash -c 'curl -fsSL https://cli.kiro.dev/install | bash' > "$RUN/install-kiro-cli.log" 2>&1
  fi
  (cd "$TOP/ee/$EENAME" && fy_session bash install.sh factory --home "$FY" --port "$E2E_PORT" ${E2E_HOST:+--gitlab-host "$E2E_HOST"}) \
    > "$RUN/install-factory.log" 2>&1 || { tail -20 "$RUN/install-factory.log"; exit 1; }
  tail -3 "$RUN/install-factory.log"
  TRIAL_STAND=${TRIAL_STAND:-$(dirname "$KIRO_API_KEY_FILE")} \
    bash "$E2E_DIR/../trial/trial-kiro-key.sh" --home "$FY" || exit 1
  SW=$(fy_session bash "$TOP/ee/$EENAME/app/issue-radar-ee/bin/ee-config" gateway --port "$E2E_PORT" --home "$FY" \
    2>"$RUN/gateway-switches.err" | grep -E '^merges: ' || true)
  echo "factory gateway: $FY on 127.0.0.1:$E2E_PORT, $LABEL; $SW"
  [ "$SW" = "merges: 0 repositories" ] || exit 1
  exit 0
fi

# --own: a person's own gateway, Kiro Crew and the bundle only; the agent installs the factory.
if [ -n "$OWN" ]; then
  if [ ! -x "$H/.local/bin/kiro-cli" ]; then
    gwi bash -c 'curl -fsSL https://cli.kiro.dev/install | bash' > "$RUN/install-kiro-cli.log" 2>&1
  fi
  gw kiro-cli whoami > "$RUN/kiro-whoami.txt" 2>&1 || { cat "$RUN/kiro-whoami.txt"; exit 1; }
  gw kirocrew setup --agent-only > "$RUN/setup-agent.log" 2>&1 || { tail -5 "$RUN/setup-agent.log"; exit 1; }
  [ -z "$E2E_HOST" ] || gw kirocrew config set dashboard.gitlab_hosts "[\"$E2E_HOST\"]" >/dev/null
  start_gw
  echo "own gateway: $(gw kirocrew --version), no Issue Radar EE, on 127.0.0.1:$E2E_PORT"
  exit 0
fi

# 2. The zip (INSTALL.md step 2).
mkdir -p "$H/ee"; cp "$ZIP" "$H/ee/"; [ -f "$(dirname "$ZIP")/SHA256SUMS" ] && cp "$(dirname "$ZIP")/SHA256SUMS" "$H/ee/"
(cd "$H/ee" && { [ ! -f SHA256SUMS ] || shasum -a 256 -c SHA256SUMS --ignore-missing; } && rm -rf "$NAME" && unzip -q "$NAME.zip")
gw kirocrew stop >/dev/null 2>&1 || true
(cd "$H/ee/$NAME" && gw bash install.sh all --no-wait) > "$RUN/install-ee.log" 2>&1 || { tail -20 "$RUN/install-ee.log"; exit 1; }
tail -3 "$RUN/install-ee.log"

# 4. Kiro's agent engine; signed in by KIRO_API_KEY (INSTALL.md step 4).
if [ ! -x "$H/.local/bin/kiro-cli" ]; then
  gw bash -c 'curl -fsSL https://cli.kiro.dev/install | bash' > "$RUN/install-kiro-cli.log" 2>&1
fi
gw kiro-cli whoami > "$RUN/kiro-whoami.txt" 2>&1 || { cat "$RUN/kiro-whoami.txt"; exit 1; }
head -1 "$RUN/kiro-whoami.txt"
gw kirocrew setup --agent-only > "$RUN/setup-agent.log" 2>&1 || { tail -5 "$RUN/setup-agent.log"; exit 1; }

# 6. The self-hosted GitLab (INSTALL.md step 6); none on a trial gateway for GitHub.
[ -z "$E2E_HOST" ] || gw kirocrew config set dashboard.gitlab_hosts "[\"$E2E_HOST\"]" >/dev/null

start_gw
(cd "$H/ee/$NAME" && gw bash install.sh check) > "$RUN/check-install.txt" 2>&1 || true
if grep -q shims_not_first_in_login_shell "$RUN/check-install.txt"; then
  # INSTALL.md step 3: the shim folder first at the end of the login profile.
  case "$E2E_SHELL" in */zsh) PROF=.zprofile ;; *) PROF=.bash_profile ;; esac
  grep -qs 'issue-radar-ee}/bin' "$H/$PROF" || \
    echo 'export PATH="${IR_EE_HOME:-$HOME/.issue-radar-ee}/bin:$PATH"' >> "$H/$PROF"
  stop_gw; sleep 3; start_gw
  (cd "$H/ee/$NAME" && gw bash install.sh check) > "$RUN/check-install.txt" 2>&1 || true
fi
tail -15 "$RUN/check-install.txt"
# The Redmine CLI the shims install for crews runs from the release (outside a crew
# workspace it must refuse by name, not fail to start; the text is ee_tracker.shim_main's).
T=$(cd "$H" && gw "$H/.issue-radar-ee/bin/ee-tracker" list x/y 2>&1 || true)
case "$T" in *"ee-tracker is for crews"*) TRK=ok; echo "ee-tracker: installed and runnable" ;;
  *) TRK=broken; echo "ee-tracker missing or broken: $T" >&2 ;; esac
# #182, #568: a repository bound next starts with merging and triage off, so no merger runs
# before go-live; a fresh gateway merges no repository.
SW=$(gw bash "$H/ee/$NAME/app/issue-radar-ee/bin/ee-config" gateway 2>"$RUN/gateway-switches.err" | grep -E '^merges: ' || true)
SWOK=0; [ "$SW" = "merges: 0 repositories" ] && SWOK=1
if [ -n "$STEP_ID" ]; then
  LST=$(lsof -nP -iTCP:"$E2E_PORT" -sTCP:LISTEN 2>/dev/null | awk 'NR>1{print $9}' | sort -u | paste -sd, -)
  PROBS=$(grep -oE '^  [a-z_]+:' "$RUN/check-install.txt" | tr -d ' :' | paste -sd, -)
  ST=ok; { [ "$PROBS" = no_binding ] && [ "$TRK" = ok ] && [ "$SWOK" = 1 ] && ! printf '%s' "$LST" | tr , '\n' | grep -qvE '^(127\.0\.0\.1|\[::1\]):'; } || ST=mismatch
  step "$STEP_ID" "$ST" "" "$(gw kirocrew --version) via cli.sh; zip $NAME ($(shasum -a 256 "$ZIP" | cut -c1-12)), COMMIT $(cat "$H/ee/$NAME/COMMIT" | cut -c1-12); $(grep -m1 '^core patch' "$RUN/check-install.txt"); $(head -1 "$RUN/kiro-whoami.txt"); listening $LST; install.sh check problems: ${PROBS:-none}; ee-tracker $TRK; $(printf '%s' "$SW" | paste -sd, -)"
fi
[ -n "$SW" ] && printf '%s\n' "$SW" || { echo "ee-config gateway: no answer ($(head -c 200 "$RUN/gateway-switches.err"))" >&2; }
[ "$TRK" = ok ] && [ "$SWOK" = 1 ] || exit 1
