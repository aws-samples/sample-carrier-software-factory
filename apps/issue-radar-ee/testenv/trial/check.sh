#!/usr/bin/env bash
# The checks of a life-cycle trial (docs/designs/lifecycle-stand.md, "The checks").
#   check.sh <operation> --forge gitlab|github [--repo <path>] [--issue <n>] [options]
#   check.sh --take | --after [options]
# The checks are Python (checks/*.py, standard library only); this only runs them.
# `checks/run.py --help` lists the options.
set -euo pipefail
DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$DIR/checks/run.py" "$@"
