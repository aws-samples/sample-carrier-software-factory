#!/bin/bash
# Create or update an Issue Radar EE beta instance and set it up.
#
#   AWS_PROFILE=<profile> AWS_REGION=<region> \
#   bash deploy/beta-instance/deploy.sh --stack <name> --owner <login> \
#        --bundle <issue-radar-ee-<version>.zip> \
#        [--secrets <secrets.yaml>] [--config <ee-config.yaml>] \
#        [--name <Name tag>] [--instance-type <type>] \
#        [--subnet <subnet id>] [--port <port>] [--new-ami]
#
# On an update only the options you give change the stack; --subnet and
# --new-ami (move to the latest Amazon Linux 2023 image) REPLACE the instance
# and lose its disk.
#
#   --stack          CloudFormation stack, must start with "ir-ee-beta". An
#                    existing stack is updated only if this script created it
#                    (tag ir-ee:managed-by=deploy/beta-instance).
#   --owner          value of the owner tag.
#   --secrets        a 0600 secrets.yaml (see secrets.example.yaml): the machine
#                    roles' tokens and kiro_api_key (required on a new stack),
#                    never a person's token (owner, operator, reporter, also
#                    as <name>_owner etc.: refused). Delivered to
#                    ~kirocrew/ee/secrets.yaml on the box as 0600, except
#                    merger (into the gateway's secrets vault as
#                    IR_EE_MERGER_TOKEN) and kiro_api_key. Omit to keep
#                    the one already there; required on a new stack.
#   --config         the EE config (docs/modules/config.md, mode 0600) with the
#                    operator's credential {kind: not-carried} and no person's
#                    key, and the merger's credential {kind: crew-vault,
#                    name: IR_EE_MERGER_TOKEN}; delivered next to secrets.yaml
#                    and applied with ee-config apply. Omit to keep the one already
#                    there; required on a new stack.
#   --name           Name tag (default ir-ee-beta).
#   --instance-type  default t3.large (template.yaml lists the allowed ones).
#   --subnet         default: a default subnet of the region's default VPC.
#   --bundle         the release zip to install (tools/build-release.sh); its
#                    sha256 must be listed in releases.sha256. The box runs its
#                    install.sh. template.yaml and bootstrap.sh come
#                    from this checkout, which must have no uncommitted changes
#                    under deploy/beta-instance/.
#   --port           gateway port on the box's 127.0.0.1 (default 5476).
#
# Steps: stack create/update and wait; wait until the instance is online in SSM;
# upload bootstrap.sh, the release zip and secrets.yaml to the stack's private
# drop bucket; one SSM command fetches them with presigned URLs valid 5 minutes;
# the objects are deleted; a second SSM command runs bootstrap.sh.
#
# Secret values never go into a CloudFormation parameter, user data, an SSM
# command or its output: SSM sees only presigned URLs to an object that is gone
# a few seconds later, and sha256 sums. docs/beta-instance.md, "How secrets
# reach the box".
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
MANAGED_KEY=ir-ee:managed-by
MANAGED_VAL=deploy/beta-instance

die() { echo "deploy.sh: $*" >&2; exit 1; }
usage() { sed -n 2,50p "$0" | sed 's/^# \{0,1\}//'; exit 2; }

STACK="" OWNER="" SECRETS="" CONFIG="" NAME=ir-ee-beta NAME_GIVEN="" ITYPE=t3.large ITYPE_GIVEN="" SUBNET="" BUNDLE="" PORT=5476 NEW_AMI=0
while [ $# -gt 0 ]; do
  case "$1" in
    --stack) STACK=${2:?}; shift 2 ;;
    --owner) OWNER=${2:?}; shift 2 ;;
    --secrets) SECRETS=${2:?}; shift 2 ;;
    --config) CONFIG=${2:?}; shift 2 ;;
    --name) NAME=${2:?}; NAME_GIVEN=1; shift 2 ;;
    --instance-type) ITYPE=${2:?}; ITYPE_GIVEN=1; shift 2 ;;
    --new-ami) NEW_AMI=1; shift ;;
    --subnet) SUBNET=${2:?}; shift 2 ;;
    --bundle) BUNDLE=${2:?}; shift 2 ;;
    --port) PORT=${2:?}; shift 2 ;;
    -h|--help) usage ;;
    *) echo "unknown argument: $1" >&2; usage ;;
  esac
