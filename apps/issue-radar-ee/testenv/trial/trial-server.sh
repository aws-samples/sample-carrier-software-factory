#!/usr/bin/env bash
# The trial's server (docs/designs/operation-c-add-and-move.md, "Where it runs"): a stand Linux
# machine reached by ssh over SSM from the trial own gateway's throwaway home.
#   trial-server.sh new         --root <E2E_ROOT> --instance <id> [--user <login>] [--alias <name>] [--remote-root <dir>]
#   trial-server.sh delete      --root <E2E_ROOT> --alias <name>
#   trial-server.sh delete-home --root <E2E_ROOT> --alias <name> --home <remote dir>
#   trial-server.sh machine new|remove|list [--run <run>] [--count n]   (#497: a machine per run)
# trial-clean.sh calls delete-home, delete and machine remove. Details: trial_server.py.
set -euo pipefail
DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$DIR/trial_server.py" "$@"
