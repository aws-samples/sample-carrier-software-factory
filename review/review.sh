#!/usr/bin/env bash
# AI review of a merge request (GitLab) or pull request (GitHub) with kiro-cli, on one model.
# Usage: review.sh <model>      (the CI job ai-review-<model slug> runs it)
#
# Run it from the copy of the installed folder taken from the DEFAULT branch (the CI templates
# do that, and name the folder in FACTORY_FOLDER: a gated .kcfactory/, else factory/), so
# the prompt modules next to this script never come from a crew-pushed feature branch;
# factory.yml, the calibration file and the area docs come from the target, so a merge request
# cannot weaken the review that judges it. The calibration file's default path is in that same
# folder (fcore.factory_folder). Only when the default branch has no factory yet
# (the merge request that adds the factory) is the merge
# request's own copy used, and that one touches gate paths, so a person approves it.
#
# Needs: KIRO_API_KEY; a checkout of the head commit with full history in the working
# directory; python3 with PyYAML; FACTORY_READ_TOKEN (GitLab) or GITHUB_TOKEN (GitHub) to read
# the issues the merge request closes (without it the review runs without them).
#
# Exit 0 only on a last line "VERDICT: PASS" plus a "[FACTORY-REVIEWED] <head sha>" marker, or
# for a reused PASS: this job passed an earlier head with the same patch under the same prompt
# (reuse.py, #613), and no model runs.
# Anything else (BLOCK, no verdict, wrong sha, timeout) fails: not checked is not clean.
# Exit 1 also, with no model run, when the merge request reached its round cap (cap.py, #614).
# Exit 3 (GitLab: allowed to fail) when the tier job says this tier does not need this review,
# or that the merge request is out of the factory's scope (FACTORY_IN_SCOPE=0).
# Exit 4: an infrastructure failure, not a verdict on the change: the review blocked only because
# a lens failed to run (`lens_errors`) and found nothing, or a lens answered without having read
# the diff (lens_reads.py: its reads failed and it reported anyway), which a PASS never covers,
# or the model service still throttled the request after the paused tries in this job, or the
# review ran out of time (kiro-cli exit 124) and found nothing (#23, #615).
# The anchors line says `infra`; GitLab retries the job once on its own. The merger then merges
# while another review model passed on the same head, and otherwise asks for a retry.
set -euo pipefail
MODEL="${1:?model}"
HERE="$(cd "$(dirname "$0")" && pwd)"
SLUG="$(printf '%s' "$MODEL" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g; s/^-+//; s/-+$//')"
JOB="ai-review-$SLUG"

if [[ -n "${GITLAB_CI:-}" ]]; then
  TARGET="${CI_MERGE_REQUEST_TARGET_BRANCH_NAME:?not a merge request pipeline}"
  SOURCE=""
  # The source branch's design is read only from this project's own branch, never a fork's.
  if [[ "${CI_MERGE_REQUEST_SOURCE_PROJECT_ID:-}" == "${CI_MERGE_REQUEST_PROJECT_ID:-x}" ]]; then
    SOURCE="${CI_MERGE_REQUEST_SOURCE_BRANCH_NAME:-}"
  fi
  HEAD_SHA="${CI_COMMIT_SHA:?}"
  printf '%s\n\n%s\n' "${CI_MERGE_REQUEST_TITLE:-}" "${CI_MERGE_REQUEST_DESCRIPTION:-}" > /tmp/factory-intent.txt
  JOB_URL="${CI_JOB_URL:-}"
elif [[ -n "${GITHUB_ACTIONS:-}" ]]; then
  TARGET="${GITHUB_BASE_REF:?not a pull_request run}"
  SOURCE="$(python3 -I -c 'import json,os;p=json.load(open(os.environ["GITHUB_EVENT_PATH"]))["pull_request"];print(p["head"]["ref"] if (p["head"].get("repo") or {}).get("full_name")==(p["base"].get("repo") or {}).get("full_name") else "")')"
  HEAD_SHA="$(python3 -I -c 'import json,os;print(json.load(open(os.environ["GITHUB_EVENT_PATH"]))["pull_request"]["head"]["sha"])')"
  python3 -I - > /tmp/factory-intent.txt <<'PY'
