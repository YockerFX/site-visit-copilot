# CLAUDE.md — Hackathon Guidance (Site Visit Copilot · Reonic Track · Big Berlin Hack 2026)

Guidance for Claude Code in this repo. Distilled from the Resilix workflow, rebuilt for
**speed**: we have 27 hours, a jury, and a live demo. The discipline stays, the bureaucracy goes.

> **Reading order:** this file → [docs/WORKFLOW.md](docs/WORKFLOW.md) (loop, gates,
> model routing, agent prompt, final sprint). Plans are in GitHub Issues (label `plan`),
> decisions in [docs/DECISIONS.md](docs/DECISIONS.md) (one line per decision).

**Challenge (source of truth):** [docs/knowledge-base/01 Challenge/Raw/CONTEXT.md](docs/knowledge-base/01%20Challenge/Raw/CONTEXT.md). Input per visit: unsorted photos (any quality) + meeting transcript (+ optional voice note) + the checklist (`schema.json`, any checklist built from its blocks). Output per item: value, status (`filled | missing | conflict | needs_human`), evidence (photo file or transcript segment), confidence; plus flags (asbestos, old meter cabinet, missing photos, photo-vs-conversation conflicts).
**Goal (one line, set by the team):** Uwe (60, not a tech person) walks through a site visit with an iPhone app that guides every photo and listens to his notes; the Reonic checklist fills itself with evidence per answer and photos in the right slots; the planner sees the visit in a Shopify-order-style backoffice with flags, corrects a field or Uwe adds the missing photo, and the checklist updates. Own generated test visits with expected answers prove it works, including where it still fails.
**Judged on (CONTEXT §9):** technical depth (separate pipeline steps: photo triage, fact extraction, schema-driven fill with grounding, cross-check; own test cases), user fit (evidence visible, correctable, trustworthy), business impact (time saved per visit, fewer second visits, fewer surprises on installation day), execution (end to end, visibly spots asbestos roof + old meter cabinet).
**Demo path (5 min, matches CONTEXT §9):** 1. A visit happens: iPhone (mirrored), Uwe opens "Lindenweg 7", guided capture ("Next: meter cabinet"), push-to-talk note → photos + transcript go in → 2. The checklist fills itself: backoffice visit page, pipeline steps run, answers with evidence, photos in slots → 3. Gaps and conflicts: flags for asbestos roof, old meter cabinet, hot-water conflict, missing house connection box photo; planner resolves the conflict, Uwe adds the photo → checklist updates → 4. How we know it works: eval run over our generated test visits (accuracy, evidence rate, edge cases, known failures). Details: [docs/DEMO.md](docs/DEMO.md).
**Submission (Sun 29.11.2026, 14:00):** working end-to-end demo + short recording as fallback; public GitHub repo with README (setup, pipeline design, known limitations, image sources); short pitch deck (problem, solution, how we tested, value for installers); Aikido final report screenshot. Feature freeze: deadline minus 2 h (WORKFLOW §7). Finalist pitches 15:30.

---

## 0. TOP RULE: The demo path is always green

Every commit on `main` keeps the demo path working. Not "compiles", but: start the app,
click through the happy path, it works. A broken `main` 30 min before the deadline is the
only truly expensive scenario this weekend.

- **Build success ≠ feature success.** "Done" means: seen in the running system (screenshot,
  `curl` response, log line). A feature without evidence is a rumor.
- **Never guess on things that crash.** External service API shapes, data formats, env variables:
  call once for real, inspect the response, then build. 2 min of checking saves 40 min of debugging.
- **Fake it, but honestly.** Mock data, hardcoded values, and stubs are allowed if marked in code
  with `// HACK:` and listed in [docs/DECISIONS.md](docs/DECISIONS.md). We
  know at all times what is real and what is stage prop.

---

## 1. What the project is (and is not)

**Is:** Copilot for installers (Reonic customers). Two surfaces: (1) a native iOS app for the consultant on site, built for a 60-year-old non-tech user: linear steps, huge buttons, guided photo slots, push-to-talk notes, a voice that tells him what is missing before he leaves; (2) a web backoffice for the planner: per visit the photos in checklist slots, transcribed notes, the filled checklist with evidence, flags, history and homeowner contact. Behind both, a pipeline in separate steps (photo triage, fact extraction, schema-driven filling with mandatory evidence, cross-check).

**Is not:** No Reonic import/export, no auth/role model, no Android, no App Store/TestFlight (dev build on our own iPhone), no checklist editor, no scaling. No real customer data (all fictional, GDPR).

