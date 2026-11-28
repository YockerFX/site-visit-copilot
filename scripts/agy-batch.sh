#!/bin/zsh
# Start several plan issues as parallel agy build agents, one log each. Usage: [BASE=<branch>] scripts/agy-batch.sh <issue>[:model] ...
# Only for issues that share no files (WORKFLOW 5.4); at most 4.
set -e
(( $# >= 1 && $# <= 4 )) || { echo "give 1 to 4 issues" >&2; exit 1; }
REPO=$(git rev-parse --show-toplevel); LOGS="$REPO/scratch/agy-logs"; mkdir -p "$LOGS"
for spec in "$@"; do
  N=${spec%%:*}; M=${spec#*:}; [[ "$M" == "$spec" ]] && M=""
  [[ "$N" =~ ^[0-9]+$ ]] || { echo "bad issue: $spec" >&2; exit 1; }
  "$REPO/scripts/agy-issue.sh" "$N" ${M:+"$M"} > "$LOGS/issue-$N.log" 2>&1 &
  echo "issue $N started (pid $!), log: scratch/agy-logs/issue-$N.log"
  sleep 8  # agy-issue.sh runs git fetch/worktree add; parallel starts collide on git lock files
done
wait
echo "all agents finished; check the PRs: gh pr list"
