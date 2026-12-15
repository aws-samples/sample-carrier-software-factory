#!/bin/bash
# TeamCity for the Issue Radar EE stand: server 2026.2.1 (127.0.0.1 only) and one
# agent in docker on the stand, then a project whose build runs the tests of the
# stand Bitbucket's repository on main and on every pull request and reports the
# result to Bitbucket. Run testenv/stand-bitbucket.sh first (TeamCity reads the
# repository with the ee-teamcity account that seed makes). Safe to run again.
# Details: docs/stand.md and testenv/stand-factory/README.md, "Bitbucket and TeamCity".
#
#   AWS_PROFILE=... IID=<instance> WORKSHOP=<KiroCrewWorkshop checkout> \
#   ACCEPT_TEAMCITY_LICENSE=yes bash testenv/stand-teamcity.sh
#
# ACCEPT_TEAMCITY_LICENSE=yes: the first start stops at JetBrains' TeamCity licence
# agreement. Setting it means YOU accept that agreement. Without it the run stops
# there, and you can read the agreement on TeamCity's own first-start page
# (docs/stand.md, "Open them in a browser"). It is accepted without the "send
# usage statistics" consent. Later runs do not need the variable.
# Settings: the header of stand-factory/teamcity/setup.sh; TEAMCITY_PROJECT (EeCalc).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
F=$HERE/stand-factory
. "$F/remote.sh"
remote_run 1500 "bash $TC_DIR/setup.sh && python3 $TC_DIR/seed.py $TC_DIR $BB_DIR \"\$(docker volume inspect -f '{{.Mountpoint}}' ee-teamcity-logs)\"" \
  "$TC_DIR=$F/teamcity/setup.sh" "$TC_DIR=$F/teamcity/seed.py"
