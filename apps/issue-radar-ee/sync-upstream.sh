#!/bin/bash
# Bring an upstream Kiro Crew version of Issue Radar into this repo.
#
#   bash sync-upstream.sh <Kiro Crew git dir> <new commit>
#
# `UPSTREAM` holds the Kiro Crew commit this repo's code was last synced with.
# For every file the app shares with upstream, a three-way merge is done:
#   base   = upstream at UPSTREAM, renamed into issue-radar-ee
#   theirs = upstream at <new commit>, renamed the same way
#   ours   = the file in this repo (upstream + our changes)
# Files only we have (identity.py, the Redmine tracker, ...) are left alone.
#
# Where both sides changed the same lines, the file keeps conflict markers. The
# script then lists them in SYNC-REPORT.md, leaves UPSTREAM unchanged and exits 1;
# resolve them as docs/upstream-sync.md says. With no conflicts it writes the new
# commit to UPSTREAM and exits 0. Nothing is committed either way.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
KC=$(cd "$1" && pwd)
NEW=$(git -C "$KC" rev-parse --verify "$2^{commit}")
OLD=$(git -C "$KC" rev-parse --verify "$(tr -d '[:space:]' < "$HERE/UPSTREAM")^{commit}")
[ -z "$(git -C "$HERE" status --porcelain)" ] || { echo "commit or stash your changes first" >&2; exit 2; }

T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
bash "$HERE/tools/upstream-snapshot.sh" "$KC" "$OLD" "$T/base"
bash "$HERE/tools/upstream-snapshot.sh" "$KC" "$NEW" "$T/theirs"
: > "$T/empty"

REPORT=$HERE/SYNC-REPORT.md
{
  echo "# Upstream sync $(git -C "$KC" rev-parse --short=10 "$OLD") -> $(git -C "$KC" rev-parse --short=10 "$NEW")"
  echo
} > "$REPORT"
added=0; updated=0; deleted=0; conflicts=0; kept=0
note() { echo "- $1" >> "$REPORT"; }

cd "$T"
( cd base && find . -type f; cd ../theirs && find . -type f ) | sed 's#^\./##' | sort -u > "$T/files"
while read -r f; do
  [ "$f" = tests/upstream-list.txt ] && continue
  b=$T/base/$f; t=$T/theirs/$f; o=$HERE/$f
  if [ -f "$t" ] && [ -f "$b" ]; then
    cmp -s "$b" "$t" && continue                     # upstream did not touch it
    if [ ! -f "$o" ]; then note "\`$f\`: changed upstream, deleted here; left deleted"; kept=$((kept+1)); continue; fi
    if cmp -s "$o" "$b"; then cp "$t" "$o"; updated=$((updated+1)); continue; fi
    if ! grep -qI . "$o" 2>/dev/null; then note "\`$f\`: binary changed on both sides; kept ours"; conflicts=$((conflicts+1)); continue; fi
    if git merge-file -L ours -L base -L upstream "$o" "$b" "$t"; then updated=$((updated+1))
    else note "\`$f\`: CONFLICT"; conflicts=$((conflicts+1)); fi
  elif [ -f "$t" ]; then                              # new upstream
    if [ ! -f "$o" ]; then mkdir -p "$(dirname "$o")"; cp "$t" "$o"; added=$((added+1)); note "\`$f\`: added upstream"
    elif ! cmp -s "$o" "$t"; then
      git merge-file -L ours -L base -L upstream "$o" "$T/empty" "$t" || true
      note "\`$f\`: added upstream, and we already have a different file there: CONFLICT"; conflicts=$((conflicts+1))
    fi
  else                                                 # deleted upstream
    [ -f "$o" ] || continue
    if cmp -s "$o" "$b"; then rm "$o"; deleted=$((deleted+1)); note "\`$f\`: deleted upstream"
    else note "\`$f\`: deleted upstream but changed here; kept ours, decide"; conflicts=$((conflicts+1)); fi
  fi
done < "$T/files"
cp "$T/theirs/tests/upstream-list.txt" "$HERE/tests/upstream-list.txt"

{
  echo
  echo "Updated $updated, added $added, deleted $deleted, conflicts $conflicts, left as is $kept."
} >> "$REPORT"
cat "$REPORT"
if [ "$conflicts" -gt 0 ]; then
  echo "UPSTREAM not changed: resolve the conflicts (docs/upstream-sync.md), then write $NEW to UPSTREAM." >&2
  exit 1
fi
echo "$NEW" > "$HERE/UPSTREAM"
