# Decisions & HACKs

One line per decision. HACKs with file.

- 2026-11-28 Stack Python/FastAPI + single static HTML page: google-genai + Pydantic schemas, no frontend build.
- 2026-11-28 No OpenCV: photo quality (blur, reflection, finger, dark) comes from Gemini's triage call. Retrofit Laplacian check only if Gemini misses blur in eval.
- 2026-11-28 Model: Gemini at the core (Side Challenge "Best use of Gemini" requires Gemini in the live path).
- 2026-11-28 Storage: JSON on disk for the demo path, ClickHouse for evidence + eval runs. No additional SQLite.
- 2026-11-28 Side Challenges: Gemini, Aikido, Gradium (voice copilot), Vonage (2FA); include ClickHouse, park Tavily.
- 2026-11-28 Grounding: answer without an existing fact ID is set to `missing` in code, not left to the model.
- 2026-11-28 Repo goes public (Gemini condition): Reonic data under `data/reonic/` gitignored, hackathon-only.

- 2026-11-28 Photo and voice/transcript are linked by topic (every fact carries item_ids), not by timestamp: Reonic data has no link, AI images likely have no EXIF.

- 2026-11-28 Fact value vocabulary in `app/forms/fact_keys_v1.json` (type, allowed values, unit per key; German choice labels mapped to facts). Phone, cloud validation, fill and trigger rules all use these values.
- 2026-11-28 Until `schema.json` is mapped, checklist items are keyed by fact key (`mapping.csv` maps them to Reonic item ids later). Fill is deterministic reconcile over facts, no LLM call.
- 2026-11-28 Conflict rule: two observed sources (cloud, transcript, consultant answer) disagree on a non-numeric key -> `conflict`; a planner-confirmed fact (`source=user`, `validated=true`) is final. On-device vs cloud disagreement is not a conflict: cloud wins, disagreement logged for eval.

- 2026-11-28 Cross-check is deterministic: flags from trigger rules (shared with the phone) plus backend-only `app/forms/flag_rules_v1.json`, conflicts from fill, missing/unusable required slots. `needs_human` values (e.g. prior building year) count for rule conditions.
- 2026-11-28 Phone sends draft fact values as real types (bool, number), not strings: validation compares strictly.

- 2026-11-28 Reonic checklist (example, en) mapped in `app/forms/reonic_map_v1.json`: blocks PV and Heat pump (30 answerable items). Grid operator registration blocks are office paperwork and stay empty. The map holds item ids, titles and option texts only; the checklist file itself stays in gitignored `data/reonic/`.
- 2026-11-28 Vocabulary v1 aligned to Reonic options (timeline, ownership, tile type, distance buckets) and extended with transcript-only keys (`capture: transcript`) and a `text` type for Freetext items. "Meter cabinet replacement" is derived in code from age class, board material and fuse type.

## HACKs

(none yet)
- 2026-11-28 Pivot: native iOS app (SwiftUI, dev build on own iPhone, free Apple ID) for the consultant + web backoffice for the planner. Expo dropped: Expo Go audio/tunnel limits; Xcode needed for any dev build anyway.
- 2026-11-28 Backoffice: React + Vite + TypeScript + Tailwind + shadcn/ui (agents are fast with it; lockfile for Aikido).
- 2026-11-28 Plans live in GitHub Issues (label `plan`, status via labels), not in files.
- 2026-11-28 Repo language English (code, docs, commits, issues). Team chat German.
- 2026-11-28 Side challenges: Gemini, ClickHouse, Aikido, Gradium in; Tavily and Vonage parked.
- 2026-11-28 Research (Gemini-generated, unverified) lives outside the repo in ~/Downloads/research/out; verify model names/SDK versions against the real API before building.
- 2026-11-28 Security baseline (Issue #11 / Aikido): repo-tracked `.githooks/pre-commit` with `aikido-local-scanner`, ruff Bandit (`S`) rules in `pyproject.toml`, `app/security.py` (CORS/headers/safe upload paths), and GitHub Actions security gate.
- 2026-11-28 Security hardening (Issue #11): skip CSP on `/docs` and `/redoc`, set `allow_credentials=False` (keeping wildcard rejection), SHA-pin CI actions and `pip-audit==2.10.1`, add weekly Dependabot, and add `SECURITY` rule to `scripts/agy-issue.sh`.
- 2026-11-28 Aikido findings: agent scripts validate issue/PR numbers, accept only team-authored issues (prompt-injection guard), no .env copies into worktrees, GCP project from .env; curl|bash installer removed; Gemini cache Fernet-encrypted (key derived from GEMINI_API_KEY, 0600) and logs carry no prompt text. Accepted risk: `--dangerously-skip-permissions` for local headless agents (no CI, team-only issues, worktree-scoped). Not applicable: GitHub IP allow list (needs Enterprise Cloud).
- 2026-11-28 MODEL_FAST default gemini-4-hydrogen (fast, free tier per Google guide); gemini-3.8-flash is also listed by the API (#32) and stays a fallback via MODEL_FAST
- 2026-11-28 app/pipeline/run.py catches Exception per step (noqa BLE001): one failing step is recorded in progress and logged by type, the visit still returns a Result.
- 2026-11-28 Verified real Gemini API (#32): gemini-4-neon and gemini-4-hydrogen (plus gemini-4-argon, gemini-4-carbon, gemini-3.5-flash-lite, gemini-3.8-flash) are listed and answer; gemini-decision-1 is not in models.list(). Structured output via response_schema works unchanged in generate_json; added optional THINKING_LEVEL env override and empty-text check.
- 2026-11-28 Two-source confirmation for numbers applies only to keys with `"confirm": "two_sources"` (digits read from photos); stated numbers fill from one source. Bool key `roof.asbestos_suspect` merges with `"merge": "any_true"` so a second roof cannot be outvoted. A known client slot_id is final in validate.py.
