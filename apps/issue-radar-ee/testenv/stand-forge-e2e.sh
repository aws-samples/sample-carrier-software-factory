#!/bin/bash
# End-to-end check of the stand's Bitbucket and TeamCity, as the factory's roles: a
# crew account opens a pull request, TeamCity builds it and reports the result,
# the merge is refused until a person approved and the build is green, and only
# the merger account can merge. Each run opens (and merges) one new pull request.
# Run testenv/stand-bitbucket.sh and testenv/stand-teamcity.sh first.
#
#   AWS_PROFILE=... IID=<instance> WORKSHOP=<KiroCrewWorkshop checkout> bash testenv/stand-forge-e2e.sh
#
# Exit 0: every step passed. BUILD_WAIT_SECS (600): how long to wait for the build.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
F=$HERE/stand-factory
. "$F/remote.sh"
remote_run 900 "python3 $BB_DIR/e2e-forge.py $BB_DIR" "$BB_DIR=$F/e2e-forge.py"
