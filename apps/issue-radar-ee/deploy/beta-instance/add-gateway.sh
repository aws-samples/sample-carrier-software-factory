#!/bin/bash
# Issue Radar EE beta instance: bring up a second gateway ("B") on this box
# from the first one's config, both left running (T22). The crews of both work at
# the same time and share the issues through their claims; on B every repository
# arrives with merging and triage switched off (#568: a repository connected on any
# gateway starts so), so only the first gateway triages and merges. Runs as root;
# bootstrap.sh installs it as /usr/local/sbin/ir-ee-add-gateway.
#
#   ir-ee-add-gateway <name> <port>             e.g.  ir-ee-add-gateway b 5477
#   ir-ee-add-gateway <name> <port> merger      B gets the merger's token
#   ir-ee-add-gateway <name> <port> merger-off  B's copy is deleted
#
# B starts WITHOUT the merger's token: its vault (~kirocrew/gw-<name>/.vault) is
# not hidden from the first gateway's crews, so the token goes there only while
# B merges. To move the merging of a repository to B: `merger` here, then turn
# "Merges here" on in its Merging and triage block on B and off on the first gateway;
# `merger-off` after it moved back (docs/beta-instance.md). Until then B's
# /setup/check and verify warn merger_secret_missing; its merging is off anyway.
#
# What it does, every step as the user kirocrew except the systemd unit:
#   1. data home ~kirocrew/gw-<name> (KIROCREW_HOME, outside ~/.kiro/crew, where
#      kiro-cli refuses to start), its own kiro-cli home, the Kiro API key copied
#      from the first gateway's .env (0600); Kiro Crew's agent definitions; auto
#      update off; the first gateway's dashboard.gitlab_hosts;
#   2. the installed release's app into that home (install.sh app); the core
#      itself is shared and stays as it is. install.sh refuses while
#      a gateway runs from that venv, so the first gateway stops for this step
#      (about a minute) and starts again;
#   3. systemd unit kirocrew-ee-<name>.service on 127.0.0.1:<port>, with the same
#      metadata block and hardening as the first gateway;
#   4. `ee-config export --with-secrets` from the first gateway into a 0600 file in
#      B's home, with merging and triage written off for each repository B has not got
#      yet and left out for one it has, `ee-config apply` of it on B (no merger token, see above), the file
#      deleted; a second `ee-config plan --check` must be all noop; `ee-config gateway`
#      on B must say `merges: 0 repositories` (each repository arrived switched off).
# Safe to run again at any point: each step checks what is there. A rerun leaves a
# repository's switches as a person set them on B.
#
# After each start of a gateway the script waits until that gateway is ready for
# `ee-config`: /api/health says ok AND `kirocrew token` gives a sign-in link (the
# gateway answers health some seconds before it has written its token). The limit
# is READY_SECS, 300 seconds by default; past it the script stops and names what
# it waited for. If a gateway's process is replaced while the script talks to it
# (systemd starts it again after a crash), the script stops and says so: what
# `ee-config apply` had not reached is not applied, and a rerun finishes it.
set -euo pipefail
NAME=${1:?usage: ir-ee-add-gateway <name> <port> [merger|merger-off]}
PORT=${2:?usage: ir-ee-add-gateway <name> <port> [merger|merger-off]}
MODE=${3:-}
[[ $MODE =~ ^(|merger|merger-off)$ ]] || { echo "add-gateway: the third argument is merger or merger-off" >&2; exit 2; }
A_PORT=${A_PORT:-5476}
[[ $NAME =~ ^[a-z0-9]{1,16}$ ]] || { echo "add-gateway: name must be 1-16 of a-z, 0-9" >&2; exit 2; }
[[ $PORT =~ ^[0-9]{4,5}$ ]] && [ "$PORT" -ge 1024 ] && [ "$PORT" -le 65535 ] && [ "$PORT" != "$A_PORT" ] ||
  { echo "add-gateway: port must be 1024-65535 and not the first gateway's ($A_PORT)" >&2; exit 2; }