done
[ -n "$STACK" ] && [ -n "$OWNER" ] && [ -n "$BUNDLE" ] || usage
# The name is the version (issue-radar-ee-0.1.3+kc0.14.0.zip); bootstrap.sh reads
# the core version from it.
[[ $(basename "$BUNDLE") =~ ^issue-radar-ee-[0-9]+\.[0-9]+\.[0-9]+\+kc[0-9]+\.[0-9]+\.[0-9]+\.zip$ ]] ||
  die "--bundle must be a release zip named issue-radar-ee-<version>+kc<core>.zip"
[ -f "$BUNDLE" ] || die "no file $BUNDLE"
[[ $STACK =~ ^ir-ee-beta[A-Za-z0-9-]{0,100}$ ]] || die "--stack must start with ir-ee-beta (letters, digits, '-')"
[[ $PORT =~ ^[0-9]{4,5}$ ]] && [ "$PORT" -ge 1024 ] && [ "$PORT" -le 65535 ] || die "--port must be 1024-65535"
: "${AWS_REGION:=${AWS_DEFAULT_REGION:-}}"
[ -n "$AWS_REGION" ] || die "set AWS_REGION (and AWS_PROFILE if you use profiles)"
export AWS_REGION AWS_PAGER=""
command -v aws >/dev/null || die "aws CLI v2 is required"

file_mode() { stat -c %a "$1" 2>/dev/null || stat -f %Lp "$1"; }
if [ -n "$SECRETS" ]; then
  [ -f "$SECRETS" ] && [ ! -L "$SECRETS" ] || die "--secrets $SECRETS is not a regular file"
  [ "$(file_mode "$SECRETS")" = 600 ] || die "--secrets $SECRETS must be mode 0600 (chmod 600 it)"
  # People approve on the forge with their own accounts; their tokens next to
  # the crews would let an agent approve its own merge request.
  ! grep -qE '^(owner|operator|reporter|[a-z0-9_]+_(owner|operator|reporter))[[:space:]]*:' "$SECRETS" ||
    die "--secrets $SECRETS holds a person's token (owner, operator, reporter, or <name>_owner/_operator/_reporter); leave those keys out (docs/beta-instance.md, 'Secrets and config')"
fi
if [ -n "$CONFIG" ]; then
  [ -f "$CONFIG" ] && [ ! -L "$CONFIG" ] || die "--config $CONFIG is not a regular file"
  [ "$(file_mode "$CONFIG")" = 600 ] || die "--config $CONFIG must be mode 0600 (chmod 600 it)"
  # The box has machine keys only, so a credential naming a person's key could
  # only fail there; say so here.
  ! grep -vE '^[[:space:]]*#' "$CONFIG" | grep -qE '(^|[{,[:space:]])key:[[:space:]]*"?(owner|operator|reporter|[a-z0-9_]+_(owner|operator|reporter))"?[[:space:]]*([,}#]|$)' ||
    die "--config $CONFIG reads a person's key (owner, operator, reporter, ...) from secrets.yaml; on the box the operator's credential is {kind: not-carried} (docs/beta-instance.md, 'Secrets and config')"
  # The bootstrap's own rule, checked here before a stack is made: a credential
  # whose name says operator must be not-carried.
  ! grep -vE '^[[:space:]]*#' "$CONFIG" | grep -E '^[[:space:]]+[a-z0-9-]*operator[a-z0-9-]*:[[:space:]]*\{' | grep -qv 'kind:[[:space:]]*not-carried' ||
    die "--config $CONFIG gives an operator credential a source; on the box it is {kind: not-carried} (docs/beta-instance.md, 'Secrets and config')"
fi

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | awk '{print $1}'; }

# fetch_lines <name> <presigned url>: the lines of the box's fetch script that download one
# drop file into $D/<name>. The URL reaches curl as its config on standard input (a quoted
# here-document), never as an argument: a presigned URL is a password for its 300 s, and the
# box's other processes can read every command line in /proc while the gateway still runs
# (#642). The caller has checked the URL: https, no quote, backslash, space or line break.
fetch_lines() {
  printf 'curl -fsS --retry 3 -m 300 -o "$D/%s" --config - <<'"'"'IR_EE_URL'"'"'\nurl = "%s"\nIR_EE_URL' "$1" "$2"
}

