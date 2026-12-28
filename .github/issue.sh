#!/usr/bin/env bash
# Keep one GitHub issue up to date from a scheduled job.
#
#   issue.sh read  TITLE FILE                       save its text, or nothing when it does not exist
#   issue.sh write TITLE FILE open|closed [LABELS]  replace its text, and open or close it
set -euo pipefail
action=$1 file=$3 want=${4:-} labels=${5:-}
export TITLE=$2

# Only issues that these jobs made count, so another one with the same title is left alone.
field() {
  gh issue list --app github-actions --state all --limit 100 --json number,title,state,body \
    --jq "map(select(.title == env.TITLE)) | max_by(.number) | .$1 // empty"
}

if [ "$action" = read ]; then
  field body > "$file"
  exit
fi

number=$(field number)
if [ -n "$number" ]; then
  state=$(field state)
  gh issue edit "$number" --body-file "$file"
  if [ "$want $state" = "open CLOSED" ]; then gh issue reopen "$number"; fi
  if [ "$want $state" = "closed OPEN" ]; then gh issue close "$number"; fi
elif [ "$want" = open ]; then
  gh issue create --title "$TITLE" --body-file "$file" ${labels:+--label "$labels"}
fi
