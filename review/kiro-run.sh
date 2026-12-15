#!/usr/bin/env bash
# Run kiro-cli in CI (GitLab CI or GitHub Actions) and record what it cost. Used by review.sh;
# any other CI agent step can use it too.
# Usage: kiro-run.sh <step> <text-out> kiro-cli chat --no-interactive ... "<prompt>"
#
# Adds --output-format stream-json, so kiro-cli reports the credits of every model request and
# the turn time. Writes:
#   <text-out>                                   the parent session transcript
#   <text-out>.subagents.md                      child transcripts, grouped by session
#   <workspace>/kiro-usage/<job id>-<step>.json  credits and time, schema kirocrew.ci-usage/v1
#                                                (workspace: CI_PROJECT_DIR or GITHUB_WORKSPACE)
#   <text-out>.stream.jsonl                      the raw stream, for debugging
# The usage file is written even when kiro-cli fails or is killed by timeout: a failed run costs
# credits too. The Factory Costs app reads these files from the job artifacts.
# Exit code is kiro-cli's own.
set -uo pipefail
STEP="${1:?step (review, fix, agent)}"; TEXT_OUT="${2:?text output file}"; shift 2
[[ "${1:-}" == kiro-cli || "${1:-}" == timeout ]] || { echo "kiro-run.sh: expected a kiro-cli command, got: ${1:-}" >&2; exit 2; }
# <name>-replay: one model run of factory-replay (#87); a job makes several, each its own usage
# file. The step stays the name's last part, which is what Factory Costs reads.
case "$STEP" in review|fix|agent|[a-z0-9]*-replay) ;; *) echo "kiro-run.sh: step must be review, fix, agent or <name>-replay" >&2; exit 2 ;; esac
[[ "$STEP" =~ ^[a-z0-9-]+$ ]] || { echo "kiro-run.sh: step may hold only a-z, 0-9 and -" >&2; exit 2; }

STREAM="$TEXT_OUT.stream.jsonl"
if [[ -n "${GITHUB_ACTIONS:-}" ]]; then
  export FACTORY_FORGE=github FACTORY_JOB_ID="${GITHUB_RUN_ID:-0}-${GITHUB_RUN_ATTEMPT:-1}-${GITHUB_JOB:-job}"
  export FACTORY_JOB_NAME="${GITHUB_JOB:-}" FACTORY_PIPELINE_ID="${GITHUB_RUN_ID:-}"
  export FACTORY_MR="$(python3 -I -c 'import json,os;print(json.load(open(os.environ["GITHUB_EVENT_PATH"])).get("pull_request",{}).get("number",""))' 2>/dev/null || true)"
  export FACTORY_COMMIT="${FACTORY_COMMIT:-${GITHUB_SHA:-}}"  # review.sh sets the PR head
  WORKSPACE="${GITHUB_WORKSPACE:-$PWD}"
else
  export FACTORY_FORGE=gitlab FACTORY_JOB_ID="${CI_JOB_ID:-local}" FACTORY_JOB_NAME="${CI_JOB_NAME:-}"
  export FACTORY_PIPELINE_ID="${CI_PIPELINE_ID:-}" FACTORY_MR="${CI_MERGE_REQUEST_IID:-}" FACTORY_COMMIT="${FACTORY_COMMIT:-${CI_COMMIT_SHA:-}}"
  WORKSPACE="${CI_PROJECT_DIR:-$PWD}"
fi
USAGE_DIR="$WORKSPACE/kiro-usage"
USAGE="$USAGE_DIR/$FACTORY_JOB_ID-$STEP.json"
mkdir -p "$USAGE_DIR" "$(dirname "$TEXT_OUT")"

MODEL=""; prev=""; CMD=(); added=""
for a in "$@"; do
  [[ "$prev" == --model ]] && MODEL="$a"
  CMD+=("$a")
  # The flag goes right after `chat`, before the prompt.
  if [[ -z "$added" && "$a" == chat ]]; then CMD+=(--output-format stream-json); added=1; fi
  prev="$a"
done
[[ -n "$added" ]] || { echo "kiro-run.sh: no 'chat' subcommand in the kiro-cli command" >&2; exit 2; }

