#!/bin/bash
# Bitbucket Data Center for the Issue Radar EE stand: Bitbucket 9.4.26 and its
# PostgreSQL in docker on the stand, 127.0.0.1 only, then a project with one
# repository, one account per role with its HTTP access token, branch rules and
# merge checks on main. Safe to run again: the second run changes nothing.
# Details: docs/stand.md and testenv/stand-factory/README.md, "Bitbucket and TeamCity".
#
#   AWS_PROFILE=... IID=<instance> WORKSHOP=<KiroCrewWorkshop checkout> bash testenv/stand-bitbucket.sh
#
# The licence is Atlassian's public timebomb licence for testing (3 hours, 10
# users); a systemd timer on the stand puts a fresh one in every 2 hours.
# Settings: the header of stand-factory/bitbucket/setup.sh; BITBUCKET_PROJECT (EE),
# BITBUCKET_REPO (calc), TEAMCITY_PROJECT (EeCalc; names the required build).
#
# Everything runs as root on the instance. Passwords and tokens stay there, in
# $BITBUCKET_STATE (/root/ee-bitbucket), 0600; none is printed.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
F=$HERE/stand-factory
. "$F/remote.sh"
remote_run 1200 "bash $BB_DIR/setup.sh && python3 $BB_DIR/seed.py $BB_DIR && bash $BB_DIR/check-rules.sh" \
  "$BB_DIR=$F/bitbucket/setup.sh" "$BB_DIR=$F/bitbucket/license.py" "$BB_DIR=$F/bitbucket/seed.py" \
  "$BB_DIR=$F/bitbucket/check-rules.sh" "$BB_DIR/calc=$F/calc/calc.py" "$BB_DIR/calc=$F/calc/test_calc.py"
