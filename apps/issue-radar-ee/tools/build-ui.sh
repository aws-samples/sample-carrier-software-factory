#!/bin/bash
# Build the Issue Radar EE UI and write it into the working copy (#409, step 1 of the
# amendment of docs/designs/carrier-by-uv.md). The one command that rebuilds the
# committed built UI:
#
#   bash apps/issue-radar-ee/tools/build-ui.sh <Kiro Crew git dir> [--website <dir>] [--out <dir>]
#
#   <Kiro Crew git dir>  a clone of kirodotdev/KiroCrew that has the commit named in CORE
#                        and its tags (git fetch --tags).
#   --website  a website/ directory of that commit with node_modules (npm ci) already
#              there; saves the ~860 MB npm ci. Without it, a throwaway worktree of the
#              CORE commit is made and npm ci runs in it.
#   --out      the folder written into, laid out as apps/issue-radar-ee/ (default: this
#              working copy's apps/issue-radar-ee/). Writes:
#                <out>/app/issue-radar-ee/ui/dist/       the built UI (replaced as a whole)
#                <out>/core-patches/core-versions        the version tags of the CORE commit,
#                                                        the release's own first
#
# The UI is built from the files of the working copy (ui/issue-radar-ee/, ui/vite.ee.config.ts,
# CORE), committed or not, inside website/ of the CORE commit, exactly as
# tools/build-release.sh builds it. Compare a build with the commit:
#   python3 apps/issue-radar-ee/tools/compare_ui.py <committed folder> <rebuilt folder>
#
# Needs: git, node/npm (>= 22.12). Network: npm (without --website).
set -euo pipefail

HERE=$(cd "$(dirname "$0")/.." && pwd)
die() { echo "build-ui: $*" >&2; exit 1; }
usage() { sed -n 2,24p "$0" | sed 's/^# \{0,1\}//'; exit 2; }

[ $# -ge 1 ] || usage
case "$1" in -h|--help) usage ;; esac
KC=$(cd "$1" 2>/dev/null && pwd) || die "no Kiro Crew git dir $1"; shift
OUT=$HERE WEBSITE=""
while [ $# -gt 0 ]; do
  case "$1" in
    --website) WEBSITE=$(cd "${2:?}" && pwd); shift 2 ;;
    --out) mkdir -p "${2:?}"; OUT=$(cd "$2" && pwd); shift 2 ;;
    -h|--help) usage ;;
    *) echo "unknown argument: $1" >&2; usage ;;
  esac
done
for t in git node npm npx; do command -v "$t" >/dev/null || die "$t is required"; done
git -C "$KC" rev-parse --git-dir >/dev/null 2>&1 || die "$KC is not a git checkout"

CORE_REV=$(tr -d '[:space:]' < "$HERE/CORE")
git -C "$KC" cat-file -e "$CORE_REV^{commit}" 2>/dev/null ||
  die "CORE $CORE_REV is not in $KC (git -C $KC fetch origin $CORE_REV --tags)"
