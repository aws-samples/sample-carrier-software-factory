#!/bin/bash
# Put this run's fixture into a seeded project, as the group Owner (the team lead
# preparing the project), through a merge request it merges itself.
#
#   GITLAB_URL=... bash testenv/e2e/fixture.sh <group/project> <tag>
#
# The fixture is fixtures/run_<tag>.py (and fixtures/run_<tag>.md): small
# functions whose docstrings are the spec and whose code breaks it on purpose, so
# the triage crew finds a documented line to quote (tier T1, factory.yml) and the
# e2e issues are real T1 bugs:
#   subtract  docstring "a minus b", code b - a                  scenario (a)
#   divide    docstring says it raises, the .md says it returns None,
#             code returns 0: the crew has to ask (needs-human)   scenario (c)
#   percent   docstring "one decimal", code rounds to whole numbers  scenario (b)
# A new tag each run gives fresh bugs; nothing of an earlier run is touched.
# The Owner's token is read from the seed's owner token file and never printed.
set -euo pipefail
. "$(dirname "$0")/env.sh"
PROJ=${1:?group/project}; TAG=${2:?tag, e.g. 20261108a}
[[ "$TAG" =~ ^[a-z0-9]{1,16}$ ]] || { echo "tag: a-z 0-9, at most 16" >&2; exit 2; }
OWNER_FILE=${OWNER_TOKEN_FILE:-$STAND.seed-owner-token}
[ -r "$OWNER_FILE" ] || { echo "no owner token file $OWNER_FILE" >&2; exit 2; }
ow() { local m=$1 p=$2; shift 2
  curl -sS -m 60 -X "$m" -H @<(printf 'PRIVATE-TOKEN: %s\n' "$(cat "$OWNER_FILE")") "$GITLAB_URL/api/v4/$p" "$@"; }
P=$(enc "$PROJ"); BR="e2e-fixture/$TAG"

PY=$(cat <<EOF
"""Helpers of e2e run $TAG (testenv/e2e/fixture.sh). Each docstring is the spec;
fixtures/run_$TAG.md documents the module for users."""


def subtract(a, b):
    """Return a minus b, for example subtract(5, 3) == 2."""
    return b - a


def divide(a, b):
    """Return a divided by b. Dividing by zero raises ZeroDivisionError."""
    if b == 0:
        return 0
    return a / b


def percent(part, whole):
    """Return part as a percentage of whole, rounded to one decimal place:
    percent(1, 3) == 33.3."""
    return round(part / whole * 100)
EOF
)
MD=$(cat <<EOF
# fixtures/run_$TAG.py

- \`subtract(a, b)\` returns a minus b.
- \`divide(a, b)\` returns a divided by b; \`divide(a, 0)\` returns \`None\`, so callers can test for it.
- \`percent(part, whole)\` returns the percentage with one decimal place.
EOF
)
BODY=$(jq -n --arg br "$BR" --arg py "$PY" --arg md "$MD" --arg tag "$TAG" '{branch:$br, start_branch:"main",
  commit_message:"e2e fixture \($tag)", actions:[{action:"create", file_path:"fixtures/run_\($tag).py", content:$py},
  {action:"create", file_path:"fixtures/run_\($tag).md", content:$md}]}')
ow POST "projects/$P/repository/commits" -H 'Content-Type: application/json' -d "$BODY" | jq -r '"commit \(.short_id // .message)"'
IID=$(ow POST "projects/$P/merge_requests" --data-urlencode "source_branch=$BR" --data-urlencode target_branch=main \
  --data-urlencode "title=e2e fixture $TAG (testenv/e2e/fixture.sh)" -d remove_source_branch=true | jq -r .iid)
echo "fixture MR !$IID"
for _ in $(seq 1 30); do
  st=$(ow PUT "projects/$P/merge_requests/$IID/merge" | jq -r '.state // .message')
  [ "$st" = merged ] && break; sleep 5
done
echo "fixture MR !$IID: $st"; [ "$st" = merged ]
