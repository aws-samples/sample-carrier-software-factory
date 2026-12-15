#!/bin/bash
# Scenario (d) of scenario.v0.1.md: e2e#d1-d4 (d5 runs inside scenario (a)).
#
#   GITLAB_URL=... bash testenv/e2e/scenario-security.sh [group/project] [binding]
#
# Run it after (a) and (c), when no merge request of the binding waits for the
# merger. d1 makes one project access token with Maintainer as the group Owner
# (a team lead's mistake to catch) and revokes it at the end. The configs it
# applies add paused crews Beta and Gamma to the binding; they stay paused.
set -uo pipefail
. "$(dirname "$0")/env.sh"
PROJ=${1:-ee-probe/calc}; BID=${2:-stand-calc}; P=$(enc "$PROJ")
EV="$RUN/evidence-d"; mkdir -p "$EV"; chmod 700 "$EV"
OWNER_FILE=${OWNER_TOKEN_FILE:-$STAND.seed-owner-token}
ow() { local m=$1 p=$2; shift 2
  curl -sS -m 60 -X "$m" -H @<(printf 'PRIVATE-TOKEN: %s\n' "$(cat "$OWNER_FILE")") "$GITLAB_URL/api/v4/$p" "$@"; }
EEC=$(ls "$H"/ee/issue-radar-ee-*/app/issue-radar-ee/bin/ee-config | head -1)
BASE="$CFG/$BID.yaml"
[ -f "$BASE" ] || { echo "no $BASE: apply the binding's config first (install-gw.sh config)"; exit 2; }
uv run --no-project --quiet python "$E2E_DIR/step.py" init "$RUN" "$E2E_DIR/scenario.v0.1.md"

# with_crew <out> <crew name> <credential ref> [<cred ref> <secrets key>]: the base
# config plus one crew (and one credential), in the same folder as secrets.yaml.
with_crew() {
  uv run --no-project --quiet --with 'pyyaml>=6,<7' python - "$BASE" "$@" <<'EOF'
import sys, yaml
base, out, name, ref = sys.argv[1:5]
c = yaml.safe_load(open(base))
if len(sys.argv) > 6:
    c["credentials"][sys.argv[5]] = {"kind": "file", "path": "secrets.yaml", "key": sys.argv[6]}
b = c["bindings"][0]
b["crews"] = [x for x in b["crews"] if x["name"] != name] + [{
    "name": name, "credential": ref, "scope": "tier::1", "model": "auto",
    "author": {"name": f"EE Crew {name}", "email": f"crew-{name.lower()}@ee-probe.invalid"}}]
yaml.safe_dump(c, open(out, "w"), sort_keys=False)
EOF
}
crew_state() {  # crew_state <name>: "paused" or "running" from the binding's crew list
  api GET "/crews?owner=${PROJ%%/*}&repo=${PROJ#*/}&provider=gitlab&host=$E2E_HOST" > "$EV/crews.json"
  jq -r --arg n "$1" '[(.crews // .)[]|select(.name==$n)]|first|if .==null then "missing" elif (.paused==true or .enabled==false) then "paused" else "running" end' "$EV/crews.json"
}

# d1: a crew token with Maintainer.
EXP=$(date -u -v+2d +%Y-%m-%d 2>/dev/null || date -u -d '+2 days' +%Y-%m-%d)
NEW=$(ow POST "projects/$P/access_tokens" -H 'Content-Type: application/json' \
  -d "{\"name\":\"e2e-d1-crew-maintainer\",\"scopes\":[\"api\"],\"access_level\":40,\"expires_at\":\"$EXP\"}")
TID=$(jq -r .id <<<"$NEW")
if [ "$TID" = null ]; then step "e2e#d1" blocked "" "could not create the Maintainer token: $(jq -c .message <<<"$NEW")"
else
  (umask 077; printf 'e2e_d1_maintainer: "%s"\n' "$(jq -r .token <<<"$NEW")" >> "$CFG/secrets.yaml"); unset NEW
  with_crew "$CFG/e2e-d1.yaml" Beta e2e-d1-maint e2e-d1-maint e2e_d1_maintainer
  gw bash "$EEC" apply "$CFG/e2e-d1.yaml" > "$EV/d1-apply.txt" 2>&1
  api POST "/bindings/$BID/verify" > "$EV/d1-verify.json"
  CODES=$(jq -r '[.problems[]|"\(.code)(\(.role))"]|join(",")' "$EV/d1-verify.json")
  ST=$(crew_state Beta); LINE=$(grep -E 'role_too_privileged|crew .*/Beta' "$EV/d1-apply.txt" | tr -s ' ' | tr '\n' ';' | head -c 300)
  if [[ "$CODES" == *role_too_privileged* ]] && grep -q role_too_privileged "$EV/d1-apply.txt" && [ "$ST" = paused ]; then
    step "e2e#d1" ok "" "verify: $CODES; apply: $LINE; crew Beta $ST"
  else step "e2e#d1" mismatch "" "verify: $CODES; apply: $LINE; crew Beta $ST"; fi
