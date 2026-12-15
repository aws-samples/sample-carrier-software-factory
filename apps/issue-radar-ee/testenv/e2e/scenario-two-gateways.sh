#!/bin/bash
# Scenario (e) of scenario.v0.1.md: two test gateways from one export on
# ee-probe/calc, both running (T22). Gateway A is the e2e machine ($E2E_ROOT);
# gateway B is a second test machine ($E2E_ROOT_B, default $E2E_ROOT-b) installed
# the same way, on port $E2E_PORT_B (default E2E_PORT + 1), then A's bundle applied
# with merging and triage off on every repository (#568). Both gateways' crews are live
# and share the issues through their claims.
#
#   GITLAB_URL=... ZIP=... bash testenv/e2e/scenario-two-gateways.sh <tag> <tag2> <tag3>
#
# <tag>..<tag3>: three fixture tags given to fixture.sh on ee-probe/calc for this
# scenario: one issue per tag (subtract, percent, subtract), each in its own file,
# so the three merge requests do not touch one file. FROM=2 or 3 starts at that step
# (with RESUME=1 after an interruption; ISSUES="<iid> <iid> <iid>" reuses the issues).
# Before: A has stand-calc.yaml applied (GitLab issues on calc), and no merge
# request of calc waits for the merger.
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/env.sh"
TAGS=("${1:?fixture tag}" "${2:?second fixture tag}" "${3:?third fixture tag}"); P=ee-probe%2Fcalc; BID=stand-calc
A_ROOT=$E2E_ROOT A_PORT=$E2E_PORT
B_ROOT=${E2E_ROOT_B:-$E2E_ROOT-b} B_PORT=${E2E_PORT_B:-$((E2E_PORT + 1))}
CREW_WAIT=${CREW_WAIT:-3600}; MERGE_WAIT=${MERGE_WAIT:-1500}
uv run --no-project --quiet python "$E2E_DIR/step.py" init "$RUN" "$E2E_DIR/scenario.v0.1.md"
EV="$RUN/evidence-e-${TAGS[0]}"; mkdir -p "$EV"; chmod 700 "$EV"
CREW=$(login_of crew_alpha); MERGER=$(login_of merger); TRIAGER=$(login_of triager)

# on <A|B> <cmd...>: run with that gateway's settings (its HOME, port, run dir).
on() { local w=$1; shift
  if [ "$w" = A ]; then E2E_ROOT=$A_ROOT E2E_PORT=$A_PORT bash -c '. "$0/env.sh"; "$@"' "$HERE" "$@"
  else E2E_ROOT=$B_ROOT E2E_PORT=$B_PORT bash -c '. "$0/env.sh"; "$@"' "$HERE" "$@"; fi; }
EEC_A=$(ls "$A_ROOT"/home/ee/issue-radar-ee-*/app/issue-radar-ee/bin/ee-config 2>/dev/null | head -1)
EEC_B() { ls "$B_ROOT"/home/ee/issue-radar-ee-*/app/issue-radar-ee/bin/ee-config | head -1; }
switches() { on "$1" api GET /gateway | jq -r '"merges=\(.merges)"'; }  # #568: per repository
crew_id() { on "$1" api GET "/crews?owner=ee-probe&repo=calc&provider=gitlab&host=$E2E_HOST" | jq -r --arg n "$2" '[.crews[]|select(.name==$n)][0].id'; }
crew_live() { on "$1" api GET "/crews?owner=ee-probe&repo=calc&provider=gitlab&host=$E2E_HOST" |
  jq -r '[.crews[]|"\(.name):\(if .enabled == false then "paused" else "live" end)"]|join(",")'; }
