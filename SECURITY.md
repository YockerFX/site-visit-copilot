# Security Policy

## Reporting a vulnerability

Please do not open a public issue. Use the "Report a vulnerability" button under the
repository's Security tab to open a private security advisory. We will acknowledge the
report and follow up there.

## Scope

This is a hackathon prototype (Big Berlin Hack 2026). In scope: the FastAPI backend (`app/`),
the web backoffice (`backoffice/`) and the iOS app (`ios/`). Out of scope: third-party
services (Gemini, ClickHouse Cloud, Gradium) and the fictional demo data. There are no
supported release branches; only `main` receives fixes.

## Controls (details in README section 4)

- Bearer `API_TOKEN` on all `/api/*` routes and signed session tokens with roles
  (consultant, planner); explicit CORS origins only.
- EXIF/GPS stripping of uploaded photos, magic-byte and size checks on uploads.
- Parameterized ClickHouse queries only, PII redaction before telemetry writes.
- Grounding rule: a checklist answer is `filled` only when it cites an existing fact.
- Pre-commit scanner (`.githooks/pre-commit`, `aikido-local-scanner`) and `ruff` with Bandit rules.
- CI security workflow (`.github/workflows/security.yml`) with dependency audits.
