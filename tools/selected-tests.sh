#!/bin/bash
# The tests CI will select for this branch, to run before a push (#151).
#
#   bash tools/selected-tests.sh [--target <branch>] [--base <sha>] [--run [--kirocrew <checkout>]]
#
# From the repository root of a checkout of the branch. It downloads, with `glab`, the newest
# `test-map` of the target branch from the project's package registry (the file
# `map-<pipeline id>.json.gz` that CI reads, `.gitlab/test-select/selection.py`), runs
# `selection.py` for `test` and `backend` and `apps/issue-radar-ee/tools/ui_select.py` for
# `ee-ui` against the merge base with `origin/<target>`, writes the ids to `.selected/`
# (git-ignored), and prints for each suite the command to run, or "not needed".
#
# It reads only a map CI would trust (who uploaded it, from which pipeline, at which commit:
# tools/selected_tests_map.py), but skips the map-age rule, so it can select fewer tests than CI
# does. CI stays the check. Only the three suites the map selects are named; `ee-install` runs
# by its own zone rules in CI. Without a map,
# or when a selection cannot be made, the suite runs whole, as in CI. The target defaults to the
# project's default branch; `--base` names the merge base instead of computing it (to see what an
# older head selected, once its branch has merged).
#
# `--run` (#474) also runs those commands, `test`, then `ee-backend`, then `ee-ui`, stops at the
# first that fails, and ends with one line per suite: passed, failed, not needed or not run.
# `--kirocrew <checkout>` names the Kiro Crew checkout the two EE suites need; without it a
# needed EE suite is not run, and said so. Exit: 0 when every suite passed or was not needed,
# 1 when one failed, 3 when none failed but a needed one could not run.
set -u
ROOT=$(git rev-parse --show-toplevel) || exit 2
cd "$ROOT" || exit 2
# The project, as the API names it: the path of origin's address, URL-encoded (`group%2Fproject`).
PROJ=$(git config --get remote.origin.url | python3 -c '
import re, sys, urllib.parse
u = sys.stdin.read().strip()
m = re.match(r"^(?:[a-z+]+://[^/]+/|[^@/]+@[^:/]+:)(.+?)(?:\.git)?/?$", u)
print(urllib.parse.quote(m[1], safe="") if m else "")')
[ -n "$PROJ" ] || { echo "selected-tests: cannot read the project from origin's address" >&2; exit 2; }
TARGET=""; BASE=""; RUN=0; KC=""
while [ $# -gt 0 ]; do
  case "$1" in
    --target|--base|--kirocrew)
      [ $# -ge 2 ] || { echo "usage: bash tools/selected-tests.sh [--target <branch>] [--base <sha>] [--run [--kirocrew <checkout>]]" >&2; exit 2; }
      case "$1" in --target) TARGET="$2" ;; --base) BASE="$2" ;; *) KC="$2" ;; esac
      shift 2 ;;
    --run) RUN=1; shift ;;
    *) echo "usage: bash tools/selected-tests.sh [--target <branch>] [--base <sha>] [--run [--kirocrew <checkout>]]" >&2; exit 2 ;;
  esac
done
if [ -z "$TARGET" ]; then
  TARGET=$(glab api "projects/$PROJ" 2>/dev/null | python3 -c 'import json,sys; t=sys.stdin.read(); print(json.loads(t[t.find("{"):])["default_branch"])' 2>/dev/null) || TARGET=""
  [ -n "$TARGET" ] || { echo "selected-tests: cannot read the default branch; pass --target" >&2; exit 2; }
fi
OUT="$ROOT/.selected"
rm -rf "$OUT"; mkdir -p "$OUT"

git fetch -q origin "+refs/heads/$TARGET:refs/remotes/origin/$TARGET" 2>/dev/null \
  || echo "selected-tests: could not fetch $TARGET; using the local origin/$TARGET"
if [ -z "$BASE" ]; then
  BASE=$(git merge-base HEAD "refs/remotes/origin/$TARGET" 2>/dev/null) \
    || { echo "selected-tests: no merge base with origin/$TARGET" >&2; exit 2; }
fi
echo "selected-tests: $TARGET, merge base ${BASE:0:12}"

# The map CI would trust (tools/selected_tests_map.py): never one a merge request could have uploaded.
MAP=""
if WHY=$(python3 tools/selected_tests_map.py "$PROJ" "$TARGET" "$OUT/map.json.gz" 2>&1); then
  MAP="$OUT/map.json.gz"
  echo "selected-tests: the map $WHY of $TARGET"
else
  rm -f "$OUT/map.json.gz"
  echo "selected-tests: ${WHY:-no map}: every suite runs whole"
fi

