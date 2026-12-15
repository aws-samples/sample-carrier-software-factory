#!/bin/bash
# Redmine 5.1 for the Issue Radar EE e2e, in docker, listening on 127.0.0.1 only.
# Runs as root on a docker host (the stand: testenv/stand-redmine.sh sends it over
# SSM). Idempotent: an existing container is started, never recreated; seed.rb then
# brings users, API keys, the project and the custom fields to the wanted state.
#
# Secrets never appear in the output as plain text. With PUBKEY_B64 (a base64 PEM
# RSA public key) each one is printed as `EE-SECRET <name> <base64 RSA-OAEP
# ciphertext>`; without it they go only to $STATE/secrets.txt (0600).
#
#   REDMINE_PORT (3000)  REDMINE_STATE (/root/ee-redmine)  REDMINE_PROJECT (ee-multi)
#   REDMINE_REPOS        possible values of Repos (default ee-probe/calc,ee-probe/ka-boo,ee-probe/calc2,ee-probe/calc3)
#   EXTRA_LABELS         more possible values of Labels, comma-separated (crew:<id> labels)
set -euo pipefail
NAME=ee-redmine
PORT=${REDMINE_PORT:-3000}
# redmine:5.1, pinned by digest (the multi-arch index digest, recorded 2026-11-08).
IMAGE=public.ecr.aws/docker/library/redmine:5.1@sha256:a6815582a9c53019583b542a69f7c7a18a2e5d9b3696ddd2fd29d6e186002875
STATE=${REDMINE_STATE:-/root/ee-redmine}
LABELS="tier::1,tier::2,tier::3,tier::4,crew: needs human,crew: in progress,factory${EXTRA_LABELS:+,$EXTRA_LABELS}"
NET=ee-redmine
umask 077
install -d -m 700 "$STATE"
[ -s "$STATE/secret_key_base" ] || openssl rand -hex 64 > "$STATE/secret_key_base"
[ -s "$STATE/admin.pw" ] || { openssl rand -base64 24 | tr -d '/+=\n'; echo 'aA1!'; } > "$STATE/admin.pw"

# Its own bridge network, so containers on docker's default bridge (CI jobs) cannot
# reach it by container address.
docker network inspect "$NET" >/dev/null 2>&1 || { docker network create "$NET" >/dev/null; echo "change   network $NET created"; }
if ! docker container inspect "$NAME" >/dev/null 2>&1; then
  docker volume create ee-redmine-db >/dev/null
  docker volume create ee-redmine-files >/dev/null
  # The key comes from the environment (-e NAME), not from the command line.
  REDMINE_SECRET_KEY_BASE=$(cat "$STATE/secret_key_base") \
    docker run -d -q --name "$NAME" --restart unless-stopped --network "$NET" -p "127.0.0.1:$PORT:3000" \
      -e REDMINE_SECRET_KEY_BASE \
      -v ee-redmine-db:/usr/src/redmine/sqlite -v ee-redmine-files:/usr/src/redmine/files \
      "$IMAGE" >/dev/null
  echo "change   container $NAME started from $IMAGE on 127.0.0.1:$PORT"
else
  NETS=$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$NAME")
  if [ "$NETS" != "$NET " ]; then
    case " $NETS" in *" $NET "*) ;; *) docker network connect "$NET" "$NAME";; esac
    for n in $NETS; do [ "$n" = "$NET" ] || docker network disconnect "$n" "$NAME"; done
    docker restart "$NAME" >/dev/null
    echo "change   container $NAME moved to network $NET only"
  elif [ "$(docker inspect -f '{{.State.Running}}' "$NAME")" != true ]; then
    docker start "$NAME" >/dev/null
    echo "change   container $NAME started again"
  else
    echo "ok       container $NAME running"
  fi
fi
# Refuse anything but one loopback-only port: this Redmine must never be reachable from outside.
WANT="{\"3000/tcp\":[{\"HostIp\":\"127.0.0.1\",\"HostPort\":\"$PORT\"}]}"
HAVE=$(docker inspect -f '{{json .HostConfig.PortBindings}}' "$NAME")
MODE=$(docker inspect -f '{{.HostConfig.NetworkMode}} {{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$NAME")
case "$MODE" in host*|*" host "*) MODE_OK=no;; *) [ "${MODE#* }" = "$NET " ] && MODE_OK=yes || MODE_OK=no;; esac
if [ "$HAVE" != "$WANT" ] || [ "$MODE_OK" != yes ]; then
  echo "error    $NAME publishes $HAVE on network $MODE, not 127.0.0.1:$PORT on $NET only; fix it by hand"; exit 1
