#!/bin/bash
# Scenario (b) of scenario.v0.1.md: one Redmine issue across ee-probe/calc2 and
# ee-probe/calc3, one merge request per repository, closed after the last merge.
#
#   GITLAB_URL=... AWS_PROFILE=... IID=... WORKSHOP=... bash testenv/e2e/scenario-redmine.sh <tag>
#
# Before: fixture.sh with the same <tag> on calc2 and calc3; the SSM port-forward
# to the stand's Redmine on $REDMINE_URL (redmine-forward.sh). Redmine checks its
# list-field values, so the new crews' `crew:<id>` labels must exist there: after
# applying the config this script runs testenv/stand-redmine.sh with them
# (AWS_PROFILE, IID and WORKSHOP as that script needs), or, without those
# variables, prints the command and exits 2 (run it, then this script again).
#
# RESTART=1 is scenario b-restart (steps e2e#r1..r8): the same flow with a new tag,
# and the gateway is stopped and started between the two merges (r6). The merger
# keeps no state across that restart (T15b): it reads which repositories merged from
# the forge, so the issue closes after the second merge and not before.
set -uo pipefail
. "$(dirname "$0")/env.sh"
TAG=${1:?fixture tag}; P1=ee-probe/calc2; P2=ee-probe/calc3
CREW_WAIT=${CREW_WAIT:-2700}; MERGE_WAIT=${MERGE_WAIT:-1500}
# sid <n>: the step id of (b)'s step n; under RESTART=1 the second merge and the close
# move to r7 and r8, after the restart step r6.
sid() { if [ "${RESTART:-0}" = 1 ]; then echo "e2e#r$(( $1 >= 6 ? $1 + 1 : $1 ))"; else echo "e2e#b$1"; fi; }
uv run --no-project --quiet python "$E2E_DIR/step.py" init "$RUN" "$E2E_DIR/scenario.v0.1.md"
EV="$RUN/evidence-b-$TAG"; mkdir -p "$EV"
REPORTER=$(login_of reporter); OPERATOR=$(login_of operator); CREW=$(login_of crew_alpha); MERGER=$(login_of merger)
RM_MERGER=$(rmq redmine_merger GET /users/current.json | jq -r .user.login)
RM_REPORTER=$(rmq redmine_reporter GET /users/current.json | jq -r .user.login)
RM_OPERATOR=$(rmq redmine_operator GET /users/current.json | jq -r .user.login)

# 1. The config, applied twice, and verify of both bindings.
sed -e "s#{{url}}#$GITLAB_URL#g" -e "s#{{host}}#$E2E_HOST#g" -e "s#{{redmine_url}}#$REDMINE_URL#g" \
  "$E2E_DIR/multi-redmine-calc.yaml.in" > "$RUN/multi-redmine-calc.yaml"
bash "$E2E_DIR/install-gw.sh" config "$RUN/multi-redmine-calc.yaml" > "$EV/apply.txt" 2>&1
V1=$(api POST /bindings/stand-calc2/verify | jq -c '{ok,problems:[.problems[].code]}')
V2=$(api POST /bindings/stand-calc3/verify | jq -c '{ok,problems:[.problems[].code]}')
A=$(grep '^apply' "$EV/apply.txt"); S=$(grep '^second plan' "$EV/apply.txt")
if [[ "$A" == *"error=0"* && "$S" == *"create=0 update=0"* && "$V1" == *'"ok":true'* && "$V2" == *'"ok":true'* ]]; then
  step "$(sid 1)" ok "" "$A; $S; verify calc2 $V1, calc3 $V2"
