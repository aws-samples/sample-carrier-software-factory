#!/bin/bash
# Delete an Issue Radar EE beta stack that deploy.sh created: the instance, its
# disk (and everything on it: gateway data, secrets.yaml), role, security group
# and drop bucket.
#
#   AWS_PROFILE=<profile> AWS_REGION=<region> \
#   bash deploy/beta-instance/delete.sh --stack <name> [--yes]
#
# Refuses a stack whose name does not start with "ir-ee-beta" or that lacks the
# tag ir-ee:managed-by=deploy/beta-instance. Asks before deleting unless --yes.
# The tag guards against mistakes, not against intent: anyone allowed to update
# a stack can add the tag.
set -euo pipefail

MANAGED_KEY=ir-ee:managed-by
MANAGED_VAL=deploy/beta-instance
die() { echo "delete.sh: $*" >&2; exit 1; }
usage() { sed -n 2,12p "$0" | sed 's/^# \{0,1\}//'; exit 2; }

STACK="" YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --stack) STACK=${2:?}; shift 2 ;;
    --yes) YES=1; shift ;;
    -h|--help) usage ;;
    *) echo "unknown argument: $1" >&2; usage ;;
  esac
done
[ -n "$STACK" ] || usage
[[ $STACK =~ ^ir-ee-beta[A-Za-z0-9-]{0,100}$ ]] || die "--stack must start with ir-ee-beta"
: "${AWS_REGION:=${AWS_DEFAULT_REGION:-}}"
[ -n "$AWS_REGION" ] || die "set AWS_REGION (and AWS_PROFILE if you use profiles)"
export AWS_REGION AWS_PAGER=""

TAG=$(aws cloudformation describe-stacks --stack-name "$STACK" \
  --query "Stacks[0].Tags[?Key=='$MANAGED_KEY'].Value | [0]" --output text 2>/dev/null) ||
  die "no stack $STACK in $AWS_REGION"
[ "$TAG" = "$MANAGED_VAL" ] || die "stack $STACK was not created by deploy.sh (no tag $MANAGED_KEY=$MANAGED_VAL); refusing"
out() { aws cloudformation describe-stacks --stack-name "$STACK" \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue | [0]" --output text; }
IID=$(out InstanceId)
# The bucket the stack itself owns (its physical id), not a value from Outputs.
BUCKET=$(aws cloudformation describe-stack-resource --stack-name "$STACK" --logical-resource-id DropBucket \
  --query StackResourceDetail.PhysicalResourceId --output text 2>/dev/null || true)
echo "account $(aws sts get-caller-identity --query Account --output text), region $AWS_REGION"
echo "stack $STACK: instance $IID, drop bucket $BUCKET"
if [ "$YES" != 1 ]; then
  read -r -p "Delete it, with the instance's disk? Type the stack name: " A
  [ "$A" = "$STACK" ] || die "not confirmed; nothing deleted"
fi

# CloudFormation cannot delete a bucket with objects in it. Only this stack's
# own bucket is emptied (it is unversioned).
if [ -n "$BUCKET" ] && [ "$BUCKET" != None ] && aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  aws s3 rm "s3://$BUCKET/" --recursive --only-show-errors
fi
aws cloudformation delete-stack --stack-name "$STACK"
echo "deleting (a few minutes)"
aws cloudformation wait stack-delete-complete --stack-name "$STACK"
echo "deleted $STACK"