TAGS=$(git -C "$KC" tag --points-at "$CORE_REV")
TAG=$(grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' <<<"$TAGS" || true)
[ -n "$TAG" ] && [ "$(wc -l <<<"$TAG")" -eq 1 ] ||
  die "CORE $CORE_REV is not exactly one release tag vX.Y.Z in $KC (git -C $KC fetch --tags?)"
CORE_VER=${TAG#v}

WORK=$(mktemp -d "${TMPDIR:-/tmp}/ir-ee-ui.XXXXXX")
KCWT="" STAGED=""
cleanup() {
  # The fork staged into a --website for the build comes out again, also on an
  # interrupted build.
  [ -z "$STAGED" ] || rm -rf "$STAGED/src/apps/issue-radar-ee" "$STAGED/vite.ee.config.ts"
  [ -z "$KCWT" ] || git -C "$KC" worktree remove --force "$KCWT" 2>/dev/null || true
  rm -rf "$WORK"
}
trap cleanup EXIT

echo "== UI (website/ of $TAG)"
if [ -z "$WEBSITE" ]; then
  KCWT=$WORK/kc
  git -C "$KC" worktree add -q --detach "$KCWT" "$CORE_REV"
  WEBSITE=$KCWT/website
  (cd "$WEBSITE" && npm ci --no-audit --no-fund --loglevel=error > "$WORK/npm-ci.log" 2>&1) ||
    { tail -30 "$WORK/npm-ci.log"; die "npm ci failed"; }
fi
[ -d "$WEBSITE/node_modules" ] && [ -f "$WEBSITE/vite.config.ts" ] || die "$WEBSITE is not a website/ with npm ci done"
# The bundle takes the host modules from this website, so it must be the CORE commit's.
WEB_REV=$(git -C "$WEBSITE" rev-parse HEAD 2>/dev/null || true)
[ "$WEB_REV" = "$CORE_REV" ] || die "$WEBSITE is not in a checkout of $TAG (HEAD ${WEB_REV:-none})"
STAGED=$WEBSITE
rm -rf "$WEBSITE/src/apps/issue-radar-ee"
cp -R "$HERE/ui/issue-radar-ee" "$WEBSITE/src/apps/issue-radar-ee"
cp "$HERE/ui/vite.ee.config.ts" "$WEBSITE/vite.ee.config.ts"
# Every catalog key the frontend reads must have a text in THIS release's catalog or in
# the fork's own English: a key in neither is shown as the key itself.
node "$HERE/tools/check-ui-keys.mjs" "$WEBSITE" "$HERE/ui/issue-radar-ee" > "$WORK/ui-keys.log" 2>&1 ||
  { cat "$WORK/ui-keys.log" >&2; die "the UI key check failed for $TAG (above); a key without a text needs English in ui/issue-radar-ee/ee/forkEnglish.json"; }
# A run that checked nothing must not pass: the check says how much it read.
grep -q '^ui keys: [1-9][0-9]* references' "$WORK/ui-keys.log" ||
  { cat "$WORK/ui-keys.log" >&2; die "the UI key check did not run"; }
DIST=$WORK/dist
rc=0
(cd "$WEBSITE" && KIROCREW_EE_OUT="$DIST" npx vite build -c vite.ee.config.ts > "$WORK/ui.log" 2>&1) || rc=$?
rm -rf "$WEBSITE/src/apps/issue-radar-ee" "$WEBSITE/vite.ee.config.ts"
STAGED=""
[ "$rc" = 0 ] || { sed 's/\x1b\[[0-9;]*m//g' "$WORK/ui.log" | grep -E 'Error|MISSING' | head -20; die "UI build failed"; }
# The gateway serves an app UI file only up to 8 MiB (vite.ee.config.ts).
BIG=$(find "$DIST" -type f -size +8M)
[ -z "$BIG" ] || die "UI files over 8 MiB: $BIG"

# Written only after the build passed, so a failed build leaves the folder as it was.
mkdir -p "$OUT/app/issue-radar-ee/ui" "$OUT/core-patches"
rm -rf "$OUT/app/issue-radar-ee/ui/dist"
cp -R "$DIST" "$OUT/app/issue-radar-ee/ui/dist"
# Every version tag of the CORE commit, the release's own first (0.12.0, then 0.12.0-rc.10
# when both name one commit): install.sh reads the first line as the core the bundle is
# built for and accepts the others as the same core.
{ echo "$CORE_VER"
  sed -n 's/^v\([0-9][0-9.]*[0-9a-z.-]*\)$/\1/p' <<<"$TAGS" | grep -vxF "$CORE_VER" || true
} > "$OUT/core-patches/core-versions"

echo "wrote $OUT/app/issue-radar-ee/ui/dist ($(find "$OUT/app/issue-radar-ee/ui/dist" -type f | wc -l | tr -d ' ') files) and $OUT/core-patches/core-versions (core $TAG, node $(node --version))"
