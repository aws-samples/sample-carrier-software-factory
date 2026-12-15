#!/bin/bash
# Redmine for the Issue Radar EE multi-repo e2e (design v0.1, T9): Redmine 5.1 in
# docker on the stand, 127.0.0.1 only, with a project whose issues span
# ee-probe/calc and ee-probe/ka-boo, one user per role and their API keys.
# Run testenv/stand-seed.sh first (it writes the secrets.yaml this adds to).
# Safe to run again. Details: testenv/stand-factory/README.md, "Redmine".
#
#   AWS_PROFILE=... IID=<instance> WORKSHOP=<KiroCrewWorkshop checkout> \
#   FORGE_URL=https://<gitlab> bash testenv/stand-redmine.sh [--admin-out <file>]
#
# The setup runs as root on the instance through the workshop's
# dev/test-stand/ssm-run.sh. The secrets come back encrypted to a key pair made
# for this run, so they are in no SSM output in plain text.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ADMIN_OUT=()
[ "${1:-}" = --admin-out ] && ADMIN_OUT=("$2")
: "${WORKSHOP:?set WORKSHOP to a KiroCrewWorkshop checkout}" "${FORGE_URL:?set FORGE_URL to the GitLab web address}"
HOST=$(printf '%s' "$FORGE_URL" | sed -E 's#^[a-z]+://([^/:]+).*#\1#')
OUT=${OUT:-$HOME/issue-radar-ee-stand/$HOST}
[ -f "$OUT/secrets.yaml" ] || { echo "no $OUT/secrets.yaml: run testenv/stand-seed.sh first"; exit 2; }
# How a gateway reaches Redmine: on the stand itself 127.0.0.1:3000, from this
# machine an SSM port-forward to it (README).
REDMINE_URL=${REDMINE_URL:-http://127.0.0.1:13000}

T=$(mktemp -d); chmod 700 "$T"; trap 'rm -rf "$T"' EXIT
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$T/key.pem" 2>/dev/null
openssl pkey -in "$T/key.pem" -pubout -out "$T/pub.pem"
{
  echo "#!/bin/bash"
  printf 'export PUBKEY_B64=%q SEED_RB_B64=%q EXTRA_LABELS=%q\n' \
    "$(base64 < "$T/pub.pem" | tr -d '\n')" "$(base64 < "$HERE/stand-factory/redmine/seed.rb" | tr -d '\n')" \
    "${EXTRA_LABELS:-}"
  cat "$HERE/stand-factory/redmine/setup.sh"
} > "$T/run.sh"
(cd "$WORKSHOP/dev/test-stand" && bash ssm-run.sh "$T/run.sh" 900) > "$T/out.txt" || true
grep -q '^status: Success' "$T/out.txt" || { grep -v '^EE-SECRET ' "$T/out.txt"; exit 1; }
PY=python3; command -v uv >/dev/null && PY="uv run --no-project --quiet python"
$PY "$HERE/stand-factory/redmine/apply.py" "$T/out.txt" "$T/key.pem" "$OUT" "$FORGE_URL" "$REDMINE_URL" ${ADMIN_OUT[@]+"${ADMIN_OUT[@]}"}
