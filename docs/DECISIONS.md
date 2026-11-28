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

## HACKs

(none yet)
- 2026-11-28 Pivot: native iOS app (SwiftUI, dev build on own iPhone, free Apple ID) for the consultant + web backoffice for the planner. Expo dropped: Expo Go audio/tunnel limits; Xcode needed for any dev build anyway.
- 2026-11-28 Backoffice: React + Vite + TypeScript + Tailwind + shadcn/ui (agents are fast with it; lockfile for Aikido).
- 2026-11-28 Plans live in GitHub Issues (label `plan`, status via labels), not in files.
- 2026-11-28 Repo language English (code, docs, commits, issues). Team chat German.
- 2026-11-28 Side challenges: Gemini, ClickHouse, Aikido, Gradium in; Tavily and Vonage parked.
- 2026-11-28 Research (Gemini-generated, unverified) lives outside the repo in ~/Downloads/research/out; verify model names/SDK versions against the real API before building.
- 2026-11-28 Security baseline (Issue #11 / Aikido): repo-tracked `.githooks/pre-commit` with `aikido-local-scanner`, ruff Bandit (`S`) rules in `pyproject.toml`, `app/security.py` (CORS/headers/safe upload paths), and GitHub Actions security gate.
- 2026-11-28 ClickHouse privacy & query rule (Issue #25 / #9): store only pseudonymous `visit_id`s in ClickHouse (no homeowner names, addresses, phones, emails, or raw PII); parameterized `clickhouse-connect` queries (`{param:Type}`) only, never string interpolation.
- 2026-11-28 Upload & API auth hardening (Issue #25): `app/uploads.py` validates magic bytes + `MAX_UPLOAD_MB` (default 15), strips EXIF/GPS and re-encodes images (incl. HEIC via `pillow-heif`) to JPEG, and provides `erase_visit_data`; `app/auth.py` enforces `hmac.compare_digest` Bearer `API_TOKEN` on `/api/*`.
