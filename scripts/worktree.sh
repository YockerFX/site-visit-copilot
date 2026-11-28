#!/bin/zsh
# Create a worktree for an issue and mark it in progress. Usage: scripts/worktree.sh <issue-number>
set -e
N=$1; REPO=$(git rev-parse --show-toplevel); R=YockerFX/site-visit-copilot
SLUG=$(gh issue view $N -R $R --json title -q .title | sed -E 's/^P-([0-9]+).*/p-\1/' | tr 'A-Z' 'a-z')
WT="$REPO/../svc-wt/$SLUG"; BR="$SLUG-i$N"
[ -d "$WT" ] || git -C "$REPO" worktree add -q "$WT" -b "$BR" main
cp "$REPO/.env" "$WT/.env"; [ -d "$REPO/data" ] && ln -sfn "$REPO/data" "$WT/data"
gh issue edit $N -R $R --remove-label status:ready --remove-label status:draft --add-label status:in-progress >/dev/null
echo "$WT"
