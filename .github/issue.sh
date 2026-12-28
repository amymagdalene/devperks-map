#!/usr/bin/env bash
# Keep one GitHub issue up to date from a scheduled job.
#
#   issue.sh read  TITLE FILE                       save its text, or nothing when it does not exist
#   issue.sh write TITLE FILE open|closed [LABELS]  replace its text, and open or close it
set -euo pipefail
action=$1 file=$3 want=${4:-} labels=${5:-}
export TITLE=$2

# Only issues that these jobs made count, so another one with the same title is left alone.
# "gh issue list --app" goes through GitHub's search, which can miss an issue made minutes ago.
field() {
  gh api "repos/{owner}/{repo}/issues?creator=github-actions%5Bbot%5D&state=all&per_page=100" \
    --jq "map(select(.title == env.TITLE and .pull_request == null)) | max_by(.number) | .$1 // empty"
}

if [ "$action" = read ]; then
  field body > "$file"
  exit
fi

number=$(field number)
if [ -n "$number" ]; then
  state=$(field state)
  gh issue edit "$number" --body-file "$file"
  if [ "$want $state" = "open closed" ]; then gh issue reopen "$number"; fi
  if [ "$want $state" = "closed open" ]; then gh issue close "$number"; fi
elif [ "$want" = open ]; then
  gh issue create --title "$TITLE" --body-file "$file" ${labels:+--label "$labels"}
fi
