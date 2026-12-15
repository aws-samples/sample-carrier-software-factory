#!/bin/bash
# Keep an SSM port-forward from 127.0.0.1:13000 to the stand's Redmine
# (127.0.0.1:3000 on the instance) up for the whole run; SSM sessions end after
# about 20 idle minutes, so it is started again when it drops.
#
#   AWS_PROFILE=<stand profile> IID=<instance id> bash testenv/e2e/redmine-forward.sh &
#   kill %1        # when the run is done
set -u
: "${IID:?set IID to the stand instance id}"
REGION=${AWS_REGION:-us-east-1}
while :; do
  aws ssm start-session --region "$REGION" --target "$IID" --document-name AWS-StartPortForwardingSession \
    --parameters '{"portNumber":["3000"],"localPortNumber":["13000"]}' > /dev/null 2>&1
  sleep 3
done