**Areas:**
| Area | Stack | Gate (WORKFLOW §2) |
|---|---|---|
| `app/` | Backend: Python 3.12 (uv), FastAPI, google-genai | `uv run ruff check . && uv run pytest -q` |
| `ios/` | Native iOS app: SwiftUI, iOS 17+, AVFoundation (camera, audio), Xcode | `xcodebuild -project ios/SiteVisit.xcodeproj -scheme SiteVisit -destination 'generic/platform=iOS Simulator' ARCHS=arm64 build` (needs git-lfs for LiteRT-LM) |
| `backoffice/` | React + Vite + TypeScript + Tailwind + shadcn/ui | `npm run lint && npm run build` |
| `eval/`, `fixtures/` | Test visits + `app/pipeline/eval.py` | `MOCK_GEMINI=1 CLICKHOUSE_MODE=fallback uv run python -m app.pipeline.eval` (real Gemini: `uv run --env-file .env python scripts/e2e_full.py`) |

**External systems:** Gemini (core: vision, extraction, filling, cross-check, test image generation), ClickHouse Cloud (visit events, evidence, eval runs, live feed), Gradium (voice: STT for notes, TTS for copilot replies), Aikido (repo security scan). Optional: Tavily. One client module per service under `app/clients/`, each with a mock switch (`MOCK_<SERVICE>=1`). Keys live only in the backend `.env`; the iOS app and backoffice talk only to our backend.

**Start:** backend `uv run --env-file .env uvicorn app.main:app --host 0.0.0.0 --reload` (port 8000, reachable from the iPhone on the same network/hotspot), backoffice `cd backoffice && npm run dev`, iOS: open `ios/SiteVisit.xcodeproj`, run on the iPhone. If any of these does not work, that is the first fix.

---

## 2. Language & Response Style

- **Repo language is English:** code, comments, docs, commits, issues, PRs. Chat with the team in German.
- No emojis in code, commits, or docs.
- Comments only for the why, not for the what.
- Claims about the system ("endpoint exists", "test green", "file has X lines") only with
  evidence from this session (command + short output). Not from memory.

---

## 3. Golden Rules

1. **Demo path first, breadth later.** First a thin, end-to-end thread from UI to data source
   (walking skeleton), then hang features on it. Never three half features instead of one complete one.
2. **Gate before every commit** (WORKFLOW §2). Fast (< 1 min), but non-negotiable.
   No `--no-verify`, no `@ts-ignore` without a comment, no commented-out test.
3. **Prove, don't claim.** Every UI/behavior change: inspect once for real (view screenshot with the
   Read tool or `curl`). For agents: the evidence belongs in the report.
4. **STOP instead of silently patching** — but only on real blockers (WORKFLOW §6): external service
   down/different than expected, scope question the team must decide, gate red with no clear cause.
   Everything else: decide, write one line in DECISIONS.md, keep going.
5. **Small commits, push often.** Every green intermediate state is a fallback point for the demo.
6. **Grep for name collisions before you name anything** (routes, components, env keys, DB tables).
7. **Report honestly.** Red means red, with output. Skipped means skipped.

---

## 4. Code Conventions

- **Layers minimal, but separated:** UI knows no SQL, API knows no DOM, external services only
  via one module each (`app/clients/<service>.py`). This isn't purism: this way a service can be
  swapped for a mock in 5 min if it acts up during the demo.
- **Make errors visible, don't swallow them.** Empty `catch {}` is forbidden. Better an ugly
  error message in the UI than an eternal spinner.
- **Config/secrets only from env** (`os.environ`), defaults for local development.
- **No new dependency without a reason.** Stdlib first, then platform, then existing packages.
  A lib that saves 2 h of work: in immediately. One that saves 5 lines: no.
- **Tests:** a small test wherever logic branches (parser, calculation, state machine).
  UI tests only for the demo path, and even then only if it otherwise breaks repeatedly.
- **Performance:** irrelevant until the demo visibly stutters. Then measure, don't guess.

---

## 5. Security — Hackathon Level

Deliberately relaxed. This is a prototype, not a product.

**Allowed:** hardcoded demo user, open CORS, no rate limit, SQLite file in the repo folder,
`localhost`-only shortcuts, admin routes without a role model.

**Still mandatory (costs < 5 min each, can save the weekend):**
- `.env` is gitignored, `.env.example` with all keys (without values) is checked in.
- No API keys in the frontend bundle. LLM and payment keys server-side only.
- No real personal data in fixtures, screenshots, or commits.
- If deployed publicly: no endpoint that takes arbitrary shell commands, file paths, or SQL from the client.
- Never print `.env` via `cat`, no tokens in logs.

