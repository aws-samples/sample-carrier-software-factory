#!/bin/bash
# Run the app's backend tests inside a KiroCrew checkout that carries the core
# patch (core-patches/) and has this repo pip-installed in its venv.
#
#   bash run-tests.sh <KiroCrew checkout> [pytest args...]
#
# The tests need the core's test harness (test/conftest.py and friends), so they are
# staged into <checkout>/test/eefork/. core-coupled/ tests pin the core itself and
# are not run here. Then tests/install (install.sh), which needs no core; the
# pytest args apply to the first run only. EE_SKIP_INSTALL_TESTS=1 skips that
# second run (CI runs tests/install in its own job, ee-install).
set -euo pipefail
CORE=$(cd "$1" && pwd); shift
HERE=$(cd "$(dirname "$0")" && pwd)
STAGE=$CORE/test/eefork
rm -rf "$STAGE"; mkdir -p "$STAGE"; touch "$STAGE/__init__.py"
cp "$HERE"/tests/up/*.py "$HERE"/tests/ee/*.py "$STAGE/"
for f in "$HERE"/tests/inpkg/test_*.py; do cp "$f" "$STAGE/test_inpkg_${f##*/test_}"; done
SCRATCH=${KIROCREW_SCRATCH:-$(mktemp -d)}
mkdir -p "$SCRATCH/ee-home"
cd "$CORE"
# EE_TEST_IDS: a file of node ids (test/eefork/...), one per line, to run instead of the whole
# folder: a merge request's selection (#98, .gitlab/test-select/selection.py). The selection
# comes from the default branch's test map, so a branch behind it can lack a selected test.
# pytest then collects nothing: exit 4, or exit 5 (pytest 9 with this core's plugins: one missing
# id empties the whole selection, #221). Either way the whole folder runs, with one line why.
# EE_COV_ARGS: the coverage options instead of --no-cov (the test-map job).
TARGETS=(test/eefork)
if [ -n "${EE_TEST_IDS:-}" ]; then mapfile -t TARGETS < "$EE_TEST_IDS"; fi
read -r -a COV <<< "${EE_COV_ARGS:---no-cov}"
run_ee() {
  HOME="$SCRATCH/ee-home" KIROCREW_ISSUE_RADAR_APP=issue-radar-ee \
    .venv/bin/python -m pytest -q "${COV[@]}" -p no:cacheprovider -n 4 \
    --basetemp="$SCRATCH/ee-pyt" "$@"
}
rc=0; run_ee "${TARGETS[@]}" "$@" || rc=$?
if { [ "$rc" = 4 ] || [ "$rc" = 5 ]; } && [ -n "${EE_TEST_IDS:-}" ]; then
  echo "run-tests: the selected tests are not all on this head (its branch is behind the default branch, whose test map chose them): running all of test/eefork"
  rc=0; run_ee test/eefork "$@" || rc=$?
fi
[ "$rc" = 0 ] || exit "$rc"
# install.sh against a fake stock install: needs no core, only bash, patch and uv.
[ "${EE_SKIP_INSTALL_TESTS:-}" = 1 ] && exit 0
cd "$HERE"
uv run --no-project --with pytest python -m pytest -q -p no:cacheprovider \
  --basetemp="$SCRATCH/ee-pyt-install" tests/install
