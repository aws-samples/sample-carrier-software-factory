#!/usr/bin/env bash
# One confined model run for factory-replay (#87): the triage or review replay of a T5 merge
# request. Usage:
#   replay-agent.sh <review dir> <step> <model> <repo checkout> <inputs dir> <prompt file> <out .md> [timeout s]
# <step>: <name>-replay, the name of its usage file (kiro-run.sh, Factory Costs).
#
# <review dir> is the DEFAULT branch's review/ (confine.py, kiro-run.sh): the merge request's
# prompt is data here, never the code that confines it. The agent runs as review.sh runs it:
# its own user, copies of <repo> (its HEAD's tracked files) and <inputs> at $WS/repo and
# $WS/inputs (the prompt must name those), read-only tools, and only KIRO_API_KEY in its
# environment. The prompt file may say __WS__, replaced here by the workspace path.
# Exit: kiro-cli's, or 1 when the confinement cannot be set up or does not hold.
set -euo pipefail
HERE="${1:?review dir}"; STEP="${2:?step}"; MODEL="${3:?model}"; REPO="${4:?repo}"; INPUTS="${5:?inputs}"
PROMPT="${6:?prompt}"; OUT="${7:?out}"; TIMEOUT="${8:-1500}"

if [[ $EUID -eq 0 ]]; then AS_ROOT=(); ENV_STDIN=()
elif command -v sudo >/dev/null && sudo -n true 2>/dev/null; then AS_ROOT=(sudo -n); ENV_STDIN=(--env-stdin)
else echo "replay-agent: cannot run the agent as a separate user: failing closed"; exit 1; fi

# A kiro-cli an earlier run of this job installed is found first: the pinned archive unpacked
# in $KIRO_HOME (below).
KIRO_HOME="$HOME/.local/share/factory-kiro-cli"
export PATH="$KIRO_HOME/kirocli/bin:$PATH"
if ! command -v kiro-cli >/dev/null; then
  # #667: the pinned release archive, checked against its sum before anything from it runs.
  # This script and $HERE come from the same default-branch snapshot (.gitlab/replay.yml), so
  # $HERE/kiro-cli.sh is always there.
  bash "$HERE/kiro-cli.sh" "$KIRO_HOME" >/dev/null \
    || { echo "replay-agent: the kiro-cli install failed: failing closed"; exit 1; }
fi
KIRO_BIN="$(dirname "$(readlink -f "$(command -v kiro-cli)")")"

WS="$(mktemp -d /tmp/factory-replay-XXXXXX)"
CONFINE=("${AS_ROOT[@]}" python3 "$HERE/confine.py")
restore() { "${CONFINE[@]}" restore --ws "$WS" >/dev/null 2>&1 || true; }
trap restore EXIT
step_vars() { python3 "$HERE/confine.py" export --for "$1"; }
confine_step() {
  local step="$1"; shift
  if [[ ${#AS_ROOT[@]} -eq 0 ]]; then "${CONFINE[@]}" "$step" "$@"; return; fi
  step_vars "$step" | "${CONFINE[@]}" "$step" --env-stdin "$@"
}
confine_step setup --ws "$WS" --repo "$REPO" --inputs "$INPUTS" --kiro-bin "$KIRO_BIN" \
  || { echo "replay-agent: could not confine the agent: failing closed"; exit 1; }
confine_step check --ws "$WS" || { echo "replay-agent: the confinement does not hold: failing closed"; exit 1; }
TEXT="$(sed "s|__WS__|$WS|g" "$PROMPT")"
run_agent() {
  bash "$HERE/kiro-run.sh" "$1" "$OUT" timeout "$TIMEOUT" \
    "${CONFINE[@]}" run --ws "$WS" --with-key "${ENV_STDIN[@]}" -- \
    kiro-cli chat --no-interactive --agent-engine v2 --agent factory-review \
    --trust-tools=read,grep,glob,subagent --model "$MODEL" "$TEXT"
}
# The service throttles when many runs go at once: a run that ended on a throttle is tried
# again after a pause, twice at most. Every try has its own usage file (kiro-run.sh).
rc=1
for try in 1 2 3; do
  step="$STEP"; [[ $try -gt 1 ]] && step="${STEP%-replay}-try$try-replay"
  set +e
  if [[ ${#AS_ROOT[@]} -eq 0 ]]; then run_agent "$step"; else run_agent "$step" < <(step_vars run); fi
  rc=$?
  set -e
  echo "replay-agent: kiro-cli ran confined on $MODEL, try $try (exit $rc)"
  [[ $rc -ne 0 ]] && grep -qE '"type":"runError".*(throttled|temporarily unavailable)' "$OUT.stream.jsonl" 2>/dev/null || break
  [[ $try -lt 3 ]] && { echo "replay-agent: throttled by the service; trying again in $((try * 120))s"; sleep $((try * 120)); }
done
[[ $rc -eq 0 ]] || echo "replay-agent: the agent failed (exit $rc): its rows count as errors"
exit "$rc"
