#!/bin/bash
# Run the seeded factory merger by hand, once per project, with the merger's group
# access token from secrets.yaml: the T9 "done when" check. It runs where a gateway
# would run the merger step: it clones main with that token, then runs
#   python3 -I factory/factory-merger.py --once --forge gitlab --url <forge.url> --project <path>
# with the token in FACTORY_MERGER_TOKEN. The token travels in the environment and
# a 0700 temp folder, never on a command line or in the output.
#
#   SECRETS=<.../secrets.yaml> FORGE_URL=https://<gitlab> bash check-merger.sh
#   PY        the Python that runs the merger, with PyYAML (default python3; on a
#             machine where python3 is not allowed: PY="uv run --no-project --with pyyaml python")
#   PROJECTS  default "ee-probe/calc ee-probe/ka-boo"
set -euo pipefail
: "${SECRETS:?set SECRETS to the secrets.yaml of the seed}" "${FORGE_URL:?set FORGE_URL to the GitLab web address}"
PY=${PY:-python3}
# The Maintainer token goes only over https (plain http only to the loopback).
if ! [[ "$FORGE_URL" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?(/[^@]*)?$ \
        || "$FORGE_URL" =~ ^http://(127\.0\.0\.1|localhost)(:[0-9]+)?(/[^@]*)?$ ]]; then
  echo "FORGE_URL $FORGE_URL: use https (plain http only to 127.0.0.1 or localhost)"; exit 2
fi
W=$(mktemp -d); chmod 700 "$W"; trap 'rm -rf "$W"' EXIT
FACTORY_MERGER_TOKEN=$(sed -n 's/^merger: "\(.*\)"$/\1/p' "$SECRETS")
[ -n "$FACTORY_MERGER_TOKEN" ] || { echo "no merger key in $SECRETS"; exit 2; }
export FACTORY_MERGER_TOKEN
# Who the token is, from the forge (no token in the output).
WHO=$(printf 'PRIVATE-TOKEN: %s\n' "$FACTORY_MERGER_TOKEN" | curl -sf -H @- "$FORGE_URL/api/v4/user" \
      | sed -n 's/.*"username":"\([^"]*\)".*/\1/p')
echo "merger token: $WHO"
FAILED=""
for P in ${PROJECTS:-ee-probe/calc ee-probe/ka-boo}; do
  D="$W/${P//\//_}"
  B=$(printf 'merger:%s' "$FACTORY_MERGER_TOKEN" | base64 | tr -d '\n')
  GIT_TERMINAL_PROMPT=0 GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=http.extraHeader \
    GIT_CONFIG_VALUE_0="Authorization: Basic $B" GIT_CONFIG_KEY_1=http.followRedirects GIT_CONFIG_VALUE_1=false \
    git clone -q --depth 1 --branch main "$FORGE_URL/$P.git" "$D"
  URL=$(sed -n 's/^  url: *//p' "$D/factory.yml" | head -1)
  echo "== $P @ $(git -C "$D" rev-parse --short HEAD) (forge.url $URL)"
  rc=0
  (cd "$D" && $PY -I factory/factory-merger.py --once --forge gitlab --url "$URL" --project "$P" \
     --token-env FACTORY_MERGER_TOKEN) > "$W/out" || rc=$?
  cat "$W/out"
  echo "exit $rc"
  # Expected with nothing approved: exit 0, summary "merger: merged none", no actions.
  if [ "$rc" != 0 ] || ! tail -n 1 "$W/out" | grep -qx '{"summary": "merger: merged none", "actions": \[\]}'; then
    echo "FAIL: $P: the merger did not report nothing to merge"
    FAILED=1
  fi
done
[ -n "$FAILED" ] && exit 1
echo "PASS: the merger read factory.yml and found nothing to merge in every project"