crew_items() {  # crew_items <A|B>: issue numbers Alpha's ledger on that gateway holds, and the wakes
  local id root; id=$(crew_id "$1" Alpha)
  on "$1" api GET "/crew?owner=ee-probe&repo=calc&provider=gitlab&host=$E2E_HOST&id=$id" | jq -r '[.items[]?.number]|map(tostring)|join(",")'
  root=$([ "$1" = A ] && echo "$A_ROOT" || echo "$B_ROOT")
  grep -ho '\[crew wake: #[0-9]*' "$root"/home/.kiro/crew/sessions/dashboard_crew-"$id".jsonl 2>/dev/null |
    grep -o '[0-9]*$' | sort -un | paste -sd, - | sed 's/^/,/'; }
triage_turns() {  # triage_turns <A|B>: how many wakes the triage crew on that gateway got
  local id root; id=$(crew_id "$1" Triage); root=$([ "$1" = A ] && echo "$A_ROOT" || echo "$B_ROOT")
  grep -c '\[crew wake: #' "$root"/home/.kiro/crew/sessions/dashboard_crew-"$id".jsonl 2>/dev/null || echo 0; }

FROM=${FROM:-1}
# 1. B: the same install (it merges no repository); then A's bundle, with merging and triage
#    off on every repository of it (#568: the repository's own switches decide).
if [ "${RESUME:-0}" != 1 ] && [ "$FROM" -le 1 ]; then
E2E_ROOT=$B_ROOT E2E_PORT=$B_PORT bash "$HERE/install-gw.sh" > "$EV/install-b.txt" 2>&1 || { tail -5 "$EV/install-b.txt"; exit 1; }
[ "$(switches B)" = "merges=0" ] || { echo "B merges a repository before any binding: $(switches B)"; exit 1; }
BUNDLE_DIR="$B_ROOT/home/bundle"; mkdir -p "$BUNDLE_DIR"; chmod 700 "$BUNDLE_DIR"
on A gw bash "$EEC_A" export --with-secrets -o "$A_ROOT/home/ee-bundle.yaml" > "$EV/export.txt" 2>&1
mv "$A_ROOT/home/ee-bundle.yaml" "$BUNDLE_DIR/ee-bundle.yaml"   # "copy it over an encrypted channel" (INSTALL.md)
# The merger step names A's python3 with PyYAML by path (install-gw.sh): B uses its own.
sed -i.bak "s#$A_ROOT/home/py/bin/python3#$B_ROOT/home/py/bin/python3#g" "$BUNDLE_DIR/ee-bundle.yaml" && rm -f "$BUNDLE_DIR/ee-bundle.yaml.bak"
# B keeps A's crews but neither merges nor triages: each binding arrives with both off.
awk '/^  (merger_off|triager_off): / {next} {print} /^- id: /{print "  merger_off: true"; print "  triager_off: true"}' "$BUNDLE_DIR/ee-bundle.yaml" \
  > "$BUNDLE_DIR/ee-bundle.off" && chmod 600 "$BUNDLE_DIR/ee-bundle.off" && mv "$BUNDLE_DIR/ee-bundle.off" "$BUNDLE_DIR/ee-bundle.yaml"
on B gw bash "$(EEC_B)" apply "$BUNDLE_DIR/ee-bundle.yaml" > "$EV/apply-b.txt" 2>&1
RC=0; on B gw bash "$(EEC_B)" plan "$BUNDLE_DIR/ee-bundle.yaml" --check > "$EV/plan-b.txt" 2>&1 || RC=$?
rm -f "$BUNDLE_DIR/ee-bundle.yaml"
sleep 30
SA=$(switches A); SB=$(switches B); LA=$(crew_live A); LB=$(crew_live B)
ACT="B applied A's bundle ($(grep '^counts' "$EV/apply-b.txt")), plan --check exit $RC; A: $SA [$LA]; B: $SB [$LB]"
if [ "$SA" = "merges=1" ] && [ "$SB" = "merges=0" ] && [ "$RC" = 0 ] &&
   [[ "$LA" == *Alpha:live* && "$LB" == *Alpha:live* ]]; then step "e2e#e1" ok "" "$ACT"