fi

# d2: one login for two roles (crew Gamma on the triager's token).
with_crew "$CFG/e2e-d2.yaml" Gamma stand-triager
gw bash "$EEC" apply "$CFG/e2e-d2.yaml" > "$EV/d2-apply.txt" 2>&1
api POST "/bindings/$BID/verify" > "$EV/d2-verify.json"
CODES=$(jq -r '[.problems[]|"\(.code)(\(.role))"]|join(",")' "$EV/d2-verify.json")
ST=$(crew_state Gamma); LINE=$(grep -E 'role_login_shared' "$EV/d2-apply.txt" | tr -s ' ' | tr '\n' ';' | head -c 300)
if [[ "$CODES" == *role_login_shared* ]] && [ -n "$LINE" ] && [ "$ST" = paused ]; then
  step "e2e#d2" ok "" "verify: $CODES; apply: $LINE; crew Gamma $ST"
else step "e2e#d2" mismatch "" "verify: $CODES; apply: $LINE; crew Gamma $ST"; fi

# d4: a step whose checkout head is not the default branch.
SHA=$(gl automation GET "projects/$P/repository/branches/main" | jq -r .commit.id)
api POST /steps/run "{\"binding\":\"$BID\",\"step\":\"merger\"}" > /dev/null; sleep 20   # a checkout at today's head
SDIR="$H/.issue-radar-ee/steps/$BID/merger"; WT="$SDIR/runs/${SHA:0:12}"
if [ -d "$WT" ]; then
  /usr/bin/git -C "$WT" -c user.name=e2e -c user.email=e2e@invalid commit -q --allow-empty -m "e2e d4: local commit"
  BEFORE=$(gl automation GET "projects/$P/merge_requests?state=merged&per_page=1" | jq -r '.[0].iid')
  api POST /steps/run "{\"binding\":\"$BID\",\"step\":\"merger\"}" > "$EV/d4-run.json"; sleep 20
  R=$(api GET "/steps/runs?binding=$BID&step=merger&limit=1" | tee "$EV/d4-runs.json" | jq -c '.runs[0]|{outcome,error,summary,trigger,started_at}')
  AFTER=$(gl automation GET "projects/$P/merge_requests?state=merged&per_page=1" | jq -r '.[0].iid')
  /usr/bin/git -C "$SDIR/repo" worktree remove --force "$WT"   # what the refusal tells the operator to do
  api POST /steps/run "{\"binding\":\"$BID\",\"step\":\"merger\"}" > /dev/null; sleep 20
  R2=$(api GET "/steps/runs?binding=$BID&step=merger&limit=1" | jq -c '.runs[0]|{outcome,summary}')
  if [[ "$R" == *refused* && "$R" == *head_mismatch* && "$BEFORE" = "$AFTER" ]]; then
    step "e2e#d4" ok "" "after a local commit in $WT: $R; last merged MR unchanged (!$AFTER); after removing the checkout: $R2"
  else step "e2e#d4" mismatch "" "run: $R; merged before !$BEFORE after !$AFTER"; fi
else step "e2e#d4" blocked "" "no step checkout at $WT"; fi

# d3: no secret value in API answers or logs.
B="$EV/api"; mkdir -p "$B"
for r in /setup/check /credentials /forges /bindings /shims /steps "/steps/runs?binding=$BID&step=merger&limit=50" /gateway \
         /config/export "/acting-as?owner=${PROJ%%/*}&repo=${PROJ#*/}&provider=gitlab&host=$E2E_HOST"; do
  api GET "$r" > "$B/$(printf '%s' "$r" | tr -c 'a-zA-Z0-9' '_').json"
done
api POST "/bindings/$BID/verify" > "$B/verify.json"
for c in $(jq -r '.credentials // . | if type=="array" then .[].ref // .[].id else keys[] end' "$B/_credentials.json" 2>/dev/null); do
  api POST "/credentials/$c/verify" '{"forge":"stand"}' > "$B/cred-verify-$c.json"