import json, os
pr = json.load(open(os.environ["GITHUB_EVENT_PATH"]))["pull_request"]
print(pr.get("title") or "", "", pr.get("body") or "", sep="\n")
PY
  JOB_URL="${GITHUB_SERVER_URL:-}/${GITHUB_REPOSITORY:-}/actions/runs/${GITHUB_RUN_ID:-}"
else
  echo "review.sh: not in GitLab CI or GitHub Actions" >&2; exit 2
fi

REPO="$PWD"
OUT="$REPO/.review/$SLUG"
# The checkout is the merge request's: a committed .review/ or kiro-usage/ (a symlink, or a
# directory holding one) would make the root-run steps below write or copy through it. Start
# both from nothing; rm -rf removes a symlink itself, never its target.
rm -rf -- "$REPO/.review" "$REPO/kiro-usage"
mkdir -p "$OUT"
# How this job ended, for the comment on the merge request (publish.py): the exit code and the
# head it is about, written on every way out from here on, the two skips below included. The
# comment then never says PASS for a review that failed closed, or for another commit, and a
# skipped review leaves `3 <sha>` here, never a folder the merge request committed. It also
# undoes the confinement, once set.
finish() {
  local code=$?
  # A skip (below) ends 0 on GitLab so the job is not a warning, but its result stays `3`:
  # publish.py posts nothing for it.
  [[ -z "${SKIPPED:-}" ]] || code=3
  if [[ -n "${CONFINE+x}" ]]; then "${CONFINE[@]}" restore --ws "$WS" >/dev/null 2>&1 || true; fi
  printf '%s %s\n' "$code" "$HEAD_SHA" > "$OUT/result" 2>/dev/null || true
  # #612, GitHub: the second review's job reads this step output of the first one, because
  # GitHub reports every exit but 0 as `failure`. Only a BLOCK verdict says `block`; an infra
  # failure (4), a skip or a job that failed closed says nothing, and the second review runs.
  if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
    printf 'verdict=%s\n' "$([[ -n "${BLOCKED:-}" ]] && echo block)" >> "$GITHUB_OUTPUT" 2>/dev/null || true
  fi
}
trap finish EXIT

# scope.mode own: the tier job found the merge request outside the factory's stream. Skip.
# A skip prints `[FACTORY-SKIPPED] <head>`: the merger never takes such a green job as a review
# (fcore.check_mr). FACTORY_SKIP_EXIT: 0 on GitLab (a green job, no warning), 3 elsewhere.
if [[ "${FACTORY_IN_SCOPE:-1}" == "0" ]]; then
  echo "out of the factory's scope (scope.mode own): $JOB skipped"
  echo "[FACTORY-SKIPPED] $HEAD_SHA out of scope"
  SKIPPED=1; exit "${FACTORY_SKIP_EXIT:-3}"
fi
# The tier job listed the checks this merge request's tier needs. Not on the list: skip.
if [[ -n "${FACTORY_CHECKS+x}" && ",${FACTORY_CHECKS}," != *",${JOB},"* ]]; then
  echo "not required for ${FACTORY_TIER:-this tier}: $JOB skipped (checks: ${FACTORY_CHECKS})"
  echo "[FACTORY-SKIPPED] $HEAD_SHA not required"
  SKIPPED=1; exit "${FACTORY_SKIP_EXIT:-3}"
fi

