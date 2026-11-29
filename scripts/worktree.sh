#!/bin/zsh
# Create a worktree for an issue and mark it in progress. Usage: scripts/worktree.sh <issue-number>
set -euo pipefail
N=${1:-}
[[ "$N" =~ ^[0-9]+$ ]] || { echo "issue number must be numeric" >&2; exit 1; }
REPO=$(git rev-parse --show-toplevel)
PARENT=$(dirname "$REPO")
R=YockerFX/site-visit-copilot
# Issue bodies become agent prompts: only accept plans written by the team (prompt-injection guard).
AUTHOR=$(gh issue view "$N" -R "$R" --json author -q .author.login)
case "$AUTHOR" in
  YockerFX|Matteomio16|r00tnomade|8dorik) ;;
  *) echo "issue author '$AUTHOR' not in team allowlist" >&2; exit 1 ;;
esac
SLUG=$(gh issue view "$N" -R "$R" --json title -q .title | sed -E 's/^P-([0-9]+).*/p-\1/' | tr 'A-Z' 'a-z')
[[ "$SLUG" =~ ^p-[0-9]+$ ]] || { echo "issue title must start with P-<number>" >&2; exit 1; }
WT="$PARENT/svc-wt/$SLUG"
BR="$SLUG-i$N"
[ -d "$WT" ] || git -C "$REPO" worktree add -q "$WT" -b "$BR" main
# No .env copy into worktrees: gates run without keys (MOCK_GEMINI / cache); real calls use --env-file "$REPO/.env".
[ -d "$REPO/data" ] && ln -sfn "$REPO/data" "$WT/data"
gh issue edit "$N" -R "$R" --remove-label status:ready --remove-label status:draft --add-label status:in-progress >/dev/null
echo "$WT"
