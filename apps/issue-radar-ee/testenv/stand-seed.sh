#!/bin/bash
# Seed a GitLab for the Issue Radar EE e2e (design v0.1, T9): role accounts and
# their tokens, ee-probe/calc and ee-probe/ka-boo with the factory, protected main.
# Safe to run again: it changes only what differs. Details and options:
# testenv/stand-factory/README.md.
#
#   GITLAB_URL=https://<gitlab> GITLAB_TOKEN_FILE=<0600 file with an admin PAT> \
#     bash testenv/stand-seed.sh [--kaboo-src <git repo>] [--out <dir>] [--only calc|kaboo|calc2|calc3]
#
# GITLAB_TOKEN may be set instead of GITLAB_TOKEN_FILE. Role tokens go into
# <out>/secrets.yaml (0600, default ~/issue-radar-ee-stand/<host>/); none is printed.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
if command -v uv >/dev/null; then
  exec uv run --no-project --quiet python "$HERE/stand-factory/seed.py" "$@"
fi
exec python3 "$HERE/stand-factory/seed.py" "$@"