# #612: the second review model runs after the first (FACTORY_REVIEW_FIRST, its job, set by the CI
# file from the order of review.models). When the first blocked this head, run no model: say so
# and end with 3, which the CI file allows. The merger reads the line as "blocked by the first
# review" and retries this job once the first no longer blocks; a retry always runs (waited.py).
if [[ -n "${FACTORY_REVIEW_FIRST:-}" && "${FACTORY_REVIEW_FIRST}" != "$JOB" ]] \
   && [[ "$(python3 "$HERE/waited.py" "$JOB" "$FACTORY_REVIEW_FIRST" "$HEAD_SHA")" == "wait" ]]; then
  echo "$FACTORY_REVIEW_FIRST blocked $HEAD_SHA: $JOB runs no model; it runs once that block is released"
  echo "[FACTORY-WAITED] $HEAD_SHA $FACTORY_REVIEW_FIRST"
  if [[ -n "${GITHUB_ACTIONS:-}" ]]; then echo "::notice title=factory-waited::$HEAD_SHA $FACTORY_REVIEW_FIRST"; fi
  SKIPPED=1; exit 3
fi

mv /tmp/factory-intent.txt "$OUT/intent.txt"
[[ "$(git rev-parse HEAD)" == "$HEAD_SHA" ]] || { echo "checkout is $(git rev-parse HEAD), not the head $HEAD_SHA: check out the head commit" >&2; exit 1; }
git fetch --quiet origin "+refs/heads/$TARGET:refs/remotes/origin/$TARGET"   # the branch, never a tag of that name
REF="refs/remotes/origin/$TARGET"   # the full name: no tag `origin/<branch>` stands in
BASE="$(git merge-base "$REF" HEAD)"
# The merge request's own .gitattributes must not hide its code (`-diff`, a textconv or an external
# diff driver): force a plain text diff of every file.
git diff --text --no-ext-diff --no-textconv "$BASE"...HEAD > "$OUT/diff.patch"
# --text puts a binary file's raw bytes into the patch; a reader that refuses invalid UTF-8 would
# then see none of the hunks after it. Replace invalid bytes (U+FFFD) so every hunk stays readable.
python3 -I -c 'import sys;p=sys.argv[1];b=open(p,"rb").read();open(p,"w",encoding="utf-8").write(b.decode("utf-8","replace"))' "$OUT/diff.patch"

# #613: one hash of what judges this review and the merge request cannot change: the prompt
# folder this job runs from, and the target's factory.yml, calibration and review rules
# (reuse.inputs_hash). Printed before anything of the merge request is printed, so the first
# such line of the log is this job's own (fcore.prompt_for). A later run reuses this job's PASS
# only under the same hash (reuse.py).
PROMPT_HASH="$(python3 "$HERE/reuse.py" hash "$HERE/prompt" "$REPO" "$REF")"
echo "[FACTORY-PROMPT] $HEAD_SHA $PROMPT_HASH"
if [[ -n "${GITHUB_ACTIONS:-}" ]]; then echo "::notice title=factory-prompt::$HEAD_SHA $PROMPT_HASH"; fi

# #613: same patch, same verdict. An earlier run of this job on this merge request passed a head
# whose own diff is this head's, file by file (reuse.own_diff), under the same prompt, policy and target, and no person's override
# stands at this head: run no model, pass with that verdict, and record 0 credits. `reused`
# names that head for the comment (publish.py). Anything else, an error too, runs the review.
REUSE="$(python3 "$HERE/reuse.py" --repo "$REPO" --ref "$REF" --head "$HEAD_SHA" --base "$BASE" \
  --job "$JOB" --prompt-hash "$PROMPT_HASH" || echo "run reuse.py failed")"
if [[ "$REUSE" =~ ^reuse\ ([0-9a-f]{40})$ ]]; then
  EARLIER="${BASH_REMATCH[1]}"
  printf '%s\n' "$EARLIER" > "$OUT/reused"
  python3 "$HERE/reuse.py" usage "${CI_PROJECT_DIR:-${GITHUB_WORKSPACE:-$REPO}}/kiro-usage" "$MODEL" "$HEAD_SHA" || true
  echo "[FACTORY-ANCHORS] $HEAD_SHA none"
  if [[ -n "${GITHUB_ACTIONS:-}" ]]; then echo "::notice title=factory-anchors::$HEAD_SHA none"; fi
  echo "PASS at $HEAD_SHA: $JOB passed $EARLIER, whose own diff is the same text, under the same prompt: its verdict is reused and no model ran (#613)"
  exit 0