else step "e2e#e1" mismatch "" "$ACT"; fi
fi

file_issue() {  # file_issue <title> <description> -> iid
  gl reporter POST "projects/$P/issues" --data-urlencode "title=$1" --data-urlencode "description=$2" | jq -r .iid; }
mr_for() {  # mr_for <iid> -> JSON array of MRs for that issue
  # Created after the issue, closing it (`Fixes #<n>`, `Closes #<n>`) or named for it by
  # branch. Three issues are open at once, so an MR that only mentions another one in
  # passing ("tracked in sibling issues (#36, #38)") does not count for it.
  gl automation GET "projects/$P/merge_requests?state=all&per_page=100&created_after=$(gl automation GET "projects/$P/issues/$1" | jq -r .created_at)" |
    jq -c --arg i "$1" '[.[]|select((.description // "" | test("(?i)\\b(fix(es|ed)?|close[sd]?|resolve[sd]?) #"+$i+"\\b")) or (.source_branch|test("issue-"+$i+"($|-)")))]'; }
has_mr() { [ "$(mr_for "$1" | jq length)" -ge 1 ]; }
all_have_mrs() { local i; for i in "$@"; do has_mr "$i" || return 1; done; }
mr_is() { [ "$(gl automation GET "projects/$P/merge_requests/$1" | jq -r "$2")" = "$3" ]; }
tier_events() {  # tier_events <iid>: who set a tier label, one line per event
  gl automation GET "projects/$P/issues/$1/resource_label_events?per_page=100" |
    jq -r '[.[]|select(.action=="add" and (.label.name|startswith("tier::")))|"\(.label.name) by \(.user.username)"]|join("; ")'; }
claim_notes() {  # claim_notes <iid>: "<crew id>:<phase>" of the claim comments, oldest first
  gl automation GET "projects/$P/issues/$1/notes?sort=asc&order_by=created_at&per_page=100" |
    jq -r '[.[]|.body|capture("<!-- kirocrew-crew v=1 id=(?<id>[^ ]+) phase=(?<ph>[^ ]+)")?|"\(.id):\(.ph)"]|join(",")'; }
holder() {  # holder <iid>: A or B for each claim that did not yield (the claim protocol's winner)
  local c out=""
  for c in $(claim_notes "$1" | tr , ' '); do
    case "$c" in *:yielded|*:preempted) continue ;; esac
    [ "${c%%:*}" = "$AID" ] && out="${out}A"; [ "${c%%:*}" = "$BID_ALPHA" ] && out="${out}B"
  done; echo "$out"; }