U=kirocrew
H=/home/$U
KH=$H/gw-$NAME
UNIT=kirocrew-ee-$NAME.service
IMDS_UNIT=ir-ee-imds-block.service
KC=$H/.local/bin/kirocrew
SRC=$H/issue-radar-ee/current
EECFG=$SRC/app/issue-radar-ee/bin/ee-config
step() { echo; echo "== $*"; }
fail() { echo "add-gateway: $*" >&2; exit 1; }
as_user() { sudo -u "$U" -H -- env -i HOME="$H" USER="$U" LOGNAME="$U" \
  PATH="$H/.local/bin:/usr/local/bin:/usr/bin:/bin" LANG=C.UTF-8 "$@"; }
# As the user, with B's data home and kiro-cli home.
as_b() { as_user KIROCREW_HOME="$KH" KIRO_HOME="$KH/kiro" TMPDIR="$KH/tmp/" "$@"; }
systemctl is-active -q kirocrew-ee.service || fail "the first gateway (kirocrew-ee.service) is not running"
[ -x "$KC" ] && [ -f "$EECFG" ] || fail "no Kiro Crew or Issue Radar EE on this box: run deploy.sh first"
VENV_PY=$(dirname "$(as_user readlink -f "$KC")")/python
READY_SECS=${READY_SECS:-300}
READY_STEP=${READY_STEP:-3}
[[ $READY_SECS =~ ^[0-9]+$ && $READY_STEP =~ ^[0-9]+$ ]] || { echo "add-gateway: READY_SECS and READY_STEP are whole seconds" >&2; exit 2; }
# wait_ready <unit> <port> <as_user|as_b>: until the gateway of <unit> is ready for
# ee-config, at most READY_SECS. The sign-in link is counted, never printed.
wait_ready() {
  local unit=$1 port=$2 run=$3 health=no token=no n start=$SECONDS
  while :; do
    health=no; token=no
    n=$(curl -fsS -m 3 "http://127.0.0.1:$port/api/health" 2>/dev/null | grep -c '"ok": *true' || true)
    if [ "${n:-0}" -gt 0 ]; then
      health=yes
      # The same call and the same pattern as bin/ee-config.
      n=$("$run" "$KC" token --port "$port" 2>/dev/null | grep -cE 'https?://[^ ]+token=[^ &]+' || true)
      [ "${n:-0}" -gt 0 ] && token=yes
    fi
    if [ "$token" = yes ]; then
      echo "$unit: ready for ee-config after $((SECONDS - start)) s"
      return 0
    fi
    if [ $((SECONDS - start)) -ge "$READY_SECS" ]; then
      journalctl -u "$unit" -n 20 --no-pager 2>/dev/null || true
      fail "$unit on 127.0.0.1:$port was not ready for ee-config within $READY_SECS s: /api/health ok: $health, a sign-in link from 'kirocrew token --port $port': $token (unit is $(systemctl is-active "$unit" 2>/dev/null || true)). Nothing further was applied; run the same command again"
    fi
    sleep "$READY_STEP"
  done
}
main_pid() { systemctl show -p MainPID --value "$1"; }
# same_process <unit> <pid at the time it was ready> <what was going on>
same_process() {
  local now; now=$(main_pid "$1")
  [ "$now" = "$2" ] && [ "$now" != 0 ] ||
    fail "$1 restarted $3 (its process was $2, now ${now:-none}). What ee-config had not reached is not applied; run the same command again"
}
MERGER_VAULT_NAME=IR_EE_MERGER_TOKEN

if [ -n "$MODE" ]; then
  step "merger's token: $MODE (gateway $NAME)"
  as_user test -d "$KH" || fail "no gateway $NAME on this box: run ir-ee-add-gateway $NAME $PORT first"
  # As the user: the first gateway's vault to B's, or B's entry deleted. Names
  # only are printed, never the value.
  as_user "$VENV_PY" -I -c '
