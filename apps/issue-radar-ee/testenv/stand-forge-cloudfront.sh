#!/bin/bash
# Public addresses for the stand's Bitbucket and TeamCity: two CloudFront
# distributions in front of the stand's nginx, the way the stand's GitLab is
# published. Run testenv/stand-bitbucket.sh and testenv/stand-teamcity.sh first.
# Safe to run again. Details: docs/stand.md, "Public addresses".
#
#   AWS_PROFILE=... AWS_REGION=us-east-1 WORKSHOP=<KiroCrewWorkshop checkout> \
#   PUBLISH_FORGE=yes bash testenv/stand-forge-cloudfront.sh
#
# PUBLISH_FORGE=yes: after this run anyone on the internet reaches the two sign-in
# pages; only each product's own login stands between them and the stand. Setting
# it is your decision to accept that. Without it the script only runs the check.
#
# What it does, in this order:
#   1. checks on the stand that an anonymous caller gets no data and no setup or
#      sign-up page (stops if it does);
#   2. deploys the CloudFormation stack FORGE_STACK (default ee-stand-forge) from
#      stand-factory/forge-cloudfront.yaml; ORIGIN is the instance's public DNS
#      name (default: the stand's export KiroIde-InstancePublicDns);
#   3. on the stand: nginx servers for the two host names, Bitbucket and TeamCity
#      told their public address (Bitbucket restarts once);
#   4. checks through the public addresses that an anonymous caller is refused.
#
# The AWS credentials need CloudFormation and CloudFront rights besides SSM.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
F=$HERE/stand-factory
. "$F/remote.sh"
STACK_NAME=${FORGE_STACK:-ee-stand-forge}

echo "== 1. what an anonymous caller gets on the stand"
remote_run 180 "bash $BB_DIR/forge-publish.sh check" "$BB_DIR=$F/forge-publish.sh"
if [ "${PUBLISH_FORGE:-}" != yes ]; then
  echo "not publishing: set PUBLISH_FORGE=yes to put Bitbucket and TeamCity on public addresses (read the header of $0 first)"
  exit 3
fi

echo "== 2. CloudFront distributions (stack $STACK_NAME; a new distribution takes about 5 minutes)"
ORIGIN=${ORIGIN:-$(aws cloudformation list-exports --query 'Exports[?Name==`KiroIde-InstancePublicDns`].Value' --output text)}
[ -n "$ORIGIN" ] || { echo "no export KiroIde-InstancePublicDns: set ORIGIN to the instance's public DNS name"; exit 2; }
aws cloudformation deploy --stack-name "$STACK_NAME" --template-file "$F/forge-cloudfront.yaml" \
  --parameter-overrides "OriginDomainName=$ORIGIN" --no-fail-on-empty-changeset \
  --tags purpose=issue-radar-ee-stand
out() { aws cloudformation describe-stacks --stack-name "$STACK_NAME" --query "Stacks[0].Outputs[?OutputKey==\`$1\`].OutputValue" --output text; }
BB_HOST=$(out BitbucketDomain); TC_HOST=$(out TeamCityDomain)
[ -n "$BB_HOST" ] && [ -n "$TC_HOST" ] || { echo "stack $STACK_NAME has no domain outputs"; exit 1; }

echo "== 3. the stand: nginx, Bitbucket and TeamCity behind $BB_HOST and $TC_HOST"
remote_run 1200 "bash $BB_DIR/forge-publish.sh publish $BB_HOST $TC_HOST" "$BB_DIR=$F/forge-publish.sh"

echo "== 4. anonymous, through the public addresses"
FAIL=0
probe() {  # probe <expected code> <url>
  local got
  for _ in 1 2 3 4 5 6; do
    got=$(curl -s -o /dev/null -m 20 -w '%{http_code}' "$2" || true)
    [ "$got" = "$1" ] && break
    sleep 10
  done
  if [ "$got" = "$1" ]; then echo "ok       $got $2"; else echo "error    GET $2 -> $got, expected $1"; FAIL=1; fi
}
probe 401 "https://$BB_HOST/rest/api/latest/projects"
probe 401 "https://$BB_HOST/rest/api/latest/repos"
probe 200 "https://$BB_HOST/login"
probe 401 "https://$TC_HOST/app/rest/server"
probe 401 "https://$TC_HOST/guestAuth/app/rest/server"
probe 200 "https://$TC_HOST/login.html"
[ "$FAIL" = 0 ] || { echo "error    the public addresses do not answer as expected; see above"; exit 1; }
echo "Bitbucket: https://$BB_HOST"
echo "TeamCity:  https://$TC_HOST"
