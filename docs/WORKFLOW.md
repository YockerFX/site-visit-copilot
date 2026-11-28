# WORKFLOW — Hackathon Edition: Demo-first, gated, parallel

> Adapted from the Resilix workflow (spec-first, three-step cycle, gate map, night mode).
> **Deliberately stripped down:** Resilix is a product with users, bans, and a closed-source game; a
> hackathon is a prototype with a deadline. What gets dropped and why is covered in §8.
>
> **Reading order:** [`CLAUDE.md`](../CLAUDE.md) → this document.

---

## 0. The idea in one paragraph

**Correctness should be cheap to verify and hard to skip, even under time pressure.** Every
change passes a fast mechanical **gate** before it is committed; "it works" is claimed by the
machine, not the session. Work is sliced into **mini-plans** so multiple agents can build in
parallel without overwriting each other. Whoever builds something proves it in the running system.
Anything that hides a later failure (a guessed API shape, a skipped click test, a silent mock) is
a defect, not a shortcut. **Shortcuts are allowed as long as they are visible.**

---

## 1. Vocabulary

| Term | Meaning |
|---|---|
| **demo path** | The happy path the jury sees (CLAUDE.md header). The project's only true anchor. |
| **gate** | The fast mechanical suite before every commit (§2). |
| **evidence** | Screenshot, `curl` response, or log line from the running system. No evidence = not done. |
| **mini-plan** | ≤ 1 screen page: goal, files, interface, acceptance, abort. Tracked in GitHub Issues (label `plan`). |
| **Spike** | Timebox (15–30 min) in `scratch/` to resolve an unknown. Output is one line, no code on `main`. |
| **HACK** | Intentional shortcut, marked in code as `// HACK: <why>` and listed in `docs/DECISIONS.md`. |
| **STOP** | Real blocker that halts work instead of being silently patched (§6). |
| **parking lot** | Ideas that do not fit in the current slot. One line per idea, no code. |

---

## 2. The gate (map)

Three levels. **L1 is mandatory before every commit**, L2 before every merge to `main`, L3 before the demo.

| Level | Contents | Duration | When |
|---|---|---|---|
| **L1 — fast** | Typecheck + lint + unit tests for the touched area (`uv run ruff check . && uv run pytest -q`) | < 1 min | before **every** commit |
| **L2 — runs** | App boots via the start command, demo path clicked through once or run via script/`curl`, one piece of evidence observed | 2–5 min | before every merge to `main` |
| **L3 — demo** | Full demo path on the demo environment (deploy URL or demo laptop), with seeded data, fresh browser profile | 10 min | after feature freeze, before pitch, after every fix in the final stretch |

**Single-command gate** (set up at the start, 10 min investment): `scripts/gate.sh` or `bun run gate`,
which runs L1 across all areas and fails with exit ≠ 0. If possible, add a smoke script for L2
(`scripts/smoke.sh`: start server, health endpoint + one demo request, exit code).

**When the gate fails:** stop, do not hack it green. No `--no-verify`, no `skip`, no commented-out
test. Root cause not found in < 10 min → revert the last change, restart cleanly.

---

## 3. Anchors

A hackathon has few anchors, but they are strict: **one** source per anchor, drift = fix immediately
or STOP, and when changing intentionally, update all mirrors in the same commit.

| Anchor | Source | Drift means |
|---|---|---|
| **demo path** | CLAUDE.md header | demo path red on `main` → everything else stops, fix first |
| **API contract** | shared types (`<shared>/types.ts`) or `docs/API.md` | frontend and backend diverge → contract changes only in their own commit, updating both sides together |
| **DB schema** | single schema file / migration | schema change without seed update → demo data broken |
| **Env** | `.env.example` | variable in code, missing from example → next teammate is stuck for 20 min |
| **Seed data** | `<path>/fixtures/` + seed command | demo runs against random data → demo unpredictable |
| **HACK list** | `docs/DECISIONS.md` | `// HACK:` in code without a list entry → nobody knows what is real anymore |

---

## 4. Mini-plans

### 4.1 When

- Change > 2 files or touches an anchor from §3.
- Work to be handed off to an agent in parallel. **No plan, no agent**: otherwise the agent only
  has guesses and builds off target.

### 4.2 Plans live in GitHub Issues

One issue = one mini-plan. The issue list is the board: anyone (human or agent) sees at a glance which plan is where.

