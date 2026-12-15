#!/bin/bash
# Bitbucket Data Center for the Issue Radar EE stand, in docker, listening on
# 127.0.0.1 only, with its own PostgreSQL (no published port). Runs as root on a
# docker host (testenv/stand-bitbucket.sh sends it there). Idempotent: existing
# containers are started, never recreated.
#
# The licence is Atlassian's public timebomb licence (3 hours). A systemd timer
# puts a fresh one in every 2 hours (ee-bitbucket-license.timer).
#
#   BITBUCKET_PORT (7990)  BITBUCKET_STATE (/root/ee-bitbucket)
#   BITBUCKET_BASE_URL     the address people open (default http://127.0.0.1:$BITBUCKET_PORT)
#   BITBUCKET_IMAGE        default: 9.4.26, pinned by digest
#   BITBUCKET_DB_IMAGE     default: postgres 16, pinned by digest
#   BITBUCKET_JVM_MAX (2g)
#   LICENSE_PY             license.py (default: next to this script)
set -euo pipefail
NAME=ee-bitbucket
DB=ee-bitbucket-db
NET=ee-forge
PORT=${BITBUCKET_PORT:-7990}
STATE=${BITBUCKET_STATE:-/root/ee-bitbucket}
BASE_URL=${BITBUCKET_BASE_URL:-http://127.0.0.1:$PORT}
# Pinned by digest (multi-arch index digests, recorded 2026-11-11).
IMAGE=${BITBUCKET_IMAGE:-docker.io/atlassian/bitbucket:9.4.26@sha256:cb7dcf615afaa9b34f6a7a8fa75948ba82aa6eb6ec77bc47ef53ac10ef32d0e8}
DB_IMAGE=${BITBUCKET_DB_IMAGE:-public.ecr.aws/docker/library/postgres:16@sha256:f9a7b9ebf6f56201f949db745e47bc423c0f0f8294bafe991cc10bf74b029657}
BIN=/usr/local/sbin/ee-bitbucket-license
umask 077
install -d -m 700 "$STATE"
pw() { [ -s "$1" ] || { openssl rand -base64 24 | tr -d '/+=\n'; echo 'aA1'; } > "$1"; }
pw "$STATE/admin.pw"; pw "$STATE/db.pw"

LICENSE_PY=${LICENSE_PY:-$(cd "$(dirname "$0")" && pwd)/license.py}
[ -s "$LICENSE_PY" ] || { echo "error    no $LICENSE_PY"; exit 2; }
install -m 700 "$LICENSE_PY" "$BIN"

docker network inspect "$NET" >/dev/null 2>&1 || { docker network create "$NET" >/dev/null; echo "change   network $NET created"; }

if ! docker container inspect "$DB" >/dev/null 2>&1; then
  docker volume create ee-bitbucket-db >/dev/null
  docker run -d -q --name "$DB" --restart unless-stopped --network "$NET" \
    -e POSTGRES_USER=bitbucket -e POSTGRES_DB=bitbucket -e POSTGRES_PASSWORD_FILE=/run/db.pw \
    -e POSTGRES_INITDB_ARGS="--encoding=UTF8 --locale=C" \
    -v "$STATE/db.pw:/run/db.pw:ro" -v ee-bitbucket-db:/var/lib/postgresql/data "$DB_IMAGE" >/dev/null
  echo "change   container $DB started (no published port)"
elif [ "$(docker inspect -f '{{.State.Running}}' "$DB")" != true ]; then
  docker start "$DB" >/dev/null; echo "change   container $DB started again"
else
  echo "ok       container $DB running"
fi

if ! docker container inspect "$NAME" >/dev/null 2>&1; then
  docker volume create ee-bitbucket-home >/dev/null
  HOME_DIR=$(docker volume inspect -f '{{.Mountpoint}}' ee-bitbucket-home)
  install -d -m 750 -o 2003 -g 2003 "$HOME_DIR/shared"
  # Unattended setup: the first start reads these and skips the setup wizard, so
  # there is never a moment when the first visitor becomes the administrator.
  {
    echo "setup.displayName=EE stand Bitbucket"
    echo "setup.baseUrl=$BASE_URL"
    echo "setup.license=$("$BIN" print)"
    echo "setup.sysadmin.username=ee-admin"
    echo "setup.sysadmin.password=$(cat "$STATE/admin.pw")"
    echo "setup.sysadmin.displayName=EE Admin"
    echo "setup.sysadmin.emailAddress=ee-admin@example.invalid"
    echo "jdbc.driver=org.postgresql.Driver"
    echo "jdbc.url=jdbc:postgresql://$DB:5432/bitbucket"
    echo "jdbc.user=bitbucket"
    echo "jdbc.password=$(cat "$STATE/db.pw")"
    echo "feature.public.access=false"
  } > "$HOME_DIR/shared/bitbucket.properties"
  chown 2003:2003 "$HOME_DIR/shared/bitbucket.properties"; chmod 600 "$HOME_DIR/shared/bitbucket.properties"
  docker run -d -q --name "$NAME" --restart unless-stopped --network "$NET" -p "127.0.0.1:$PORT:7990" \
    -e SEARCH_ENABLED=false -e JVM_MINIMUM_MEMORY=1g -e JVM_MAXIMUM_MEMORY="${BITBUCKET_JVM_MAX:-2g}" \
    -v ee-bitbucket-home:/var/atlassian/application-data/bitbucket "$IMAGE" >/dev/null
  echo "change   container $NAME started from $IMAGE on 127.0.0.1:$PORT"
elif [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" != true ]; then
  docker start "$NAME" >/dev/null; echo "change   container $NAME started again"
else
  echo "ok       container $NAME running"
fi

# Refuse anything but one loopback-only port; the database publishes nothing.
WANT="{\"7990/tcp\":[{\"HostIp\":\"127.0.0.1\",\"HostPort\":\"$PORT\"}]}"
HAVE=$(docker inspect -f '{{json .HostConfig.PortBindings}}' "$NAME")
[ "$HAVE" = "$WANT" ] || { echo "error    $NAME publishes $HAVE, not 127.0.0.1:$PORT only; fix it by hand"; exit 1; }
HAVE=$(docker inspect -f '{{json .HostConfig.PortBindings}}' "$DB")
[ "$HAVE" = "{}" ] || { echo "error    $DB publishes $HAVE; it must publish nothing"; exit 1; }

for _ in $(seq 1 120); do
  S=$(curl -fsS -m 5 "http://127.0.0.1:$PORT/status" 2>/dev/null || true)
  case "$S" in *RUNNING*) break;; esac
  sleep 5
done
case "$S" in *RUNNING*) echo "ok       Bitbucket answers RUNNING";; *) echo "error    Bitbucket not up: ${S:-no answer}"; docker logs --tail 40 "$NAME" 2>&1 | grep -v -i password; exit 1;; esac

