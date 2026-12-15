#!/bin/bash
# Build the Issue Radar EE release: ONE zip that installs on a stock Kiro Crew.
#
#   bash tools/build-release.sh [--ref <rev>] [--out <dir>]
#
#   --ref      the commit of this repository to build (default HEAD). The build
#              uses `git archive` of it, so uncommitted changes never get in.
#   --out      where the zip and the wheel go (default ./release).
#
# The built UI and core-versions come from the commit (#410): tools/build-ui.sh writes
# them, and CI's ee-ui-dist (.gitlab/checks.yml, #417) keeps them equal to a build of
# their sources. Nothing is built with node. A Kiro Crew clone as the first argument
# and --website <dir> are accepted, and not read.
#
# Needs: git, uv, zip, shasum or sha256sum. Network: PyPI (setuptools, PyJWT).
#
# Output in --out:
#   issue-radar-ee-<version>.zip                    what users install (INSTALL.md)
#   kirocrew_ee-<version>-py3-none-any.whl          the package, for development venvs
#   SHA256SUMS
#
# The zip holds one directory, issue-radar-ee-<version>/:
#   INSTALL.md, install.sh, COMMIT (the source commit), carrier (#282: the command
#     `install.sh factory` puts in ~/.local/bin)
#   examples/             issue-radar-ee.yaml and secrets.example.yaml for ee-config
#   app/issue-radar-ee/   what `kirocrew app install` copies into the data home:
#     app.json, backend/  the wrapper the gateway loads
#     ui/dist/            the commit's built UI, app/issue-radar-ee/ui/dist/ (the
#                         host serves /apps/<name>/ui/<entry> from <app>/ui/)
#     assets/, ui/icons/  the app's icons (#736; tools/app_icons.py makes them)
#     vendor/             kirocrew_ee and PyJWT (see "vendor/" below)
#     bin/ee-shim         the role shim the app installs at start (#6, #40)
#     bin/ee-config       config plan/apply/export (#43)
#     core-patches/core-versions  the commit's: the version tags of the CORE commit,
#                             one a line, the release's own (0.12.1) first: the cores
#                             install.sh takes this bundle for
#     core-patches/kc<core>/  the core patch, when the repository has one for the
#                             CORE release (none for 0.12.1); install.sh and
#                             GET /setup/check read it
#     MANIFEST.sha256     sha256 of every other file in app/issue-radar-ee/
#
# vendor/: kirocrew_ee itself and PyJWT==2.15.0 (tools/release-requirements.txt,
# hash-checked), both pure Python, so one zip serves macOS and Linux. Not vendored:
#   - PyYAML and cryptography: in every stock core (install_requires of v0.12.0),
#     and both are compiled, so a copy would make the zip platform-specific;
#   - boto3: only the optional aws-secretsmanager credential source needs it,
#     and boto3 + botocore are about 100 MB unpacked. INSTALL.md says how to add it.
# vendor/ is appended to sys.path (backend/_vendor.py), so a package the core
# itself ships always wins over the bundled copy.
#
# Release: build from the release tag, e.g. after `git tag v0.1.0` on release/0.1:
#   bash tools/build-release.sh --ref v0.1.0
set -euo pipefail

HERE=$(cd "$(dirname "$0")/.." && pwd)
die() { echo "build-release: $*" >&2; exit 1; }
usage() { sed -n 2,15p "$0" | sed 's/^# \{0,1\}//'; exit 2; }