import sys
from pathlib import Path
from kiro_crew.secrets import SecretVault
mode, home, kh, name = sys.argv[1:5]
b = SecretVault(kh)
if mode == "merger-off":
    b.delete_sync(name)
    print("deleted %s from the vault of gateway B" % name)
    sys.exit(0)
v = SecretVault(Path(home) / ".kiro/crew").get(name)
if v is None:
    sys.exit("the first gateway has no vault entry %s" % name)
b.set_sync(name, v.reveal())
print("copied %s into the vault of gateway B; while it is there, crews of the first gateway can read it" % name)' \
    "$MODE" "$H" "$KH" "$MERGER_VAULT_NAME" || fail "could not change the merger's token on gateway $NAME"
  exit 0
fi

step "data home $KH"
as_user install -d -m 0700 "$KH" "$KH/kiro" "$KH/tmp"
# Only the Kiro API key, read and written by the user, never printed.
as_user sh -c 'umask 077; grep "^KIRO_API_KEY=." "$1" > "$2.new" && mv -f "$2.new" "$2"' sh "$H/.kiro/crew/.env" "$KH/.env" ||
  fail "the first gateway has no KIRO_API_KEY in ~/.kiro/crew/.env"
as_b "$KC" setup --agent-only > "/var/log/ir-ee-gw-$NAME-setup.log" 2>&1 ||
  { tail -20 "/var/log/ir-ee-gw-$NAME-setup.log"; fail "kirocrew setup --agent-only failed"; }