# An anonymous caller must get nothing: no setup wizard, no repositories.
CODE=$(curl -s -o /dev/null -m 10 -w '%{http_code}' "http://127.0.0.1:$PORT/rest/api/latest/projects")
SETUP=$(curl -s -o /dev/null -m 10 -w '%{http_code}' "http://127.0.0.1:$PORT/setup")
echo "check    anonymous GET /rest/api/latest/projects -> $CODE, /setup -> $SETUP"
[ "$CODE" = 401 ] || { echo "error    anonymous API call is not refused"; exit 1; }

# The licence: now, and every 2 hours from a timer (it lasts 3). A run that fails
# (Bitbucket restarting, Atlassian's page not answering) is tried again every 5
# minutes: waiting for the next 2-hour slot would let the licence run out.
cat > /etc/systemd/system/ee-bitbucket-license.service <<EOF
[Unit]
Description=Fresh timebomb licence for the stand's Bitbucket
After=docker.service
[Service]
Type=oneshot
Environment=BITBUCKET_PORT=$PORT
ExecStart=$BIN apply $STATE
Restart=on-failure
RestartSec=300
EOF
cat > /etc/systemd/system/ee-bitbucket-license.timer <<'EOF'
[Unit]
Description=Fresh timebomb licence for the stand's Bitbucket, every 2 hours
[Timer]
OnBootSec=5min
OnUnitActiveSec=2h
Persistent=true
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now ee-bitbucket-license.timer >/dev/null 2>&1
BITBUCKET_PORT=$PORT "$BIN" apply "$STATE"
systemctl list-timers ee-bitbucket-license.timer --no-pager | sed -n '1,2p'
