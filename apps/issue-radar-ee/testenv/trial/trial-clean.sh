#!/usr/bin/env bash
# Remove what one life-cycle trial made (docs/designs/lifecycle-stand.md, step 7):
#   trial-clean.sh <run>
# The lines of <run>/made.jsonl in reverse order, each with its own tool, every install.sh with
# the gateway's throwaway HOME; then <run>/also/ and <run>/browser/. Safe to run again.
# Details: trial_clean.py.
set -euo pipefail
DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$DIR/trial_clean.py" "$@"
