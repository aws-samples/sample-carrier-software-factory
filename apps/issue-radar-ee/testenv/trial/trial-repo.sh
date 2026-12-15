#!/usr/bin/env bash
# The throwaway repository of one life-cycle trial (docs/designs/lifecycle-stand.md, step 4).
#   trial-repo.sh new    --forge gitlab|github --mode empty|kaboo --id <trial id> --run <dir> [--kaboo-src <dir>]
#   trial-repo.sh delete --forge gitlab|github --id <trial id>
# GitLab: ee-trial/trial-<id> on GITLAB_URL; GitHub: <login>/trial-<id>. Details: trial_repo.py.
set -euo pipefail
DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$DIR/trial_repo.py" "$@"
