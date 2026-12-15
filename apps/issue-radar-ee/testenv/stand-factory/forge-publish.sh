#!/bin/bash
# Put the stand's Bitbucket and TeamCity behind their public (CloudFront) host names.
# Runs as root on the stand (testenv/stand-forge-cloudfront.sh sends it). Idempotent.
#
#   forge-publish.sh check                      what an anonymous caller gets on the loopback ports
#   forge-publish.sh publish <bitbucket host> <teamcity host>
#
# `check` must pass before anything is published: no setup page open, no data
# without a login. `publish` runs it first and refuses to go on if it fails.
set -euo pipefail
BB_STATE=${BITBUCKET_STATE:-/root/ee-bitbucket}
TC_STATE=${TEAMCITY_STATE:-/root/ee-teamcity}
BB_PORT=${BITBUCKET_PORT:-7990}
TC_PORT=${TEAMCITY_PORT:-8111}
BB=http://127.0.0.1:$BB_PORT
TC=http://127.0.0.1:$TC_PORT
code() { curl -s -o /dev/null -m 15 -w '%{http_code}' "$@" || true; }

check() {
  local fail=0 got want path want_path
  # Data needs a login (401); the pages that could hand out an account lead to the login (302).
  for want_path in "401 $BB/rest/api/latest/projects" "401 $BB/rest/api/latest/repos" \
                   "401 $BB/scm/$(printf %s "${BITBUCKET_PROJECT:-EE}" | tr A-Z a-z)/${BITBUCKET_REPO:-calc}.git/info/refs?service=git-upload-pack" \
                   "302 $BB/setup" "302 $BB/signup" \
                   "401 $TC/app/rest/server" "401 $TC/app/rest/projects" "401 $TC/guestAuth/app/rest/server" \
                   "302 $TC/registerUser.html" "302 $TC/setupAdmin.html" "302 $TC/mnt"; do
    want=${want_path%% *}; path=${want_path#* }
    got=$(code "$path")
    if [ "$got" = "$want" ]; then echo "ok       anonymous $got ${path#http://127.0.0.1:*/}"; else echo "error    anonymous GET $path -> $got, expected $want"; fail=1; fi
  done
  # Followed to the end, each of those must land on the login page, not on a form
  # that works without one.
  for path in "$BB/setup" "$BB/signup" "$TC/registerUser.html" "$TC/setupAdmin.html"; do
    got=$(curl -s -L -o /dev/null -m 15 -w '%{url_effective}' "$path" || true)
    case "$got" in */login*) ;; *) echo "error    $path ends at '${got}', not at the login page"; fail=1;; esac
  done
  return $fail
}

publish() {
  local bb_host=$1 tc_host=$2 host
  for host in "$bb_host" "$tc_host"; do
    case "$host" in *[!a-z0-9.-]*|"") echo "error    not a host name: $host"; exit 2;; esac
  done
  check || { echo "error    not publishing: an anonymous caller gets too much"; exit 1; }

  # nginx: one server per host name, like the stand's other apps.
  conf() {  # conf <file> <host> <port> <max body>
    cat > "$1.new" <<CONF
server {
    listen 80;
    listen [::]:80;
    server_name $2;
    client_max_body_size $4;
    proxy_http_version 1.1;
    proxy_set_header Host \$host;
    proxy_set_header X-Real-IP \$remote_addr;
    proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto https;
    proxy_set_header X-Forwarded-Host \$host;
    proxy_set_header Upgrade \$http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_read_timeout 300s;
    location / {
        proxy_pass http://127.0.0.1:$3;
    }
}
CONF
    if cmp -s "$1.new" "$1"; then rm -f "$1.new"; echo "ok       $1"; else mv "$1.new" "$1"; chmod 644 "$1"; echo "change   $1 -> $2"; fi
  }
  conf /etc/nginx/conf.d/ee-bitbucket.conf "$bb_host" "$BB_PORT" 1g
  conf /etc/nginx/conf.d/ee-teamcity.conf "$tc_host" "$TC_PORT" 100m
  nginx -t 2>/dev/null || { nginx -t; exit 1; }
  systemctl reload nginx

  # Bitbucket: it must know it is served as https://<host> (redirects, XSRF checks,
  # clone addresses). The proxy settings are start-up properties; the base address
  # is a row in its database, changed while Bitbucket is stopped.
  local home props restart=0
  home=$(docker volume inspect -f '{{.Mountpoint}}' ee-bitbucket-home)
  props=$home/shared/bitbucket.properties
  setprop() { if grep -qx "$1=$2" "$props"; then return 0; fi; sed -i "/^$1=/d" "$props"; echo "$1=$2" >> "$props"; restart=1; }
  setprop server.proxy-name "$bb_host"; setprop server.proxy-port 443
  setprop server.scheme https; setprop server.secure true
  if [ "$(docker exec ee-bitbucket-db psql -U bitbucket -d bitbucket -At -c "select prop_value from app_property where prop_key='instance.url'")" != "https://$bb_host" ]; then restart=1; fi
  if [ "$restart" = 1 ]; then
    docker stop ee-bitbucket >/dev/null
    # psql fills :'url' in only for a statement read from stdin, not for -c.
    echo "update app_property set prop_value=:'url' where prop_key='instance.url'" \
      | docker exec -i ee-bitbucket-db psql -U bitbucket -d bitbucket -q -v ON_ERROR_STOP=1 -v url="https://$bb_host" >/dev/null
    docker start ee-bitbucket >/dev/null
    for _ in $(seq 1 120); do case "$(curl -fsS -m 5 "$BB/status" 2>/dev/null || true)" in *RUNNING*) break;; esac; sleep 5; done
    echo "change   Bitbucket restarted as https://$bb_host"
  else
    echo "ok       Bitbucket is https://$bb_host"
  fi

  # TeamCity: its root address, used in the links it reports to Bitbucket. The
  # global settings are read, changed and written back as one document.
  TC="$TC" TC_PW_FILE="$TC_STATE/admin.pw" TC_ROOT="https://$tc_host" python3 - <<'PY'
import base64, json, os, sys, urllib.error, urllib.request
base, root = os.environ["TC"], os.environ["TC_ROOT"]
with open(os.environ["TC_PW_FILE"]) as f:
    auth = "Basic " + base64.b64encode(("ee-admin:" + f.read().strip()).encode()).decode()
def call(method, body=None):
    req = urllib.request.Request(base + "/app/rest/server/globalSettings", method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": auth, "Accept": "application/json",
                                          "Content-Type": "application/json", "Origin": base})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"error    TeamCity global settings: {e.code} {e.read().decode('utf-8', 'replace')[:300]}")
settings = call("GET")
if settings.get("rootUrl") == root:
    print(f"ok       TeamCity is {root}")
else:
    settings["rootUrl"] = root
    if call("PUT", settings).get("rootUrl") != root:
        sys.exit("error    TeamCity did not take its root address")
    print(f"change   TeamCity root address is {root}")
PY
  check >/dev/null || { echo "error    after publishing, an anonymous caller gets too much"; check; exit 1; }
  echo "ok       anonymous callers still get no data on the loopback ports"
}

case "${1:-}" in
  check) check;;
  publish) [ $# = 3 ] || { sed -n '2,10p' "$0"; exit 2; }; publish "$2" "$3";;
  *) sed -n '2,10p' "$0"; exit 2;;
esac