- **Create:** `gh issue create --label plan,<area> --title "P-NN <title>" --body-file -` with the template below. Template also in `.github/ISSUE_TEMPLATE/plan.md`.
- **Status = labels:** `status:draft` → `status:ready` → `status:in-progress` → closed (done). `status:blocked` for STOP findings, with the reason as a comment. Dropped = close with label `wontfix`.
- **Areas:** `ios`, `backend`, `backoffice`, `eval`, `infra`. Side challenges: `gemini`, `clickhouse`, `gradium`, `aikido`.
- **Claim:** whoever starts sets `status:in-progress` and assigns/comments "taken by <session/agent>, branch `<name>`".
- **Progress:** short comments on the issue (commit SHA + gate tail + evidence). The issue is the report.
- **Branch/PR:** branch `p-NN-<short>`; PR body contains `Closes #<n>`. Merging closes the issue.
- **Parking lot:** ideas go into issues with label `parking`, one line, no code. Not touched after feature freeze.
- **Dependencies:** "Depends on #n" in the body; never start a plan whose dependency is open unless the plan says it builds against a mock.

Overview commands: `gh issue list --label plan`, `gh issue list --label status:in-progress`, `gh issue view <n> --comments`.

Template:

```markdown
## Goal
One sentence. Which demo-path step does this enable or improve?

## Scope
Files/folders touched (complete list). Everything else is off-limits.

## Interface
Exact shapes: route + request/response JSON, Swift/TS types, DB columns. Example values.

## Acceptance
- [ ] Gate L1 green
- [ ] Evidence: <concrete, e.g. "curl POST /api/visits returns {id}", "screenshot shows 3 photos in slots">
- [ ] Demo path still green

## STOP
When the agent stops instead of improvising.

## Non-goals
What is explicitly not built.

Depends on: #n
```

### 4.3 Review (lightweight)

