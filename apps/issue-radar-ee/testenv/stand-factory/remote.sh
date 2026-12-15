# Sourced by testenv/stand-bitbucket.sh, stand-teamcity.sh and stand-forge-e2e.sh.
#
# remote_run <timeout secs> <command> [<remote folder>=<local file> ...]
#
# Copies the files into their folders on the stand instance (0700 folders), exports
# the STAND_VARS that are set here, and runs the command as root there, through the
# workshop's dev/test-stand/ssm-run.sh (AWS credentials and IID as that script
# takes them). Prints what the command printed; returns 1 unless it succeeded.
: "${WORKSHOP:?set WORKSHOP to a KiroCrewWorkshop checkout (its dev/test-stand/ssm-run.sh sends commands to the stand)}"
[ -f "$WORKSHOP/dev/test-stand/ssm-run.sh" ] || { echo "no $WORKSHOP/dev/test-stand/ssm-run.sh"; exit 2; }

# Settings a caller may override; each script's header says what they mean.
STAND_VARS="BITBUCKET_PORT BITBUCKET_STATE BITBUCKET_BASE_URL BITBUCKET_IMAGE BITBUCKET_DB_IMAGE BITBUCKET_JVM_MAX
BITBUCKET_PROJECT BITBUCKET_REPO BITBUCKET_INNER_URL BUILD_KEY BUILD_WAIT_SECS
TEAMCITY_PORT TEAMCITY_STATE TEAMCITY_IMAGE TEAMCITY_AGENT_IMAGE TEAMCITY_HEAP TEAMCITY_PROJECT ACCEPT_TEAMCITY_LICENSE"
BB_DIR=${BITBUCKET_STATE:-/root/ee-bitbucket}
TC_DIR=${TEAMCITY_STATE:-/root/ee-teamcity}

remote_run() {
  local timeout=$1 cmd=$2 tmp spec dest file v
  shift 2
  tmp=$(mktemp -d); chmod 700 "$tmp"
  {
    echo '#!/bin/bash'
    echo 'set -uo pipefail; umask 077'
    for v in $STAND_VARS; do
      [ -n "${!v:-}" ] && printf 'export %s=%q\n' "$v" "${!v}"
    done
    for spec in "$@"; do
      dest=${spec%%=*}; file=${spec#*=}
      printf 'install -d -m 700 %q\n' "$dest"
      printf 'printf %%s %q | base64 -d > %q\n' "$(base64 < "$file" | tr -d '\n')" "$dest/$(basename "$file")"
    done
    echo "$cmd"
  } > "$tmp/run.sh"
  (cd "$WORKSHOP/dev/test-stand" && bash ssm-run.sh "$tmp/run.sh" "$timeout") > "$tmp/out.txt" 2>&1 || true
  grep -v '^status: ' "$tmp/out.txt" || true
  if grep -q '^status: Success' "$tmp/out.txt"; then rm -rf "$tmp"; return 0; fi
  grep '^status: ' "$tmp/out.txt" || echo "status: no answer from the stand"
  rm -rf "$tmp"; return 1
}
