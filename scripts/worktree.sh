#!/bin/zsh
# Create a worktree for an issue and mark it in progress. Usage: scripts/worktree.sh <issue-number>
set -e
N=$1; REPO=$(git rev-parse --show-toplevel); R=YockerFX/site-visit-copilot
[[ "$N" =~ ^[0-9]+$ ]] || { echo "issue number must be numeric" >&2; exit 1; }
# Issue bodies become agent prompts: only accept plans written by the team (prompt-injection guard).
AUTHOR=$(gh issue view $N -R $R --json author -q .author.login)
[[ " YockerFX Matteomio16 r00tnomade 8dorik " == *" $AUTHOR "* ]] || { echo "issue author '$AUTHOR' not in team allowlist" >&2; exit 1; }
SLUG=$(gh issue view $N -R $R --json title -q .title | sed -E 's/^P-([0-9]+).*/p-\1/' | tr 'A-Z' 'a-z')
[[ "$SLUG" =~ ^p-[0-9]+$ ]] || { echo "issue title must start with P-<number>" >&2; exit 1; }
WT="$REPO/../svc-wt/$SLUG"; BR="$SLUG-i$N"
[ -d "$WT" ] || git -C "$REPO" worktree add -q "$WT" -b "$BR" main
# No .env copy or data/ symlink into worktrees: gates run without keys/private fixtures; real calls use --env-file "$REPO/.env".
gh issue edit $N -R $R --remove-label status:ready --remove-label status:draft --add-label status:in-progress >/dev/null
echo "$WT"
