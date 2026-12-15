#!/bin/bash
# TeamCity (server and one agent) for the Issue Radar EE stand, in docker, the
# server listening on 127.0.0.1 only. Runs as root on a docker host
# (testenv/stand-teamcity.sh sends it there).
# Idempotent: existing containers are started, never recreated.
#
# The first start is unattended: no setup wizard is ever open to a visitor. The
# administrator is created through the super user token, which TeamCity writes to
# a file inside its data volume; the token is never printed.
#
#   ACCEPT_TEAMCITY_LICENSE=yes   needed once, on the first start (see below)
#   TEAMCITY_PORT (8111)  TEAMCITY_STATE (/root/ee-teamcity)  TEAMCITY_HEAP (2g)
#   TEAMCITY_IMAGE, TEAMCITY_AGENT_IMAGE   default: 2026.2.1, pinned by digest
set -euo pipefail
NAME=ee-teamcity
AGENT=ee-teamcity-agent
NET=ee-forge
PORT=${TEAMCITY_PORT:-8111}
STATE=${TEAMCITY_STATE:-/root/ee-teamcity}
# Pinned by digest (multi-arch index digests, recorded 2026-11-11).
IMAGE=${TEAMCITY_IMAGE:-docker.io/jetbrains/teamcity-server:2026.2.1@sha256:420c18fa22f548fecda4090d39d007be838b012e5bf9685fea37b5f20fd45f40}
AGENT_IMAGE=${TEAMCITY_AGENT_IMAGE:-docker.io/jetbrains/teamcity-agent:2026.2.1@sha256:a590d02caa6b1d1dc6ef100b98de237de7001001c250498bc26f0be4ede55e54}
URL=http://127.0.0.1:$PORT
umask 077
install -d -m 700 "$STATE"
[ -s "$STATE/admin.pw" ] || { openssl rand -base64 24 | tr -d '/+=\n'; echo 'aA1'; } > "$STATE/admin.pw"

docker network inspect "$NET" >/dev/null 2>&1 || { docker network create "$NET" >/dev/null; echo "change   network $NET created"; }

if ! docker container inspect "$NAME" >/dev/null 2>&1; then
  docker volume create ee-teamcity-data >/dev/null
  docker volume create ee-teamcity-logs >/dev/null
  DATA=$(docker volume inspect -f '{{.Mountpoint}}' ee-teamcity-data)
  # The image runs as uid 1000 and refuses to start on a data directory it cannot write.
  chown 1000:1000 "$DATA" "$(docker volume inspect -f '{{.Mountpoint}}' ee-teamcity-logs)"
  docker run -d -q --name "$NAME" --restart unless-stopped --network "$NET" -p "127.0.0.1:$PORT:8111" \
    -e TEAMCITY_SERVER_MEM_OPTS="-Xmx${TEAMCITY_HEAP:-2g}" \
    -e TEAMCITY_SERVER_OPTS="-Dteamcity.startup.maintenance=false" \
    -v ee-teamcity-data:/data/teamcity_server/datadir -v ee-teamcity-logs:/opt/teamcity/logs "$IMAGE" >/dev/null
  echo "change   container $NAME started from $IMAGE on 127.0.0.1:$PORT"
elif [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" != true ]; then
  docker start "$NAME" >/dev/null; echo "change   container $NAME started again"
else
  echo "ok       container $NAME running"
fi
WANT="{\"8111/tcp\":[{\"HostIp\":\"127.0.0.1\",\"HostPort\":\"$PORT\"}]}"
HAVE=$(docker inspect -f '{{json .HostConfig.PortBindings}}' "$NAME")
[ "$HAVE" = "$WANT" ] || { echo "error    $NAME publishes $HAVE, not 127.0.0.1:$PORT only; fix it by hand"; exit 1; }

DATA=$(docker volume inspect -f '{{.Mountpoint}}' ee-teamcity-data)
LOGS=$(docker volume inspect -f '{{.Mountpoint}}' ee-teamcity-logs)
# Whether this start logged its super user token (seed.py reads the token itself,
# to create the administrator). Only its presence is used here; it is never printed.
su_token() { grep -a 'Super user authentication token' "$LOGS/teamcity-server.log" 2>/dev/null | tail -n 1 | sed -E 's/.*token: ([0-9]+).*/\1/'; }
# The first start stops at JetBrains' licence agreement. Accepting it is a legal act
# of the person who runs this, so it happens only with ACCEPT_TEAMCITY_LICENSE=yes
# (and without the "send usage statistics" consent).
stage() { curl -s -m 10 "$URL/mnt" | grep -a -o -m1 'Stage: [A-Z_]*' | cut -d' ' -f2; }
for _ in $(seq 1 60); do
  CODE=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$URL/login.html" || true)
  case "$CODE" in 200|302) break;; esac
  [ "$(stage)" = LICENSE_AGREEMENT_SCREEN ] && break
  sleep 5
