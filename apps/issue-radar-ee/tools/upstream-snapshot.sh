#!/bin/bash
# Write the built-in Issue Radar of one Kiro Crew commit, renamed into the app
# `issue-radar-ee`, into a directory laid out like this repo.
#
#   bash tools/upstream-snapshot.sh <Kiro Crew git dir> <commit> <out dir>
#
# Only reads the Kiro Crew repo (`git archive`); never checks anything out there.
# The out dir gets: src/kirocrew_ee/issue_radar, tests/{inpkg,up,core-coupled},
# tests/upstream-list.txt, ui/issue-radar-ee. EE-only files are not produced: they
# exist only in this repo.
#
# Rename rules were checked byte for byte against the first fork (67/67 backend
# files reproduce e8b5e58 from upstream 2e648a709).
set -euo pipefail
KC=$(cd "$1" && pwd); REV=$2; OUT=$3
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
SRC=$(mktemp -d); trap 'rm -rf "$SRC"' EXIT

# Tests that pin the core itself; kept apart, run against a patched core only.
CORE_COUPLED="test_install_receipt test_issue_radar_crew_mcp_tools test_issue_radar_facades \
test_issue_radar_http_routes_surface test_issue_radar_investigation_tool test_mcp_core_more_coverage"
EXTRA="test_gitlab_client_boundaries test_github_runner test_gitlab_client_coverage \
test_chat_follow_default_slot_kinds test_provider_cli_invoked_name test_mcp_core_more_coverage \
test_install_receipt test_auto_research"

PATHS=(src/kiro_crew/apps/builtins/issue_radar website/src/apps/issue-radar
       ':(glob)test/test_issue_radar_*.py' ':(glob)test/issue_radar_*_helpers.py')
for e in $EXTRA; do git -C "$KC" cat-file -e "$REV:test/$e.py" 2>/dev/null && PATHS+=("test/$e.py"); done
git -C "$KC" archive "$REV" -- "${PATHS[@]}" | tar -x -C "$SRC"
APP_SRC=$SRC/src/kiro_crew/apps/builtins/issue_radar
UI_SRC=$SRC/website/src/apps/issue-radar
[ -d "$APP_SRC" ] && [ -d "$UI_SRC" ] || { echo "no Issue Radar at $REV" >&2; exit 1; }

ren_py() {
  perl -pe '
    s#kiro_crew\.apps\.builtins\.issue_radar#kirocrew_ee.issue_radar#g;
    s#kiro_crew/apps/builtins/issue_radar#kirocrew_ee/issue_radar#g;
    s#apps/issue-radar(?!-)#apps/issue-radar-ee#g;
    s#"issue-radar"#"issue-radar-ee"#g;
    s#`issue-radar\.#`issue-radar-ee.#g;
  '
}
# Tests run inside a Kiro Crew checkout's test/eefork/ (they need the core harness).
ren_test() {
  ren_py | perl -pe '
    s#^from (?:test\.)?issue_radar_(\w+)_helpers import#from test.eefork.ee_issue_radar_$1_helpers import#;
    s#^from (?:test\.)?test_issue_radar_(\w+) import#from test.eefork.test_issue_radar_$1 import#;
    s#"issue-radar\.#"issue-radar-ee.#g;
    s#"app:issue-radar"#"app:issue-radar-ee"#g;
    s#\x27issue-radar\x27#\x27issue-radar-ee\x27#g;
  '
}
ren_ui() {
  perl -pe '
    s#apps/issue-radar(?!-)#apps/issue-radar-ee#g;
    s#\[\x27issue-radar\x27#[\x27issue-radar-ee\x27#g;
    s#^(\s*)\x27issue-radar\x27,#$1\x27issue-radar-ee\x27,#;
  '
}
is_text() { case "$1" in *.png|*.jpg|*.gif|*.webp|*.ico|*.woff*) return 1;; esac; return 0; }

# backend
DST=$OUT/src/kirocrew_ee/issue_radar; mkdir -p "$DST"
( cd "$APP_SRC" && find . -type f ! -path './tests/*' ! -name '*.pyc' ! -path '*/__pycache__/*' ) | while read -r f; do
  mkdir -p "$DST/$(dirname "$f")"
  if is_text "$f"; then ren_py < "$APP_SRC/$f" > "$DST/$f"; else cp "$APP_SRC/$f" "$DST/$f"; fi
done

# tests
mkdir -p "$OUT/tests/inpkg" "$OUT/tests/up" "$OUT/tests/core-coupled"
touch "$OUT/tests/inpkg/__init__.py"
for f in "$APP_SRC"/tests/*.py; do
  [ -f "$f" ] || continue
  b=$(basename "$f")
  [ "$b" = __init__.py ] || ren_test < "$f" > "$OUT/tests/inpkg/$b"
done
: > "$OUT/tests/upstream-list.txt"
for f in "$SRC"/test/test_issue_radar_*.py $(for e in $EXTRA; do echo "$SRC/test/$e.py"; done); do
  [ -f "$f" ] || continue
  b=$(basename "$f" .py); dir=up
  for c in $CORE_COUPLED; do [ "$b" = "$c" ] && dir=core-coupled; done
  ren_test < "$f" > "$OUT/tests/$dir/$b.py"
  echo "test/$b.py" >> "$OUT/tests/upstream-list.txt"
done
for f in "$SRC"/test/issue_radar_*_helpers.py; do
  [ -f "$f" ] && ren_test < "$f" > "$OUT/tests/up/ee_$(basename "$f")"
done

# frontend (tests stay upstream; ui/port-tests.sh ports them)
UI=$OUT/ui/issue-radar-ee; mkdir -p "$UI"
( cd "$UI_SRC" && find . -type f ! -name '*.test.ts' ! -name '*.test.tsx' ) | while read -r f; do
  mkdir -p "$UI/$(dirname "$f")"
  if is_text "$f"; then ren_ui < "$UI_SRC/$f" > "$UI/$f"; else cp "$UI_SRC/$f" "$UI/$f"; fi
done
