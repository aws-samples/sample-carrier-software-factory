#!/usr/bin/env bash
# The Kiro sign-in of a trial's factory gateway (docs/designs/lifecycle-stand.md, step 7):
#   trial-kiro-key.sh --home <factory home>
# The key of <stand>/kiro-api-key into <home>/.env (0600, never printed), then a restart through
# the gateway's login service. Details: trial_kiro_key.py.
set -euo pipefail
DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$DIR/trial_kiro_key.py" "$@"
