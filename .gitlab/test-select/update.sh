#!/bin/bash
# The test-map job (#98, #117), on the default branch after a merge: updates the branch's map.
# #720: also on a push to a feature branch (feature/*), which keeps a map of its own.
#
#   bash .gitlab/test-select/update.sh
#
# map_update.py plan says, per job, which tests the diff since the map's commit affects; only
# those run, with a coverage context per test (record.sh); map_update.py splice merges their
# rows into the map, which is uploaded where merge requests read it. With no map (or
# TEST_MAP_FULL=1) both jobs run in full and the map is built from scratch.
set -euo pipefail
OUT=test-map
SEL=.gitlab/test-select
mkdir -p "$OUT"
python3 "$SEL/map_update.py" plan --out-dir "$OUT"
mode() { tr -d '[:space:]' < "$OUT/$1.mode"; }
DATA=()

case "$(mode test)" in
  none) ;;
  *) python3 -I -m pip install -q --require-hashes -r factory/requirements-ci.txt   # pytest-cov (#622)
     python3 -I -m pip install -q -r requirements-dev.txt
     rc=0
     if [ "$(mode test)" = ids ]; then
       mapfile -t IDS < "$OUT/test.ids"
       bash "$SEL/record.sh" python3 "$OUT/test.coverage" . pytest -q "${IDS[@]}" || rc=$?
       if [ "$rc" = 4 ]; then
         echo "test-map: the plan names a test the suite does not have: the test job in full"
         echo all > "$OUT/test.mode"
       fi
     fi
     if [ "$(mode test)" = all ]; then
       rc=0; bash "$SEL/record.sh" python3 "$OUT/test.coverage" . pytest -q tests apps/factory-costs/tests || rc=$?
     fi
     [ "$rc" = 0 ] || exit "$rc"
     DATA+=("test=$OUT/test.coverage") ;;
esac

if [ "$(mode backend)" != none ]; then
  apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq lsof jq >/dev/null
  python3 -I -m pip install -q --require-hashes -r factory/requirements-ci.txt   # uv (#622)
  # Not as root: see ee-backend in .gitlab-ci.yml.
  id ee >/dev/null 2>&1 || useradd -m ee
  chown -R ee "$CI_PROJECT_DIR"
  if [ "$(mode backend)" = ids ]; then export EE_TEST_IDS="$PWD/$OUT/backend.ids"; fi
  # run-tests.sh runs all of test/eefork itself when an id is unknown (exit 4).
  # shellcheck disable=SC2016  # expanded by the inner shell
  runuser -u ee -- bash -euo pipefail -c '
    KC="$(mktemp -d)"
    git clone -q --filter=blob:none https://github.com/kirodotdev/KiroCrew.git "$KC/clone"
    bash apps/issue-radar-ee/tools/stock-core.sh "$KC/clone" "$KC/core"
    EE_SKIP_INSTALL_TESTS=1 bash .gitlab/test-select/record.sh "$KC/core/.venv/bin/python" \
      test-map/backend.coverage . bash apps/issue-radar-ee/run-tests.sh "$KC/core"'
  # Back to this user: git refuses a repository another user owns, and splice runs git.
  chown -R "$(id -u)" "$CI_PROJECT_DIR"
  DATA+=("backend=$OUT/backend.coverage")
fi

if [ "${#DATA[@]}" -gt 0 ]; then python3 -I -m pip install -q --require-hashes -r factory/requirements-ci.txt; fi
python3 "$SEL/map_update.py" splice --out-dir "$OUT" --commit HEAD "${DATA[@]}"
[ -f "$OUT/map.json.gz" ] || exit 0
# Where a merge request's job reads it: a job token reaches the package registry, not the job
# artifacts of another pipeline. Uploaded as map-<pipeline id>.json.gz, and only by a push
# pipeline of the branch (the default branch, or a feature branch for its own map, #720):
# readers take a map only from such a pipeline, started by a person in `humans` or the merger
# (.gitlab/ee-ui/trusted.py, #136).
# put() itself, not trusted.py's CLI (which goes on without the file): a failed upload fails the job.
python3 -c 'import sys; sys.path.insert(0, ".gitlab/ee-ui"); import trusted as t
sys.exit(t.put(t.Registry(branch=sys.argv[1]), "test-map", t.version_of(sys.argv[1]), "map", sys.argv[2]))' "$CI_COMMIT_BRANCH" "$OUT/map.json.gz"
