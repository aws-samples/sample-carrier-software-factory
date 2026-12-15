#!/bin/bash
# One suite with a coverage context per test, for the test-to-code map (#98, `test-map` job).
#
#   bash .gitlab/test-select/record.sh <python> <data file> <cwd> pytest <pytest args...>
#   bash .gitlab/test-select/record.sh <python> <data file> <cwd> <command...>
#
# <python> runs the tests and must have pytest-cov. The first form runs `<python> -m pytest`
# with the coverage options; the second runs the command with them in EE_COV_ARGS (EE's
# run-tests.sh takes them there). Scripts a test runs in a separate process are measured too:
# a .pth file in <python>'s site-packages starts coverage in every new process of that Python
# while COVERAGE_PROCESS_START names the config, and covctx.py tells them which test runs. The
# suite's own result does not matter here (its plain job reports it); the data file does. Exit 4
# (pytest's usage error: a node id the suite does not have) is the caller's: record exits 4.
set -uo pipefail
PY=$1; DATA=$2; CWD=$3; shift 3
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
WORK=$(mktemp -d)
cat > "$WORK/covrc" <<EOF
[run]
source = $ROOT
data_file = $WORK/data/.coverage
parallel = True
context = \${COV_TEST_ID}
EOF
mkdir -p "$WORK/data" "$(dirname "$DATA")"
DATA=$(cd "$(dirname "$DATA")" && pwd)/$(basename "$DATA")
SITE=$("$PY" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
echo 'import os, coverage; os.environ.get("COVERAGE_PROCESS_START") and coverage.process_startup()' \
  > "$SITE/zz-test-map-subprocess.pth"
COVARGS="-p covctx --cov --cov-config=$WORK/covrc --cov-context=test --cov-report="
export COVERAGE_PROCESS_START="$WORK/covrc"
export PYTHONPATH="$HERE${PYTHONPATH:+:$PYTHONPATH}"
if [ "$1" = pytest ]; then
  shift
  # shellcheck disable=SC2086  # COVARGS is a list of options with no spaces inside
  cmd=("$PY" -m pytest "$@" $COVARGS)
else
  cmd=("$@")
  export EE_COV_ARGS="$COVARGS"
fi
S=$SECONDS
(cd "$CWD" && "${cmd[@]}")
rc=$?
echo "record: tests exit $rc in $((SECONDS - S)) s"
unset COVERAGE_PROCESS_START
rm -f "$SITE/zz-test-map-subprocess.pth"
[ "$rc" != 4 ] || exit 4
# pytest-cov combines what it finds; anything a subprocess left after that, combine here.
if ls "$WORK"/data/.coverage.* >/dev/null 2>&1; then
  "$PY" -m coverage combine -q --append --rcfile="$WORK/covrc" "$WORK/data" || true
fi
[ -f "$WORK/data/.coverage" ] || { echo "record: no combined coverage data"; ls -a "$WORK/data"; exit 1; }
cp "$WORK/data/.coverage" "$DATA"
echo "record: $DATA"