echo "== account"
aws sts get-caller-identity --query '[Account,Arn]' --output text
echo "region $AWS_REGION, stack $STACK"

# template.yaml and bootstrap.sh come from this checkout: refuse local edits so
# the box gets exactly what is committed.
[ -z "$(git -C "$REPO" status --porcelain -- deploy/beta-instance)" ] ||
  die "deploy/beta-instance has uncommitted changes; commit or stash them first"

echo "== Issue Radar EE release"
BUNDLE_NAME=$(basename "$BUNDLE")
BUNDLE_SUM=$(sha256 "$BUNDLE")
echo "$BUNDLE_NAME, sha256 $BUNDLE_SUM"
# Only a zip whose sha256 this checkout lists (built from the commit named there).
awk -v s="$BUNDLE_SUM" -v n="$BUNDLE_NAME" '$1 == s && $2 == n {f = 1} END {exit !f}' "$HERE/releases.sha256" ||
  die "$BUNDLE_NAME with sha256 $BUNDLE_SUM is not in deploy/beta-instance/releases.sha256; build the zip from the commit named there (docs/beta-instance.md)"
echo "listed in releases.sha256, source commit $(awk -v s="$BUNDLE_SUM" '$1 == s {print $3}' "$HERE/releases.sha256")"

echo "== stack"
# Absent only on "does not exist"; any other error (expired credentials,
# throttling, AccessDenied) stops here, so the ownership check is never skipped.
ERR=$(mktemp)
if EXISTING=$(aws cloudformation describe-stacks --stack-name "$STACK" \
    --query "Stacks[0].[StackStatus, Tags[?Key=='$MANAGED_KEY'].Value | [0]]" --output text 2>"$ERR"); then
  [ "$(awk '{print $2}' <<<"$EXISTING")" = "$MANAGED_VAL" ] ||
    die "stack $STACK exists and was not created by this script (no tag $MANAGED_KEY=$MANAGED_VAL); refusing to touch it"
  STATUS=$(awk '{print $1}' <<<"$EXISTING")
  case "$STATUS" in
    UPDATE_ROLLBACK_FAILED) die "stack $STACK is UPDATE_ROLLBACK_FAILED: run 'aws cloudformation continue-update-rollback --stack-name $STACK', then deploy again (do not delete it: that loses the disk)" ;;
    DELETE_FAILED) die "stack $STACK is DELETE_FAILED; run delete.sh --stack $STACK again" ;;
    ROLLBACK_COMPLETE|*_FAILED) die "stack $STACK is $STATUS and cannot be updated (a failed first create); run delete.sh --stack $STACK, then deploy again" ;;
    *_IN_PROGRESS) die "stack $STACK is $STATUS; wait until it finishes" ;;
  esac
  echo "updating ($STATUS)"
  # Keep the Name the stack has unless --name was given (it also sets the tag).
  [ -n "$NAME_GIVEN" ] || NAME=$(aws cloudformation describe-stacks --stack-name "$STACK" \
    --query "Stacks[0].Parameters[?ParameterKey=='InstanceName'].ParameterValue | [0]" --output text)
elif grep -q 'does not exist' "$ERR"; then
  EXISTING=""
  [ -n "$SECRETS" ] && [ -n "$CONFIG" ] || { rm -f "$ERR"; die "a new stack needs --secrets and --config"; }
  # Checked here, not after a 10-minute create: without the key no crew can run.
  grep -qE '^kiro_api_key:[[:space:]]*"?[A-Za-z0-9_.-]{8,}' "$SECRETS" ||
    { rm -f "$ERR"; die "--secrets $SECRETS has no kiro_api_key; a new stack needs one (docs/beta-instance.md, 'Before you start')"; }
  echo "creating"
else
  cat "$ERR" >&2; rm -f "$ERR"; die "cannot read stack $STACK"
fi
rm -f "$ERR"