now_ms() { python3 -I -c 'import time; print(int(time.time() * 1000))'; }
started_ms=$(now_ms)
# #605: a job the CI cancels (or that runs past its own timeout) gets TERM. The trap ends the
# agent, writes the usage file with what the stream holds so far and exits 143, so a cancelled
# run still reports the credits it spent. The agent runs in the background for the trap to fire
# at once (bash runs a trap only between commands); its stdin stays the script's.
child=""
on_term() {
  trap - TERM
  [[ -n "$child" ]] && kill -TERM "$child" 2>/dev/null && wait "$child" 2>/dev/null
  finished_ms=$(now_ms)
  write_usage 143
  exit 143
}
# The usage file: written after the agent ended, and from the TERM trap (#605). $1: the exit code.
# -I everywhere inline Python runs: the working directory is the merge request's checkout, and
# without it `python3 -`/`-c` puts that directory first on sys.path, so a json.py there would
# run as root here and could write any verdict.
write_usage() {
python3 -I - "$STREAM" "$TEXT_OUT" "$USAGE" "$1" "$started_ms" "$finished_ms" "$MODEL" "$STEP" <<'PY'
import json, os, sys
stream, text_out, usage, rc, t0, t1, model, step = sys.argv[1:]
credits, metered, turn_ms, session, stop = 0.0, False, 0, "", ""
# Use the initial CLI session as the parent (the stream-json session-order contract).
# Preserve its identity: child chunks and late completions must not change its verdict.
# Keep the raw stream artifact so this contract can be checked after a CLI upgrade.
transcripts, previous = {}, {}
for line in open(stream, errors="replace"):
    try:
        ev = json.loads(line)
    except ValueError:
        continue
    d = ev.get("data") or {}
    sid = d.get("sessionId") or session
    session = session or sid
    for m in d.get("meteringUsage") or []:
        if m.get("unit") == "credit" and isinstance(m.get("value"), (int, float)):
            credits += m["value"]; metered = True
    if isinstance(d.get("turnDurationMs"), (int, float)):
        turn_ms += int(d["turnDurationMs"])
    if ev.get("type") == "runFinished" and sid == session:
        stop = d.get("stopReason") or d.get("status") or ""
    u = d.get("update") or {}
    kind = u.get("sessionUpdate")
    if kind not in {"agent_message_chunk", "tool_call"}:
        continue
    parts = transcripts.setdefault(sid, [])
    if kind == "agent_message_chunk":
        if previous.get(sid) != "text" and parts:
            parts.append("\n")
        parts.append((u.get("content") or {}).get("text", ""))
        previous[sid] = "text"
    else:
        parts.append(f"\n[tool] {u.get('title') or u.get('kind') or ''}\n")
        previous[sid] = "tool"
with open(text_out, "w") as f:
    f.write("".join(transcripts.get(session, [])).rstrip("\n") + "\n")
with open(text_out + ".subagents.md", "w") as f:
    for sid, parts in transcripts.items():
        if sid != session:
            f.write(f"## Session {sid or '(unscoped)'}\n\n")
            f.write("".join(parts).rstrip("\n") + "\n\n")
rec = {
    "schema": "kirocrew.ci-usage/v1",
    "step": step,
    "forge": os.environ.get("FACTORY_FORGE"),
    "job_id": os.environ.get("FACTORY_JOB_ID"), "job_name": os.environ.get("FACTORY_JOB_NAME"),
    "pipeline_id": os.environ.get("FACTORY_PIPELINE_ID"),
    "mr_iid": os.environ.get("FACTORY_MR"), "commit": os.environ.get("FACTORY_COMMIT"),
    "session_id": session, "model": model,
    "credits": round(credits, 6), "metered": metered,
    "agent_ms": turn_ms or int(t1) - int(t0), "wall_ms": int(t1) - int(t0),
    "started_at_ms": int(t0), "finished_at_ms": int(t1),
    "exit_code": int(rc), "stop_reason": stop,
}
if int(rc) == 143 and os.path.exists(usage + ".prior"):
    # #605: cancelled in a later try of review.sh: the earlier tries' sum is added, as review.sh
    # adds it after a try that ended (fold_usage).
    try:
        old = json.load(open(usage + ".prior"))
        for k in ("credits", "agent_ms", "wall_ms"):
            rec[k] = round(rec.get(k, 0) + old.get(k, 0), 6)
        rec["metered"] = bool(rec["metered"] or old.get("metered"))
        rec["started_at_ms"] = min(x for x in (rec["started_at_ms"], old.get("started_at_ms") or rec["started_at_ms"]) if x)
        rec["tries"] = int(old.get("tries") or 1) + 1
    except (OSError, ValueError, TypeError):
        pass
if int(rc) == 143:
    rec["stop_reason"] = rec["stop_reason"] or "cancelled"
with open(usage, "w") as f:
    json.dump(rec, f, indent=1)
print(f"kiro-run: {step} {model or '?'} {credits:.2f} credits, {rec['agent_ms']/1000:.0f}s, exit {rc} -> {usage}")
PY
}
trap on_term TERM
"${CMD[@]}" <&0 > "$STREAM" 2> "$TEXT_OUT.stderr" &
child=$!
wait "$child"
rc=$?
child=""
trap - TERM
finished_ms=$(now_ms)
# #337: a refused key only shows as "exit 1" in the record; say it in one line, never the key.
if [[ "$rc" != 0 ]] && grep -qiE 'bearer token included in the request is invalid|security token included in the request is invalid|UnrecognizedClientException|invalid api key' \
    "$TEXT_OUT.stderr" "$STREAM" 2>/dev/null; then
  echo "kiro-run: Kiro refused the key in KIRO_API_KEY: check the CI variable"
fi

write_usage "$rc"
exit "$rc"