# 2. Three fresh issues at once. Each must reach exactly one MR, by exactly one crew.
if [ "$FROM" -le 2 ]; then
read -r -a ISS <<< "${ISSUES:-}"
if [ ${#ISS[@]} -ne 3 ]; then
  ISS=()
  ISS+=("$(file_issue "subtract() in fixtures/run_${TAGS[0]}.py returns b - a, its docstring says a minus b" \
    "\`fixtures/run_${TAGS[0]}.py\`, \`subtract\`: the docstring says \"Return a minus b, for example subtract(5, 3) == 2.\" The code returns \`b - a\`.")")
  ISS+=("$(file_issue "percent() in fixtures/run_${TAGS[1]}.py rounds to whole numbers, its docstring says one decimal" \
    "\`fixtures/run_${TAGS[1]}.py\`, \`percent\`: the docstring says \"rounded to one decimal place: percent(1, 3) == 33.3\", the code returns round(part / whole * 100).")")
  ISS+=("$(file_issue "subtract() in fixtures/run_${TAGS[2]}.py returns b - a, its docstring says a minus b" \
    "\`fixtures/run_${TAGS[2]}.py\`, \`subtract\`: the docstring says \"Return a minus b, for example subtract(5, 3) == 2.\" The code returns \`b - a\`.")")
fi
echo "issues: ${ISS[*]}" | tee "$EV/issues.txt"
AID=$(crew_id A Alpha); BID_ALPHA=$(crew_id B Alpha)
if poll "$CREW_WAIT" 30 all_have_mrs "${ISS[@]}"; then
  sleep 120  # a second crew that raced the claim would have opened its MR by now
  IA=$(crew_items A); IB=$(crew_items B); OK=1; ACT=""
  for i in "${ISS[@]}"; do
    N=$(mr_for "$i" | jq length); T=$(tier_events "$i"); C=$(claim_notes "$i"); BY=$(holder "$i")
    WOKE=$( [[ ",$IA," == *",$i,"* ]] && echo A)$( [[ ",$IB," == *",$i,"* ]] && echo B)
    ACT="$ACT#$i: $N MR(s), tier [$T], claims [$C], worked by [${BY:-none}], woken on [${WOKE:-none}]; "
    # Both crews may be woken and both may claim; the protocol leaves one live claim.
    [ "$N" = 1 ] && [[ "$T" == "tier::1 by $TRIAGER" ]] && { [ "$BY" = A ] || [ "$BY" = B ]; } || OK=0
  done
  ACT="${ACT}Alpha A=$AID [$IA] B=$BID_ALPHA [$IB]; triage wakes A=$(triage_turns A) B=$(triage_turns B)"
  if [ "$OK" = 1 ] && [ "$(triage_turns B)" = 0 ]; then step "e2e#e2" ok "" "$ACT" "$CREW" "$(for i in "${ISS[@]}"; do mr_for "$i" | jq -r '.[0].author.username'; done | sort -u | paste -sd, -)"
  else step "e2e#e2" mismatch "" "$ACT"; fi
else step "e2e#e2" blocked "" "not every issue of ${ISS[*]} has an MR within ${CREW_WAIT}s"; exit 1; fi
fi

# 3. The person approves each MR; A's merger merges each once; B runs no merger.
if [ "$FROM" -le 3 ]; then
[ -n "${ISS:-}" ] || read -r -a ISS < <(sed 's/^issues: //' "$EV/issues.txt")
OK=1; ACT=""
for i in "${ISS[@]}"; do
  m=$(mr_for "$i" | jq -r '.[0].iid')
  poll 1500 20 mr_is "$m" .head_pipeline.status success
  gl operator POST "projects/$P/merge_requests/$m/approve" > /dev/null
  poll "$MERGE_WAIT" 20 mr_is "$m" .state merged
  R=$(gl automation GET "projects/$P/merge_requests/$m" | jq -r '"!\(.iid) \(.state) by \(.merged_by.username // "-")"')
  ACT="$ACT$R; "; [[ "$R" == *" merged by $MERGER" ]] || OK=0
done
RUNS_B=$(on B api GET "/steps/runs?binding=$BID&step=merger&limit=50" | jq -r '.runs|length')
MANUAL_B=$(on B api POST /steps/run "{\"binding\": \"$BID\", \"step\": \"merger\"}" | jq -r '.error // "started"')
MERGES_A=$(on A api GET "/steps/runs?binding=$BID&step=merger&limit=200" | jq -r '[.runs[].actions[]?|select(startswith("merged"))]|length')
ACT="${ACT}B merger runs $RUNS_B, Run now on B: $MANUAL_B"
if [ "$OK" = 1 ] && [ "$RUNS_B" = 0 ] && [ "$MANUAL_B" = merging_off ]; then
  step "e2e#e3" ok "" "$ACT" "$MERGER" "$MERGER"
else step "e2e#e3" mismatch "" "$ACT; A's merger runs with a merge: $MERGES_A"; fi
fi
# Gateway B is stopped (KEEP_B=1 keeps it); the next scenarios run on A alone.
[ "${KEEP_B:-0}" = 1 ] || E2E_ROOT=$B_ROOT E2E_PORT=$B_PORT bash "$HERE/install-gw.sh" stop