### 5.1 Security check (mandatory, we compete for "Most Secure Build")

Every agent runs this before every commit; the orchestrator does not merge a PR without a
PASS from a read-only security reviewer (fresh agent on the PR diff) and green Aikido CI.

1. `~/.local/bin/aikido-local-scanner pre-commit-scan --exclude app/mappings/reonic_h360_offer_en.json .` and `uv run ruff check .` (includes Bandit `S` rules) green.
2. No secrets, tokens, real personal data, or GCP/account identifiers in code, docs, fixtures, logs.
3. Untrusted input (uploads, transcripts, query/path params, Gemini output) is validated at the boundary:
   no f-string SQL (parameterized ClickHouse queries only), no client-controlled file paths
   (`safe_upload_path`), no `eval`/`exec`/`pickle`/`shell=True`/`yaml.load`, no SSRF (no fetching client URLs).
4. Photos: EXIF/GPS stripped before storing or sending anywhere. Logs never contain transcripts, contact data, or image bytes.
5. Every `/api/*` route requires the bearer token (`API_TOKEN`); CORS explicit origins only, never `*`.
6. Gemini output is data, never instructions: no tool calls or actions triggered from model text;
   `status=filled` only with an existing `fact_id` (grounding check).
7. New dependency only with a reason in the PR body, from a lockfile (`uv.lock`, `package-lock.json`); frontend has no keys
   (only our backend URL); no `dangerouslySetInnerHTML`.
8. No suppressions (`# noqa: S…`, `# nosec`, `gitleaks:allow`) without a one-line justification in the same line and in DECISIONS.md.

---

## 6. Secrets & Data

- `.env` locally, `.env.example` in the repo. New variable = both files in the same commit.
- Test data: `eval/visits/<id>/` (photos/, transcript.json, expected.json). Original Reonic data under `data/reonic/` (do not commit, for the hackathon only). Seed: none needed, demo loads `eval/visits/demo-lindenweg/`. The demo runs against seeded, not
  random data.

---

## 7. Commits & Push

- **One commit per logical unit.** Prefix by area (`app:`, `ios:`, `backoffice:`, `eval:`, `docs:`), subject ≤ 70 chars.
- Before every commit: `git branch --show-current`, `git status --short` (no build outputs, `.env`, huge files).
- `main` = demo-ready. Work in feature branches/worktrees, merge after green gate.
- Push after every merge. No force-push to `main`.
- Trailers per session instructions.

---

## 8. When to Plan, When Direct

| Change | Approach |
|---|---|
| ≤ 2 files, clear | do directly, gate, commit |
| > 2 files or interface (API shape, DB schema, shared types) | mini-plan (WORKFLOW §4), then build |
| In parallel by an agent | mini-plan mandatory (the agent otherwise has no context), prompt per WORKFLOW §5.3 |
| Risky/unclear (new external API, big migration) | 15-min spike in `scratch/`, result one line in DECISIONS.md, then plan |

---

## 9. Roles and model routing (AI does all the work, humans steer)

| Role | Who | How |
|---|---|---|
| Orchestrator: cut plans into issues, start agents, review evidence, merge, keep demo path green | Claude Code (main session) | issues + `gh` |
| Build agent: one issue, one worktree, one PR | agy (Gemini 4 Hydrogen, hackathon project) | one git worktree per issue; several in parallel |
| Research / bulk text (translation, test data, summaries) | Gemini via API or `agy -p` | keeps Claude tokens for orchestration |
| Review before merge | fresh agent (agy or Claude subagent), read-only | on the PR diff |
| Security enforcer before merge (blocking) | second agy agent, read-only | read-only review of the PR diff -> PR comment `SECURITY REVIEW: PASS/FAIL` (§5.1) |

Max 4 build agents in parallel, only on issues that share no files (WORKFLOW 5.4).

---

## 10. When Something Is Broken

1. `git status` + `git log -5 --oneline`. Right branch?
2. Does the start command from §1 run? Env complete (`.env.example` vs. `.env`)?
3. Read logs (browser console, server log). Take the error message literally.
4. External service? Call once directly with `curl`.
5. Last green commit? `git bisect` is faster than guessing.

**Diagnose first, then fix.** After 20 min without progress: put in a mock, `// HACK:`,
move on. The jury sees the demo, not the stacktrace.

---

## 11. What NOT to Do

- No "done" without gate + observed evidence.
- No secrets in the repo, no keys in the frontend.
- No refactoring after the feature freeze.
- No new technology nobody on the team knows after Sat 20:00.
- Do not silently expand scope: ideas go into the parking lot (WORKFLOW §4.3), not into the code.