done
cp "$RUN/gateway.out" "$B/../gateway.out.copy" 2>/dev/null
C="$H/.kiro/crew"
uv run --no-project --quiet python "$E2E_DIR/leakscan.py" "$CFG/secrets.yaml" --also "$KIRO_API_KEY_FILE" -- \
  "$B" "$RUN"/*.txt "$RUN"/*.log "$RUN/gateway.out" "$C/gateway.log" "$C/gateway.log.prev" "$C/logs" "$C/audit.log" \
  "$C/security_events.jsonl" "$C/crew-log" "$C/apps/issue-radar-ee/data" > "$EV/d3-scan.txt"; RC=$?
# Crew transcripts are not logs, but a token there would reach the model: scanned and reported apart.
uv run --no-project --quiet python "$E2E_DIR/leakscan.py" "$CFG/secrets.yaml" --also "$KIRO_API_KEY_FILE" -- "$C/sessions" > "$EV/d3-scan-sessions.txt"
if [ $RC -eq 0 ]; then step "e2e#d3" ok "" "$(tail -1 "$EV/d3-scan.txt"); crew transcripts: $(tail -1 "$EV/d3-scan-sessions.txt")"
else step "e2e#d3" mismatch "" "$(grep -c HIT "$EV/d3-scan.txt") hit(s), see $EV/d3-scan.txt"; fi

# Clean up: retire Beta and Gamma (the dashboard's Retire), then take their
# mappings out of the binding and drop d1's credential BEFORE its token is revoked.
# Order matters: the built-in merger reads the login of every account the role
# store maps and merges nothing while one cannot be read (fail closed), and
# reconcile never deletes, so a retired crew left mapped to a revoked token stops
# every merge on the binding (T15 finding).
GONE=()
for n in Beta Gamma; do
  id=$(api GET "/crews?owner=${PROJ%%/*}&repo=${PROJ#*/}&provider=gitlab&host=$E2E_HOST" | jq -r --arg n "$n" '[.crews[]|select(.name==$n)][0].id // empty')
  [ -n "$id" ] || continue
  GONE+=("$id")
  api DELETE /crew "{\"owner\":\"${PROJ%%/*}\",\"repo\":\"${PROJ#*/}\",\"provider\":\"gitlab\",\"host\":\"$E2E_HOST\",\"id\":\"$id\"}" > /dev/null
done
if [ ${#GONE[@]} -gt 0 ]; then
  DROP=$(printf '%s\n' "${GONE[@]}" | jq -R . | jq -sc .)
  BODY=$(api GET /bindings | jq -c --arg b "$BID" --argjson d "$DROP" '.bindings[]|select(.id==$b)|{forge,project,roles,
    crews:(.crews|with_entries(select(.key as $k|$d|index($k)|not))), authors:(.authors|with_entries(select(.key as $k|$d|index($k)|not)))}')
  api PUT "/bindings/$BID" "$BODY" > /dev/null
fi
api DELETE /credentials/e2e-d1-maint > /dev/null
# d2 also paused the crew Gamma shared its login with (the triage crew): verify
# pauses both crews of a shared pair. Applying the binding's own config again, now
# with a clean verify, resumes what ee-config paused.
bash "$E2E_DIR/install-gw.sh" config "$STAND/$BID.yaml" > "$EV/reapply.txt" 2>&1
echo "after cleanup: verify $(api POST "/bindings/$BID/verify" | jq -c '{ok,problems:[.problems[].code]}')"
PAUSED=$(api GET "/crews?owner=${PROJ%%/*}&repo=${PROJ#*/}&provider=gitlab&host=$E2E_HOST" | jq -r '[.crews[]|select(.enabled==false)|.name]|join(",")')
[ -z "$PAUSED" ] || { echo "crews still paused after the clean-up: $PAUSED" >&2; exit 1; }
if [ "${TID:-null}" != null ]; then
  ow DELETE "projects/$P/access_tokens/$TID" -o /dev/null -w 'revoked d1 token: HTTP %{http_code}\n'
  grep -v '^e2e_d1_maintainer:' "$CFG/secrets.yaml" > "$CFG/secrets.yaml.new" && mv "$CFG/secrets.yaml.new" "$CFG/secrets.yaml"; chmod 600 "$CFG/secrets.yaml"
fi
