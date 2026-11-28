#!/bin/zsh
# Live view of running build agents. Usage: scripts/agy-live.sh [seconds]   (Ctrl-C to quit)
# Per agent worktree: last log lines, changed files (uncommitted + committed on the branch), latest commit.
REPO=$(git rev-parse --show-toplevel); WTS="$REPO/../svc-wt"; LOGS="$REPO/scratch/agy-logs"; EVERY=${1:-5}
while true; do
  out=$(
    print "agents  $(date +%H:%M:%S)  (refresh ${EVERY}s, Ctrl-C quits)"
    for wt in "$WTS"/p-*(N/); do
      br=$(git -C "$wt" branch --show-current 2>/dev/null) || continue
      n=${br##*-i}; log="$LOGS/issue-$n.log"
      print "\n=== $br  (issue #$n) ==="
      print "last commit: $(git -C "$wt" log -1 --format='%h %ar %s' 2>/dev/null)"
      print "changed vs base:"; git -C "$wt" diff --stat origin/ai-layer/pipeline 2>/dev/null | tail -n 8 | sed 's/^/  /'
      print "uncommitted:"; git -C "$wt" status --short 2>/dev/null | head -n 8 | sed 's/^/  /'
      [[ -f "$log" ]] && { print "log ($(wc -l < "$log" | tr -d ' ') lines):"; tail -n 4 "$log" | cut -c1-160 | sed 's/^/  /'; }
    done
  )
  clear; print -r -- "$out"; sleep $EVERY
done