done
if [ "$CODE" != 200 ] && [ "$CODE" != 302 ] && [ "$(stage)" = LICENSE_AGREEMENT_SCREEN ]; then
  if [ "${ACCEPT_TEAMCITY_LICENSE:-}" != yes ]; then
    echo "error    TeamCity waits for its licence agreement: read it at $URL (through a port-forward) and run again with ACCEPT_TEAMCITY_LICENSE=yes"
    exit 3
  fi
  JAR=$(mktemp); PAGE=$(curl -s -m 10 -c "$JAR" "$URL/mnt")
  meta() { printf '%s' "$PAGE" | grep -a -o "<meta name=\"$1\" content=\"[^\"]*\"" | sed -E 's/.*content="([^"]*)"/\1/'; }
  printf 'header = "%s: %s"\n' "$(meta csrf-header-name)" "$(meta tc-csrf-token)" \
    | curl -s -m 30 -o /dev/null -w 'change   licence agreement accepted (HTTP %{http_code})\n' -K - -b "$JAR" -X POST "$URL/mnt/do/acceptLicenseAgreement"
  rm -f "$JAR"
fi
# Up means: the login page answers (200), or sends to the "create administrator"
# page (302) on a server that has no administrator yet.
for _ in $(seq 1 90); do
  CODE=$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$URL/login.html" || true)
  case "$CODE" in 200|302) [ -n "$(su_token)" ] && break;; esac
  sleep 5
done
echo "state    GET /login.html -> $CODE; super user token in the log: $([ -n "$(su_token)" ] && echo yes || echo no)"
if { [ "$CODE" != 200 ] && [ "$CODE" != 302 ]; } || [ -z "$(su_token)" ]; then
  echo "--- what the server shows"
  curl -s -L -m 10 "$URL/" | sed -e 's/<[^>]*>/ /g' | tr -s ' \n\t' ' ' | head -c 600; echo
  echo "--- container"; docker logs --tail 15 "$NAME" 2>&1 | grep -v -i token | cut -c1-200
  exit 1
fi

# One agent, on the same docker network, publishing nothing. It keeps its own
# configuration (and the authorization the server gave it) in a volume.
if ! docker container inspect "$AGENT" >/dev/null 2>&1; then
  docker volume create ee-teamcity-agent-conf >/dev/null
  chown 1000:1000 "$(docker volume inspect -f '{{.Mountpoint}}' ee-teamcity-agent-conf)"
  docker run -d -q --name "$AGENT" --restart unless-stopped --network "$NET" \
    -e SERVER_URL="http://$NAME:8111" -e AGENT_NAME=ee-agent-1 \
    -v ee-teamcity-agent-conf:/data/teamcity_agent/conf "$AGENT_IMAGE" >/dev/null
  echo "change   container $AGENT started from $AGENT_IMAGE (no published port)"
elif [ "$(docker inspect -f '{{.State.Running}}' "$AGENT")" != true ]; then
  docker start "$AGENT" >/dev/null; echo "change   container $AGENT started again"
else
  echo "ok       container $AGENT running"
fi
HAVE=$(docker inspect -f '{{json .HostConfig.PortBindings}}' "$AGENT")
[ "$HAVE" = "{}" ] || { echo "error    $AGENT publishes $HAVE; it must publish nothing"; exit 1; }
