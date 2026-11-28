#!/bin/zsh
# Run one plan issue with an agy (Gemini) build agent in its own worktree. Usage: [BASE=<branch>] scripts/agy-issue.sh <issue-number> [model]
# BASE (default main) is the branch the worktree starts from and the PR targets, e.g. BASE=ai-layer/pipeline.
set -e
command -v agy >/dev/null || { echo "agy CLI not on PATH (install it from Antigravity first)" >&2; exit 1; }
N=$1; MODEL=${2:-gemini-4-hydrogen-high}; REPO=$(git rev-parse --show-toplevel); R=YockerFX/site-visit-copilot
BASE=${BASE:-main}; [[ "$BASE" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]*$ && "$BASE" != *..* ]] || { echo "unsafe BASE" >&2; exit 1; }
[[ "$N" =~ ^[0-9]+$ ]] || { echo "issue number must be numeric" >&2; exit 1; }
# Issue bodies become agent prompts: only accept plans written by the team (prompt-injection guard).
AUTHOR=$(gh issue view $N -R $R --json author -q .author.login)
[[ " YockerFX Matteomio16 r00tnomade 8dorik " == *" $AUTHOR "* ]] || { echo "issue author '$AUTHOR' not in team allowlist" >&2; exit 1; }
SLUG=$(gh issue view $N -R $R --json title -q .title | sed -E 's/^P-([0-9]+).*/p-\1/' | tr 'A-Z' 'a-z')
[[ "$SLUG" =~ ^p-[0-9]+$ ]] || { echo "issue title must start with P-<number>" >&2; exit 1; }
WT="$REPO/../svc-wt/$SLUG"; BR="$SLUG-i$N"
git -C "$REPO" fetch -q origin -- "$BASE"
git -C "$REPO" worktree prune
# --no-track: parallel launches otherwise race on writing upstream config into .git/config
if ! git -C "$WT" rev-parse --git-dir >/dev/null 2>&1; then
  if git -C "$REPO" show-ref -q --verify "refs/heads/$BR"; then git -C "$REPO" worktree add -q "$WT" "$BR"
  else git -C "$REPO" worktree add -q --no-track -b "$BR" "$WT" "origin/$BASE"; fi
fi
# No .env copy into worktrees: gates run without keys (MOCK_GEMINI / cache); real calls use --env-file "$REPO/.env".
[ -d "$REPO/data" ] && ln -sfn "$REPO/data" "$WT/data"
gh issue edit $N -R $R --remove-label status:ready --remove-label status:draft --add-label status:in-progress >/dev/null
gh issue comment $N -R $R --body "Taken by agy ($MODEL), branch \`$BR\`." >/dev/null
GCP_PROJECT=${GCP_PROJECT:-$(grep -E '^GCP_PROJECT=' "$REPO/.env" | cut -d= -f2)}; [ -n "$GCP_PROJECT" ] || { echo "set GCP_PROJECT in .env" >&2; exit 1; }
cd "$WT"
exec agy --dangerously-skip-permissions --project "$GCP_PROJECT" --model "$MODEL" -p "ROLE: build agent. Read CLAUDE.md and docs/WORKFLOW.md first, then the plan: run \`gh issue view $N -R $R\`.
WORKTREE: $WT, branch $BR, based on $BASE. Work only here.
GATE: the gate command for your area from CLAUDE.md section 1. Evidence as required by the plan's Acceptance.
ORDER: test first where logic branches, then implementation, then gate, then commit (English messages, prefix by area). One commit per step. Push the branch (git push -u origin $BR) and open a PR with 'Closes #$N' (gh pr create --base $BASE).
STOP: per the plan's STOP section. On STOP: commit WIP, comment the finding on issue #$N, add label status:blocked, end.
FORBIDDEN: files outside the plan's scope; suppressions; secrets in code/logs (never print .env); merging to main.
SECURITY: before every commit run ~/.local/bin/aikido-local-scanner pre-commit-scan . and uv run ruff check . ; never add a dependency without stating why in the PR.
TIMEBOX: 60 min.
REPORT: as a comment on issue #$N: commit SHAs + last lines of gate output, evidence (curl output / screenshot path), HACKs, open points." 