else step "$(sid 1)" mismatch "" "$A; $S; verify calc2 $V1, calc3 $V2"; fi
crew_id() { api GET "/crews?owner=ee-probe&repo=$1&provider=gitlab&host=$E2E_HOST" | jq -r '[(.crews // .)[]|select(.name=="Alpha")][0].id'; }
C1=$(crew_id calc2); C2=$(crew_id calc3)
missing() {
  FIELDS=$(rmq redmine_automation GET /custom_fields.json)
  VALS=$(jq -r '[.custom_fields[]|select(.name=="Labels" or .name=="Repos").possible_values[].value]|join(",")' <<<"$FIELDS")
  local v out=""
  for v in "crew:$C1" "crew:$C2" "$P1" "$P2"; do [[ ",$VALS," == *",$v,"* ]] || out="$out $v"; done
  printf '%s' "$out"
}
M=$(missing)
if [ -n "$M" ]; then
  CMD="AWS_PROFILE=\$AWS_PROFILE IID=\$IID WORKSHOP=\$WORKSHOP FORGE_URL=$GITLAB_URL EXTRA_LABELS=crew:$C1,crew:$C2 bash testenv/stand-redmine.sh"
  if [ -n "${AWS_PROFILE:-}" ] && [ -n "${IID:-}" ] && [ -n "${WORKSHOP:-}" ]; then
    echo "Redmine lacks:$M; adding them with testenv/stand-redmine.sh"
    (cd "$E2E_DIR/../.." && FORGE_URL=$GITLAB_URL EXTRA_LABELS=crew:$C1,crew:$C2 bash testenv/stand-redmine.sh) > "$EV/stand-redmine.txt" 2>&1
    M=$(missing)
  fi
  [ -z "$M" ] || { echo "Redmine lacks:$M. Run: $CMD   then this script again"; exit 2; }
fi
FIELDS=$(rmq redmine_automation GET /custom_fields.json)   # missing() ran in a subshell
F_REPOS=$(jq -r '.custom_fields[]|select(.name=="Repos").id' <<<"$FIELDS")
F_LABELS=$(jq -r '.custom_fields[]|select(.name=="Labels").id' <<<"$FIELDS")

# 2. The reporter files the issue in Redmine.
SUBJ="percent() in fixtures/run_$TAG.py rounds to whole numbers in calc2 and calc3"
DESC="In both ee-probe/calc2 and ee-probe/calc3, fixtures/run_$TAG.py: the docstring of percent says \"rounded to one decimal place: percent(1, 3) == 33.3\", but the code returns round(part / whole * 100), so percent(1, 3) is 33. Please fix it in both repositories."
BODY=$(jq -n --arg s "$SUBJ" --arg d "$DESC" --argjson r "$F_REPOS" --arg p1 "$P1" --arg p2 "$P2" \
  '{issue:{project_id:"ee-multi", subject:$s, description:$d, custom_fields:[{id:$r, value:[$p1,$p2]}]}}')
ISSUE=$(rmq redmine_reporter POST /issues.json "$BODY"); RID=$(jq -r .issue.id <<<"$ISSUE"); echo "$ISSUE" > "$EV/issue.json"
[ "$RID" != null ] || { step "$(sid 2)" blocked "" "could not file: $(head -c 200 <<<"$ISSUE")"; exit 1; }
AUTHOR=$(rmq redmine_automation GET "/users/$(jq -r .issue.author.id <<<"$ISSUE").json" | jq -r .user.login)
step "$(sid 2)" ok "" "Redmine #$RID at $(jq -r .issue.created_on <<<"$ISSUE"), Repos $P1,$P2" "$RM_REPORTER" "$AUTHOR"

# 3. Triage: the triage crew of calc2 labels it tier::1 in Redmine through ee-tracker,
# as the triager's Redmine account. RM_TRIAGE=person: the operator does it instead.
RM_TRIAGER=$(rmq redmine_triager GET /users/current.json | jq -r .user.login)
tier_journal() { rmq redmine_automation GET "/issues/$RID.json?include=journals" |
  jq -r '[.issue.journals[]|select(any(.details[]?; .name==("'"$F_LABELS"'") and ((.new_value // "")|test("tier::"))))]|first|"\(.user.id) \(.created_on)"'; }
