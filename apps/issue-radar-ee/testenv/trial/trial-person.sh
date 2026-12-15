#!/usr/bin/env bash
# The person's actions in a life-cycle trial (docs/designs/lifecycle-stand.md, step 7), with the
# person's token from the stand folder, never the tester's own login:
#   trial-person.sh --forge gitlab|github --repo <path> issue [--label <scope.label>]
#                                                       approve --mr <n> | merge --mr <n>
#                                                       ci-key <name> [--repository-secret]
#                                                       override --mr <n> --sha <head> --reason <text>
# Each prints the id it made. Details: trial_person.py.
set -euo pipefail
DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$DIR/trial_person.py" "$@"
