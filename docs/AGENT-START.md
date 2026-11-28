# Starting a build agent (Antigravity app or agy CLI)

Open one workspace per issue (git worktree, so agents never share files):

    scripts/worktree.sh <issue-number>    # prints the folder to open in Antigravity

Then paste this as the agent's first message (replace N):

> Read CLAUDE.md and docs/WORKFLOW.md. Your plan is GitHub issue #N: run `gh issue view N -R YockerFX/site-visit-copilot`.
> Work only in this worktree and only on the files in the plan's Scope. Gate before every commit (CLAUDE.md section 1).
> Commit in English with area prefix, push the branch, open a PR with "Closes #N". Never merge to main, never print .env.
> On a STOP condition: commit WIP, comment the finding on issue #N, add label status:blocked, stop.
> When done, comment on issue #N: commit SHAs, last gate lines, evidence (curl output / screenshot), HACKs, open points.

Headless alternative: `scripts/agy-issue.sh N` does the same with the agy CLI.
