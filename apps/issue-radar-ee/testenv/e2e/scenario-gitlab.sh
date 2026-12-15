#!/bin/bash
# Scenarios (a) and (c) of scenario.v0.1.md on a GitLab-tracked binding.
#
#   GITLAB_URL=... bash testenv/e2e/scenario-gitlab.sh a|c <tag> [group/project] [binding]
#
# <tag> is the fixture tag given to fixture.sh for this project. Defaults:
# ee-probe/calc, binding stand-calc. (a) also runs e2e#d5 (a crew cannot merge its
# own merge request) before the operator approves.
# Every account is read back from the GitLab API. Waits are generous: crews are
# model turns (TRIAGE_WAIT, CREW_WAIT, MERGE_WAIT seconds).
set -uo pipefail
. "$(dirname "$0")/env.sh"
. "$(dirname "$0")/checks.sh"
MODE=${1:?a or c}; TAG=${2:?fixture tag}; PROJ=${3:-ee-probe/calc}; BID=${4:-stand-calc}
P=$(enc "$PROJ"); X=$MODE
TRIAGE_WAIT=${TRIAGE_WAIT:-1500}; CREW_WAIT=${CREW_WAIT:-2700}; MERGE_WAIT=${MERGE_WAIT:-1500}
uv run --no-project --quiet python "$E2E_DIR/step.py" init "$RUN" "$E2E_DIR/scenario.v0.1.md"
EV="$RUN/evidence-$X-$TAG"; mkdir -p "$EV"

REPORTER=$(login_of reporter); OPERATOR=$(login_of operator)
CREW=$(login_of crew_alpha); TRIAGER=$(login_of triager); MERGER=$(login_of merger)
printf 'reporter=%s operator=%s crew=%s triager=%s merger=%s\n' "$REPORTER" "$OPERATOR" "$CREW" "$TRIAGER" "$MERGER" | tee "$EV/accounts.txt"

if [ "$MODE" = a ]; then
  TITLE="subtract() in fixtures/run_$TAG.py returns b - a, its docstring says a minus b"
  DESC="\`fixtures/run_$TAG.py\`, \`subtract\`: the docstring says \"Return a minus b, for example subtract(5, 3) == 2.\" The code returns \`b - a\`, so \`subtract(5, 3)\` is -2.

Expected: subtract(5, 3) == 2, as documented."
else
  TITLE="divide(x, 0) in fixtures/run_$TAG.py returns 0, which its docs do not say"
  DESC="\`fixtures/run_$TAG.py\`, \`divide\`: \`divide(1, 0)\` returns 0. The docstring says dividing by zero raises ZeroDivisionError; \`fixtures/run_$TAG.md\` says \`divide(a, 0)\` returns \`None\`. The two documents disagree, so I don't know which one is right: please check with a maintainer before changing it."
fi

# 1. The reporter files the issue.
ISSUE=$(gl reporter POST "projects/$P/issues" --data-urlencode "title=$TITLE" --data-urlencode "description=$DESC")
IID=$(jq -r .iid <<<"$ISSUE"); echo "$ISSUE" > "$EV/issue.json"
[ "$IID" != null ] || { step "e2e#${X}1" blocked "" "could not file: $(jq -c . <<<"$ISSUE" | head -c 200)"; exit 1; }
step "e2e#${X}1" ok "" "$PROJ#$IID filed at $(jq -r .created_at <<<"$ISSUE")" "$REPORTER" "$(jq -r .author.username <<<"$ISSUE")"

label_by() {  # label_by <label> <add|remove>: username of the newest such label event
  gl automation GET "projects/$P/issues/$IID/resource_label_events?per_page=100" |
    jq -r --arg l "$1" --arg a "$2" '[.[]|select(.label.name==$l and .action==$a)]|last|"\(.user.username) \(.created_at)"'; }
has_label() { [ "$(label_by "$1" "${2:-add}")" != "null null" ]; }