fi
echo "review: ${REUSE#run }"

# #614: the round cap. After review.max_blocked_rounds blocked rounds of this merge request (3),
# the job runs no model until a person arms one more round (cap.py): it prints the open findings
# of the last round, `[FACTORY-CAPPED] <head> <rounds>`, records 0 credits and fails. It prints no
# anchors line: the merger reads the job as capped, which no override releases (fcore.check_mr),
# and the second review model waits for it (#612). Anything else, an error too, runs the review.
CAP="$(python3 "$HERE/cap.py" --repo "$REPO" --ref "$REF" --head "$HEAD_SHA" || echo "run cap.py failed")"
if [[ "$(head -n1 <<< "$CAP")" =~ ^cap\ ([0-9]{1,4})\ ([0-9a-f]{40})$ ]]; then
  ROUNDS="${BASH_REMATCH[1]}"; LAST="${BASH_REMATCH[2]}"
  printf '%s %s\n' "$ROUNDS" "$LAST" > "$OUT/capped"
  python3 "$HERE/reuse.py" usage "${CI_PROJECT_DIR:-${GITHUB_WORKSPACE:-$REPO}}/kiro-usage" "$MODEL" "$HEAD_SHA" capped || true
  echo "round cap reached at $HEAD_SHA: $ROUNDS blocked review rounds (review.max_blocked_rounds); no model ran."
  echo "The open findings of the last round ($LAST), from its review comment:"
  STOP=""
  if [[ -n "${GITHUB_ACTIONS:-}" ]]; then STOP="$(python3 -I -c 'import secrets; print(secrets.token_hex(16))')"; echo "::stop-commands::$STOP"; fi
  tail -n +2 <<< "$CAP"
  if [[ -n "$STOP" ]]; then echo "::$STOP::"; fi
  echo "A person arms one more round with a comment \`/factory review\` (or rules with /factory override ai-review $HEAD_SHA ...)."
  echo "[FACTORY-CAPPED] $HEAD_SHA $ROUNDS"
  if [[ -n "${GITHUB_ACTIONS:-}" ]]; then echo "::notice title=factory-capped::$HEAD_SHA $ROUNDS"; fi
  BLOCKED=1; exit 1
fi
echo "review: ${CAP%%$'\n'*}"

# A feature branch going into the default branch is judged with the design approved into it:
# fetch the branch as the forge holds it (not the head commit). prepare.py decides whether it
# applies and says in inputs.txt when the head is not that branch's tip.
SOURCE_REF=""
if [[ -n "$SOURCE" && "$SOURCE" != "$TARGET" ]] && git fetch --quiet origin "+refs/heads/$SOURCE:refs/remotes/origin/$SOURCE"; then
  SOURCE_REF="refs/remotes/origin/$SOURCE"
fi

# The agent runs as a separate user on copies of the checkout and of the inputs (confine.py):
# root runs the confinement, directly (GitLab's docker runner) or through passwordless sudo
# (GitHub Actions). Without either the review cannot be confined, so it does not run.
if [[ $EUID -eq 0 ]]; then
  AS_ROOT=(); ENV_STDIN=()
elif command -v sudo >/dev/null && sudo -n true 2>/dev/null; then
  # No -E: a sudo resets the environment, and some ignore the flag (sudo-rs: "preserving the
  # entire environment is not supported"). Each confine.py step gets the few variables it
  # needs on its stdin instead (confine_step below), so nothing depends on what sudo keeps.
  AS_ROOT=(sudo -n); ENV_STDIN=(--env-stdin)
