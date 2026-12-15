#!/usr/bin/env bash
# The probe of step 1 of docs/designs/move-carries-state.md: P1 to P16 of its "Open questions",
# answered on real homes, one line each, "P<n>: <answer>":
#   probe-state-move.sh --home <macOS factory home> --to <ssh host>:<Linux factory home>
#                       --sandbox-home <sandbox home> [--only P1,P7] [--out <file>]
# The Linux home is made for the probe with install.sh factory and stopped. No secret value is
# printed. Details: probe_state_move.py.
set -euo pipefail
DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$DIR/probe_state_move.py" "$@"