- **Self-check** is enough for clear plans within a single area: cold-start test ("could someone
  without this session execute the plan?"), complete file list, measurable acceptance criteria.
- **Peer check** (fresh agent, read-only, 5 min) only for: contract/schema changes, plans affecting
  multiple agents in parallel, and anything deployed publicly. Prompt: "Try to falsify the
  acceptance criteria; find missing files and shape gaps."
- **parking lot** as issues with label `parking`: every idea that comes up during planning and
  does not belong to the goal. Untouched after feature freeze.

---

## 5. Roles, model routing, agents

### 5.1 Roles

Condensed version of the Resilix three-step cycle. The core remains: **whoever builds does not
evaluate their own work alone.** What is dropped is the strict split into three sessions for every
small task.

1. **lead session (main session)** — holds the overall context: slices work into mini-plans, launches
   agents, integrates (merge, L2), evaluates evidence, maintains the demo path and HACK list. Writes
   code directly for small items and integration fixes.
2. **build agents** — fresh context, dedicated worktree, exactly one mini-plan. Build, gate,
   evidence, report.
3. **Review agent** — fresh context, read-only, before merges touching anchors and once before
   feature freeze across everything landed since the last review.

### 5.2 Model routing

| Step | Model | Invocation |
|---|---|---|
| lead session, planning, integration | Opus | Main session |
| Building a mini-plan | Opus (complex) / Sonnet (well-defined) | `Agent`, `isolation: worktree`; one agent = one plan |
| Peer check of a plan | Sonnet, fresh | `Agent` `general-purpose`, read-only |
| Review sweep | Opus or `/code-review` | on the landed diff |
| Fix wave | Sonnet/Opus | one agent per finding cluster |
| Codebase/docs search | Explore | `Agent` `subagent_type: Explore` |
| Research (API docs, libs) | Sonnet | `Agent` with web tools, parallel |

Rule of thumb: Opus where the whole context has to fit in one head (planning, integrating,
evaluating). Parallelizable build work goes to whatever model tier suffices for the plan.

### 5.3 Prompt contract for build agents

A build agent receives **exactly these blocks**:

```
ROLE: build agent. Read CLAUDE.md first, then the plan.
PLAN: issue #<n> (label status:ready); read it with `gh issue view <n>`
WORKTREE: <path>, branch <name>, based on main @ <sha>
GATE: <exact L1 command>; evidence per plan §Acceptance
ORDER: where logic branches write test first, then implementation, then gate, then commit. One commit per step.
ABORT: <from plan §Abort>. On STOP: commit current state (WIP branch), log finding in report, exit.
FORBIDDEN: files outside plan scope; new dependencies without rationale in report; suppression (--no-verify, @ts-ignore, skip);
           secrets in code/logs; contract/schema changes not in the plan; merging to main.
TIMEBOX: <e.g. 45 min>. Afterwards commit state and report, even if unfinished.
REPORT: per commit SHA + last lines of gate output; evidence (screenshot path / curl output) or "no evidence, because …";
        HACKs added; open items.
```

If any block is missing, the agent does not start. An agent without a plan is an experiment and
runs in `scratch/`.

### 5.4 Parallelism

- **One agent per plan, one worktree per agent.** Run in parallel only plans that **share no files**.
  Shared hotspots (router registration, shared types, schema, global CSS) belong to one plan or are
  stubbed upfront by the lead session so agents only fill in their own files.
- **Contract first:** For parallel frontend + backend, commit the shared types/shapes first (lead
  session, 10 min), then launch both agents against that commit. Frontend builds against a mock
  until backend lands.
- **Integration is sequential:** lead session merges one branch, runs L2, next.
- Run `git branch --show-current` before every commit.
- **Max 3–4 agents simultaneously.** More agents create more merge conflicts than progress.

### 5.5 Anyone who finds a plan defect

logs it in the report and follows §Abort of the plan. They do not invent a new plan mid-flight.
Small obvious gaps (missing import, typo in a shape) may be fixed and reported.

---

## 6. STOP findings

**Stop and escalate to the lead session/team:**
- External service is down, rate-limited, or returns a different format than assumed.
- Contract or schema would need to change, and the plan does not cover it.
- gate red with no identifiable cause after 10 min.
- Scope question that shifts the demo goal.
- Uncommitted work from someone else blocking the way.

**Not a STOP — keep going:** naming, styling details, choosing between two equivalent libs, missing
edge cases outside the demo path. Decide, add one line in DECISIONS.md, move on.

---

## 7. Schedule & final stretch

| Phase | Share of time | Contents |
|---|---|---|
| **Setup** | first ~10 % | Repo, start command, gate script, `.env.example`, seed, walking skeleton (UI → API → data, one click) on `main`, deploy target tested once |
| **Build** | ~60 % | mini-plans, parallel agents, sequential integration. Every 2–3 h: L2 on `main`, review sweep over landed code, fix wave |
| **Feature freeze** | Deadline − 2 h | No new features. Only bugs on the demo path, seed data, copy, visuals |
| **Harden** | − 2 h to − 30 min | L3 repeatedly, fallbacks for flaky external services (cached response/mock via env toggle), screenshots/video as backup, README |
| **Pitch** | last 30 min | Code freeze. Do not touch the demo environment. Tag last green commit (`git tag demo`) |

**Backup rule:** Always have a tagged green state and a recorded demo (video/GIF).
Live demo dies → video plays.

---

## 8. What is intentionally NOT adopted from Resilix

- **Strict three-step cycle with three fresh sessions for every plan.** Too expensive for 24–48 h.
  What remains: build agent ≠ evaluation, peer check only for contract/schema/public deploy.
- **D/P numbers with mandatory evidence for every figure and path.** Replaced by: evidence for
  system claims in the session, one line per decision.
- **Measurement logs in the repo** under `docs/messungen/`. Replaced by evidence in the agent
  report; screenshots only for demo docs.
- **Game traffic light, signature map, server policy checks, license headers, watchdogs.** Project-specific
  for a DLL in a closed-source game; no equivalent in a hackathon.
- **Product-depth security and privacy rules** (account ID rules, file allowlists, trust-boundary
  validation everywhere). Replaced by the mandatory minimum in CLAUDE.md §5.
- **Night mode with GitHub issue queue.** Replaced by GitHub Issues (label `plan`) as the board
  (a status field on the plan is enough). If running agents overnight: §5.3 still applies unchanged,
  merge to `main` only with green L2.

**What stays because it pays off even in 24 h:** gate before every commit, evidence instead of
claims, one agent = one plan = one worktree, contract first, sequential integration, STOP instead
of silent patching, honest reports.

---

## 9. Rules of conduct for autonomous sessions/agents

- **If the task is clear, finish it.** Do not ask back after every substep. Verify **and keep going**.
- **After a review comes the fix wave.** A findings list is the middle of the work, not the end.
- **A regression caused by your own fix means: revert the fix**, do not push through.
- **Stop only on real STOP findings (§6).**
- **Never guess external shapes.** Call it once for real, then build.
- **Report results honestly.** Failing tests with output, skipped steps as skipped, HACKs as HACKs.
  "Done" only when finished **and** backed by evidence.

**The discipline behind it: The gate is the same whether it is 2 PM or 4 AM.
Time pressure changes the pace and breadth, never the bar for "done".**