has_tier() { [ "$(tier_journal)" != "null null" ]; }
if [ "${RM_TRIAGE:-crew}" = person ]; then
  rmq redmine_operator PUT "/issues/$RID.json" "{\"issue\":{\"custom_fields\":[{\"id\":$F_LABELS,\"value\":[\"tier::1\"]}]}}" > /dev/null
  WHO_EXP=$RM_OPERATOR
else WHO_EXP=$RM_TRIAGER; fi
if poll "${TRIAGE_WAIT:-1500}" 30 has_tier; then
  J=$(tier_journal); JWHO=$(rmq redmine_automation GET "/users/${J%% *}.json" | jq -r .user.login)
  LBL=$(rmq redmine_automation GET "/issues/$RID.json" | jq -r --argjson f "$F_LABELS" '[.issue.custom_fields[]|select(.id==$f).value[]]|join(",")')
  step "$(sid 3)" ok "" "Labels $LBL, the tier set at ${J#* }" "$WHO_EXP" "$JWHO"
else step "$(sid 3)" blocked "" "no tier label within ${TRIAGE_WAIT:-1500}s"; exit 1; fi

# 4. Crew Alpha opens one merge request in each repository, each naming Redmine #RID.
find_mr() { gl automation GET "projects/$(enc "$1")/merge_requests?state=all&per_page=30&created_after=$(jq -r .issue.created_on "$EV/issue.json")" |
  jq -c --arg r "$RID" '[.[]|select(((.description // "")+"\n"+(.title))|test("Redmine #"+$r+"\\b"))]|first'; }
both() { M1=$(find_mr $P1); M2=$(find_mr $P2); [ "$M1" != null ] && [ "$M2" != null ]; }
if poll "$CREW_WAIT" 30 both; then
  echo "$M1" > "$EV/mr-calc.json"; echo "$M2" > "$EV/mr-calc2.json"
  I1=$(jq -r .iid <<<"$M1"); I2=$(jq -r .iid <<<"$M2")
  AU="$(jq -r .author.username <<<"$M1"),$(jq -r .author.username <<<"$M2")"
  step "$(sid 4)" ok "" "$P1!$I1 at $(jq -r .created_at <<<"$M1"), $P2!$I2 at $(jq -r .created_at <<<"$M2")" "$CREW,$CREW" "$AU"
else step "$(sid 4)" blocked "" "MRs after ${CREW_WAIT}s: calc2 ${M1:-none} calc3 ${M2:-none}" ; exit 1; fi

green() { [ "$(gl automation GET "projects/$(enc "$1")/merge_requests/$2" | jq -r .head_pipeline.status)" = success ]; }
merge_one() {  # merge_one <step> <project> <iid>: operator approves, wait for the built-in merger
  local sid=$1 p=$2 i=$3 pe; pe=$(enc "$p")
  poll 1200 20 green "$p" "$i" || echo "warning: $p!$i pipeline not green"
  gl operator POST "projects/$pe/merge_requests/$i/approve" > "$EV/approve-$i.json"
  mdone() { [ "$(gl automation GET "projects/$pe/merge_requests/$i" | tee "$EV/final-$(basename "$p")-$i.json" | jq -r .state)" = merged ]; }
  if poll "$MERGE_WAIT" 20 mdone; then
    MAT=$(jq -r .merged_at "$EV/final-$(basename "$p")-$i.json"); BY=$(jq -r .merged_by.username "$EV/final-$(basename "$p")-$i.json"); return 0
  fi
  step "$sid" blocked "" "$p!$i not merged within ${MERGE_WAIT}s"; return 1
}
rm_status() { rmq redmine_automation GET "/issues/$RID.json?include=journals" | tee "$EV/redmine-$1.json" | jq -r '.issue.status.name'; }

# 5. calc2 first: merged, the merger's note ("Still open in", written only after its
# project and repository check passed) by the merger's Redmine account; issue open.
merge_one "$(sid 5)" "$P1" "$I1" || exit 1
noted() { rm_status after-first > /dev/null
  [ "$(jq -r '[.issue.journals[]|select((.notes // "")|startswith("Merged "))]|length' "$EV/redmine-after-first.json")" -ge 1 ]; }