REF=HEAD OUT=$PWD/release
# The Kiro Crew clone older callers name first (CI's ee-bundle): not read any more.
case "${1:-}" in ""|-*) ;; *) shift ;; esac
while [ $# -gt 0 ]; do
  case "$1" in
    --ref) REF=${2:?}; shift 2 ;;
    # Absolute at once (#241): the zip is written from inside the stage folder, where a
    # relative --out (CI's `--out dist/ee`) names nothing.
    --out) OUT=${2:?}; case "$OUT" in /*) ;; *) OUT=$PWD/$OUT ;; esac; shift 2 ;;
    --website) : "${2:?}"; shift 2 ;;   # not read any more, as the clone
    -h|--help) usage ;;
    *) echo "unknown argument: $1" >&2; usage ;;
  esac
done
for t in git uv zip; do command -v "$t" >/dev/null || die "$t is required"; done
sha256() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }

REV=$(git -C "$HERE" rev-parse --verify "$REF^{commit}") || die "no commit $REF"
WORK=$(mktemp -d "${TMPDIR:-/tmp}/ir-ee-release.XXXXXX")
trap 'rm -rf "$WORK"' EXIT

echo "== source $REV"
mkdir "$WORK/src"
git -C "$HERE" archive "$REV" | tar -x -C "$WORK/src"
SRC=$WORK/src
VERSION=$(sed -n 's/^version = "\(.*\)"$/\1/p' "$SRC/pyproject.toml")
CORE_REV=$(tr -d '[:space:]' < "$SRC/CORE")
# The core the commit's UI is built for: the first line of its core-versions, which
# tools/build-ui.sh writes from the tags of the CORE commit.
REBUILD="bash apps/issue-radar-ee/tools/build-ui.sh <Kiro Crew clone>, then commit"
VERSIONS=$SRC/core-patches/core-versions
[ -s "$VERSIONS" ] || die "commit $REV has no core-patches/core-versions ($REBUILD)"
CORE_VER=$(head -1 "$VERSIONS" | tr -d '[:space:]')
[[ $CORE_VER =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] ||
  die "the first line of core-patches/core-versions is not a release X.Y.Z: $CORE_VER"
TAG=v$CORE_VER
# The version names the core: 0.1.0+kc0.12.1. app.json carries the release part.
[ "${VERSION#*+kc}" = "$CORE_VER" ] || die "pyproject version $VERSION does not end in +kc$CORE_VER (CORE is $TAG)"
APP_VER=$(sed -n 's/^ *"version": *"\([^"]*\)".*/\1/p' "$SRC/app/issue-radar-ee/app.json" | head -1)
[ "$APP_VER" = "${VERSION%%+*}" ] || die "app.json version $APP_VER differs from ${VERSION%%+*}"
echo "version $VERSION, core $TAG ($CORE_REV)"

NAME=issue-radar-ee-$VERSION
STAGE=$WORK/stage/$NAME
APP=$STAGE/app/issue-radar-ee
mkdir -p "$APP/bin" "$APP/core-patches" "$OUT"

# Every time stamp in the build is the commit's, so two builds of one commit give
# the same zip, byte for byte (zip entries in sorted order, fixed modes, UTC).
EPOCH=$(git -C "$HERE" log -1 --format=%ct "$REV")
export SOURCE_DATE_EPOCH=$EPOCH TZ=UTC
STAMP=$(date -u -r "$EPOCH" +%Y%m%d%H%M.%S 2>/dev/null || date -u -d "@$EPOCH" +%Y%m%d%H%M.%S)

echo "== wheel"
# The build backend is pinned with a hash (tools/build-constraints.txt).
uv build -q --wheel --out-dir "$WORK/wheel" --build-constraints "$SRC/tools/build-constraints.txt" \
  --require-hashes "$SRC"
WHEEL=$(ls "$WORK/wheel"/kirocrew_ee-*.whl)

echo "== vendor/"
uv pip install -q --target "$APP/vendor" --no-deps --python 3.12 --require-hashes \
  -r "$SRC/tools/release-requirements.txt"