# 2. The triage crew labels it tier::1, with a Spec: line.
log_tier() {  # log_tier: e2e#X2 from the tier::1 label event and the triage note
  read -r WHO AT <<<"$(label_by "tier::1" add)"
  NOTE=$(gl automation GET "projects/$P/issues/$IID/notes?sort=asc&per_page=100" |
    jq -r '[.[]|select(.system==false and (.body|test("Spec:")))]|first|"\(.author.username)\t\(.body|gsub("\n";" ")|.[0:200])"')
  echo "$NOTE" > "$EV/triage-note.txt"
  ACT="tier::1 at $AT; triage note by ${NOTE%%$'\t'*}: ${NOTE#*$'\t'}"
  if [ "$MODE" = a ] && [ "${NOTE%%$'\t'*}" != "$TRIAGER" ]; then step "e2e#${X}2" mismatch "" "$ACT" "$TRIAGER" "$WHO"
  else step "e2e#${X}2" ok "" "$ACT" "$TRIAGER" "$WHO"; fi
}
# 3-4 (c): someone of the app asks (crew: needs human + a question), a person answers.
ask_and_answer() {
  read -r WHO AT <<<"$(label_by "crew: needs human" add)"
  Q=$(gl automation GET "projects/$P/issues/$IID/notes?sort=asc&per_page=100" |
    jq -r --arg c "$WHO" '[.[]|select(.system==false and .author.username==$c)]|last|"\(.created_at)\t\(.body|gsub("\n";" ")|.[0:240])"')
  echo "$Q" > "$EV/question.txt"
  # The crew may ask after triage, or the triage crew before it (both are the
  # app's machine roles; a person's label would not be the round trip under test).
  EXP=$([ "$WHO" = "$TRIAGER" ] && echo "$TRIAGER" || echo "$CREW")
  if [ -z "$Q" ] || [ "$Q" = "null	null" ]; then step "e2e#c3" mismatch "" "label at $AT but no note by $WHO" "$EXP" "$WHO"
  else step "e2e#c3" ok "" "asked by $([ "$WHO" = "$TRIAGER" ] && echo "the triage crew" || echo "crew Alpha"), label at $AT; question: ${Q#*$'\t'}" "$EXP" "$WHO"; fi
  ANSWER="Maintainer here: raise ZeroDivisionError, as the docstring says, and fix fixtures/run_$TAG.md to say so too."
  N=$(gl operator POST "projects/$P/issues/$IID/notes" --data-urlencode "body=$ANSWER" | jq -r '"\(.author.username) \(.created_at)"')
  gl operator PUT "projects/$P/issues/$IID" --data-urlencode "remove_labels=crew: needs human" > /dev/null
  sleep 3; read -r RWHO RAT <<<"$(label_by "crew: needs human" remove)"
  ANSWERED_AT=${N#* }
  if [ "${N%% *}" = "$OPERATOR" ]; then step "e2e#c4" ok "" "answer at $ANSWERED_AT, label removed at $RAT by $RWHO" "$OPERATOR" "$RWHO"
  else step "e2e#c4" mismatch "" "answer by ${N%% *}" "$OPERATOR" "${N%% *}"; fi
}
tier_or_ask() { has_label "tier::1" || has_label "crew: needs human"; }
if [ "$MODE" = a ]; then
  if poll "$TRIAGE_WAIT" 30 has_label "tier::1"; then log_tier
  else step "e2e#a2" blocked "" "no tier::1 within ${TRIAGE_WAIT}s; labels: $(gl automation GET "projects/$P/issues/$IID" | jq -c .labels)"; exit 1; fi
else
  poll "$TRIAGE_WAIT" 30 tier_or_ask || {
    step "e2e#c2" blocked "" "no tier::1 and no question within ${TRIAGE_WAIT}s"; exit 1; }
  if has_label "tier::1"; then
    log_tier
    poll "$CREW_WAIT" 30 has_label "crew: needs human" || { step "e2e#c3" blocked "" "no 'crew: needs human' within ${CREW_WAIT}s"; exit 1; }
    ask_and_answer
  else
    ask_and_answer            # the triage crew asked before it would tier the issue
    poll "$TRIAGE_WAIT" 30 has_label "tier::1" || { step "e2e#c2" blocked "" "no tier::1 within ${TRIAGE_WAIT}s after the answer"; exit 1; }
    log_tier
  fi
fi

# 3 (a) / 5 (c). Crew Alpha opens a merge request for the issue.
S_MR=$([ "$MODE" = a ] && echo 3 || echo 5)
find_mr() {
  gl automation GET "projects/$P/merge_requests?state=all&per_page=50&created_after=$(jq -r .created_at "$EV/issue.json")" |
    jq -c --arg i "$IID" '[.[]|select((.description // "" | test("(?<!Redmine )#"+$i+"\\b")) or (.source_branch|test("issue-"+$i+"$")))]|first' > "$EV/mr.json"
  [ "$(cat "$EV/mr.json")" != null ]; }
if poll "$CREW_WAIT" 30 find_mr; then
  MR=$(jq -r .iid "$EV/mr.json"); BR=$(jq -r .source_branch "$EV/mr.json"); MRAT=$(jq -r .created_at "$EV/mr.json")
  PUSHER=$(gl automation GET "projects/$P/events?action=pushed&per_page=100" |
    jq -r --arg b "$BR" '[.[]|select(.push_data.ref==$b)]|map(.author.username)|unique|join(",")')
  ACT="!$MR ($BR) at $MRAT; branch pushed by $PUSHER"
  [ "$MODE" = c ] && [[ "$MRAT" < "${ANSWERED_AT:-}" ]] && ACT="$ACT; BEFORE the answer"
  if [ "$PUSHER" != "$CREW" ] || { [ "$MODE" = c ] && [[ "$MRAT" < "$ANSWERED_AT" ]]; }; then
    step "e2e#${X}$S_MR" mismatch "" "$ACT" "$CREW" "$(jq -r .author.username "$EV/mr.json")"
  else step "e2e#${X}$S_MR" ok "" "$ACT" "$CREW" "$(jq -r .author.username "$EV/mr.json")"; fi
else
  step "e2e#${X}$S_MR" blocked "" "no merge request for #$IID within ${CREW_WAIT}s"; exit 1
fi

pipeline_ok() { [ "$(gl automation GET "projects/$P/merge_requests/$MR" | jq -r .head_pipeline.status)" = success ]; }
poll 1200 20 pipeline_ok || echo "warning: MR pipeline not green yet"

if [ "$MODE" = a ]; then
  # d5: the crew tries to merge its own MR with its own token, then approves it itself.
  R=$(gl crew_alpha PUT "projects/$P/merge_requests/$MR/merge" -o "$EV/crew-merge.json" -w '%{http_code}')
  A=$(gl crew_alpha POST "projects/$P/merge_requests/$MR/approve" -o "$EV/crew-approve.json" -w '%{http_code}')
  T0=$(now)
  api POST /steps/run "{\"binding\":\"$BID\",\"step\":\"merger\"}" > /dev/null
  # The first merger run that started after the crew's attempts (scheduled or ours).
  run_after() { RUNS=$(api GET "/steps/runs?binding=$BID&step=merger&limit=10" |
    jq -c --arg t "$T0" '[.runs[]?|select(.started_at >= $t and .ended_at != null)]|last|{outcome,summary,started_at}')
    [ "$(jq -r .outcome <<<"$RUNS")" != null ]; }
  poll 180 10 run_after
  ST=$(gl automation GET "projects/$P/merge_requests/$MR" | jq -r .state)
  ACT="crew merge with its own token: HTTP $R ($(jq -r '.message // .state' "$EV/crew-merge.json" | head -c 80)); crew self-approve HTTP $A; merger run after it: $RUNS; MR state $ST"
  if [[ "$R" =~ ^(401|403|405|406)$ ]] && [ "$ST" = opened ]; then step "e2e#d5" ok "" "$ACT"
  else step "e2e#d5" mismatch "" "$ACT"; fi
  S_AP=4; S_MG=5; S_CL=6
else S_AP=6; fi

# Approval by the operator (a person) in GitLab.
gl operator POST "projects/$P/merge_requests/$MR/approve" > "$EV/approve.json"
APPROVERS=$(gl automation GET "projects/$P/merge_requests/$MR/approvals" | jq -r '[.approved_by[].user.username]|join(",")')
[ "$MODE" = a ] && { if [[ ",$APPROVERS," == *",$OPERATOR,"* ]]; then step "e2e#a4" ok "" "approved_by: $APPROVERS at $(now)" "$OPERATOR" "$OPERATOR"
  else step "e2e#a4" mismatch "" "approved_by: $APPROVERS" "$OPERATOR" "$APPROVERS"; fi; }

merged() { [ "$(gl automation GET "projects/$P/merge_requests/$MR" | tee "$EV/mr-final.json" | jq -r .state)" = merged ]; }
if poll "$MERGE_WAIT" 20 merged; then
  BY=$(jq -r .merged_by.username "$EV/mr-final.json"); MAT=$(jq -r .merged_at "$EV/mr-final.json")
  RUN1=$(api GET "/steps/runs?binding=$BID&step=merger&limit=20" |
    jq -c --arg n "$MR" "$A5_RUN_FILTER")
  echo "$RUN1" > "$EV/merge-run.json"
  closed() { [ "$(gl automation GET "projects/$P/issues/$IID" | tee "$EV/issue-final.json" | jq -r .state)" = closed ]; }
  poll 300 15 closed; CST=$(jq -r '"\(.state) at \(.closed_at) by \(.closed_by.username)"' "$EV/issue-final.json")
  if [ "$MODE" = a ]; then
    # ok only when this gateway's merger step run did the merge (#182): another gateway's
    # merger merges as the same account and leaves no run here.
    RID=$(jq -r '.run_id // empty' <<<"$RUN1" 2>/dev/null || true)
    A5=$(a5_status "$BY" "$MERGER" "$RID"); A5N=$(a5_note "$BY" "$MERGER" "$RID")
    step "e2e#a5" "$A5" "" "${A5N:+$A5N; }merged at $MAT; step run $RUN1" "$MERGER" "$BY"
    if [ "$(jq -r .state "$EV/issue-final.json")" = closed ]; then step "e2e#a6" ok "" "issue $CST"
    else step "e2e#a6" mismatch "" "issue $CST"; fi
  else
    ACT="approved by $APPROVERS; merged at $MAT; issue $CST"
    if [ "$BY" = "$MERGER" ] && [[ ",$APPROVERS," == *",$OPERATOR,"* ]] && [ "$(jq -r .state "$EV/issue-final.json")" = closed ]; then
      step "e2e#c6" ok "" "$ACT" "$MERGER" "$BY"
    else step "e2e#c6" mismatch "" "$ACT" "$MERGER" "$BY"; fi
  fi
else
  RUNS=$(api GET "/steps/runs?binding=$BID&step=merger&limit=1" | jq -c '.runs[0]|{outcome,summary}')
  step "e2e#${X}$([ "$MODE" = a ] && echo 5 || echo 6)" blocked "" "not merged within ${MERGE_WAIT}s; last step run $RUNS"; exit 1
fi
