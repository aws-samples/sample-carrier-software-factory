#!/bin/bash
# The test step of ui/port-tests.sh, run by it inside website/ after the staging (#118).
#
# EE_UI_SELECT (CI on a merge request, tools/ui_select.py): `all` or unset runs every test;
# `none` runs none; otherwise a file of staged paths: the tests whose imports reach them
# (`vitest related`) and every staged test that reads files or runs programs (its input is
# not in the import graph). An empty file runs every test; an unreadable one fails.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)

all() { exec npx vitest run -c vitest.ee.config.ts src/test/ee-*.test.ts src/test/ee-*.test.tsx src/test/eeown-*.test.tsx src/apps/issue-radar-ee; }

case "${EE_UI_SELECT:-all}" in
  all) all ;;
  none) echo "tests: the merge request changes nothing a UI test reads"; exit 0 ;;
esac
[ -r "$EE_UI_SELECT" ] || { echo "tests: cannot read the selection $EE_UI_SELECT" >&2; exit 2; }
rel=(); mapfile -t rel < <(grep -v '^$' "$EE_UI_SELECT")
[ "${#rel[@]}" -gt 0 ] || { echo "tests: the selection is empty: every test runs"; all; }
fs=$(python3 "$HERE/../tools/ui_select.py" fs-tests --website .) || { echo "tests: cannot list the tests that read files" >&2; exit 2; }
fsl=(); [ -z "$fs" ] || mapfile -t fsl <<<"$fs"
echo "tests: related to ${rel[*]}; and the ${#fsl[@]} tests that read files"
exec npx vitest related --run --passWithNoTests -c vitest.ee.config.ts "${rel[@]}" "${fsl[@]}"