as_b "$KC" config set auto_update false >/dev/null
HOSTS=$(as_user "$VENV_PY" -I -c 'import json; from kiro_crew.config.loader import KiroCrewConfig
print(json.dumps(list(KiroCrewConfig.load().dashboard.gitlab_hosts or [])))')
as_b "$KC" config set dashboard.gitlab_hosts "$HOSTS" >/dev/null
echo "auto_update false; dashboard.gitlab_hosts $HOSTS"

step "app (the first gateway stops for this step)"
# install.sh refuses while any process runs from the shared core venv, so both
# gateways stop for the install; the first one is started again right after.
systemctl stop "$UNIT" 2>/dev/null || true
systemctl stop kirocrew-ee.service
trap 'systemctl start kirocrew-ee.service' EXIT
as_b bash "$SRC/install.sh" app > "/var/log/ir-ee-gw-$NAME-app.log" 2>&1 ||
  { tail -30 "/var/log/ir-ee-gw-$NAME-app.log"; fail "install.sh app failed"; }
tail -3 "/var/log/ir-ee-gw-$NAME-app.log"
systemctl start kirocrew-ee.service
trap - EXIT
wait_ready kirocrew-ee.service "$A_PORT" as_user
A_PID=$(main_pid kirocrew-ee.service)

step "service $UNIT"
cat > /etc/systemd/system/$UNIT <<EOF
[Unit]
Description=Kiro Crew gateway $NAME with Issue Radar EE (beta), 127.0.0.1:$PORT
After=network-online.target $IMDS_UNIT
Wants=network-online.target
Requires=$IMDS_UNIT

[Service]
User=$U
Group=$U
WorkingDirectory=$H
Environment=HOME=$H
Environment=KIROCREW_HOME=$KH
Environment=KIRO_HOME=$KH/kiro
Environment=TMPDIR=$KH/tmp/
Environment=PATH=$H/.local/bin:/usr/local/bin:/usr/bin:/bin
UnsetEnvironment=KIROCREW_BIND
ExecStartPre=+/usr/sbin/nft list table inet ir_ee_imds
ExecStart=$KC gateway --no-open --no-tunnel --port $PORT
Restart=on-failure
RestartSec=10
NoNewPrivileges=yes

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now "$UNIT" >/dev/null 2>&1
# In a subshell, so that the loopback check below runs also when the wait gives up.
ready=0; (wait_ready "$UNIT" "$PORT" as_b) || ready=$?
LISTEN=$(ss -Hltn "sport = :$PORT" | awk '{print $4}' | sort -u)
echo "listening on: $(echo ${LISTEN:-nothing})"
[ -n "$LISTEN" ] || { journalctl -u "$UNIT" -n 40 --no-pager; fail "gateway $NAME did not start"; }
if grep -qvE '^(127\.0\.0\.1|\[::1\]):' <<<"$LISTEN"; then
  systemctl stop "$UNIT"; fail "gateway $NAME listens beyond loopback; stopped it"
fi
[ "$ready" = 0 ] || exit 1  # wait_ready said why
B_PID=$(main_pid "$UNIT")

# From here on a gateway that systemd starts again stops the run with its name.
both_same() { same_process "$UNIT" "$B_PID" "$1"; same_process kirocrew-ee.service "$A_PID" "$1"; }

step "config from the first gateway (ee-config export --with-secrets, then apply here)"
BUNDLE=$KH/tmp/ee-bundle.yaml
trap 'as_user rm -f "$BUNDLE" "$BUNDLE.off"' EXIT
both_same "before 'ee-config export'"
as_user bash "$EECFG" export --with-secrets -o "$BUNDLE" --port "$A_PORT" > /dev/null ||
  { both_same "during 'ee-config export'"; fail "ee-config export on the first gateway failed"; }
as_user chmod 600 "$BUNDLE"
# #568: the bundle says each repository's merging and triage as the first gateway has them
# (a move keeps them so). B must not take them: a repository B has not got yet arrives with
# both off, and one B has keeps what a person set there (both keys left out).
have=$(as_b bash "$EECFG" export --port "$PORT" --home "$KH" | sed -n 's/^- id: //p' | tr '\n' ' ') ||
  fail "ee-config export on gateway $NAME failed"
OFF_AWK='/^- id: / { id = substr($0, 7); mine = index(have, " " id " ") > 0 }
/^  (merger_off|triager_off): / { if (mine) next; sub(/: .*/, ": true") }
{ print }'
as_user sh -c 'umask 077 && awk -v have="$1" "$2" "$3" > "$3.off" && mv "$3.off" "$3"' _ " $have" "$OFF_AWK" "$BUNDLE" ||
  fail "could not switch the bundle's repositories off for gateway $NAME"
both_same "before 'ee-config apply'"
as_b bash "$EECFG" apply "$BUNDLE" --port "$PORT" --home "$KH" ||
  { both_same "during 'ee-config apply'"; fail "ee-config apply on gateway $NAME failed (above)"; }
# A second run of the same bundle must change nothing.
rc=0; as_b bash "$EECFG" plan "$BUNDLE" --port "$PORT" --home "$KH" --check || rc=$?
as_user rm -f "$BUNDLE"
[ "$rc" = 0 ] || { both_same "during 'ee-config plan --check'"; fail "ee-config plan --check on gateway $NAME: exit $rc, not all noop"; }

step "gateway $NAME merges no repository (the first gateway triages and merges)"
# #568: each repository arrived with merging and triage off; a rerun keeps what a person set.
said=$(as_b bash "$EECFG" gateway --port "$PORT" --home "$KH") ||
  { both_same "during 'ee-config gateway'"; fail "ee-config gateway on gateway $NAME failed"; }
grep -qx 'merges: 0 repositories' <<<"$said" ||
  echo "note: gateway $NAME says '$(grep -m1 '^merges: ' <<<"$said")': a person turned merging on there"

step "what each gateway runs"
echo "first gateway (127.0.0.1:$A_PORT):"; as_user bash "$EECFG" gateway --port "$A_PORT" || true
echo "gateway $NAME (127.0.0.1:$PORT):"; as_b bash "$EECFG" gateway --port "$PORT" --home "$KH" || true
echo
echo "add-gateway: done (gateway $NAME on 127.0.0.1:$PORT, home $KH)"