uv pip install -q --target "$APP/vendor" --no-deps --python 3.12 "$WHEEL"
rm -rf "$APP/vendor/bin"
# What the installer records about this one build (the temp wheel's path, a cache
# time stamp) is not part of the package: drop it, and its lines in RECORD.
for d in "$APP"/vendor/*.dist-info; do
  for f in direct_url.json uv_cache.json INSTALLER REQUESTED; do
    rm -f "$d/$f"
    [ ! -f "$d/RECORD" ] || grep -v "^$(basename "$d")/$f," "$d/RECORD" > "$d/RECORD.new" || true
    [ ! -f "$d/RECORD.new" ] || mv "$d/RECORD.new" "$d/RECORD"
  done
done
find "$APP/vendor" -name __pycache__ -type d -prune -exec rm -rf {} +
# Pure Python only: a compiled file would tie the zip to one platform.
! find "$APP/vendor" -type f \( -name '*.so' -o -name '*.dylib' -o -name '*.pyd' \) | grep -q . ||
  die "vendor/ has compiled files"

echo "== UI (the commit's, built for $TAG)"
[ -f "$SRC/app/issue-radar-ee/ui/dist/index.mjs" ] ||
  die "commit $REV has no built UI app/issue-radar-ee/ui/dist/ ($REBUILD)"
mkdir -p "$APP/ui"
cp -R "$SRC/app/issue-radar-ee/ui/dist" "$APP/ui/dist"
# The gateway serves an app UI file only up to 8 MiB (vite.ee.config.ts).
BIG=$(find "$APP/ui/dist" -type f -size +8M)
[ -z "$BIG" ] || die "UI files over 8 MiB: $BIG"

echo "== bundle"
cp "$SRC/install.sh" "$SRC/INSTALL.md" "$SRC/carrier" "$STAGE/"
mkdir "$STAGE/examples"
cp "$SRC/docs/examples/issue-radar-ee.yaml" "$SRC/docs/examples/secrets.example.yaml" "$STAGE/examples/"
cp "$SRC/app/issue-radar-ee/app.json" "$APP/"
cp -R "$SRC/app/issue-radar-ee/backend" "$APP/backend"
# #736: the icons app.json names (iconPath, iconPathDark, the first page's iconInactiveUrl).
cp -R "$SRC/app/issue-radar-ee/assets" "$APP/assets"
cp -R "$SRC/app/issue-radar-ee/ui/icons" "$APP/ui/icons"
cp "$SRC/bin/ee-shim" "$SRC/bin/ee-config" "$APP/bin/"
chmod 0755 "$STAGE/install.sh" "$STAGE/carrier" "$APP/bin/ee-shim" "$APP/bin/ee-config"
# The core patch is optional (crews use ee-crew without it): shipped when there
# is one for this release.
if [ -f "$SRC/core-patches/kc$CORE_VER/manifest.json" ]; then
  cp -R "$SRC/core-patches/kc$CORE_VER" "$APP/core-patches/kc$CORE_VER"
else
  echo "no core patch for $TAG in this commit: the bundle ships none"
fi
# Every version tag of the CORE commit, the release's own first (0.12.0, then
# 0.12.0-rc.10 when both name one commit): install.sh reads the first line as the
# core this bundle is built for and accepts the others as the same core.
cp "$VERSIONS" "$APP/core-patches/core-versions"
# ee-tracker (the Redmine CLI for crews, T15) is one more name of bin/ee-shim; the
# app links it at start. Its module must be in vendor/, or Redmine-tracked crews
# have no way to their issues. Whether it RUNS needs the core's interpreter, so
# the e2e install checks that (testenv/e2e/install-gw.sh).
echo "== shim check"
[ -f "$APP/vendor/kirocrew_ee/issue_radar/backend/ee_tracker.py" ] || die "vendor/ lacks ee_tracker.py"
grep -q '^TRACKER = "ee-tracker"' "$APP/vendor/kirocrew_ee/issue_radar/backend/ee_shim.py" || die "ee_shim.py does not install ee-tracker"
find "$STAGE" -name __pycache__ -type d -prune -exec rm -rf {} +
(cd "$APP" && find . -type f ! -name MANIFEST.sha256 | sed 's#^\./##' | LC_ALL=C sort |
  while IFS= read -r f; do sha256 "$f"; done > MANIFEST.sha256)
printf '%s\n' "$REV" > "$STAGE/COMMIT"

ZIP=$OUT/$NAME.zip
rm -f "$ZIP"
# No links in the zip: zip would store a link's target, which could be any file.
LINKS=$(find "$STAGE" -type l)
[ -z "$LINKS" ] || die "symbolic links in the bundle: $LINKS"
chmod -R u=rwX,go=rX "$WORK/stage"
chmod 0755 "$STAGE/install.sh" "$STAGE/carrier" "$APP/bin/ee-shim" "$APP/bin/ee-config"
find "$WORK/stage" -exec touch -h -t "$STAMP" {} +
(cd "$WORK/stage" && find "$NAME" | LC_ALL=C sort | zip -qXy -D "$ZIP" -@)
cp "$WHEEL" "$OUT/"
(cd "$OUT" && sha256 "$NAME.zip" "$(basename "$WHEEL")" > SHA256SUMS)

echo
echo "built from $REV:"
(cd "$OUT" && ls -l "$NAME.zip" "$(basename "$WHEEL")" | awk '{print "  " $5 " bytes  " $NF}')
sed 's/^/  sha256 /' "$OUT/SHA256SUMS"
