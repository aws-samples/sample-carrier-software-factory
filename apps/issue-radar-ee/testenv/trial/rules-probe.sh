#!/usr/bin/env bash
# Which rule stops what (docs/designs/agent-operates-gateway.md, step 1; #292):
#   rules-probe.sh --own-root <E2E_ROOT> --own-port <n> --home <factory home> --ee <EE folder>
#                  [--run <run>] [--server <ssh host>] [--repo <path>] [--binding <id>]
#                  [--port <n>] [--only <row>]... [--dry-run]
# Asks the test own gateway's agent and a chat of the test factory gateway to run each command of
# the design's section 2, and reads the rule of each refusal from the host's notice. Writes
# <run>/rules-probe.json and <run>/rules-probe.md. Details: rules_probe.py.
set -euo pipefail
DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec python3 "$DIR/rules_probe.py" "$@"