# One selection: `all`, `none` or the number of ids in the file. Anything unexpected is `all`.
pick() {  # <log> -> all | none | <n>
  case "$(tail -n1 "$1")" in
    "SELECT none") echo none ;;
    "SELECT "[0-9]*) tail -n1 "$1" | cut -d' ' -f2 ;;
    *) echo all ;;
  esac
}
for job in test backend; do
  if [ -n "$MAP" ]; then
    python3 .gitlab/test-select/selection.py --job "$job" --map "$MAP" --base "$BASE" --out "$OUT/$job.txt" > "$OUT/$job.log" 2>&1
  else
    echo "SELECT all" > "$OUT/$job.log"; : > "$OUT/$job.txt"
  fi
done
python3 apps/issue-radar-ee/tools/ui_select.py select --repo . --base "$BASE" --out "$OUT/ee-ui.txt" > "$OUT/ee-ui.log" 2>&1

echo
T=$(pick "$OUT/test.log"); B=$(pick "$OUT/backend.log"); U=$(pick "$OUT/ee-ui.log")
# Each suite: its heading and its command, with <Kiro Crew checkout> where the EE suites need one.
KCW="<Kiro Crew checkout>"
case "$T" in
  none) T_HEAD="test: not needed"; T_CMD="" ;;
  all) T_HEAD="test: all"; T_CMD="python3 -m pytest -q tests apps/factory-costs/tests" ;;
  *) T_HEAD="test: $T selected"; T_CMD='mapfile -t IDS < .selected/test.txt && python3 -m pytest -q "${IDS[@]}"' ;;
esac
case "$B" in
  none) B_HEAD="ee-backend: not needed"; B_CMD="" ;;
  all) B_HEAD="ee-backend: all"; B_CMD="EE_SKIP_INSTALL_TESTS=1 bash apps/issue-radar-ee/run-tests.sh $KCW" ;;
  *) B_HEAD="ee-backend: $B selected"; B_CMD="EE_TEST_IDS=$OUT/backend.txt EE_SKIP_INSTALL_TESTS=1 bash apps/issue-radar-ee/run-tests.sh $KCW" ;;
esac
case "$U" in
  none) U_HEAD="ee-ui: not needed"; U_CMD="" ;;
  all) U_HEAD="ee-ui: all"; U_CMD="cd $KCW/website && EE_UI_SELECT=all bash $ROOT/apps/issue-radar-ee/ui/port-tests.sh" ;;
  *) U_HEAD="ee-ui: $U selected"; U_CMD="cd $KCW/website && EE_UI_SELECT=$OUT/ee-ui.txt bash $ROOT/apps/issue-radar-ee/ui/port-tests.sh" ;;
esac
for s in T B U; do
  h="${s}_HEAD"; c="${s}_CMD"
  echo "${!h}"
  [ -z "${!c}" ] || echo "  ${!c}"
done
echo "(why each was chosen: .selected/<suite>.log)"
[ "$RUN" = 1 ] || exit 0

# --run (#474): each needed suite in order; the first failure ends the run.
if [ -n "$KC" ]; then
  KC=$(cd "$KC" 2>/dev/null && pwd) || { echo "selected-tests: --kirocrew: no such folder" >&2; exit 2; }
fi
RESULT=(); FAILED=0; MISSING=0
for s in T B U; do
  h="${s}_HEAD"; c="${s}_CMD"; name=${!h}; name=${name%%:*}; cmd=${!c}
  if [ -z "$cmd" ]; then RESULT+=("$name: not needed"); continue; fi
  if [ "$FAILED" = 1 ]; then RESULT+=("$name: not run (an earlier suite failed)"); continue; fi
  if [ "${cmd/$KCW/}" != "$cmd" ]; then
    if [ -z "$KC" ]; then RESULT+=("$name: not run (needs --kirocrew <checkout>)"); MISSING=1; continue; fi
    cmd=${cmd//$KCW/$KC}
  fi
  # The printed line needs bash 4 (`mapfile`); macOS's /bin/bash is 3.2, so the run reads the ids
  # with a loop, one argument per line as before.
  [ "${cmd#mapfile }" = "$cmd" ] ||
    cmd='IDS=(); while IFS= read -r l; do IDS+=("$l"); done < .selected/test.txt; python3 -m pytest -q "${IDS[@]}"'
  echo
  echo "selected-tests: running $name"
  start=$SECONDS
  if (cd "$ROOT" && bash -c "$cmd"); then
    RESULT+=("$name: passed ($((SECONDS - start)) s)")
  else
    RESULT+=("$name: failed ($((SECONDS - start)) s)"); FAILED=1
  fi
done
echo
printf '%s\n' "${RESULT[@]}"
[ "$FAILED" = 1 ] && exit 1
[ "$MISSING" = 1 ] && exit 3
exit 0
