#!/bin/bash
# The Kiro Crew checkout the UI jobs work in (ee-ui, ee-ui-dist of .gitlab/checks.yml):
#
#   bash .gitlab/ee-ui/kc-checkout.sh <dir> [--keep]
#
# <dir> becomes a checkout of the commit in apps/issue-radar-ee/CORE that also holds the commit
# in apps/issue-radar-ee/UPSTREAM, and of them only website/ and src/kiro_crew/ (the website
# imports from it): 103 MB of git, not 326 (#118: the history took 1.5 min). A partial clone: a
# blob the sparse checkout lacks is fetched when something reads it. No tags are fetched.
#
# #133: the default branch keeps that .git in the package registry (`ee-ui-kc`, version: the two
# commits), so a merge request does not fetch it from GitHub again. From the registry only the
# objects and the shallow list are taken, and only as .gitlab/ee-ui/trusted.py takes a file;
# config and hooks are written here. A push pipeline of the default branch always fetches from
# GitHub, and with --keep it uploads the archive when the registry has none (ee-ui does).
set -euo pipefail

KC=${1:?usage: kc-checkout.sh <dir> [--keep]}; KEEP=${2:-}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
CORE="$(tr -d '[:space:]' < "$ROOT/apps/issue-radar-ee/CORE")"; UP="$(tr -d '[:space:]' < "$ROOT/apps/issue-radar-ee/UPSTREAM")"
TRUSTED="python3 $ROOT/.gitlab/ee-ui/trusted.py"
DEFAULT_PUSH=0; if [ "${CI_PIPELINE_SOURCE:-}" = push ] && [ "${CI_COMMIT_BRANCH:-}" = "${CI_DEFAULT_BRANCH:-}" ] && [ -z "${CI_COMMIT_TAG:-}" ]; then DEFAULT_PUSH=1; fi
KCV="${CORE:0:16}-${UP:0:16}"
kc_init() {
  rm -rf "$KC" && git init -q "$KC" && git -C "$KC" remote add origin https://github.com/kirodotdev/KiroCrew.git
  git -C "$KC" config remote.origin.promisor true && git -C "$KC" config remote.origin.partialclonefilter blob:none
  git -C "$KC" config gc.auto 0   # a restored pack is reachable from no ref: never prune it
  git -C "$KC" sparse-checkout set --no-cone /website/ /src/kiro_crew/ /pyproject.toml
}
kc_init
if [ "$DEFAULT_PUSH" = 0 ] && $TRUSTED get ee-ui-kc "$KCV" kc /tmp/kc.tar.gz \
    && tar -C "$KC/.git" -xzf /tmp/kc.tar.gz objects shallow \
    && git -C "$KC" -c advice.detachedHead=false checkout -f -q --detach "$CORE" && git -C "$KC" cat-file -e "$UP^{commit}"; then
  echo "kiro crew: from the package registry"
else
  kc_init
  git -C "$KC" -c gc.auto=0 fetch -q --depth=1 --no-tags --filter=blob:none origin "$CORE" "$UP"
  git -C "$KC" -c advice.detachedHead=false checkout -q --detach "$CORE"
  # port-tests.sh reads UPSTREAM's tests with `git show`: their blobs in one fetch, not one each.
  oids="$(git -C "$KC" ls-tree -r "$UP" -- website/src/test website/src/apps/issue-radar | awk '$4 ~ /\.test\.tsx?$/ {print $3}')"
  if [ -n "$oids" ]; then git -C "$KC" -c gc.auto=0 fetch -q --no-tags --filter=blob:none --stdin origin <<<"$oids"; fi
  echo "kiro crew: from GitHub"
  if [ "$KEEP" = --keep ] && [ "$DEFAULT_PUSH" = 1 ] && ! $TRUSTED has ee-ui-kc "$KCV" kc /tmp/kc.tar.gz; then
    tar -C "$KC/.git" -czf /tmp/kc.tar.gz objects shallow && $TRUSTED put ee-ui-kc "$KCV" kc /tmp/kc.tar.gz || true
  fi
fi
