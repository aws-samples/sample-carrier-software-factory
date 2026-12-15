#!/bin/bash
# Prepare a test core for the supported stock Kiro Crew release named in CORE:
# a detached worktree of that tag, with this repo's core patch for it applied when
# core-patches/ has one (none has since #644: core-patches/kc<version>/), and a uv
# venv with the core's dev group and this repo installed editable.
#
# Another release: STOCK_REV=<tag>.
#
#   bash tools/stock-core.sh <Kiro Crew git dir> <new dir>
#   bash run-tests.sh <new dir>
#
# The patch goes in the way install.sh puts it into an installed core: `patch -p0`
# from the directory that holds kiro_crew/ (here the worktree's src/), then every
# touched file is checked against the `after` hash in the patch's manifest.json.
# If a step fails, remove the half-built core with `git -C <clone> worktree remove
# --force <new dir>`.
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
KC=$(cd "$1" && pwd); DIR=$2
[ ! -e "$DIR" ] || { echo "$DIR already exists" >&2; exit 2; }
REV=${STOCK_REV:-$(tr -d '[:space:]' < "$HERE/CORE")}
# The release tag itself (v0.12.0), not another tag of the same commit (v0.12.0-rc.10).
TAG=$(git -C "$KC" tag --points-at "$REV" | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | head -1) || true
[ -n "$TAG" ] || { echo "$REV is not a release tag vX.Y.Z in $KC (git fetch --tags?)" >&2; exit 2; }
PDIR=$HERE/core-patches/kc${TAG#v}

git -C "$KC" worktree add -q --detach "$DIR" "$REV"
if [ -f "$PDIR/manifest.json" ]; then
for p in "$PDIR"/*.patch; do
  patch -p0 --forward --batch -s -d "$DIR/src" < "$p"
done
uv run --no-project python - "$PDIR/manifest.json" "$DIR/src" <<'PY'
import hashlib, json, pathlib, sys
files = json.loads(pathlib.Path(sys.argv[1]).read_text())["files"]
bad = [f for f, h in files.items()
       if hashlib.sha256((pathlib.Path(sys.argv[2]) / f).read_bytes()).hexdigest() != h["after"]]
if bad:
    sys.exit("patched files do not match manifest.json: " + ", ".join(bad))
PY
else
  echo "no core patch for $TAG in $PDIR: the test core is the plain release"
fi
cd "$DIR"
uv venv -q --python 3.12 .venv
uv pip install -q --python .venv/bin/python -e . --group dev -e "$HERE"
echo "test core for $TAG ready: bash run-tests.sh $DIR"