# Parameters: on create every value is set; on update only what was given on
# the command line, so CloudFormation keeps the rest. That matters for ImageId
# and SubnetId: a new value replaces the instance, and its disk with it.
PARAMS=(InstanceName="$NAME" Owner="$OWNER")
if [ -z "$EXISTING" ] || [ -n "$ITYPE_GIVEN" ]; then PARAMS+=(InstanceType="$ITYPE"); fi
if [ -z "$EXISTING" ] || [ -n "$SUBNET" ]; then
  if [ -z "$SUBNET" ]; then
    VPC=$(aws ec2 describe-vpcs --filters Name=is-default,Values=true --query 'Vpcs[0].VpcId' --output text)
    [ "$VPC" != None ] || die "no default VPC in $AWS_REGION; pass --subnet"
    SUBNET=$(aws ec2 describe-subnets --filters Name=vpc-id,Values="$VPC" Name=default-for-az,Values=true \
      --query 'sort_by(Subnets,&AvailabilityZone)[0].SubnetId' --output text)
  else
    VPC=$(aws ec2 describe-subnets --subnet-ids "$SUBNET" --query 'Subnets[0].VpcId' --output text)
  fi
  [ -z "$EXISTING" ] || echo "WARNING: a new subnet replaces the instance; its disk (gateway data, secrets.yaml) is lost"
  echo "vpc $VPC, subnet $SUBNET"
  PARAMS+=(VpcId="$VPC" SubnetId="$SUBNET")
fi
if [ -z "$EXISTING" ] || [ "$NEW_AMI" = 1 ]; then
  AMI=$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
    --query Parameter.Value --output text)
  [ -z "$EXISTING" ] || echo "WARNING: --new-ami replaces the instance; its disk (gateway data, secrets.yaml) is lost"
  echo "AMI $AMI (Amazon Linux 2023, latest)"
  PARAMS+=(ImageId="$AMI")
fi
aws cloudformation deploy --stack-name "$STACK" --template-file "$HERE/template.yaml" \
  --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset \
  --parameter-overrides "${PARAMS[@]}" \
  --tags "$MANAGED_KEY=$MANAGED_VAL" "owner=$OWNER" purpose=issue-radar-ee-beta "Name=$NAME"
out() { aws cloudformation describe-stacks --stack-name "$STACK" \
  --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue | [0]" --output text; }
IID=$(out InstanceId); BUCKET=$(out DropBucketName)
echo "instance $IID, drop bucket $BUCKET"

echo "== SSM"
for i in $(seq 1 60); do
  PING=$(aws ssm describe-instance-information --filters Key=InstanceIds,Values="$IID" \
    --query 'InstanceInformationList[0].PingStatus' --output text 2>/dev/null || true)
  [ "$PING" = Online ] && break
  [ "$i" = 60 ] && die "$IID is not online in SSM after 10 minutes"
  sleep 10
done
echo "$IID online"

# Runs one shell script on the box with AWS-RunShellScript; prints its output and
# returns its exit code. The script text must not contain a secret.
run_ssm() {
  local script=$1 timeout=$2 comment=$3 params cid status
  params=$(mktemp)
  # One element per line, JSON-escaped (backslash and double quote).
  {
    printf '{"commands":['
    local first=1 line
    while IFS= read -r line; do
      # Only \ and " are escaped, so control characters are refused.
      case "$line" in *[[:cntrl:]]*) rm -f "$params"; die "run_ssm: control character in a script line" ;; esac
      line=${line//\\/\\\\}; line=${line//\"/\\\"}
      [ $first = 1 ] || printf ','
      printf '"%s"' "$line"; first=0
    done <<<"$script"
    printf '],"executionTimeout":["%s"]}' "$timeout"
  } > "$params"
  cid=$(aws ssm send-command --instance-ids "$IID" --document-name AWS-RunShellScript \
    --comment "$comment" --timeout-seconds 600 --parameters "file://$params" \
    --query Command.CommandId --output text)
  rm -f "$params"
  for _ in $(seq 1 $((timeout / 10 + 30))); do
    sleep 10
    status=$(aws ssm get-command-invocation --command-id "$cid" --instance-id "$IID" \
      --query Status --output text 2>/dev/null || echo Pending)
    case "$status" in Pending|InProgress|Delayed) ;; *) break ;; esac
  done
  aws ssm get-command-invocation --command-id "$cid" --instance-id "$IID" \
    --query StandardOutputContent --output text
  aws ssm get-command-invocation --command-id "$cid" --instance-id "$IID" \
    --query StandardErrorContent --output text | sed '/^None$/d;/^$/d;s/^/stderr: /' >&2
  echo "(ssm command $cid: $status)"
  [ "$status" = Success ]
}

