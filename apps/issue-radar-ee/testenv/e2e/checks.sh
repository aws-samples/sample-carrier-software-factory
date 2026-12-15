# Verdicts of e2e steps that need no stand, so a test can feed them (#182).
# Sourced by scenario-gitlab.sh; needs only bash.

# a5_status <merged_by> <the merger's account> <run_id of this gateway's merger step run
# that names the merge request, or empty / null when there is none>:
# prints `ok` only when the merger's account merged it AND such a run exists. A merge by
# the merger's account with no run of this gateway was done by another gateway's merger.
a5_status() {
  local by=$1 merger=$2 run_id=$3
  if [ -n "$by" ] && [ "$by" = "$merger" ] && [ -n "$run_id" ] && [ "$run_id" != null ]; then
    echo ok
  else
    echo mismatch
  fi
}

# a5_note <merged_by> <the merger's account> <run_id>: the reason line for a5_status's
# mismatch, empty when the step is ok.
a5_note() {
  local by=$1 merger=$2 run_id=$3
  if [ "$by" != "$merger" ]; then echo "merged by $by, not by the merger"
  elif [ -z "$run_id" ] || [ "$run_id" = null ]; then echo "merged, but not by this gateway's merger step"
  fi
}

# The jq filter that picks this gateway's merger step run for merge request $n (pass
# `--arg n <number>`) from a `/steps/runs` answer, as `{run_id,outcome,summary,login,
# started_at,trigger}` (null fields when there is none). The number must end where the
# summary's number ends: `merged !8` must not match `merged !82` (#182 review).
A5_RUN_FILTER='[.runs[]?|select((.summary // "")|test("merged (ee-probe/calc)?!" + $n + "([^0-9]|$)"))]|first|{run_id,outcome,summary,login,started_at,trigger}'