poll 180 15 noted
ST=$(jq -r .issue.status.name "$EV/redmine-after-first.json")
NJ=$(jq -r '[.issue.journals[]|select((.notes // "")|startswith("Merged "))]|first|"\(.user.id)\t\(.notes)"' "$EV/redmine-after-first.json")
NWHO=$(rmq redmine_automation GET "/users/${NJ%%$'\t'*}.json" | jq -r '.user.login // "none"')
ACT="$P1!$I1 merged at $MAT by $BY; Redmine #$RID $ST; merger note by $NWHO: ${NJ#*$'\t'}"
if [ "$ST" != Closed ] && [ "$BY" = "$MERGER" ] && [[ "$NJ" == *"Still open in"* ]]; then
  step "$(sid 5)" ok "" "$ACT" "$MERGER,$RM_MERGER" "$BY,$NWHO"
else step "$(sid 5)" mismatch "" "$ACT" "$MERGER,$RM_MERGER" "$BY,$NWHO"; fi

# b-restart: stop and start the gateway between the merges. Nothing the merger kept
# in memory survives; the issue must still be open afterwards.
if [ "${RESTART:-0}" = 1 ]; then
  bash "$E2E_DIR/install-gw.sh" stop; sleep 5
  if curl -s -m 3 "http://127.0.0.1:$E2E_PORT/api/health" | grep -q '"ok": true'; then
    step "e2e#r6" blocked "" "the gateway still answers after stop"; exit 1; fi
  bash "$E2E_DIR/install-gw.sh" start > "$EV/restart.txt" 2>&1 || { step "e2e#r6" blocked "" "start failed: $(tail -c 200 "$EV/restart.txt")"; exit 1; }
  # The second merge is calc3's: its binding's lease must be this gateway's again.
  lease3() { LEASE=$(api GET /lease | jq -r '[.bindings[]?|select(.binding=="stand-calc3")|"\(.state) me=\(.holder_is_me)"]|first // "none"'); [[ "$LEASE" == *"me=true"* ]]; }
  poll 180 10 lease3
  ST=$(rm_status after-restart)
  if [[ "$LEASE" == *"me=true"* ]] && [ -n "$ST" ] && [ "$ST" != null ] && [ "$ST" != Closed ]; then
    step "e2e#r6" ok "" "gateway stopped and started ($(grep -o 'listening.*' "$EV/restart.txt")); stand-calc3 lease $LEASE; Redmine #$RID $ST"
  else step "e2e#r6" mismatch "" "after the restart: stand-calc3 lease $LEASE; Redmine #$RID '${ST}'"; exit 1; fi
fi

# 6. calc3: merged; 7. then the issue closes.
merge_one "$(sid 6)" "$P2" "$I2" || exit 1; M2AT=$MAT
step "$(sid 6)" ok "" "$P2!$I2 merged at $MAT" "$MERGER" "$BY"
closed() { [ "$(rm_status final)" = Closed ]; }
if poll 300 15 closed; then
  J=$(jq -r '[.issue.journals[]|select(.details[]?.name=="status_id")]|last|"\(.user.id) \(.created_on)"' "$EV/redmine-final.json")
  WHO=$(rmq redmine_automation GET "/users/${J%% *}.json" | jq -r .user.login); CAT=${J#* }
  if [[ "$CAT" > "$M2AT" || "$CAT" == "$M2AT" ]]; then step "$(sid 7)" ok "" "Redmine #$RID closed at $CAT (last merge $M2AT)" "$RM_MERGER" "$WHO"
  else step "$(sid 7)" mismatch "" "closed at $CAT, BEFORE the last merge $M2AT" "$RM_MERGER" "$WHO"; fi
else step "$(sid 7)" blocked "" "Redmine #$RID still $(rm_status final) 300s after the last merge"; fi