else
  echo "cannot run the review agent as a separate user (not root, no passwordless sudo): failing closed"; exit 1
fi
# Under /tmp, not $TMPDIR or the runner temp dir: confine.py locks those.
WS="$(mktemp -d /tmp/factory-review-XXXXXX)"

python3 "$HERE/prepare.py" --repo "$REPO" --ref "$REF" --target "$TARGET" \
  --head "$HEAD_SHA" --base "$BASE" --out "$OUT" --source "$SOURCE" --source-ref "$SOURCE_REF" \
  --agent-repo "$WS/repo" --agent-out "$WS/inputs" --job "$JOB" --prompt-hash "$PROMPT_HASH"

if ! command -v kiro-cli >/dev/null; then
  # #667: the pinned release archive, checked against its sum before anything from it runs.
  ki_bin="$(bash "$HERE/kiro-cli.sh")" || { echo "the kiro-cli install failed: failing closed"; exit 1; }
  export PATH="$ki_bin:$PATH"
fi

# Confine the agent before it reads anything (confine.py says how): its own user, a workspace
# of its own as the working directory (kiro-cli loads README.md, AGENTS.md and .kiro/steering
# from there as context; in the checkout those are the merge request's own text, in the
# workspace there are none), copies of the checkout and the inputs, the job's own directories
# locked, read-only tools in the agent profile, and in its environment only KIRO_API_KEY,
# which kiro-cli takes from nowhere else. The agent engine is pinned to v2: the profile uses
# its tool names, and its stream-json reports the credits kiro-run.sh records. check proves that
# no other process's environment and no CI secret value is readable by that user; if setup or
# check fails, the review fails closed. redact.py below stays as the second layer.
KIRO_BIN="$(dirname "$(readlink -f "$(command -v kiro-cli)")")"
export FACTORY_COMMIT="$HEAD_SHA"
CONFINE=("${AS_ROOT[@]}" python3 "$HERE/confine.py")   # from here on `finish` restores
# The job's variables a step needs, for its stdin: an allow-list per step (confine.py,
# `step_env`), never the whole environment, and never in a command line. Root started by the
# job itself inherits them and reads nothing here.
step_vars() { python3 "$HERE/confine.py" export --for "$1"; }
confine_step() {
  local step="$1"; shift
  if [[ ${#AS_ROOT[@]} -eq 0 ]]; then "${CONFINE[@]}" "$step" "$@"; return; fi
  step_vars "$step" | "${CONFINE[@]}" "$step" --env-stdin "$@"
}
confine_step setup --ws "$WS" --repo "$REPO" --inputs "$OUT" --kiro-bin "$KIRO_BIN" \
  || { echo "could not confine the review agent: failing closed"; exit 1; }
confine_step check --ws "$WS" || { echo "the review agent's confinement does not hold: failing closed"; exit 1; }
# The key goes to `run` only, the same way.
run_agent() {
  bash "$HERE/kiro-run.sh" review "$OUT/raw.md" timeout "${REVIEW_TIMEOUT:-1500}" \
    "${CONFINE[@]}" run --ws "$WS" --with-key "${ENV_STDIN[@]}" -- \
    kiro-cli chat --no-interactive --agent-engine v2 --agent factory-review \
    --trust-tools=read,grep,glob,subagent \
    --model "$MODEL" "$(cat "$OUT/prompt.md")"
}
# The model service may throttle the request (#23): kiro-cli then exits non-zero with "The
# request was throttled by the service" as the last line of its stream or stderr. That says
# nothing about the change, so the agent runs again after a pause (REVIEW_THROTTLE_WAITS,
# seconds), while the next try would start less than REVIEW_RETRY_WITHIN seconds after the
# first (the job has a 40-minute timeout). Every try is redacted before the next overwrites its files, and its
# credits stay in the usage record. Still throttled: exit 4 below. "The model you've selected is
# temporarily unavailable" (gpt-5.6-sol, 2026-11-20) is the service's too and is handled the same.
USAGE_DIR="${CI_PROJECT_DIR:-${GITHUB_WORKSPACE:-$REPO}}/kiro-usage"
was_throttled() {
  local f
  [[ $rc -ne 0 ]] || return 1
  for f in "$OUT/raw.md.stream.jsonl" "$OUT/raw.md.stderr"; do
    [[ -f "$f" ]] && grep -v '^[[:space:]]*$' "$f" | tail -n1 \
      | grep -qiE 'throttled by the service|selected is temporarily unavailable' && return 0
  done
  return 1
}
# One usage record per job (#23): the credits and time of every try. Before each pause the record
# already holds the sum of the tries so far, so a job cancelled during the pause still reports
# every billed try; `<record>.prior` keeps that sum under a name the Factory Costs app does not
# read, for the next try to add to. `fold_usage pause|end <tries>`.
fold_usage() {
  python3 -I - "$USAGE_DIR" "$1" "$2" <<'PY' || true
import glob, json, os, sys
folder, mode, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
for last in glob.glob(os.path.join(folder, "*-review.json")):
    prior = last + ".prior"
    rec = json.load(open(last))
    if os.path.exists(prior):
        old = json.load(open(prior))
        if rec == old:
            pass                    # no try wrote a record since the pause: the sum is already in it
        else:
            for k in ("credits", "agent_ms", "wall_ms"):
                rec[k] = round(rec.get(k, 0) + old.get(k, 0), 6)
            rec["metered"] = bool(rec.get("metered") or old.get("metered"))
            starts = [s for s in (rec.get("started_at_ms"), old.get("started_at_ms")) if s]
            if starts:
                rec["started_at_ms"] = min(starts)
        rec["tries"] = n
    elif mode == "pause":
        rec["tries"] = n
    else:
        continue                    # one try, nothing to add
    if mode == "pause":
        json.dump(rec, open(prior, "w"), indent=1)
    elif os.path.exists(prior):
        os.remove(prior)
    json.dump(rec, open(last, "w"), indent=1)
PY
}
set +e
read -r -a waits <<< "${REVIEW_THROTTLE_WAITS:-60 180}"
first=$SECONDS; tries=0; leaked=0; throttled=""
while :; do
  tries=$((tries + 1))
  if [[ ${#AS_ROOT[@]} -eq 0 ]]; then run_agent; else run_agent < <(step_vars run); fi
  rc=$?
  echo "confine: kiro-cli ran as user factory-review with agent factory-review (exit $rc)"
  python3 "$HERE/redact.py" "$OUT" "$USAGE_DIR" || leaked=1
  throttled=""; was_throttled && throttled=1
  pause="${waits[$((tries - 1))]:-0}"
  [[ -n "$throttled" && $leaked == 0 && $tries -le ${#waits[@]} \
     && $((SECONDS - first + pause)) -lt ${REVIEW_RETRY_WITHIN:-600} ]] || break
  fold_usage pause "$tries"
  echo "the model service throttled the review (try $tries): running it again in $pause s"
  sleep "$pause"
done
fold_usage end "$tries"
set -e
touch "$OUT/raw.md"
sed 's/\x1b\[[0-9;]*m//g' "$OUT/raw.md" > "$OUT/review.md"
# An empty transcript has no last line; under pipefail grep's exit 1 must not end the script
# before it says why the review failed.
last="$(grep -v '^[[:space:]]*$' "$OUT/review.md" | tail -n1 | tr -d '\r' || true)"
echo "------ review ($MODEL) ------"
# On GitHub the transcript is printed with workflow commands stopped: a `::notice ...::` line
# the agent wrote must not become an annotation, and the merger reads the anchors notice below.
STOP=""
if [[ -n "${GITHUB_ACTIONS:-}" ]]; then
  STOP="$(python3 -I -c 'import secrets; print(secrets.token_hex(16))')"
  echo "::stop-commands::$STOP"
fi
cat "$OUT/review.md"
if [[ -n "$STOP" ]]; then echo "::$STOP::"; fi
echo "Complete review artifact: .review/$SLUG/review.md ${JOB_URL}"
echo "-----------------------------"
# The anchors of the blocking findings, for the merger: the crew may release its own block as a
# false positive only when none is security, crash, data-loss, corruption or guard-removal. This
# line comes after the transcript, and the merger reads only the last one.
# A lens whose reads failed and that answered without reading the diff (#22): what it said is
# not a review. Read from the raw stream, not from what the model wrote; unreadable fails closed.
blind="$(python3 -I "$HERE/lens_reads.py" "$OUT/raw.md.stream.jsonl" "$OUT/ruled.txt" || echo unreadable)"
if [[ "$blind" == unreadable ]]; then
  echo "the review's raw stream could not be read, so no lens can be shown to have read the diff: failing closed"
elif [[ -n "$blind" ]]; then
  echo "a lens answered without reading the diff (its reads failed): ${blind//$'\n'/, }"
fi
# A blocking finding under an advisory review rule (#156, advisory-rules.txt from prepare.py) is
# advisory whatever the lens said: it gives no anchor, and a BLOCK that had only such findings
# passes below. Printed after the anchors: how many findings were made advisory that way, and
# how many blocking ones are left.
read -r anchors demoted left < <(BLIND="$blind" REVIEW_HERE="$HERE" python3 -I - "$OUT/review.md" "$OUT/advisory-rules.txt" "$OUT/findings.jsonl" <<'PY' || echo "unknown 0 1"
import json, os, re, sys
sys.path.insert(0, os.environ["REVIEW_HERE"])
import repo_rules
KNOWN = {"security", "crash", "data-loss", "corruption", "guard-removal", "broken-contract",
         "design-one-way-door", "product-shape", "evidence-gap", "evidence-mismatch", "none"}
blocks = re.findall(r"```json\s*\n(.*?)\n```", open(sys.argv[1], errors="replace").read(), re.S)
try:
    advisory = repo_rules.read_advisory(open(sys.argv[2], encoding="utf-8").read())
except OSError:
    advisory = set()
demoted, left = 0, 1
try:
    rows = json.loads(blocks[-1]).get("findings") or []
    kept = repo_rules.demote(rows, advisory)
    demoted = sum(1 for f in kept if isinstance(f, dict) and f.get("demoted"))
    found = {str(f.get("anchor") or "") for f in kept if f.get("severity") == "blocking"}
    left = sum(1 for f in kept if isinstance(f, dict) and f.get("severity") == "blocking")
    errors = json.loads(blocks[-1]).get("lens_errors") or []
    # #721: the findings of this round, which the job's log gives after the anchors line.
    with open(sys.argv[3], "w", encoding="utf-8") as fh:
        for f in kept:
            if isinstance(f, dict):
                fh.write(json.dumps({"severity": f.get("severity"), "anchor": f.get("anchor"), "file": f.get("file"),
                                     "line": f.get("line"), "title": f.get("headline") or f.get("consequence")}) + "\n")
except (IndexError, ValueError, AttributeError, TypeError):
    found, errors = {"unknown"}, []
if not found <= KNOWN:
    found = {"unknown"}
# No blocking finding, but a lens did not run or read nothing: the block is the infrastructure's,
# not the change's.
if not found and (errors or os.environ.get("BLIND")):
    found = {"infra"}
print((",".join(sorted(found)) or "none"), demoted, left)
PY
)
# A throttled request is the service's, not the change's; so is a time-out (kiro-cli exits 124
# on the timeout wrapper, #615). A transcript that already holds a blocking finding keeps its
# anchors, and the job fails closed below.
timed_out=""; [[ "${rc:-0}" -eq 124 ]] && timed_out=1
if [[ -n "${throttled:-}" && ( "$anchors" == none || "$anchors" == unknown ) ]]; then anchors=infra; fi
# A time-out is infra only when the findings parsed and were empty: `anchors` is `none` AND no
# blocking finding is left (`left` 0). A transcript that did not parse (`unknown`) may hide a
# blocking finding the kill cut off, and a blocking finding whose own anchor is the literal
# `none` also reads as `anchors == none` though `left` is >= 1; both fail closed, not infra, and
# another model's pass cannot cover them (#615, review of !650, `guard-removal`).
if [[ -n "${timed_out:-}" && "$anchors" == none && "${left:-1}" -eq 0 ]]; then anchors=infra; fi
anchors_line() {
  echo "[FACTORY-ANCHORS] $HEAD_SHA $1"
  if [[ -n "${GITHUB_ACTIONS:-}" ]]; then echo "::notice title=factory-anchors::$HEAD_SHA $1"; fi
}
anchors_line "$anchors"
# #721: the round's findings, right after the anchors line (fcore.findings_for reads only these),
# each checked field by field and on one line, at most fcore.FINDINGS_MAX.
if [[ -s "$OUT/findings.jsonl" && "$anchors" != infra && "$anchors" != unknown ]]; then
  python3 -I "$HERE/findings.py" "$OUT/findings.jsonl" "$HEAD_SHA" || true
fi
# Failing closed: the merger must not read this job as an infra failure, which another passing
# review covers (#23). The merger reads only the last anchors line, so say `unknown` again here.
closed() {
  if [[ "$anchors" == infra ]]; then anchors_line unknown; fi
  echo "$1: failing closed"; exit 1
}
[[ $leaked -eq 0 ]] || closed "the review read a CI credential (see redact above)"
if [[ "$anchors" == infra && -n "${throttled:-}" ]]; then
  echo "review infra failure at $HEAD_SHA: the model service throttled the request (kiro-cli exited $rc, ${tries:-1} tries); retry the job later (GitLab retries it once on its own), or a person overrides with class infra-failure <job URL>"; exit 4
fi
if [[ "$anchors" == infra && -n "${timed_out:-}" ]]; then
  echo "review infra failure at $HEAD_SHA: the review ran out of time (${REVIEW_TIMEOUT:-1500} s); retry the job (GitLab retries it once on its own), or a person overrides with class infra-failure <job URL>"; exit 4
fi
[[ $rc -eq 0 ]] || closed "kiro-cli exited $rc"
grep -q "^\[FACTORY-REVIEWED\] $HEAD_SHA" "$OUT/review.md" || closed "no [FACTORY-REVIEWED] $HEAD_SHA marker"
case "$last" in
  "VERDICT: PASS")
    if [[ -n "$blind" ]]; then
      echo "review infra failure at $HEAD_SHA: a lens read nothing and answered, so this PASS is not a review; retry the job (GitLab retries it once on its own), or a person overrides with class infra-failure <job URL>"; exit 4
    fi
    echo "PASS at $HEAD_SHA"; exit 0 ;;
  "VERDICT: BLOCK")
    if [[ "$anchors" == infra ]]; then
      echo "review infra failure at $HEAD_SHA: a lens did not run (lens_errors) or read nothing, and nothing was found; retry the job (GitLab retries it once on its own), or a person overrides with class infra-failure <job URL>"; exit 4
    fi
    if [[ "${left:-1}" -eq 0 && "${demoted:-0}" -gt 0 && "$anchors" == none ]]; then
      echo "PASS at $HEAD_SHA: the review blocked only on findings under advisory review rules ($demoted), which never block"; exit 0
    fi
    echo "BLOCK at $HEAD_SHA: fix the BLOCKING items above and push, or a person overrides with: /factory override ai-review $HEAD_SHA <class> model=$MODEL: <why, in your own words>"; BLOCKED=1; exit 1 ;;
  *) closed "no verdict line (last line: $last)" ;;
esac