fi
if [ "$(docker inspect -f '{{.HostConfig.RestartPolicy.Name}}' "$NAME")" != unless-stopped ]; then
  docker update --restart unless-stopped "$NAME" >/dev/null
  echo "change   container $NAME: restart policy unless-stopped"
fi
docker image inspect "$IMAGE" >/dev/null 2>&1 || docker pull -q "$IMAGE" >/dev/null
if [ "$(docker inspect -f '{{.Image}}' "$NAME")" != "$(docker image inspect -f '{{.Id}}' "$IMAGE")" ]; then
  echo "error    $NAME does not run the pinned image $IMAGE; recreate it by hand (the data is on the volumes)"; exit 1
fi
for v in ee-redmine-db:/usr/src/redmine/sqlite ee-redmine-files:/usr/src/redmine/files; do
  docker inspect -f '{{range .Mounts}}{{.Name}}:{{.Destination}} {{end}}' "$NAME" | grep -q "$v" \
    || { echo "error    $NAME does not mount $v; its data would not survive; fix it by hand"; exit 1; }
done

for _ in $(seq 1 90); do
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/login" || true)
  [ "$code" = 200 ] && break
  sleep 5
done
[ "$code" = 200 ] || { echo "error    Redmine did not answer on 127.0.0.1:$PORT (last HTTP $code)"; docker logs --tail 30 "$NAME"; exit 1; }

RB=$(mktemp); trap 'rm -f "$RB"' EXIT
if [ -n "${SEED_RB_B64:-}" ]; then echo "$SEED_RB_B64" | base64 -d > "$RB"; else cp "$(dirname "$0")/seed.rb" "$RB"; fi
chmod 644 "$RB"  # no secret in it; the redmine user in the container reads it
docker cp -q "$RB" "$NAME:/tmp/ee-seed.rb"
EE_ADMIN_PW=$(cat "$STATE/admin.pw") EE_PROJECT=${REDMINE_PROJECT:-ee-multi} \
  EE_REPOS=${REDMINE_REPOS:-ee-probe/calc,ee-probe/ka-boo,ee-probe/calc2,ee-probe/calc3} EE_LABELS=$LABELS \
  docker exec -u redmine -e EE_ADMIN_PW -e EE_PROJECT -e EE_REPOS -e EE_LABELS -e RAILS_LOG_LEVEL=warn "$NAME" \
    bundle exec rails runner -e production /tmp/ee-seed.rb > "$STATE/out.txt" 2> "$STATE/err.txt" \
  || { echo "error    seed.rb failed:"; grep -v 'EE-JSON' "$STATE/err.txt" | tail -20; rm -f "$STATE/out.txt"; exit 1; }
docker exec "$NAME" rm -f /tmp/ee-seed.rb

python3 - "$STATE" <<'PY'
import base64, json, os, subprocess, sys
state = sys.argv[1]
line = [l for l in open(f"{state}/out.txt") if l.startswith("EE-JSON ")][-1]
os.remove(f"{state}/out.txt")
data = json.loads(line[len("EE-JSON "):])
for c in data["changes"]:
    print(f"change   {c}")
print(f"done     {len(data['changes'])} change(s)")
secrets = dict(data["secrets"])
with open(f"{state}/admin.pw") as f:
    secrets["admin_password"] = f.read().strip()
pub = os.environ.get("PUBKEY_B64", "")
if not pub:
    fd = os.open(f"{state}/secrets.txt", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.writelines(f"{k}: {v}\n" for k, v in sorted(secrets.items()))
    print(f"secrets  in {state}/secrets.txt (0600)")
    sys.exit(0)
pem = f"{state}/pub.pem"
with open(pem, "wb") as f:
    f.write(base64.b64decode(pub))
for k, v in sorted(secrets.items()):
    ct = subprocess.run(["openssl", "pkeyutl", "-encrypt", "-pubin", "-inkey", pem,
                         "-pkeyopt", "rsa_padding_mode:oaep"], input=v.encode(),
                        capture_output=True, check=True).stdout
    print(f"EE-SECRET {k} {base64.b64encode(ct).decode()}")
os.remove(pem)
PY
