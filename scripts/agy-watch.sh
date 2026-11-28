#!/bin/zsh
# Hands-off agent loop for the Mac. Every 60 s:
#  - start open plan issues labeled `agent:auto` + `status:ready` as agy build agents (max 4 at once);
#    BASE and model are read from the issue's "Run with:" line
#  - a launch that dies before claiming its issue gets a comment with the log tail and label status:blocked
#  - run scripts/agy-security-review.sh once on each open PR into ai-layer/pipeline that has no review yet
# Usage: scripts/agy-watch.sh   (leave it running in its own terminal tab; Ctrl-C stops it, agents keep running)
set -u
command -v agy >/dev/null || { echo "agy CLI not on PATH (install it from Antigravity first)" >&2; exit 1; }
REPO=$(git rev-parse --show-toplevel); R=YockerFX/site-visit-copilot; LOGS="$REPO/scratch/agy-logs"; mkdir -p "$LOGS"
MAX=4; REVIEW_BASE=ai-layer/pipeline
typeset -A PIDS
log() { print -r -- "$(date +%H:%M) $*"; }
redact() { sed -E 's/AIza[0-9A-Za-z_-]{20,}/<redacted>/g; s/(KEY|TOKEN|SECRET)=[^ ]*/\1=<redacted>/g'; }
while true; do
  for n in ${(k)PIDS}; do
    kill -0 ${PIDS[$n]} 2>/dev/null && continue
    unset "PIDS[$n]"
    if gh issue view $n -R $R --json labels -q '.labels[].name' | grep -qx 'status:ready'; then
      { print "Auto-launch failed before the agent claimed this issue. Log tail:"; print '```'; tail -n 12 "$LOGS/issue-$n.log" | redact; print '```'; } > "$LOGS/fail-$n.md"
      gh issue comment $n -R $R --body-file "$LOGS/fail-$n.md" >/dev/null
      gh issue edit $n -R $R --remove-label status:ready --add-label status:blocked >/dev/null
      log "#$n launch FAILED (commented on the issue)"
    else
      log "#$n agent finished"
    fi
  done
  if (( ${#PIDS} < MAX )); then
    for n in $(gh issue list -R $R --state open --label plan --label status:ready --label agent:auto --json number -q '.[].number'); do
      (( ${#PIDS} >= MAX )) && break
      [[ -n ${PIDS[$n]:-} ]] && continue
      body=$(gh issue view $n -R $R --json body -q .body)
      base=$(print -r -- "$body" | grep -oE 'BASE=[A-Za-z0-9._/-]+' | head -1 | cut -d= -f2)
      model=$(print -r -- "$body" | grep -oE "agy-issue\.sh $n gemini-[a-z0-9.-]+" | head -1 | awk '{print $3}')
      BASE=${base:-main} "$REPO/scripts/agy-issue.sh" $n ${model:+$model} > "$LOGS/issue-$n.log" 2>&1 &
      PIDS[$n]=$!; log "#$n started base=${base:-main} model=${model:-default}"
      sleep 8  # git fetch/worktree add in agy-issue.sh must not overlap
    done
  fi
  for pr in $(gh pr list -R $R --state open --base $REVIEW_BASE --json number -q '.[].number'); do
    [[ -f "$LOGS/review-$pr.started" ]] && continue
    gh pr view $pr -R $R --json comments -q '.comments[].body' | grep -q '^SECURITY REVIEW:' && continue
    touch "$LOGS/review-$pr.started"
    "$REPO/scripts/agy-security-review.sh" $pr > "$LOGS/review-$pr.log" 2>&1 &
    log "PR #$pr security review started"
  done
  sleep 60
done