echo "== drop files"
WORK=$(mktemp -d); chmod 700 "$WORK"
DROP_ID=$(date -u +%Y%m%dT%H%M%SZ)-$RANDOM$RANDOM
PREFIX="s3://$BUCKET/drop/$DROP_ID"
cleanup() {
  aws s3 rm "$PREFIX/" --recursive --only-show-errors 2>/dev/null || true
  rm -rf "$WORK"
}
trap cleanup EXIT
FILES=("bootstrap.sh:$HERE/bootstrap.sh" "add-gateway.sh:$HERE/add-gateway.sh" "ee.zip:$BUNDLE")
[ -z "$SECRETS" ] || FILES+=("secrets.yaml:$SECRETS")
[ -z "$CONFIG" ] || FILES+=("ee-config.yaml:$CONFIG")
FETCH='set -euo pipefail
D=/root/ir-ee-drop
rm -rf "$D"; install -d -m 0700 "$D"; umask 077'
EXPECT=""
for f in "${FILES[@]}"; do
  n=${f%%:*} p=${f#*:}
  aws s3 cp "$p" "$PREFIX/$n" --sse AES256 --only-show-errors
  url=$(aws s3 presign "$PREFIX/$n" --expires-in 300)
  # It goes into curl's config, in double quotes: no quote, backslash, space or line break.
  case "$url" in *[\'\"\\\ ]*|*$'\n'*) die "unexpected presigned URL shape" ;; https://*) ;; *) die "unexpected presigned URL shape" ;; esac
  FETCH+=$'\n'"$(fetch_lines "$n" "$url")"
  EXPECT+="$(sha256 "$p")  $n"$'\n'
done
FETCH+=$'\n''cd "$D" && sha256sum *'
# On failure, take whatever arrived (secrets.yaml included) off the box again.
clear_box_drop() { run_ssm 'rm -rf /root/ir-ee-drop' 120 "ir-ee-beta clear drop dir" >/dev/null 2>&1 || true; }
GOT=$(run_ssm "$FETCH" 600 "ir-ee-beta fetch drop files") || { clear_box_drop; die "fetching the drop files failed"; }
aws s3 rm "$PREFIX/" --recursive --only-show-errors
echo "drop objects deleted"
diff <(sort <<<"$EXPECT" | sed '/^$/d') <(grep -E '^[0-9a-f]{64}  ' <<<"$GOT" | sort) >/dev/null ||
  { clear_box_drop; die "the files on the box differ from the ones sent"; }
echo "box has: $(grep -oE '  [a-z.-]+$' <<<"$GOT" | tr -d ' ' | tr '\n' ' ')(sha256 match)"

echo "== bootstrap (several minutes)"
BOOT="umask 077; PORT=$PORT bash /root/ir-ee-drop/bootstrap.sh /root/ir-ee-drop '${BUNDLE_NAME%.zip}' > /var/log/ir-ee-bootstrap.log 2>&1; rc=\$?
rm -rf /root/ir-ee-drop; tail -c 20000 /var/log/ir-ee-bootstrap.log; exit \$rc"
run_ssm "$BOOT" 3600 "ir-ee-beta bootstrap" || die "bootstrap failed; full log on the box: /var/log/ir-ee-bootstrap.log"

cat <<EOF

Done. Open the dashboard from this machine (see docs/beta-instance.md):
  aws ssm start-session --target $IID --document-name AWS-StartPortForwardingSession \\
    --parameters '{"portNumber":["$PORT"],"localPortNumber":["15476"]}'
  aws ssm start-session --target $IID --document-name AWS-StartInteractiveCommand \\
    --parameters '{"command":["sudo -u kirocrew -i kirocrew token --port $PORT --ttl 1h"]}'
  then open the printed URL with port $PORT replaced by 15476.
EOF
