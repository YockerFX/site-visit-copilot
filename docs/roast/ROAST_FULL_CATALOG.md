# Complete 52-Agent Net-New Codebase Roast Catalog (`YockerFX/site-visit-copilot`)

> **Snapshot:** Cross-checked against `origin/main` (`d176b59`), **38 open GitHub issues (`#1`–`#51`)**, **open PR #35 (`feat/ios-site-visit-app` — full native SwiftUI iOS app)**, **PR #29**, and unmerged remote branches (`p-06-gradium-voice`, `p-15-i25`, `p-28-i32`).  
> **Net-New Findings Retained:** **484** (`P0-BLOCKER: 82`, `P1-HIGH: 215`, `P2-MEDIUM: 162`, `P3-NIT: 25`) · **Removed (already tracked/fixed):** **22**  
> **Companion Executive Summary:** [ROAST_REPORT.md](./ROAST_REPORT.md)  
> **Security Hygiene:** All credential values scrubbed (`<REDACTED>`); zero secrets included.

## Excluded Findings (Already Tracked in Open GitHub Issues or Implemented in Open PRs)

The **22** findings below were removed from the net-new catalog after cross-checking against all **38 open GitHub issues (`#1`–`#51`)**, **open PR #35 (`feat/ios-site-visit-app`) / PR #29**, and active remote branches (`origin/main` at `d176b59`, `origin/p-06-gradium-voice`, `origin/p-15-i25`, `origin/p-28-i32`).

| ID | Original Severity | Disposition | GitHub Ref(s) | Original Finding |
| :--- | :---: | :--- | :---: | :--- |
| `R01.10` | `P3-NIT` | Open Issue | #25 | Upload size limits are hardcoded literals instead of configurable environment variables |
| `R02.4` | `P1-HIGH` | Open Issue | #38, #49 | Unbounded await file.read() OOM vector and absolute server path leaked in storage_uri |
| `R02.5` | `P1-HIGH` | Open Issue | #36, #37, #38, #51 | Zero auth/rate-limiting across all 17 endpoints and unauthenticated global checklist hijack |
| `R03.2` | `P0-BLOCKER` | Open Issue | #36, #25 | Complete Auth Regression: Zero Authentication on All 16 /api/* Endpoints |
| `R03.3` | `P0-BLOCKER` | Open Issue | #40, #48 | Dead-Code Fernet Cache Encryption (Plaintext on Disk) & Prompt Logging Regression |
| `R03.4` | `P1-HIGH` | Open Issue | #41, #25 | HEIC Skips EXIF Stripping, Fail-Open Pillow Fallback, and Surviving JPEG Comments |
| `R03.5` | `P1-HIGH` | Open Issue | #38, #39 | Unbounded Upload Buffering Before Size Check & Unhandled Pillow Decompression Bombs |
| `R03.6` | `P1-HIGH` | Open Issue | #48, #47, #51 | Un-gitignored data/visits/ Persistence & Incomplete PII Redaction in Audit Logs |
| `R03.7` | `P1-HIGH` | Open Issue | #51 | visit_id Regex Mismatch Allows "." Root Write & Silently Bypasses Locks/Audit Log |
| `R08.3` | `P1-HIGH` | Open Issue | #40 | Encrypted Cache is Dead Security Theater; 77 Plaintext Cache Files Dump PII to Disk |
| `R14.1` | `P0-BLOCKER` | Open Issue | #51 | Pass 1 (`decision1_pass1_d3`) never receives photo bytes and 100% of its answers are thrown away in production |
| `R18.1` | `P0-BLOCKER` | Open Issue | #40 | Fernet cache encryption is 100% dead code — all 77 files in cache/gemini/ are plaintext JSON containing customer PII |
| `R23.4` | `P1-HIGH` | Open Issue | #42 | ch_bootstrap.py unconditionally opens 0.0.0.0/0 public internet ingress on ClickHouse Cloud |
| `R25.1` | `P0-BLOCKER` | Open PR / Branch | PR #35, PR #29 | Phantom iOS App & Xcode Project in CLAUDE.md Does Not Exist on Main |
| `R26.3` | `P1-HIGH` | Open Issue | #51 | Fire-and-forget `void syncItemPatch` silently swallows backend failures with zero optimistic rollback |
| `R27.2` | `P0-BLOCKER` | Open Issue | #51 | Fire-and-forget `void syncItemPatch` silently drops backend errors and falsely toasts success |
| `R34.5` | `P2-MEDIUM` | Open Issue | #51 | Premature Toast Notification on Unhandled Clipboard Failure |
| `R45.1` | `P0-BLOCKER` | Open Issue | #40 | Security Theater: test_gemini_cache tests dead Fernet encryption stubs while production caches unencrypted plaintext |
| `R45.3` | `P1-HIGH` | Open Issue | #40 | Cache Tampering: LLM response cache lacks cryptographic integrity or signature verification |
| `R45.7` | `P2-MEDIUM` | Open Issue | #48 | Shallow Key-Based PII Redaction Misses Free-Text and Common Field Aliases |
| `R49.1` | `P0-BLOCKER` | Open Issue | #40 | README claims Fernet-encrypted 0o600 LLM cache, but encryption code is dead and 77 plaintext JSON files exist on disk |
| `R49.2` | `P0-BLOCKER` | Open Issue | #12 | README completely omits the mandatory 'Known Limitations' section required by CONTEXT.md §11 |

---

## Table of Contents

- [Wave 1: Core Backend, API, Contracts, Security & Hygiene (R01–R08)](#wave-1-core-backend-api-contracts-security--hygiene-r01r08)
  - **R01** (6.5/10 | Net-New P0=0, P1=3, P2=5, P3=1) — Roast 01: FastAPI Main & Config
  - **R02** (4.5/10 | Net-New P0=1, P1=3, P2=3, P3=1) — Roast 02: FastAPI Routes & SSE
  - **R03** (4/10 | Net-New P0=1, P1=1, P2=2, P3=0) — Roast 03: Security, Uploads & Secrets
  - **R04** (5.8/10 | Net-New P0=1, P1=3, P2=5, P3=1) — Roast 04: Reonic Schema & Common Contracts
  - **R05** (4.5/10 | Net-New P0=1, P1=4, P2=4, P3=1) — Roast 05: Canonical Keys & D2 Contracts
  - **R06** (2/10 | Net-New P0=5, P1=4, P2=1, P3=0) — Roast 06: Backend UI Views vs Frontend Types
  - **R07** (8.5/10 | Net-New P0=0, P1=2, P2=2, P3=1) — Roast 07: Reonic Mapping JSON Audit
  - **R08** (4.5/10 | Net-New P0=2, P1=2, P2=4, P3=0) — Roast 08: Packaging, Deps & Repo Hygiene
- [Wave 2: 9-Stage Pipeline, Eval Harness & Gemini Client (R09–R18)](#wave-2-9-stage-pipeline-eval-harness--gemini-client-r09r18)
  - **R09** (5.5/10 | Net-New P0=0, P1=6, P2=3, P3=1) — Roast 09: Checklist Compiler
  - **R10** (5.5/10 | Net-New P0=1, P1=5, P2=3, P3=0) — Roast 10: D3 Pre-Visit Engine
  - **R11** (4/10 | Net-New P0=2, P1=6, P2=2, P3=0) — Roast 11: D2 Ingest & Transcript/Vision Intake
  - **R12** (4.5/10 | Net-New P0=2, P1=5, P2=3, P3=0) — Roast 12: Canonical Fact Layer & Fusion
  - **R13** (4/10 | Net-New P0=3, P1=5, P2=2, P3=0) — Roast 13: Deterministic Rules & Conditional DAG
  - **R14** (4.5/10 | Net-New P0=2, P1=5, P2=2, P3=0) — Roast 14: Gemini Decision-1 Adjudicator
  - **R15** (5.5/10 | Net-New P0=1, P1=6, P2=3, P3=0) — Roast 15: Checklist Y Projector & Strict Export
  - **R16** (4.5/10 | Net-New P0=3, P1=5, P2=2, P3=0) — Roast 16: Pipeline Orchestrator
  - **R17** (3.5/10 | Net-New P0=3, P1=4, P2=2, P3=0) — Roast 17: Eval Harness & Golden Fixtures
  - **R18** (4.5/10 | Net-New P0=1, P1=4, P2=2, P3=0) — Roast 18: Gemini Client & Local Cache
- [Wave 3: ClickHouse, VisitStore, Bridges, Seed Data & Tooling (R19–R25)](#wave-3-clickhouse-visitstore-bridges-seed-data--tooling-r19r25)
  - **R19** (4.5/10 | Net-New P0=2, P1=5, P2=3, P3=0) — Roast 19: ClickHouse SQL, Schema & MVs
  - **R20** (4.5/10 | Net-New P0=2, P1=3, P2=4, P3=1) — Roast 20: ClickHouse Resilience & Event Loop
  - **R21** (4.5/10 | Net-New P0=0, P1=7, P2=3, P3=0) — Roast 21: VisitStore Persistence & PII
  - **R22** (3.5/10 | Net-New P0=2, P1=5, P2=3, P3=0) — Roast 22: Live Bridge, SSE Bus & Protocols
  - **R23** (5.8/10 | Net-New P0=1, P1=2, P2=6, P3=0) — Roast 23: ClickHouse Bootstrap & Seed Scripts
  - **R24** (5.5/10 | Net-New P0=1, P1=2, P2=3, P3=2) — Roast 24: Open-Data Seed & Provenance
  - **R25** (3.5/10 | Net-New P0=1, P1=4, P2=4, P3=0) — Roast 25: Tooling, Hooks & Repo Scripts
- [Wave 4: Backoffice React / Vite / TypeScript Frontend (R26–R35)](#wave-4-backoffice-react--vite--typescript-frontend-r26r35)
  - **R26** (4.5/10 | Net-New P0=2, P1=4, P2=3, P3=0) — Roast 26: Backoffice App.tsx & Build Config
  - **R27** (2.5/10 | Net-New P0=1, P1=4, P2=3, P3=1) — Roast 27: Backoffice API Client & Utilities
  - **R28** (3.5/10 | Net-New P0=2, P1=3, P2=4, P3=1) — Roast 28: Backoffice Demo Visits Data
  - **R29** (4.5/10 | Net-New P0=2, P1=3, P2=4, P3=1) — Roast 29: Backoffice ChecklistCard
  - **R30** (4.5/10 | Net-New P0=1, P1=4, P2=4, P3=1) — Roast 30: Backoffice PhotoSlots & EvidenceModal
  - **R31** (4.8/10 | Net-New P0=1, P1=4, P2=4, P3=1) — Roast 31: Backoffice Status, Flags & RightSidebar
  - **R32** (3.8/10 | Net-New P0=2, P1=4, P2=3, P3=1) — Roast 32: Backoffice Modals & WorkflowHandoffBar
  - **R33** (4.5/10 | Net-New P0=0, P1=3, P2=6, P3=1) — Roast 33: Backoffice TopBar, Timeline & CopilotBar
  - **R34** (3.5/10 | Net-New P0=0, P1=3, P2=3, P3=2) — Roast 34: CustomerSupportPanel & CSS
  - **R35** (4/10 | Net-New P0=3, P1=5, P2=2, P3=0) — Roast 35: Backoffice Judge UX & Demo Critique
- [Wave 5: Live-Copilot Field App & Mobile Web Client (R36–R42)](#wave-5-live-copilot-field-app--mobile-web-client-r36r42)
  - **R36** (4.5/10 | Net-New P0=1, P1=6, P2=3, P3=0) — Roast 36: Live-Copilot Core Session & Processors
  - **R37** (5.5/10 | Net-New P0=1, P1=4, P2=2, P3=1) — Roast 37: Live-Copilot Model Backends
  - **R38** (3/10 | Net-New P0=1, P1=4, P2=4, P3=0) — Roast 38: Live-Copilot Memory & SQLite DB
  - **R39** (2.5/10 | Net-New P0=4, P1=3, P2=2, P3=0) — Roast 39: Live-Copilot Schema Prompt vs Ground Truth
  - **R40** (4/10 | Net-New P0=2, P1=6, P2=2, P3=0) — Roast 40: Live-Copilot Server, Tools & Handoff
  - **R41** (4.5/10 | Net-New P0=2, P1=4, P2=4, P3=0) — Roast 41: Live-Copilot Mobile Web Client
  - **R42** (5.5/10 | Net-New P0=1, P1=4, P2=2, P3=1) — Roast 42: Live-Copilot Tests & README
- [Wave 6: Tests, Real Reonic Transcripts, Seams, Domain & Judges (R43–R50)](#wave-6-tests-real-reonic-transcripts-seams-domain--judges-r43r50)
  - **R43** (5/10 | Net-New P0=0, P1=4, P2=5, P3=1) — Roast 43: E2E & Reonic Ground Truth Tests
  - **R44** (5.5/10 | Net-New P0=0, P1=4, P2=4, P3=2) — Roast 44: Contracts, D3 & Compiler Tests
  - **R45** (3.8/10 | Net-New P0=0, P1=3, P2=2, P3=1) — Roast 45: ClickHouse, Gemini, Store & Security Tests
  - **R46** (4.5/10 | Net-New P0=3, P1=5, P2=2, P3=0) — Roast 46: Real Reonic Transcripts Stress Audit
  - **R47** (2.5/10 | Net-New P0=4, P1=4, P2=2, P3=0) — Roast 47: Cross-System Integration Seam Audit
  - **R48** (5.5/10 | Net-New P0=2, P1=6, P2=2, P3=0) — Roast 48: Reonic Domain & German Regulatory Audit
  - **R49** (4/10 | Net-New P0=2, P1=4, P2=2, P3=0) — Roast 49: README, Docs & Claims Fact-Check
  - **R50** (6.5/10 | Net-New P0=4, P1=3, P2=2, P3=0) — Roast 50: Final Hackathon Judge Assessment
- [Bonus Deep-Dives: Legacy AI Layer & Offline Hang Root Cause (R51–R52)](#bonus-deep-dives-legacy-ai-layer--offline-hang-root-cause-r51r52)
  - **R51** (4.0/10 | Net-New P0=2, P1=6, P2=4, P3=0) — Roast 51: Parallel/Legacy AI Layer (models, vocab, forms, validate, transcript, ai_layer_bridge)
  - **R52** (4.5/10 | Net-New P0=1, P1=7, P2=6, P3=1) — Roast 52: Offline Hang Root Cause & AI Layer Tests

---

## Wave 1: Core Backend, API, Contracts, Security & Hygiene (R01–R08)

### R01 — Roast 01: FastAPI Main & Config (`6.5/10`)

**Summary Roast:** The FastAPI bootstrap has serious enterprise aspirations—custom dotenv parsing, defense-in-depth CSP headers, and circuit-broken ClickHouse warmup—but trips over rookie landmines. Writing a robust _parse_bool helper only to ignore it for MOCK_GEMINI (breaking standard 'true' values), banning wildcard CORS with an error message about credentials while credentials are hardcoded to False, letting a trailing slash on /docs/ destroy Swagger UI via CSP, and failing to provide mock responses in generate_json creates a minefield for any 5-minute live demo. Fix the config synchronization and loose ends before a judge types 'MOCK_GEMINI=true' and watches the backend detonate.

**Verified Strengths:**
- Strict custom .env parser in config.py safely handles both KEY=VALUE and KEY: VALUE syntax without third-party dependencies or stdout logging.
- Defensive HTTP security headers (X-Content-Type-Options: nosniff, X-Frame-Options: DENY, Referrer-Policy, Permissions-Policy) enabled by default.
- Lifespan warmup cleanly offloads ClickHouse health checks to an asynchronous thread pool via anyio.to_thread.run_sync.
- Thorough PII redaction utilities integrated directly alongside security configuration.

#### R01.1 `[P1-HIGH]` MOCK_GEMINI ignores _parse_bool and silently breaks on standard boolean values (e.g. 'true') *(Configuration / Boolean Parsing)*
- **Location:** `site-visit-copilot\app\config.py:76-90`
- **Evidence:** Line 76: `def _parse_bool(name: str, default: bool) -> bool: ... return raw.strip().lower() in _TRUE_VALUES`
Line 90: `MOCK_GEMINI: bool = os.environ.get("MOCK_GEMINI") == "1"`
- **Impact:** Setting `MOCK_GEMINI=true`, `MOCK_GEMINI=True`, `yes`, or `on` in `.env` or deployment environments evaluates to `False`. The server will attempt live Gemini API calls, fail without valid credentials, and crash with `KeyError: 'GEMINI_API_KEY'` during live demo or offline judging.
- **Recommendation:** Use the existing `_parse_bool` utility for `MOCK_GEMINI`: `MOCK_GEMINI: bool = _parse_bool("MOCK_GEMINI", False)`. Update the duplicate checks in `routes.py`, `gemini.py`, and `orchestrator.py` to use `app.config.MOCK_GEMINI`.

#### R01.2 `[P1-HIGH]` generate_json throws RuntimeError in MOCK_GEMINI mode for un-cached calls *(Mock / Fallback Architecture)*
- **Location:** `site-visit-copilot\app\clients\gemini.py:875-877`
- **Evidence:** cached = _read_cache_json(path, require_decision_shape=False)
if cached is not None:
    return cached
if _is_mock_mode():
    raise RuntimeError(f"MOCK_GEMINI=1, but no cache entry for this call ({path.name})")
- **Impact:** While `decide()` implements deterministic offline synthetic responses via `_mock_decision_response()`, `generate_json()` has NO mock generation logic. Any un-cached multimodal intake or transcript extraction call immediately throws an unhandled `RuntimeError`, killing mock demo flows.
- **Recommendation:** Provide a deterministic synthetic JSON mock fallback for `generate_json()` matching the target Pydantic schema when `_is_mock_mode()` is active, rather than raising a fatal `RuntimeError`.

#### R01.3 `[P1-HIGH]` ALLOWED_ORIGINS=* triggers fatal startup crash despite allow_credentials=False *(CORS & Security Configuration)*
- **Location:** `site-visit-copilot\app\security.py:98-109`
- **Evidence:** Line 98:
if "*" in origins:
    raise ValueError("Wildcard '*' is not allowed in ALLOWED_ORIGINS with credentials enabled.")
...
Line 108:
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=False,
    ...
)
- **Impact:** The startup check claims wildcard origins are forbidden with credentials enabled, but `allow_credentials` is hardcoded to `False`. Any developer or judge who sets `ALLOWED_ORIGINS=*` for local container testing or preview staging experiences an immediate, unhandled startup crash.
- **Recommendation:** Only reject `*` if `allow_credentials=True`. If `allow_credentials=False`, allow `*` or clearly document why wildcards are prohibited.

#### R01.4 `[P2-MEDIUM]` Lifespan lacks teardown cleanup, blocks event loop on startup, and risks dual-pipeline race *(FastAPI Lifespan / Concurrency)*
- **Location:** `site-visit-copilot\app\main.py:23-40`
- **Evidence:** Line 26:
active_pipeline = getattr(application.state, "pipeline", None)
if active_pipeline is None:
    active_pipeline = VisitPipeline()
    application.state.pipeline = active_pipeline
Line 39:
yield
- **Impact:** 1) After `yield`, there is zero teardown logic (ClickHouse connection pools, background threads, and file descriptors are never closed on SIGTERM). 2) `VisitPipeline.__init__` performs synchronous blocking disk I/O directly on the event loop thread. 3) If an incoming request hits `get_pipeline` before lifespan completes, a second concurrent `VisitPipeline` instance is spawned with separate locks and memory state, risking split-brain data corruption.
- **Recommendation:** Add explicit teardown after `yield` (`active_pipeline.close()`), run blocking pipeline initialization in a worker thread (`await anyio.to_thread.run_sync`), and ensure thread-safe singleton initialization.

#### R01.5 `[P2-MEDIUM]` Unhandled exception in Aikido Zen protect() can abort server startup *(Third-Party Startup Error Handling)*
- **Location:** `site-visit-copilot\app\security.py:241-256`
- **Evidence:** Line 251:
protect = getattr(zen, "protect", None)
if callable(protect):
    protect()
    log.info("Aikido Zen runtime protection enabled.")
- **Impact:** `maybe_enable_aikido_zen()` is called unconditionally inside `lifespan`. If `AIKIDO_TOKEN` is set but invalid, or if `protect()` throws due to network failures or Windows platform incompatibilities, the entire FastAPI app crashes before serving any traffic.
- **Recommendation:** Wrap `protect()` inside `try...except Exception as exc:` and log a warning to degrade gracefully rather than aborting application startup.

#### R01.6 `[P2-MEDIUM]` Trailing slash on /docs/ and /redoc/ breaks Swagger UI asset loading via CSP *(OpenAPI / Documentation / CSP)*
- **Location:** `site-visit-copilot\app\security.py:37, 116-121`
- **Evidence:** Line 37:
CSP_EXEMPT_PATHS: frozenset[str] = frozenset({"/docs", "/redoc", "/docs/oauth2-redirect"})
...
Line 116:
skip_csp = request.url.path in CSP_EXEMPT_PATHS
- **Impact:** When a user or judge navigates to `http://localhost:8000/docs/` or `/redoc/` with a trailing slash, `request.url.path` (`"/docs/"`) does not match `CSP_EXEMPT_PATHS`. Strict CSP `default-src 'self'` is sent, causing the browser to block Swagger UI's external scripts and CSS from `cdn.jsdelivr.net`, rendering a blank/broken docs page.
- **Recommendation:** Normalize request paths before CSP checking (e.g. `request.url.path.rstrip('/') in CSP_EXEMPT_PATHS`) or include trailing slash variants in `CSP_EXEMPT_PATHS`.

#### R01.7 `[P2-MEDIUM]` ClickHouseStore bypasses app.config with fragile ad-hoc env var parsing *(Architecture / Config Coupling)*
- **Location:** `site-visit-copilot\app\adapters\clickhouse_store.py:1476-1488`
- **Evidence:** Line 1484:
port=int(os.environ.get("CLICKHOUSE_HTTP_PORT", "8443")),
username=os.environ.get("CLICKHOUSE_USER", "default"),
password=os.environ.get("CLICKHOUSE_PASSWORD", ""),
secure=os.environ.get("CLICKHOUSE_SECURE", "true").lower() == "true",
database=os.environ.get("CLICKHOUSE_DATABASE", "default"),
- **Impact:** `config.py` defined safe, typed parsing for ClickHouse (`_parse_int`, `_parse_bool`), but `ClickHouseStore` completely bypasses `config.py` and re-reads `os.environ` directly. Setting `CLICKHOUSE_HTTP_PORT=""` crashes with an unhandled `ValueError`, and setting `CLICKHOUSE_SECURE=1` silently disables TLS encryption over port 8443.
- **Recommendation:** Import and use the validated settings from `app.config` inside `ClickHouseStore` instead of duplicating ad-hoc environment variable parsing.

#### R01.8 `[P2-MEDIUM]` CORS middleware omits expose_headers, blinding frontends to Request IDs and downloads *(CORS / API Usability)*
- **Location:** `site-visit-copilot\app\security.py:105-111`
- **Evidence:** app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=list(ALLOWED_CORS_HEADERS),
)
- **Impact:** `expose_headers` is omitted. Web browsers prevent frontend JavaScript (e.g. Vite SPA on `localhost:5173`) from accessing response headers like `X-Request-Id` on errors and `Content-Disposition` on export/download endpoints.
- **Recommendation:** Add `expose_headers=["Content-Disposition", "X-Request-Id", "Last-Event-ID"]` to `CORSMiddleware`.

#### R01.9 `[P3-NIT]` HSTS emitted over unverified X-Forwarded-Proto headers violates RFC 6797 *(Security Compliance (RFC 6797))*
- **Location:** `site-visit-copilot\app\security.py:122-126`
- **Evidence:** proto = request.headers.get("x-forwarded-proto", request.url.scheme)
if proto == "https":
    response.headers.setdefault(
        "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
    )
- **Impact:** `x-forwarded-proto` is blindly trusted without validating against trusted proxy CIDRs. An attacker connecting over plain HTTP can inject `X-Forwarded-Proto: https` to force the server to emit HSTS over an unencrypted transport, violating RFC 6797 Section 7.2.
- **Recommendation:** Only trust `X-Forwarded-Proto` if `request.client.host` is a configured, trusted reverse proxy IP.

---

### R02 — Roast 02: FastAPI Routes & SSE (`4.5/10`)

**Summary Roast:** The route layer looks impressively polished at a glance—clean thin handlers, typed Pydantic contracts, SSE headers, and a tidy domain exception map—until you actually trace the runtime behavior. The crown-jewel SSE endpoint has a textbook Python asyncio footgun: `asyncio.wait_for(subscription.__anext__(), timeout=15.0)` cancels the async generator on the very first heartbeat, unsubscribing the client, emitting `id: hb-1` (which poisons `Last-Event-ID` replay), and killing the stream dead on the next iteration—guaranteed to sabotage a live 5-minute demo. Underneath, the advertised per-visit `asyncio.Lock` is largely theatre because `VisitPipeline` wraps every read, write, and slow Gemini/ClickHouse call in one global `RLock`, while leaking unbounded locks for nonexistent `visit_id`s. Idempotency keys are unscoped across items (silently returning Item A when patching Item B) and completely absent on `PATCH /flags` (so a double-click double-counts the ClickHouse flywheel). Add an unbounded `await file.read()` OOM hole, leaked host OS paths in `storage_uri`, zero auth/rate-limiting (letting anyone overwrite the default Reonic checklist via `POST /api/checklists`), a backoffice PATCH shorthand that bypasses `409` concurrency and AI/signature guards, and a completely fossilized `docs/API.md`, and this API layer needs serious hardening before any judge pokes at it.

**Verified Strengths:**
- Clean, thin router design (`app/api/routes.py`) and minimal re-export module (`app/api/__init__.py`) that keep business logic out of HTTP handlers and offload sync work via `anyio.to_thread.run_sync`.
- Strong Pydantic v2 `response_model` coverage on most endpoints, including `ReonicStrictExport` (`extra="forbid"`) and clean domain exception mapping (`404`/`409`/`413`/`415`/`422`).
- Good defensive filename sanitization (`_sanitize_disposition_filename`) for `Content-Disposition` headers and proper SSE proxy-buffering headers (`Cache-Control: no-cache`, `X-Accel-Buffering: no`).
- `InMemoryEventBus.subscribe_with_ids` registers subscribers before snapshotting the replay buffer and deduplicates by sequence number, avoiding replay-to-live gaps (once the `wait_for` cancellation and `hb-*` ID bugs are fixed).

#### R02.1 `[P0-BLOCKER]` SSE stream self-destructs on first heartbeat timeout and poisons Last-Event-ID replay *(SSE Lifecycle & Replay Bug)*
- **Location:** `site-visit-copilot/app/api/routes.py:493-530; site-visit-copilot/app/adapters/stub_ui_sse.py:133-149,171-218`
- **Evidence:** app/api/routes.py:505-522 calls `await asyncio.wait_for(subscription.__anext__(), timeout=heartbeat_seconds)` where `subscription` is the async generator `InMemoryEventBus.subscribe_with_ids` (app/adapters/stub_ui_sse.py:171-218). On timeout, `asyncio.wait_for` cancels `subscription.__anext__()` by injecting `CancelledError` into `await queue.get()` (stub_ui_sse.py:199), triggering `finally:` (stub_ui_sse.py:208-217) which unsubscribes the client and permanently closes the generator. `routes.py:519` then yields `_format_sse_frame(f"hb-{heartbeat_seq}", hb_payload)` (setting `id: hb-1`), and the very next loop iteration hits `StopAsyncIteration` at L521 (`break`), closing the SSE stream. When the browser EventSource reconnects with `Last-Event-ID: hb-1`, `get_replay_events` (stub_ui_sse.py:133-140) fails `int("hb-1")` and returns `[]`.
- **Impact:** Every live SSE stream silently dies 15 seconds after going idle (the first heartbeat). Worse, `id: hb-1` clobbers the browser's `Last-Event-ID` cursor so all events emitted during the reconnect gap (`y_delta`, `d3_update`, `photo_processed`) are permanently dropped—breaking live demo updates.
- **Recommendation:** Do not wrap `async_generator.__anext__()` in `asyncio.wait_for`; either pass `heartbeat_seconds` into `subscribe_with_ids` (wrapping `queue.get()` directly with `asyncio.wait_for`) or wrap `__anext__()` in a persistent `asyncio.Task` and use `asyncio.wait({task}, timeout=...)` without cancelling it. Emit heartbeats as SSE comments (`: keepalive\n\n`) or omit the `id:` line so heartbeats never overwrite `Last-Event-ID`.

#### R02.2 `[P1-HIGH]` Global pipeline RLock defeats per-visit locking, plus unbounded lock-dict leak and ID-regex mismatch *(Concurrency & Memory Leak)*
- **Location:** `site-visit-copilot/app/api/routes.py:125-133,308-325,362,399,430,474; site-visit-copilot/app/adapters/visit_store.py:205-208,252-272; site-visit-copilot/app/pipeline/orchestrator.py:91,432`
- **Evidence:** `routes.py:362,399,430,474` acquire `_per_visit_lock(pipeline, visit_id)` BEFORE checking visit existence; `VisitStore.visit_lock` (visit_store.py:259-270) inserts an `asyncio.Lock` into `self._loop_locks[loop][safe_id]` and never evicts it (same for `_visit_thread_locks` at L243-250). Meanwhile `routes.py:128` gates locking on `VISIT_STORE_SAFE_ID_RE` (`^[a-zA-Z0-9_-]{1,64}$`) while `orchestrator.py:91` accepts dots and 128 chars (`^[A-Za-z0-9._-]{1,128}$`), silently skipping locking/mirroring for dotted IDs. Worst of all, every `VisitPipeline` method—including `list_visits`, `get_checklist_y`, `get_photo_bytes`, and slow Gemini/ClickHouse calls—acquires a single global `self._lock = threading.RLock()` (`orchestrator.py:432,821,1004,1049,1134,1151,1268,1398,1649`).
- **Impact:** Per-visit async locking is largely theatre: a single slow Gemini call on Visit A freezes `/api/health`, `/api/visits`, and all reads/writes for Visit B across the whole server. Additionally, probing random `visit_id`s leaks `asyncio.Lock` entries in RAM forever, and dotted `visit_id`s silently bypass locking and audit logging.
- **Recommendation:** Unify `SAFE_VISIT_ID_RE` across router, orchestrator, and store; check visit existence before allocating per-visit locks and use reference-counted or `WeakValueDictionary` lock eviction; replace the global `VisitPipeline._lock` with per-visit locks (never held across external Gemini/ClickHouse network I/O).
- **GitHub Context / Partial Overlap:** The visit_id regex mismatch sub-point is already tracked in #51; the global pipeline RLock contention and unbounded _loop_locks/_visit_thread_locks memory leak are net-new.

#### R02.3 `[P1-HIGH]` Broken idempotency scoping, unbounded state bloat, and missing flag idempotency double-counts flywheel *(Idempotency Bugs & Data Integrity)*
- **Location:** `site-visit-copilot/app/api/routes.py:327-375,411-477; site-visit-copilot/app/pipeline/orchestrator.py:822-826,1405-1406,1609-1610,1663-1670`
- **Evidence:** (1) `PATCH /items/{item_id}` (`orchestrator.py:1405-1406,1610`) indexes `state.patch_idempotency` solely by `effective_key` (not `(item_id, key)` or payload hash) and stores full `ItemView` JSON blobs forever in RAM + `state.json`. (2) `POST /visits` (`orchestrator.py:824`) reads private `self.visit_store._create_idempotency_index.get(cleaned_idem)` without `visit_store._meta_lock` and ignores payload differences; `routes.py:331,357,417` never validate header length/control chars, so >256-char keys silently fail VisitStore mirroring (`orchestrator.py:567`). (3) `PATCH /flags/{flag_id}` (`routes.py:466-477`) has NO `Idempotency-Key` support and `orchestrator.py:1663-1670` calls `confirm_flag_and_update_flywheel` unconditionally on every request. (4) No TTL or size cap exists on any idempotency ledger.
- **Impact:** Reusing an `Idempotency-Key` across two different items in a visit silently drops the second edit and returns the wrong item's `ItemView` (`200 OK`). Double-clicking or retrying `PATCH /flags/{flag_id}` double-counts ClickHouse's Empirical-Bayes flywheel posterior (`75.0% -> 77.3% -> 79.2%`), corrupting live demo metrics. Unbounded ledgers bloat `state.json` and RAM indefinitely.
- **Recommendation:** Scope idempotency keys by `(route, resource_id, key)` with a SHA-256 request-body hash (returning `409 IDEMPOTENCY_CONFLICT` on payload mismatch), enforce `max_length=256` and printable ASCII in FastAPI `Header(...)`, add TTL/LRU eviction, expose a locked `VisitStore` lookup method, and make `PATCH /flags/{flag_id}` idempotent (skip flywheel update when disposition is unchanged + support `Idempotency-Key`).
- **GitHub Context / Partial Overlap:** Global POST /visits Idempotency-Key collision is already tracked in #51; PATCH /items key scoping/state.json bloat and missing PATCH /flags idempotency (flywheel double-counting) are net-new.

#### R02.6 `[P1-HIGH]` Backoffice PATCH shorthand bypasses 409 lock and AI/signature guards, drops multi-checkboxes, and breaks OpenAPI *(Input Validation & Contract Bypass)*
- **Location:** `site-visit-copilot/app/api/routes.py:112-117,411-463; site-visit-copilot/app/pipeline/orchestrator.py:911-1000`
- **Evidence:** In `patch_item` (`routes.py:411-463`), `raw_payload: Annotated[dict[str, Any], Body(...)]` hides the schema from OpenAPI `/docs`. When `action` and `expected_item_revision` are omitted (`routes.py:424-446`), `build_backoffice_compat_patch` (`orchestrator.py:911-1000`) injects `actual_rev` as `expected_item_revision` (L928), bypassing `409 REVISION_CONFLICT`; coerces any `resolved_by` string (including `"ai"`) to `actor="consultant"` (L929), bypassing `FORBIDDEN_AI_ACTOR` (L1392); turns `{"value": "Name", "resolved_by": "ai"}` on a `Signature` item into `action="sign"` (L985-992); and for `Checkbox` items only reads `selected_list[0]` (L960), silently dropping all other selections in a list.
- **Impact:** Backoffice edits silently lose all multi-select checkbox choices beyond the first element, optimistic locking is trivially bypassed by omitting two fields, the AI-actor and human-signature invariants can be bypassed via the compat path, and Swagger `/docs` renders an untyped `{}` body for `PATCH /items/{item_id}`.
- **Recommendation:** Type `patch_item` body as `ItemPatchRequest | BackofficeItemPatchCompat`, constrain `BackofficeItemPatchCompat` with `ConfigDict(extra="forbid")` and `resolved_by: Literal["user", "consultant", "planner", "homeowner"]`, forbid compat auto-signing of `Signature` items, support full multi-part updates for `Checkbox` lists, and require `expected_item_revision` in the backoffice client.

#### R02.7 `[P2-MEDIUM]` Uniform ApiErrorResponse broken for 404/405/500, and global ValueError handler masks internal bugs *(Exception Handling & Error Contract)*
- **Location:** `site-visit-copilot/app/api/routes.py:23,73-74,263-300`
- **Evidence:** (1) `routes.py:23,263` registers `@app.exception_handler(HTTPException)` with `fastapi.HTTPException` (subclass of `starlette.exceptions.HTTPException`). FastAPI's router raises `starlette.exceptions.HTTPException` on 404/405 (`fastapi/applications.py:40,1029`), bypassing `handle_http_exception` and returning `{"detail": "Not Found"}` instead of `ApiErrorResponse`. (2) `routes.py:280-300` catches all `ValueError` globally—which in Pydantic v2 includes `pydantic.ValidationError`—downgrading internal 500 bugs to `400 BAD_REQUEST` (or `415` via brittle substring checks like `"mime" in lowered`) and leaking raw Python exception messages. (3) No catch-all `Exception` handler exists for 500s, and `request.state.request_id` (`routes.py:74`) is never populated anywhere.
- **Impact:** Clients expecting uniform `ApiErrorResponse` break on unknown routes (404), wrong methods (405), and unhandled 500s; internal server/schema bugs get masked as client 400/415 errors with leaked internals and `request_id: null`.
- **Recommendation:** Register `@app.exception_handler(StarletteHTTPException)` (from `starlette.exceptions`), remove the blanket `ValueError` handler in favor of explicit domain exceptions (`ValidationDomainError`/`UnsupportedMediaTypeError`), add a catch-all `@app.exception_handler(Exception)` returning sanitized `500 INTERNAL_SERVER_ERROR` `ApiErrorResponse`, and add middleware that generates/validates `X-Request-Id` on `request.state.request_id` and echoes it on every response.
- **GitHub Context / Partial Overlap:** Issue #49 separately covers error handlers leaking str(exc)/input text; the starlette.exceptions.HTTPException 404/405 envelope bypass and 400-masking of internal ValueErrors are net-new.

#### R02.8 `[P2-MEDIUM]` Severe contract drift in docs/API.md, FRONTEND_HANDOFF.md, and routes.py headers *(Docs vs Code Contract Drift)*
- **Location:** `site-visit-copilot/docs/API.md:1-41; site-visit-copilot/app/api/routes.py:1,304,550; site-visit-copilot/docs/FRONTEND_HANDOFF.md:14,1211-1218,1413-1438; site-visit-copilot/README.md:101,125-146`
- **Evidence:** (1) `docs/API.md:3-41` ("Source of truth in code: app/models.py. This file and the code only change in the same commit") describes an obsolete API: `app/models.py` and `fill.py` do not exist; `POST /api/visits` is documented as multipart `photos[] + transcript -> {visit_id}` instead of JSON `D1Intake -> ChecklistYView`; `GET /api/visits/{id}` does not exist (`404`; actual route is `/api/visits/{visit_id}/checklist-y`). (2) `routes.py:1,304,550` claim `11 MVP Core + 4 Bonus routes` (15), but actually register 17 routes (12 + 5); `docs/FRONTEND_HANDOFF.md:1413-1438` lists 16 and omits `GET /api/visits/{visit_id}/audit-events`. (3) `docs/FRONTEND_HANDOFF.md:1211-1218` shows `VoiceNotePayload` with optional `transcript_text?` and `audio_b64`, whereas `app/contracts/d2_ingest.py:86-95` requires non-empty `transcript_text` and has no `audio_b64` field. (4) `FRONTEND_HANDOFF.md:14` and `app/security.py:99` say CORS has "credentials enabled", while `app/security.py:108` and `README.md:101` set `allow_credentials=False`.
- **Impact:** Judges inspecting `docs/API.md` immediately catch a broken "same-commit" anchor contract; teammates sending `VoiceNotePayload` per `FRONTEND_HANDOFF.md` hit `422 VALIDATION_ERROR` on `POST /sync`.
- **Recommendation:** Update or remove stale `docs/API.md` (or generate it from FastAPI OpenAPI), reconcile route counts across `routes.py` / `README.md` / `FRONTEND_HANDOFF.md`, align `VoiceNotePayload` TypeScript interface with `app/contracts/d2_ingest.py`, and fix the stale "credentials enabled" wording in `FRONTEND_HANDOFF.md` and `app/security.py:99`.

#### R02.9 `[P2-MEDIUM]` Non-atomic batch create, lock-heavy /health probe, and unstreamed inline PDF photo serving *(Operational & HTTP Semantics Hazards)*
- **Location:** `site-visit-copilot/app/api/routes.py:308-319,339-348,377-389; site-visit-copilot/app/pipeline/orchestrator.py:894-901,1002-1011,1132-1143`
- **Evidence:** (1) `POST /visits/batch` (`routes.py:339-347`, `orchestrator.py:901`) runs `[self.create_visit(intake) for intake in intakes]` with no `Idempotency-Key` and no rollback/partial-result handling: failure on visit #25 leaves #1–24 persisted as orphans. (2) `GET /health` (`routes.py:308-318`) calls `len(pipeline.list_visits())`, which acquires global `pipeline._lock`, projects/copies all visit summaries, and sorts them on every liveness probe. (3) `GET /photos/{photo_id}` (`routes.py:377-389`, `orchestrator.py:1143`) reads up to 15 MiB into RAM under global `pipeline._lock` and serves untrusted `application/pdf` with `Content-Disposition: inline` on the API origin (no `FileResponse`, `ETag`, or `Range` support).
- **Impact:** Health probes stall behind slow LLM mutations, failed batch imports leave untracked partial state, and lightbox photo/PDF fetches spike memory while holding the global pipeline lock and rendering user-uploaded PDFs inline on the API origin.
- **Recommendation:** Make `/api/health` read a lock-free or O(1) visit count without sorting/projecting, return per-item results or rollback on `POST /visits/batch` failures, stream media via `FileResponse` outside the global lock, and serve `application/pdf` with `Content-Disposition: attachment` (or sandboxed CSP) unless explicitly isolated on a separate media origin.
- **GitHub Context / Partial Overlap:** Inline PDF serving on /photos/{id} and tightening unauthenticated /api/health output are tracked in #51; non-atomic POST /visits/batch orphan persistence, lock-heavy /health probing, and unstreamed photo reads are net-new.

#### R02.10 `[P3-NIT]` Unclosed UploadFile, slow SSE disconnect detection at high heartbeat_seconds, and untyped 200 POST /checklists *(Resource & API Ergonomics Polish)*
- **Location:** `site-visit-copilot/app/api/routes.py:354-361,486-512,576-588`
- **Evidence:** (1) `upload_photo` (`routes.py:354-361`) never explicitly calls `await file.close()` in a `finally` block. (2) `stream_visit_events` (`routes.py:486,502-511`) allows `heartbeat_seconds` up to `120.0` while only checking `request.is_disconnected()` at loop boundaries, delaying disconnect cleanup on idle streams. (3) `POST /checklists` (`routes.py:576-587`) returns `200 OK` instead of `201 Created`, omits `response_model`, and has dead defensive wrapping (`if "checklist_id" not in result or "stats" not in result:`).
- **Impact:** Minor temp-file retention, sluggish SSE disconnect detection for high heartbeat values, and inconsistent REST status codes/OpenAPI response schemas.
- **Recommendation:** Close `UploadFile` in `try/finally`, race `request.is_disconnected()`/ASGI disconnect with the event queue on SSE, and return `status_code=201` with a typed Pydantic `response_model` from `POST /checklists`.

---

### R03 — Roast 03: Security, Uploads & Secrets (`4/10`)

**Summary Roast:** For a submission explicitly chasing the Aikido "Most Secure Build" prize, this repo is a textbook case of security theater undermined by late-stage regressions: `API_TOKEN` bearer auth was built in an earlier commit and then completely wiped out on `main` (leaving all 16 `/api/*` routes wide open on `0.0.0.0`); the touted Fernet Gemini cache encryption is dead code while live calls dump plaintext JSON to disk and log prompt previews (and the unit test only calls the unused private helper!); live Gemini, `F13_API`, and ClickHouse Cloud Control Plane admin secrets sit in both runtime `.env` and an un-gitignored `../local.env` with `0.0.0.0/0` DB access; and the photo pipeline skips EXIF stripping on iPhone HEIC files, fails open on Pillow decode errors, buffers unbounded uploads into RAM, and lets `visit_id="."` escape per-visit isolation and bypass locks/auditing. The Bandit lint and UUID upload path hygiene are solid foundations, but a 2-minute judge code inspection would shred the current security claims.

**Verified Strengths:**
- `uv run ruff check .` with Bandit security rules (`extend-select = ["S"]`) genuinely passes with 0 findings on `main`.
- `.env` is gitignored and verified absent from `git ls-files` and commit history (only `.env.example` is tracked).
- `.svg` and HTML/script extensions are excluded from `ALLOWED_UPLOAD_SUFFIXES`, and `safe_upload_path()` replaces client filenames with UUIDs plus `is_relative_to(root)` containment.
- `backoffice/src/` has zero hardcoded API keys, tokens, or `dangerouslySetInnerHTML` sinks.
- `.github/workflows/security.yml` SHA-pins GitHub Actions, pins `pip-audit==2.10.1`, sets `permissions: contents: read`, and disables `persist-credentials`.
- `get_photo_bytes()` checks `file_path.is_relative_to(media_root)` and `_sanitize_disposition_filename()` strips unsafe header characters from `Content-Disposition`.

#### R03.1 `[P0-BLOCKER]` Live API & ClickHouse Admin Secrets on Disk + Unprotected local.env & 0.0.0.0/0 DB Access *(Secrets & Cloud Exposure)*
- **Location:** `local.env:1-6; site-visit-copilot/.env:1-10; site-visit-copilot/.gitignore:1-3; site-visit-copilot/.githooks/pre-commit:5,10; site-visit-copilot/scripts/ch_bootstrap.py:170-206,379-382`
- **Evidence:** local.env:1-6 stores live F13_API (<REDACTED>, embedding a base64 personal email), CLICKHOUSE_API_KEY_ID (<REDACTED>), CLICKHOUSE_API_KEY_SECRET (<REDACTED>), and GEMINI_API_KEY (AQ.<REDACTED>). site-visit-copilot\.env:1-10 duplicates all of those plus live CLICKHOUSE_HOST and CLICKHOUSE_PASSWORD (<REDACTED>). Meanwhile .gitignore:1-3, .githooks/pre-commit:5, and .github/workflows/security.yml:23 only match /(^|\/)\.env(\..+)?$/ — none block local.env or *.env. Additionally, scripts/ch_bootstrap.py:379-382 copies ClickHouse Control Plane admin keys into runtime .env (contradicting app/config.py:92) and ch_bootstrap.py:170-206,312 opens ClickHouse Cloud ipAccessList to 0.0.0.0/0.
- **Impact:** Live production/hackathon credentials sit in plaintext in two files; Control Plane admin keys reside in the runtime .env while ClickHouse Cloud is exposed to 0.0.0.0/0; and archiving/initializing the workspace root or copying local.env into the repo bypasses .gitignore, pre-commit, and CI guards.
- **Recommendation:** Rotate all exposed keys, delete Control Plane keys from runtime .env (keep only least-privilege SQL creds), restrict ClickHouse ipAccessList, add *.env and local.env to .gitignore / pre-commit / CI, and extend pre-commit secret regexes to catch f13_esp_, ClickHouse, and Aikido token formats.
- **GitHub Context / Partial Overlap:** ch_bootstrap.py 0.0.0.0/0 exposure is covered by #42 and inactive .githooks by #51 (.env itself is gitignored, not committed); the unprotected parent BBH/local.env with live ClickHouse admin API keys, GEMINI_API_KEY, and F13_API is net-new.

#### R03.8 `[P1-HIGH]` Unactivated Pre-Commit Hooks, Missing Backoffice/Aikido CI Checks & No-Op Aikido Zen Hook *(CI/CD & Aikido Enforcement Gaps)*
- **Location:** `site-visit-copilot/.git/config:1-19; site-visit-copilot/.githooks/pre-commit:1-21; site-visit-copilot/.github/workflows/security.yml:1-48; site-visit-copilot/app/security.py:241-256; site-visit-copilot/pyproject.toml:5-16`
- **Evidence:** site-visit-copilot/.git/config:1-19 has no `core.hooksPath = .githooks`, so `.githooks/pre-commit` is inactive locally. Even when active, `.githooks/pre-commit:16-21` silently prints a warning and exits 0 if `aikido-local-scanner` is absent. `.github/workflows/security.yml:1-48` runs only Python checks (`ruff`, `pytest`, `pip-audit`) — zero Aikido scan, zero secret-pattern scan, and zero `backoffice/` (`npm audit`/ESLint) scan. Meanwhile `aikido-zen` is not in `pyproject.toml:5-16` or `uv.lock`, making `maybe_enable_aikido_zen()` (`app/security.py:241-256`) a permanent no-op.
- **Impact:** Aikido controls are largely unenforced at commit, CI, and runtime; frontend supply-chain vulnerabilities in `backoffice/` are completely unmonitored by `security.yml`, and judges inspecting Aikido integration will see a dead runtime hook and unconfigured git hooks.
- **Recommendation:** Enable `core.hooksPath=.githooks` locally, add a `backoffice-security` job (`npm ci && npm audit --audit-level=high && npm run lint`) and secret-scanning step to `security.yml`, and either install/configure `aikido-zen` in `pyproject.toml` or accurately document it as optional rather than enabled.
- **GitHub Context / Partial Overlap:** Inactive core.hooksPath is already noted in #51; fail-open pre-commit exit 0, missing Aikido/backoffice checks in security.yml, and missing aikido-zen dependency causing a silent no-op are net-new.

#### R03.9 `[P2-MEDIUM]` Shallow Magic-Byte Sniffing & Conflicting Inline PDF / X-Frame-Options Policy *(Upload Validation & Inline PDF Serving)*
- **Location:** `site-visit-copilot/app/security.py:30-35,130-133,154-202; site-visit-copilot/app/api/routes.py:377-389`
- **Evidence:** app/security.py:154-182 `_detect_magic_mime()` only checks 3-24 leading bytes: `b"%PDF-"` (5 bytes), `b"\x1a\x45\xdf\xa3"` (generic EBML/MKV blindly tagged `audio/webm`), and substring-matching `brand in data[8:24]` for ISO BMFF `ftyp` (accepting video brands `isom`/`mp42` as `audio/mp4`). `_reject_appledouble()` (:131) uses `Path(filename).name`, which on Linux does not split backslashes (`..\\._foo.jpg`). Meanwhile `app/api/routes.py:377-389` serves uploaded PDFs with `Content-Disposition: inline` while `app/security.py:31` globally sets `X-Frame-Options: DENY`.
- **Impact:** Uploaded PDFs with embedded JS/active content render inline on the API origin if opened directly, while `X-Frame-Options: DENY` simultaneously breaks cross-origin (`localhost:5173` -> `localhost:8000`) iframe/object PDF previews in the backoffice lightbox. Shallow magic-byte sniffing allows container confusion and polyglot payloads.
- **Recommendation:** Serve uploaded PDFs with `Content-Disposition: attachment` and `Content-Security-Policy: sandbox` (or render via PDF.js from fetch), parse ISO BMFF 4-byte-aligned brands and EBML DocType properly, and normalize both `/` and `\` separators before `_reject_appledouble()`.
- **GitHub Context / Partial Overlap:** Inline PDF serving on /photos/{id} is already tracked in #51; shallow _detect_magic_mime() sniffing bugs (EBML/MKV as audio/webm, video ftyp as audio/mp4) and _reject_appledouble() path handling are net-new.

#### R03.10 `[P2-MEDIUM]` HSTS/CORS Header Edge Cases & Non-Portable/Broken agy-security-review.sh *(HTTP Security Headers & Review Script Fragility)*
- **Location:** `site-visit-copilot/app/security.py:94-127; site-visit-copilot/scripts/agy-security-review.sh:1,14-20; site-visit-copilot/.env.example:1-25`
- **Evidence:** app/security.py:122-126 sets HSTS when `request.headers.get("x-forwarded-proto", request.url.scheme) == "https"` (trusts untrusted client headers without proxy verification and fails on multi-hop `"https, http"` or `"HTTPS"`). Line 99 raises `"with credentials enabled"` even though line 108 hardcodes `allow_credentials=False`, and `get_allowed_origins()` does not reject `"null"` or trailing slashes. Separately, `scripts/agy-security-review.sh:1` hardcodes `#!/bin/zsh` (non-portable to Linux CI/Windows), line 14 fails unless `GCP_PROJECT` is in `.env` (absent from both `.env` and `.env.example`), and line 16 runs `agy --dangerously-skip-permissions`.
- **Impact:** HSTS can be spoofed over HTTP or silently dropped behind multi-hop TLS proxies; trailing slashes in ALLOWED_ORIGINS break browser CORS silently; and the mandatory PR security-review script cannot run on Windows/Ubuntu or with the repo's documented `.env.example`.
- **Recommendation:** Only trust `X-Forwarded-Proto` via Uvicorn's `--proxy-headers` / trusted proxy list (and normalize `.split(",")[0].strip().lower()`), strip trailing slashes and reject `"null"` in `get_allowed_origins()`, fix `agy-security-review.sh` to POSIX `#!/usr/bin/env bash`, document `GCP_PROJECT` in `.env.example`, and remove `--dangerously-skip-permissions`.
- **GitHub Context / Partial Overlap:** Issue #50 covers untrusted PR execution in agy-security-review.sh; app/security.py HSTS X-Forwarded-Proto trust/case bugs, misleading CORS wildcard error, and script portability are net-new.

---

### R04 — Roast 04: Reonic Schema & Common Contracts (`5.8/10`)

**Summary Roast:** The contracts talk a big game about '100% frozen v1.0 Reonic parity' and 'zero-leakage exports', but crack open the hood and the seam between Pydantic and Reonic's TypeScript is fraying. The export engine blatantly violates Reonic's ConditionalAction specification by exporting dummy answers for conditionally hidden items that were never supposed to exist in the filled tree. Meanwhile, locksSegment is treated like a harmless UI decoration: it sets a boolean flag on a read model, but the actual PATCH mutation endpoint doesn't give a damn—anyone can happily rewrite items in a signed, legally locked compliance segment. To top it off, display-only items get their technical drawing payloads completely lobotomized during projection into ItemView, and ImagePart descriptions vanish into thin air. If this ran in production against Reonic's live backoffice, the export would get rejected and field technicians would be flying blind without photo instructions.

**Verified Strengths:**
- High-fidelity structural parity with Reonic's TypeScript types: all 11 ChecklistItem variants, 27 SolarComponentType enum literals, and 22 SolarOptionComponentDrawType enum literals match verbatim in order and spelling.
- Strict extra='forbid' on _ReonicBaseModel and ReonicStrictExport prevents accidental contamination from non-Reonic fields.
- Accurate implementation of Reonic's O(N) backward-scoped ConditionalAction DAG logic, honoring the rule that parts of hidden items evaluate as filled=False.
- Exemplary static mapping in reonic_h360_offer_en.json correctly pairing all 8 duplicate cross-block questions between Block 2 and Block 3 with exact SHA-256 integrity verification.

#### R04.1 `[P0-BLOCKER]` ReonicStrictExport emits answers for conditionally hidden items, violating Reonic specification *(Contract Mismatch)*
- **Location:** `site-visit-copilot\app\pipeline\projector.py:1871-1960`
- **Evidence:** # site-visit-copilot/app/pipeline/projector.py:1871-1884
answers: dict[str, ReonicExportAnswer] = {}
for block in compiled.checklist.blocks:
    for segment in block.segments:
        for raw_item in segment.items:
            if raw_item.type in DISPLAY_ONLY_TYPES:
                continue
            iv = native_items_by_id.get(raw_item.id)
            if iv is None:
                continue
            meta = compiled.items_by_id[raw_item.id]
            valid_part_ids = {p.part_id for p in meta.parts}
            grounded = _has_non_d3_evidence(iv.provenance) or iv.locked_by_user
            is_na = iv.status == FieldStatus.NOT_APPLICABLE
- **Impact:** Reonic's specification (checklist.types.ts:60-62) explicitly mandates: 'hidden elements are not filled out'. Because export_strict_reonic iterates over all raw items without checking iv.visible or iv.status != FieldStatus.HIDDEN, it emits answers (e.g. ReonicRadioAnswer(selectedPartId=None), empty image attachment lists) for conditionally hidden items. This corrupts ReonicStrictExport with invalid answers that Reonic's ingest pipeline will reject.
- **Recommendation:** Add `if not iv.visible or iv.status == FieldStatus.HIDDEN: continue` at line 1880 of projector.py before generating answer objects.

#### R04.2 `[P1-HIGH]` Mutation API ignores locksSegment: items in signed segments remain editable *(Silent Failure)*
- **Location:** `site-visit-copilot\app\pipeline\orchestrator.py:1463-1560`
- **Evidence:** # site-visit-copilot/app/pipeline/projector.py:1365-1366
if iv.locks_segment and iv.status == FieldStatus.FILLED:
    s_locked = True

# site-visit-copilot/app/pipeline/orchestrator.py:1463-1560 (patch_item)
# No check anywhere for segment locked status:
actual_rev = state.item_revisions.get(item_id, 1)
if patch.expected_item_revision != actual_rev:
    raise RevisionConflictError(...)
- **Impact:** Reonic's checklist.types.ts:148 states: 'Signing completes and locks the segment'. While projector.py records s_locked = True on SegmentView, the mutation API (orchestrator.patch_item / PATCH /api/visits/{id}/items/{item_id}) never checks whether the item's segment is locked. Users or scripts can freely modify, clear, or overwrite items within a signed, legally locked compliance segment. Furthermore, segment completion (projector.py:1386) ignores s_locked, failing to mark the segment completed upon signature.
- **Recommendation:** In `patch_item`, resolve the item's segment from compiled metadata and raise `ValidationDomainError('Segment is locked after signature completion', error_code='SEGMENT_LOCKED')` if that segment has a filled signature item with `locksSegment=True`. In `projector.py:1386`, incorporate `s_locked` into `s_completed`.

#### R04.3 `[P1-HIGH]` Display-only types discard all architectural payloads (itemsToShow, datasheets) in ItemView *(Data Loss)*
- **Location:** `site-visit-copilot\app\contracts\ui_views.py:357-382`
- **Evidence:** # site-visit-copilot/app/contracts/ui_views.py:357-382
class ItemView(BaseModel):
    item_id: str
    item_type: ChecklistItemType
    title: str
    description: str = ""
    origin: ItemOrigin = ItemOrigin.REONIC_TEMPLATE
    canonical_key: str | None = None
    ...
    # Missing: items_to_show, datasheet_items_to_show, warranty_items_to_show, instruction_items_to_show

# site-visit-copilot/app/pipeline/projector.py:530-544
if item.type in DISPLAY_ONLY_TYPES:
    return ItemView(
        item_id=item.id,
        item_type=item.type,
        title=item.title,
        description=meta.description,
        ...
    )
- **Impact:** Reonic's checklist.types.ts:166-187 defines rich payloads for display-only types (PlannedLayoutItem.itemsToShow, DatasheetsItem.datasheetItemsToShow/warrantyItemsToShow/instructionItemsToShow, ComponentListItem.itemsToShow). The unified ItemView read model omits all of these fields, and projector.py discards them during projection. The frontend receives empty shells containing only a title and description, making it impossible to render roof layout drawings, component sheets, or circuit plans.
- **Recommendation:** Add optional fields `items_to_show: list[str] | None = None`, `datasheet_items_to_show: list[str] | None = None`, etc. to `ItemView`, and populate them from `item` in `projector.py` when `item.type in DISPLAY_ONLY_TYPES`.

#### R04.4 `[P1-HIGH]` PartStateView drops ImagePart.description, hiding photo capture instructions *(Data Loss)*
- **Location:** `site-visit-copilot\app\contracts\ui_views.py:341-356`
- **Evidence:** # site-visit-copilot/app/contracts/ui_views.py:341-356
class PartStateView(BaseModel):
    part_id: str
    label: str
    required: bool = False
    status: FieldStatus = FieldStatus.MISSING
    checked: bool | None = None
    attachment_ids: list[str] = Field(default_factory=list)
    max_attachments: int | None = Field(default=None, ge=1, le=50)
    allowed_attachment_type: str | None = None
    # Missing: description

# site-visit-copilot/app/pipeline/projector.py:961-968
PartStateView(
    part_id=p.id,
    label=p.title,
    required=p.required,
    status=p_status,
    attachment_ids=p_attachments,
    max_attachments=p.maxAttachments,
    allowed_attachment_type=p.allowedAttachmentType,
)
- **Impact:** Reonic's checklist.types.ts:117-127 explicitly specifies both `title: string` and `description: string` on `ImagePart` (e.g. title='Meter cabinet, door open', description='Take an overview photo with the door open so SLS and meter field are legible'). `PartStateView` completely omits `description`. Field technicians and backoffice reviewers lose all slot-specific photographic instructions in Checklist Y.
- **Recommendation:** Add `description: str = ""` to `PartStateView` and populate it via `description=p.description` in `projector.py:964`.

#### R04.5 `[P2-MEDIUM]` Checklist schema fails to validate that installation-only item types require h360Installation *(Contract Mismatch)*
- **Location:** `site-visit-copilot\app\contracts\reonic_schema.py:336-341`
- **Evidence:** # site-visit-copilot/app/contracts/reonic_schema.py:336-341
class Checklist(_ReonicBaseModel):
    name: str | None = None
    type: ChecklistParentType
    blocks: list[ChecklistBlock]
    # Missing: model_validator enforcing h360Installation exclusivity for display-only technical types
- **Impact:** Per checklist.types.ts:8-10, 'PlannedLayout, Datasheets, ComponentList and CircuitPlan items only occur in h360Installation checklists'. Reonic's Pydantic schema lacks any validator enforcing this invariant. A malformed template for h360Offer or electricalRequest containing installation-only items passes validation undetected, creating invalid stage representations.
- **Recommendation:** Add a `@model_validator(mode='after')` to `Checklist` that checks `if self.type != 'h360Installation'` and verifies no items of type `PlannedLayout`, `Datasheets`, `ComponentList`, or `CircuitPlan` are present in any segment.

#### R04.6 `[P2-MEDIUM]` ReonicSignatureAnswer lacks notApplicable field, causing silent data loss on N/A signatures *(Silent Failure)*
- **Location:** `site-visit-copilot\app\contracts\ui_views.py:580-586`
- **Evidence:** # site-visit-copilot/app/contracts/ui_views.py:580-586
class ReonicSignatureAnswer(BaseModel):
    type: Literal["Signature"] = "Signature"
    signed: bool = False
    signerName: str | None = None
    # Missing: notApplicable: bool = False

# site-visit-copilot/app/pipeline/projector.py:1953-1960
elif isinstance(raw_item, SignatureItem):
    is_signed = bool(
        iv.status == FieldStatus.FILLED and iv.locked_by_user
    )
    answers[raw_item.id] = ReonicSignatureAnswer(
        signed=is_signed,
        signerName=iv.text_value if is_signed else None,
    )
- **Impact:** While `ItemPatchRequest` allows callers to invoke `action='mark_not_applicable'` on `SignatureItem` (and `projector.py:557` sets `FieldStatus.NOT_APPLICABLE`), `ReonicSignatureAnswer` does not have a `notApplicable` property (unlike `ReonicRadioAnswer` and `ReonicFreetextAnswer`). In the strict export, marking a signature as N/A is silently degraded to `signed=False, signerName=None`, rendering an explicitly excused signature indistinguishable from a missing signature.
- **Recommendation:** Add `notApplicable: bool = False` to `ReonicSignatureAnswer` and populate `notApplicable=is_na` in `projector.py:1957`.

#### R04.7 `[P2-MEDIUM]` PartStateView weakens AllowedAttachmentType to arbitrary str and rejects Video uploads *(Contract Mismatch)*
- **Location:** `site-visit-copilot\app\contracts\ui_views.py:351`
- **Evidence:** # site-visit-copilot/app/contracts/ui_views.py:351
class PartStateView(BaseModel):
    ...
    allowed_attachment_type: str | None = None

# site-visit-copilot/app/contracts/reonic_schema.py:21
AllowedAttachmentType = Literal["Image", "Pdf", "Video", "Both", "All"]
- **Impact:** PartStateView weakens `AllowedAttachmentType` to an unconstrained `str | None`. This defeats TypeScript OpenAPI code generators and breaks API contract enforcement. In addition, `PhotoCapturePayload` (d2_ingest.py:31-33) completely omits video MIME types, even though Reonic's official TypeScript schema allows `Video` and `All`.
- **Recommendation:** Change `allowed_attachment_type: AllowedAttachmentType | None = None` in `PartStateView` and import `AllowedAttachmentType` from `reonic_schema.py`. Extend `PhotoCapturePayload.mime_type` to accept video MIME types (`video/mp4`, `video/webm`, `video/quicktime`).

#### R04.8 `[P2-MEDIUM]` Pydantic models default mandatory Reonic template fields, masking corrupt templates *(Contract Mismatch)*
- **Location:** `site-visit-copilot\app\contracts\reonic_schema.py:140-215`
- **Evidence:** # site-visit-copilot/app/contracts/reonic_schema.py:140, 158, 198, 200, 212
class CheckboxItem(_ItemBase):
    description: str = ""

class RadioItem(_ItemBase):
    description: str = ""
    isDropdown: bool = Field(default=False, ...)

class FreetextItem(_ItemBase):
    description: str = ""
    rows: int = Field(default=3, ge=1)
    isSingleLine: bool = Field(default=False, ...)

class SignatureItem(_ItemBase):
    description: str = ""
    locksSegment: bool = Field(default=False, ...)
- **Impact:** In Reonic's checklist.types.ts, none of these properties are optional (e.g. `description: string;`, `isDropdown: boolean;`, `rows: number;`, `isSingleLine: boolean;`, `locksSegment: boolean;`). By providing fallback defaults in Pydantic models, corrupt or truncated checklist templates uploaded via `POST /api/checklists` will silently validate instead of failing fast, propagating incomplete schema objects into the compiler and frontend.
- **Recommendation:** Remove arbitrary default values for mandatory Reonic schema fields in `reonic_schema.py` so that Pydantic strictly validates incoming JSON templates against Reonic's official TypeScript specification.

#### R04.9 `[P2-MEDIUM]` eval.py silently swallows missing checklist_template_path and falls back to default checklist *(Silent Failure)*
- **Location:** `site-visit-copilot\app\pipeline\eval.py:320-327`
- **Evidence:** # site-visit-copilot/app/pipeline/eval.py:320-327
checklist_override: Checklist | None = None
if manifest.checklist_template_path:
    tpl_path = Path(manifest.checklist_template_path)
    if not tpl_path.is_absolute():
        tpl_path = (case_path / tpl_path).resolve()
    if tpl_path.is_file():
        checklist_override = Checklist.model_validate_json(
            tpl_path.read_text(encoding="utf-8")
        )
- **Impact:** If `manifest.checklist_template_path` has a path error, wrong extension, or missing file, `tpl_path.is_file()` silently evaluates to False. `checklist_override` stays `None`, and the evaluation runner quietly falls back to the default `reonic_h360_offer_en` checklist without any warning. Synthetic benchmarks testing custom checklists (such as `case_conditional_dag_any_checklist`) will execute against the wrong template while reporting misleading pass/fail assertions.
- **Recommendation:** Replace `if tpl_path.is_file():` with `if not tpl_path.is_file(): raise FileNotFoundError(f'Custom checklist template not found: {tpl_path}')`.

#### R04.10 `[P3-NIT]` Projector sets required=True on individual RadioParts, distorting single-choice semantics *(Domain Inaccuracy)*
- **Location:** `site-visit-copilot\app\pipeline\projector.py:661-665`
- **Evidence:** # site-visit-copilot/app/pipeline/projector.py:661-665
parts = [
    PartStateView(
        part_id=p.id,
        label=p.text,
        required=item.required,
        status=status if p.id == selected_part_id else (...),
        ...
    )
    for p in item.parts
]
- **Impact:** In checklist.types.ts:94-108, `RadioItem` has `required: boolean`, but individual `RadioPart` options do not have a `required` flag. Passing `required=item.required` to every `PartStateView` inside a `RadioItem` makes it appear to the UI and API consumers as though every individual radio option is a mandatory task, directly contradicting single-choice selection semantics.
- **Recommendation:** For `RadioItem` projections, set `required=False` on individual `PartStateView` items and rely exclusively on `ItemView.required` to represent the single-choice constraint.

---

### R05 — Roast 05: Canonical Keys & D2 Contracts (`4.5/10`)

**Summary Roast:** The canonical fact layer suffers from an acute identity crisis: CanonicalKey claims to be the single source of truth but only defines 47 keys, leaving all 7 signature items and the discrete granularity of Reonic's 18 ImagePart slots in an untyped no-man's land. Ingest, compiler, and projector have each invented their own incompatible slot naming schemes ('slot.<slug>' vs 'photo_slot.<uuid>' vs 'CanonicalKey'). Worse, d2_ingest.py doesn't even import canonical_keys.py—it maintains a conflicting shadow alias map with phantom keys! Underneath, D2EventEnvelope's untagged union lacks discriminator enforcement, causing mismatched payloads to be silently discarded while falsely issuing 200 OK acknowledgements, and the LLM extractor hardcodes a fixed 28-key whitelist overfitted to demo transcripts, immediately breaking any promise of handling non-example checklists.

**Verified Strengths:**
- Strict bidirectional AliasChoices on TranscriptSegmentIn (time_seconds / timeSeconds) and TranscriptChunkPayload (meeting_name / meetingName) seamlessly accommodate both camelCase (JS/TS frontend) and snake_case payloads.
- Comprehensive 10-bucket German building construction era classification (year_to_era_bucket) in common.py perfectly aligns with Destatis Zensus 2022 and TABULA/EPISCOPE standards.
- Clear German-English bilingual keyword normalization table in checklist_compiler (_match_bilingual_canonical_key) covering tricky domain synonyms (e.g. Zaehlerschrank vs Zaehlernummer vs Zaehlerwechsel).
- Detailed ReonicImagePartAnswer export contract in ui_views.py preserving strict fidelity to Reonic's multi-part image answer schema.

#### R05.1 `[P0-BLOCKER]` Untagged D2EventEnvelope union permits event_kind mismatches that silently drop data while returning 200 OK *(Contract Strictness / Silent Data Loss)*
- **Location:** `site-visit-copilot/app/contracts/d2_ingest.py:107-130 and site-visit-copilot/app/pipeline/d2_ingest.py:777-805`
- **Evidence:** app/contracts/d2_ingest.py:107-130:
class D2EventEnvelope(BaseModel):
    ...
    event_kind: Literal["photo_capture", "vision_observation", "transcript_chunk", "voice_note", "chat_message"]
    payload: PhotoCapturePayload | VisionObservationPayload | TranscriptChunkPayload | VoiceNotePayload | ChatMessagePayload

app/pipeline/d2_ingest.py:777-804:
self._seen_idempotency_keys.add(env.idempotency_key)
accepted_ids.append(env.event_id)
if env.event_kind == "photo_capture" and isinstance(env.payload, PhotoCapturePayload):
    ...
elif env.event_kind == "vision_observation" and isinstance(env.payload, VisionObservationPayload):
    ...
- **Impact:** D2EventEnvelope uses an untagged union without a Pydantic discriminator or cross-field validator. If a client transmits event_kind='photo_capture' with a ChatMessagePayload shape, Pydantic parses it without error. In d2_ingest.py, accepted_ids and _seen_idempotency_keys are updated BEFORE the if/elif dispatch. None of the branches execute, so the event payload is silently discarded with zero log warning while the server returns 200 OK (accepted_event_ids). Because the idempotency key was marked as seen, any future retry is permanently deduped and lost forever.
- **Recommendation:** Define an explicit Pydantic discriminated union (or a root @model_validator(mode='after')) requiring payload type to strictly match event_kind. If an unhandled or mismatched envelope is encountered in ingest_envelopes(), reject it into rejected_event_ids instead of accepted_event_ids, do NOT register its idempotency key, and log a structured error.

#### R05.2 `[P1-HIGH]` CanonicalKey enum (47 keys) omits 18 ImagePart slot granularity and all 7 Signature items from Reonic's 76-item checklist *(Domain Model / Incomplete Coverage)*
- **Location:** `site-visit-copilot/app/contracts/canonical_keys.py:8-72`
- **Evidence:** app/contracts/canonical_keys.py:8-72:
class CanonicalKey(StrEnum):
    \"\"\"All 47 verified fillable canonical fact keys from Reonic H360 offer checklists.\"\"\"
    BUILDING_IS_LISTED_HERITAGE = "building.is_listed_heritage"
    ...
    PV_GRID_SERVICE_CONNECTION_BOX_PHOTO = "pv_grid.service_connection_box_photo"
- **Impact:** Reonic's real checklist template contains 76 items (55 fillable, 18 ImagePart upload slots across 16 Image items, 7 Signature items, and 14 Title/Description items). CanonicalKey contains only 47 keys. The 7 Signature items (e.g. sig.pv_building_consultant, sig.hp_outdoor_consultant) have zero canonical key enum representation despite CopilotNextAction supporting kind='collect_signature'. Furthermore, multi-part Image items (such as 'Roof surfaces' with 2 slots: 'Roof surfaces to cover' and 'Roof surfaces not to cover', and 'Photos of the current heating system' with 'Current heating system' and 'Nameplate') share single collapsed keys ('pv.roof_surfaces_photos' and 'hp.current_heating_photos'), completely losing slot granularity in the canonical ontology. is_canonical_key() rejects all signature and slot keys.
- **Recommendation:** Expand CanonicalKey to include verified keys for all 18 discrete ImagePart slots and all 7 Signature workflow items, or formalize distinct SlotCanonicalKey and SignatureCanonicalKey enums so is_canonical_key() does not falsely reject valid checklist items.

#### R05.3 `[P1-HIGH]` Conflicting CANONICAL_KEY_ALIASES in d2_ingest maps to phantom keys rejected by canonical_keys.py *(Contract Mismatch / Architectural Drift)*
- **Location:** `site-visit-copilot/app/contracts/canonical_keys.py:222-258 vs site-visit-copilot/app/pipeline/d2_ingest.py:59-134`
- **Evidence:** app/contracts/canonical_keys.py:222-258:
CANONICAL_KEY_ALIASES: dict[str, tuple[CanonicalKey, ...]] = {
    "meter_cabinet.door_closed": (CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO,),
    "electrical.meter_cabinet_door_closed": (CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO,),
    ...
}

app/pipeline/d2_ingest.py:59-134:
CANONICAL_KEY_ALIASES: dict[str, str] = {
    "meter_cabinet.door_closed": "electrical.meter_cabinet_door_closed",
    "door_closed": "electrical.meter_cabinet_door_closed",
    "meter_cabinet.meter_type": "electrical.meter_type",
    ...
}
- **Impact:** canonical_keys.py and d2_ingest.py define two conflicting dictionaries named CANONICAL_KEY_ALIASES. In canonical_keys.py, 'meter_cabinet.door_closed' maps to CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO. In d2_ingest.py, it maps to 'electrical.meter_cabinet_door_closed'—a phantom key that does not exist in CanonicalKey! d2_ingest.py does not even import canonical_keys.py, creating architectural drift where ingest maps facts to keys that canonical_keys.is_canonical_key() rejects as invalid.
- **Recommendation:** Delete the duplicate CANONICAL_KEY_ALIASES in d2_ingest.py. Import and use the single source of truth from app.contracts.canonical_keys, ensuring all mapped alias targets are verified members of CanonicalKey.

#### R05.4 `[P1-HIGH]` Triply divergent ImagePart slot identifier conventions ('slot.<slug>' vs 'photo_slot.<uuid>' vs 'CanonicalKey') *(Contract Mismatch / Naming Inconsistency)*
- **Location:** `site-visit-copilot/app/pipeline/checklist_compiler.py:1150, site-visit-copilot/app/pipeline/d2_ingest.py:816, and site-visit-copilot/app/contracts/canonical_keys.py:73`
- **Evidence:** app/pipeline/checklist_compiler.py:1150:
slot_key = f"slot.{_slugify(part.title or item.title)}"  # e.g. slot.pv_roof_surfaces_cover

app/pipeline/d2_ingest.py:816, 890:
slot_key = f"photo_slot.{photo.hint_part_id}"  # e.g. photo_slot.842e9534-7f80-452a-b4af-4f8159b44e9a

app/pipeline/projector.py:300:
raw_slot = visit_state.fact_store.get_value(f"photo_slot.{slot.part_id}")
- **Impact:** There are three mutually incompatible conventions across the codebase for identifying the 18 ImagePart slots: checklist_compiler creates 'slot.<slug>', d2_ingest and projector use 'photo_slot.<part_id_uuid>', and canonical_keys only recognizes item-level keys like 'pv.roof_surfaces_photos'. None of these slot key variants are defined in CanonicalKey. If components exchange fact keys across stages, string lookups fail unless ad-hoc prefix hacking ('startswith(\"photo_slot.\")' or 'startswith(\"slot.\")') is applied.
- **Recommendation:** Unify slot identification onto a single canonical contract standard (e.g. 'slot.<canonical_slug>' or typed 'slot_id: UUID') across compiler, ingest, fact store, and projector, and document it in canonical_keys.py.

#### R05.5 `[P1-HIGH]` LLM transcript extractor hardcodes a 28-key whitelist and overfits example transcripts, breaking 'Any checklist' support *(Generalization / Demo Fragility)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:1994-2011 and 1201-1298`
- **Evidence:** app/pipeline/d2_ingest.py:2000-2010:
prompt = (
    "Extract grounded site-visit checklist facts from the transcript below.\n"
    "STRICT RULES:\n"
    ...
    "4. Use canonical keys from: pv.desired_size_kwp, pv.smart_energy_management, "
    "pv.target_timeline, pv.competing_offer_received, pv.other_customer_wishes, "
    "building.is_listed_heritage, building.ownership_status, building.property_type, "
    "pv.scaffolding_possible, pv.roof_pitch, pv.roof_tile_type, "
    "electrical.meter_cabinet_replacement, hp.hot_water_supply, hp.has_solar_thermal, "
    "hp.narrowest_passage_dimensions, hp.neighbour_distance_bucket, grid.customer_dob, "
    "grid.enwg_14a_module, grid.control_box_connection, pv_grid.existing_pv_system, "
    "pv_grid.existing_pv_details, grid.meter_number, grid.meter_location, "
    "pv_grid.meters_need_merging, pv_grid.meter_change_needed, hp_grid.apply_for_meter, "
    "heating.type, heating.year.\n\n"
    f"TRANSCRIPT:\n{transcript_block}"
)

app/pipeline/d2_ingest.py:1201-1204, 1271:
if h_key == "heating.type" and "other house" in context_low: continue
elif re.search(r"\b(?:ten,?\s*eleven is plenty|10[- ]?15\s*kwp)\b", low): ...
- **Impact:** The LLM transcript augmentation prompt hardcodes an explicit whitelist of only 28 keys. If a user or judge uploads any non-example checklist (e.g., commercial PV, industrial heat pump, battery storage, wallbox, tenant power), the LLM is prohibited from extracting any facts outside this 28-key list. Furthermore, deterministic regexes in d2_ingest.py are aggressively overfitted to verbatim phrases in the hackathon example transcripts ('ten, eleven is plenty', 'other house', 'friend of mine', 'talks to each other'). The claim of handling 'Any checklist' fails during transcript ingestion.
- **Recommendation:** Dynamically parameterize the LLM extraction prompt with the active checklist's compiled canonical keys and rubrics rather than a hardcoded string literal. Replace overfitted regex phrases with generalized numerical/intent extractors.

#### R05.6 `[P2-MEDIUM]` Missing core domain keys (construction year, heating type/year, main fuse, battery, wallbox) in CanonicalKey *(Domain Inaccuracy / Missing Keys)*
- **Location:** `site-visit-copilot/app/contracts/canonical_keys.py:8-72`
- **Evidence:** app/contracts/canonical_keys.py:8-72:
CanonicalKey(StrEnum) has keys for building, electrical, grid, hp, hp_grid, pv, pv_grid.

app/contracts/common.py:64-70:
class ProjectScope(StrEnum):
    PV = "pv"
    HEAT_PUMP = "heat_pump"
    BATTERY = "battery"
    WALLBOX = "wallbox"
- **Impact:** Critical German energy renovation domain keys are completely missing from CanonicalKey: 1) 'building.construction_year' / 'building.year' (the bedrock of TABULA era bucketing and TRGS 519 asbestos/VDE 4100 meter cabinet rules); 2) 'heating.type' and 'heating.year' (ingested by d2_ingest as orphan facts); 3) 'electrical.main_fuse_amps'; 4) Zero canonical keys for 'battery.*' or 'wallbox.*' despite ProjectScope defining them as core site visit scopes. Any visit scoped for Battery or Wallbox cannot store facts in canonical keys.
- **Recommendation:** Add first-class canonical keys for building.construction_year, heating.type, heating.year, electrical.main_fuse_amps, and core battery/wallbox parameters into CanonicalKey.

#### R05.7 `[P2-MEDIUM]` TranscriptSegmentIn permits empty speaker, empty text, infinite timestamps, and out-of-order segments *(Validation Gap)*
- **Location:** `site-visit-copilot/app/contracts/d2_ingest.py:55-68`
- **Evidence:** app/contracts/d2_ingest.py:55-68:
class TranscriptSegmentIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    segment_index: int | None = Field(default=None, ge=0)
    time_seconds: float = Field(
        ge=0.0,
        validation_alias=AliasChoices("time_seconds", "timeSeconds"),
    )
    speaker: str
    text: str
    speaker_role: Literal["consultant", "homeowner", "other", "unknown"] = "unknown"
- **Impact:** TranscriptSegmentIn allows speaker='' (empty string) and text='' (empty string) because neither field specifies min_length=1 (unlike VoiceNotePayload.transcript_text and ChatMessagePayload.text). Furthermore, time_seconds has no upper bound or finitude check, accepting float('inf'). TranscriptChunkPayload also lacks validation ensuring segments are chronologically sorted or non-overlapping, which can cause out-of-order fact attribution and broken self-correction processing.
- **Recommendation:** Add min_length=1 to speaker and text in TranscriptSegmentIn. Constrain time_seconds with a reasonable upper limit (e.g. le=86400.0) and enforce math.isfinite. Add a validator to TranscriptChunkPayload ensuring segments are strictly sorted by time_seconds.

#### R05.8 `[P2-MEDIUM]` FactCandidate fact_id collision on multiple facts within one transcript segment silently overwrites data *(Data Integrity / Collision Bug)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:1132`
- **Evidence:** app/pipeline/d2_ingest.py:1132-1134:
fid = f"{source_type[:2]}:{source_id_prefix}:s{seg_idx}:{key}{suffix}"
cand = FactCandidate(
    fact_id=fid,
    canonical_key=key,
    ...
)
candidates.append(cand)
- **Impact:** In d2_ingest._extract_deterministic_segments(), fact_id is computed strictly from source_id_prefix, seg_idx, key, and suffix. If a single transcript segment states two distinct facts for the same canonical key (e.g., the speaker mentions two meter numbers or corrects a measurement within the same segment), both candidates receive the identical fact_id. When stored in CanonicalFactStore._candidates (dict[str, FactCandidate]), the second candidate silently overwrites the first.
- **Recommendation:** Include an occurrence sequence counter or hash of the normalized value in the fact_id construction to prevent collisions within a single segment.

#### R05.9 `[P2-MEDIUM]` Zero-confidence vision observation is silently overridden to 0.85 high confidence *(Logic Flaw / Quality Gate Bypass)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:853`
- **Evidence:** app/pipeline/d2_ingest.py:853:
base_conf = obs.confidence if obs.confidence > 0.0 else 0.85
- **Impact:** In VisionObservationPayload, confidence defaults to 0.0 (ge=0.0, le=1.0). If an upstream vision model evaluates a photo and explicitly outputs confidence=0.0 (indicating total extraction failure or an unrecognizable image), d2_ingest treats 0.0 as falsy and silently replaces it with 0.85! A completely failed vision observation is promoted to high-confidence fact status, bypassing low-confidence review gates.
- **Recommendation:** Use a distinct sentinel or check 'if obs.confidence is not None and obs.confidence > 0.0' while allowing explicit 0.0 to remain 0.0, or set the model default to None instead of 0.0.

#### R05.10 `[P3-NIT]` canonical_keys.py is completely omitted from app.contracts package root export __all__ *(Packaging / Interface Incompleteness)*
- **Location:** `site-visit-copilot/app/contracts/__init__.py:1-191`
- **Evidence:** site-visit-copilot/app/contracts/__init__.py:102-191:
__all__ = [
    "CONTRACT_VERSION",
    "AllowedAttachmentType",
    ...
    # CanonicalKey, ALL_CANONICAL_KEYS, CANONICAL_KEY_ALIASES are entirely missing
]
- **Impact:** Although canonical_keys.py resides inside app/contracts/, neither CanonicalKey nor any of its helper functions (is_canonical_key, resolve_canonical_keys, normalize_canonical_key) are imported or exported in app/contracts/__init__.py. Any external consumer or teammate following standard package imports ('from app.contracts import CanonicalKey') encounters an immediate ImportError / AttributeError.
- **Recommendation:** Export CanonicalKey, ALL_CANONICAL_KEYS, CANONICAL_KEY_DESCRIPTIONS, CANONICAL_KEY_ALIASES, and resolution helpers in app/contracts/__init__.py and __all__.

---

### R06 — Roast 06: Backend UI Views vs Frontend Types (`2/10`)

**Summary Roast:** The backend (`ui_views.py` + `routes.py`) and React backoffice (`visit.ts` + `api.ts`) are two completely different apps that barely know each other exist. FastAPI serves a rigorous, snake_case, 4-level nested Reonic UUID tree (`ChecklistYView`) across 17 endpoints with SSE, D3 regional priors, ClickHouse flywheel, and strict zero-leakage `ReonicStrictExport`—while React runs off hardcoded camelCase slug-ID fixtures (`VisitRecord`), wires literally 1 of 17 endpoints (`void syncItemPatch` silently swallowing HTTP 404s!), exports a non-Reonic mock JSON, fakes pipeline reruns with `setTimeout`, and labels static demo metrics as "ClickHouse `eval_runs`". Even the backend's `BackofficeItemPatchCompat` band-aid defeats optimistic locking, drops multi-select checkboxes after index 0, and 400s on German radio labels. Pointing `VITE_API_URL` at the live backend during a judge demo will silently fail every write and immediately crash if any read route is wired without a full adapter layer.

**Verified Strengths:**
- `app/contracts/ui_views.py` and `app/contracts/common.py` define a rigorous, domain-faithful Pydantic v2 backend contract with strict field bounds, era-bucket consistency validators, `AliasChoices` for `plz`/`postal_code`, optimistic concurrency (`expected_item_revision`), and `ConfigDict(extra="forbid")` zero-leakage guarantees on `ReonicStrictExport`.
- `app/api/routes.py` cleanly enforces per-visit async locking (`_per_visit_lock`), `Idempotency-Key` support, uniform `ApiErrorResponse` exception handlers (`404`/`409`/`413`/`415`/`422`), and SSE `Last-Event-ID` replay with periodic heartbeats.
- `backoffice/src/types/visit.ts` is internally clean and type-safe for standalone UI prototyping—the defect is that it models an entirely separate mock domain from the FastAPI backend.

#### R06.1 `[P0-BLOCKER]` 16 of 17 FastAPI routes are completely unwired; the single wired PATCH silently 404s and swallows errors *(Integration / Silent Failure)*
- **Location:** `backoffice/src/lib/api.ts:5-37; backoffice/src/App.tsx:301-303,341-343; app/api/routes.py:308-601`
- **Evidence:** `app/api/routes.py` exposes 17 endpoints (`/api/health`, `/api/visits`, `/api/visits/{id}/checklist-y`, `/api/visits/{id}/items/{item_id}`, `/api/visits/{id}/flags/{flag_id}`, `/api/visits/{id}/photos`, `/api/visits/{id}/events`, `/api/visits/{id}/export/reonic`, `/api/d3/preview`, `/api/eval`, etc.), yet `backoffice/src/lib/api.ts:11-37` only calls ONE (`PATCH /api/visits/{visitId}/items/{itemId}`). `isBackendConfigured()` (`api.ts:7-9`) is never imported anywhere. `App.tsx:302` & `342` call `void syncItemPatch(visit.id, itemId, value)`, discarding `{ synced, error }`. Hardcoded demo IDs (`demoVisits.ts:49` `id: 'demo-lindenweg'`, `demoVisits.ts:195` `id: 'roof_tile_type'`) do not match backend visit IDs or Reonic UUIDs (`reonic_h360_offer_en.json`).
- **Impact:** The React backoffice is a completely disconnected mock UI. If `VITE_API_URL` is set during a live judge demo, every edit fires a PATCH that fails with HTTP 404 (`VISIT_NOT_FOUND` / `ITEM_NOT_FOUND`), silently swallows the error, and displays a false success toast (`'Feld gespeichert & Cross-Check aktualisiert'`, `App.tsx:337`).
- **Recommendation:** Implement real fetchers in `api.ts` for `GET /api/visits`, `GET /api/visits/{id}/checklist-y`, `PATCH /flags/{flag_id}`, `POST /photos`, `GET /export/reonic`, `GET /eval`, and `EventSource` for `/events`; surface `syncItemPatch` errors in UI toasts and disable/revert optimistic state on failure.
- **GitHub Context / Partial Overlap:** Issue #51 mentions ignoring sync failures with a success toast at App.tsx:302,342; the broader bug that 16 of 17 FastAPI routes are completely unwired and the single wired PATCH 404s is net-new.

#### R06.2 `[P0-BLOCKER]` Total structural & naming incompatibility between backend `ChecklistYView` (4-level snake_case tree) and frontend `VisitRecord` (flat camelCase mock) *(Schema Drift)*
- **Location:** `app/contracts/ui_views.py:340-478; backoffice/src/types/visit.ts:60-85,186-216`
- **Evidence:** Backend `ChecklistYView` (`ui_views.py:459-478`) uses snake_case and a 4-level nested tree: `blocks: list[BlockView]` -> `segments: list[SegmentView]` -> `items: list[ItemView]` -> `parts: list[PartStateView]`, plus `visit_id`, `visit_revision`, `intake: D1Intake`, `canonical_facts`, `d3_insights`, `compiled_batch`, `pipeline_traces`, `post_visit_action`, `summary: VisitSummaryView`. Frontend `VisitRecord` (`visit.ts:186-216`) uses camelCase and flat sibling arrays: `id`, `orderNumber`, `blocks: ChecklistBlock[]` (no `segments`; expects `shortCode`, `color: 'amber'|'sky'|'emerald'|'violet'|'slate'`, `active`), top-level `items: ChecklistItem[]`, `photos`, `photoSlots`, `handoffTasks`, `customer`, `consultant`, `progress`, `timeline`, `documents`, `houseBrief`. No adapter/mapper exists anywhere in `backoffice/src/`.
- **Impact:** Passing a live `GET /api/visits/{id}/checklist-y` or `GET /api/visits` payload into the React app crashes immediately with `TypeError: Cannot read properties of undefined` (e.g. `visit.items.filter` at `App.tsx:768`, `visit.photos.some` at `App.tsx:125`, `visit.handoffTasks.filter` at `BackofficeModals.tsx:128`).
- **Recommendation:** Create an explicit TypeScript DTO layer mirroring `ui_views.py` (or generate from FastAPI `/openapi.json`) plus a dedicated `mapChecklistYViewToVisitRecord()` adapter in `backoffice/src/lib/`, or refactor components to consume `ChecklistYView` directly.

#### R06.3 `[P0-BLOCKER]` Frontend `buildReonicExportPayload` contradicts backend `ReonicStrictExport` and leaks internal AI metadata/non-UUID keys *(Export Contract Drift)*
- **Location:** `app/contracts/ui_views.py:536-604; app/api/routes.py:543-546; backoffice/src/lib/api.ts:39-74; backoffice/src/App.tsx:718-730`
- **Evidence:** Backend `GET /api/visits/{id}/export/reonic` (`routes.py:543-546`) returns `ReonicStrictExport` (`ui_views.py:536-604`, `ConfigDict(extra="forbid")`): `{ checklistType, templateName, answers: { "<reonic-uuid>": { type, selectedPartId|text|parts|signed, ... } } }`. Frontend `buildReonicExportPayload(visit)` (`api.ts:39-74`, invoked by `App.tsx:718-730`) never calls `/export/reonic` and exports `{ visit_id, order_number, project_code, review_status, exported_at, items: { "roof_tile_type": { value, status, confidence, source, locked_by_user, evidence } }, flags: [...] }`.
- **Impact:** Clicking "Export JSON" during a judge demo downloads a non-Reonic mock payload with fake slug IDs and leaked AI metadata (`confidence`, `evidence`, `flags`) that fails Reonic's own strict schema validation (`ReonicStrictExport` rejects every single top-level key).
- **Recommendation:** Have `handleExportJson` fetch `GET ${API_BASE_URL}/api/visits/${visitId}/export/reonic` when backend is configured, and align the offline fallback serializer with `ReonicStrictExport`'s `{ checklistType, templateName, answers }` UUID schema.

#### R06.4 `[P0-BLOCKER]` `syncItemPatch` + `BackofficeItemPatchCompat` bypasses optimistic locking and silently corrupts Checkbox arrays and Radio labels *(PATCH Payload / Concurrency Bug)*
- **Location:** `backoffice/src/lib/api.ts:11-37; app/api/routes.py:112-117,411-463; app/contracts/ui_views.py:480-493; app/pipeline/orchestrator.py:911-1000,1445-1488`
- **Evidence:** Canonical `ItemPatchRequest` (`ui_views.py:480-493`) requires `expected_item_revision`, `actor`, `action`, and typed value fields (`selected_part_id`, `part_id`, `checked`, `text_value`, `attachment_ids`, `signer_name`). Frontend `api.ts:26` sends `{ value, resolved_by: 'user' }`. Backend `BackofficeItemPatchCompat` (`routes.py:112-117,424-446`) routes to `build_backoffice_compat_patch` (`orchestrator.py:911-1000`), which: (1) fetches `actual_rev = state.item_revisions.get(item_id, 1)` server-side (`line 928`), bypassing 409 optimistic locking; (2) for `Checkbox` (`lines 958-973`), only reads `selected_list[0]`, silently dropping items 2..N of `string[]` and unchecking only `parts[0]` on `[]`; (3) for `Radio` (`lines 943-956`), passes unmatched German labels raw as `selected_part_id`, triggering HTTP 400 `BAD_REQUEST` in `patch_item` (`orchestrator.py:1447`).
- **Impact:** Multi-select checkbox edits silently lose data, German radio option labels return HTTP 400 against the English Reonic template, concurrent planner/field edits silently clobber each other instead of returning 409 `REVISION_CONFLICT`, and `mark_not_applicable`/`unlock`/`sign`/`note` cannot be invoked from the UI at all.
- **Recommendation:** Make the frontend send canonical `ItemPatchRequest` payloads (tracking `item_revision` and `part_id` UUIDs from `ItemView`/`PartStateView`, plus `Idempotency-Key`), and handle multi-part checkbox diffs properly (either per-part PATCH or a batch endpoint) instead of the lossy `BackofficeItemPatchCompat` shim.

#### R06.5 `[P0-BLOCKER]` `ItemView` / `FieldStatus` / `ChecklistItemType` drift renders blank badges, dead conflict UI, and editable display-only items *(Enum & Field Drift)*
- **Location:** `app/contracts/ui_views.py:340-382; app/contracts/common.py:11-18; app/contracts/reonic_schema.py:25-37; backoffice/src/types/visit.ts:1-2,60-75; backoffice/src/components/ChecklistCard.tsx:64-95,121,409,482`
- **Evidence:** 1) Field renames between `ItemView` (`ui_views.py:357-382`) and `ChecklistItem` (`visit.ts:60-75`): `item_id` vs `id`, `item_type` vs `type`, `title` vs `label`, `locked_by_user` vs `lockedByUser`, `provenance` vs `evidence`, `origin` (`reonic_template|d3_injected`) vs `source` (`pipeline|user`), and split value fields (`selected_part_id`, `text_value`, `parts[].checked`, `parts[].attachment_ids`) vs single `value: string | string[] | null`. 2) `FieldStatus` (`common.py:11-18`) is `filled|needs_human|missing|not_applicable|hidden` (NO `'conflict'`), while TS `ItemStatus` (`visit.ts:1`) is `filled|missing|conflict|needs_human`. `ChecklistCard.tsx:64-95` (`StatusBadge`) has no `default` branch (renders blank for `not_applicable`/`hidden`), `line 121` misclassifies them as `'issues'`, and `line 409` (`item.status === 'conflict'`) never triggers on backend data (backend uses `status='needs_human'` + `review_reasons=['conflict']`). 3) `ChecklistItemType` (`reonic_schema.py:25-37`) has 11 types including 6 display-only types (`Title`, `Description`, `PlannedLayout`, `Datasheets`, `ComponentList`, `CircuitPlan`), whereas TS `ItemType` (`visit.ts:2`) only lists 5 and `ChecklistCard.tsx:482` renders edit buttons on any type other than `Signature`/`Image`.
- **Impact:** Live backend items render blank status pills for `not_applicable`/`hidden`, miscount open issues, disable the entire inline conflict-resolution UI, and render broken edit controls for the 14 display-only items in `reonic_h360_offer_en.json`.
- **Recommendation:** Sync `ItemStatus` with `FieldStatus` (`not_applicable`, `hidden`), drive conflict UI off `review_reasons.includes('conflict')`, and add all 6 display-only `ChecklistItemType` values to `ItemType` with read-only rendering in `ChecklistCard`.

#### R06.6 `[P1-HIGH]` `FlagView` enum/field mismatch and unwired `PATCH /flags/{flag_id}` disconnect the ClickHouse flywheel *(Flag Contract & Flywheel Gap)*
- **Location:** `app/contracts/ui_views.py:416-435,495-504; app/contracts/common.py:21-31; app/api/routes.py:466-477; backoffice/src/types/visit.ts:3-4,111-122; backoffice/src/components/StatusAndFlagsCard.tsx:66,280-296,319-362; backoffice/src/App.tsx:575-594`
- **Evidence:** Backend `FlagView` (`ui_views.py:416-435`) uses `flag_id`, `severity: 'info'|'warning'|'critical'`, `reason: ReviewReason` (8 values in `common.py:21-31`: `conflict`, `post_edit_evidence_conflict`, `hazard`, `low_confidence`, `signature_required`, `door_closed`, `d3_supposition`, `retake_recommended`), `detail`, `item_id: str | None`, `status: 'open'|'confirmed'|'dismissed'|'resolved'`, `provenance`, `flywheel_provenance`. Frontend `VisitFlag` (`visit.ts:3-4,111-122`) expects `id`, `level: 'high'|'medium'|'info'`, `kind: 'overlooked'|'missing'|'conflict'|'quality'`, `text`, required `recommendedAction`, non-null `itemId: string`, `evidence`, `resolved?: boolean`. `StatusAndFlagsCard.tsx:66,280-282` checks `level === 'high'|'medium'` and hardcodes demo IDs `flag_hot_water`/`flag_hak_missing` (`lines 319,330,362`). `App.tsx:575-594` toggles `resolved` locally and NEVER calls `PATCH /api/visits/{id}/flags/{flag_id}` (`routes.py:466-477`, `FlagPatchRequest` at `ui_views.py:495-504`).
- **Impact:** Critical/warning flags from the backend get zero severity styling and wrong critical counts; nullable `item_id` (e.g. visit-level D3 flags) breaks `onJumpToItem(flag.itemId)`; and resolving flags in the backoffice never triggers the ClickHouse Empirical-Bayes flywheel (`orchestrator.py:1663-1685`), a core hackathon differentiator.
- **Recommendation:** Map `FlagView.severity` (`critical->high`, `warning->medium`), handle all 8 `ReviewReason` values and nullable `item_id`, replace hardcoded flag ID checks with `reason`/`rule_code`, and wire flag confirm/dismiss actions to `PATCH /api/visits/{id}/flags/{flag_id}` sending `FlagPatchRequest`.

#### R06.7 `[P1-HIGH]` `ProvenanceBadge` & `PhotoCapturePayload` mismatch breaks evidence lightboxes, React keys, and photo uploads *(Provenance & Media Drift)*
- **Location:** `app/contracts/ui_views.py:95-115; app/contracts/d2_ingest.py:26-38; app/api/routes.py:350-389; backoffice/src/types/visit.ts:40-51,86-101; backoffice/src/components/EvidenceModal.tsx:35,51,72; backoffice/src/App.tsx:485-520`
- **Evidence:** Backend `ProvenanceBadge` (`ui_views.py:95-115`) has `source_type` (8 values: `photo|transcript|voice_note|chat|d1_intake|d3_prior|human_edit|rule_engine`), `source_id`, `label`, `quote`, `time_seconds: float | None`, `speaker: str | None`, `photo_id: str | None`, `confidence`, `captured_at` — NO `fact_id`, `url`, `file`, `segment`, `timestamp`, `text`, or `highlightLabel`. Frontend `EvidenceItem` (`visit.ts:40-51`) only allows `type: 'photo'|'transcript'`, requires `fact_id`, hardcodes `speaker?: 'Berater (Uwe)'|'Hausbesitzer'`, and renders images via `evidence.url` (`EvidenceModal.tsx:51`). Similarly, `POST /api/visits/{id}/photos` (`routes.py:350-374`) returns `PhotoCapturePayload` (`d2_ingest.py:26-38`), while `App.tsx:485-520` (`handleUploadLocalPhoto`) only calls `URL.createObjectURL(file)` and never uploads to the backend; `ChecklistYView` has no top-level `photos` array matching `PhotoRecord` (`visit.ts:86-101`).
- **Impact:** Backend provenance badges produce `undefined` React keys (`ChecklistCard.tsx:379`), render blank photo lightboxes because `url` is absent instead of calling `GET /api/visits/{id}/photos/{photo_id}`, drop 6 of 8 provenance source types (including `d3_prior` and `rule_engine`), and local photo uploads are lost on page refresh.
- **Recommendation:** Support all 8 `ProvenanceBadge.source_type` values, key badges by `source_id`, build photo URLs as `${API_BASE_URL}/api/visits/${visitId}/photos/${photo_id}`, format `time_seconds` into `MM:SS`, and wire `handleUploadLocalPhoto` to `POST /api/visits/{id}/photos` (`multipart/form-data`).

#### R06.8 `[P1-HIGH]` Zero SSE client or D3/Flywheel types in frontend; named SSE events require explicit per-type listeners *(Real-Time SSE & D3 Missing Contract)*
- **Location:** `app/api/routes.py:107-109,480-540,554-557; app/contracts/ui_views.py:118-160,297-311,506-525; backoffice/src/lib/api.ts; backoffice/src/types/visit.ts`
- **Evidence:** Backend `GET /api/visits/{id}/events` (`routes.py:107-109,480-540`) streams custom-named SSE frames (`event: y_delta | d3_update | flag_update | photo_processed | sync_ack | heartbeat`) with `SSEEventPayload` (`ui_views.py:506-524`) carrying `visit_revision`, `changed_item_ids`, `changed_flag_ids`, `d3_insights: list[D3InsightCard]`, and `flywheel_provenance: FlywheelProvenance`. Neither `backoffice/src/types/visit.ts` nor `backoffice/src/lib/api.ts` defines `EventSource`, `SSEEventPayload`, `D3InsightCard`, `FlywheelProvenance`, `CompiledDecisionBatch`, or `D1Intake`.
- **Impact:** Live updates from the field co-pilot (`POST /sync`, `POST /photos`), D3 ClickHouse regional priors (`POST /d3/preview`), and posterior updates from the flywheel never reach the backoffice UI. Note also that because `_format_sse_frame` (`routes.py:109`) sets named `event:` lines, a generic `EventSource.onmessage` handler would silently drop every event unless `addEventListener` is attached per event type.
- **Recommendation:** Add TypeScript interfaces for `SSEEventPayload`, `D3InsightCard`, and `FlywheelProvenance`, implement an `EventSource` client in `api.ts` registering `addEventListener` for all 6 event types (`y_delta`, `d3_update`, `flag_update`, `photo_processed`, `sync_ack`, `heartbeat`), and re-fetch/patch checklist state on `visit_revision` increments.

#### R06.9 `[P1-HIGH]` Hardcoded "ClickHouse `eval_runs`" scorecard & `setTimeout` pipeline progress diverge completely from `GET /api/eval` and `PipelineStageTrace` *(Misleading Telemetry / Status Drift)*
- **Location:** `app/api/routes.py:590-601; app/adapters/clickhouse_store.py:1292-1375,2325-2355; app/contracts/ui_views.py:313-321,455,474; app/contracts/common.py:101-107; backoffice/src/types/visit.ts:5-15,124-129,218-227; backoffice/src/components/BackofficeModals.tsx:315-434; backoffice/src/App.tsx:82-123`
- **Evidence:** 1) `BackofficeModals.tsx:350` labels `EvalScorecardModal` as `'ClickHouse eval_runs'`, but renders hardcoded `EVAL_BENCHMARK_METRICS` (`demoVisits.ts:1409-1456`) typed as `EvalVisitMetric` (`visit.ts:218-227`: `fieldAccuracy`, `flagRecall`, `falsePositives`, `inventedAnswers`, `status: 'pass'|'warn'`), never calling `GET /api/eval` (`routes.py:590-601`), which returns `{ leaderboard: [{ suite_id, model_name, field_accuracy, flag_recall, false_positives, hallucinated_fields, ... }], calibration, engine_mode, server_elapsed_ms }` (`clickhouse_store.py:1302-1350,2347-2352`). 2) Backend `PipelineStageTrace` (`ui_views.py:313-321`, `status: 'ok'|'skipped'|'fallback'|'error'`) and `PostVisitAction` (`common.py:101-107`: `auto_approve|planner_review|homeowner_magic_link|revisit`) don't map to frontend `PipelineProgress` (`visit.ts:124-129`: `{ triage, facts, fill, crosscheck }`) or `VisitReviewStatus` (`visit.ts:6`: `needs_review|in_clarification|approved`); `App.tsx:82-123` fakes pipeline reruns with `window.setTimeout` (450ms / 1050ms).
- **Impact:** If a judge inspects the Network tab while opening the "ClickHouse `eval_runs`" scorecard or clicking "Re-run Pipeline", zero HTTP requests are fired—exposing hardcoded numbers and `setTimeout` animations that contradict the live ClickHouse / Gemini backend claims.
- **Recommendation:** Fetch `GET /api/eval` in `EvalScorecardModal` (displaying live `leaderboard`, 10-bin ECE `calibration`, and `engine_mode`), map `ChecklistYView.pipeline_traces` and `post_visit_action` into the status header, and clearly fall back to demo fixtures only when `isBackendConfigured()` is false.

#### R06.10 `[P2-MEDIUM]` Untyped `dict[str, Any]` body/responses on 4 FastAPI routes break OpenAPI schema & TypeScript codegen *(OpenAPI / Type Safety)*
- **Location:** `app/api/routes.py:1,304-318,411-418,550,576-601`
- **Evidence:** `routes.py:415` declares `PATCH /api/visits/{visit_id}/items/{item_id}` with `raw_payload: Annotated[dict[str, Any], Body(...)]` instead of `ItemPatchRequest | BackofficeItemPatchCompat`. Meanwhile `GET /api/health` (`routes.py:308-318`), `POST /api/checklists` (`routes.py:576-587`), and `GET /api/eval` (`routes.py:590-601`) declare return type `dict[str, Any]` with no `response_model`. (Also minor doc drift: `routes.py:1,304,550` claims 11 MVP + 4 Bonus = 15 routes, while 17 routes are actually registered.)
- **Impact:** Swagger UI (`/docs`) shows an empty `{}` body for `PATCH /items/{item_id}` and untyped `object` responses for `/health`, `/checklists`, and `/eval`, breaking automated OpenAPI-to-TypeScript codegen (`openapi-typescript`) that would prevent contract drift between FastAPI and React.
- **Recommendation:** Type `patch_item`'s body parameter as `ItemPatchRequest | BackofficeItemPatchCompat` (or remove the compat shim once the frontend is updated) and add Pydantic `HealthResponse`, `ChecklistRegisterResponse`, and `EvalSummaryResponse` `response_model` definitions in `ui_views.py`.

---

### R07 — Roast 07: Reonic Mapping JSON Audit (`8.5/10`)

**Summary Roast:** The static mapping JSON reonic_h360_offer_en.json is an extraordinarily precise, battle-tested artifact: all 76 item UUIDs, 86 part UUIDs, 18 ImagePart upload slots, and 47 CanonicalKey projections match Reonic's challenge checklist to the exact byte and sha256 checksum. The README claim of '8 exact Block 2 <-> Block 3 duplicate pairs' is 100% mathematically correct; the REONIC_GROUND_TRUTH.md document had a domain flaw claiming 9 pairs by mistakenly including 'Apply for a meter?' (which exists only in Block 3). However, downstream integration code drops the ball: live_copilot_bridge.py builds a flat 1:1 dict from duplicate slot_keys that silently obliterates Block 2 photo slots, and live-copilot's schema_prompt.py looks for nonexistent 'options' arrays instead of Reonic's 'parts', effectively gutting Radio choices in Gemini Live prompts.

**Verified Strengths:**
- 100% exact UUID and Part UUID parity across all 76 ChecklistItems and 86 parts in checklist.example.en.json, with zero typos or unmapped fields.
- Air-tight cryptographic validation: template_sha256 in reonic_h360_offer_en.json perfectly matches the SHA-256 hex digest of the official checklist.example.en.json challenge drop.
- Flawless image slot decomposition: correctly identifies all 18 upload slots across 16 ImageItems, capturing multi-part uploads like roof surfaces (2 slots) and heating system nameplate (2 slots).
- Engineered distinctness guards (distinct_guards): correctly prevents conflation of hp_grid.apply_for_meter with PV meter merge/change questions, and electrical.meter_cabinet_number with grid meter numbers.
- Airtight canonical projection architecture: 47 fillable CanonicalKey enums map onto 55 fillable items via 8 dual-target duplicate groups, maintaining seamless cross-block projection.

#### R07.1 `[P1-HIGH]` Live Copilot Bridge silently overwrites Block 2 image slot UUIDs due to 1:1 slot_key dictionary comprehension *(Contract Mismatch)*
- **Location:** `site-visit-copilot\app\adapters\live_copilot_bridge.py:41-45`
- **Evidence:** `site-visit-copilot\app\adapters\live_copilot_bridge.py`:
Lines 41-45:
```python
slot_to_part = {
    str(slot["slot_key"]): str(slot["part_id"])
    for slot in raw.get("image_slots", [])
    if slot.get("slot_key") and slot.get("part_id")
}
```
In `reonic_h360_offer_en.json`, `image_slots` contains 18 slots but only 16 unique `slot_key` values. Slot 13 (Block 2 Meter 1.8.0, part `99f5a523-c637-4204-a0f9-2b7cf5a1cb3f`) and Slot 17 (Block 3 Meter 1.8.0, part `c2cc9f8f-e808-45d9-aae5-762d7e284408`) both share `slot_key = "slot.grid_meter_180"`.
Slot 16 (Block 2 POA, part `e5d8e8bc-9bca-4106-be3b-8424e5bce0f4`) and Slot 18 (Block 3 POA, part `90b82921-6619-43ba-a147-0b9f91d87485`) both share `slot_key = "slot.grid_power_of_attorney"`.
- **Impact:** Building a 1:1 dictionary from `slot_key -> part_id` causes Block 3's part IDs to silently overwrite Block 2's part IDs. When live-copilot captures a photo with `hint_part_id = "slot.grid_meter_180"`, line 168 (`_SLOT_KEY_TO_PART_ID.get(raw_slot)`) always assigns it to Block 3's part UUID, never Block 2's, breaking photo association for PV grid registrations.
- **Recommendation:** Change `_SLOT_KEY_TO_PART_ID` into a multi-value map `dict[str, list[str]]` matching `CompiledChecklist.slot_key_to_targets`, or project onto canonical fact keys using `compiled.project_canonical_fact()`.

#### R07.2 `[P1-HIGH]` Live Copilot schema prompt parser fails on real Reonic checklists (drops Radio options and multi-slot ImageParts) *(Contract Mismatch)*
- **Location:** `live-copilot\reonic_copilot\schema_prompt.py:188-238`
- **Evidence:** `live-copilot\reonic_copilot\schema_prompt.py`:
Lines 220-224:
```python
item_type = _normalize_type(item.get("type") or item.get("fieldType"))
options = [
    str(o.get("label") or o.get("value") or o) if isinstance(o, dict) else str(o)
    for o in (item.get("options") or item.get("choices") or [])
]
```
Lines 37-39:
```python
@property
def photo_slots(self) -> list[ChecklistItem]:
    return [i for i in self.items if i.item_type == "image"]
```
- **Impact:** When parsing official Reonic checklists like `checklist.example.en.json`, options are nested under `item.parts[].text`, NOT `options` or `choices`. Consequently, all 20 Radio items (58 choices) have `opts=[]` in Gemini Live prompts. Furthermore, photo slots are counted at the item level (16 `ImageItem`s) instead of traversing `parts[]` (18 `ImagePart` slots), dropping multi-slot items like roof surfaces and heating system nameplates. `Title`, `Description`, and `Signature` are also incorrectly normalized to fillable `text`.
- **Recommendation:** Update `parse_reonic_schema` to inspect `item.get("parts")` for options/labels, extract individual `ImagePart` upload slots (yielding 18 slots), and ignore display-only types (`Title`, `Description`) and human-only `Signature` items.

#### R07.3 `[P2-MEDIUM]` Ground truth doc falsely claims 9 Block 2 <-> Block 3 duplicate fields instead of 8 *(Domain Inaccuracy)*
- **Location:** `REONIC_GROUND_TRUTH.md:21-23`
- **Evidence:** `REONIC_GROUND_TRUTH.md`:
Line 21:
`Shares 9 logical fields with Block 2 under different UUIDs: Customer's DOB, § 14a EnWG, Control box connection, Meter number, Meter location, Apply for a meter?, Images: Meter 1.8.0, Power of attorney, Checkbox: Photo quality check`
Line 23:
`Block 2 (PV system grid registration) and Block 3 (Heat pump grid registration) contain 9 logically identical fields with distinct UUIDs`
- **Impact:** Falsely asserts that Block 2 and Block 3 share 9 identical fields including "Apply for a meter?". In reality, Block 2 has 20 items and Block 3 has 13 items. Block 3 contains 9 fillable items, but only 8 are duplicated from Block 2. "Apply for a meter?" (`3f99f655-a4fe-4fc8-87d0-411c9d5083c7`) exists ONLY in Block 3 (Block 2 has "Meters need merging?" and "Meter change needed?"). This contradictory ground truth caused team confusion, though the compiler authors correctly identified 8 duplicate pairs in `reonic_h360_offer_en.json` under `distinct_guards.apply_for_meter`.
- **Recommendation:** Correct `REONIC_GROUND_TRUTH.md` to state that Block 2 and Block 3 share 8 exact duplicate pairs, and document that "Apply for a meter?" is an isolated Block 3 field guarded against Block 2's merge/change items.

#### R07.4 `[P2-MEDIUM]` Static mapping JSON omits Reonic signingPersonType and locksSegment metadata for Signature items *(Contract Mismatch)*
- **Location:** `site-visit-copilot\app\mappings\reonic_h360_offer_en.json:items`
- **Evidence:** `site-visit-copilot\app\mappings\reonic_h360_offer_en.json`:
For signature items (e.g. `e0d8bd3b-0d3e-4a17-b804-9d4e11145ecd`):
```json
{
  "item_id": "e0d8bd3b-0d3e-4a17-b804-9d4e11145ecd",
  "canonical_key": "sig.pv_building_consultant",
  "block_index": 0,
  "segment_index": 1,
  "item_type": "Signature",
  "title": "Consultant's signature",
  "required": true,
  "is_fillable": false,
  "is_signature": true,
  "is_display_only": false,
  "parts": []
}
```
- **Impact:** Reonic schema defines `locksSegment: bool` and `signingPersonType: "User" | "Customer" | "Other"` on `SignatureItem`. In `checklist.example.en.json`, 6 signatures are `signingPersonType="User"` (`locksSegment=True`), while 1 (`44085697-ac56-4715-9bed-c58b9f3d4d1e` in HP Indoor) is `signingPersonType="Customer"` (`locksSegment=False`). By omitting these attributes from the mapping items, any consumer relying solely on the mapping JSON loses the distinction between customer and installer signatures.
- **Recommendation:** Include `signing_person_type` and `locks_segment` fields in `reonic_h360_offer_en.json` for all 7 signature items to ensure static mapping self-sufficiency.

#### R07.5 `[P3-NIT]` Ambiguous duplicate slot_key strings in image_slots array *(Domain Inaccuracy)*
- **Location:** `site-visit-copilot\app\mappings\reonic_h360_offer_en.json:image_slots`
- **Evidence:** `site-visit-copilot\app\mappings\reonic_h360_offer_en.json`:
Lines 82-84:
`"image_parts": 18, "unique_image_slot_keys": 16`
Slots 13 and 17 both use `"slot_key": "slot.grid_meter_180"`.
Slots 16 and 18 both use `"slot_key": "slot.grid_power_of_attorney"`.
- **Impact:** Reusing identical `slot_key` strings across distinct blocks without segment/block disambiguation (e.g. `slot.pv_grid_meter_180` vs `slot.hp_grid_meter_180`) breaks 1:1 lookup assumptions in consumers like `live_copilot_bridge.py`, requiring special handling or multi-target mappings.
- **Recommendation:** Differentiate slot keys across blocks (e.g. `slot.pv_grid_meter_180` and `slot.hp_grid_meter_180`) while keeping the shared canonical fact key `grid.meter_180_photo` for cross-block mirroring.

---

### R08 — Roast 08: Packaging, Deps & Repo Hygiene (`4.5/10`)

**Summary Roast:** The repository packaging is an illusion of enterprise rigor hiding fragile hackathon duct tape. While the team proudly touts Aikido security compliance and commits a unit test showing 'encrypted cache roundtrips', the actual production code never calls the encryption routines at all—instead dumping 77 plaintext JSON files with raw customer interview quotes right onto the disk. Live production API keys and ClickHouse cloud passwords sit naked in root environment files without a root .gitignore. The advertised 'MOCK_GEMINI=1' offline mode is a trap that immediately crashes with a RuntimeError on any clean git clone because the cache directory is gitignored and no mock generator exists. To top it off, live-copilot demands a non-existent 'fastapi>=0.135.0', developer scripts require Unix /bin/zsh and fail on Windows, and the workspace is drowning under 140MB of stray MP4s, duplicated photos, zip archives, and macOS garbage.

**Verified Strengths:**
- uv.lock is committed and pinned with exact hashes and cross-platform wheel URLs for the main site-visit-copilot service.
- The main pyproject.toml defines strict ruff linting with flake8-bandit (S) SAST rules enabled and automated per-file ignores for tests.
- The repository includes an Aikido pre-commit hook script (scripts/install-aikido-hook.sh) and GitHub Actions security workflow (.github/workflows/security.yml).
- The backoffice includes a modern lockfileVersion: 3 package-lock.json pinning exact TypeScript 5.8, React 19, and Vite 6 packages.

#### R08.1 `[P0-BLOCKER]` Live Cloud API Keys & ClickHouse Passwords Committed in Plaintext Files *(Security / Secret Leaks)*
- **Location:** `local.env:1-6 & site-visit-copilot\.env:1-10`
- **Evidence:** `local.env` lines 1-6:
`F13_API:<REDACTED>`
`CLICKHOUSE_API_KEY_SECRET:<REDACTED>`
`CLICKHOUSE_API_KEY_ID:<REDACTED>`
`GEMINI_API_KEY:<REDACTED>`
and `site-visit-copilot\.env` lines 6-9:
`CLICKHOUSE_HOST=<REDACTED_CLICKHOUSE_HOST>`
`CLICKHOUSE_PASSWORD=<REDACTED>`
- **Impact:** Live cloud production credentials for Google Gemini and AWS-hosted ClickHouse Cloud database with unhashed passwords and API keys are stored in plaintext. While `site-visit-copilot/.gitignore` ignores `.env`, the root `BBH` workspace has no gitignore, leaving `local.env` completely exposed to accidental commit, cloud sync, or leak during submission archive bundling.
- **Recommendation:** Immediately rotate and invalidate all leaked keys in Google AI Studio and ClickHouse Cloud console. Remove `local.env` and `.env` from the filesystem, rely solely on environment variables or a vault manager, and add a root `.gitignore`.
- **GitHub Context / Partial Overlap:** Clarification: neither .env nor local.env is committed to git (verified clean in #51); however, live ClickHouse admin API keys, GEMINI_API_KEY, and F13_API remain exposed in plaintext in un-gitignored parent BBH/local.env.

#### R08.2 `[P0-BLOCKER]` Offline Mock Mode Crashes with RuntimeError on Clean Git Clone Due to Gitignored Cache *(Reproducibility / Demo Blocker)*
- **Location:** `site-visit-copilot\app\clients\gemini.py:871-876`
- **Evidence:** `site-visit-copilot/app/clients/gemini.py` lines 871-876:
`path = CACHE / f"{h.hexdigest()}.json"`
`cached = _read_cache_json(path, require_decision_shape=False)`
`if cached is not None: return cached`
`if _is_mock_mode(): raise RuntimeError(f"MOCK_GEMINI=1, but no cache entry for this call ({path.name})")`
combined with `site-visit-copilot/.gitignore` line 11:
`cache/`
and `.env.example` line 21:
`# 1 = offline deterministic mock / cache mode (demo fallback)`
`MOCK_GEMINI=0`
- **Impact:** Because `cache/` is gitignored, any judge cloning the repository will receive an empty cache. If they run offline with `MOCK_GEMINI=1` as documented in `.env.example`, the application will crash with `RuntimeError: MOCK_GEMINI=1, but no cache entry for this call (...)` whenever `generate_json()` is executed. This makes offline evaluation and hackathon reproducibility impossible without the author's local uncommitted cache.
- **Recommendation:** Provide a pre-seeded, sanitized, committed offline fixture cache (or synthetic mock fallback generator) rather than relying on an untracked cache folder that causes instant runtime crashes on a clean clone.

#### R08.4 `[P1-HIGH]` Hallucinated Version Constraints (`fastapi>=0.135.0`, `cryptography>=50.0.2`) Break Pip Resolution *(Dependency Traps)*
- **Location:** `live-copilot\requirements.txt:2 & site-visit-copilot\pyproject.toml:8-10`
- **Evidence:** `live-copilot\requirements.txt` line 2:
`fastapi>=0.135.0`
`site-visit-copilot\pyproject.toml` lines 8-10:
`python-multipart>=0.0.12`
`google-genai>=3.2`
`cryptography>=50.0.2`
Installed in environment:
`fastapi: 0.115.0`
`cryptography: 49.0.0`
`google-genai: 2.12.1`
- **Impact:** `fastapi>=0.135.0` in `live-copilot/requirements.txt` is an impossible hallucinated dependency version constraint (FastAPI 0.135.0 does not exist; current release is ~0.115). Any judge or developer running `pip install -r requirements.txt` will fail with version resolution errors. Similarly, `pyproject.toml` specifies `cryptography>=50.0.2` and `google-genai>=3.2`, breaking standard environments pinned to current stable packages.
- **Recommendation:** Fix `live-copilot/requirements.txt` to `fastapi>=0.115.0` and align `pyproject.toml` constraints with actual released package versions compatible with Python 3.12/3.13.

#### R08.5 `[P1-HIGH]` Split-Brain Disconnected Repositories with No Unified Root Packaging or Orchestration *(Repo Architecture / Monorepo Hygiene)*
- **Location:** ``
- **Evidence:** The root workspace `<HOME>\Documents\Antigravity\BBH` contains:
- `site-visit-copilot` (git repo `https://github.com/YockerFX/site-visit-copilot.git`)
- `live-copilot` (git-untracked mirror of `https://github.com/Matteomio16/AI-vision-duo.git`)
- `data_reonic_big_hack` (untracked challenge files)
There is no root `pyproject.toml`, no root `docker-compose.yml`, no git submodules, and no workspace configuration linking the two codebases. `site-visit-copilot/.venv` does not contain `pipecat-ai` or `loguru`.
- **Impact:** Judges cloning `site-visit-copilot` get an incomplete project that lacks the live video/voice layer entirely. Anyone attempting to run both services must manually manage two conflicting virtual environments with different Python dependency sets and no automated startup orchestration.
- **Recommendation:** Unify the project into a proper monorepo or git submodule structure with a top-level `docker-compose.yml` or root task runner (e.g. `Makefile` or `justfile`) orchestrating both backend and live-copilot.

#### R08.6 `[P2-MEDIUM]` Platform-Incompatible Unix Zsh Scripts & Symlinks That Fail on Windows *(Cross-Platform Compatibility)*
- **Location:** `site-visit-copilot\scripts\worktree.sh:1-16 & scripts\agy-issue.sh:1-27`
- **Evidence:** `site-visit-copilot/scripts/worktree.sh` line 1: `#!/bin/zsh`
`site-visit-copilot/scripts/worktree.sh` line 14: `ln -sfn "$REPO/data" "$WT/data"`
`site-visit-copilot/scripts/install-aikido-hook.sh` line 6: `chmod +x "${REPO_ROOT}/.githooks/pre-commit"`
`site-visit-copilot/scripts/agy-issue.sh` line 19: `exec agy --dangerously-skip-permissions ...`
Hardcoded GitHub logins on line 8 of `worktree.sh` and `agy-issue.sh`:
`[[ " YockerFX Matteomio16 r00tnomade 8dorik " == *" $AUTHOR "* ]]`
- **Impact:** All automation scripts are hardcoded for Unix `/bin/zsh` with POSIX symlinks and chmod calls that completely fail on Windows. Furthermore, team member GitHub usernames are hardcoded into validation guards, causing external contributors or judges to be rejected by the scripts.
- **Recommendation:** Replace shell-specific scripts with cross-platform Python scripts (`scripts/*.py`) and remove hardcoded GitHub usernames from execution guards.
- **GitHub Context / Partial Overlap:** Issues #47 and #50 track security flaws in worktree.sh/agy-issue.sh (data symlink and --dangerously-skip-permissions); Windows incompatibility (#!/bin/zsh, POSIX ln/chmod) is net-new.

#### R08.7 `[P2-MEDIUM]` 140MB+ of Redundant MP4 Videos, Zip Archives, Duplicate JPEGs, and macOS Metadata *(Repo Hygiene / Bloat)*
- **Location:** ``
- **Evidence:** Root workspace contains ~140MB of binary clutter:
- 5 high-bitrate MP4 files in workspace root (~58.5MB total): `reonic_hackathon_winning_demo_60s.mp4` (17.6MB), `reonic_site_visit_copilot_demo.mp4` (10.8MB), `reonic_demo_tesla_style.mp4` (10.6MB), `reonic_demo_apple_style.mp4` (10.2MB), `reonic_demo_anthropic_style.mp4` (9.3MB).
- `data_reonic_big_hack/Hackathon Images (1).zip` (41.3MB) plus unzipped `Hackathon Images` (39.6MB).
- `__MACOSX/` directory containing 54 junk metadata fork files.
Inside git tracking: 12 duplicate JPEG files committed in both `eval/visits/demo-lindenweg/photos/` and `backoffice/public/demo-photos/`, plus 6 raw 1.5MB PNGs in `docs/pitch-assets/uwe-keyframes/` (23MB git object bloat).
- **Impact:** Bloats submission archives and repository clone times with redundant media, duplicate photos, zip files, and macOS filesystem artifacts.
- **Recommendation:** Store demo videos on external hosting (YouTube/Loom/Vimeo/Cloudflare R2), remove `__MACOSX` and redundant zip files, and symlink or deduplicate demo photos between eval and frontend.

#### R08.8 `[P2-MEDIUM]` Backoffice Frontend Has No Static Mount in FastAPI and Missing Build Pipeline *(Frontend Packaging & Integration)*
- **Location:** `site-visit-copilot\backoffice\package.json:6-11`
- **Evidence:** `site-visit-copilot/backoffice/package.json` defines:
`"scripts": { "dev": "vite", "build": "tsc -b && vite build", "lint": "eslint .", "preview": "vite preview" }`
`site-visit-copilot/backoffice/node_modules/` does not exist.
`site-visit-copilot/app/main.py` contains no `StaticFiles` mount pointing to `backoffice/dist`.
- **Impact:** The backoffice React application is completely decoupled from the FastAPI backend. There is no unified build step, no production artifact served by FastAPI, and a judge running the backend only gets raw REST API endpoints without a working UI unless they manually run `npm install` and `npm run dev` in a separate terminal.
- **Recommendation:** Add a `build` step that compiles the backoffice into static assets and mount `StaticFiles(directory='backoffice/dist', html=True)` in FastAPI so a single `uvicorn` command delivers both backend and UI.

#### R08.9 `[P2-MEDIUM]` Missing Root Workspace .gitignore Exposes Parent Secrets and Database Files *(Repo Hygiene / Secret Leak Risk)*
- **Location:** ``
- **Evidence:** `<HOME>\Documents\Antigravity\BBH` has no `.git` and no `.gitignore` file.
Inside this root directory sit `local.env` (containing live ClickHouse and Gemini API keys), `live-copilot/data/reonic_copilot.db`, `data_reonic_big_hack/`, and 5 MP4 demo files.
- **Impact:** Any attempt to initialize git at the root or create a zip archive for hackathon submission will accidentally bundle live secrets (`local.env`) and large binary blobs into public repositories or submission review portals.
- **Recommendation:** Create a root `.gitignore` ignoring `local.env`, `.env*`, `*.mp4`, `*.zip`, `__MACOSX`, and `*.db`.

---

## Wave 2: 9-Stage Pipeline, Eval Harness & Gemini Client (R09–R18)

### R09 — Roast 09: Checklist Compiler (`5.5/10`)

**Summary Roast:** ChecklistCompiler claims to be an extensible 'Any Reonic checklist' compiler with an 'O(N) ConditionalAction DAG evaluator', but under the hood it is heavily overfitted to checklist.example.en.json. It constructs no DAG, runs no topological sort, and has zero cycle or forward-reference guards: placing a dependent question before its trigger permanently locks the item as hidden. The static mapping bypass is brittle—cloning the example checklist with modified ImagePart IDs crashes with an unhandled KeyError. SHA-256 fingerprinting diverges between raw disk bytes and in-memory payloads (compounding Windows CRLF issues), duplicate detection is blinded to intra-block duplicates, Image slot keys lack uniqueness guarantees, and the entire system falls back to a closed taxonomy of 47 residential H360 keys. It is a capable parser for the Big Berlin Hack example, but far from a general-purpose Reonic checklist engine.

**Verified Strengths:**
- Pydantic v2 schema in reonic_schema.py provides a faithful mirror of Reonic's TypeScript types with dual alias support (camelCase and snake_case).
- Fast single-pass visibility evaluation executes in sub-millisecond time when checklists adhere to clean linear ordering.
- Bilingual German/English string folding (_normalize_de_en) with domain-specific keyword guards accurately identifies the tricky distinction between meter cabinet numbers and electricity meter serial numbers.
- Deterministic fallback architecture allows offline heuristic compilation with opt-in batched Gemini decision mapping when live API keys are present.
- ImageItem parts are properly flattened into CompiledImageSlot records tracking requiredness, maxAttachments, and allowedAttachmentType.

#### R09.1 `[P1-HIGH]` No DAG compilation, topological sort, or cycle/forward-reference guards in ConditionalAction evaluator *(DAG Compilation & Logic)*
- **Location:** `site-visit-copilot/app/pipeline/checklist_compiler.py:85-127`
- **Evidence:** def evaluate_visibility(checklist: Checklist, filled_parts: set[tuple[str, str]]) -> dict[str, bool]:
    item_visibility: dict[str, bool] = {}
    for block in checklist.blocks:
        ...
        for segment in block.segments:
            ...
            for item in segment.items:
                item_visible = segment_visible and _eval_condition(item.conditionalAction, item_visibility, filled_parts)
                item_visibility[item.id] = item_visible
- **Impact:** If a checklist author places a dependent question before its trigger (forward reference), the compiler evaluates the trigger as unvisited/hidden (target_visible=False), permanently hiding the item even when its trigger is fulfilled. If a cycle exists, items deadlock into invisible states. Furthermore, Reonic scoping rules (items only reference earlier items in the same segment; segments only earlier segments in the same block) are never validated.
- **Recommendation:** Implement a true two-phase DAG compilation: (1) build an explicit dependency graph of items/segments/blocks, (2) run cycle detection (e.g. Tarjan's or topological sort) and validate Reonic backward-scoping constraints at compile time, raising validation errors for forward references, cycles, or dangling item UUIDs before evaluation.

#### R09.2 `[P1-HIGH]` Incomplete static mapping signature check causes unhandled KeyError crash on modified ImagePart IDs *(Crash & Data Integrity)*
- **Location:** `site-visit-copilot/app/pipeline/checklist_compiler.py:623-631, 1011-1014`
- **Evidence:** def _matches_static_mapping(self, checklist: Checklist, template_sha256: str) -> bool:
    ...
    current_signature = tuple(
        (item.id, item.type)
        for block in checklist.blocks
        for segment in block.segments
        for item in segment.items
    )
    return current_signature == self._static_item_signature
...
# In _compile_from_static_mapping:
if isinstance(item, ImageItem):
    for part in item.parts:
        slot_entry = static_slots_by_part_id[part.id]
- **Impact:** If an admin or installer clones the standard Reonic template and modifies an ImagePart UUID, renames a slot, or adds custom photo requirements, _matches_static_mapping returns True because only (item.id, item.type) is checked. _compile_from_static_mapping then immediately crashes with an unhandled KeyError: '<modified-part-uuid>', taking down the compilation process. Additionally, any customized titles or options are silently overwritten by the static JSON.
- **Recommendation:** Remove the loose tuple((item.id, item.type)) signature match, or require that part IDs and titles also match. If template_sha256 does not match the static mapping, fall through to heuristic compilation rather than risking a KeyError crash on modified parts.

#### R09.3 `[P1-HIGH]` Inconsistent SHA-256 fingerprinting between compile_file (raw bytes) and compile (canonical JSON) *(Non-Determinism & Caching)*
- **Location:** `site-visit-copilot/app/pipeline/checklist_compiler.py:58-74, 640-647`
- **Evidence:** def compute_checklist_hash(checklist: Checklist | dict[str, Any], *, raw_bytes: bytes | None = None) -> str:
    if raw_bytes is not None:
        return hashlib.sha256(raw_bytes).hexdigest()
    payload = checklist.model_dump(mode="json", exclude_none=True) if isinstance(checklist, Checklist) else checklist
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
- **Impact:** Calling compile_file() produces the raw disk hash (b9372c...), whereas calling compile() on an in-memory dict or Pydantic Checklist (e.g. from an API request or test fixture) produces the minified JSON hash (316327...). The exact same checklist template gets two different SHA-256 hashes, leading to cache misses, double compilation, and failing the static mapping hash match for API payloads. On Windows, CRLF line endings on disk further alter raw_bytes hashes.
- **Recommendation:** Compute template_sha256 exclusively over the canonicalized normalized Pydantic model payload (or canonical JSON), eliminating raw_bytes hashing so fingerprinting is strictly deterministic across disk, API payloads, and operating system line-ending conventions.

#### R09.4 `[P1-HIGH]` Cross-block duplicate detection suffers from 48-char slug truncation collisions and intra-block blindness *(Data Corruption & Collision)*
- **Location:** `site-visit-copilot/app/pipeline/checklist_compiler.py:77-83, 1080-1115`
- **Evidence:** # In _compile_with_heuristics:
norm = (item.type, _slugify(item.title))
title_blocks.setdefault(norm, set()).add(b_idx)
...
is_cross_block_dup = (item.type in FILLABLE_TYPES and len(title_blocks.get((item.type, slug), set())) > 1)
...
def _slugify(text: str, max_len: int = 48) -> str:
    ...
    return cleaned[:max_len].rstrip("_")
- **Impact:** 1. Truncation Collision: Long technical question titles sharing their first 48 slugified characters produce identical slugs and are falsely classified as duplicates, collapsing two distinct questions into shared.<slug> and causing answers to overwrite each other. 2. Intra-Block Blindness: Identical questions repeated in different segments of the same block have len(title_blocks)==1, so they are not recognized as duplicates and are given disjoint suffixed keys (key and key_2). The duplicate logic was hardcoded solely to catch the Block 2 vs Block 3 pattern of checklist.example.en.json.
- **Recommendation:** Do not truncate titles to 48 characters when building uniqueness keys, or append a hash of the full normalized title. Detect duplicates across both blocks and segments, and verify part structures/types before coalescing distinct items into shared canonical keys.

#### R09.5 `[P1-HIGH]` Non-unique Image slot_key generation collapses multiple photo slots into a single upload key *(Collision & Data Loss)*
- **Location:** `site-visit-copilot/app/pipeline/checklist_compiler.py:1148-1171`
- **Evidence:** if isinstance(item, ImageItem):
    for part in item.parts:
        slot_key = f"slot.{_slugify(part.title or item.title)}"
        image_slots.append(CompiledImageSlot(slot_key=slot_key, ...))
        canonical_to_targets.setdefault(canonical_key, []).append((item.id, part.id))
        slot_key_to_targets.setdefault(slot_key, []).append((item.id, part.id))
- **Impact:** Unlike canonical_key (which uses seen_non_dup_keys with numeric suffixes _2, _3), slot_key has zero collision prevention. If multiple Image items or parts in an arbitrary checklist have identical or generic titles (e.g. 'Overview', 'Nameplate', 'Front', 'Detail'), they all receive slot_key = 'slot.overview'. Uploading a photo to that slot key causes project_canonical_fact('slot.overview') to return all matching targets, fanning out a single photo across multiple unrelated checklist slots.
- **Recommendation:** Guarantee slot_key uniqueness across the checklist by appending unique counters or incorporating block/segment slug prefixes when part titles collide (e.g. slot.roof_overview vs slot.meter_overview).

#### R09.6 `[P1-HIGH]` Mutable self._last_compiled causes cross-request fact projection leakage in concurrent runs *(Concurrency & State Leakage)*
- **Location:** `site-visit-copilot/app/pipeline/checklist_compiler.py:607, 665, 682, 1209-1221`
- **Evidence:** def project_canonical_fact(
    self,
    canonical_key: str,
    *,
    compiled: CompiledChecklist | None = None,
    part_label: str | None = None,
) -> list[tuple[str, str | None]]:
    active = compiled or self._last_compiled
    if active is not None:
        return active.project_canonical_fact(canonical_key, part_label=part_label)
    if self._static_mapping is None:
        return []
- **Impact:** ChecklistCompiler caches mutable state in self._last_compiled across calls. In a concurrent server environment (such as FastAPI handling multiple inspections simultaneously), Request A compiling Checklist A and Request B compiling Checklist B will result in Request A projecting its facts onto Request B's checklist UUIDs. Furthermore, if compile() was never called, it silently falls back to projecting against the static English example checklist instead of signaling an error.
- **Recommendation:** Make ChecklistCompiler stateless: remove self._last_compiled, require callers to supply the target CompiledChecklist explicitly, and avoid fallbacks to the static mapping of a specific template.

#### R09.7 `[P2-MEDIUM]` Dangling condition references silently fulfill filled=False predicates without validation errors *(Silent Failure & Logic Error)*
- **Location:** `site-visit-copilot/app/pipeline/checklist_compiler.py:85-101`
- **Evidence:** def _eval_condition(
    action: ConditionalAction | None,
    item_visibility: dict[str, bool],
    filled_parts: set[tuple[str, str]],
) -> bool:
    ...
    cond = action.condition
    target_visible = item_visibility.get(cond.itemId, False)
    effective_filled = target_visible and ((cond.itemId, cond.partId) in filled_parts)
    condition_holds = effective_filled == cond.filled
    if action.action == "show":
        return condition_holds
    return not condition_holds
- **Impact:** If a checklist author mistypes an itemId or references a deleted item/part, item_visibility.get(cond.itemId, False) silently returns False. If the rule specifies filled=False (e.g. 'show when task X is not done'), condition_holds evaluates to True (False == False). The item is erroneously shown or hidden based on a phantom ID without a compiler warning, syntax diagnostic, or validation failure.
- **Recommendation:** Validate at compile time that every cond.itemId and cond.partId exists in the checklist and references a Checkbox, Radio, or Image item as required by the Reonic specification. Raise a ValidationError or mark the condition invalid rather than treating missing items as filled=False.

#### R09.8 `[P2-MEDIUM]` Duplicate item IDs silently overwrite items_by_id and corrupt item visibility tracking *(Data Loss & Contract Violation)*
- **Location:** `site-visit-copilot/app/pipeline/checklist_compiler.py:126, 1145`
- **Evidence:** for b_idx, block in enumerate(checklist.blocks):
    for s_idx, segment in enumerate(block.segments):
        for i_idx, item in enumerate(segment.items):
            ...
            items_by_id[item.id] = meta
            canonical_to_items.setdefault(canonical_key, []).append(item.id)
- **Impact:** Per Reonic schema (checklist.types.ts line 53), item IDs must be unique within a checklist. If an input checklist contains duplicate item IDs, items_by_id[item.id] = meta and item_visibility[item.id] = item_visible silently overwrite earlier items with later ones. total_items reports fewer items than exist in the template, and visibility and fact projection for the overwritten items are permanently lost.
- **Recommendation:** Add an item ID uniqueness check during checklist validation. Reject or disambiguate duplicate item IDs with an explicit compiler diagnostic before indexing.

#### R09.9 `[P2-MEDIUM]` 'Any checklist' claim is bottlenecked by closed 47-key residential H360 taxonomy and pseudo-random mock mappings *(Taxonomy & Extensibility)*
- **Location:** `site-visit-copilot/app/pipeline/checklist_compiler.py:340-540, 793-830`
- **Evidence:** # In _match_bilingual_canonical_key:
if any(tok in t for tok in ("zaehler beantragen", "neuen zaehler", "waermepumpenzaehler", ...)):
    return CanonicalKey.HP_GRID_APPLY_FOR_METER
...
# In _run_batched_decision_mapper:
raw_criteria: dict[str, str] = {key.value: CANONICAL_KEY_DESCRIPTIONS[key] for key in CanonicalKey}
raw_criteria[_CUSTOM_OTHER_CHOICE] = "No standard canonical key matches this item; keep custom template-specific key."
- **Impact:** Despite claims of supporting 'Any Reonic checklist', the compiler's heuristics and Decision Mapper are strictly closed to the 47 CanonicalKeys from the residential H360 offer domain. In commercial PV (b360), battery, or installation checklists, unmapped items receive synthetic slugs (e.g. prefix.slug) that D3Engine and rules_dag completely ignore because statutory rules only match on the 47 hardcoded keys. Furthermore, under Gemini mock mode, the Decision Mapper randomly binds ambiguous items to one of the 47 keys with >=72% confidence, corrupting the domain model.
- **Recommendation:** Generalize the canonical key registry into an extensible domain ontology allowing dynamic checklist domains (commercial PV, installation, B2B) to register domain-specific facts and D3 rules, rather than forcing everything into the 47 residential H360 offer keys or unhandled synthetic slugs.

#### R09.10 `[P3-NIT]` Non-ASCII / multilingual checklist titles degrade into colliding 'unnamed' slugs *(Internationalization & Robustness)*
- **Location:** `site-visit-copilot/app/pipeline/checklist_compiler.py:55, 77-83`
- **Evidence:** def _slugify(text: str, max_len: int = 48) -> str:
    cleaned = _NON_ALNUM_RE.sub("_", text.lower()).strip("_")
    if not cleaned:
        return "unnamed"
    return cleaned[:max_len].rstrip("_")
- **Impact:** _NON_ALNUM_RE = re.compile(r'[^a-z0-9]+') strips all non-ASCII characters. While German umlauts are handled via _normalize_de_en, any checklist in French (accents), Spanish (ñ), Polish, or non-Latin scripts (Cyrillic, Greek) has its titles stripped to empty strings, defaulting to 'unnamed'. Multiple items collapse into slot.unnamed and unnamed.unnamed, breaking slot addressing and fact projection for non-German/English European checklists.
- **Recommendation:** Use unicodedata.normalize('NFKD', text) to strip diacritics into ASCII base letters, or allow Unicode alphanumeric characters (\w) in slugs to prevent multilingual checklists from degrading into 'unnamed' collisions.

---

### R10 — Roast 10: D3 Pre-Visit Engine (`5.5/10`)

**Summary Roast:** D3Engine looks impressive on a slide deck—sub-millisecond Zensus EPSG:3035 projection, dual-zone TA Laerm acoustics, Empirical-Bayes flywheel, and SDK-validated gemini-decision-1 compilation—but under live edge-case testing it breaks in ways a sharp judge will spot immediately. VDE4100-OPENDOOR has inverted noul polarity so clean open-door photos fire DOOR_CLOSED alarms while closed doors pass; neighborhood share_2010_plus >= 0.70 silences explicit 1968 houses while also suppressing age-independent EnWG/VNB/acoustic checks on 2019 builds; battery-only jobs get asbestos roof cards and HP-only jobs promote a KfW 458 subsidy grant into a CRITICAL RISK_PRIOR flag clamped to EUR 0 while dropping R290/HAK/Heritage hazards; unknown PLZs hallucinate a fictional 'ENERGIE Region' VNB at 95% posterior with fake n=250; and confirming an acoustic violation actually drops its posterior from 92% to 47.3%.

**Verified Strengths:**
- Pure-stdlib ETRS89-LAEA (EPSG:3035) latlon_to_gitter_id_1km projection accurately reproduces Destatis Zensus 2022 1 km grid IDs without heavy GIS dependencies.
- Dual-zone TA Laerm acoustic screening (compute_ta_laerm_margin) implements clean hemispherical ISO 9613-2 / BWP divergence math (K_0 = 3/6/9 dB for free/wall/corner) for both WA (40 dB) and WR (35 dB) night limits with automatic quiet-archetype lookup.
- Happy-path v1beta gemini-decision-1 compilation enforces ^[A-Za-z0-9_-]{1,64}$ q_ids, control-character stripping, UTF-8 option sorting, and live google.genai.decisions.Question SDK schema validation in tests.
- Clean D3StoreLike protocol decoupling allows sub-millisecond (<1 ms) offline execution with canonical-key alias resolution linking statutory rules directly to Reonic Checklist X UUIDs.

#### R10.1 `[P0-BLOCKER]` VDE4100-OPENDOOR noul polarity is inverted, firing DOOR_CLOSED on open cabinets and missing closed ones *(Domain Logic / False Alarm & Missed Hazard)*
- **Location:** `site-visit-copilot/app/pipeline/d3_engine.py:423-443 (with seed_d3_clickhouse.py:227-254 & adjudicator.py:938-959)`
- **Evidence:** d3_engine.py:423-443 compiles VDE4100-OPENDOOR verbatim from seed_d3_clickhouse.py:227-254 with true_description='Meter cabinet interior clearly visible with door open' (TRUE = safe/open). In adjudicator.py:938-959, any always_on_safety noul question with noul >= 0.85 triggers FlagView(reason=ReviewReason.DOOR_CLOSED).
- **Impact:** Complete polarity inversion in live Pass 1 multimodal adjudication: a valid open-door meter cabinet photo (noul ~ 0.97) triggers a false DOOR_CLOSED alarm, while a genuinely closed cabinet door (noul ~ 0.03) silently passes with zero flag.
- **Recommendation:** Invert the VDE4100-OPENDOOR criterion to positive-hazard polarity ('Meter cabinet door is closed or interior is obstructed') or attach an explicit polarity field on CompiledDecisionQuestion honored by adjudicator.py.

#### R10.2 `[P1-HIGH]` silent_by_default lets Zensus neighborhood age override explicit 1968 builds and suppresses age-independent statutory checks *(Threshold Calibration / Missed Hazard)*
- **Location:** `site-visit-copilot/app/pipeline/d3_engine.py:734-782, 805-905`
- **Evidence:** d3_engine.py:736-741 computes `silent_by_default = bool(ctx.get('silent_by_default', False)) or share_2010_plus >= 0.70 or era_bucket == EraBucket.ERA_2010_PLUS`. Verified live: D1Intake(postal_code='81829', construction_year=1968, project_scope=[PV, HEAT_PUMP]) returns silent_by_default=True, insights=[], qs=6 despite p_prior_meter_swap=0.75 and p_prior_asbestos=0.58. Conversely, a 2019 HP visit with hp_neighbour_distance_m=None returns insights=[] and 0 TA Laerm/VNB/EnWG questions.
- **Impact:** An explicit pre-1970 building located in a modern Zensus cell (81829 Munich 0.78, 10557 Berlin 0.76) has ALL pre-visit hazard cards and 13 statutory photo questions silently suppressed. Simultaneously, post-2010 builds lose age-independent statutory checks (VNB TAB profile, EnWG 14a, EEG 9 Solarspitzengesetz, and TA Laerm photo checks when distance is unknown).
- **Recommendation:** Gate neighborhood share_2010_plus >= 0.70 ONLY when explicit construction_year/era_bucket is absent, and scope silent_by_default strictly to age-dependent rules (VDE4100/TRGS519/HERITAGE) while keeping age-independent grid/regulatory/acoustic checks (VNB TAB, EnWG 14a, EEG 9, TA Laerm) active.

#### R10.3 `[P1-HIGH]` Always-on questions bypass project_scope and coarse domain matching leaks PV/HP/Battery rules across scopes *(Scope Filtering / False Alarm)*
- **Location:** `site-visit-copilot/app/pipeline/d3_engine.py:351-367, 755-774`
- **Evidence:** d3_engine.py:755-765 compiles is_always_on questions BEFORE calling _rule_matches_scope, so PV-only compiles DIN378-R290-SCHUTZBEREICH and HP-only compiles TRGS519-CORRUGATED & TRGS519-SLATE. In _rule_matches_scope (lines 351-367), domain='grid' returns True unconditionally (firing EEG9-SOLARSPITZEN on HP-only and ENWG14A-* on PV-only), and 'roof'/'scaffold' matches ProjectScope.BATTERY, emitting d3:TRGS519-CORRUGATED on battery-only installs.
- **Impact:** Wastes gemini-decision-1 question budget on out-of-scope hazards and produces nonsensical UI/flag alerts (asbestos roof warnings for indoor cellar batteries; PV 60% feed-in cap for HP-only; R290 propane checks for PV-only; §14a controllable-load checks for PV-only).
- **Recommendation:** Apply _rule_matches_scope before compiling always-on questions; restrict 'roof'/'scaffold' to ProjectScope.PV only; and enforce per-rule scope requirements for EEG9-SOLARSPITZEN (PV), VDE4100-FERRARIS (PV), and ENWG14A-* (HEAT_PUMP | BATTERY | WALLBOX).

#### R10.4 `[P1-HIGH]` elif other_candidates shadows real hazards and promotes KfW 458 subsidy into a critical RISK_PRIOR card with clamped 0 EUR cost *(Ranking & Cost Math / False Alarm & Missed Hazard)*
- **Location:** `site-visit-copilot/app/pipeline/d3_engine.py:487-488, 853-882 (with projector.py:1174)`
- **Evidence:** d3_engine.py:853-882 uses `if trgs_candidates: ... elif other_candidates:`, making other_candidates unreachable on every pre-1995 PV/hybrid visit (e.g., 1910 Berlin 10115 drops HERITAGE-DENKMALSCHUTZ p=0.45 and HAK-35A-CAPACITY p=0.56 behind TRGS519 p=0.28). On HP-only 1975 86316 Friedberg, KFW458-UMFELD (subsidy grant with cost_delta_eur_min=-15000, max=-9000) wins other_candidates[0] (score=0.78), gets clamped to cost 0..0 at lines 487-488, is emitted as D3InsightTier.RISK_PRIOR, and is promoted to severity='critical' by projector.py:1174.
- **Impact:** On HP-only visits in fossil-heavy PLZs, a government subsidy grant is surfaced as a CRITICAL risk flag with EUR 0 cost while real R290 propane and 35A HAK capacity hazards are silently dropped. On pre-1995 PV/hybrid visits, Heritage, HAK, R290, and Scaffolding hazards can never surface as D3 cards.
- **Recommendation:** Exclude subsidy/opportunity rules (KFW458-UMFELD) from RISK_PRIOR hazard ranking (or create a dedicated tier preserving negative cost deltas), and rank TRGS519 alongside other high-severity hazards by risk score instead of hard-shadowing other_candidates with elif.

#### R10.5 `[P1-HIGH]` Unknown PLZs fabricate 'ENERGIE Region' VNB card at 95% posterior and fake sample_n=250 *(Unknown PLZ / Fabricated Confidence)*
- **Location:** `site-visit-copilot/app/pipeline/d3_engine.py:648-697 (with clickhouse_store.py:722-746, 938-958)`
- **Evidence:** d3_engine.py:648-697 ignores mastr.get('match_level') ('default' / 'prefix_3digit'). Verified live for postal_code='99999': clickhouse_store.py:722-746 returns fictional 'ENERGIE Region' (SNB931245678901, pv_count=250, apz_strictness='pragmatic'), and _build_vnb_card emits posterior=0.95, sample_n=250, ci_lower_95=0.9155, prior_source='bnetza_mastr_default'. Prefix fallback (clickhouse_store.py:939-943) also maps any unmapped 818xx Munich PLZ to 81829 Messestadt Riem (share_2010_plus=0.78).
- **Impact:** For any PLZ outside the seeded table (a very likely judge test), the copilot fabricates a non-existent grid operator with 95% confidence and n=250, and tells the consultant APZ is 'pragmatic'—risking EUR 1.4k-3.0k under-quoting if the real VNB is strict.
- **Recommendation:** When match_level == 'default', suppress or explicitly flag the VNB card as unverified fallback (e.g., low confidence, sample_n=0, 'Manual VNB lookup required') instead of displaying posterior=0.95 / sample_n=250; downgrade confidence on prefix_3digit matches and never trigger silent_by_default from a 3-digit prefix Zensus fallback.

#### R10.6 `[P1-HIGH]` Flywheel confirmation drops acoustic posterior 92% -> 47.3% and silently orphans non-uppercase rule_codes *(Empirical-Bayes Flywheel Bug)*
- **Location:** `site-visit-copilot/app/pipeline/d3_engine.py:606-645, 921-944 (with orchestrator.py:1804-1826)`
- **Evidence:** 1) d3_engine.py:931 does `resolved_code = _RULE_CODE_ALIASES.get(rule_code.upper(), rule_code)` without .strip() or uppercasing non-aliased codes. Verified live: confirming 'vde4100-apz-rfz' writes under lowercase with fallback prior 0.25 -> 0.3182, while analyze_pre_visit still reads uppercase 'VDE4100-APZ-RFZ' at 0.75 (live_verified=0). 2) _build_acoustic_card (lines 606-640) emits d3:TALAERM-WA-40DB with hardcoded physics posterior=0.92, but confirming it updates ClickHouse from compute_rule_prior=0.42 -> 0.4727, causing orchestrator.py:1820 to drop card.posterior from 92% to 47.3% upon confirmation.
- **Impact:** Lowercase/whitespace rule codes silently orphan flywheel votes into dead buckets with wrong 0.25 priors. Confirming an acoustic violation visibly drops its reported probability from 92% to 47.3% mid-session and then resets to 92% on reload—an embarrassing live-demo contradiction.
- **Recommendation:** Normalize rule_code with `cleaned = rule_code.strip().upper()` before alias lookup, validate against known rule codes, and decouple deterministic TA Laerm physics cards from Empirical-Bayes posterior overwriting (or compute their prior/posterior consistently).

#### R10.7 `[P2-MEDIUM]` Pseudo-counts and PV counts masquerade as empirical sample_n in Wilson CI, and VDE4100-APZ-RFZ sort pin blocks flywheel re-ranking *(Statistical Rigor / Ranking Bias)*
- **Location:** `site-visit-copilot/app/pipeline/d3_engine.py:474-500, 623-625, 679-681, 811-818`
- **Evidence:** 1) d3_engine.py:478, 499-500 sets `sample_n = max(1, round(alpha_prior) + live_verified)`, reporting sample_n=10 and Wilson ci_lower_95=0.4422 when live_verified_count == 0; _build_acoustic_card hardcodes sample_n=20 (line 625) and _build_vnb_card passes PLZ pv_count as sample_n for p=0.95 (line 680). 2) Lines 811-818 hardcode primary sort key `1 if str(r['rule_code']) == 'VDE4100-APZ-RFZ' else 0`, permanently pinning VDE4100-APZ-RFZ above VDE4100-WOOD-BAKELITE, VDE4100-SCREW-FUSE, and VDE4100-TNC.
- **Impact:** Presents Beta pseudo-counts and MaStR PV counts as empirical binomial sample sizes in 95% confidence bounds (easy target for a technical judge). Furthermore, flywheel confirmations on VDE4100-WOOD-BAKELITE or VDE4100-SCREW-FUSE can never overtake VDE4100-APZ-RFZ on the UI card.
- **Recommendation:** Compute Beta credible interval lower bounds from (alpha_prior*p0 + k, alpha_prior*(1-p0) + n - k) while reporting true live_verified_count separately from effective_n, and remove the hardcoded VDE4100-APZ-RFZ sort override so flywheel updates actually re-rank VDE hazards.

#### R10.8 `[P2-MEDIUM]` Question compiler silently mislinks colliding q_ids, drops 'other' past 255 keys, and leaks malformed choice dicts *(Dynamic Question Compiler Edge Cases)*
- **Location:** `site-visit-copilot/app/pipeline/d3_engine.py:194-199, 267-305, 755-782`
- **Evidence:** 1) d3_engine.py:757-760, 777-780 drops colliding q_ids (`if q.q_id not in seen_q_ids`) but still appends the colliding q_id to rule_to_q_ids[rule_code]. 2) Line 304 slices `sorted_keys[:255]` after adding 'other', verified live with 260 'a_NNN' options -> len=255, 'other' in res == False (unlike ui_views.py:234-239). 3) Lines 292-302 return a 1-option dict `{'other': ...}` when input only contains 'other', and lines 267-272 turn metadata dicts like `{'choices': None, 'criterion': 'foo'}` into literal choice IDs.
- **Impact:** Rules with colliding >64-char sanitized q_ids lose their check and cross-link to another rule's question; >255-option choice criteria silently violate the guaranteed 'other' catch-all invariant; malformed choice JSON produces garbage option keys on the Gemini wire payload.
- **Recommendation:** Disambiguate colliding q_ids with a deterministic suffix within 64 chars; preserve 'other' during 255-option truncation matching ui_views.py:234-239; enforce >= 2 options when 'other' is the sole parsed key; and skip None/non-choice metadata keys in _parse_decision_criteria.

#### R10.9 `[P2-MEDIUM]` 2027 Neubau and pre-1850 buildings fail intake validation; unknown hp_archetype_id silently inflates noise by +10-15 dB *(Input Validation & Silent Fallback)*
- **Location:** `site-visit-copilot/app/pipeline/d3_engine.py:370-382, 534-544 (with app/contracts/ui_views.py:45 & app/contracts/common.py:112)`
- **Evidence:** 1) ui_views.py:45 constrains D1Intake.construction_year to `ge=1850, le=2026`, contradicting common.py:112 (`1..2100`); verified live: construction_year=2027 raises ValidationError. 2) d3_engine.py:536-543 matches hp_archetype_id with exact case-sensitive string equality and silently falls back to DEFAULT_UNMITIGATED_LWA_NIGHT_DB=59.0 dB(A) (+10 to +15 dB above all seeded archetypes 44-49 dB(A)). 3) _resolve_era_bucket (line 382) defaults to ERA_1969_1978 whereas clickhouse_store.py:200,701,977 defaults to '1958_1968' and EraBucket(str(resolved)) at line 381 is unguarded against invalid strings.
- **Impact:** 2027/2028 Neubau projects and pre-1850 historic German buildings crash intake with HTTP 422; a typo or case mismatch in hp_archetype_id silently adds +10-15 dB and triggers false TA Laerm alarms without informing the user.
- **Recommendation:** Widen D1Intake.construction_year bounds (e.g., ge=1500, le=2035) to align with Neubau/Altbau reality and year_to_era_bucket; match hp_archetype_id case-insensitively with explicit fallback warning/validation; and unify the default fallback era bucket with guarded EraBucket parsing.

---

### R11 — Roast 11: D2 Ingest & Transcript/Vision Intake (`4/10`)

**Summary Roast:** `d2_ingest.py` is 2,127 lines of batch-mode regex theater masquerading as a live multimodal ingestion engine. It passes offline tests on the 3 static Reonic transcripts largely by hardcoding verbatim quotes from them (`"ten, eleven is plenty"`, `"plug-in thing on his balcony"`, `"three. flat collectors"`, `"on paper, yes"`), while falling apart under real live-visit conditions: its shared `D2Ingestor` instance leaks photo quality and idempotency state across visits (P0), photo retakes can never clear a failed quality gate or closed-door lock while unmeasured photos auto-pass all 4 checkboxes (P0), streaming `transcript-1.json` in 5-segment live chunks loses or corrupts 11/25 facts (44%), consultant voice notes and chat drop all 7 customer/building/intent categories, self-correction breaks on every field except heating, `_augment_with_llm` silently truncates all 3 Reonic transcripts at 24k chars, and real `transcript-3.json` still silently erases an instantaneous water heater due to a false positive + `is_short_question` bug.

**Verified Strengths:**
- Clear architectural ownership boundary between pre-extracted STT/vision payloads and the Canonical Fact Layer, backed by typed Pydantic contracts (`app/contracts/d2_ingest.py`).
- Comprehensive Reonic Radio/Checkbox value normalization (`normalize_value_for_key`, `distance_meters_to_bucket`, `kwp_to_bucket`) plus useful domain derivations (`ferraris` -> `pv_grid.meter_change_needed = Yes`, `hp.neighbour_distance_m` -> bucket fan-out).
- Practical spoken-transcript parsers for German electricity meter serials (`1ESY...`, `1EMH...`, `1ITR...`), English spoken dates (`_extract_dob`), and spoken centimeter/meter dimensions (`_parse_spoken_cm`, `_parse_spoken_meters`).
- Every emitted `FactCandidate` carries structured provenance metadata (`quote`, `time_seconds`, `speaker`, `speaker_role`, `segment_index`, `photo_id`, `supersedes_fact_id`, `quality_flags`) rather than bare values.

#### R11.1 `[P0-BLOCKER]` Shared D2Ingestor leaks photo quality, supersession chains, and idempotency keys across visits *(State Isolation & Idempotency)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:714-720, 770-779, 966-1064 (and callers orchestrator.py:434, live_copilot_bridge.py:119)`
- **Evidence:** d2_ingest.py:714-720 stores `_seen_idempotency_keys`, `_captured_photos`, `_photo_observations`, `_photo_quality_seq`, and `_last_quality_fact_ids` directly on the instance with no `visit_id` scoping. `VisitPipeline` (`orchestrator.py:434`) and `LiveCopilotBridge` (`live_copilot_bridge.py:119`) share ONE `D2Ingestor` across all visits. In `_update_photo_quality_facts()` (`d2_ingest.py:975-1063`), `all_obs = list(self._photo_observations.values())` aggregates across every visit ever ingested. Verified empirically: ingesting 1 dark photo (`good_brightness=0.25, retake_recommended=True`) in Visit A and then 1 clean photo (`0.95`) in Visit B sets Visit B's `photo_quality.good_brightness=False`, `photo_quality.multiple_angles=True`, and emits `supersedes_fact_id='vis:p_bad:photo_quality.good_brightness:v1'` (a foreign Visit A fact_id). Furthermore, `D2Ingestor.to_dict()`/`from_dict()` (`d2_ingest.py:726-751`) are never called anywhere, so restarts reset `_photo_quality_seq` to 0 and collide `fact_id`s.
- **Impact:** Live 5-minute demo killer: running the "Old House" demo visit before the "Clean New Build" visit permanently poisons the clean visit's photo quality checkboxes, falsely checks `multiple_angles` on a 1-photo visit, causes spurious conflicts on Visit A if updated later, and silently drops Visit B envelopes that reuse client-local `idempotency_key`s.
- **Recommendation:** Scope all ingestor state per `visit_id` (or instantiate one `D2Ingestor` per `VisitState` and persist `to_dict()`/`from_dict()` inside `state.json`), and namespace idempotency keys as `(env.visit_id, env.idempotency_key)`.

#### R11.2 `[P0-BLOCKER]` Photo retakes never clear door-closed or quality failures, while empty quality_scores auto-pass all 4 checkboxes *(Vision & Photo Quality Gate)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:871-886, 966-1043`
- **Evidence:** In `_update_photo_quality_facts()` (`d2_ingest.py:975-1025`), `all_obs = list(self._photo_observations.values())` computes `min(bright_scores) >= 0.60`, `min(no_refl_scores) >= 0.65`, `any_retake = any(o.retake_recommended for o in all_obs)`, and `multiple_angles_ok = len(all_obs) >= 2`. In `ingest_vision_observation()` (`d2_ingest.py:872-886`), `electrical.meter_cabinet_door_closed` is emitted only when `if obs.door_closed_detected:` (no `else` to clear it on an open-door retake). Verified: uploading a dark/closed-door photo `p1` then a clean open-door retake `p2` for the same slot leaves `electrical.meter_cabinet_door_closed=True` and `photo_quality.good_brightness=False` permanently, while flipping `multiple_angles=True`. Conversely, if 2 photos arrive with default `quality_scores={}` and `retake_recommended=False`, lines 1012-1024 auto-check all 4 `photo_quality.*` booleans as `True` with 0.85-0.90 confidence despite zero quality measurements.
- **Impact:** The core field-copilot retake loop is broken: once a consultant takes one blurry/dark/door-closed photo, retaking it can never clear the quality failure or door-closed lock, yet unmeasured photos silently auto-pass Reonic's photo quality checklist (violating zero-hallucination).
- **Recommendation:** Track observations per ImagePart slot and evaluate quality over the latest accepted/non-superseded photo per slot (or explicitly supersede retaken `photo_id`s); emit `electrical.meter_cabinet_door_closed=False` when an open meter cabinet slot passes without `door_closed_detected`; never default missing `quality_scores` to `True`, and do not equate `len(all_obs) >= 2` with multi-angle coverage.

#### R11.3 `[P1-HIGH]` Stateless per-chunk speaker role inference & context wipes break live streaming transcripts (44% fact degradation) *(Transcript Streaming & Speaker Role Inference)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:502-541, 1080, 1114-1162, 1990, 2053`
- **Evidence:** `ingest_transcript_segments()` calls `infer_speaker_roles(segments)` statelessly per call (`d2_ingest.py:1080`), and `_extract_deterministic_segments()` keeps `prev_text`/`context_low`, `last_fact_by_key_speaker`, `hw_mentions_by_speaker`, and `meter_numbers_seen` as local variables (`d2_ingest.py:1114-1162`). In `infer_speaker_roles()` (`d2_ingest.py:522-540`), a 1-speaker chunk without a cue falls through to `roles[spk] = "homeowner"` (mislabeling consultant chunks), a 2-speaker cueless chunk labels whichever speaker spoke more lines as `"consultant"`, `transcript-3.json` seg 16 has the homeowner saying `"energy consultant"` (matching `_CONSULTANT_CUES` +3), line 536 hardcodes `counts[spk] <= 4 and len(counts) >= 4` for `transcript-2.json`'s Speaker 4, and line 509 keys `roles` by `seg.speaker.strip()` while lines 1156/1990/2053 look up unstripped `seg.speaker`. Verified empirically: streaming `transcript-1.json` in 5-segment chunks drops 8 of 25 facts (`building.property_type`, `hp.neighbour_distance_*`, `pv.desired_size_kwp`, `pv.smart_energy_management`, `pv.competing_offer_received`, `pv_grid.existing_pv_system`, `pv_grid.merged_meter_numbers`) and corrupts 3 more (`grid.meter_number`, `pv.target_timeline`, `hp.hot_water_supply`) — a 44% failure rate.
- **Impact:** Real-time chunked STT ingestion during a live site visit loses nearly half of all extracted facts, flips consultant/homeowner roles mid-visit, and silently drops facts if any STT speaker label has trailing whitespace.
- **Recommendation:** Persist per-visit rolling speaker cue scores, last 3 transcript segments, `last_fact_by_key_speaker`, `hw_mentions_by_speaker`, and `meter_numbers_seen` inside visit-scoped ingestor state; normalize `seg.speaker.strip()` consistently on both write and lookup; replace the `len(counts) >= 4` hack with explicit speaker/utterance role modeling.

#### R11.4 `[P1-HIGH]` Self-correction only handles heating, commits retracted values on other fields, and retracts valid facts on polite "sorry" *(Self-Correction Handling)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:151-153, 1168-1214, 1281, 1469, 1729-1748`
- **Evidence:** `_SELF_CORRECTION_RE` (`d2_ingest.py:151-153`) matches `(?P<prefix>.+?)[,.;:\s]+(?:sorry|i mean|wait no|actually no|correction)[,.;:\s]+(?P<suffix>.+)`, but section 0 (`d2_ingest.py:1168-1198`) ONLY extracts `_extract_heating_from_clause()` from `prefix`/`suffix`. Sections 1-23 (`d2_ingest.py:1215-1948`) still run on the full unsplit `text`/`low`. Verified empirically: (1) `"I want 15 kWp, sorry, I mean 8 kWp."` extracts the RETRACTED `"10-15 kWp"` (`conf=0.82, resolved`) because `re.search` grabs the first match; (2) `"Module 2, sorry, I mean Module 1."` hits both `mentions_m1` and `mentions_m2` (`d2_ingest.py:1729-1731`) and drops the fact entirely; (3) `"My oil boiler is from 2005, sorry about the mess down here."` puts the real heating statement in `retracted_clause` and emits `heating.type='oil'`, `heating.year=2005` as retracted (`conf=0.312, hedged=True, status=uncertain`). Also, line 1170 omits the `role in ("homeowner", "consultant")` guard present on line 1199.
- **Impact:** Self-correction is a single-purpose patch for `transcript-3.json` seg 24; on every other checklist field it silently commits retracted values or drops corrected answers, and any polite "sorry" after a heating statement falsely retracts valid data.
- **Recommendation:** Apply self-correction clause splitting as a general pre-pass (or LLM-backed span extractor) across all field extractors, only retracting a prefix key when the suffix actually emits a replacement value for that same key, and enforce role filtering on the correction branch.

#### R11.5 `[P1-HIGH]` Consultant voice notes and chat messages silently drop all 7 customer/building/intent fact categories *(Voice Note & Chat Ingestion)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:1216, 1261, 1294, 1321, 1379, 1406-1428, 1731, 2084-2127`
- **Evidence:** `ingest_voice_note()` (`d2_ingest.py:2084-2092`) wraps `vn.transcript_text` with hardcoded `speaker_role="consultant"`, and `ingest_chat()` (`d2_ingest.py:2102-2127`) hardcodes `use_llm=False` while assigning `role="consultant"` for consultant messages. Meanwhile, 7 core extractors hard-gate on `role == "homeowner"`: `pv.target_timeline` (1216), `pv.desired_size_kwp` (1261), `pv.smart_energy_management` (1294), `pv.competing_offer_received` (1321), `building.ownership_status` (1379), `building.property_type` (1406-1428), and `grid.enwg_14a_module` (1731). Verified empirically: ingesting `VoiceNotePayload(transcript_text="Single-family house, owner and primary residence. Customer wants 12 kWp as soon as possible with smart energy management, Module 1, and no competing offer.")` returns `[]` (0 facts extracted).
- **Impact:** A field consultant dictating a voice note or typing a chat recap during a live demo cannot populate any customer-intent, property-type, ownership, or §14a module fields at all under deterministic/mock mode or chat ingestion.
- **Recommendation:** Allow consultant-authored `voice_note` and `chat` summaries (`source_type in ("voice_note", "chat")`) to populate customer/building/intent facts (with lower source priority than direct homeowner statements), and make `use_llm` configurable in `ingest_chat()` instead of hardcoding `False`.

#### R11.6 `[P1-HIGH]` Real Reonic transcripts trigger a silent hot-water erasure (seg 70 false positive + seg 143 question-filter drop) and inverted competing-offer logic *(Real-Data Extraction Accuracy & Noise Filtering)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:1166, 1334-1345, 1589-1613`
- **Evidence:** Running `D2Ingestor` on the real Reonic transcripts exposes concrete data corruption: (1) On `transcript-3.json` seg 70, Speaker 1 (consultant) discusses moving the *new* HP tank through the 71 cm cellar door (`"The storage tank is the critical part, the rest comes in pieces."`), which false-positives `hp.hot_water_supply="Hot water storage tank"` (`d2_ingest.py:1596-1601`); simultaneously, seg 143 (`"Ah, a small instantaneous heater. Okay. Those are the roof windows?"`, 71 chars) is skipped by `is_short_question = text.endswith("?") and len(text) < 110` (`d2_ingest.py:1166`). Because consultant rank (3) > homeowner rank (2) and subset check sees no conflict (`facts.py:184`), the consultant's false positive overwrites Speaker 2's actual `['Hot water storage tank', 'Instantaneous water heater']` (seg 142) and erases the instantaneous heater while boosting confidence to 0.89. (2) On `transcript-1.json` seg 290, `"I'm getting more offers. Sorry."` matches `|getting more offers` in line 1335 and emits `pv.competing_offer_received="No"` even though the speaker is actively soliciting competing offers.
- **Impact:** Produces silently wrong checklist answers with high confidence (`0.89`) on Reonic's own reference transcripts, and `is_short_question` discards any short confirmation sentence that ends with a follow-up question.
- **Recommendation:** Split multi-sentence turns on sentence boundaries so a trailing question only skips the interrogative sentence rather than the whole turn; tighten `mentions_tank` to exclude delivery/dimension discussions; remove `getting more offers` from the `"No"` regex for `pv.competing_offer_received`.

#### R11.7 `[P1-HIGH]` Deterministic extractors are heavily overfit to verbatim phrases from the 3 Reonic transcripts and break on natural paraphrases or German speech *(Regex Overfitting & Domain Coverage)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:59-134, 158-178, 1201-1204, 1271, 1296, 1407, 1470, 1526, 1603, 1618, 1673, 1706, 1752, 1786, 1844`
- **Evidence:** Over 600 lines of `_extract_deterministic_segments()` hardcode verbatim phrases and tiny enumerations tailored specifically to `transcript-1/2/3.json`: `"ten, eleven is plenty"` (1271), `"talks to each other"` (1296), `"on paper, yes"` / `"just us"` (1407), `"dormers" not in low` (1526), `"hot water comes from this tank"` (1603), `"three. flat collectors"` (1618), `"hers" in prev_text` (1706), `"no. forget it|keep it simple"` (1752), `"plug-in thing on his balcony"` (1786), `"the meter i have, cellar hallway"` (1844), `"other house"` / `"friend of mine"` small-talk exclusions (1201-1204), `"coffee's ready"` / `"financing isn't an issue"` speaker cues (175-176), only 6 spoken roof pitch angles (1470: 25/28/30/35/40/45 — missing 22, 32, 38, 50), and only 12 spoken neighbour distances (1673 — missing 1, 2, 11, 13, 16-19, 25, 30). Moreover, nearly all regexes and speaker cues are English-only despite targeting German field visits (Augsburg/VNB/§14a EnWG), and `CANONICAL_KEY_ALIASES` (`d2_ingest.py:59-134`) duplicates and drifts from `app/contracts/canonical_keys.py:222-258`.
- **Impact:** In code review, judges immediately spot benchmark overfitting to the 3 provided transcripts; in a live demo, any natural English paraphrase (e.g., `"twelve kWp"`, `"thirty-two degrees"`, `"eleven metres"`) or German field speech silently returns zero deterministic facts.
- **Recommendation:** Use generic spoken-number parsers (`_parse_spoken_int`/`_parse_spoken_meters`) instead of hardcoded word lists, import canonical key aliases from `app/contracts/canonical_keys.py` as the single source of truth, add German lexical equivalents for key domain terms, and treat deterministic patterns as a narrow high-precision fallback rather than hardcoding transcript-specific idioms.

#### R11.8 `[P1-HIGH]` _augment_with_llm() silently truncates all 3 Reonic transcripts at 24k chars and has a bypassable substring quote gate *(LLM Augmentation & Grounding Gate)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:1988-2071`
- **Evidence:** In `_augment_with_llm()` (`d2_ingest.py:1988-2071`): (1) Line 1993 truncates `transcript_block = "\n".join(numbered_lines)[:24000]` with no chunking or warning. Measured on the 3 actual Reonic transcripts: `transcript-1.json` is 27,638 chars (3,638 chars dropped), `transcript-2.json` is 29,385 chars (5,385 chars dropped), and `transcript-3.json` is 25,633 chars (1,633 chars dropped) — chopping off the closing segments containing DOB, §14a module, final timeline, and roof-pitch invoice corrections. (2) Lines 2034-2043 verify quotes via `quote_clean.lower() in cand_seg.text.lower()` with no minimum length or word-boundary check, scanning from segment 0 on mismatch — a 1-word/1-char quote like `"yes"` or `"a"` passes the "strict zero-hallucination gate" and binds to the first unrelated segment containing that substring (wrong speaker & timestamp). (3) Line 2047-2051 never validates `canonical_key` against an allowlist (allowing arbitrary hallucinated keys into `CanonicalFactStore`), and skips any key already in `existing_keys` so the LLM can never add a second speaker's evidence or correct a regex false positive.
- **Impact:** Live Gemini extraction silently misses end-of-visit grid registration facts on every full Reonic transcript, and its quote gate can be bypassed by trivial substrings while attributing facts to the wrong speaker/timestamp.
- **Recommendation:** Chunk long transcripts with overlap instead of slicing `[:24000]`; require a minimum quote token/char length (e.g., >=12 chars or >=2 non-stopword tokens) and restrict fallback matching to nearby segments; validate LLM `canonical_key` against `ALL_CANONICAL_KEYS` (plus explicit allowed extras); allow LLM candidates to coexist with deterministic candidates rather than dropping on `existing_keys`.
- **GitHub Context / Partial Overlap (#44):** Issue #44 already tracks the weak/cross-segment substring quote gate in d2_ingest.py:2030-2070; only the silent 24,000-char transcript truncation dropping 3.6k-5.4k chars of every Reonic transcript (line 1993) is net-new.

#### R11.9 `[P2-MEDIUM]` Merged hot-water and meter facts drop earlier quote/timestamp provenance, repeated meter numbers hallucinate merges, and vision hot-water pairs drop one value *(Evidence Provenance & Deduplication)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:872-939, 1811-1832, 1949-1974`
- **Evidence:** (1) Multi-mention `hp.hot_water_supply` (`d2_ingest.py:1949-1974`) collapses all mentions by a speaker into one `FactCandidate` using ONLY `mentions[-1]` for `quote`, `time_seconds`, `segment_index`, and `hedged` (on `transcript-1.json`, `'Hot water storage tank'` from seg 114 `@564.45s` is attributed to seg 116 `@571.96s` which never mentions a tank). Same provenance drop occurs for `pv_grid.merged_meter_numbers` (`d2_ingest.py:1824-1832`), which keeps only the second meter's quote/timestamp. (2) `meter_numbers_seen` (`d2_ingest.py:1813-1832`) does not deduplicate repeated readings: confirming `"1ESY1161204937"` twice emits `pv_grid.merged_meter_numbers = "1ESY1161204937, 1ESY1161204937"`. (3) In `ingest_vision_observation()` (`d2_ingest.py:921-926`), `if canonical_key in emitted_keys: continue` silently drops the second hot-water type if a vision payload reports both `hot_water.tank_present=True` and `hot_water.instantaneous_heater=True` (and step 3 collides `fact_id` with step 1 if both `door_closed_detected=True` and `extracted_facts["meter_cabinet.door_closed"]=True`).
- **Impact:** UI provenance badges point reviewers to quotes that do not contain the cited fact, repeating a meter serial number aloud hallucinates a two-meter merge requirement, and dual hot-water vision observations lose half their value.
- **Recommendation:** Deduplicate `meter_numbers_seen` by normalized serial before triggering `pv_grid.merged_meter_numbers`; preserve distinct per-mention provenance (or concatenate timestamped quotes for merged facts) and preserve `hedged` properly; aggregate multi-select `hp.hot_water_supply` values across `obs.extracted_facts` before emitting a single candidate.

#### R11.10 `[P2-MEDIUM]` Mismatched event_kind/payload envelopes are silently accepted & dropped, and vision quality score keys/confidences are inconsistent *(Envelope Validation & Quality Score Consistency)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:777-804, 861-869, 982-1007, 1058`
- **Evidence:** (1) In `ingest_envelopes()` (`d2_ingest.py:777-804`), `D2EventEnvelope` uses a non-discriminated union (`contracts/d2_ingest.py:116-129`), and the `if/elif` dispatch has no `else` branch. Verified empirically: passing `event_kind="vision_observation"` with `payload=ChatMessagePayload(...)` adds the `idempotency_key` to `_seen_idempotency_keys`, returns `accepted=['ev-mismatch']`, and drops the payload with zero error or log. Also, `_seen_idempotency_keys.add()` runs before ingestion executes, permanently poisoning the key if ingestion raises. (2) Quality score keys diverge between `ingest_vision_observation()` (`d2_ingest.py:861-869` checks `blur`/`sharpness` but ignores `reflection_free`/`exposure`/`shadows`) and `_update_photo_quality_facts()` (`d2_ingest.py:982-1007` checks `reflection_free`/`exposure`/`shadows` but completely ignores `blur`/`sharpness`). (3) Line 1058 sets `confidence=max(0.70, min(0.98, q_conf))` using the raw quality score directly as confidence even when the boolean is `False` (a pitch-black `0.05` photo gets lower confidence than a borderline `0.59` photo).
- **Impact:** Malformed cross-team envelopes from Sami's live bridge fail silently while reporting `accepted`; blurry photos (`blur=0.95`) pass all photo quality checkboxes while flagging facts as blurry; quality failure confidences are mathematically inverted.
- **Recommendation:** Reject or log/raise on `event_kind`/payload mismatches and mark `idempotency_key` seen only after successful ingestion; unify quality score normalization in one helper that includes `blur`/`sharpness` in the quality gate; compute confidence for `False` quality booleans as `1.0 - score` (distance from threshold) rather than clamping the low score up to `0.70`.

---

### R12 — Roast 12: Canonical Fact Layer & Fusion (`4.5/10`)

**Summary Roast:** `facts.py` looks clean and disciplined on the surface, with neat Pydantic contracts and an impressive-sounding "Source Priority Rules & human-pin lock" docstring — until you trace real multi-turn, multi-photo site-visit data through it. Under the hood, `_collapse_same_source_updates` blindly lets a later hedged/low-confidence remark erase an earlier verified measurement (and collapses husband+wife homeowners into one bucket), lexicographic `source_priority_rank` lets a blurry/door-closed or even `None`-valued photo beat a 0.95 consultant fact and boost its own confidence, multi-select Checkbox fusion (`hp.hot_water_supply`) silently deletes options when a single-item photo beats a 2-item transcript, `physical_hidden` is literally identical dead code to `physical_visible` (and contradicts `adjudicator.py`), unlocked/cleared human edits keep leaking out of `CanonicalFactRecord.provenance`, B2<->B3 photo-slot pins get undone by unpinned canonical image keys, and there isn't a single direct unit test for `CanonicalFactStore` in the entire test suite.

**Verified Strengths:**
- Clean Pydantic v2 models (FactCandidate, CanonicalFactRecord) with full Gemini bbox provenance, timestamp/speaker attribution, and lossless JSON persistence (to_dict/from_dict).
- Explicit human-pin lock semantics (locked_by_user, human_pinned_value, post_edit_conflict, NOT_APPLICABLE_SENTINEL) that separate pre-edit conflicts from post-edit conflicts on normal new evidence.
- Hard grounding lookup (`has_fact_id` / `_candidates_by_id`) and explicit `supersedes_fact_id` support for inline self-corrections.
- Safety-first hazard handling: `hazard.*` keys and `asbestos_suspect` flags are forced to `status="uncertain"` so AI can never silently auto-resolve statutory hazards.

#### R12.1 `[P0-BLOCKER]` _collapse_same_source_updates lets later low-confidence/hedged facts overwrite verified facts, erases spousal conflicts, and drops untimestamped/multi-session updates *(Overwrite & Self-Update Bug)*
- **Location:** `site-visit-copilot/app/pipeline/facts.py:641-693 (CanonicalFactStore._collapse_same_source_updates)`
- **Evidence:** facts.py:652-666 & 671-693: `bucket = (cand.source_type, cand.speaker_role)` (intent_context) and `if curr_t >= prev_t and (curr_t > prev_t or idx > prev_idx): latest_by_bucket[bucket] = (idx, cand)` (lines 664, 689), with `time_seconds=None` coerced to `-1.0` (lines 662-663, 687-688). Never checks `confidence`, `hedged`, `quality_flags`, or `supersedes_fact_id`.
- **Impact:** 1) A later casual/hedged remark from the same speaker (e.g., `confidence=0.50, hedged=True`) silently deletes an earlier verified 0.90 measurement before ranking runs, flipping `status` from `resolved` to `uncertain` with the wrong value. 2) Two different homeowners (e.g., spouses in `transcript-1.json`/`transcript-2.json`) collapse into one `("transcript", "homeowner")` bucket on `intent_context` keys, erasing spousal disagreements instead of flagging a conflict. 3) Untimestamped candidates (`time_seconds=None -> -1.0`) or a second recording restarting at `t=10s` after a 30-min transcript (`prev_t=1800s`) are silently dropped because `curr_t < prev_t`.
- **Recommendation:** Only auto-collapse on explicit `supersedes_fact_id` or same-speaker updates within the same recording/source_id when the newer candidate is not strictly degraded (`hedged`/low-quality overwriting unhedged high-confidence). Bucket `intent_context` by `(source_type, speaker or source_id, speaker_role)` so distinct homeowners can conflict, and fall back to `captured_at`/insertion order when `time_seconds` is missing or across distinct recordings.

#### R12.2 `[P0-BLOCKER]` Lexicographic source_priority_rank lets blurry/door-closed or None/empty high-rank candidates overwrite verified facts (and boosts confidence on empty winners) *(Source Priority & Empty-Value Overwrite)*
- **Location:** `site-visit-copilot/app/pipeline/facts.py:156-157, 194-195, 715, 756-766, 795-823 (reconcile_key, _values_conflict)`
- **Evidence:** facts.py:756-766 sorts by `(source_priority_rank(category, pair[1]), compute_effective_confidence(pair[1]), time_seconds, idx)`. Line 715 `active = [c for c in record.candidates if c.fact_id not in superseded_ids]` never filters `value is None` or `""`. `_values_conflict` returns `False` when `val_a is None or val_b is None` (line 156) or `not norm_a or not norm_b` (line 194). Lines 795-823 then count non-conflicting candidates as `agreeing_sources` and set `record.resolved_value = winner.value`.
- **Impact:** 1) A 0.10-confidence, blurry, occluded, or `door_closed` `vision_observation` (rank 4) unconditionally beats a 0.95 verified `consultant` fact (rank 3) on every physical key, setting `resolved_value` to the garbage prediction. 2) If any rank-4 candidate carries `value=None` or `""`, it beats a valid rank-3 consultant value, `_values_conflict` returns `False`, the valid rank-3 value gives it a `+0.05` corroboration boost, and `record.resolved_value` is silently wiped to `None`/`""` with `status="resolved"`.
- **Recommendation:** Filter out empty/None candidates before ranking (or reject empty `value` on `FactCandidate` except `NOT_APPLICABLE_SENTINEL`). Demote `source_priority_rank` when `quality_flags` contains severe defects (`door_closed`, `unreadable`, `blurry`, `retake_recommended`) or `effective_confidence < 0.50` so a broken photo never overrides a high-confidence consultant measurement.

#### R12.3 `[P1-HIGH]` Multi-value Checkbox fusion silently deletes options on subset wins and triggers false conflicts on complementary observations *(Multi-Value Checkbox Semantics)*
- **Location:** `site-visit-copilot/app/pipeline/facts.py:162-184, 795-815 (_values_conflict, reconcile_key)`
- **Evidence:** facts.py:162-184: for `hp.hot_water_supply` or `list` values, `_values_conflict` returns `set_a != set_b` when both have length 1 (line 182-183) and `not (set_a.issubset(set_b) or set_b.issubset(set_a))` otherwise (line 184). Line 811 sets `record.resolved_value = winner.value` with zero union/merge logic.
- **Impact:** 1) Silent data loss: if Consultant/Homeowner states `["Hot water storage tank", "Instantaneous water heater"]` (rank 3/2) and a cellar photo observes only `"Hot water storage tank"` (rank 4), the photo wins, subset check returns no conflict, confidence gets a `+0.05` boost, and `"Instantaneous water heater"` is silently deleted. 2) False conflict: two photos observing the basement tank and attic instantaneous heater (`len==1` each) raise a false `CONFLICT` instead of unioning multi-select Checkbox parts. 3) If a human pins `["Hot water storage tank"]` (unchecking instantaneous heater) and a photo later claims both, subset check suppresses `post_edit_conflict`.
- **Recommendation:** Model multi-select Checkbox keys (`hp.hot_water_supply`, `grid.photo_quality_check`) explicitly as set-union facts across positive observations (with explicit negation support), rather than picking `winner.value` verbatim, and use exact set equality (`set_a != set_b`) when comparing against `human_pinned_value` for `post_edit_conflict`.

#### R12.4 `[P1-HIGH]` physical_hidden priority is dead code, misclassifies contractual/photo-quality keys, and contradicts adjudicator.py source weights *(Source Priority Rules & Cross-Module Mismatch)*
- **Location:** `site-visit-copilot/app/pipeline/facts.py:43-130, 199-221 (classify_fact_category, source_priority_rank) vs adjudicator.py:97-108, 163-182`
- **Evidence:** facts.py:204-211: `if category in ("physical_visible", "physical_hidden"):` gives identical ranks (photo=4 > consultant=3 > homeowner=2) to both categories. `_PHYSICAL_HIDDEN_PREFIXES` (lines 72-89) includes `"pv_grid."`, `"hp_grid."`, `"building.construction_year"`, `"heating.year"`, `"hp.narrowest_passage_dimensions"`. `"grid.photo_quality_check"` is absent from `_PHYSICAL_VISIBLE_PREFIXES` (line 66 only has `"photo_quality."`) and falls through to `"intent_context"` (line 130), ranking `vision_observation=1`. Meanwhile `adjudicator.py:97-108, 163-182` omits `hp.has_solar_thermal`, `hp.hot_water_supply`, `pv.scaffolding_possible`, and `hp.neighbour_distance` from `_VISUAL_PRIORITY_PREFIXES`, weighting `transcript=0.95 > photo=0.94`.
- **Impact:** `physical_hidden` is dead classification logic: photos outrank consultants/homeowners on hidden facts (`building.construction_year`, `heating.year`, `hp.narrowest_passage_dimensions`) and on customer contractual intent (`hp_grid.apply_for_meter`, `pv_grid.meters_need_merging`), while `vision_observation` gets rank 1 (lowest) on `grid.photo_quality_check`. Worse, `facts.py` and `adjudicator.py` disagree on whether photo or transcript has priority on core PV/HP fields.
- **Recommendation:** Implement distinct priority order for `physical_hidden` (e.g., consultant measurement/nameplate OCR > homeowner/invoice > generic photo guess), move `hp_grid.apply_for_meter` / `pv_grid.meters_need_merging` to `intent_context`, add `grid.photo_quality_check` to `physical_visible`, and make `adjudicator.py` consume `classify_fact_category`/`source_priority_rank` from `facts.py` as single source of truth.

#### R12.5 `[P1-HIGH]` Unlocked and cleared human_edit candidates leak into CanonicalFactRecord.provenance and UI grounding checks *(Evidence Provenance Leakage)*
- **Location:** `site-visit-copilot/app/pipeline/facts.py:359-410, 604-639 (CanonicalFactRecord.active_candidates, provenance, to_view; unlock_fact, clear_fact)`
- **Evidence:** facts.py:609-611 (`unlock_fact`) and 624-625 (`clear_fact`) add excluded IDs to `self._unlocked_pin_ids` on `CanonicalFactStore`. `reconcile_key` filters them at line 714 (`| self._unlocked_pin_ids`), but `CanonicalFactRecord.active_candidates()` (lines 388-391) only checks `{c.supersedes_fact_id ...}`. `CanonicalFactRecord.provenance` (lines 370-386) and `evidence_quality` (lines 359-368) read `active_candidates()`, and `to_view()` (lines 395-397) falls back to `self.candidates[-1].fact_id`. `projector.py:437` directly merges `record.provenance`.
- **Impact:** After a user unlocks or clears a fact, `record.provenance` and `CanonicalFactView` STILL emit the unlocked `Human edit` `ProvenanceBadge` (with `confidence=1.0`) and all cleared candidates' badges/quality flags. In the live UI, cleared/unlocked edits leak into the provenance drawer and falsely satisfy `_has_non_d3_evidence(provenance)` in `projector.py`. Similarly, candidates discarded by `_collapse_same_source_updates` remain in `record.provenance`.
- **Recommendation:** Store excluded/cleared `fact_id`s directly on `CanonicalFactRecord` (e.g., `excluded_fact_ids: set[str]`) or mark superseded/collapsed IDs on the record during `reconcile_key`, and filter them in `active_candidates()`, `provenance`, `evidence_quality`, and `to_view()`.

#### R12.6 `[P1-HIGH]` B2<->B3 deduplication fragments on unnormalized aliases and splits photo_slot.<part_id> pins from canonical image keys, resurrecting deleted photos *(B2<->B3 Deduplication & Alias Fragmentation)*
- **Location:** `site-visit-copilot/app/pipeline/facts.py:187-190, 444-452, 498, 515-522, 728-750 (and orchestrator.py:1718-1727, projector.py:297-348)`
- **Evidence:** facts.py:444-452 (`_ensure_record`) and 466-468 (`get_record`) look up raw `canonical_key` without `.strip().lower()` or `app.contracts.canonical_keys.normalize_canonical_key` (not imported), even though `facts.py:43-109` lists legacy aliases (`building.listed`, `meter_cabinet.`, `hot_water.`). For B2<->B3 duplicate ImageParts (`grid.meter_180_photo`, `grid.power_of_attorney_photo`), `orchestrator.py:1722` pins only `photo_slot.<b2_part_id>` leaving `grid.meter_180_photo` and `photo_slot.<b3_part_id>` unpinned; `facts.py:187-190` makes `_values_conflict` unconditionally return `False` for photo keys, and `projector.py:307-348` re-merges unpinned `grid.meter_180_photo` back onto both B2 and B3 parts.
- **Impact:** 1) Any bridge/caller writing an alias or mixed-case key (e.g. `grid.enwg14a_module`, `meter.number`, `building.listed`) orphans into a separate `CanonicalFactRecord` that never fuses or projects to B2/B3. 2) Manually removing a bad photo from B2 `grid.meter_180_photo` is silently undone on projection because the unpinned canonical image key resurrects the deleted photo across B2 and B3; `post_edit_conflict` can also never fire on photo slots. 3) `photo_quality.*` keys have no `linked_item_ids` or unlock/clear coupling with `grid.photo_quality_check`.
- **Recommendation:** Normalize `canonical_key` via `normalize_canonical_key` inside `CanonicalFactStore` on all reads/writes. Represent B2/B3 duplicate image slots under a single canonical slot key (or mirror pins across canonical + all sibling `photo_slot.<part_id>` keys) and enable set-difference conflict detection when a photo key is `locked_by_user`.

#### R12.7 `[P1-HIGH]` add_candidate idempotent-update path bypasses human-pin lock & post_edit_conflict, silently drops updated human_edit pins, and leaks NOT_APPLICABLE_SENTINEL into conflicts *(Human-Pin Lock & Idempotency Bug)*
- **Location:** `site-visit-copilot/app/pipeline/facts.py:496-541, 700-710 (CanonicalFactStore.add_candidate, reconcile_key)`
- **Evidence:** facts.py:501-508: `if existing is not None: ... self._candidates_by_id[candidate.fact_id] = candidate; return self.reconcile_key(candidate.canonical_key)` returns early before lines 515-539 (`locked_by_user` conflict check and `human_edit` pin update). In `reconcile_key` (lines 700-710), `if record.locked_by_user:` returns using the stale `record.human_pinned_value`. Also lines 515-522 check `_values_conflict(record.human_pinned_value, candidate.value, ...)` even when `record.not_applicable` is True (`human_pinned_value == "__NOT_APPLICABLE__"`), which `projector.py:1509` surfaces verbatim in `ConflictCard.existing_value`.
- **Impact:** 1) Re-ingesting an existing automated `fact_id` with a revised value skips `post_edit_conflict` detection entirely. 2) Re-ingesting a `human_edit` with an existing `fact_id` silently ignores the new pinned value and restores the old `human_pinned_value`. 3) Reusing a `fact_id` under a different `canonical_key` overwrites `_candidates_by_id` without inserting into the new record's `candidates` list. 4) Marking an item Not Applicable (`mark_not_applicable`) and later ingesting any automated evidence triggers a bogus `post_edit_conflict` that leaks `"__NOT_APPLICABLE__"` into the live Copilot conflict feed UI.
- **Recommendation:** Verify `existing.canonical_key == candidate.canonical_key` on re-ingest; route re-ingested candidates through the same `locked_by_user` / `human_edit` pin-update logic instead of bypassing it; and skip `post_edit_conflict` (or render `"Not applicable"` instead of the raw sentinel) when `record.not_applicable` is True.

#### R12.8 `[P2-MEDIUM]` Photo-slot aggregation converts None into literal "None" photo ID, ignores door_closed/blurry flags, and mismatches resolved_fact_id vs confidence *(Photo Slot Aggregation Bug)*
- **Location:** `site-visit-copilot/app/pipeline/facts.py:728-750 (CanonicalFactStore.reconcile_key photo_slot branch)`
- **Evidence:** facts.py:729-750: `vals = cand.value if isinstance(cand.value, list) else [cand.value]; for item in vals: pid = str(item); if pid and pid not in seen_photos: photo_ids.append(pid)` (lines 735-740). Lines 743-748 set `record.resolved_fact_id = active[-1].fact_id`, `record.confidence = max(compute_effective_confidence(c) for c in active)`, `record.source_priority = 4`, and `record.status = "resolved" if photo_ids else "missing"`.
- **Impact:** 1) If a candidate has `value=None`, `str(None) == "None"` is truthy and gets stored as a phantom photo attachment ID with `status="resolved"`. 2) Photo-slot records completely bypass `_UNCERTAIN_QUALITY_FLAGS` (`door_closed`, `blurry`, `retake_recommended`), hazard checks, and confidence thresholds — so a single closed-door or unreadable photo marks `electrical.meter_cabinet_open_photo` as `status="resolved"` with `source_priority=4`. 3) `resolved_fact_id` points to the latest photo even if it is blurry (`0.35`) while `confidence` claims the earlier photo's `0.95`.
- **Recommendation:** Skip `item is None` before stringifying; set `resolved_fact_id` to the highest-effective-confidence photo candidate (matching `record.confidence`); derive `source_priority` from the winning candidate; and set `status="uncertain"` when all captured photos for the slot carry `_UNCERTAIN_QUALITY_FLAGS` or `confidence < 0.60`.

#### R12.9 `[P2-MEDIUM]` Exact-string comparison triggers false conflicts on Freetext notes and differently formatted numbers/dates/meter IDs *(Freetext & Value Normalization False Conflicts)*
- **Location:** `site-visit-copilot/app/pipeline/facts.py:133-151, 192-196 (normalize_comparable_value, _values_conflict)`
- **Evidence:** facts.py:133-151 (`normalize_comparable_value`) & 192-196 (`_values_conflict`): all non-list, non-photo keys use exact string comparison `norm_a != norm_b`. Numeric normalization only runs on `isinstance(value, (int, float))` (line 139, not string `"35.0"`), and `"none"` is mapped to `"no"` (line 149). No special handling exists for Freetext notes (`building.more_info`, `hp.boiler_room_notes`, `hp.outdoor_area_notes`, `pv.other_customer_wishes`, `grid.meter_location`), units (`"35"` vs `"35 degrees"`), meter-number whitespace (`"1ESY 1161 2049 37"` vs `"1ESY1161204937"`), or dates (`"17.03.1966"` vs `"1966-03-17"`).
- **Impact:** During a live demo combining vision OCR and speech transcript, identical measurements formatted slightly differently (e.g., `"35"` vs `"35 degrees"`, spaced vs compact meter number, German vs ISO DOB) or complementary Freetext notes from consultant & homeowner explode into false `status="conflict"` flags, capping confidence to `0.55` and discarding the second note instead of merging.
- **Recommendation:** Add key-aware normalization for meter numbers (strip whitespace/dashes), dates (canonical ISO), angles/dimensions (numeric extraction), and treat open Freetext notes keys (`*.more_info`, `*_notes`, `pv.other_customer_wishes`) as additive/concatenated notes rather than mutually exclusive conflicting scalars.

#### R12.10 `[P2-MEDIUM]` Confidence aggregation double-counts same-photo sources, boosts from weak corroborators, self-penalizes door_closed=True, and has zero unit tests *(Confidence Calibration & Test Coverage Gap)*
- **Location:** `site-visit-copilot/app/pipeline/facts.py:223-237, 794-824 (compute_effective_confidence, reconcile_key) & site-visit-copilot/tests/`
- **Evidence:** facts.py:795-805: `agreeing_sources = {(c.source_type, c.speaker_role) for _, c in ranked if not _values_conflict(...)}` treats `"photo"` and `"vision_observation"` as two distinct sources (despite `_provenance_source_type` collapsing both to `"photo"` at line 262) and applies `+0.05` even if the corroborating candidate has `confidence=0.05`, `hedged=True`, or `quality_flags=["unreadable"]`. Lines 231-232 cap any candidate with `"door_closed"` in `quality_flags` at `0.35`, which penalizes `d2_ingest.py:872-885`'s `electrical.meter_cabinet_door_closed = True` detection itself to `confidence=0.35, status="uncertain"`. Search across `site-visit-copilot/tests/` finds zero unit tests directly testing `CanonicalFactStore` or `facts.py`.
- **Impact:** Same-photo `photo` + `vision_observation` candidates self-corroborate for a phantom `+0.05` boost, garbage corroborators inflate confidence while multiple sharp photos give zero boost, door-closed detection self-penalizes to `0.35`, and the entire core fusion engine has zero direct unit test protection against regressions.
- **Recommendation:** Deduplicate corroboration by `(_provenance_source_type(c.source_type), c.photo_id or c.speaker or c.source_id)` and require `effective_confidence >= 0.60` (and no severe quality flags) to boost. Exempt `electrical.meter_cabinet_door_closed` from the `"door_closed"` confidence penalty, and add a dedicated `tests/test_facts.py` covering priority rules, self-updates, checkboxes, pins/unlocks, and B2<->B3 dedup.

---

### R13 — Roast 13: Deterministic Rules & Conditional DAG (`4/10`)

**Summary Roast:** `rules_dag.py` looks impressive in an architecture slide — 1,428 lines claiming "<2 ms offline German statutory compliance + ConditionalAction DAG" — until you actually read the regexes and contract wiring. It has ZERO dedicated unit tests and three immediate live-demo landmines: (1) mentioning `"R290"` or `"propane"` in a clean outdoor heat-pump note triggers a critical, non-clearable DIN EN 378 violation; (2) taking a clear open-door retake photo NEVER clears `VDE4100-OPENDOOR` or unlocks `safety_locked_item_ids` because the old closed-door observation stays in `vision_observations` forever; and (3) all 5 VDE-AR-N 4100 regexes have zero negation filtering, so saying `"No screw fuses here"` on a brand-new house triggers a critical screw-fuse hazard. On top of that, TA Lärm calls the physics engine and then throws away its margin output in favor of a hardcoded `<10 m`/`<5 m` cutoff while corrupting exact measurements with bucket midpoints (`min([4.8, 3.0]) = 3.0 m`), §14a EnWG detects Module 2 via `"2" in str` (which matches Module 1's own Reonic UUIDs!), multi-slot `ImageItem`s mark every sibling photo slot filled in the ConditionalAction DAG from one upload, and 6 seeded German feasibility rules (hot water tank, scaffolding/access, cellar passage, HAK 35A, Denkmalschutz, Biberschwanz) are completely unimplemented.

**Verified Strengths:**
- Clean <2 ms offline deterministic architecture with zero LLM calls and a clear `safety_locked_item_ids` guardrail concept preventing AI adjudication from clearing statutory hazards.
- The underlying O(N) backward-scoped `evaluate_visibility()` DAG in `checklist_compiler.py:85-127` (called at `rules_dag.py:517`) faithfully implements Reonic's `checklist.types.ts` `show`/`hide` × `filled: true/false` truth table, cascading hidden parents, and hidden-item parts counting as `filled=False` (verified by `test_d3_engine.py:293-485`).
- The underlying DIN ISO 9613-2 / BWP acoustic divergence formula in `d3_engine.py:129-174` (`K_0 = 3/6/9 dB`, `10*log10(4*pi*r^2)`, dual WA 40 dB / WR 35 dB limits) is physically sound — `rules_dag.py` just needs to actually use its output.
- Post-edit conflict detection (`POST-EDIT-*`) preserves human-pinned values rather than silently overwriting them, and emits structured `ProvenanceBadge` citations.

#### R13.1 `[P0-BLOCKER]` R290 rule triggers critical non-clearable hazard on ANY mention of "R290", "propane", or "DIN 378" *(False Positive / Statutory Domain Logic (DIN EN 378 R290))*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:158-168, 1235-1299`
- **Evidence:** `_R290_HAZARD_RE` (lines 158-163) matches bare `\b(?:r290|propan\w*|schutzbereich|...|din\s*378|din378)\b`. Line 1243 triggers on `if "r290" in key_l and is_yes_value(f_val):`. `_R290_NEGATION_RE` (lines 164-168) omits `cellar window`, `kellerfenster`, `floor drain`, `bodenablauf`, `abfluss`, `ignition source`, `zündquelle`, and `r290`, while a single negation (`"No lightwell, but floor drain 30cm away"`) suppresses the entire string (lines 1283-1285). Lines 1235-1255 and 1267-1280 also skip the `hp_in_scope` check (only line 1281 checks it).
- **Impact:** Writing a compliant note like `"R290 heat pump on patio, no cellar window or floor drain"` or emitting `{"hp.r290_compliant": True}` permanently fires a critical, non-AI-clearable `DIN378-R290-SCHUTZBEREICH` hazard, safety-locks outdoor HP items to `NEEDS_HUMAN`, and forces `PostVisitAction.REVISIT` on a completely safe modern R290 installation.
- **Recommendation:** Separate refrigerant identification (`r290`/`propane`) from actual proximity/zone hazards (`lightwell`/`drain`/`cellar window`/`ignition source`), require explicit violation keys (not substring `"r290" in key_l`), apply clause-level negation covering all German/English hazard nouns, and guard the entire method on `hp_in_scope`.

#### R13.2 `[P0-BLOCKER]` Door-closed and retake flags are permanently sticky after a clean retake, and door-closed DAG guard is bypassed *(Live Demo Workflow / Retake State Bug (VDE-AR-N 4100))*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:453, 461-467, 822-825, 873-893, 1407-1428`
- **Evidence:** Lines 822-825: `for obs in vision_observations: if obs.door_closed_detected: door_closed = True` (never checks if a newer photo for the same slot is open-door), then line 875 permanently adds `cabinet_photo_item` to `safety_locked`. Identical sticky bug in `PHOTO-RETAKE` (lines 1407-1428). Moreover, `compute_filled_parts` skips `obs.door_closed_detected` (line 462), but `orchestrator.py:711-723` passes `base_filled_parts` from `projector._collect_filled_parts()` which ALREADY added door-closed photos (`projector.py:293-295, 410-413`), nullifying line 462. Line 881 also sets `severity="warning"`, making `projector.py:1226-1227` (`critical` + `DOOR_CLOSED` -> `REVISIT`) unreachable.
- **Impact:** Kills the flagship live demo flow: when a consultant captures a closed-door cabinet photo, gets prompted to retake, opens the door, and uploads a crisp open-door photo, `VDE4100-OPENDOOR` and `PHOTO-RETAKE` stay permanently open and `cabinet_photo_item` remains forever safety-locked in `NEEDS_HUMAN`.
- **Recommendation:** Evaluate door-closed and retake status against the latest valid observation per `(item_id, part_id)` slot so a clean open-door/sharp retake supersedes the failed capture; filter `door_closed_detected` observations in `projector._collect_photo_attachments()` too, and align `DOOR_CLOSED` severity with `PostVisitAction.REVISIT`.

#### R13.3 `[P0-BLOCKER]` Zero negation filtering across all VDE-AR-N 4100 rules plus False-boolean and None-value false positives *(False Positives / Negation Blindness (VDE-AR-N 4100))*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:128-157, 183-189, 752, 832-835, 866-870, 895-902, 1275`
- **Evidence:** `_collect_matches()` (lines 895-902) runs `_WOOD_BAKELITE_RE`, `_SCREW_FUSE_RE`, `_FERRARIS_RE`, `_APZ_MISSING_RE`, and `_TNC_RE` (lines 128-157) over all candidate `quote`s (lines 866-870) and `f"{f_key}={f_val}"` (line 834) with ZERO negation filtering. Additionally, lines 752, 867, and 1275 check `not is_no_value(val)` on `hazard.*` records, which evaluates to `True` when `val is None` (`is_no_value(None)` returns `False` at line 187).
- **Impact:** On a modern compliant house, transcript quotes like `"No screw fuses here, modern breakers"`, `"TN-S, not TN-C"`, or `"No wooden board"` fire critical, safety-locked VDE-AR-N 4100 hazards. A vision fact `{"meter_cabinet.apz_missing": False}` formats as `"meter_cabinet.apz_missing=False"` and matches `_APZ_MISSING_RE`! Any empty/missing `hazard.*` record also fires hazards.
- **Recommendation:** Add clause-level negation guards to all VDE-AR-N 4100 regexes, stop concatenating `f"{f_key}={f_val}"` for falsy booleans (only inspect truthy hazard keys or string values), and require `val is not None and not is_no_value(val)` on `hazard.*` records.

#### R13.4 `[P1-HIGH]` TA Lärm ignores its own acoustic margin math, corrupts exact distances via min(), and misparses "cm" strings *(Acoustic Physics & Unit Parsing Bug (TA Lärm))*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:306-335, 1126-1218`
- **Evidence:** Lines 1166-1188 compute `ta = compute_ta_laerm_margin(...)` and then completely ignore `ta["compliant"]`, `ta["margin_db"]`, `ta["wr_compliant"]`, `intake.hp_archetype_id`, and `ProjectScope.HEAT_PUMP`: triggering is hardcoded `if distance_m >= 10.0: return` and severity is `"critical" if distance_m < 5.0 else "warning"`. At 5.5 m corner (`K0=9`, `L_WA=59`), immission is `42.2 dB(A)` (-2.2 dB WA violation) yet only emits `warning`; at 10.0-12.5 m corner, WR 35 dB is violated (`37.0-35.1 dB(A)`) yet returns silently; at 9.0 m `free_field` (`31.9 dB(A)`), fully compliant yet emits warning. Worse, lines 1138-1166 take `min(dist_candidates)` across `D1Intake`, `hp.neighbour_distance_m`, AND `hp.neighbour_distance_bucket` (parsed to midpoint `3.0`/`7.5` m) — since `ai_layer_bridge.py:335-338` writes both `4.8` and `"< 5 m"`, `min([4.8, 3.0]) = 3.0 m` (+4.1 dB error!), and relocating a unit on-site from D1 `4.5 m` to `12 m` can never clear the hazard. Also `parse_distance_m` line 332 (`if "cm" in text and "m" not in text.replace("cm", ""):`) breaks on `"450 cm from neighbor"` (because `"from"` contains `"m"`), returning `450.0 m`.
- **Impact:** Produces wrong dB(A) margins, misses WA/WR statutory violations in corner placements (5-12.5 m), false-flags compliant free-field units, corrupts measured distances whenever a bucket coexists, and turns `"450 cm from neighbor"` into 450 meters.
- **Recommendation:** Gate `_eval_ta_laerm_rules` on `ProjectScope.HEAT_PUMP`, trigger/classify severity from actual `ta["wa_margin_db"]`/`ta["wr_margin_db"]` (critical if `wa_margin_db < 0`, warning if `wa_margin_db < 3.0` or `wr_margin_db < 0`), prefer on-site exact numeric `hp.neighbour_distance_m` over bucket midpoint and stale `D1Intake`, and parse `cm`/`mm` using word-boundary regex (`\bcm\b`, `\bmm\b`).

#### R13.5 `[P1-HIGH]` §14a EnWG `"2" in str` false-triggers on Module 1 UUIDs, misparses free slots, and ignores 4.2 kW exemptions *(Statutory Logic & Key Mismatch (§14a EnWG))*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:1016-1125`
- **Evidence:** Lines 1073-1075: `is_modul2 = isinstance(enwg_val, str) and ("2" in enwg_val.lower() or ...)` — BOTH Reonic Module 1 `part_id` UUIDs (`38985898-169d-44b2-8b58-20e571e8765e` and `9e12a18f-4a87-439c-832d-68523f0de05f` in `reonic_h360_offer_en.json:56-57`) contain `"2"`, falsely triggering `ENWG14A-MODUL2-METER`. Lines 1076-1081 only read `meter_cabinet.free_slots` (ignoring `electrical.free_meter_places` emitted by `d2_ingest.py:83`) and reject numeric strings like `"2"` (`isinstance("2", (int, float))` is False and `"2" not in _YES_STRINGS`). Lines 1030-1038 & 1060 flag EVERY `ProjectScope.BATTERY` and `ProjectScope.HEAT_PUMP` regardless of whether grid draw exceeds 4.2 kW (PV-only home batteries without >4.2 kW grid charging and HPs <=4.2 kW incl. Heizstab are exempt under BK6-22-300). Lines 1051-1058 also match old oil-boiler thermal kW (`"18 kW oil boiler ... heat pump"`) as electrical controllable load.
- **Impact:** Module 1 selections stored as part UUIDs falsely trigger Module 2 meter-slot warnings; `"2"` free meter slots falsely triggers missing-slot warnings; exempt PV batteries and small heat pumps are misclassified as mandatory §14a EnWG loads.
- **Recommendation:** Match Module 2 via `match_radio_part_id` or word-boundary regex (`\bmodu[le]+\s*2\b`, not `"2" in str`), read both `meter_cabinet.free_slots` and `electrical.free_meter_places` with numeric string parsing, and respect explicit `<= 4.2 kW` electrical draw / non-grid-charging battery exemptions.

#### R13.6 `[P1-HIGH]` Multi-slot ImageItems corrupt ConditionalAction filled state, rules ignore visibility_by_item, and projector/rules split-brain visibility *(ConditionalAction Visibility DAG & Pipeline Split-Brain)*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:445-495, 510-585`
- **Evidence:** Lines 487-492 (`compute_filled_parts`): for `meta.item_type == "Image"`, if `records[canonical_key]` is non-empty, `for part in meta.parts: filled.add((item_id, part.part_id))` marks ALL `ImagePart` slots on a multi-slot `ImageItem` (e.g., `Roof to cover` + `Roof not to cover`, `Current heating` + `Nameplate`) as filled from one upload. Lines 473-486 also treat `status in {"conflict", "uncertain"}` records as filled. Lines 517-585 compute `visibility_by_item` and NEVER pass or check it in any of the 6 `_eval_*` rule methods. Finally, `adjudicator.py:1067` uses `rules_result.visibility_by_item`, while `projector.py:1323` ignores it and recomputes visibility from its own `_collect_filled_parts()`.
- **Impact:** In any Reonic template with `ConditionalAction` rules, uploading 1 photo to a multi-slot ImageItem falsely satisfies conditions referencing sibling slots; conflicted/hedged answers can hide downstream required items; hidden items still emit statutory/conflict flags and `safety_locked_item_ids`; and `adjudicator` vs `projector` can disagree on item visibility.
- **Recommendation:** Resolve `Image` filled parts strictly per `part_id` (`photo_slot.<part_id>` / `vision_observations` without `door_closed`), exclude `conflict`/`uncertain` facts from driving `action="hide"`, suppress flags/safety-locks targeting items where `visibility_by_item.get(item_id) is False`, and use a single canonical `filled_parts` + `visibility_by_item` across `rules_dag`, `adjudicator`, and `projector`.

#### R13.7 `[P1-HIGH]` Zero deterministic rules implemented for hot water tank, scaffolding/access, cellar passage, HAK 35A, or Denkmalschutz *(Missing German Domain Rules (Hot Water, Scaffolding/Access, HAK, Heritage))*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:537-584`
- **Evidence:** `evaluate()` (lines 537-584) only executes 5 statutory domains (`TRGS519`, `VDE4100`, `ENWG14A`, `TALAERM`, `DIN378`). Grep across `rules_dag.py` confirms ZERO deterministic rules for `HOTWATER-NO-TANK` (`hp.hot_water_supply`), `SCAFFOLD-2M-DROP` (`pv.scaffolding_possible`), `PASSAGE-CELLAR-STAIRS` (`hp.narrowest_passage_dimensions` <80 cm / <195 cm), `HAK-35A-CAPACITY` (`electrical.main_fuse_amps` / `electrical.hak_fuse_amps <= 35`), `HERITAGE-DENKMALSCHUTZ` (`building.is_listed_heritage == "Yes"`), or `ROOF-BIBERSCHWANZ-SLATE` (`pv.roof_tile_type == "Beaver tail"`), even though all 6 are seeded in `scripts/seed_d3_clickhouse.py:540-738` and have canonical keys.
- **Impact:** Concrete site-visit blockers — e.g., `pv.scaffolding_possible = "No"`, `"70 cm wide (basement stairs)"`, `electrical.main_fuse_amps = 35`, `building.is_listed_heritage = "Yes"`, or instantaneous-only hot water without a tank — produce ZERO deterministic flags when offline or on modern builds (`silent_by_default=True`).
- **Recommendation:** Add deterministic evaluators in `rules_dag.py` for hot water tank absence (`HOTWATER-NO-TANK`), scaffolding impossibility (`SCAFFOLD-2M-DROP`), narrow cellar passage (`PASSAGE-CELLAR-STAIRS`), HAK <=35 A capacity (`HAK-35A-CAPACITY`), listed heritage (`HERITAGE-DENKMALSCHUTZ`), and Biberschwanz roof hooks (`ROOF-BIBERSCHWANZ-SLATE`).

#### R13.8 `[P1-HIGH]` Key mismatches drop APZ/wood-board hazards from d2_ingest; "Wellblech" false-triggers TRGS 519 while mixed-sentence asbestos is suppressed *(False Negatives & False Positives (VDE-AR-N 4100 & TRGS 519))*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:118-132, 407, 740-766, 854-870`
- **Evidence:** 1) `d2_ingest.py:84` writes `electrical.has_comm_space` (`False`/`"No"`), but `rules_dag.py:854` only checks `meter_cabinet.apz_status` and `_record_texts()` skips booleans (line 407) -> missing APZ/RfZ silently missed. 2) `d2_ingest.py:82` writes `electrical.board_material` (`"wood"`/`"pertinax"`), which fails `_WOOD_BAKELITE_RE` (lines 128-131, requires `"board"`/`"panel"`/`"backing"` or `"bakelit"`). 3) `_ASBESTOS_POSITIVE_RE` (lines 123-126) includes `corrugated` and `wellblech` — German `Wellblech` is corrugated sheet metal (non-asbestos!), falsely triggering TRGS 519 stop-work. 4) `_ASBESTOS_NEGATION_RE` (lines 118-122) suppresses the whole text on `"No asbestos on main house, but Eternit on garage"` (false negative), while missing `"tested negative for asbestos"` / `"kein Verdacht auf Asbest"` (false positive).
- **Impact:** Real VDE-AR-N 4100 hazards (missing APZ/RfZ via `d2_ingest`, `"wood"`/`"pertinax"` boards) and garage asbestos hazards are silently missed, while corrugated sheet-metal roofs (`Wellblech` / `"corrugated steel"`) trigger critical TRGS 519 stop-work orders.
- **Recommendation:** Read `electrical.has_comm_space` (`is_no_value`) and `electrical.board_material` (`wood`/`pertinax`/`bakelite`) explicitly; remove `wellblech` and standalone `corrugated` (require `corrugated (fibre|fiber|cement|asbestos|eternit)` / `well(eternit|asbest|faserzement)`); and apply sentence/clause-level negation matching.
- **GitHub Context / Partial Overlap (#51):** Issue #51 already tracks the asbestos negation regex ('Eternit, kein Asbest') at rules_dag.py:119-122; the APZ/wood-board key mismatches dropping d2_ingest hazards and 'Wellblech' false-triggering TRGS 519 are net-new.

#### R13.9 `[P2-MEDIUM]` Omitted d3_fact_id duplicates statutory flags in ChecklistYView, and out-of-scope N/A signatures are ignored by projector *(Contract Mismatch with Projector (Duplicate Flags & Out-of-Scope N/A Signatures))*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:663-678, 785-797, 910-1014, 1195-1218, 1301-1319`
- **Evidence:** Every `FlagView` constructed in `rules_dag.py` (lines 786, 877, 911, 934, 955, 976, 999, 1088, 1109, 1196, 1302) omits `d3_fact_id` (leaving it `None`). Because `projector.py:1145-1170` deduplicates D3 cards via `seen_d3_facts` (`flag.d3_fact_id`), every statutory hazard that also has a D3 card (`TRGS519-CORRUGATED`, `VDE4100-APZ-RFZ`, `TALAERM-WA-40DB`) is emitted TWICE in `ChecklistYView.flags` (`flag_{visit_id}_...` + `flag:d3:...`). Separately, Rule NA-5 (`rules_dag.py:663-678`) puts out-of-scope signatures (`sig.hp_*`, `sig.pv_building`, `sig.pv_roof`) in `na_item_ids`, but `projector.py:547-564` never checks `na_from_rules` on `SignatureItem`.
- **Impact:** Statutory hazards appear duplicated in the UI flags drawer (and resolving one leaves the duplicate open); single-scope visits (PV-only or HP-only) keep out-of-scope signature items stuck in `NEEDS_HUMAN` + `SIGNATURE_REQUIRED`, blocking `AUTO_APPROVE`.
- **Recommendation:** Populate `d3_fact_id=f"d3:{rule_code}"` on deterministic statutory flags matching D3 rules (and deduplicate by `rule_code` as fallback in `projector.py`), and honor `na_from_rules` on `SignatureItem` in `projector.py:555-558`.

#### R13.10 `[P2-MEDIUM]` Zero dedicated unit tests for 1,428-LOC statutory engine, plus unconstrained substring part matching and 1994 era bug *(Test Coverage & Fragile Part Matching / Edge Cases)*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:242-304, 696-702`
- **Evidence:** Zero test files in `site-visit-copilot/tests/` directly import or unit-test `rules_dag.py` (1,428 LOC of statutory compliance logic). In `match_radio_part_id` (lines 262-268), unconstrained substring matching lets `"1"` uniquely match `"In 6-12 months"` on `pv.target_timeline`. In `match_checkbox_part_ids` (lines 285-302), there is no minimum token length, it breaks on the first substring hit, and `is_no_value(raw)` prevents matching a part labeled `"None"`. In `_eval_trgs519_asbestos` (lines 696-702), `(intake.construction_year < 1993) or intake.era_bucket in _PRE_1993_ERAS` labels an explicit `1994` build as `"Pre-1993"` because `ERA_1984_1994` is in `_PRE_1993_ERAS`.
- **Impact:** Short/ambiguous strings silently select wrong Reonic Radio/Checkbox UUIDs, 1993-1994 buildings get mislabeled as pre-1993, and regressions in any German statutory rule go completely undetected in CI.
- **Recommendation:** Add a dedicated `tests/test_rules_dag.py` covering every statutory rule (positive, negated, clean baseline, retake recovery, edge units, scope filtering, and ConditionalAction DAG), add minimum length / word-boundary guards to substring matchers, and check `era_bucket` only when `construction_year is None`.

---

### R14 — Roast 14: Gemini Decision-1 Adjudicator (`4.5/10`)

**Summary Roast:** `Decision1Adjudicator` has solid deterministic safety guardrails at the bottom (`_enforce_hard_invariants`), but the actual `gemini-decision-1` orchestration on top is a live-demo minefield. In production (`orchestrator.py`), Pass 1 never receives photo bytes so 100% of Pass 1 answers are discarded (and if photos were ever passed, `VDE4100-OPENDOOR` has inverted polarity that flags OPEN cabinets as `DOOR_CLOSED`); Pass 2 conflict adjudication (`mc_`) is permanently clobbered back to `NEEDS_HUMAN` by `rules_dag` and `projector`, crashes with `ValueError` on any newline/tab in a conflicting value, and cites rejected candidates as evidence; Pass 2 `m_` verification self-inflates a single uncertain probability across N duplicate candidates in noisy-OR; there is zero `try/except` around Gemini calls held inside `VisitPipeline._lock`; every recompute fires two serial API calls with a cache-busting random `visit_id` followed by N+1 synchronous ClickHouse Cloud inserts that never even populate `mv_decision_calibration`. All of this slipped through because `MOCK_GEMINI=1` explicitly disables every Decision-1 branch and `adjudicator.py` has zero unit tests.

**Verified Strengths:**
- Zero-output-token `gemini-decision-1` design (`noul`/`choice`/`score`, <=64-char ASCII sanitized keys) structurally prevents the model from hallucinating arbitrary `fact_id` strings or inventing checklist fields.
- `_enforce_hard_invariants` (`1564-1656`) enforces clean zero-exception code gates for `HIDDEN`, `NOT_APPLICABLE`, never auto-signing `Signature` items, blocking AI clearance of `safety_locked_item_ids`, and verifying every `FILLED` item's `evidence_fact_ids` exist in `CanonicalFactStore` and are not `d3_prior`.
- Risk-tiered fill thresholds (`TAU_FILL_GRID_COMPLIANCE = 0.90` for `HIGH_THRESHOLD_KEYS` vs `TAU_FILL_STANDARD = 0.82`) and `source_weight("d3_prior") == 0.0` enforce sound domain separation between regional priors and observed site evidence.
- Post-edit conflict handling (`1179-1200`) preserves human-pinned values with `POST_EDIT_EVIDENCE_CONFLICT` rather than silently overwriting user edits.

#### R14.2 `[P0-BLOCKER]` Zero API error fallback crashes live requests under global lock, and unsanitized `mc_` choice keys raise `ValueError` even in mock mode *(error-handling / crash-on-input)*
- **Location:** `app/pipeline/adjudicator.py:534-556, 668-718, 797-841; app/clients/gemini.py:252-276`
- **Evidence:** `adjudicator.py:669, 708` (`decide(...)`) and `798, 828` (`decide_async(...)`) have zero `try/except`. Meanwhile `_prepare_pass2_questions` (`541-556`) builds `mc_` choice keys via `opt_label = val_str[:48]` and `_normalize_choice_criteria` (which only calls `.strip()`), never sanitizing internal `\n`, `\r`, `\t`, `\u00a0`, or `Cc`/`Cf` chars — which `gemini.py:_validate_choice_option_key` (`267-275`) rejects with `ValueError` BEFORE mock mode. `orchestrator.py` also invokes `adjudicate()` synchronously inside `with self._lock:` (`1141, 1288, 1739, 1790`).
- **Impact:** Any transient Gemini API error (429/503/timeout/quota) OR any conflicting freetext note containing a newline/tab/NBSP crashes `/photos`, `/sync`, `/patch`, and `/review` with HTTP 500 (even under `MOCK_GEMINI=1`) and stalls all concurrent requests on the global `VisitPipeline._lock` for up to `60s * 4 retries * 2 passes`.
- **Recommendation:** Wrap `decide()`/`decide_async()` in `try/except`, record `status="fallback"` trace, and degrade cleanly to deterministic rules+fusion; sanitize `mc_` option keys with `_sanitize_choice_option_id` (collapse whitespace, strip control chars); run Gemini calls outside `VisitPipeline._lock`.
- **GitHub Context / Partial Overlap (#51):** Issue #51 already tracks control/format characters in mc_ option labels aborting adjudication (adjudicator.py:517-531); the missing try/except fallback around decide()/decide_async() crashing live requests under lock is net-new.

#### R14.3 `[P0-BLOCKER]` Pass 2 conflict adjudication (`mc_`) can never resolve conflicts to `FILLED`, cites rejected candidates, and mishandles `"Other"` / space truncation *(broken-feature / contract-mismatch)*
- **Location:** `app/pipeline/adjudicator.py:244-256, 541-556, 908-915, 1227-1236, 1311; app/pipeline/rules_dag.py:1374-1399; app/pipeline/projector.py:593-594`
- **Evidence:** 1) `rules_dag.py:1374-1399` emits `FlagView(reason=ReviewReason.CONFLICT)` for every `rec.status == "conflict"`, which `adjudicator.py:920-926` copies into `rule_reasons` (`1227`). When Pass 2 `mc_override` wins (`>= 0.92`, `1232-1235`), `ReviewReason.CONFLICT` is never removed from `reasons`, so line `1311` (`if fused_conf >= tau and not reasons:`) is `False` -> still returns `NEEDS_HUMAN`. 2) `projector.py:593-594` also unconditionally appends `ReviewReason.CONFLICT` whenever `record.status == "conflict"`, forcing `NEEDS_HUMAN` (`645-646, 740-741, 836-844`). 3) In `adjudicator.py`, `val_str[:48]` trailing space causes key mismatch between `option_to_value[opt_label]` (`544`) and stripped `_normalize_choice_criteria` (`244`) -> `914` misses; capitalized `"Other"` becomes the abstention catch-all (`248-256, 552`) yet `label != "other"` (`914`) is case-sensitive and treats abstention as a resolved winner; `mc_override` also skips `q_e`/`w_s` and keeps `all_fact_ids` (`1174-1176`), citing the rejected conflicting candidate as evidence!
- **Impact:** Pass 2's flagship multi-source conflict adjudication (`mc_<idx>`) can never actually resolve a conflict to `FILLED` in the live pipeline, silently drops resolutions on 48-char space boundaries, misinterprets `"Other"` abstentions, and attaches contradictory evidence IDs.
- **Recommendation:** Strip/sanitize `opt_label` before indexing `option_to_value`, use a sentinel abstention key (e.g. `__abstain__`) instead of overloading `"other"`, filter `all_fact_ids` to winning candidates, apply `q_e`/`w_s`, clear `ReviewReason.CONFLICT` when `decision.winning_rule == "decision1_conflict_resolved"`, and honor that in `projector.py`.

#### R14.4 `[P1-HIGH]` Inverted `VDE4100-OPENDOOR` polarity flags OPEN meter cabinets as `DOOR_CLOSED` and ignores closed doors *(domain-safety-bug / polarity-inversion)*
- **Location:** `app/pipeline/adjudicator.py:938-958; scripts/seed_d3_clickhouse.py:227-249`
- **Evidence:** In `scripts/seed_d3_clickhouse.py:227-248`, `VDE4100-OPENDOOR` (`decision_q_id: "vde4100_cabinet_door_open"`) asks `"Check whether the meter cabinet door is open enough to clearly inspect..."` with `criterion: "Meter cabinet interior clearly visible with door open"` (`positive_label: "yes"`), meaning `noul >= 0.85` = door OPEN. Yet `adjudicator.py:938-945` checks `if q_spec.q_type == "noul" and float(ans.get("noul", 0.0)) >= 0.85:` and emits `ReviewReason.DOOR_CLOSED` when `q_spec.rule_code == "VDE4100-OPENDOOR"`.
- **Impact:** Once multimodal photo bytes are passed to Pass 1, every valid open-door meter cabinet photo (`noul >= 0.85`) is falsely flagged `DOOR_CLOSED`, while an actually closed door (`noul <= 0.15`) is silently missed!
- **Recommendation:** For `VDE4100-OPENDOOR` (`vde4100_cabinet_door_open`), invert the trigger to `noul <= 0.15` (or align the question polarity so `noul=1.0` means door closed / hazard present across all `always_on_safety` rules).

#### R14.5 `[P1-HIGH]` Noisy-OR self-inflates a single `m_` Decision-1 probability across N candidates, overriding abstention; falsy `or` boosts `0.0` confidence to `0.5`/`0.9` *(math-bug / calibration-abstention)*
- **Location:** `app/pipeline/adjudicator.py:206-218, 610-612, 1254, 1262-1271, 1376, 1498`
- **Evidence:** At `adjudicator.py:1263-1271`, a single Pass 2 `m_` probability (`p_override = m_prob_by_key.get(canonical_key)`) is applied to EVERY candidate in `for cand in supporting:` and fed into noisy-OR `fuse_evidence_confidence` (`1 - prod(1 - p_dec1 * q_e * w_s)`). With default `FACT_SOURCE=ai_layer` (D2 + AI layer both add candidates for the same quote), a low/abstaining `noul = 0.65` over 2 candidates (`q_e=1.0, w_s=0.95`) inflates to `1 - (1 - 0.6175)^2 = 0.8537 >= 0.82` -> auto-`FILLED`; with 3 candidates even `noul = 0.50` auto-fills at `0.855`! Separately, `611` (`if conf <= 0.0 or conf >= 0.92: continue`) skips Decision-1 verification for high-confidence hallucinations, and `float(getattr(cand, "confidence", 0.5) or 0.5)` (`1254, 1266`) / `or 0.9` (`1376, 1498`) turn explicit `0.0` confidence into `0.5` or `0.9`.
- **Impact:** Correlated duplicate candidates defeat Decision-1 abstention and auto-fill uncertain fields above `tau_fill`, while `0.0` confidence candidates get silently boosted to `0.5`/`0.9`.
- **Recommendation:** Apply joint visit-level `p_override` once (or cap `fused_conf <= p_override` when `m_` abstains) instead of multiplying it N times inside noisy-OR; replace `or 0.5`/`or 0.9` with explicit `is None` checks.
- **GitHub Context / Partial Overlap (#51):** Issue #51 notes that decision-1 override replaces candidate confidence (adjudicator.py:1232-1267); the noisy-OR N-candidate self-inflation of a single m_ probability and falsy 'or' boosting 0.0 confidence to 0.5/0.9 are net-new.

#### R14.6 `[P1-HIGH]` 100% mock vs live divergence (`not pass*_mock` skips all Decision-1 logic) with zero unit tests for `adjudicator.py` *(mock-live-divergence / zero-tests)*
- **Location:** `app/pipeline/adjudicator.py:900-990; tests/`
- **Evidence:** Every Decision-1 decision branch in `_finalize_adjudication` is disabled in mock mode via `not pass2_mock` (`903, 911, 962`) and `not pass1_mock` (`931`). Across the entire `tests/` directory, there are ZERO unit tests for `Decision1Adjudicator`, `fuse_evidence_confidence`, `compute_candidate_quality`, `_prepare_pass1_questions`, `_prepare_pass2_questions`, or `_enforce_hard_invariants` — only `test_pipeline_e2e.py` exercises it indirectly under `MOCK_GEMINI=1`.
- **Impact:** All pytest runs bypass 100% of live Decision-1 logic (`m_` overrides, `mc_` conflict choices, `dr_` supposition flags, Pass 1 safety checks). Live demo runs (`MOCK_GEMINI=0`) execute completely untested code paths and can flip previously `FILLED` fields to `NEEDS_HUMAN` or flood `D3_SUPPOSITION` warnings (`noul >= 0.78`).
- **Recommendation:** Add dedicated unit tests for `Decision1Adjudicator` with mocked non-mock (`mock=False`) responses covering `noul`/`choice`/`score`, partial/empty answers, API exceptions, conflict overrides, polarity, and all 5 hard invariants.

#### R14.7 `[P1-HIGH]` N+1 synchronous ClickHouse Cloud inserts under lock + disconnected ECE & inflated/mock cost-saved telemetry *(latency-bottleneck / misleading-telemetry)*
- **Location:** `app/pipeline/adjudicator.py:22-23, 73-75, 436-484, 805, 835; app/adapters/clickhouse_store.py:2164-2235; README.md:76`
- **Evidence:** `_log_batch_events` (`457-483`) calls `self.ch_store.log_decision_event(...)` inside a per-question `for` loop. In ClickHouse Cloud (`clickhouse_store.py:2164-2202`), each call issues a separate synchronous HTTPS `client.insert(...)` — 20–40 sequential cloud round-trips per request while holding `VisitPipeline._lock` (and blocking the asyncio event loop in `adjudicate_async` lines `805, 835`). Moreover, `_log_batch_events` never passes `is_correct` (`465-482`), so rows only hit `decision_events` and NEVER `decision_outcomes` -> `mv_decision_calibration` (`seed_d3_clickhouse.py:2054`), contradicting `adjudicator.py:22-23, 444` and `README.md:76`. Cost saved hardcodes `\$0.045/call` (`75`) vs `\$0.022-\$0.024` in `seed_d3_clickhouse.py:1737-1802` and logs fake `\$0.045` savings on `mock=True` and `cached=True` calls.
- **Impact:** Adds 1–3+ seconds of synchronous ClickHouse HTTP latency per visit action (dwarfing the 301ms Gemini call), while the "live ECE & Cost Saved" dashboard never reflects adjudicator calls and reports inflated/mock cost savings.
- **Recommendation:** Batch-insert all questions in one `client.insert` call asynchronously/off-lock; skip cost-saved logging for `mock=True`/`cached=True` responses; reconcile baseline cost constant with seed data and document that ECE requires ground-truth outcomes.

#### R14.8 `[P1-HIGH]` Two serial API calls on identical input contradict "single batched call" claim and random `visit_id` busts the SHA-256 response cache *(batching / latency-and-cache-busting)*
- **Location:** `app/pipeline/adjudicator.py:398-404, 655, 666-740, 795-852; app/clients/gemini.py:525-541; README.md:27, 71`
- **Evidence:** `README.md:27, 71` showcases a `"single batched v1beta decisions.create call"` / `"1 Batched Prefill Pass"`, yet `adjudicate()` (`668-718`) and even `adjudicate_async()` (`797-841`) execute TWO separate serial `decide()` calls (Pass 1 then Pass 2) on the exact same `decision_input` (~6.7k tokens each) even though Pass 2 does not depend on Pass 1 outputs (and `dr_` re-asks D3 rules already sent in Pass 1). Worse, `_serialize_decision_context` (`399`) embeds `"visit_id": visit_id` (a random UUID from `orchestrator.py:837`) inside `context_text`, which `gemini.py:530-541` SHA-256 hashes for cache lookup.
- **Impact:** Doubles wall-clock Decision-1 latency and input token cost on every recompute, AND guarantees a 0% Gemini disk-cache hit rate across newly created demo visits (breaking pre-warmed demo replay).
- **Recommendation:** Merge Pass 1 and Pass 2 questions into one single batched `decisions.create` call (up to 1,000 questions supported) with a shared `used_keys` set, deduplicate D3 questions vs `dr_`, and omit random `visit_id` from the hashed `context_text`.

#### R14.9 `[P2-MEDIUM]` Context serialization and grounding helpers include superseded candidates, drop newest candidates (`[:6]`), and anchor `m_` checks on `resolved_value` *(prompt-context / grounding-hygiene)*
- **Location:** `app/pipeline/adjudicator.py:345-370, 1370, 1392, 1490, 1543`
- **Evidence:** `_serialize_decision_context` (`348`) iterates `(getattr(rec, "candidates", None) or [])[:6]` instead of `_active_candidates(rec)`, leaking superseded/overridden candidates into the prompt and dropping the newest active candidates after index 6. `_decide_image_item` (`1370, 1392`), `_decide_photo_quality_checkbox` (`1490`), and `_grounded_human_fact_ids` (`1543`) also read raw `candidates` instead of `_active_candidates(rec)`. Lines `364-365` also inject `rec.status` and `rec.resolved_value` into the prompt used by `m_` verification questions (anchoring bias) while truncating quotes to `[:160]` (`357`).
- **Impact:** Superseded facts pollute `gemini-decision-1` context and can erroneously ground image/checkbox/signature fills, while feeding `resolved_value` back into the verification prompt biases `m_` probabilities upward.
- **Recommendation:** Use `_active_candidates(rec)` consistently in context serialization and all grounding helpers, slice the most recent candidates (`[-6:]`) if capping, and omit tentative `resolved_value`/`status` from context for `m_`/`mc_` verification.

#### R14.10 `[P2-MEDIUM]` Silent `status="ok"` on empty/partial Decision-1 responses and incomplete flag-reason propagation to linked/duplicate items *(partial-response / flag-propagation)*
- **Location:** `app/pipeline/adjudicator.py:459-463, 671-687, 710-729, 939, 956-959, 973-989, 1263-1271`
- **Evidence:** When `decide()` returns empty or partial `answers` (e.g., safety filter block via `prompt_feedback`; see `gemini.py:579`), `adjudicator.py` never inspects `prompt_feedback` or missing keys: it still emits `PipelineStageTrace(..., status="ok")` (`683, 722`), logs missing questions as `("unknown", 0.5)` (`463`), and for missing `m_` answers silently falls back to raw `cand_conf` (`1267`), which can still auto-fill items unverified. Additionally, Pass 1 safety flags (`939, 956`) only propagate to `q_spec.target_item_ids[0]` (skipping duplicate items in `target_item_ids[1:]`), and Pass 2 `dr_` flags (`974-989`) emit a `FlagView` without adding `ReviewReason.D3_SUPPOSITION` to `rule_reasons_by_item[target_item]`.
- **Impact:** Safety-blocked or truncated Gemini responses look healthy (`status="ok"`) while silently skipping verification, and confirmed `dr_` / Pass 1 flags can leave linked or duplicate Reonic items marked `FILLED` despite an active warning/hazard flag.
- **Recommendation:** Check for missing answer keys and `prompt_feedback`, mark stage trace `status="fallback"` / `"error"` on partial responses, propagate safety/supposition reasons to all `target_item_ids`/`linked_item_ids`, and require human review when `m_` verification is missing.

---

### R15 — Roast 15: Checklist Y Projector & Strict Export (`5.5/10`)

**Summary Roast:** `projector.py` nails the headline hackathon invariants — all 7 Reonic signatures are hermetically immune to AI auto-fill, zero `d3:*` keys leak into `ReonicStrictExport`, and the happy-path B2<->B3 mirroring and 18-slot coverage pass offline tests cleanly. Under real field pressure, however, the read-model and export gates have glaring holes: `build_reonic_strict_export` checks provenance instead of `FieldStatus.FILLED` and completely ignores `FieldStatus.HIDDEN`, so unresolved conflicts, sub-threshold guesses, closed-door cabinet photos, and conditionally hidden fields all export as valid Reonic answers. Worse, verified D3 flag notes get stuffed straight into structured fields like "Meter cabinet number" and "Roof pitch", taking a clean photo retake never clears `DOOR_CLOSED`/`RETAKE_RECOMMENDED`, live `gemini-decision-1` re-opens human-confirmed D3 flags, PV-only visits leave 4 Heat Pump signatures stuck in `NEEDS_HUMAN`, and unlocking a Checkbox or Image item leaves stale manual overrides shadowing AI forever.

**Verified Strengths:**
- All 7 SignatureItem instances in checklist.example.en.json are hermetically isolated from AI/D3 auto-filling: `_project_native_item` passes `decision=None, record=None` and requires explicit `manual['signed']` + human provenance before reaching `FieldStatus.FILLED` or `ReonicSignatureAnswer.signed=True`.
- Zero synthetic `d3:*` keys can leak into `ReonicStrictExport.answers`: `build_reonic_strict_export` skips `ItemOrigin.D3_INJECTED` items, validates every key against `compiled.items_by_id`, and returns a `ConfigDict(extra='forbid')` model.
- `_evaluate_full_visibility` faithfully implements Reonic's O(N) backward-scoped Block -> Segment -> Item `ConditionalAction` DAG, including hidden-item parts counting as not filled.
- Happy-path B2 <-> B3 mirroring works across all 8 duplicate pairs in `checklist.example.en.json` (DOB, §14a EnWG, control box, meter number, meter location, Meter 1.8.0 photo, Power of Attorney photo, and 4-part photo quality check), and `build_copilot_feed` covers all 18 `ImagePart` slots with `maxAttachments` capping and <=18-word TTS prompt trimming.

#### R15.1 `[P0-BLOCKER]` Unverified NEEDS_HUMAN (conflict/low-confidence/door-closed) and HIDDEN items leak into ReonicStrictExport as filled answers *(strict_export_leakage)*
- **Location:** `site-visit-copilot/app/pipeline/projector.py:1871-1961`
- **Evidence:** Lines 1882-1951: `grounded = _has_non_d3_evidence(iv.provenance) or iv.locked_by_user` and `is_na = iv.status == FieldStatus.NOT_APPLICABLE`, with NO check for `iv.visible` (`FieldStatus.HIDDEN`) or `iv.status == FieldStatus.FILLED` on Radio, Freetext, Checkbox, or Image items (only Signature at line 1955 checks `iv.status == FieldStatus.FILLED`). Reproduced empirically: unresolved hot-water `CONFLICT` (`status=needs_human`) exports `checked: True`; hedged `LOW_CONFIDENCE` meter number (`0.40 < tau_fill=0.90`, `status=needs_human`) exports `text: 'MAYBE123'`; `door_closed_detected=True` meter cabinet photo (`status=needs_human`) exports `attachmentIds: ['p-closed']`; `ConditionalAction`-hidden item (`visible=False, status=hidden`) exports `text: 'Leaked hidden text'`.
- **Impact:** Directly breaks the core zero-hallucination and strict-export guarantees: unresolved conflicts, sub-threshold guesses, closed-door cabinet photos, and conditionally hidden elements (which `checklist.types.ts:60-61` mandates are not filled out) all leak into `ReonicStrictExport` as accepted Reonic answers.
- **Recommendation:** In `build_reonic_strict_export`, skip or emit empty/null answers whenever `not iv.visible` (`iv.status == FieldStatus.HIDDEN`), and gate Radio/Freetext/Checkbox/Image export values on `iv.status == FieldStatus.FILLED` (and per-part `pv.status == FieldStatus.FILLED` for Checkbox/Image) rather than just `_has_non_d3_evidence`. Also exclude hidden Freetext items from `segment_freetext_ids`/`block_freetext_ids`/`all_freetext_ids`.

#### R15.2 `[P1-HIGH]` Confirmed D3 flag note roll-up silently pollutes structured Reonic Freetext fields ("Meter cabinet number", "Roof pitch") *(strict_export_data_corruption)*
- **Location:** `site-visit-copilot/app/pipeline/projector.py:1840-1870, 1900-1916`
- **Evidence:** Lines 1858-1869 pick `seg_fts[-1]` (last native `FreetextItem` in the linked segment) as the target for rolled-up verified D3 notes / confirmed D3 flag `resolution_note`s. In `checklist.example.en.json`, the ONLY `FreetextItem` in Block 0 Segment 3 (`PV: Meter cabinet`, where `VDE4100-APZ-RFZ` links) is `adf45a2f-3f33-4c4f-a737-c1ea25e40034` ("Meter cabinet number"), and the ONLY `FreetextItem` in Block 0 Segment 2 (`PV: Roof planning`, where `TRGS519-CORRUGATED` links) is `faf31360-166e-49e0-b2e1-0448c2138fc5` ("Roof pitch"). Reproduced empirically: confirming `flag:d3:VDE4100-APZ-RFZ` exports `{'text': '[Verified VDE4100-APZ-RFZ] APZ compartment missing.'}` inside the "Meter cabinet number" field.
- **Impact:** Corrupts structured single-value Reonic fields (`Meter cabinet number`, `Roof pitch`, `If meters are merged: both meter numbers`) with multi-line regulatory audit prose during the exact workflow exercised by `test_7` and the live demo.
- **Recommendation:** Whitelist only general notes/comments Freetext targets (e.g., canonical keys ending in `_notes`, `more_info`, `other_customer_wishes`, or non-single-line optional description/notes fields) when rolling up verified D3 notes, falling back to `building.more_info` / `pv.other_customer_wishes` rather than structured ID/measurement Freetext fields.

#### R15.3 `[P1-HIGH]` Photo retake is a permanent trap: uploading a clean retake photo never clears DOOR_CLOSED or RETAKE_RECOMMENDED *(photo_projection_bug)*
- **Location:** `site-visit-copilot/app/pipeline/projector.py:288-354, 914-974`
- **Evidence:** `_collect_photo_attachments` (lines 288-354) accumulates all `photo_id`s per slot (`['p-bad', 'p-good']`), and `_project_native_item` (lines 930-940) iterates over every `pid in p_attachments`, unconditionally appending `ReviewReason.DOOR_CLOSED` and `ReviewReason.RETAKE_RECOMMENDED` whenever ANY historical photo had those flags. Reproduced empirically: adding a clean open-door retake (`p-good`, `door_closed_detected=False, retake_recommended=False`) after a closed-door shot (`p-bad`) leaves the meter cabinet item permanently in `FieldStatus.NEEDS_HUMAN` with `['door_closed', 'retake_recommended']`.
- **Impact:** Breaks the signature live-demo recovery flow: when the consultant obeys the copilot's prompt ("Cabinet door is closed. Open it and retake a clear photo") and uploads a clean retake, the slot never turns green (`FILLED`) and the copilot keeps nagging to retake forever unless the user manually patches `attachment_ids`.
- **Recommendation:** Treat `DOOR_CLOSED` and `RETAKE_RECOMMENDED` as satisfied once the slot has at least one subsequent clean `VisionObservationPayload` (`door_closed_detected=False` and `retake_recommended=False`), or supersede/exclude failed retake photos from active `p_attachments` (while retaining them in provenance/history). Keep `HAZARD` sticky unless human-resolved.

#### R15.4 `[P1-HIGH]` Live adjudicator D3 flags silently wipe human flag dispositions and duplicate rules_dag flags *(live_demo_state_loss)*
- **Location:** `site-visit-copilot/app/pipeline/projector.py:1135-1217`
- **Evidence:** Before adjudication, `_collect_flags` (line 1171) synthesizes D3 flags with `flag_id = f"flag:d3:{rule_code}"`. When confirmed/dismissed via `PATCH /flags/{id}`, `state.flag_dispositions` keys on `"flag:d3:VDE4100-APZ-RFZ"`. On subsequent live sync (`MOCK_GEMINI=0`), `adjudicator.py:976` emits `flag_id = f"flag_{visit_id}_d3sup_{rule_code.lower()}"` with the same `d3_fact_id`. `_collect_flags` appends adjudicator flags first (line 1153), records `d3_fact_id` in `seen_d3_facts` (line 1146), skips `flag:d3:*` (line 1168), misses `flag_dispositions.get(flag.flag_id)` (line 1204), and lines 1212-1215 copy `flywheel_provenance` from `card` without copying `card.status`. Reproduced empirically: the confirmed flag flips back to `status='open'`. Additionally, `rules_dag.py` never sets `d3_fact_id` on `VDE4100-APZ-RFZ`/`TRGS519-CORRUGATED`, and `_collect_flags` never dedupes by `rule_code`, producing duplicate open flags for the same rule.
- **Impact:** Hidden by `MOCK_GEMINI=1` in all offline tests, this fires specifically in live Gemini mode: a consultant's human confirmation/dismissal of a D3 flag gets wiped out and re-opened on the next sync batch, or duplicated alongside a `rules_dag` flag for the same rule code.
- **Recommendation:** Key and look up `flag_dispositions` by `(flag_id, d3_fact_id, rule_code)` (or use a single canonical `flag_id` across `projector`, `rules_dag`, and `adjudicator`), mirror terminal `card.status` (`confirmed`/`dismissed`) onto matched D3 flags, and deduplicate D3 supposition flags when a deterministic `rules_dag` flag for the same `rule_code` already exists.

#### R15.5 `[P1-HIGH]` SignatureItem ignores rules_dag na_item_ids, forcing out-of-scope signatures to NEEDS_HUMAN on PV-only / HP-only visits *(signature_scope_bug)*
- **Location:** `site-visit-copilot/app/pipeline/projector.py:547-584`
- **Evidence:** Line 550 in `_project_native_item` for `SignatureItem` sets `not_app = bool(manual and manual.get("not_applicable"))` and completely ignores `na_from_rules` (computed at line 517), unlike Radio/Freetext/Checkbox/Image and unlike `adjudicator.py:1587` (`if item_id in rules_result.na_item_ids: return NOT_APPLICABLE`). Reproduced empirically on a PV-only visit (`project_scope=['pv']`): all 4 Heat Pump signature items (`sig.hp_basic_planning`, `sig.hp_indoor_1`, `sig.hp_indoor_2`, `sig.hp_outdoor_consultant`) are in `rules.na_item_ids` yet project as `FieldStatus.NEEDS_HUMAN` with `ReviewReason.SIGNATURE_REQUIRED`.
- **Impact:** Every single-technology visit (PV-only or Heat-Pump-only, such as `test_9`'s batch PV visits) permanently carries 2-4 bogus `NEEDS_HUMAN` signatures, preventing `post_visit_action` from ever reaching `AUTO_APPROVE` or `HOMEOWNER_MAGIC_LINK` and emitting nonsensical Priority 5 copilot prompts asking for Heat Pump signatures on a PV-only job.
- **Recommendation:** Include `na_from_rules` in `not_app` for `SignatureItem` (`not_app = bool((manual and manual.get("not_applicable")) or na_from_rules)`) while keeping `signed` strictly gated on explicit `manual.get("signed")` so out-of-scope signatures cleanly project as `NOT_APPLICABLE` without ever allowing AI auto-signing.

#### R15.6 `[P1-HIGH]` Human-lock unlock is broken for Checkbox and Image items, leaving stale manual overrides shadowing AI forever *(human_lock_preservation)*
- **Location:** `site-visit-copilot/app/pipeline/projector.py:322-330, 399-404, 778-810, 914-990`
- **Evidence:** `orchestrator.py:1670-1675` implements `action='unlock'` by setting `ov['locked_by_user'] = False` without deleting `checked_parts` or `attachment_ids_by_part`. While Radio (line 613) and Freetext (line 707) check `manual.get("locked_by_user")`, Checkbox (lines 399, 807) and Image (`_collect_photo_attachments` lines 323-330) apply `manual["checked_parts"]` and `manual["attachment_ids_by_part"]` WITHOUT checking `manual.get("locked_by_user")`. Reproduced empirically: an unlocked Checkbox (`locked_by_user=False`) still overrides a 0.95-confidence vision fact to `checked=False`. Also, when a Checkbox IS locked, lines 783-788 still merge `decision.checked_part_ids` and `record.resolved_value` for parts absent from `manual['checked_parts']`; and `manual.get('cleared')` on Checkbox/Image fails to reset `locked_by_user = False` (unlike Radio line 612 / Freetext line 706).
- **Impact:** Human unlock is silently broken for all Checkbox and Image items: once edited and later unlocked, stale manual state permanently shadows incoming vision/transcript facts on every re-projection. Conversely, locked Checkboxes can still pick up unrequested parts from automated evidence.
- **Recommendation:** Gate `manual['checked_parts']` (lines 399, 807) and `manual['attachment_ids_by_part']` (line 323) on `manual.get('locked_by_user')`, skip merging automated `decision`/`record` parts when a Checkbox item is user-locked, and reset `locked_by_user = False` when `manual.get('cleared')` is True across all item types.

#### R15.7 `[P1-HIGH]` Multi-part ImageItem slot routing cross-contaminates roof/heating slots and ignores allowedAttachmentType *(image_slot_routing_and_mirroring)*
- **Location:** `site-visit-copilot/app/pipeline/projector.py:274-355`
- **Evidence:** 1) Lines 299-312 loop over all 18 `compiled.image_slots` and attach `fact_store.get_value(slot.canonical_key)` to EVERY slot with that `canonical_key`. In `checklist.example.en.json`, `pv.roof_surfaces_photos` covers BOTH `"Roof surfaces to cover"` (`842e9534-...`) and `"Roof surfaces not to cover"` (`c917b002-...`), and `hp.current_heating_photos` covers BOTH `"Current heating system"` (`a154952f-...`) and `"Nameplate of the current heating system"` (`02baa8c8-...`). Reproduced empirically: one photo stored under `pv.roof_surfaces_photos` gets copied into both slots. 2) Nowhere does `_collect_photo_attachments` or `_project_native_item` validate `photo.mime_type` against `ImagePart.allowedAttachmentType` (12 slots are `"Image"` only; 6 B2/B3 slots are `"Both"`). 3) Step 6 (lines 332-347) mirrors duplicate slots by `(slot.canonical_key, slot.part_title.strip().lower())` instead of `slot.slot_key`, and runs AFTER Step 5, resurrecting deleted photos if only one sibling part was emptied.
- **Impact:** Any fact written at the `canonical_key` level for multi-part `ImageItem`s corrupts both roof/heating slots simultaneously; PDFs can silently fill `"Image"`-only slots and leak into strict export; and B2<->B3 image mirroring fails on custom templates if duplicated slot titles differ by even one word.
- **Recommendation:** Only fall back to `slot.canonical_key` in Step 3 when that `canonical_key` maps to a single `ImagePart` (never fan out across multi-part `ImageItem`s), enforce `allowedAttachmentType` (`application/pdf` allowed only for `Pdf`/`Both`/`All`), and mirror duplicate slots using `slot.slot_key` while respecting explicit manual removals before mirroring.

#### R15.8 `[P2-MEDIUM]` Incomplete ReviewReason propagation (empty reasons on NEEDS_HUMAN, ignored uncertain status) and CopilotFeed gaps/duplicates *(review_reason_and_copilot_feed)*
- **Location:** `site-visit-copilot/app/pipeline/projector.py:587-596, 840-876, 955-993, 1584-1758`
- **Evidence:** 1) Line 843 sets `p_status = FieldStatus.NEEDS_HUMAN` when `grid.photo_quality_check` has `val_norm == 'no'`, without appending `ReviewReason.RETAKE_RECOMMENDED` — empirically reproduced: both `ItemView.review_reasons` and `PartStateView.review_reasons` are `[]`. The same empty-reasons gap occurs on `safety_locked=True` (lines 645, 740, 873, 955, 992) and ungrounded fallbacks (lines 655, 750). 2) Lines 590-595 ignore `record.status == 'uncertain'` (`facts.py:818`), so when `adjudication_result` is `None`, low-confidence/hedged/blurry facts project straight to `FILLED` with zero `LOW_CONFIDENCE` reason. 3) `build_copilot_feed` never emits `next_actions` for `ReviewReason.LOW_CONFIDENCE` items (line 1725 only checks `status == MISSING`) or `D3InsightTier.RISK_PRIOR` cards (line 1703 only checks `SUPPOSITION_CHECK`/`ACOUSTIC_CHECK`), while double-emitting both conflicts (lines 1603 & 1619) and retakes (lines 1637/1652 & 1668) under distinct `action_id`s.
- **Impact:** UI drawers show yellow `NEEDS_HUMAN` badges with no explanation; low-confidence answers and critical `RISK_PRIOR` warnings (e.g., TRGS 519 asbestos) never prompt the consultant in `copilot_feed.next_actions`; and duplicate conflict/retake cards clog the 15-item TTS action queue.
- **Recommendation:** Guarantee every `NEEDS_HUMAN` status carries at least one explicit `ReviewReason` (`RETAKE_RECOMMENDED` for failed photo quality checks, `HAZARD` for `safety_locked`, `LOW_CONFIDENCE` for `record.status == 'uncertain'` or ungrounded values). In `build_copilot_feed`, emit P4 prompts for `LOW_CONFIDENCE` items and P1/P4 prompts for `RISK_PRIOR` cards, and deduplicate P1 conflict and P2 retake actions by `(target_item_id, target_part_id, kind)`.

#### R15.9 `[P2-MEDIUM]` Flag dispositions never unblock linked items, and _collect_filled_parts diverges from rules_dag *(state_consistency_and_dag_divergence)*
- **Location:** `site-visit-copilot/app/pipeline/projector.py:193-225, 357-415, 507-521, 928-959, 1554-1560`
- **Evidence:** 1) `_project_native_item` (lines 507-521) never checks `visit_state.flag_dispositions`: resolving or dismissing a flag updates `FlagView.status` in `_collect_flags` (line 1206), but leaves the linked `ItemView` permanently `safety_locked=True` and `FieldStatus.NEEDS_HUMAN`. 2) `_collect_filled_parts` (lines 389, 410-413) marks `door_closed_detected` ImageParts as filled (whereas `rules_dag.py:462` skips them) and uses a private `_match_radio_part_id` (lines 193-225) that omits `rules_dag._RADIO_SYNONYMS` (`"sfh"`, `"lt_5m"`, `"biberschwanz"`, `"owner_occupied"`) while using a greedy `part_norm.startswith(("no", "nein"))` check on line 214. 3) On `ImageItem` (lines 928-950), `p_reasons` are computed before checking `p_na`/`not is_visible`, so `build_copilot_feed` line 1554 can still flag `retake_recommended=True` on an N/A or hidden slot.
- **Impact:** Dismissing a false-positive flag never unblocks the item or `post_visit_action`; conditional visibility can diverge between `rules_dag` and `projector`; and slug/German synonym values fail to project onto RadioParts whenever `adjudication_result` is absent.
- **Recommendation:** Clear item-level `safety_locked`/flag-derived `review_reasons` when all corresponding flags for that item have been explicitly resolved/dismissed in `flag_dispositions`; reuse `rules_dag.match_radio_part_id` and `rules_dag.compute_filled_parts` as a single source of truth; and suppress `p_reasons`/`retake_recommended` for `HIDDEN`/`NOT_APPLICABLE` parts.

#### R15.10 `[P2-MEDIUM]` Segment locking (locksSegment) is cosmetic only and summary item counters mix native and D3-injected totals *(domain_semantics_and_counters)*
- **Location:** `site-visit-copilot/app/pipeline/projector.py:1365-1385, 1457-1460`
- **Evidence:** 1) Line 1365-1366 sets `SegmentView.locked = True` when a `locksSegment=True` SignatureItem is `FILLED`, but nothing in `projector.py` (or `orchestrator.py`) prevents subsequent automated syncs from overwriting unlocked items inside that signed segment. 2) Lines 1368-1385 increment `s_needs_human` (and `summary.needs_human_items`) for `d3_injected` items without incrementing `total_fillable_and_sig` (`summary.total_items`), allowing `filled_items + needs_human_items + missing_required_items > total_items`.
- **Impact:** Post-signature automated syncs can silently alter answers inside a segment the consultant already legally signed off (`locksSegment=True` in `checklist.types.ts:148`), and dashboard KPI counters can display nonsensical totals where `needs_human_items + filled_items > total_items`.
- **Recommendation:** Freeze item projection values (or raise `POST_EDIT_EVIDENCE_CONFLICT` without mutating values) for segments locked by a signed `locksSegment=True` signature, and either exclude `d3_injected` items from native `summary.needs_human_items` (tracking them separately) or include them consistently in `total_items`.

---

### R16 — Roast 16: Pipeline Orchestrator (`4.5/10`)

**Summary Roast:** VisitPipeline looks enterprise-grade on the surface—idempotency headers, optimistic locking, write-ahead mirroring, SSE fan-out, and a coalesced DAG->Adjudicator->Projector pipeline—until you trace what actually happens under real multi-visit or live-demo conditions. A single shared `D2Ingestor` singleton quietly bleeds photo quality scores, supersession chains, and idempotency keys across visits; every mutation modifies in-memory state, revisions, and idempotency maps BEFORE calling an unguarded live Gemini adjudicator and BEFORE persisting to disk, turning any transient API hiccup into permanent half-written state and 409/dedupe lockouts; retaking a bad or closed-door photo NEVER clears `DOOR_CLOSED`, `RETAKE_RECOMMENDED`, or failed quality checkboxes (breaking Goal 4's centerpiece demo); a single global `RLock` is held straight through live Gemini and ClickHouse network calls (freezing even `/api/health`); and startup recovery replays live Gemini adjudication synchronously on the ASGI event loop for every saved visit on disk. On top of that, `defer_recompute=True` permanently drops AI photo analysis, Pass 1 multimodal safety corroboration is 100% dead code because `include_photo_bytes` is never passed, iPhone HEIC uploads skip both EXIF stripping and vision AI, and backoffice Checkbox edits drop every option past index 0 while bypassing optimistic concurrency.

**Verified Strengths:**
- Clean domain exception taxonomy (VisitNotFoundError, ItemNotFoundError, RevisionConflictError, UnsupportedMediaTypeError, ValidationDomainError) mapped cleanly to HTTP 400/404/409/413/415/422 in routes.py.
- Solid upload security hygiene for standard web image formats: magic-byte verification (validate_upload_bytes), AppleDouble rejection, path-traversal is_relative_to containment on storage and retrieval, and Pillow EXIF-transpose/stripping for JPEG/PNG/WEBP.
- Hard actor guardrails rejecting actor='ai' on manual patch_item/patch_flag (FORBIDDEN_AI_ACTOR), bounded pipeline_traces (last 50 entries), and deliberate deduplication between ai_layer_bridge FactCandidates and D2Ingestor vision ingestion in store_photo (lines 1210-1223).
- Coalesced rules_dag -> adjudicator -> projector recompute flow with per-stage timing traces and cross-block duplicate mirroring logic (_mirror_manual_override_to_duplicates) for Radio/Freetext/Image items.

#### R16.1 `[P0-BLOCKER]` Shared singleton D2Ingestor corrupts photo quality, creates phantom conflicts, and silently drops events across visits *(Concurrency & Cross-Visit Data Corruption)*
- **Location:** `site-visit-copilot/app/pipeline/orchestrator.py:434, 1223-1224, 1306 (and app/pipeline/d2_ingest.py:714-720, 770-777, 966-1064)`
- **Evidence:** app/pipeline/orchestrator.py:434 initializes a single `self.ingestor: D2Ingestor = D2Ingestor()` shared across all visits, mutated at lines 1223-1224 (`self.ingestor.ingest_vision_observation(...)`; `self.ingestor._photo_observations[photo_id] = ai_vision_obs`) and 1306 (`self.ingestor.ingest_envelopes(...)`). In app/pipeline/d2_ingest.py:714-720, D2Ingestor stores mutable per-visit state (`_seen_idempotency_keys`, `_captured_photos`, `_photo_observations`, `_photo_quality_seq`, `_last_quality_fact_ids`). Lines 975-1024 compute `min()` photo quality scores and `len(all_obs) >= 2` across ALL entries in `_photo_observations`, and line 1048 chains `supersedes_fact_id=self._last_quality_fact_ids.get(q_key)` globally. Line 770 checks global `_seen_idempotency_keys`.
- **Impact:** Multi-visit demo corruption: (1) A blurry/glare photo in Visit A permanently poisons Visit B's 4-part `grid.photo_quality_check` to NEEDS_HUMAN and flips `multiple_angles=True` on Visit B's first photo; (2) interleaved visits break `supersedes_fact_id` chains, creating phantom conflicts on `photo_quality.*`; (3) any client idempotency_key reused across visits (e.g., demo re-run) is silently dropped by `ingest_envelopes` AFTER `orchestrator.py:1280` already paid for Gemini transcript extraction; (4) unbounded RAM leak and lost ingestor state on restart despite `D2Ingestor.to_dict()/from_dict()` existing.
- **Recommendation:** Store a dedicated `D2Ingestor` instance on each `VisitState`, persist/restore it via `D2Ingestor.to_dict()`/`from_dict()` inside `state.json`, and remove the shared `self.ingestor` singleton.

#### R16.2 `[P0-BLOCKER]` Mutate-before-adjudicate-before-persist corrupts in-memory state and breaks retries on any Gemini or I/O error *(Partial Failure & Half-Written State)*
- **Location:** `site-visit-copilot/app/pipeline/orchestrator.py:1141-1255, 1288-1405, 1539-1775, 1790-1908 (and app/clients/gemini.py:754)`
- **Evidence:** In `store_photo` (lines 1141-1255), `state.photos`, `state.photo_idempotency`, `state.fact_store`, and disk media are mutated inside the first `self._lock` block (1162-1191), `self._lock` is released for `_ai_photo_analysis` (1194-1200), then `state.vision_observations` and `state.fact_store` are mutated again BEFORE `_recompute_state` (1227) and `_persist_visit` (1233). Similarly, `sync_events` (1306-1359), `patch_item` (1631-1753), and `patch_flag` (1805-1866) mutate in-memory state (and ClickHouse flywheel) BEFORE calling `_recompute_state` -> `adjudicator.adjudicate()` -> `gemini.decide()` (app/clients/gemini.py:754, which has zero try/except) and BEFORE `_persist_visit(state)`.
- **Impact:** Any transient Gemini 429/503/timeout or I/O error returns HTTP 500 with half-mutated in-memory state and stale `state.json`: (1) `store_photo` retries hit `effective_key in state.photo_idempotency` (line 1148) and return `(existing, True)` permanently skipping AI analysis, recompute, persistence, and SSE (same race occurs if a concurrent retry arrives while `_ai_photo_analysis` runs outside the lock); (2) `patch_item` retries fail with HTTP 409 `RevisionConflictError` because `state.item_revisions[item_id]` was already bumped at line 1730 while `last_checklist_y` still holds the old revision; (3) `sync_events` retries mark all envelopes deduped (line 1326) and skip bumping `visit_revision` (line 1353); (4) `patch_flag` retries double-count ClickHouse Empirical-Bayes updates.
- **Recommendation:** Wrap `adjudicator.adjudicate()` in graceful degraded fallback (or run external calls on a staged snapshot/copy before committing mutations to `state`, `item_revisions`, and idempotency maps), and only record `photo_idempotency`/`seen_sync_keys`/`patch_idempotency` after recompute and `_persist_visit` succeed.

#### R16.3 `[P0-BLOCKER]` Uploading a clear retake photo never clears DOOR_CLOSED, RETAKE_RECOMMENDED, or failed photo_quality checks *(Goal 4 Re-adjudication & Retake Lifecycle)*
- **Location:** `site-visit-copilot/app/pipeline/orchestrator.py:1206-1225, 1329-1330 (with rules_dag.py:822-893, projector.py:930-956, d2_ingest.py:975-1020, facts.py:674-676)`
- **Evidence:** `store_photo` (line 1207: `state.vision_observations.append(ai_vision_obs)`) and `sync_events` (line 1330) only append observations and never supersede prior bad/closed-door shots for the same slot. Consequently: `rules_dag.py:822-825, 873-893` sets `door_closed = True` and `safety_locked.add(cabinet_photo_item)` if ANY historical observation had `door_closed_detected`; `projector.py:930-956` attaches all old+new photos to the part and emits `DOOR_CLOSED`/`RETAKE_RECOMMENDED`; `d2_ingest.py:975-1020` takes `min()` quality across all historical observations; and `facts.py:674-676` never collapses older `vision_observation` candidates (causing a permanent conflict on `electrical.meter_cabinet_door_closed` True vs False).
- **Impact:** Directly breaks CONTEXT.md Goal 4 ("add a photo, and the checklist updates") and the flagship live-demo scenario: after uploading a closed-door meter cabinet or blurry photo, uploading a crystal-clear open-door retake NEVER clears the `VDE4100-OPENDOOR` flag, NEVER clears `DOOR_CLOSED`/`RETAKE_RECOMMENDED` on the ImageItem, NEVER fixes the 4-part `grid.photo_quality_check`, and leaves the item stuck in `NEEDS_HUMAN` permanently.
- **Recommendation:** Track active vs superseded photos per `ImagePart` slot (or add a `supersedes_photo_id` / latest-clear-shot-per-slot resolution rule) so a passing retake for the same slot supersedes prior `retake_recommended` / `door_closed_detected` observations in rules, quality aggregation, facts, and projection.

#### R16.4 `[P1-HIGH]` Global RLock is held across live Gemini/ClickHouse network calls and 15 MB photo reads, freezing the entire API *(Concurrency & Performance Bottleneck)*
- **Location:** `site-visit-copilot/app/pipeline/orchestrator.py:438, 735-760, 847, 1259-1268, 1306-1355, 1805 (and app/api/routes.py:317)`
- **Evidence:** `self._lock = threading.RLock()` (line 438) is a single process-wide lock held across: `_recompute_state` -> `self.adjudicator.adjudicate(...)` (line 737, making live Pass 1 + Pass 2 `gemini.decide()` HTTP calls and ClickHouse writes); `sync_events` -> `self.ingestor.ingest_envelopes(..., use_llm=...)` (line 1306-1311); `create_visit` -> `d3_engine.analyze_pre_visit(...)` (line 847); `patch_flag` -> `confirm_flag_and_update_flywheel(...)` (line 1805); and `get_photo_bytes` reading up to 15 MB from disk (lines 1259-1268). Meanwhile `GET /api/health` (`routes.py:317`) calls `pipeline.list_visits()` which acquires `self._lock` (line 1010). Worse, `sync_events` (lines 1349-1355) runs full `_recompute_state(run_adjudicator=True)` + disk persist + VisitStore mirror even when `accepted_ids` is empty (100% deduped/rejected).
- **Impact:** Despite the comment at line 1193 claiming model calls run outside the lock, ANY photo upload, sync, item patch, or flag patch freezes the ENTIRE backend across ALL visits (including `/api/health`, `/api/visits`, and unrelated visits' reads/SSE) for the duration of two synchronous Gemini API round-trips and ClickHouse writes. A single slow Gemini call or a few backoffice edits during the demo stalls every concurrent request.
- **Recommendation:** Replace the single global `RLock` with per-visit locks (plus a brief map lock for `_visits`), move all Gemini (`decide`, LLM ingest) and ClickHouse HTTP I/O outside locks, read photo bytes outside the lock, and short-circuit `sync_events` recompute/persistence when `accepted_ids` is empty and `state.last_checklist_y is not None`.

#### R16.5 `[P1-HIGH]` Startup recovery replays live Gemini adjudication synchronously on the event loop and drops visits or crashes on API errors *(Startup Reliability & Telemetry Pollution)*
- **Location:** `site-visit-copilot/app/pipeline/orchestrator.py:449, 660-668 (and app/main.py:24-29)`
- **Evidence:** `VisitPipeline.__init__` calls `self._load_persisted_visits()` (line 449), which calls `_load_single_visit` -> `self._recompute_state(state, run_adjudicator=bool(state.vision_observations or state.fact_store.all_records()), bump_revision=False)` (lines 660-664). `app/main.py:24-29` constructs `VisitPipeline()` synchronously inside `async def lifespan`. Exception handler at `orchestrator.py:666` catches only `(OSError, ValueError, KeyError, json.JSONDecodeError, ValidationError)` and returns `None` ("Skipping corrupt visit state file").
- **Impact:** On every server restart with `MOCK_GEMINI=0`, startup blocks the asyncio event loop making live Pass 1 + Pass 2 Gemini API calls and logging duplicate `decision_events` rows to ClickHouse for every historical visit in `data/visits/`. Worse: a transient network `TimeoutError` (subclass of `OSError`) silently discards a valid visit as "corrupt", while a Gemini SDK `APIError` (not caught) crashes ASGI startup completely.
- **Recommendation:** Persist `adjudication_result` (and `rules_result`) in `state.json` and hydrate from disk without calling `adjudicator.adjudicate()` on startup; run deterministic rules/projection only if needed, and offload startup loading via `anyio.to_thread.run_sync`.

#### R16.6 `[P1-HIGH]` defer_recompute=True permanently drops AI photo analysis, and orchestrator never passes photo bytes to Pass 1 adjudicator *(Broken Batch Flow & Dead Multimodal Wiring)*
- **Location:** `site-visit-copilot/app/pipeline/orchestrator.py:737-746, 1028-1043, 1194-1232 (and app/pipeline/adjudicator.py:665-688, 931)`
- **Evidence:** (1) `_ai_photo_analysis` (lines 1038-1043) returns `[], None` whenever `defer_recompute=True`, and neither `sync_events` nor `_recompute_state` ever runs deferred vision analysis on stored photos later. (2) `_recompute_state` (lines 737-746) calls `self.adjudicator.adjudicate(...)` without ever passing `include_photo_bytes`. In `app/pipeline/adjudicator.py:665-688`, Pass 1 still sends all compiled visual safety questions to live `gemini-decision-1` on text-only JSON, and then line 931 gates flag creation on `if not pass1_mock and include_photo_bytes:`.
- **Impact:** (1) Using the exposed `POST /visits/{id}/photos?defer_recompute=true` batch upload flow permanently skips AI vision extraction, slot routing, and quality scoring—photos sit unanalyzed forever even after `POST /sync`; (2) Pass 1 multimodal safety corroboration in `Decision1Adjudicator` is 100% dead code in production while still burning real Gemini Decision-1 latency, tokens, and ClickHouse telemetry on text-only prompts for visual questions.
- **Recommendation:** Track pending unanalyzed `photo_id`s on `VisitState` and run `_ai_photo_analysis` before recomputing on `sync_events` (or run `_ai_photo_analysis` even when `defer_recompute=True`, deferring only `_recompute_state`). Either pass bounded resized photo bytes as `include_photo_bytes` to `adjudicator.adjudicate()` or skip visual Pass 1 questions when no media bytes are supplied.
- **GitHub Context / Partial Overlap (#51):** Issue #51 already tracks the orchestrator not passing include_photo_bytes to Pass 1 adjudicator (orchestrator.py:737); defer_recompute=True permanently dropping AI photo analysis on origin/main (orchestrator.py:1038-1043) is net-new.

#### R16.7 `[P1-HIGH]` patch_item and backoffice shorthand corrupt Checkbox edits, fail to clear CanonicalFactStore, and bypass revision checks *(Goal 4 Manual Editing & Concurrency Contracts)*
- **Location:** `site-visit-copilot/app/pipeline/orchestrator.py:934, 964-979, 1546-1547, 1659-1669, 1702-1717, 1751`
- **Evidence:** Four verified bugs in manual item patching: (1) `build_backoffice_compat_patch` (lines 964-979) reads only `selected_list[0]` for Checkbox items (discarding all other checked options and failing to uncheck deselected parts) and stamps server `actual_rev` onto `expected_item_revision` (line 934), completely disabling 409 conflict checks; (2) `patch_item` `action="clear"` (lines 1659-1669) calls `state.fact_store.unlock_fact(canonical_key)` instead of `clear_fact(canonical_key)` (`facts.py:619`), immediately re-resolving the old AI fact in `fact_store`; (3) `patch_item` Checkbox `set_value` (lines 1702-1717) builds `selected_labels` solely from `ov.get("checked_parts")` without seeding currently checked AI parts, overwriting the canonical fact and dropping untouched checked options; (4) `state.patch_idempotency` (lines 1546-1547, 1751) is keyed only by `effective_key` without `item_id`.
- **Impact:** Backoffice users editing multi-select checkboxes (e.g. `hp.hot_water_supply` or `grid.photo_quality_check`) silently lose selections; clearing an item leaves stale values in `CanonicalFactStore`, `rules_dag`, and `adjudicator` so statutory flags don't update; concurrent edits from backoffice silently clobber each other; reusing an `Idempotency-Key` across two items returns the wrong item's `ItemView`.
- **Recommendation:** Use `fact_store.clear_fact(canonical_key)` on `action="clear"`; seed Checkbox `checked_map` from the current projected checked parts before applying a single-part toggle; support full multi-part updates (or explicit `checked_part_ids`) for backoffice shorthand; pass client `expected_item_revision` from backoffice; and key `patch_idempotency` by `(item_id, effective_key)`.

#### R16.8 `[P1-HIGH]` patch_flag inline override can crash on None canonical_key, leaves compiled_batch stale, and double-counts flywheel updates *(Flag Resolution & Flywheel State Drift)*
- **Location:** `site-visit-copilot/app/pipeline/orchestrator.py:861, 1447, 1804-1847`
- **Evidence:** In `patch_flag` (lines 1804-1847): (1) inline item override (1829-1846) passes `ov_meta.canonical_key` directly to `pin_human_value(...)` without checking for `None`, fails to clear `cleared`/`not_applicable` flags on `ov_entry`, skips `valid_parts`/`Signature` validation, and skips `_mirror_manual_override_to_duplicates`; (2) flywheel updates mutate `state.d3_insights` (1812-1826) but NEVER update `state.compiled_batch.insights` (which was deep-copied at line 861), leaving `adjudicator.py:571-580` and `get_sync_pack` (line 1447) reading stale active insights and pre-flywheel posteriors; (3) no idempotency or prior-status guard prevents calling `d3_engine.confirm_flag_and_update_flywheel(...)` (line 1805) repeatedly on the same flag.
- **Impact:** Inline overrides on unmapped items raise `AttributeError`/`TypeError`; Block 2/3 duplicate items desync; dismissed D3 flags keep being re-evaluated in Pass 2 and served as active/uncalibrated in offline sync packs; clicking Confirm/Dismiss twice inflates ClickHouse `live_verified_count` and corrupts Empirical-Bayes calibration.
- **Recommendation:** Route inline flag item overrides through the same validated/mirrored helper as `patch_item` (guarding `canonical_key is not None`), sync updated `D3InsightCard` status/posteriors back into `state.compiled_batch.insights`, and guard flywheel updates against duplicate transitions for an already-dispositioned flag.

#### R16.9 `[P2-MEDIUM]` iPhone HEIC uploads silently bypass both EXIF GPS stripping and AI vision analysis *(Security / Privacy & Mobile Demo Gotcha)*
- **Location:** `site-visit-copilot/app/pipeline/orchestrator.py:96-109, 218-239, 1038-1043, 1114, 1136`
- **Evidence:** `_ALLOWED_PHOTO_MIMES` (line 96-104) explicitly allows `"image/heic"`, but `_PILLOW_PROCESSABLE_MIMES` (lines 105-109) only maps `image/jpeg`, `image/png`, `image/webp`. Consequently, `_strip_exif_and_transpose` (lines 220-223) returns raw HEIC bytes untouched (`# PDFs and HEIC pass straight through`), and `_ai_photo_analysis` (line 1041: `or mime_type not in _PILLOW_PROCESSABLE_MIMES`) immediately returns `[], None`.
- **Impact:** Every default iPhone `.heic` photo uploaded during a live demo (1) retains raw homeowner EXIF GPS coordinates on disk and in `GET /photos/{photo_id}` despite `store_photo`'s docstring claiming EXIF GPS stripping, and (2) silently skips all AI vision analysis and slot routing while returning HTTP 202, leaving the checklist completely blank.
- **Recommendation:** Either transcode HEIC via `pillow-heif` to EXIF-stripped JPEG before storage and vision analysis, or reject `image/heic` with HTTP 415 and a clear message instead of silently storing unstripped, unanalyzed files.
- **GitHub Context / Partial Overlap (#41, #25):** Issues #41 and #25 already track HEIC bypassing EXIF/GPS stripping (orchestrator.py:220-223); _ai_photo_analysis silently skipping AI vision analysis for image/heic (orchestrator.py:1039) is net-new (#41 assumed HEIC reached Gemini).

#### R16.10 `[P2-MEDIUM]` Split-brain dual persistence, unguarded Windows os.replace, regex lock bypass, and full-snapshot RAM/WAL bloat *(Persistence, Windows Safety & Memory Bloat)*
- **Location:** `site-visit-copilot/app/pipeline/orchestrator.py:95, 544-579, 830, 878-886 (with visit_store.py:39, 287-288, 328 and routes.py:128)`
- **Evidence:** (1) Dual persistence writes `state.json` via fixed `state_file.with_suffix(".json.tmp")` with no `fsync` and no Windows `PermissionError` retry (`orchestrator.py:544-547`), then calls `_mirror_to_visit_store` (549-579) which swallows all exceptions and triggers `VisitStore.save_snapshot` (`visit_store.py:287-288, 328, 460-476`), embedding a FULL `ChecklistYView` JSON snapshot inside every `events.jsonl` line, keeping all snapshots forever in `visit_store._events` RAM, and running `os.fsync` twice per mutation. (2) `_SAFE_VISIT_ID_RE` (`orchestrator.py:95`, `^[A-Za-z0-9._-]{1,128}$`) is wider than `VISIT_STORE_SAFE_ID_RE` (`visit_store.py:39`, `^[a-zA-Z0-9_-]{1,64}$`), silently disabling `_mirror_to_visit_store`, `get_audit_events`, `create_visit` idempotency (which accesses private `visit_store._create_idempotency_index` at line 830), and `_per_visit_lock` (`routes.py:128`). (3) `create_visit` (line 878) silently overwrites existing `visit_id`s in `_visits` and `state.json` while `VisitStore` throws `StaleRevisionError` (silently swallowed).
- **Impact:** High write amplification and O(mutations * checklist_size) RAM growth in `VisitStore._events`; WinError 5/32 crashes on Windows during `os.replace` on `state.json`; silent split-brain between `state.json` and `VisitStore`; and silent loss of per-visit locking/audit/idempotency for visit IDs containing `.` or >64 chars.
- **Recommendation:** Unify on one visit_id regex (`^[a-zA-Z0-9_-]{1,64}$`), add unique temp names + `fsync` + Windows `PermissionError` retry to `_persist_visit`, reject duplicate explicit `visit_id` in `create_visit`, stop embedding full `ChecklistYView` snapshots in every `VisitStore` audit event in RAM, and expose a public idempotency lookup method on `VisitStore`.
- **GitHub Context / Partial Overlap (#51):** Issue #51 already tracks state.json missing fsync/fixed temp name (orchestrator.py:544-547), global Idempotency-Key (:828-832), and mismatched visit_id regexes (:95 vs visit_store.py:39); dual-persistence split-brain, unguarded Windows os.replace, and full-snapshot RAM/WAL bloat in VisitStore are net-new.

---

### R17 — Roast 17: Eval Harness & Golden Fixtures (`3.5/10`)

**Summary Roast:** On paper, the eval harness looks enterprise-grade—frozen Pydantic fixture schemas, 10-bin ECE calibration, ClickHouse leaderboard logging, and a 96.7% accuracy / 100% flag recall / 0 hallucinations table in README.md. Under the hood, it's textbook hackathon eval theater: the README Quickstart command (`python -m app.pipeline.eval --mock`) crashes immediately because `--mock` doesn't even exist, the benchmark evaluates ZERO real photos and ZERO vision models (feeding pre-canned `vision_observations.json` with hand-typed hazards and Reonic slot UUIDs straight into deterministic rules), and both 17-segment transcripts are tailor-made to trigger memorized regexes in `d2_ingest.py` across just 28 cherry-picked assertions padded by `missing` fields and duplicate UUIDs. Worse, the "real 10-bin ECE" scorer uses hardcoded `0.90`/`0.92` probabilities, a bespoke `elif fact.fact_key == "hp.current_heating_is_oil_2005"` hack, and logs those non-model numbers into ClickHouse under `model_name="gemini-decision-1"`. Any sharp judge reading `eval.py` for 90 seconds will dismantle the benchmark claims completely.

**Verified Strengths:**
- Frozen Pydantic v2 fixture contracts in `app/contracts/eval_fixture.py` cleanly validate visit manifests, expected items/flags, and gold calibration specs with round-trip tests in `tests/test_contracts.py`.
- Clean separation between raw hackathon challenge assets (`data_reonic_big_hack/`, `Hackathon Images/`) and git-tracked `fixtures/`, including macOS AppleDouble `._*` and `__MACOSX` filtering in `_discover_jpegs()` (`eval.py:887-899`).
- Strong conceptual evaluation dimensions: Silent-by-Default clean counter-example (`02_modern_clean_baseline`), 5-digit PLZ VNB split (`86150` swa Netze vs `86316` LEW Verteilnetz), `must_not_prefill` guards, and verbatim Reonic UUID zero-leakage export checking.
- `tests/test_reonic_ground_truth.py` cleanly exercises real Reonic transcript regression checks (e.g., `transcript-3.json` seg 24 self-correction and `transcript-1.json` provenance preservation) with graceful `@pytest.mark.skipif(not HAS_REONIC_DROP)` guards.

#### R17.1 `[P0-BLOCKER]` README Quickstart `eval --mock` command crashes immediately; CLI always exits 0 *(Broken CLI / Demo Blocker)*
- **Location:** `site-visit-copilot/README.md:180; site-visit-copilot/app/pipeline/eval.py:1219-1270,1296`
- **Evidence:** site-visit-copilot/README.md:180 documents `uv run python -m app.pipeline.eval --mock`, but `_build_arg_parser()` in app/pipeline/eval.py:1219-1270 defines no `--mock` flag (only `--fixtures-dir`, `--gold-file`, `--write-clickhouse`, `--reonic-drop`, `--images-dir`, `--limit-photos`, `--suite-id`, `--output-json`); mock mode is only toggled via env var `MOCK_GEMINI=1` (`_is_mock_gemini()` at eval.py:125-129). Additionally, `main()` at eval.py:1296 unconditionally returns `0` even on 0% accuracy, missed critical flags, hallucinations, or ECE target failure.
- **Impact:** Any judge running the exact Quickstart eval command from README.md gets an immediate `argparse` error (`unrecognized arguments: --mock`), and CI cannot gate regressions on exit code.
- **Recommendation:** Add an explicit `--mock` flag that forces `MOCK_GEMINI=1` (and update docs/CHRIS_FIXTURE_HANDOFF.md:138,141 to match exact flag names), and return a non-zero exit code when accuracy/recall/hallucination/ECE thresholds fail (with an optional `--no-fail` flag for reporting).

#### R17.2 `[P0-BLOCKER]` Headline benchmark evaluates 0 real photos and 0 vision models—injects pre-canned `vision_observations.json` answers *(Eval Theater / Missing Modality)*
- **Location:** `site-visit-copilot/app/pipeline/eval.py:338-405,944-1004; site-visit-copilot/fixtures/visits/01_old_house_hazards/vision_observations.json:1-63; site-visit-copilot/fixtures/visits/02_modern_clean_baseline/vision_observations.json:1-65`
- **Evidence:** Both fixtures set `"photo_files": []` (fixtures/visits/01_old_house_hazards/visit.json:27, 02_modern_clean_baseline/visit.json:25), and `run_fixture_case()` (eval.py:338-405) never reads `manifest.photo_files` or calls `pipeline.store_photo()`. Instead, eval.py:350-363 injects pre-canned `vision_observations.json` payloads containing hand-typed answers, exact Reonic `detected_slot_part_ids`, `"hazards_detected": ["corrugated_asbestos", "screw_fuses", "missing_apz_rfz"]`, and hardcoded confidences `0.92-0.96`. Meanwhile, the 12 actual synthetic JPEGs in `site-visit-copilot/eval/visits/{demo-lindenweg,new-build-clean}/photos/` are orphaned, and `run_reonic_drop_smoke()` (eval.py:944-1004) over `Hackathon Images/` only logs token counts/latency for <=4 JPEGs with zero ground-truth accuracy or slot-routing assertions.
- **Impact:** The headline 96.7% accuracy and 100% flag recall benchmark exercises ZERO computer vision, ZERO photo-to-slot routing, ZERO OCR, and ZERO photo quality detection—the core multimodal challenge of the Reonic track. A judge inspecting fixtures will immediately see JSON inputs telling the pipeline `"hazards_detected": ["corrugated_asbestos"]` and scoring itself 100% for echoing it back.
- **Recommendation:** Wire real synthetic photos (`eval/visits/*/photos/` or labeled subset of `Hackathon Images/`) through `pipeline.store_photo()` in `run_fixture_case()`, add `expected_min_attachments` assertions on ImagePart slots, and report vision-extraction accuracy separately from pre-extracted JSON fusion tests.

#### R17.3 `[P0-BLOCKER]` Severe overfitting & inflated metrics: 2 toy fixtures, 28 cherry-picked assertions, and memorized regexes *(Overfitting & Metric Inflation)*
- **Location:** `site-visit-copilot/fixtures/visits/01_old_house_hazards/expected_checklist.json:11-84; site-visit-copilot/fixtures/visits/02_modern_clean_baseline/expected_checklist.json:10-96; site-visit-copilot/app/pipeline/d2_ingest.py:1215-1948; site-visit-copilot/app/pipeline/eval.py:458-462,1180-1185`
- **Evidence:** `fixtures/visits/` has only 2 visits (vs. 4 promised in docs/CHRIS_FIXTURE_HANDOFF.md:120 and 5 in docs/DEMO.md:39). Out of 124 non-display items across the two 76-item checklists, only 28 assertions are scored (13 in case 01, 15 in case 02; 0 Image-slot attachment checks): 7/28 (25%) are trivial `missing` or invariant-locked `Signature` checks, and 3/28 double-count B2<->B3 duplicate pairs (`5b22bc4f`/`493519fa`, `02312763`/`8d990f28`). Both 17-segment transcripts use exact trigger phrases matching hardcoded regexes in `app/pipeline/d2_ingest.py:1215-1948` (e.g., `"No, no. Not listed"` -> line 1355, `"that one stays"` -> line 1563, `"no meter change is needed"` -> line 1912), and even transcripts 1-3 have bespoke phrase regexes memorized in `d2_ingest.py` (`"ten, eleven is plenty"` line 1271, `"plug-in thing on his balcony"` line 1786, `"the meter i have, cellar hallway"` line 1844, `"no separate meter for the heat pump"` line 1925). Further, `run_eval_suite()` macro-averages `flag_recall` (eval.py:1183-1185) where case 02 has 0 required flags and defaults `flag_recall = 1.0` (eval.py:461), artificially cushioning missed flags on case 01.
- **Impact:** The 96.7% accuracy figure reflects regex memorization over 2 small synthetic dialogues padded by duplicate UUIDs and empty-field checks rather than generalizable pipeline performance. Judges inspecting `d2_ingest.py` next to the fixtures will flag severe overfitting.
- **Recommendation:** Add at least 3-4 held-out visits with paraphrased/noisy language (including German/code-switched turns) written independently of `d2_ingest.py` regexes, deduplicate canonical keys when computing field accuracy, separate positive-fill accuracy from abstention accuracy, and compute micro-averaged flag recall (`sum(matched) / sum(total_required)`).

#### R17.4 `[P1-HIGH]` 10-bin ECE scores hardcoded constants & fixture confidences, includes a transcript-3 hack, and misattributes them to `gemini-decision-1` in ClickHouse *(Broken Calibration / Misleading Telemetry)*
- **Location:** `site-visit-copilot/app/pipeline/eval.py:562-683,755-774; site-visit-copilot/fixtures/gold_calibration.json:1-295; site-visit-copilot/tests/test_reonic_ground_truth.py:125-137`
- **Evidence:** `_score_gold_fact_against_view()` (eval.py:562-660) does NOT score `gemini-decision-1` probabilities: Case A hardcodes `predicted_prob = 0.90 if has_conflict else 0.85` (line 592); Case C pulls hand-typed `vision_observations.json` confidences (`0.92-0.96`) or hardcodes `0.92`/`0.90` (lines 616-635); Case B hardcodes a single-transcript hack `elif fact.fact_key == "hp.current_heating_is_oil_2005":` (lines 595-609); Case D reads fused regex/fixture confidences (Pass 2 skips any record with `conf >= 0.92` at adjudicator.py:611). Worse, `evaluate_gold_calibration()` (eval.py:755-774) logs these synthetic/hardcoded probabilities into ClickHouse `decision_events` under `model_name=config.MODEL_DECISION` (`gemini-decision-1`) with `question_type="noul"` for ALL 32 facts (because every fact in gold_calibration.json sets `ground_truth_bool` non-null, even 5-way Radio/Freetext choices like `"< 5 m"`, `"Frankfurt pan tile"`, `"oil heating 2005"`). Meanwhile `tests/test_reonic_ground_truth.py:130` only asserts `0.0 <= gold["ece_10bin"] <= 1.0`, never checking `meets_ece_target`.
- **Impact:** The "real 10-bin ECE calibration" dashboard in ClickHouse is contaminated with hardcoded constants (`0.90`/`0.92`) and hand-typed fixture confidences falsely attributed to `gemini-decision-1` and mislabeled as `noul`, undermining both Gemini and ClickHouse judging narratives.
- **Recommendation:** Compute ECE strictly over actual `gemini-decision-1` raw question probabilities returned by `adjudicator.raw_decision_answers`, remove the `hp.current_heating_is_oil_2005` special-case branch, fix `question_type` mapping in `gold_calibration.json`/eval.py, and assert `ece_10bin <= target_max_ece` in CI only for genuine live/cached model outputs.

#### R17.5 `[P1-HIGH]` `MOCK_GEMINI=1` bypasses 100% of Gemini inference while still logging fake mock telemetry; live Pass 1 photo safety corroboration is unwired *(Mock vs Live Parity Gap)*
- **Location:** `site-visit-copilot/app/pipeline/adjudicator.py:674,713,900-962; site-visit-copilot/app/pipeline/d2_ingest.py:1091; site-visit-copilot/app/pipeline/orchestrator.py:737-746,1022-1026`
- **Evidence:** Under `MOCK_GEMINI=1`, `gemini.decide()` returns SHA-256 pseudo-random answers (`gemini.py:631-684`), which `Decision1Adjudicator._finalize_adjudication()` explicitly discards (`if not pass2_mock` at adjudicator.py:903,911,962; `if not pass1_mock` at line 931). Simultaneously, `D2Ingestor` skips `_augment_with_llm()` (`d2_ingest.py:1091`), `VisitPipeline._ai_enabled()` disables `ai_layer_bridge` (`orchestrator.py:1022-1026`), and `run_reonic_drop_smoke()` skips photo scoring (`eval.py:952-957`). Yet `_log_batch_events()` (`adjudicator.py:674,713`) still logs the hash-random mock answers and `\$0.045` baseline savings to ClickHouse. Additionally, `orchestrator.py:737-746` never passes `include_photo_bytes` to `adjudicator.adjudicate()`, leaving Pass 1 multimodal safety corroboration (`adjudicator.py:931`) dead even in live mode.
- **Impact:** Offline eval (`MOCK_GEMINI=1`) exercises 0% of Gemini extraction or adjudication—hiding live-mode regressions (such as `02_modern_clean_baseline` dropping from 15/15 to 14/15 live in README.md:82)—while polluting ClickHouse calibration/cost-saved metrics with random mock rows if `--write-clickhouse` is used.
- **Recommendation:** Do not log mock `decision_events` to ClickHouse cost/calibration tables, pass stored photo bytes into `adjudicator.adjudicate()` when live photos exist, and maintain recorded/replayable live Gemini fixtures so CI actually exercises the LLM extraction and adjudication paths.
- **GitHub Context / Partial Overlap (#51):** Issue #51 tracks the unwired Pass 1 photo safety corroboration (orchestrator.py:737); MOCK_GEMINI=1 bypassing 100% of Gemini inference while still logging fake mock telemetry is net-new.

#### R17.6 `[P1-HIGH]` "0 Hallucinations" metric is a structural tautology with blind spots on real transcripts and `NEEDS_HUMAN` items *(Misleading Hallucination Metric)*
- **Location:** `site-visit-copilot/app/pipeline/eval.py:145-154,436-443,865-869; site-visit-copilot/README.md:85`
- **Evidence:** `eval.py:437-443` and `eval.py:865-869` count a field as hallucinated ONLY when `item.status == FieldStatus.FILLED` and either `not _has_valid_provenance(item)` (checks only `source_type != "d3_prior" and bool(source_id.strip())`, lines 145-154) or `item_id in must_not_prefill_ids`. Because `Decision1Adjudicator._enforce_hard_invariants()` already blocks `FILLED` without a non-D3 `fact_id`, this check is mostly a tautology. On `reonic_transcript_{1,2,3}` (eval.py:865-869), there is NO `must_not_prefill_ids` and only 4 facts/transcript are checked in `gold_calibration.json`—meaning ~50 other fillable items per transcript could be auto-filled with completely wrong values and still yield `hallucinated_fields == 0` (claimed in README.md:85 as *"0 (across golden visits + all 3 real ~30-min Reonic transcripts)"*). Fabricated values on `NEEDS_HUMAN` items are also never counted.
- **Impact:** A judge will quickly challenge the "0 hallucinated fields across 3 real 30-min transcripts" claim once they see semantic correctness is unverified on >90% of checklist fields and provenance checking only verifies a non-empty `source_id` string.
- **Recommendation:** Distinguish `ungrounded_fields` (structural provenance invariant) from `incorrect_fills` / `spurious_fills` (semantic hallucination against full-checklist ground truth), and annotate at least one full real transcript (all 55 fillable fields) as ground truth.

#### R17.7 `[P1-HIGH]` Scoring bugs: `expected_post_visit_action` ignored, unexpected false-positive flags uncounted, empty export passes, ClickHouse `cost_usd` hardcoded to `0.0` *(Scoring Bugs & Unchecked Assertions)*
- **Location:** `site-visit-copilot/app/pipeline/eval.py:238-269,464-489,554,1036`
- **Evidence:** Multiple scoring omissions in `app/pipeline/eval.py`: (1) `expected_checklist.expected_post_visit_action` (set to `"planner_review"` in 01_old_house_hazards/expected_checklist.json:4) is never compared against `checklist_y.post_visit_action` (only echoed at line 554); (2) `false_positives` (lines 464-488) only counts flags explicitly listed in `forbidden_flag_assertions`, so case 01 (which has 0 forbidden flags) can emit arbitrary bogus warning/critical flags and still score `0` false positives; (3) `_validate_strict_export()` (lines 238-269) passes an empty `answers={}` dict as 100% valid; (4) `_write_eval_run_to_clickhouse()` (line 1036) hardcodes `"cost_usd": 0.0` even for live Gemini runs.
- **Impact:** The harness silently passes broken post-visit routing, ignores unexpected false-positive flags on hazard visits, accepts empty Reonic exports, and reports `\$0.00` inference cost in ClickHouse `eval_runs`.
- **Recommendation:** Assert `expected_post_visit_action` when non-null, compute flag precision against ALL emitted flags (penalizing unexpected non-expected flags), require strict export to contain all expected `FILLED` item UUIDs, and sum actual Gemini call costs into `eval_runs.cost_usd`.

#### R17.8 `[P2-MEDIUM]` Real transcripts 1-3 use pre-cheated `D1Intake` metadata, run twice when `--gold-file` + `--reonic-drop` are combined, and README misstates case 02 scope *(Data Leakage & Duplicate Execution)*
- **Location:** `site-visit-copilot/app/pipeline/eval.py:85-122,1149-1178; site-visit-copilot/README.md:87; site-visit-copilot/fixtures/visits/02_modern_clean_baseline/visit.json:18`
- **Evidence:** `_REONIC_TRANSCRIPT_DEFAULTS` (eval.py:85-122) hardcodes fabricated Augsburg PLZ `"86150"` and pre-cheated `hp_neighbour_distance_m` (`14.0`, `7.4`, `3.6`) and `construction_year` (`1972`, `1920`, `1975`) in `D1Intake` for real Reonic transcripts 1-3 before parsing begins. Furthermore, passing both `--gold-file` and `--reonic-drop` to `run_eval_suite()` ingests all 3 transcripts twice (eval.py:1155-1159 and again inside `run_reonic_drop_smoke()` at eval.py:1172-1177), doubling live Gemini spend and ClickHouse logs. Also note README.md:87 describes case 02 as `"2019 PV-only"`, whereas `02_modern_clean_baseline/visit.json:18` has `"project_scope": ["pv", "heat_pump"]`.
- **Impact:** Pre-feeding transcript facts via `D1Intake` conflates intake metadata with transcript extraction, duplicate ingestion wastes live API quota and double-counts ClickHouse telemetry, and README/fixture mismatches erode reviewer trust.
- **Recommendation:** Reuse `case_views` between gold calibration and `run_reonic_drop_smoke()` so transcripts are ingested once, strip transcript-derived fields like `hp_neighbour_distance_m` from default `D1Intake`, and align README claims with actual fixture scopes.

#### R17.9 `[P2-MEDIUM]` Zero adversarial/edge-case fixtures (closed door, blur, custom DAG, voice notes) and no Known Limitations section per CONTEXT.md §9 *(Missing Edge Cases & Failure Analysis (CONTEXT.md §9))*
- **Location:** `site-visit-copilot/fixtures/visits/; site-visit-copilot/README.md:78-92; CONTEXT.md:213,238`
- **Evidence:** CONTEXT.md:213 & 238 explicitly require *"your own test cases, edge cases, and where it still fails"* and *"a README on setup, pipeline design and known limitations"*. Yet `fixtures/visits/` has 0 fixtures for closed meter cabinet doors (`door_closed_detected`), 0 blurry/glare/retake photo cases, 0 custom `ConditionalAction` DAG checklists (`checklist_template_path` is `null` in both fixtures despite CHRIS_FIXTURE_HANDOFF.md:127 specifying `case_conditional_dag_any_checklist`), 0 `voice_note_files` or `synthetic_chat_messages`, and 0 German/code-switched transcripts. README.md also omits a Known Limitations section and never explains which 1/15 assertion failed in the `14/15` modern baseline benchmark.
- **Impact:** Leaves the team unprepared for the single most predictable judge question in CONTEXT.md §9: "Show us your edge cases and where your pipeline still fails."
- **Recommendation:** Add 2-3 adversarial fixtures (closed cabinet door + blurry retake, custom `ConditionalAction` hide/show checklist, voice note + German code-switching) and add a concise Known Limitations & Failure Analysis section to README.md documenting exact failure modes (including the 14/15 live miss).
- **GitHub Context / Partial Overlap (#12):** Issue #12 covers adding a Known Limitations section to README.md as a release deliverable; the missing adversarial/edge-case fixtures (closed door, blur/retake, custom ConditionalAction DAG, voice notes) are net-new.

---

### R18 — Roast 18: Gemini Client & Local Cache (`4.5/10`)

**Summary Roast:** A textbook tale of hackathon security theater colliding with solid schema engineering. First, credit where due: the 2026 model IDs (gemini-decision-1, gemini-4-neon, gemini-3.8-flash) and v1beta decisions.create SDK usage in google-genai 3.6.1 are 100% real and verified, and the local Decisions schema validator + atomic JSON writer are genuinely well-built. Everything around them, however, is a live-demo time bomb. The Fernet cache encryption (_fernet/_cache_read/_cache_write) is 100% DEAD CODE — never called by decide(), decide_async(), or generate_json(), while a deceptive unit test only tests the private helpers directly. All 77/77 files in cache/gemini/ sit on disk as plaintext JSON containing raw homeowner DOBs (1946-02-11), utility meter numbers, and interview quotes. Worse, even if wired in, _cache_write() truncates in place (non-atomic), relies on Windows-no-op 0o600/0o700 permissions, and crashes offline mode if GEMINI_API_KEY is unset. On the runtime side, decide_async() is dead code in production while orchestrator.py runs blocking sync decide() calls (up to ~4 minutes worst-case with 4x60s retries) WHILE HOLDING the process-global VisitPipeline._lock — freezing even GET /api/health across all visits — and leaves decide() uncaught so any live API hiccup returns HTTP 500. Rounding it out: scripts/gemini_check.py silently passes both decision probes from stale disk cache without hitting the network, empty/safety-blocked decision answers are permanently poisoned into the cache, and generate_json() hashes model/prompt/schema/images without delimiters.

**Verified Strengths:**
- All configured Gemini model IDs (gemini-decision-1, gemini-4-neon, gemini-3.8-flash, gemini-3.8-live) and the v1beta client.decisions.create / client.aio.decisions.create APIs are 100% real and valid in the installed google-genai 3.6.1 SDK (verified against both upstream Gemini docs and the installed package).
- validate_and_normalize_questions() in app/clients/gemini.py:213-460 thoroughly enforces the exact v1beta Decisions API wire schema (ASCII q_id regex, 1..1000 question cap, noul/choice/score criteria validation, UTF-8 byte-order key sorting for order-invariant caching, Unicode control-char rejection) prior to cache lookup and mock mode, backed by strong SDK parity tests in tests/test_gemini_hardening.py.
- _atomic_write_json() (gemini.py:180-210) implements proper same-directory unique temp-file + os.replace() with Windows PermissionError retry backoff and temp-file cleanup, _read_cache_json() auto-evicts corrupt/truncated JSON, CACHE is anchored to an absolute path independent of CWD, and lazy client singletons use double-checked locking.
- _mock_decision_response() provides deterministic, well-calibrated noul/choice/score payloads with output_tokens=0 matching the live v1beta response shape for offline testing.

#### R18.2 `[P0-BLOCKER]` Blocking sync decide() runs while holding global VisitPipeline._lock (up to ~4 min server-wide freeze) and uncaught errors return HTTP 500 *(Concurrency / Event Loop & Availability)*
- **Location:** `site-visit-copilot/app/clients/gemini.py:63-96, 710-842; site-visit-copilot/app/pipeline/orchestrator.py:438, 735-747, 1202-1229, 1288-1355`
- **Evidence:** decide_async() (app/clients/gemini.py:776-842) and adjudicate_async() (app/pipeline/adjudicator.py:763) are never called anywhere outside tests/; generate_json() (:845) has no async counterpart. Although routes.py offloads store_photo (:363) and sync_events (:400) to AnyIO threads, orchestrator.py:1202-1229 and :1288-1355 acquire the process-global self._lock = threading.RLock() (:438) and invoke self._recompute_state() -> adjudicator.adjudicate() -> blocking sync gemini.decide() (Pass 1 + Pass 2), plus sync gemini.generate_json() in native mode. With timeout=60_000 and attempts=4 (gemini.py:65,76,92), one degraded call can hold self._lock for ~247s. list_visits() (:1010, called by GET /api/health at routes.py:317), get_checklist_y() (:1409), and get_photo_bytes() (:1259) all block on self._lock. Moreover, orchestrator.py:735-747 has no try/except around adjudicate()/decide().
- **Impact:** During a live demo, a single slow or 503-retrying gemini-decision-1 call freezes EVERY route across ALL visits (even GET /api/health) for minutes; if retries exhaust or GEMINI_API_KEY is missing (KeyError at gemini.py:74,89), POST /photos and POST /sync crash with unhandled HTTP 500.
- **Recommendation:** Release self._lock before calling adjudicate()/decide() (snapshot state, run Gemini I/O outside lock, re-acquire to commit) and wire adjudicate_async()/decide_async() into async FastAPI routes with a bounded live timeout (e.g. 15-20s) and graceful fallback handling on Gemini API errors.

#### R18.3 `[P1-HIGH]` _cache_write() is non-atomic despite docstring, Windows 0o600/0o700 is a no-op, and _fernet() crashes offline replay without GEMINI_API_KEY *(Cross-Platform / Cryptography & Atomicity)*
- **Location:** `site-visit-copilot/app/clients/gemini.py:107-137; site-visit-copilot/tests/test_gemini_cache.py:12-13`
- **Evidence:** app/clients/gemini.py:130-136 docstring says 'Atomically write a Fernet-encrypted cache entry with 0600 permissions', but line 134 runs `os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)` directly on `path` without temp-file + os.replace(). Lines 132-134 use POSIX modes 0o700/0o600 which are no-ops for NTFS ACLs on Windows (tests/test_gemini_cache.py:12 skips the assertion via `if os.name != "nt":`). Lines 107-127: `_fernet()` derives the key via unsalted single-pass SHA-256 of GEMINI_API_KEY and raises RuntimeError if unset; `_cache_read()` only catches InvalidToken, not RuntimeError.
- **Impact:** Even if wired into decide()/generate_json(), _cache_write() risks torn/truncated cache files under concurrency, provides zero file-permission isolation on Windows (the team's dev OS), breaks offline MOCK_GEMINI=1 replay whenever GEMINI_API_KEY is absent, and invalidates the whole cache on API key rotation.
- **Recommendation:** Use a dedicated optional CACHE_ENCRYPTION_KEY (with HKDF/PBKDF2) or gracefully fall back on missing key in mock mode, write encrypted bytes via atomic temp-file + os.replace() with Windows PermissionError retry, and document or apply NTFS ACLs (icacls/win32security) on Windows rather than claiming 0o600 enforcement.
- **GitHub Context / Partial Overlap (#40):** Issue #40 requests atomic 0600 writes and a dedicated cache-key env var, but does not diagnose that _cache_write() itself is non-atomic (O_TRUNC), that POSIX 0o600/0o700 is a no-op on Windows NTFS, or that _fernet() crashes offline replay without GEMINI_API_KEY.

#### R18.4 `[P1-HIGH]` generate_json() cache key lacks length-prefix/delimiters (collision risk), crashes on non-Pydantic schemas, and can cache-evict loop on non-dict JSON *(Caching / Hash Collision & Type Safety)*
- **Location:** `site-visit-copilot/app/clients/gemini.py:863-872, 902-904`
- **Evidence:** app/clients/gemini.py:863-871 hashes `model`, `prompt`, `schema_json`, `mime`, and raw `img` bytes via sequential `h.update(...)` with NO delimiters or length prefixes (`for part in (model, prompt, schema_json): h.update(part.encode('utf-8'))`; `for img, mime in ...: h.update(mime.encode('utf-8')); h.update(img)`). Line 864 unconditionally calls `schema.model_json_schema()` whenever `schema` is truthy (AttributeError on dict or types.Schema). Line 902-903 writes `json.loads(resp.text)` without checking `isinstance(data, dict)`, whereas `_read_cache_json()` (:171) evicts any non-dict JSON as corrupt.
- **Impact:** Concatenated inputs without framing can collide (e.g., split boundaries between model/prompt or multiple attachments), passing a standard dict/types.Schema crashes before hitting Gemini, and a non-dict JSON response creates an infinite write-then-evict cache-miss loop.
- **Recommendation:** Hash a canonical JSON envelope (like _decision_cache_path) containing op='generate_json', model, prompt, normalized schema, and per-attachment (mime, len(img), sha256(img)) tuples; support dict/types.Schema alongside Pydantic models; and validate `isinstance(data, dict)` before caching.
- **GitHub Context / Partial Overlap (#51):** Issue #51 already tracks the missing delimiters in the generate_json() cache key (gemini.py:864-871); schema.model_json_schema() crashing on non-Pydantic schemas and non-dict JSON cache-evict loops are net-new.

#### R18.5 `[P1-HIGH]` scripts/gemini_check.py decision probes silently pass from stale disk cache and skip generate_json()/vision/retries *(Testing / Broken Live Smoke Verification)*
- **Location:** `site-visit-copilot/scripts/gemini_check.py:87, 141, 216-221; site-visit-copilot/app/config.py:83-88`
- **Evidence:** app/config.py:83 says 'Verify live access with: scripts/gemini_check.py'. Yet scripts/gemini_check.py:87 (_check_decisions) and :141 (_check_d3_roundtrip) call decide() with static hardcoded inputs. Verified against disk: BOTH cache entries ALREADY EXIST in cache/gemini/ (decide_ff4c76c0994de4c8f87583cc10c811b071bbfe4eae1185420c635f2092319a75.json and decide_3a8c490281775a144ea8047ca9011cfc9ade81b53cc66158ef5841247f9906f3.json). Meanwhile lines 216-221 construct a raw genai.Client with NO retry_options and send plain text 'Reply with a single word: ready', bypassing generate_json(), JSON schema mode, and multimodal image checks. MODEL_LIVE and distinct MODEL_VISION overrides are untested.
- **Impact:** Pre-demo smoke checks print `[PASS] gemini-decision-1 ... cached=True` without touching the network — masking revoked API keys, quota exhaustion, or v1beta endpoint breakages until the live judge demo fails. And MODEL_OCR/MODEL_FAST probes don't verify structured JSON or vision capabilities.
- **Recommendation:** Add a `bypass_cache=True` parameter (or unique nonce) in gemini_check.py so live probes actually hit the API, reuse `_get_client()`/`generate_json()` with a tiny test schema + 1x1 PNG to verify structured multimodal output, and assert `cached is False` when not in mock mode.

#### R18.6 `[P1-HIGH]` Empty or safety-blocked decisions.create responses (answers={}) are permanently poisoned into the disk cache *(Caching / Cache Poisoning)*
- **Location:** `site-visit-copilot/app/clients/gemini.py:174-176, 579-606, 772, 841`
- **Evidence:** app/clients/gemini.py:579-606 logs a warning when `answers` is empty (e.g., safety-blocked via `prompt_feedback`), then decide() (:772) and decide_async() (:841) unconditionally call `_atomic_write_json(cache_path, payload)` with `answers={}`. On subsequent calls, `_read_cache_json(..., require_decision_shape=True)` (:174) only validates `isinstance(parsed.get('answers'), dict)` — an empty dict `{}` satisfies the check and is returned as a valid cache hit.
- **Impact:** Any transient empty or safety-blocked response from gemini-decision-1 is permanently baked into cache/gemini/ and replayed forever on retries, silently blanking out adjudication/compliance checks until manual cache deletion.
- **Recommendation:** Do not write responses with empty `answers` or `prompt_feedback.block_reason` to the persistent cache, and treat empty `answers` in `_read_cache_json(..., require_decision_shape=True)` as a cache miss/eviction.
- **GitHub Context / Partial Overlap (#40):** Issue #40 tracks plaintext cache encryption; this finding specifically flags permanently caching empty/safety-blocked `answers={}` responses.

#### R18.7 `[P2-MEDIUM]` Retry policy narrows SDK defaults (drops 408/502/504), zero rate-limiting/singleflight, and d2_ingest misses genai.errors.APIError *(Reliability / Retries, Rate-Limiting & Error Handling)*
- **Location:** `site-visit-copilot/app/clients/gemini.py:63-66, 753-773, 882-904; site-visit-copilot/app/pipeline/d2_ingest.py:2014-2022`
- **Evidence:** app/clients/gemini.py:63-65 sets `types.HttpRetryOptions(attempts=4, initial_delay=1, http_status_codes=[429, 500, 503])`. Verified in installed google-genai 3.6.1: this overrides `_gaos/decisions.py`'s built-in default `['408', '409', '429', '5XX']`, dropping retries on 408, 502, and 504 (`status_codes_override=['429', '500', '503']`). There is no client-side concurrency semaphore/rate-limiter on sync decide() or generate_json() and no singleflight deduplication per cache digest. Additionally, app/pipeline/d2_ingest.py:2014-2022 wraps `gemini.generate_json()` in `except (RuntimeError, ValueError, OSError, KeyError, TypeError)`, which misses `google.genai.errors.APIError` (subclasses Exception directly) and `httpx.HTTPError`.
- **Impact:** Transient 502/504 gateway errors fail immediately without retry; concurrent identical requests stampede Gemini with duplicate billable calls and race on cache writes; and in `native` mode, any live Gemini APIError escapes d2_ingest's handler and crashes sync ingestion.
- **Recommendation:** Include [408, 429, 500, 502, 503, 504] in HttpRetryOptions, add a bounded threading.Semaphore + per-digest singleflight lock around live API fetches, and catch `genai.errors.APIError` and `httpx.HTTPError` in d2_ingest.py (or normalize them into a domain exception in gemini.py).
- **GitHub Context / Partial Overlap (#38):** Issue #38 tracks per-visit Gemini budgets and reducing retry attempts from 4 to 2; HttpRetryOptions dropping SDK default 408/502/504 codes, lack of singleflight dedup, and d2_ingest.py missing genai.errors.APIError are net-new.

#### R18.8 `[P2-MEDIUM]` decide_async() blocks event loop on base64/SHA-256, singleton clients never close, and INFO logs emit raw input/prompt prefixes *(Async Hygiene, Resource Leaks & Log Redaction)*
- **Location:** `site-visit-copilot/app/clients/gemini.py:68-96, 506-510, 784-788, 892-899; site-visit-copilot/app/main.py:24-39`
- **Evidence:** app/clients/gemini.py:784-788 runs `validate_and_normalize_questions()`, `_normalize_decision_input()` (sync base64 encoding of binary images/PDFs), and `_decision_cache_path()` (sync json.dumps + SHA-256 over base64 payloads) directly on the asyncio event loop before offloading only disk I/O. Lines 68-96 create process-global `_client` and `_decisions_client` via `os.environ['GEMINI_API_KEY']` (raw KeyError if unset; silently accepts empty/whitespace string) and never close them in FastAPI lifespan shutdown (app/main.py:24-39). Lines 506-510 and 892-899 log the first 80 chars of raw input/prompt at INFO level.
- **Impact:** Large photo/PDF batches in decide_async() stall the event loop during base64/hashing; unclosed httpx/httpx2 pools leak sockets on reload/shutdown; missing/blank API key produces cryptic errors; and raw input previews in INFO logs risk leaking visit text/PII.
- **Recommendation:** Offload input normalization + hashing to `asyncio.to_thread` in decide_async(), validate `GEMINI_API_KEY.strip()` with a clear RuntimeError, close singleton clients in FastAPI lifespan shutdown, and omit raw prompt/input text previews from INFO logs (log only hash prefix + byte/char length).
- **GitHub Context / Partial Overlap (#48):** Issue #48 already tracks raw decision-input preview PII in gemini.py:509 logs; decide_async() blocking the asyncio event loop on sync base64/SHA-256 (:784-788) and unclosed singleton genai clients (:68-96, main.py:24-39) are net-new.

---

## Wave 3: ClickHouse, VisitStore, Bridges, Seed Data & Tooling (R19–R25)

### R19 — Roast 19: ClickHouse SQL, Schema & MVs (`4.5/10`)

**Summary Roast:** `clickhouse_store.py` looks super polished at a glance — 100% parameterized SQL (zero SQLi!), clean `sum()`/`GROUP BY` over `SummingMergeTree`, and mathematically valid Beta-Binomial and ECE formulas. Underneath, however, the "Best Build on ClickHouse" Materialized View story has two glaring P0 holes: `mv_regional_risk_posterior` is completely dead code (never queried anywhere) and silently drops every vote flip (`flag_confirmation_override`), while `mv_decision_calibration` is completely disconnected from live `adjudicator.py` traffic (leaving `decision_events` write-only and freezing cost-saved metrics on 3 hardcoded seed rows). On top of that, `mv_decision_calibration` recomputes bins from `Float32` `predicted_prob`, mis-binning `0.7` and `0.9` into bins 6 and 8; `_get_reference_tables_locked()` caches empty `[]` reference tables for 5 full minutes if hit during startup or a non-atomic `TRUNCATE` re-seed; `eval.py` reaches straight into private `ch_store._client` bypassing `_query_lock` and the circuit breaker; and zero tests actually run a single line of SQL or DDL against ClickHouse. Fix the two dead/broken MVs and the empty-cache trap before showing this to a ClickHouse judge.

**Verified Strengths:**
- Zero SQL injection surface in clickhouse_store.py: every SQL statement is a static constant using strict typed ClickHouse named parameters (`{param:Type}`) and native column-oriented `client.insert(...)`, with zero string interpolation.
- Queries against `SummingMergeTree` tables (`_SQL_EVAL_LEADERBOARD_ALL`, `_SQL_EVAL_LEADERBOARD_SUITE`, `_SQL_CALIBRATION_BINS`) properly aggregate with `sum(...)` + `GROUP BY` and guard division-by-zero with `greatest(sum(run_count), 1)`, avoiding the classic raw `SummingMergeTree` unmerged-parts bug and handling empty tables cleanly.
- The core Beta-Binomial posterior (`empirical_bayes_posterior`) and 10-bin weighted ECE (`_summarize_calibration_bins`) formulas are mathematically sound in isolation.
- Strong runtime ergonomics: strict `_query_lock -> _state_lock` hierarchy, `autogenerate_session_id=False`, defensive copying on cached rules/archetypes, and clean 3-tier Cloud -> Local -> Fallback JSON failover design.

#### R19.1 `[P0-BLOCKER]` mv_regional_risk_posterior is dead code at runtime and silently drops vote flips *(Materialized View / Architecture Mismatch)*
- **Location:** `scripts/seed_d3_clickhouse.py:1960-1983; app/adapters/clickhouse_store.py:240-269,383-414,1972-2025; README.md:58`
- **Evidence:** scripts/seed_d3_clickhouse.py:1973-1983 defines `mv_regional_risk_posterior TO regional_risk_posterior` with `WHERE event_type = 'flag_confirmation' AND provenance_type = 'live_verified_visit'`. Zero queries anywhere in the codebase SELECT from `regional_risk_posterior` (grep confirms only DDL + TRUNCATE). Instead, `app/adapters/clickhouse_store.py:240-269` (`_SQL_D3_CONTEXT_SINGLE_CTE`) and `:383-401` (`_SQL_FLAG_CONFIRM_PRECHECK`) aggregate raw `visit_events` with `argMax(confirmed, (event_ts, event_id))`, while `:1974` inserts vote flips with `event_type = 'flag_confirmation_override'`.
- **Impact:** The #1 showcased ClickHouse MV (`README.md:58`) is dead code at runtime AND silently corrupted: every vote flip (`flag_confirmation_override`) is ignored by the MV, and its `SummingMergeTree` `UInt64` columns cannot even represent decrements. If a ClickHouse judge inspects `regional_risk_posterior` or asks where the MV is queried during a 5-minute demo, the showcase collapses.
- **Recommendation:** Either replace `regional_risk_posterior` with a `ReplacingMergeTree` keyed by `(plz, era_bucket, rule_code, visit_id)` fed by an MV over both `flag_confirmation` and `flag_confirmation_override` (queried via `argMax` or `FINAL`), or use a `CollapsingMergeTree` / signed `Int64` delta rows emitted on overrides and actually query the MV table from `_SQL_D3_CONTEXT_SINGLE_CTE` and `_SQL_FLAG_CONFIRM_PRECHECK`.

#### R19.2 `[P0-BLOCKER]` mv_decision_calibration ignores live adjudicator traffic; cost-saved is frozen on 3 seed rows *(Materialized View / Telemetry Disconnect)*
- **Location:** `app/adapters/clickhouse_store.py:2164-2235; app/pipeline/adjudicator.py:465-482; app/pipeline/eval.py:756-774; scripts/seed_d3_clickhouse.py:1985-2055`
- **Evidence:** `app/adapters/clickhouse_store.py:2203-2234` only inserts into `decision_outcomes` when `is_correct is not None`. `app/pipeline/adjudicator.py:465-482` calls `log_decision_event(...)` with real `cost_usd` and `baseline_all_llm_cost_usd` but omits `is_correct` (defaults to `None`). Meanwhile `app/pipeline/eval.py:756-774` passes `is_correct=is_ok` but hardcodes `cost_usd=0.0, baseline_all_llm_cost_usd=0.0`. `decision_events` (`seed_d3_clickhouse.py:1985-2006`) has zero MVs and zero SELECT queries anywhere.
- **Impact:** Live site-visit Gemini calls NEVER feed `mv_decision_calibration` (neither ECE nor cost-saved). `GET /api/eval` cost-saved metrics (`\$0.0051` vs `\$0.0690` = `92.61%`) are permanently frozen at the 3 hardcoded seed rows in `seed_d3_clickhouse.py:1725-1804`, and `decision_events` is a write-only black hole.
- **Recommendation:** Split cost telemetry into an MV over `decision_events` (so live adjudicator visits move real `total_cost_usd` and `cost_saved_usd`) while keeping ECE accuracy on `decision_outcomes`, or propagate real call costs into `eval.py` and write human-verified flag/item outcomes back to `decision_outcomes`.

#### R19.3 `[P1-HIGH]` Float32 drift in mv_decision_calibration mis-bins 0.7 and 0.9, breaking ECE and fallback parity *(ECE Calibration Math / Type Precision Bug)*
- **Location:** `scripts/seed_d3_clickhouse.py:2014,2043-2055; app/adapters/clickhouse_store.py:1205-1235,2134-2136,2204-2234`
- **Evidence:** `scripts/seed_d3_clickhouse.py:2014` stores `decision_outcomes.predicted_prob` as `Float32`, and `:2047` (`mv_decision_calibration`) ignores the inserted `confidence_bin` column and recomputes `least(toUInt8(9), toUInt8(floor(greatest(0.0, least(0.9999, predicted_prob)) * 10)))`. In IEEE-754 Float32, `0.7` is `0.6999999881` (`floor(6.999999881) = 6`) and `0.9` is `0.8999999762` (`floor(8.999999762) = 8`), whereas Python (`clickhouse_store.py:1205-1206,2134-2135`) uses Float64 and assigns bins `7` and `9`. Also `:2050` sums unclamped `toFloat64(predicted_prob)` into `prob_sum`, allowing `<0`, `>1`, or `NaN` values to corrupt ECE or crash JSON serialization.
- **Impact:** Common rounded probabilities `0.70` and `0.90` land in the wrong ECE bins (`[0.6,0.7)` and `[0.8,0.9)`) in ClickHouse Cloud while landing in bins `7` and `9` in `decision_outcomes.confidence_bin` and `InMemorySeedFallback`, corrupting 10-bin ECE and breaking Cloud/Fallback parity. Unclamped/NaN `predicted_prob` can produce `NaN` ECE and trigger HTTP 500 on `/api/eval`.
- **Recommendation:** Change `predicted_prob` to `Float64` in `decision_events` and `decision_outcomes`, have `mv_decision_calibration` use the precomputed `confidence_bin` column (or `round(toFloat64(predicted_prob), 6)`), and clamp/sanitize finite `[0.0, 1.0]` probabilities before inserting and summing `prob_sum`.

#### R19.4 `[P1-HIGH]` Empty reference tables cached for 300s during startup or TRUNCATE re-seed bricking D3 *(Cache Poisoning / Demo Outage Risk)*
- **Location:** `app/adapters/clickhouse_store.py:1662-1684; scripts/seed_d3_clickhouse.py:2259-2263`
- **Evidence:** `app/adapters/clickhouse_store.py:1667-1684` (`_get_reference_tables_locked`) caches `_SQL_STATUTORY_RULES` and `_SQL_HP_ARCHETYPES` for 300s whenever `self._cached_rules is not None`, with zero non-empty check. Meanwhile `scripts/seed_d3_clickhouse.py:2259-2263` runs non-atomic `TRUNCATE TABLE IF EXISTS {table_name}` followed by `_insert_dicts(...)` directly on live reference tables.
- **Impact:** If the server starts against an unseeded ClickHouse instance or serves one request during a `seed_d3_clickhouse.py` re-seed window, empty lists `[]` are cached in RAM for 5 full minutes (an entire judge demo). Every `query_d3_context()` silently returns 0 statutory rules, 0 risk cards, and 0 Decision-1 questions without error or fallback.
- **Recommendation:** Refuse to cache empty `rules` or `archetypes` in `_get_reference_tables_locked()` (raise or fall back to `_fallback` when `not rules` or `not archetypes`), and use atomic `EXCHANGE TABLES` (staging table swap) in `seed_d3_clickhouse.py` instead of `TRUNCATE` + `INSERT`.

#### R19.5 `[P1-HIGH]` eval.py bypasses ClickHouseStore._query_lock and circuit breaker via private _client insert *(Concurrency & Circuit-Breaker Bypass)*
- **Location:** `app/pipeline/eval.py:1048-1092; app/adapters/clickhouse_store.py:1388-1390,1530-1537`
- **Evidence:** `app/pipeline/eval.py:1048-1092` (`_write_eval_run_to_clickhouse`) accesses private `ch_store._client` directly and calls `client.insert(table="eval_runs", ...)` without acquiring `ch_store._query_lock`, without calling `_begin_live_attempt()` or `_trip_circuit_locked()`, and without writing through to `ch_store._fallback._eval_runs` on success. Note `clickhouse_store.py:1530-1537` does not clear `self._client` when tripping the circuit.
- **Impact:** Violates `ClickHouseStore`'s single-flight lock invariant (`_query_lock`), risking `clickhouse-connect` concurrent-client errors when evals run alongside API traffic; stalls for up to 20s per case even when the circuit breaker is open; and loses eval rows on mid-demo failover.
- **Recommendation:** Add a proper `record_eval_run(...)` / `record_eval_run_async(...)` method on `ClickHouseStore`, `InMemorySeedFallback`, and `ClickHouseStoreProtocol` that obeys `_begin_live_attempt()`, `_query_lock`, circuit tripping, and write-through sync.

#### R19.6 `[P1-HIGH]` record_flag_confirmation skips gitter_id_1km resolution and cross-bucket vote moves *(Bayesian Prior & Vote-Dedup Inconsistency)*
- **Location:** `app/adapters/clickhouse_store.py:337-414,1056-1125,1943-1954; scripts/seed_d3_clickhouse.py:1606`
- **Evidence:** `_SQL_FLAG_CONFIRM_PRECHECK` (`clickhouse_store.py:337-367`) omits `plz_match` and `gitter_id_1km` lookup completely (matching `ref_zensus2022_1km` only by `plz` / `prefix3`), and `InMemorySeedFallback.record_flag_confirmation` (`:1057`) passes `gitter_id_1km=None`, whereas `query_d3_context()` (`:111-173`, `:970-973`) matches `gitter_id_1km` first. Furthermore, `visit_vote` (`:408-411`) filters `WHERE plz = {plz:String} AND era_bucket = {era_bucket:String} ... AND visit_id = {visit_id:String}`, diverging from `InMemorySeedFallback` (`:1068-1125`) when `(plz, era_bucket)` changes and contradicting `rule_dedup` (`:385`) when `visit_id == ''`.
- **Impact:** Because `seed_d3_clickhouse.py:1606` maps each 1 km Zensus cell to a single PLZ, confirming a flag for any other PLZ in that cell resolves a different Zensus row (wrong `share_sfh`/`share_oil`/`share_gas`) and returns a different `prior_prob` and `posterior_after` than `query_d3_context()` for `TALAERM-*` and `KFW458-UMFELD`. Also, editing a visit's PLZ/era leaves stale votes stuck in the old bucket in ClickHouse, and empty `visit_id` double-counts in `rule_dedup` while colliding in `visit_vote`.
- **Recommendation:** Resolve `gitter_id_1km` via `ref_plz_de` inside `_SQL_FLAG_CONFIRM_PRECHECK` (and `_lookup_plz` inside fallback `record_flag_confirmation`), validate `visit_id != ''`, and key vote idempotency consistently across ClickHouse and fallback.

#### R19.7 `[P1-HIGH]` argMax puts server event_ts before monotonic event_id, and circuit healing erases outage votes *(Distributed Ordering & Failover Regression)*
- **Location:** `app/adapters/clickhouse_store.py:244,386,406,1466-1473,1590-1597,1831-1832,1983-2025; scripts/seed_d3_clickhouse.py:1940`
- **Evidence:** `clickhouse_store.py:244,386,406` all compute `argMax(confirmed, (event_ts, event_id))` where `event_ts` is server-side `DEFAULT now64(3)` (`seed_d3_clickhouse.py:1940`), placed BEFORE the client's monotonic `_next_event_id()` (`:1466-1473`). Additionally, ClickHouse queries do not pass `select_sequential_consistency=1`, and when the 15s circuit breaker heals (`:1590-1597`), votes recorded in `self._fallback` during the outage are never replayed to ClickHouse and get overwritten by `sync_posteriors_snapshot` (`:1831-1832`) on the next read.
- **Impact:** On multi-replica ClickHouse Cloud, 5-50 ms clock skew between replicas can make an older vote's `event_ts` beat a newer vote flip, nullifying `_next_event_id()`. Fast read-after-write can also hit a lagging replica, and any flag confirmations made during a brief Wi-Fi drop vanish (posterior snaps backwards!) the moment the circuit heals 15s later.
- **Recommendation:** Order `argMax` by `event_id` first (`argMax(confirmed, (event_id, event_ts))`) or pass client-generated monotonic `event_ts` explicitly; enable sequential consistency on `visit_events` prechecks/reads; and maintain an outbox queue to flush outage writes back to ClickHouse upon half-open recovery.

#### R19.8 `[P2-MEDIUM]` ref_zensus2022_1km PK mismatch forces full table scans, nested CTEs fan out 17x, and prefix3 overrides exact PLZ *(ClickHouse Indexing & CTE Query Plan)*
- **Location:** `app/adapters/clickhouse_store.py:109-270,970-973; scripts/seed_d3_clickhouse.py:1889; README.md:52`
- **Evidence:** `seed_d3_clickhouse.py:1889` defines `ref_zensus2022_1km` with `ORDER BY (plz, gitter_id_1km)` (contradicting `README.md:52` which claims `ORDER BY (gitter_id_1km, plz)`), yet `_SQL_D3_CONTEXT_SINGLE_CTE` (`clickhouse_store.py:159-164`) queries `WHERE (... AND gitter_id_1km = ...) OR plz = ... OR startsWith(plz, ...)`, preventing PK granule pruning. Moreover, non-materialized CTE `resolved_gitter` (which calls `plz_match`) is referenced 4x inside `zensus_match`, which is referenced across `era_match`, `resolved_era_cte`, and `posteriors_dedup` (expanding to 4 scans of `ref_zensus2022_1km` and 17 scans of `ref_plz_de`). Also, when `plz_match` falls back to `prefix3`, `resolved_gitter` passes the approximate neighbor's `gitter_id_1km` and prioritizes it ABOVE an exact `plz` match in `zensus_match` (`:165-171`, and `:970-973` in fallback).
- **Impact:** Every D3 lookup full-scans `ref_zensus2022_1km` (worsening sharply if `--download-zensus` loads tens of thousands of 1 km cells) and risks repeated subquery evaluation. Prefix-3 fallback PLZs can also override exact PLZ rows in `ref_zensus2022_1km`.
- **Recommendation:** Add a secondary bloom/set index on `gitter_id_1km` (or align `ORDER BY` / split lookup with `UNION ALL` + `LIMIT 1` per branch), compute `resolved_gitter` only when `req_gitter_id != ''` or `plz_match` was an exact 5-digit match, and pass scalar results via `LEFT JOIN` rather than 4-level nested CTE scalar subqueries.

#### R19.9 `[P2-MEDIUM]` mv_eval_leaderboard drops prompt_version and calibration query pools all models together *(Schema & Aggregation Contract Mismatch)*
- **Location:** `scripts/seed_d3_clickhouse.py:2027-2055,2077-2107; app/adapters/clickhouse_store.py:523-535,626-671,2336-2345; README.md:60`
- **Evidence:** `README.md:60` states `mv_eval_leaderboard` compares across "model/prompt versions" with `ORDER BY (suite_id, model_version)`, but `scripts/seed_d3_clickhouse.py:2077-2107` defines `eval_leaderboard_state` with `ORDER BY (suite_id, model_name)` and drops `eval_runs.prompt_version` completely. Meanwhile `decision_calibration_bins` has `ORDER BY (model_name, confidence_bin)` (`:2039`), yet `_SQL_CALIBRATION_BINS` (`clickhouse_store.py:523-535`) groups only by `confidence_bin` (ignoring `model_name` and `suite_id`) and `_summarize_calibration_bins()` (`:626-671`) discards the queried `call_count` column.
- **Impact:** Different prompt versions of the same model are silently averaged together on the eval leaderboard, and multi-model calibration runs are mixed into one pooled ECE number even when `get_eval_summary(suite_id=...)` filters by suite.
- **Recommendation:** Include `prompt_version` in `eval_leaderboard_state` and `mv_eval_leaderboard` (matching `README.md` or updating docs), expose per-model calibration breakdowns (or filter `_SQL_CALIBRATION_BINS` by `model_name`), and return `call_count` in `_summarize_calibration_bins()`.

#### R19.10 `[P2-MEDIUM]` Truthy 'or' corrupts 0.0 priors, era fallback diverges from SQL, and zero tests run real ClickHouse SQL *(Zero-Value Coercion & Untested SQL Layer)*
- **Location:** `app/adapters/clickhouse_store.py:194-202,779-794,1794-1795; tests/test_clickhouse_hardening.py:148-181`
- **Evidence:** `app/adapters/clickhouse_store.py:788-792` (`_extract_era_from_cte_row`) uses truthy `or` fallbacks (`float(row.get("era_p_prior_asbestos") or 0.58)` etc.), turning legitimate `0.0` probabilities into legacy defaults (`0.75`/`0.58`/`0.45`). Also when `era_found == 0`, SQL `resolved_era_cte` (`:196-201`) resolves to `{req_era_bucket}` while Python (`:1794-1795`) resolves to `dominant_era`. Finally, `tests/test_clickhouse_hardening.py:148-181` mocks ClickHouse by string-matching SQL constants in Python — zero tests execute any DDL, MV, or SQL query against a real ClickHouse engine.
- **Impact:** Any modern era prior set to `0.0` silently jumps to `58%`/`75%`; missing era rows sync posteriors under the wrong era key; and ClickHouse-specific bugs (Float32 MV bin drift, broken `mv_regional_risk_posterior`, PK scan regressions) pass CI 100% undetected.
- **Recommendation:** Replace `val or default` with explicit `default if val is None else float(val)`, align Python's fallback era precedence with `resolved_era_cte`, and add an integration test against local ClickHouse (or chDB) executing `DDL_STATEMENTS`, all 3 MVs, and every `_SQL_*` query.

---

### R20 — Roast 20: ClickHouse Resilience & Event Loop (`4.5/10`)

**Summary Roast:** ClickHouseStore talks a big game in its docstrings about concurrency-safety, 15-second self-healing circuits, and 'failover that never regresses,' but scratch the surface and you find an architecture built on a house of cards. A single global threading.RLock serializes every query and insert in the entire system, turning what should be high-throughput OLAP into a single-lane traffic jam. Its circuit breaker suffers from a textbook double-checked locking bug where threads queued behind that very lock will blindly march into 20-second timeout stalls one by one after the circuit has already tripped. Furthermore, adjudicate_async directly fires synchronous ClickHouse HTTP POST inserts inside an async method, choking FastAPI's event loop. To top it off, failover is a one-way street: any consultant votes cast while offline are never backfilled to ClickHouse and get wiped out by stale data the second the cloud reconnects. The boasted SummingMergeTree flywheel is dead code completely bypassed by raw CTEs. It's a clever hackathon implementation, but ready for production it is not.

**Verified Strengths:**
- Pure-Python EPSG:3035 LAEA transformation (latlon_to_gitter_id_1km) provides accurate Destatis Zensus 2022 1 km INSPIRE grid resolution completely offline with zero external GIS dependencies.
- Zero SQL f-string injection: all ClickHouse queries strictly use named parameter binding ({param:Type}) with thorough type annotations, keeping security scanners and linters clean.
- Single-CTE query consolidation in _SQL_D3_CONTEXT_SINGLE_CTE collapses what would traditionally be 6 to 8 WAN queries into a single round-trip with Nullable/coalesce safety guards.
- 300-second in-memory caching of immutable statutory rules and HP acoustic archetypes avoids redundant table scans on hot query paths.

#### R20.1 `[P0-BLOCKER]` Double-checked locking omission causes cascading 20-second timeout stalls across queued threads when circuit trips *(Concurrency & Circuit Breaker)*
- **Location:** `site-visit-copilot/app/adapters/clickhouse_store.py:1551-1568, 1758-1766, 1920-1931`
- **Evidence:** In ClickHouseStore._begin_live_attempt() (lines 1551-1559), multiple concurrent threads see self._circuit_state == 'closed' and receive (True, False). Thread 1 acquires self._query_lock, hits a 20s timeout, and trips the circuit via self._trip_circuit_locked() (line 1878). Thread 2, which was waiting on with self._query_lock: (lines 1758, 1920, 2138, 2332), enters the critical section with is_probe == False. None of query_d3_context, record_flag_confirmation, log_decision_event, or get_eval_summary re-checks self._circuit_state after acquiring _query_lock.
- **Impact:** Instead of shedding load during a ClickHouse outage, every thread already queued on _query_lock sequentially fires a doomed query, multiplying the 20s send_receive_timeout (N callers * 20s). The circuit breaker completely fails to protect the system under concurrent load.
- **Recommendation:** Implement double-checked locking: after acquiring self._query_lock, immediately check with self._state_lock if self._circuit_state != 'closed' and not is_probe; if so, immediately bail to fallback without querying the broken client.

#### R20.2 `[P0-BLOCKER]` adjudicate_async executes synchronous ClickHouse HTTP inserts in a tight loop directly on FastAPI's asyncio event loop *(Event Loop Blocking)*
- **Location:** `site-visit-copilot/app/pipeline/adjudicator.py:835-840, 465-483; site-visit-copilot/app/adapters/clickhouse_store.py:2138-2236`
- **Evidence:** In Decision1Adjudicator.adjudicate_async() (lines 835-840), it calls self._log_batch_events(), which loops over all questions (up to 300) and executes self.ch_store.log_decision_event(...) (lines 465-483). In ClickHouseStore (lines 2138-2236), log_decision_event is a synchronous method executing client.insert(...) via urllib3 HTTP POST. adjudicate_async does not await log_decision_event_async or offload to a thread pool.
- **Impact:** When adjudicate_async is invoked on the asyncio event loop, it executes up to dozens or hundreds of blocking synchronous ClickHouse HTTP POST calls in a loop directly on the event loop thread, completely stalling ASGI event processing, SSE streaming, and health checks.
- **Recommendation:** In adjudicate_async, call ch_store.log_decision_event_async (or batch all events into a single insert offloaded via asyncio.to_thread / anyio.to_thread.run_sync) rather than firing individual synchronous HTTP inserts on the event loop.

#### R20.3 `[P1-HIGH]` _probe_in_flight leaks permanently if an error or cancellation occurs before _execute_half_open_probe_locked *(Resilience & Circuit Breaker)*
- **Location:** `site-visit-copilot/app/adapters/clickhouse_store.py:1555-1567, 1746-1758, 1904-1920`
- **Evidence:** _begin_live_attempt() sets self._probe_in_flight = True under self._state_lock (lines 1558, 1564). However, in query_d3_context (line 1746), record_flag_confirmation (line 1904), log_decision_event (line 2113), and get_eval_summary (line 2326), _begin_live_attempt() is called outside the try ... except block. If an error occurs before entering _execute_half_open_probe_locked (such as plz.strip() raising AttributeError if plz is invalid, or thread cancellation while blocked on _query_lock), _execute_half_open_probe_locked is never reached.
- **Impact:** self._probe_in_flight remains permanently True. In _begin_live_attempt(), if self._probe_in_flight is True, lines 1555, 1561, and 1566 unconditionally return (False, False). The circuit breaker is permanently jammed in half_open and can never probe or self-heal again.
- **Recommendation:** Wrap the entire probing lifecycle in a dedicated context manager or ensure the try ... finally block enclosing _probe_in_flight = False encompasses the point where _begin_live_attempt() sets it.

#### R20.4 `[P1-HIGH]` Degraded offline votes are silently discarded and overwritten by stale ClickHouse data upon circuit healing *(Data Integrity & Flywheel Recovery)*
- **Location:** `site-visit-copilot/app/adapters/clickhouse_store.py:1831-1833, 1068-1143, 872-886`
- **Evidence:** InMemorySeedFallback maintains mutable flywheel state in self._posteriors, self._flag_dispositions, and self._visit_events (lines 847-850). When ClickHouse is down, record_flag_confirmation records consultant votes into fallback RAM. When ClickHouse recovers, there is no backfill or replay mechanism. Furthermore, on the next query_d3_context call, ClickHouse returns its stale counts, and line 1832 calls self._fallback.sync_posteriors_snapshot(plz_clean, resolved_era, live_by_rule), overwriting fallback RAM.
- **Impact:** Any consultant flag confirmations or vote flips made while degraded to fallback are not only never synced to ClickHouse, but are actively erased from fallback RAM upon ClickHouse recovery, directly violating the claimed guarantee that 'failover never regresses'.
- **Recommendation:** Implement an outbound dirty-event queue in InMemorySeedFallback that buffers offline events and flushes them to ClickHouse during circuit recovery before syncing snapshots downward.

#### R20.5 `[P1-HIGH]` Half-open circuit probe incurs up to 45 seconds of blocking latency while holding the global query lock *(Latency & Demo Stability)*
- **Location:** `site-visit-copilot/app/adapters/clickhouse_store.py:1576-1589, 1489-1493`
- **Evidence:** In _execute_half_open_probe_locked() (lines 1576-1590), if the server is unreachable, existing_client.command(_SQL_SELECT_ONE) hangs for send_receive_timeout=20s. Then line 1586 calls self._try_connect_cloud(), which invokes clickhouse_connect.get_client(connect_timeout=5) and another client.command(_SQL_SELECT_ONE) with send_receive_timeout=20s.
- **Impact:** A single half-open probe can stall for up to 45 seconds while holding self._query_lock. Because the circuit cooldown is only 15 seconds, during an outage an unlucky user request or demo action will suffer a 25-45 second freeze every 15 seconds.
- **Recommendation:** Use dedicated, aggressive probe timeouts (e.g. connect_timeout=1s, send_receive_timeout=2s) specifically for circuit health checks instead of reusing production 20s timeouts.

#### R20.6 `[P2-MEDIUM]` Discarded ClickHouse HTTP clients and socket connection pools are never closed on reconnection or shutdown *(Resource & Connection Leak)*
- **Location:** `site-visit-copilot/app/adapters/clickhouse_store.py:1494-1500, 1520-1526; site-visit-copilot/app/adapters/protocols.py:35-94`
- **Evidence:** In ClickHouseStore, _execute_half_open_probe_locked() discards self._client upon reconnecting (lines 1495, 1521, 1595) without calling client.close(). Neither ClickHouseStore nor InMemorySeedFallback implements a close() method, and ClickHouseStoreProtocol (protocols.py:35-94) defines no resource lifecycle teardown. FastAPI lifespan in app/main.py:23-40 has no store shutdown call.
- **Impact:** clickhouse_connect's underlying urllib3.PoolManager connection pools and TCP sockets are abandoned on reconnects and server reloads, leaking sockets into CLOSE_WAIT/TIME_WAIT states and risking file descriptor exhaustion.
- **Recommendation:** Explicitly invoke existing_client.close() before reassigning self._client, add a close() method to ClickHouseStoreProtocol, and wire it into FastAPI's lifespan shutdown.

#### R20.7 `[P2-MEDIUM]` Global _query_lock serializes all database queries and inserts into a single-threaded bottleneck *(Concurrency & Performance Bottleneck)*
- **Location:** `site-visit-copilot/app/adapters/clickhouse_store.py:1409, 1758, 1920, 2138, 2332`
- **Evidence:** ClickHouseStore defines self._query_lock = threading.RLock() (line 1409). Every single query and insert across the application—query_d3_context, record_flag_confirmation, log_decision_event, get_eval_summary, warmup, and probe—acquires self._query_lock (lines 1659, 1702, 1758, 1920, 2138, 2332).
- **Impact:** Because ClickHouse HTTP queries are completely serialized across all threads and requests, even concurrent read-only queries (like /d3/preview or /visits) block each other. A single slow query blocks all other threads, exhausting the thread pool and destroying concurrency.
- **Recommendation:** Leverage a connection pool or stateless HTTP sessions with autogenerate_session_id=False rather than funneling all application traffic through a single global re-entrant thread lock.

#### R20.8 `[P2-MEDIUM]` Live ClickHouse double-counts votes when visit PLZ or era changes, diverging from fallback behavior *(Behavioral Discrepancy & Logic Bug)*
- **Location:** `site-visit-copilot/app/adapters/clickhouse_store.py:402-414, 1073-1126`
- **Evidence:** In InMemorySeedFallback.record_flag_confirmation (lines 1068-1125), existing dispositions are indexed by (visit_id, rule_code). If a visit's PLZ or era_bucket is updated, it decrements the old bucket's posterior and increments the new one. In live ClickHouse, _SQL_FLAG_CONFIRM_PRECHECK (lines 402-414) filters on WHERE plz = {plz:String} AND era_bucket = {era_bucket:String} AND visit_id = {visit_id:String}.
- **Impact:** If a visit's PLZ or era bucket changes, live ClickHouse fails to find the previous vote (has_existing_vote=0) and inserts a new confirmation, double-counting the vote across two buckets. Fallback correctly relocates the vote. Live and fallback behave differently on the exact same input.
- **Recommendation:** Query visit_events by visit_id and rule_code without filtering on plz or era_bucket in visit_vote to identify previous dispositions across era or PLZ corrections.

#### R20.9 `[P2-MEDIUM]` Zensus 1km grid resolution in flag confirmation precheck diverges from D3 context query *(Contract & Architectural Inconsistency)*
- **Location:** `site-visit-copilot/app/adapters/clickhouse_store.py:127-173, 338-367`
- **Evidence:** In _SQL_D3_CONTEXT_SINGLE_CTE (lines 110-173), plz_match resolves plz_gitter_id_1km from ref_plz_de, and zensus_match matches on gitter_id_1km = target_gitter. In contrast, _SQL_FLAG_CONFIRM_PRECHECK (lines 338-367) completely omits ref_plz_de and matches ref_zensus2022_1km solely on WHERE plz = {plz:String}.
- **Impact:** In multi-grid PLZs or PLZs matching via 1km INSPIRE centroids, query_d3_context and record_flag_confirmation resolve different Zensus demographic rows, leading to different prior probabilities (compute_rule_prior) for the exact same visit and rule.
- **Recommendation:** Unify the Zensus CTE lookup between the context query and the precheck query so both resolve the identical 1km grid cell.

#### R20.10 `[P3-NIT]` Claimed mv_regional_risk_posterior SummingMergeTree flywheel is dead code bypassed by raw queries *(Architectural Fiction & Dead Code)*
- **Location:** `site-visit-copilot/app/adapters/clickhouse_store.py:240-270; site-visit-copilot/scripts/seed_d3_clickhouse.py:1973-1983`
- **Evidence:** README.md (line 58) and PROVENANCE.md (line 36) claim that 'visit_events -> mv_regional_risk_posterior (SummingMergeTree) updates live_confirmed_count and live_verified_count instantaneously (<2 ms)'. In reality, _SQL_D3_CONTEXT_SINGLE_CTE (lines 240-270) never queries regional_risk_posterior; it runs a full CTE deduplication group-by directly on visit_events. Furthermore, mv_regional_risk_posterior in scripts/seed_d3_clickhouse.py:1982 filters out flag_confirmation_override, making it incapable of handling vote flips.
- **Impact:** The materialized view and SummingMergeTree table showcased in documentation and architecture diagrams are dead code, while production queries execute an unindexed deduplicating subquery over visit_events.
- **Recommendation:** Either rewrite mv_regional_risk_posterior to correctly aggregate net deltas including overrides and actually query it, or update the architecture documentation to reflect reality.

---

### R21 — Roast 21: VisitStore Persistence & PII (`4.5/10`)

**Summary Roast:** VisitStore advertises itself as a zero-complexity crash-safe event-sourced store with PII redaction and bulletproof concurrency, but under senior engineering inspection it is a house of cards. First, it is not event-sourced at all: it has zero delta replay logic and literally dumps the entire monolithic 150KB ChecklistYView snapshot into every single event line in events.jsonl, causing quadratic disk explosion and memory bloat. Second, its PII redaction is skin-deep: it only inspects top-level dictionary keys, meaning customer dates of birth (grid.customer_dob), transcript quotes, signer names, and follow-up drafts leak in cleartext, while snapshot.json has redaction disabled by default. Third, if recovery ever runs from events.jsonl, it permanently poisons the working snapshot by overwriting the customer's street address with the literal string '[REDACTED]'. Fourth, on Windows, its 50ms os.replace retry loop will reliably choke on antivirus and search indexer locks, leaving half-committed events and poisoned idempotency ledgers in memory.

**Verified Strengths:**
- Defensive path traversal validation: validate_visit_id strictly enforces SAFE_VISIT_ID_RE (^[a-zA-Z0-9_-]{1,64}$) and confirms candidate paths remain strictly within base_dir.
- Robust binary-mode JSONL recovery in _read_events_file: skips malformed/corrupted lines gracefully without crashing the whole server or discarding valid lines.
- Clean cleanup of abandoned .snapshot.<uuid>.tmp files during startup recovery (_cleanup_stale_temps).
- Synchronous fsync guarantees on write-ahead event appending and atomic snapshot replacement, protecting against OS dirty page cache loss during hard power failures.

#### R21.1 `[P1-HIGH]` Canonical DOB and PII Facts Bypass Dict-Key Redaction and Persist in Cleartext *(Security / PII Leak)*
- **Location:** `site-visit-copilot/app/adapters/visit_store.py:280-292 (and app/security.py:81-91, 230-238)`
- **Evidence:** In app/security.py lines 81-91, PII_REDACT_KEYS is frozenset({'customer_dob', 'date_of_birth', 'street_address', 'customer_name', 'homeowner_name', 'phone', 'email'}). In app/security.py lines 230-238, redact_pii_dict only inspects if str(key).lower() in PII_REDACT_KEYS. But in app/contracts/ui_views.py lines 325-339 and app/pipeline/d2_ingest.py lines 1133-1145, canonical facts are structured as {'fact_id': '...', 'canonical_key': 'grid.customer_dob', 'value': '1975-04-01', 'normalized_value': '1975-04-01'}. Dict keys are 'canonical_key', 'value', and 'normalized_value'. None of these keys match PII_REDACT_KEYS.
- **Impact:** Customer date of birth (grid.customer_dob) and any canonical PII facts are completely skipped by redact_pii_dict, leaking unredacted customer birthdates directly into events.jsonl and snapshot.json in clear violation of GDPR and project PII claims.
- **Recommendation:** Update redact_pii_dict to inspect canonical fact dicts (e.g. check if canonical_key or key ends with .customer_dob, .dob, etc. or matches PII keys) and redact the corresponding value and normalized_value fields.
- **GitHub Context / Partial Overlap:** Issue #48 flags app/security.py:81-91 exact-key PII matching for logs, but does not cover CanonicalFactView {'canonical_key': ..., 'value': ...} entries persisted in VisitStore events/snapshots bypassing dict-key redaction entirely.

#### R21.2 `[P1-HIGH]` Default Configuration Leaves snapshot.json Completely Unredacted Despite README Claims *(Security / PII Leak)*
- **Location:** `site-visit-copilot/app/adapters/visit_store.py:195, 293-297 (and app/pipeline/orchestrator.py:428)`
- **Evidence:** In app/adapters/visit_store.py line 195, redact_snapshot_pii defaults to False: 'def __init__(..., redact_snapshot_pii: bool = False)'. In app/pipeline/orchestrator.py line 428, VisitStore is instantiated with 'redact_snapshot_pii=False'. Meanwhile, README.md line 102 claims 'atomic snapshot.json writes with automatic PII redaction (customer_name, customer_dob, street_address, email, phone)'.
- **Impact:** snapshot.json on disk stores raw unredacted street_address and customer details by default in production. The submission README's claim that snapshot.json automatically redacts PII is provably false.
- **Recommendation:** Either implement consistent PII masking for snapshots or accurately document that snapshot.json is the unredacted working document while events.jsonl is the redacted audit trail.
- **GitHub Context / Partial Overlap:** Issue #47 covers world-readable 0644 disk permissions and missing deletion for snapshot.json, not redact_snapshot_pii=False contradicting README claims.

#### R21.3 `[P1-HIGH]` Startup Self-Healing from events.jsonl Irreversibly Destroys Working Data with '[REDACTED]' *(Data Integrity / Silent Corruption)*
- **Location:** `site-visit-copilot/app/adapters/visit_store.py:715-738`
- **Evidence:** In app/adapters/visit_store.py lines 715-738: when snapshot.json is missing or corrupted and recovery uses event_snapshot from events.jsonl, needs_heal is set to True. The event snapshot was created with redact_event_pii=True (line 289), so street_address was scrubbed to '[REDACTED]'. During startup healing, lines 732-736 write chosen_snapshot back to snapshot.json: '_atomic_write_text(resolved / "snapshot.json", self._serialize_snapshot(chosen_snapshot))'.
- **Impact:** Replaying from events.jsonl irreversibly corrupts the live working model by writing the literal string '[REDACTED]' into street_address, permanently destroying customer addresses upon crash recovery.
- **Recommendation:** Do not use PII-redacted audit events as the authoritative state reconstruction mechanism, or maintain an unredacted recovery journal separate from external audit logs.

#### R21.4 `[P1-HIGH]` Atomic snapshot.json Writes on Windows Suffer From Inadequate 50ms Retry Window Under Antivirus/Search Locks *(Windows / OS Concurrency Bug)*
- **Location:** `site-visit-copilot/app/adapters/visit_store.py:43-44, 147-159`
- **Evidence:** In app/adapters/visit_store.py lines 43-44 and 147-159: _REPLACE_MAX_ATTEMPTS = 5 and _REPLACE_BASE_DELAY_SECONDS = 0.005. The retry loop sleeps 5ms, 10ms, 15ms, 20ms for a total maximum window of 50 ms. On Windows NTFS/ReFS, os.replace maps to MoveFileEx with MOVEFILE_REPLACE_EXISTING, which immediately fails with WinError 32 (ERROR_SHARING_VIOLATION) or WinError 5 (ERROR_ACCESS_DENIED) if another process (Windows Search Indexer, Windows Defender, or backup agent) holds a read handle without FILE_SHARE_DELETE.
- **Impact:** Desktop indexers and antivirus scanners hold file handles for 100-500ms on newly modified files in data/visits. A 50ms retry window causes transient PermissionErrors and crash-outs during live Windows demos.
- **Recommendation:** Increase retry attempts and backoff duration (e.g. 10 attempts with exponential backoff up to 500-1000ms total) and handle WinError 32/5 specifically.
- **GitHub Context / Partial Overlap:** Issue #51 covers state.json fsync/temp-name in orchestrator.py:544-547, not VisitStore's 50ms Windows os.replace retry window on snapshot.json.

#### R21.5 `[P1-HIGH]` Partial Failure in save_snapshot Leaves Stale In-Memory State and Poisoned Idempotency Ledger *(Data Integrity / Concurrency Bug)*
- **Location:** `site-visit-copilot/app/adapters/visit_store.py:464-478`
- **Evidence:** In app/adapters/visit_store.py lines 464-478: in save_snapshot(), _write_event_locked() is executed first, which appends to events.jsonl and commits the idempotency_key to self._idempotency_keys. Then _atomic_write_text() is called. If _atomic_write_text() fails with PermissionError, the function raises, skipping 'self._visits[safe_id] = persisted'. If the caller retries with the same idempotency_key (lines 434-444), VisitStore sees norm_key in seen_keys and returns existing (the stale un-updated snapshot).
- **Impact:** A transient write error permanently corrupts in-memory state: the idempotency key is recorded as processed, but the visit snapshot in memory remains stale. Any subsequent idempotent retry silently returns the stale state, dropping the user's edits permanently.
- **Recommendation:** Do not commit the idempotency key to self._idempotency_keys or self._idempotency_events in memory until AFTER both events.jsonl append AND _atomic_write_text have succeeded. Roll back or mark in-memory state dirty on snapshot write failure.
- **GitHub Context / Partial Overlap:** Issue #51 covers global Idempotency-Key scoping in orchestrator.py:828-832, not VisitStore.save_snapshot() partial failure poisoning in-memory idempotency state.

#### R21.6 `[P1-HIGH]` Pseudo Event-Sourcing: Zero Delta Replay Logic Strands Visits if Snapshots are Missing *(Architecture / Fake Claims)*
- **Location:** `site-visit-copilot/app/adapters/visit_store.py:598-650, 710-741`
- **Evidence:** In app/adapters/visit_store.py lines 598-650 and 710-741: _read_events_file() only extracts an embedded full snapshot from event.payload.get('snapshot'). If events were written via append_event() (which does not embed a snapshot) and snapshot.json is missing or corrupted, latest_snapshot is None. _recover_from_disk() does not execute any event-reduction logic (no replay of item_patched, flag_patched, d2_event). Chosen_snapshot remains None and the visit is omitted from self._visits.
- **Impact:** VisitStore is marketed as an 'event-sourced' store with 'write-ahead log events.jsonl durability & replay', but it has zero event-sourcing replay logic. If snapshot.json is lost, any events without full embedded snapshots are completely un-replayable, causing the visit to vanish from list_visits() and get_visit().
- **Recommendation:** Either implement a true event-reducer that applies item_patched and flag_patched events onto a baseline checklist, or remove misleading 'event-sourced' claims and document the design as snapshot-backed with an audit append log.

#### R21.7 `[P1-HIGH]` Quadratic Disk and RAM Bloat from Storing Monolithic 150KB Snapshots Inside Every Event *(Performance / Resource Exhaustion)*
- **Location:** `site-visit-copilot/app/adapters/visit_store.py:284-288, 321-334, 522-529`
- **Evidence:** In app/adapters/visit_store.py lines 284-288, 321-325, 460-471: every call to save_snapshot() dumps the ENTIRE ChecklistYView (~150 KB) and appends it to events.jsonl. Furthermore, in lines 326-334, every VisitEvent is permanently appended to self._events[visit_id] in RAM. When get_events() is called (lines 522-529), it executes [ev.model_copy(deep=True) for ev in events], cloning dozens of 150KB snapshots.
- **Impact:** Disk space grows quadratically: 100 edits on a visit write 15MB+ of redundant snapshot JSON to events.jsonl. In memory, RAM usage balloons linearly with every event because full snapshot dictionaries are never evicted or pruned. Startup recovery parses all lines into RAM on boot.
- **Recommendation:** Log state diffs/deltas in events.jsonl instead of embedding the entire ChecklistYView snapshot on every event. Implement log compaction and LRU memory caching for event history.

#### R21.8 `[P2-MEDIUM]` Free Text, Transcript Quotes, Signer Names, and Follow-Up Drafts Completely Bypass PII Redaction *(Security / PII Leak)*
- **Location:** `site-visit-copilot/app/security.py:81-91, 230-238`
- **Evidence:** In app/security.py lines 81-91 and 230-238, redact_pii_dict only matches exact dict keys. In app/contracts/ui_views.py lines 110, 373, 476, 492: ProvenanceBadge.quote ('The homeowner Herr Schmidt said call +491701234567'), ChecklistYView.homeowner_followup_draft, ItemPatchRequest.signer_name, ItemView.text_value, and FlagView.resolution_note all store arbitrary user-supplied text. None of these keys match PII_REDACT_KEYS.
- **Impact:** PII contained in transcript quotes, generated customer emails, signatures, and free-text item answers is never scrubbed. There is zero regex scanning for emails, phone numbers, or customer names in string values.
- **Recommendation:** Add regex-based PII scrubbers (matching German phone numbers, email addresses, and names) to sanitize free-text fields before logging to events.jsonl.
- **GitHub Context / Partial Overlap:** Issue #48 mentions app/security.py:81-91 exact-key matching for logs (overlapping on signer_name), but does not cover free-text PII in persisted VisitStore fields (quote, homeowner_followup_draft, text_value, resolution_note).

#### R21.9 `[P2-MEDIUM]` visit_lock (asyncio.Lock) and visit_sync_lock (threading.RLock) Are Completely Decoupled *(Concurrency Bug)*
- **Location:** `site-visit-copilot/app/adapters/visit_store.py:253-279`
- **Evidence:** In app/adapters/visit_store.py lines 253-279: visit_lock() creates and acquires an asyncio.Lock scoped to the running event loop. visit_sync_lock() and internal methods (save_snapshot, append_event) acquire self._get_thread_lock(safe_id) which is a threading.RLock. asyncio.Lock and threading.RLock do not block or coordinate with each other. In app/api/routes.py lines 362-373, 400, 430: routes acquire _per_visit_lock (asyncio.Lock) but then dispatch work to AnyIO worker threads via anyio.to_thread.run_sync().
- **Impact:** If a synchronous route or background threadpool job calls save_snapshot or visit_sync_lock, it will execute concurrently with an async handler holding visit_lock, defeating the cross-task update serialization claim.
- **Recommendation:** Use an async-compatible locking primitive that bridges threadpool execution, or ensure all critical sections exclusively serialize on the same underlying thread lock via run_in_threadpool.

#### R21.10 `[P2-MEDIUM]` Incomplete Recovery Leaves Ghost Visits Half-Initialized in Memory *(Data Integrity / Ghost State)*
- **Location:** `site-visit-copilot/app/adapters/visit_store.py:710-741`
- **Evidence:** In app/adapters/visit_store.py lines 710-741: during _recover_from_disk(), if snapshot.json is corrupt and events.jsonl contains only delta events without snapshots, file_snapshot is None and event_snapshot is None. Line 739 'elif not events:' evaluates to False because events list is non-empty. The loop skips setting self._visits[visit_id], but lines 697-709 ALREADY populated self._events[visit_id], self._next_seq[visit_id], and self._idempotency_keys[visit_id].
- **Impact:** The visit enters a ghost state: it exists in memory for events and idempotency, but get_visit() returns None and list_visits() excludes it. Subsequent attempts to create the visit can trigger unexpected behaviors or append duplicate sequence events.
- **Recommendation:** If a visit directory cannot reconstruct a valid snapshot, either mark it in stats.skipped_corrupt_dirs and clean up the in-memory keys, or synthesize a fallback baseline snapshot from the checklist template.

---

### R22 — Roast 22: Live Bridge, SSE Bus & Protocols (`3.5/10`)

**Summary Roast:** The adapter layer is an unintegrated facade with two catastrophic SSE bugs: (1) routes.py wraps the subscription generator in asyncio.wait_for, meaning the very first 15-second heartbeat timeout cancels and terminates the generator—killing every idle client connection; (2) heartbeat frames send 'id: hb-X', which overwrites the browser's Last-Event-ID, causing subsequent reconnects to fail int('hb-1') conversion and drop 100% of replayed events. To make matters worse, LiveCopilotBridge is a 447-line orphaned file that is never imported or tested, completely ignores Stage-2 Gemini structured synthesis from handoff.py, uses UUID mappings incompatible with live-copilot's default schema, fabricates fake transcript timestamps, and saves data to isolated in-memory stores that never reach the visit store or API.

**Verified Strengths:**
- InMemoryEventBus implements a clean thread-safe RLock and cross-thread dispatch via call_soon_threadsafe, allowing sync orchestrator workers and async FastAPI event loops to communicate cleanly.
- The Last-Event-ID monotonic sequence replay buffer in stub_ui_sse.py cleanly handles sequence gaps and duplicate prevention under normal integer IDs.
- LiveCopilotBridge includes defensiveness against blurry images (Laplacian variance normalization) and detects closed meter cabinet doors from both flags and free-text notes.

#### R22.1 `[P0-BLOCKER]` SSE Heartbeat Timeout Cancels Async Generator, Killing SSE Connections After 15s *(Silent Failure / Broken Functionality)*
- **Location:** `site-visit-copilot/app/api/routes.py:505-525 & site-visit-copilot/app/adapters/stub_ui_sse.py:198-218`
- **Evidence:** site-visit-copilot/app/api/routes.py:505-522:
try:
    event_id, event_payload = await asyncio.wait_for(
        subscription.__anext__(),
        timeout=heartbeat_seconds,
    )
except TimeoutError:
    ...
    yield _format_sse_frame(f"hb-{heartbeat_seq}", hb_payload)
except (StopAsyncIteration, asyncio.CancelledError):
    break

site-visit-copilot/app/adapters/stub_ui_sse.py:198-218:
try:
    while True:
        eid, ev = await queue.get()
        ...
        yield eid, ev
finally:
    with self._lock:
        subs = self._subscribers.get(visit_id)
        if subs is not None:
            subs.remove(sub)
- **Impact:** In Python asyncio, when asyncio.wait_for times out, it cancels the inner __anext__() task. This injects asyncio.CancelledError into subscribe_with_ids at 'await queue.get()', executing the generator's finally block which removes the subscriber and terminates the generator. routes.py catches TimeoutError, emits one heartbeat frame, and loops back to __anext__(), which immediately raises StopAsyncIteration. As a result, ANY idle SSE stream disconnects and terminates after exactly 15 seconds instead of staying alive.
- **Recommendation:** Never wrap an async generator's __anext__() in asyncio.wait_for if you intend to continue consuming it. Instead, manage keepalives inside the generator or race a separate heartbeat timer task without cancelling the generator coroutine. Also, emit SSE comments (': keepalive\n\n') rather than data frames with 'id:' attributes.
- **GitHub Context / Partial Overlap:** Issue #51 only tracks missing SSE subscriber limits and 0.5s heartbeat floor, not asyncio.wait_for(__anext__()) cancelling the SSE generator after 15s.

#### R22.2 `[P0-BLOCKER]` Heartbeat 'id: hb-X' Corrupts Browser Last-Event-ID, Completely Breaking SSE Replay on Reconnect *(Contract Mismatch / Bug)*
- **Location:** `site-visit-copilot/app/api/routes.py:519 & site-visit-copilot/app/adapters/stub_ui_sse.py:137-148`
- **Evidence:** site-visit-copilot/app/api/routes.py:519:
yield _format_sse_frame(f"hb-{heartbeat_seq}", hb_payload)

site-visit-copilot/app/adapters/stub_ui_sse.py:137-148:
for idx, (eid, _) in enumerate(buffered):
    if eid == cursor:
        return buffered[idx + 1 :]
try:
    cursor_seq = int(cursor)
except ValueError:
    return []
- **Impact:** Per the W3C SSE standard, when an SSE frame contains an 'id:' field, the browser updates its Last-Event-ID header to that value. When a client drops and reconnects after a heartbeat, it sends 'Last-Event-ID: hb-1'. In get_replay_events(), 'hb-1' never matches the replay buffer's integer IDs ('1', '2', ...), falls through to int('hb-1'), raises ValueError, and returns []! All buffered missed events are dropped and never replayed to the reconnecting browser.
- **Recommendation:** Do not send 'id: hb-X' in keepalive frames. Keepalives should either be formatted as standard SSE comments (': keepalive\n\n') which do not touch Last-Event-ID, or share the monotonic sequence space of the visit event bus.

#### R22.3 `[P1-HIGH]` Silent Event Eviction on Slow Consumers Without Backpressure Notification or Metrics *(Silent Failure / Data Loss)*
- **Location:** `site-visit-copilot/app/adapters/stub_ui_sse.py:54-68`
- **Evidence:** site-visit-copilot/app/adapters/stub_ui_sse.py:54-68:
@staticmethod
def _enqueue_nowait(
    queue: asyncio.Queue[tuple[str, SSEEventPayload]],
    item: tuple[str, SSEEventPayload],
) -> None:
    if queue.full():
        try:
            queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
    try:
        queue.put_nowait(item)
    except asyncio.QueueFull:
        pass
- **Impact:** When a subscriber has a slow connection (e.g. basement mobile connection or slow browser rendering) and the queue fills (DEFAULT_QUEUE_MAXSIZE=256), _enqueue_nowait silently discards older events without logging any warning, incrementing a dropped-events metric, or yielding an event-dropped notification to the client. The client UI silently misses state updates. Furthermore, DEFAULT_MAX_REPLAY is 100 while queue is 256, meaning up to 156 discarded events cannot even be recovered via replay buffer.
- **Recommendation:** Log a warning on queue overflow, track an overflow counter, and either push an explicit 'stream_overflow' marker event to the client or size replay buffers appropriately and signal the client to trigger a full state refresh.

#### R22.4 `[P1-HIGH]` LiveCopilotBridge Completely Ignores Stage-2 Gemini Structured Synthesis from handoff.py *(Integration Mismatch / Domain Inaccuracy)*
- **Location:** `site-visit-copilot/app/adapters/live_copilot_bridge.py:140-160 & live-copilot/reonic_copilot/handoff.py:127-169`
- **Evidence:** live-copilot/reonic_copilot/handoff.py:127, 169:
return {"mode": "live_tools_deterministic", "visit": visit.model_dump()}
return {"mode": f"gemini_structured:{model}", "visit": parsed.model_dump()}

site-visit-copilot/app/adapters/live_copilot_bridge.py:140-160:
def translate_bundle(
    self,
    visit_id: str,
    bundle: dict[str, Any],
) -> list[D2EventEnvelope]:
    ...
    # Reads only bundle.get("photos"), bundle.get("observations"), bundle.get("flags"), bundle.get("transcript")
- **Impact:** live-copilot's Stage-2 Gemini post-visit handoff (handoff.py) produces a rich SynthesizedVisit with 'filled_fields', 'routed_photos', 'flags', 'missing_required_items', and 'recommended_followup_message'. LiveCopilotBridge completely ignores bundle['synthesis'] and bundle['visit']. All post-visit synthesis performed by gemini-2.5-flash with structured outputs is discarded, forcing the downstream pipeline to fall back to ungrounded raw observation dicts.
- **Recommendation:** Update translate_bundle to check for bundle['synthesis']['visit'] and map GroundedField, RoutedPhoto, and SynthesizedFlag directly into D2EventEnvelopes before falling back to raw session artifacts.

#### R22.5 `[P1-HIGH]` Schema Key Mismatch: LiveCopilotBridge Uses UUID Map Incompatible with live-copilot Slugs *(Contract Mismatch / Domain Inaccuracy)*
- **Location:** `site-visit-copilot/app/adapters/live_copilot_bridge.py:31-50, 167-168, 284-287`
- **Evidence:** site-visit-copilot/app/adapters/live_copilot_bridge.py:31-46:
raw = json.loads(_MAPPING_PATH.read_text(encoding="utf-8"))
item_to_key = {str(entry["item_id"]): str(entry["canonical_key"]) for entry in raw.get("items", [])}
slot_to_part = {str(slot["slot_key"]): str(slot["part_id"]) for slot in raw.get("image_slots", [])}

live-copilot/reonic_copilot/schema_prompt.py:83-100:
"id": "photo_meter_cabinet_open"
"id": "meter_cabinet_compliant"
"id": "photo_hak"
"id": "sls_switch_installed"
- **Impact:** reonic_h360_offer_en.json indexes item_id using UUIDs (e.g. '3f99f655-a4fe-4fc8-87d0-411c9d5083c7') and slot_key as 'slot.pv_...'. However, live-copilot's DEFAULT_REONIC_SCHEMA uses human-readable slugs ('photo_meter_cabinet_open', 'meter_cabinet_compliant', 'sls_switch_installed'). Because none of these exist in _ITEM_ID_TO_CANONICAL or _SLOT_KEY_TO_PART_ID, the lookups fail silently, and fallback keys are not present in CANONICAL_KEY_ALIASES, leading to failed or unmapped facts in D2Ingestor.
- **Recommendation:** Add explicit alias mapping between live-copilot's DEFAULT_REONIC_SCHEMA slug identifiers and the canonical keys / UUIDs in reonic_h360_offer_en.json.
- **GitHub Context / Partial Overlap:** Uncommitted local diff adds 9 slot_to_part aliases in live_copilot_bridge.py, but is not on origin/main d176b59 and does not fix item_to_key slug-vs-UUID mismatch.

#### R22.6 `[P1-HIGH]` EventBusProtocol Contract Ignored: Orchestrator Tight-Coupled to InMemoryEventBus.publish_sync *(Architecture / Contract Mismatch)*
- **Location:** `site-visit-copilot/app/adapters/protocols.py:96-105 & site-visit-copilot/app/pipeline/orchestrator.py:413, 889`
- **Evidence:** site-visit-copilot/app/adapters/protocols.py:96-105:
@runtime_checkable
class EventBusProtocol(Protocol):
    async def publish(self, event: SSEEventPayload) -> None: ...
    def subscribe(self, visit_id: str) -> AsyncIterator[SSEEventPayload]: ...

site-visit-copilot/app/pipeline/orchestrator.py:413, 889, 1246:
event_bus: InMemoryEventBus | None = None
self.event_bus.publish_sync(
...
site-visit-copilot/app/api/routes.py:494:
subscription = pipeline.event_bus.subscribe_with_ids(...)
- **Impact:** Even though EventBusProtocol is defined in protocols.py, VisitPipeline explicitly types event_bus as InMemoryEventBus and calls publish_sync() in 7 places (lines 889, 1246, 1374, 1384, 1766, 1879, 1891). Furthermore, routes.py calls subscribe_with_ids(), which is not in EventBusProtocol. Any plug-in adapter implementing EventBusProtocol (e.g. Redis/NATS pub/sub) will fail type checks and crash with AttributeError at runtime.
- **Recommendation:** Align EventBusProtocol with actual usage by specifying publish_sync and subscribe_with_ids in the protocol, and annotate VisitPipeline.event_bus with EventBusProtocol instead of the concrete InMemoryEventBus class.

#### R22.7 `[P1-HIGH]` LiveCopilotBridge Is Completely Orphaned and Ingests into Disconnected In-Memory Stores *(Architecture / Dead Code)*
- **Location:** `site-visit-copilot/app/adapters/live_copilot_bridge.py:128-136, 413-447 & site-visit-copilot/app/adapters/__init__.py:1-13`
- **Evidence:** site-visit-copilot/app/adapters/live_copilot_bridge.py:128-135, 415-416:
def _get_store(self, visit_id: str) -> CanonicalFactStore:
    ...
    store = CanonicalFactStore()
    self._stores[visit_id] = store
    return store
...
store = self._get_store(envelope.visit_id)
accepted, deduped, touched = self._ingestor.ingest_envelopes([envelope], store)

site-visit-copilot/app/adapters/__init__.py:1-13:
# Does not export LiveCopilotBridge
- **Impact:** LiveCopilotBridge is never imported, exported, or instantiated anywhere in site-visit-copilot (or live-copilot). When its ingest methods are called, it stores facts into a private dictionary of in-memory CanonicalFactStore instances completely isolated from VisitPipeline's VisitStore, events.jsonl, and snapshot.json. Ingested facts never reach the UI, the REST API, or Reonic export.
- **Recommendation:** Export LiveCopilotBridge in app/adapters/__init__.py and wire it into VisitPipeline/routes so that ingested D2EventEnvelopes are processed through pipeline.sync_events and persisted to the authoritative VisitStore.
- **GitHub Context / Partial Overlap:** Uncommitted local diff adds POST /visits/{visit_id}/live-bundle -> pipeline.ingest_live_bundle, but origin/main d176b59 still leaves LiveCopilotBridge orphaned.

#### R22.8 `[P2-MEDIUM]` Synchronous Blocking LLM Ingest Inside Async Adapter Methods Blocks Event Loop *(Performance / Concurrency)*
- **Location:** `site-visit-copilot/app/adapters/live_copilot_bridge.py:413-447`
- **Evidence:** site-visit-copilot/app/adapters/live_copilot_bridge.py:413-434:
async def ingest_event(self, envelope: D2EventEnvelope) -> dict[str, Any]:
    store = self._get_store(envelope.visit_id)
    accepted, deduped, touched = self._ingestor.ingest_envelopes([envelope], store)
    ...
async def ingest_batch(...) -> list[dict[str, Any]]:
    accepted, deduped, touched = self._ingestor.ingest_envelopes(envelopes, store)
- **Impact:** Both ingest_event and ingest_batch are declared as async def, but call self._ingestor.ingest_envelopes() synchronously on the event loop. With ingest_envelopes defaulting to use_llm=True, processing transcript_chunks or voice_notes blocks the entire FastAPI asyncio loop during synchronous LLM network calls or regex parsing, freezing all concurrent requests. In addition, touched_canonical_keys returns the union for all envelopes rather than per-envelope keys.
- **Recommendation:** Offload blocking ingest calls using anyio.to_thread.run_sync, pass use_llm explicitly, and compute per-envelope touched_keys rather than returning the entire batch union.

#### R22.9 `[P2-MEDIUM]` Unbounded Monotonic Memory Leak in InMemoryEventBus Replay Buffers *(Resource Leak)*
- **Location:** `site-visit-copilot/app/adapters/stub_ui_sse.py:49-51, 71-83, 161-170`
- **Evidence:** site-visit-copilot/app/adapters/stub_ui_sse.py:49-51, 71-83:
self._seq_by_visit: dict[str, int] = {}
self._replay_by_visit: dict[str, deque[tuple[str, SSEEventPayload]]] = {}
...
with self._lock:
    ...
    buf = self._replay_by_visit.get(visit_id)
    if buf is None:
        buf = deque(maxlen=self._max_replay)
        self._replay_by_visit[visit_id] = buf
    buf.append(entry)
- **Impact:** InMemoryEventBus accumulates deques of up to 100 SSEEventPayload objects and sequence counters for every visit_id ever published. The clear() method is never invoked anywhere in the codebase. In a production or hackathon environment with many visits, memory grows monotonically without any LRU eviction or TTL cleanup.
- **Recommendation:** Implement an LRU or time-based eviction for _replay_by_visit and _seq_by_visit, or tie event bus cleanup to visit lifecycle closure in VisitPipeline.
- **GitHub Context / Partial Overlap:** Issue #51 tracks unbounded concurrent SSE subscribers, not monotonic unbounded growth of per-visit _replay_by_visit and _seq_by_visit dicts.

#### R22.10 `[P2-MEDIUM]` LiveCopilotBridge Discards Observation Evidence, Flag Severity, and Fabricates Timestamps *(Data Loss / Domain Inaccuracy)*
- **Location:** `site-visit-copilot/app/adapters/live_copilot_bridge.py:218-225, 289-300, 373-375`
- **Evidence:** site-visit-copilot/app/adapters/live_copilot_bridge.py:218-225, 293, 373-374:
# Observations: evidence dropped
obs_payload = VisionObservationPayload(..., extracted_facts={canonical_key: raw_obs.get("value")})
# Flags: severity and details dropped
for flg in photo_flags:
    title = str(flg.get("title") or flg.get("kind") or "").strip()
    if title and title not in hazards: hazards.append(title)
# Transcript: ts ignored, fabricated 5s steps
raw_time = turn.get("time_seconds", turn.get("timeSeconds"))
time_seconds = float(raw_time) if raw_time is not None else float(idx * 5)
- **Impact:** live-copilot's observations table stores 'evidence: str' (exact spoken quote or visual cue), flags table stores 'severity' and 'details', and events table stores unix epoch 'ts'. LiveCopilotBridge completely discards observation evidence and flag severity, and fabricates fake 5-second transcript intervals (0s, 5s, 10s...) because events table has no 'time_seconds' column. Audit grounding and timeline accuracy are destroyed.
- **Recommendation:** Preserve observation evidence, flag severity, and compute relative time_seconds from live-copilot's actual unix timestamps (events.ts - session.started_at).

---

### R23 — Roast 23: ClickHouse Bootstrap & Seed Scripts (`5.8/10`)

**Summary Roast:** The ClickHouse bootstrapping and seeding suite is an ambitious, domain-rich architecture that falters on live operational cohesion. While the German statutory rules, acoustic heat pump archetypes, and EPSG:3035 LAEA projections demonstrate exceptional domain knowledge, the integration has serious gaps: `ch_bootstrap.py` provisions ClickHouse and validates `SELECT 1` but never creates tables or seeds data, causing an immediate, silent fallback to offline mode during first-time onboarding. Furthermore, the centerpiece 'Live Empirical-Bayes Flywheel' table (`regional_risk_posterior`) and its Materialized View are dead code, bypassed entirely by `clickhouse_store.py` because `SummingMergeTree` cannot decrement votes when planners correct or flip flags. Add unconditional `0.0.0.0/0` public internet access, silent password rotations, and unreleased model names on the eval leaderboard, and you have an impressive system that needs hardening before it is demo-proof.

**Verified Strengths:**
- Meticulous modeling of 22 binding German statutory norms (TRGS 519, VDE-AR-N 4100, EnWG §14a, EEG §9, TA Lärm, DIN EN 378) with realistic cost deltas and delays.
- Accurate technical data for 8 German heat pump acoustic archetypes (Viessmann, Vaillant, Bosch, Stiebel Eltron, Buderus, Daikin, Wolf, NIBE) including LwA day/night sound levels and modern refrigerants (R290, R454C).
- Pure Python mathematical projection from WGS84 coordinates to INSPIRE EPSG:3035 1 km LAEA grid IDs without external GIS dependencies.
- Zero 'CREATE DICTIONARY' statements used throughout DDL, preventing compatibility failures on ClickHouse Cloud serverless tiers.
- Compact offline fallback JSON (<150 KB) generation ensures 100% API parity even when disconnected from live ClickHouse.

#### R23.1 `[P0-BLOCKER]` ch_bootstrap.py does not create tables or seed data, causing silent fallback trip on first query *(Architecture / Reliability)*
- **Location:** `site-visit-copilot\scripts\ch_bootstrap.py:274-389`
- **Evidence:** def bootstrap() -> int:
...
    warmup_select_one(host=host, port=8443, user="default", secret=sql_secret)
    print("[ch_bootstrap] ClickHouse Cloud bootstrap complete.")
    return 0
- **Impact:** When a judge or developer follows the onboarding steps and runs `ch_bootstrap.py`, ClickHouse Cloud reports 'healthy' because `SELECT 1` succeeds. However, zero tables or MVs are created. Upon launching the backend, `_try_connect_cloud()` succeeds on `SELECT 1`, but the very first query to `ref_plz_de` throws a missing table error, immediately tripping the circuit breaker (`_trip_circuit_locked()`) and silently downgrading the entire demo to offline `InMemorySeedFallback` with no error displayed in the UI.
- **Recommendation:** Invoke `seed_clickhouse(target='cloud', ...)` at the conclusion of `ch_bootstrap.py`, or verify table existence before terminating bootstrap.
- **GitHub Context / Partial Overlap:** Issue #42 only tracks 0.0.0.0/0 IP access and .env rewrite in ch_bootstrap.py, not missing DDL/seeding.

#### R23.2 `[P1-HIGH]` Materialized View mv_regional_risk_posterior is a dead zombie view bypassed by clickhouse_store.py *(Data Flow / Architecture)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:1960-1983; site-visit-copilot\app\adapters\clickhouse_store.py:240-262, 1974-1982`
- **Evidence:** -- seed_d3_clickhouse.py:1973-1983:
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_regional_risk_posterior
TO regional_risk_posterior
AS SELECT plz, era_bucket, rule_code, toUInt64(confirmed) AS live_confirmed_count, toUInt64(1) AS live_verified_count
FROM visit_events
WHERE event_type = 'flag_confirmation' AND provenance_type = 'live_verified_visit'

-- clickhouse_store.py:1974 & 240-254:
if has_existing_vote:
    vote_flipped = True
    event_type = "flag_confirmation_override"
...
posteriors_dedup AS (
    SELECT toString(rule_code) AS rule_code_str, if(visit_id != '', visit_id, event_id) AS dedup_visit_id,
           argMax(confirmed, (event_ts, event_id)) AS latest_confirmed
    FROM visit_events ...
- **Impact:** The live empirical-Bayes flywheel table `regional_risk_posterior` and its Materialized View are dead/zombie code. Because `SummingMergeTree` cannot decrement counts upon planner corrections or vote flips, `clickhouse_store.py` circumvents the MV by tagging overrides with `flag_confirmation_override` and running raw `argMax` CTEs over `visit_events`. `regional_risk_posterior` is never queried anywhere in `clickhouse_store.py`, accumulating incorrect, non-deduplicated sums while the documentation claims it powers real-time empirical Bayes.
- **Recommendation:** Either replace `regional_risk_posterior` with a `ReplacingMergeTree` or formalize `visit_events` + `argMax` as the canonical view and remove the misleading unused `SummingMergeTree` MV.

#### R23.3 `[P1-HIGH]` MergeTree reference tables lack unique constraints and queries lack DISTINCT, risking duplicate rules *(Idempotency / Query Correctness)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:1816-1851; site-visit-copilot\app\adapters\clickhouse_store.py:456-488`
- **Evidence:** -- seed_d3_clickhouse.py:1816-1836:
CREATE TABLE IF NOT EXISTS ref_statutory_rules_de ( ... ) ENGINE = MergeTree ORDER BY (rule_code)

-- clickhouse_store.py:455-474:
_SQL_STATUTORY_RULES = """
SELECT toString(rule_code) AS rule_code, ... FROM ref_statutory_rules_de ORDER BY rule_code ASC
"""
- **Impact:** In ClickHouse, `MergeTree` tables with `ORDER BY` do not enforce uniqueness. If a seeding step fails mid-batch and is retried without a complete truncate, or if records are inserted concurrently, duplicate rows accumulate. Because `_SQL_STATUTORY_RULES` and `_SQL_HP_ARCHETYPES` perform simple `SELECT ... FROM table` queries without `DISTINCT` or `GROUP BY`, duplicate rules and heat pumps are passed directly into the D3 compiler and Gemini prompt payload, multiplying API costs and confusing the adjudicator.
- **Recommendation:** Use `ReplacingMergeTree` for reference tables or add `DISTINCT` / `GROUP BY rule_code` to reference queries in `clickhouse_store.py`.

#### R23.5 `[P2-MEDIUM]` SummingMergeTree eval_leaderboard_state doubles metrics on re-seed if eval_runs is truncated independently *(Idempotency / State Corruption)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:2278-2283`
- **Evidence:** existing_evals = int(client.query("SELECT count() FROM eval_runs").result_rows[0][0])
if existing_evals == 0:
    _insert_dicts(client, "eval_runs", eval_runs)
    print(f"[seed_d3] Seeded initial eval_runs baseline: {len(eval_runs)} rows")
- **Impact:** `eval_leaderboard_state` is a `SummingMergeTree` populated via `mv_eval_leaderboard` on `eval_runs` inserts. If `eval_runs` is emptied or dropped without also truncating `eval_leaderboard_state`, re-running `seed_d3_clickhouse.py` sees `count() == 0`, re-inserts `eval_runs`, and triggers the materialized view again. This permanently doubles all run counts, latencies, and costs on the leaderboard.
- **Recommendation:** Check both `eval_runs` and `eval_leaderboard_state` counts, or truncate `eval_leaderboard_state` synchronously before seeding initial baseline runs.

#### R23.6 `[P2-MEDIUM]` ClickHouseStore lacks any insert/logging method for eval_runs, freezing leaderboard to seed state *(Missing Implementation / Dead Feature)*
- **Location:** `site-visit-copilot\app\adapters\clickhouse_store.py:1896-2358`
- **Evidence:** # clickhouse_store.py only implements:
# record_flag_confirmation / log_decision_event / query_context / get_eval_summary
# There is NO log_eval_run or record_eval_run method anywhere in ClickHouseStore.
- **Impact:** While `seed_d3_clickhouse.py` defines `eval_runs`, `eval_leaderboard_state`, and `mv_eval_leaderboard`, `clickhouse_store.py` provides no write path for eval runs. Any evaluation runs executed via the UI or CLI are never persisted to ClickHouse; the ClickHouse leaderboard remains permanently frozen with the 3 hardcoded seed rows.
- **Recommendation:** Implement `log_eval_run()` in `ClickHouseStore` with `client.insert(table='eval_runs', ...)` so evaluation runs dynamically update `eval_leaderboard_state`.

#### R23.7 `[P2-MEDIUM]` Default fallback VNB profile SNB931245678901 is unreachable via ClickHouse SQL CTE join *(Data Quality / Domain Model)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:1150-1158; site-visit-copilot\app\adapters\clickhouse_store.py:233-238`
- **Evidence:** -- seed_d3_clickhouse.py:1150-1157:
{
    "vnb_mastr_id": "SNB931245678901",
    "vnb_name": "ENERGIE Region",
    "tab_edition": "TAB-2023-DE", ...
    "notes": "Default fallback regional VNB profile for unmapped German PLZs.",
}

-- clickhouse_store.py:233-237:
FROM ref_vnb_tab_profiles
WHERE vnb_mastr_id = coalesce(
    nullIf(toString((SELECT m_vnb_mastr_id FROM mastr_match LIMIT 1)), ''),
    ''
)
- **Impact:** When an installer enters a PLZ not present in `ref_plz_mastr_context`, `m_vnb_mastr_id` evaluates to empty string `''`. The SQL CTE then queries `WHERE vnb_mastr_id = ''`, returning zero rows. The seeded fallback profile `"SNB931245678901"` is completely unreachable in ClickHouse SQL, rendering the seeded fallback profile useless in the database.
- **Recommendation:** Update the CTE condition in `clickhouse_store.py`: `WHERE vnb_mastr_id = coalesce(nullIf(...), 'SNB931245678901')`.

#### R23.8 `[P2-MEDIUM]` Baseline eval leaderboard seeds unreleased/fictional model names (gemini-3.8-flash, gemini-4-neon) *(Demo Reliability / Credibility)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:1680-1723`
- **Evidence:** eval_runs = [
    {
        "run_id": "seed-eval-decision1-01", ..., "model_name": "gemini-decision-1",
    },
    {
        "run_id": "seed-eval-flash-01", ..., "model_name": "gemini-3.8-flash",
    },
    {
        "run_id": "seed-eval-neon-01", ..., "model_name": "gemini-4-neon",
    },
]
- **Impact:** The baseline evaluation seed displays fabricated model benchmarks for non-existent models (`gemini-3.8-flash` and `gemini-4-neon`) with synthetic latencies and costs. During a hackathon jury demo or technical code inspection, displaying unreleased/invented Google model identifiers damages technical credibility.
- **Recommendation:** Replace synthetic model names with official Gemini models (e.g., `gemini-2.5-flash`, `gemini-2.5-pro`, or `gemini-1.5-flash`) or clearly label them as synthetic mocks.

#### R23.9 `[P2-MEDIUM]` Zensus 1km live downloader hardcodes uniform heating shares for all German cells *(Data Integrity / Domain Accuracy)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:1654-1666`
- **Evidence:** by_gitter[gid] = {
    "gitter_id_1km": gid,
    "plz": plz_by_gitter[gid],
    "building_count": total,
    **{f"share_{k}": v for k, v in shares.items()},
    "dominant_era_bucket": dom,
    "share_gas": 0.48,
    "share_oil": 0.22,
    "share_hp": 0.06,
    "share_district": 0.14,
    "share_sfh": 0.58,
}
- **Impact:** When `--download-zensus` is executed to ingest live Destatis Zensus 2022 1km cells, the downloader only parses the building construction year CSV (`Gebaeude_Baujahr`). It hardcodes uniform national averages (`gas: 0.48`, `oil: 0.22`, `hp: 0.06`, `district: 0.14`, `sfh: 0.58`) across every single 1km cell in Germany. This invalidates claims of hyper-local spatial priors for heat pump and gas heating distribution.
- **Recommendation:** Either download the matching Zensus 2022 `Heizungsart` (heating type) 1km CSV archive or document that heating shares are national defaults when downloading external Zensus data.
- **GitHub Context / Partial Overlap:** Issue #51 only flags seed_d3_clickhouse.py downloading a ZIP without a size cap, not hardcoding uniform heating shares across all German cells.

#### R23.10 `[P2-MEDIUM]` ch_bootstrap.py silently rotates Cloud service SQL password if CLICKHOUSE_PASSWORD is unset *(Operational Safety)*
- **Location:** `site-visit-copilot\scripts\ch_bootstrap.py:209-242, 366-368`
- **Evidence:** sql_secret = created_secret or env.get("CLICKHOUSE_PASSWORD", "").strip()
if not sql_secret:
    sql_secret = rotate_or_mint_password(client, org_id, service_id)
- **Impact:** If `CLICKHOUSE_PASSWORD` is missing or commented out in `.env`, `ch_bootstrap.py` executes a live password rotation on the ClickHouse Cloud service without confirmation. If multiple developers or automated test jobs are sharing the same instance, all active connections and peer sessions are abruptly invalidated with 401 Unauthorized errors.
- **Recommendation:** Prompt before rotating an existing service password, or provide an explicit `--rotate-password` CLI argument rather than rotating automatically.
- **GitHub Context / Partial Overlap:** Issue #42 covers 0.0.0.0/0 ingress and .env permissions in ch_bootstrap.py, not silent password rotation when CLICKHOUSE_PASSWORD is unset.

---

### R24 — Roast 24: Open-Data Seed & Provenance (`5.5/10`)

**Summary Roast:** The open-data and provenance documentation talks a magnificent game about 'honest Empirical-Bayes transparency', Destatis Zensus 2022 1km grids, and BNetzA MaStR pipelines, but scratch the surface and it's synthetic Potemkin data all the way down. The live Zensus downloader discards 100% of the downloaded 1km grid archive when run alone (due to an inverted PLZ grid-id filter) and replaces real heating-fuel census data with hardcoded 48% gas / 22% oil constants. The MaStR refresh ignores 25 out of 30 PLZs and completely skips battery and balcony counts. Top-18 DSO profiles include a made-up utility called 'ENERGIE Region' (SNB931245678901), and the bundled eval seed features benchmarks for fictional AI models like 'gemini-4-neon'. Most ironically, the repository's own end-to-end demo script (e2e_check.py) uses PLZ 68159 (Mannheim), which is absent from the 30 built-in PLZs, silently falling back to a generic village in Thuringia while still brazenly stamping the output with 'provenance_label: zensus_prior_bootstrap'.

**Verified Strengths:**
- Clean, comprehensive, and legally robust exclusion of AGPL packages (e.g. open-mastr) and OSM/Google Maps ToS caching violations in PROVENANCE.md section 2.
- Accurate and elegant pure-Python implementation of GRS80/LAEA WGS84 -> INSPIRE EPSG:3035 1 km grid conversion (latlon_to_gitter_id_1km) without heavy GIS dependencies (GDAL/pyproj).
- Compact, zero-network fallback architecture (fallback_demo_plzs.json at ~53 KB) with write-through in-memory synchronization, guaranteeing demo uptime if ClickHouse Cloud is unreachable.
- Well-curated German statutory standards inventory (VDE-AR-N 4100, TRGS 519, §14a EnWG, TA Lärm, DIN EN 378) with genuine technical parameters (sound power LwA, refrigerant classes).

#### R24.1 `[P0-BLOCKER]` download_zensus_1km skips 100% of new cells when run alone and hardcodes synthetic heating-fuel constants *(Data Ingestion / Logic Bug)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:1606-1664`
- **Evidence:** site-visit-copilot\scripts\seed_d3_clickhouse.py:1606:
plz_by_gitter: dict[str, str] = {row["gitter_id_1km"]: row["plz"] for row in plz_rows}
...
site-visit-copilot\scripts\seed_d3_clickhouse.py:1620:
if not gid or gid in by_gitter or gid not in plz_by_gitter:
    continue
...
site-visit-copilot\scripts\seed_d3_clickhouse.py:1660-1664:
"share_gas": 0.48,
"share_oil": 0.22,
"share_hp": 0.06,
"share_district": 0.14,
"share_sfh": 0.58,
- **Impact:** Running `--download-zensus` alone yields exactly 0 new cells (added=0), wasting bandwidth on a 30 MB archive. Even if run with `--download-geonames`, it caps at ~8,300 cells out of >350,000 in Germany (<2.5% coverage). Furthermore, heating-fuel and SFH shares are 100% synthetic constants across all cells because the download script only fetches the construction year archive (`Zensus2022_Gebaeude_Baujahr_1km-Gitter.zip`) and never downloads or joins the Destatis heating fuel grid (`Heizungsart`). This directly contradicts PROVENANCE.md's '100% DE' claim.
- **Recommendation:** Perform a proper spatial / nearest-neighbor join between GeoNames PLZ coordinates and Destatis 1 km grid cells rather than requiring an exact LAEA cell collision with a single centroid. Ingest both Destatis Baujahr and Heizungsart CSVs rather than hardcoding flat heating percentages (0.48/0.22/0.06). Revise PROVENANCE.md to accurately state that full national census coverage requires multi-table ETL.
- **GitHub Context / Partial Overlap:** Issue #51 only flags missing ZIP size cap in seed_d3_clickhouse.py, not the plz_by_gitter filter skipping 100% of new cells or hardcoded fuel shares.

#### R24.2 `[P1-HIGH]` Demo PLZ 68159 (Lindenweg) misses built-in seed and misattributes generic fallback data to Zensus 2022 *(Demo Reliability / Provenance Integrity)*
- **Location:** `site-visit-copilot\scripts\e2e_check.py:101-106 and site-visit-copilot\app\adapters\clickhouse_store.py:674-746, 922-1007`
- **Evidence:** site-visit-copilot\scripts\e2e_check.py:101-106:
view = post_json(base, "/api/visits", {
    "postal_code": "68159",
    "construction_year": year,
    "project_scope": ["pv", "battery", "heat_pump"],
    "visit_label": expected.get("visit_id", args.visit.name),
})
...
site-visit-copilot\app\adapters\clickhouse_store.py:674-683, 735-746:
def _default_plz_info(plz: str) -> dict[str, Any]:
    lat, lon = 51.1657, 10.4515
    return {"plz": plz, "city": "Deutschland", "bundesland": "Deutschland", ...}
...
site-visit-copilot\app\adapters\clickhouse_store.py:998-1007:
provenance = ("live_verified_visit" if live_verified > 0 else "zensus_prior_bootstrap")
- **Impact:** The flagship Lindenweg demo scenario (used in e2e_check.py) evaluates Mannheim PLZ 68159, which is not in the 30 priority PLZs. It silently falls back to Niederdorla coordinates in Thuringia (51.1657, 10.4515), fictional utility 'ENERGIE Region', and dummy building counts (850). Worse, it stamps this fallback as 'provenance_label: zensus_prior_bootstrap'. If a judge asks why Mannheim is placed in Thuringia serviced by 'ENERGIE Region', the provenance narrative crumbles.
- **Recommendation:** Add Mannheim (68159) to _PRIORITY_PLZ_SPECS in seed_d3_clickhouse.py with genuine coordinates, MVV Netze DSO mapping, and Zensus distributions. If a PLZ hits fallback defaults, explicitly emit 'provenance_label: unmapped_fallback' rather than falsely claiming 'zensus_prior_bootstrap'.

#### R24.3 `[P1-HIGH]` Fictitious DSO 'ENERGIE Region' (SNB931245678901) falsely attributed to official BNetzA MaStR open data *(Compliance & Provenance Accuracy)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:1150-1158 and site-visit-copilot\data_seed\PROVENANCE.md:16`
- **Evidence:** site-visit-copilot\scripts\seed_d3_clickhouse.py:1150-1158:
{
    "vnb_mastr_id": "SNB931245678901",
    "vnb_name": "ENERGIE Region",
    "tab_edition": "TAB-2023-DE",
    "preferred_control_box": "BOTH",
    "apz_strictness": "pragmatic",
    "sls_default_amps": 35,
    "modul1_discount_eur": 150.0,
    "notes": "Default fallback regional VNB profile for unmapped German PLZs.",
}
...
site-visit-copilot\data_seed\PROVENANCE.md:16:
| ref_plz_mastr_context & ref_vnb_tab_profiles (Top-18 German VNBs + Duesseldorf) | Bundesnetzagentur Marktstammdatenregister (MaStR) public JSON endpoint ... | dl-de/by-2-0 |
- **Impact:** 'ENERGIE Region' (SNB931245678901) is a fabricated entity not present in BNetzA MaStR. Furthermore, BNetzA MaStR does not publish TAB editions, APZ strictness ratings, or §14a Modul 1 discount amounts; these are DSO network charge and technical connection policies (BDEW/TAB). Citing MaStR as the upstream source for ref_vnb_tab_profiles under dl-de/by-2-0 is inaccurate and misleading during technical audits.
- **Recommendation:** Clarify in PROVENANCE.md that ref_vnb_tab_profiles is an authored expert heuristic derived from public DSO TAB documents and BDEW templates rather than a direct BNetzA MaStR dataset. Label 'ENERGIE Region' explicitly as a synthetic fallback profile.

#### R24.4 `[P2-MEDIUM]` fetch_mastr_live only refreshes 5 PLZs, ignores battery and balcony counts, and naively takes DSO from first unit *(Data Ingestion / Completeness)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:1557-1588`
- **Evidence:** site-visit-copilot\scripts\seed_d3_clickhouse.py:1557-1588:
targets = limit_plzs or ["86150", "86159", "86316", "10115", "80331"]
...
params={"page": 1, "pageSize": 5, "filter": f"Postleitzahl~eq~'{plz}'~and~Energietraeger~eq~'2495'"}
...
if total > 0 and plz in by_plz:
    by_plz[plz]["pv_count"] = total
if data_rows and isinstance(data_rows[0], dict) and plz in by_plz:
    first = data_rows[0]
    vnb_name = first.get("NetzbetreiberName")
    if isinstance(vnb_name, str) and vnb_name.strip():
        by_plz[plz]["vnb_name"] = vnb_name.strip()
- **Impact:** When `--fetch-mastr` is executed, 25 out of the 30 priority PLZs are completely skipped by default. Even for the 5 queried PLZs, only `pv_count` is updated from the total; `balcony_solar_count`, `battery_count`, and `pv_total_kwp` remain unrefreshed, and `vnb_name` is naively scraped from the first arbitrary unit on page 1. The claim of live MaStR PV and battery density is mostly an illusion.
- **Recommendation:** Iterate over all built-in PLZs when fetching live MaStR data, query separate energy carriers for batteries (Energietraeger 2497 / Speicher), and derive the dominant grid operator by aggregating market actor counts rather than taking data_rows[0].

#### R24.5 `[P2-MEDIUM]` Canned eval runs and calibration tables contain fictitious model versions ('gemini-4-neon') omitted from PROVENANCE.md *(Evaluation / Provenance Transparency)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:1680-1750 and site-visit-copilot\data_seed\PROVENANCE.md:7-17`
- **Evidence:** site-visit-copilot\scripts\seed_d3_clickhouse.py:1680-1723:
eval_runs = [
    {
        "run_id": "seed-eval-decision1-01", ... "model_name": "gemini-decision-1", "field_accuracy": 0.94, ...
    },
    {
        "run_id": "seed-eval-flash-01", ... "model_name": "gemini-3.8-flash", "field_accuracy": 0.91, ...
    },
    {
        "run_id": "seed-eval-neon-01", ... "model_name": "gemini-4-neon", "field_accuracy": 0.96, ...
    },
]
...
site-visit-copilot\data_seed\PROVENANCE.md:7-17 (inventory table completely omits operational seed data)
- **Impact:** `fallback_demo_plzs.json` bundles canned eval runs featuring non-existent models ('gemini-4-neon', 'gemini-3.8-flash') and pre-baked calibration outcomes. These are inserted into ClickHouse `eval_runs` and `decision_outcomes` during seeding to populate the eval dashboard. Because PROVENANCE.md does not disclose these operational seed records in its inventory, judges inspecting the leaderboard or ClickHouse tables may mistake canned mock rows for real evaluation benchmarks.
- **Recommendation:** Document `seed_eval_runs` and `seed_decision_outcomes` in PROVENANCE.md under an 'Operational Benchmark Seeds' section. Replace fictitious model names like 'gemini-4-neon' with historical baseline identifiers (e.g. 'gemini-1.5-flash-baseline').

#### R24.6 `[P2-MEDIUM]` Built-in priority PLZs are hand-crafted synthetic tuples with round building counts and unnormalized heating sums *(Data Authenticity / Statistical Methodology)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:1180-1421`
- **Evidence:** site-visit-copilot\scripts\seed_d3_clickhouse.py:1180-1421:
86150 Augsburg building_count=1420
86159 Augsburg building_count=1180
86161 Augsburg building_count=980
...
01067 Dresden  building_count=1340
04109 Leipzig  building_count=1510
...
Heating sums: 86316 sums to 0.94; 86356 sums to 0.94; 65183 sums to 0.95
- **Impact:** All 30 priority PLZ records have building counts that are clean round multiples of 10, and multiple heating fuel distributions fail to sum to 1.0. Genuine Destatis Zensus 2022 1km cell statistics use the SAFE anonymization scheme (perturbations to multiples of 3) and genuine residential counts. While advertised as 'built-in demo PLZ cells grounded in Destatis Zensus 2022 distributions', they are clearly hand-crafted synthetic approximations.
- **Recommendation:** Be upfront in PROVENANCE.md that built-in demo cells are synthetic representative archetypes calibrated to regional averages rather than verbatim Destatis cell extracts. Normalize heating share sums so they strictly sum to 1.0.

#### R24.7 `[P3-NIT]` Baseline failure probabilities are authored heuristic priors rather than empirical TABULA statistics *(Statistical Methodology / Provenance Labeling)*
- **Location:** `site-visit-copilot\scripts\seed_d3_clickhouse.py:845-968 and site-visit-copilot\app\adapters\clickhouse_store.py:573-609`
- **Evidence:** site-visit-copilot\scripts\seed_d3_clickhouse.py:845-968:
"era_bucket": "1958_1968", "p_prior_meter_swap": 0.75, "p_prior_asbestos": 0.58, "p_prior_tnc": 0.45
...
site-visit-copilot\app\adapters\clickhouse_store.py:573-609:
if rule_code == "DIN378-R290-SCHUTZBEREICH": return 0.35
if rule_code == "SCAFFOLD-2M-DROP": return 0.30
if rule_code == "EEG9-SOLARSPITZEN": return 0.60
if rule_code == "ENWG14A-CONTROLLABLE": return 0.65
- **Impact:** PROVENANCE.md line 15 attributes baseline priors to 'IWU TABULA / EPISCOPE German Residential Building Typology'. While physical building values (U-wall, baseline kWh/m2a) originate from TABULA, the probabilities (p_prior_meter_swap, p_prior_asbestos, p_prior_tnc) and rule priors in compute_rule_prior() are hardcoded heuristic rule parameters authored by the team. Presenting them as empirical research priors blurs the line between research data and expert heuristics.
- **Recommendation:** Explicitly distinguish between physical typology parameters sourced from TABULA (U-values, kWh/m2a) and authored baseline failure probabilities (p0) in PROVENANCE.md.

#### R24.8 `[P3-NIT]` Bayesian posterior and rule prior calculations occur in Python CPU rather than inside ClickHouse engine *(Architecture / Documentation Contract)*
- **Location:** `site-visit-copilot\app\adapters\clickhouse_store.py:557-623 and site-visit-copilot\README.md:24, 45-63`
- **Evidence:** site-visit-copilot\README.md:24, 45-63:
'ClickHouse is not a passive log sink here — it is the active runtime decision engine driving pre-visit risk priors, live Bayesian learning, and model calibration.'
...
site-visit-copilot\app\adapters\clickhouse_store.py:557-623, 1838-1858:
prior_prob = compute_rule_prior(rc, era_prior, zensus_cell)
post_prob = empirical_bayes_posterior(prior_prob, live_confirmed, live_verified, ALPHA_PRIOR)
- **Impact:** The ClickHouse Single-CTE query only aggregates integer counts (sum of confirmations and count of visits). The actual mathematical calculations for prior probabilities (compute_rule_prior) and Beta-Binomial Empirical-Bayes posteriors (empirical_bayes_posterior) are performed entirely in Python CPU code. While ClickHouse provides fast storage and filtering, advertising ClickHouse as 'driving live Bayesian learning' is an architectural overstatement.
- **Recommendation:** Clarify in architectural documentation that ClickHouse acts as the high-speed operational event store and posterior aggregator, while Bayesian probability calculation and rule prior evaluation are executed in the application service layer.

---

### R25 — Roast 25: Tooling, Hooks & Repo Scripts (`3.5/10`)

**Summary Roast:** The repository talks a massive game in CLAUDE.md and README.md about extreme engineering discipline, automated multi-agent swarms, and competing for 'Most Secure Build'. In reality, it is held together by scotch tape: the flagship native iOS app is phantom vaporware missing from main, the evaluation gate in CLAUDE.md points to a non-existent script, Dependabot is broken by an invalid ecosystem 'uv', the agent automation scripts default to a hallucinated model ('gemini-4-hydrogen-high') on zsh with hardcoded GitHub usernames, and the pre-commit security hook silently bypasses scanning when Aikido is missing. Great backend core, but the tooling and repo facade would collapse under 60 seconds of judge scrutiny.

**Verified Strengths:**
- Comprehensive PII redaction and SQLite/JSONL crash-recovery tests in the backend (`test_visit_store.py`), demonstrating solid data engineering practices.
- Well-structured `.github/workflows/security.yml` that pins Action SHAs, runs `uv lock --check`, checks against tracked `.env` files, and audits dependencies with `pip-audit`.
- Clear architectural vision in `README.md` and `CLAUDE.md` documenting the Reonic schema mapping, ClickHouse priors, and single-pass decision engine.

#### R25.2 `[P0-BLOCKER]` Invalid 'package-ecosystem: uv' Breaks GitHub Dependabot Configuration *(CI & Repository Configuration)*
- **Location:** `site-visit-copilot\.github\dependabot.yml:7`
- **Evidence:** site-visit-copilot\.github\dependabot.yml:7-10:
```yaml
  - package-ecosystem: "uv"
    directory: "/"
    schedule:
      interval: "weekly"
```
- **Impact:** GitHub Dependabot does not recognize "uv" as a valid package ecosystem (supported ecosystems include pip, npm, github-actions, etc.). Dependabot rejects the configuration file with a schema validation error, silently disabling automated vulnerability and dependency PRs across the entire repository.
- **Recommendation:** Change `package-ecosystem: "uv"` to `package-ecosystem: "pip"`, or configure GitHub Actions + Dependabot for supported ecosystems only.

#### R25.3 `[P1-HIGH]` Hallucinated Default Model 'gemini-4-hydrogen-high' in Automation Scripts *(Agent Tooling & Automation)*
- **Location:** `site-visit-copilot\scripts\agy-issue.sh:4`
- **Evidence:** site-visit-copilot\scripts\agy-issue.sh:4:
`N=\$1; MODEL=${2:-gemini-4-hydrogen-high}; REPO=$(git rev-parse --show-toplevel); R=YockerFX/site-visit-copilot`
site-visit-copilot\scripts\agy-security-review.sh:5:
`PR=\$1; ...; MODEL=${2:-gemini-4-hydrogen-high}; R=YockerFX/site-visit-copilot`
site-visit-copilot\CLAUDE.md:165:
`agy (Gemini 4 Hydrogen, hackathon project) | scripts/agy-issue.sh <issue>`
- **Impact:** There is no Google Gemini model named "gemini-4-hydrogen-high". Executing `agy-issue.sh` or `agy-security-review.sh` with default parameters will crash against the Gemini API with an unrecognized model error.
- **Recommendation:** Default to a real, supported Gemini model from `app.config` (e.g. `gemini-2.5-pro` or `gemini-3.8-flash` or `gemini-decision-1`).
- **GitHub Context / Partial Overlap:** Issue #50 covers --dangerously-skip-permissions and PR pytest execution in agent scripts, not the default model name.

#### R25.4 `[P1-HIGH]` Mandatory 'GCP_PROJECT' in Scripts Missing from .env.example Violates Core Repo Anchor *(Environment Configuration & Tooling)*
- **Location:** `site-visit-copilot\scripts\agy-issue.sh:17`
- **Evidence:** site-visit-copilot\scripts\agy-issue.sh:17:
`GCP_PROJECT=${GCP_PROJECT:-$(grep -E '^GCP_PROJECT=' "$REPO/.env" | cut -d= -f2)}; [ -n "$GCP_PROJECT" ] || { echo "set GCP_PROJECT in .env" >&2; exit 1; }`
site-visit-copilot\scripts\agy-security-review.sh:14:
`GCP_PROJECT=${GCP_PROJECT:-$(grep -E '^GCP_PROJECT=' "$REPO/.env" | cut -d= -f2)}; [ -n "$GCP_PROJECT" ] || { echo "set GCP_PROJECT in .env" >&2; exit 1; }`
Checked `site-visit-copilot\.env.example`: `GCP_PROJECT` is completely missing.
- **Impact:** Direct violation of WORKFLOW.md §3 anchor rule ("variable in code, missing from example -> next teammate is stuck for 20 min"). Any engineer or judge creating `.env` from `.env.example` will have `agy-issue.sh` and `agy-security-review.sh` immediately abort with "set GCP_PROJECT in .env".
- **Recommendation:** Add `GCP_PROJECT=` to `site-visit-copilot\.env.example` or make it optional with a fallback when running offline or mock.

#### R25.5 `[P1-HIGH]` Zsh-Only Shebangs, BSD ln Flags, and Hardcoded /tmp Paths Fail on Windows & Linux CI *(Cross-Platform Portability)*
- **Location:** `site-visit-copilot\scripts\agy-issue.sh:1`
- **Evidence:** site-visit-copilot\scripts\agy-issue.sh:1: `#!/bin/zsh`
site-visit-copilot\scripts\worktree.sh:1: `#!/bin/zsh`
site-visit-copilot\scripts\agy-security-review.sh:1: `#!/bin/zsh`
site-visit-copilot\scripts\agy-issue.sh:14: `[ -d "$REPO/data" ] && ln -sfn "$REPO/data" "$WT/data"`
site-visit-copilot\scripts\e2e.sh:43: `python -m eval.ab_fact_source --out /tmp/ab_result.json`
- **Impact:** `zsh` is not installed on standard Linux CI/container images or Windows Git Bash environments (`/bin/zsh: No such file or directory`). BSD `ln -sfn` fails on Windows without Developer Mode symlink privileges. `/tmp` does not exist on Windows, causing `e2e.sh` with `E2E_AB=1` to fail with `FileNotFoundError`.
- **Recommendation:** Switch shebangs to `#!/usr/bin/env bash`, replace `ln -sfn` with cross-platform directory link or junction fallback, and use Python's `tempfile` / `$TEMP` in place of `/tmp`.
- **GitHub Context / Partial Overlap:** Issue #51 tracks fixed /tmp/ab_result.json in e2e.sh and #47 tracks removing the data/ symlink, but neither tracks #!/bin/zsh shebangs or BSD ln -sfn breaking Linux CI and Windows.

#### R25.6 `[P1-HIGH]` Documented Evaluation Gate Script 'eval/eval.py' Does Not Exist on Main *(Documentation & Quality Gates)*
- **Location:** `site-visit-copilot\CLAUDE.md:46`
- **Evidence:** site-visit-copilot\CLAUDE.md:46:
`| eval/ | Test visits (fixtures) + eval.py | uv run python eval/eval.py --fast |`
Verified: `Test-Path site-visit-copilot\eval\eval.py` returns `False`. The file only existed on an unmerged branch `ai-layer/pipeline`. The actual script on `main` is `python -m app.pipeline.eval --mock` (README.md:180).
- **Impact:** Developers and build agents following the documented evaluation gate in CLAUDE.md fail immediately with `No such file or directory: 'eval/eval.py'`.
- **Recommendation:** Update CLAUDE.md line 46 to reference `uv run python -m app.pipeline.eval --mock` to match README.md and the actual codebase.
- **GitHub Context / Partial Overlap:** Issue #10 is only a Day-1 plan issue and origin/ai-layer/pipeline is not an open PR; CLAUDE.md:46 documents a broken eval gate command on main.

#### R25.7 `[P2-MEDIUM]` Aikido Pre-Commit Hook Silently Bypasses Scanning and Is Omitted from CI *(Security & CI/CD)*
- **Location:** `site-visit-copilot\scripts\install-aikido-hook.sh:9`
- **Evidence:** site-visit-copilot\scripts\install-aikido-hook.sh:9:
`[ -x "${HOME}/.local/bin/aikido-local-scanner" ] || echo "aikido-local-scanner missing: install it per https://help.aikido.dev (Secrets pre-commit hook)." >&2`
site-visit-copilot\.githooks\pre-commit:15-21:
```sh
AIKIDO_BIN="${HOME}/.local/bin/aikido-local-scanner"
if [ -x "${AIKIDO_BIN}" ]; then
  "${AIKIDO_BIN}" pre-commit-scan "${REPO_ROOT}"
else
  echo "pre-commit: aikido-local-scanner not installed ..." >&2
fi
```
- **Impact:** Despite grand claims in README.md and CLAUDE.md about competing for "Most Secure Build" with Aikido, `install-aikido-hook.sh` does not install anything, and the pre-commit hook exits 0 when `aikido-local-scanner` is missing. On Windows, the hardcoded POSIX path `${HOME}/.local/bin/...` never matches, so commits are never scanned. Furthermore, `.github/workflows/security.yml` has zero Aikido action or step.
- **Recommendation:** Make the pre-commit hook abort (exit 1) if required security scanners are missing, add Windows PATH lookup for the binary, and integrate an Aikido scanning action directly into `.github/workflows/security.yml`.
- **GitHub Context / Partial Overlap:** Issue #51 tracks core.hooksPath not being enabled by default, whereas R25.7 covers .githooks/pre-commit failing open when aikido-local-scanner is missing and Aikido being absent from CI.

#### R25.8 `[P2-MEDIUM]` Hardcoded GitHub User Allowlist and Fixed Repo Slug Locks Out Evaluators *(Agent Tooling & Workflow)*
- **Location:** `site-visit-copilot\scripts\agy-issue.sh:8`
- **Evidence:** site-visit-copilot\scripts\agy-issue.sh:4,8:
`R=YockerFX/site-visit-copilot`
`[[ " YockerFX Matteomio16 r00tnomade 8dorik " == *" $AUTHOR "* ]] || { echo "issue author '$AUTHOR' not in team allowlist" >&2; exit 1; }`
site-visit-copilot\scripts\worktree.sh:4,8: identical hardcoded check
site-visit-copilot\scripts\agy-security-review.sh:5,9: identical hardcoded check
- **Impact:** Any judge, mentor, or external contributor running these scripts on a fork or cloned repository has their execution blocked by a hardcoded bash substring check against 4 GitHub usernames. Additionally, all `gh` commands query the upstream `YockerFX/site-visit-copilot` repository rather than the local clone.
- **Recommendation:** Infer repository name dynamically via `gh repo view --json nameWithOwner -q .nameWithOwner` and make the author allowlist configurable or disabled when running in local development mode.

#### R25.9 `[P2-MEDIUM]` AGENTS.md and GEMINI.md Are 9-Byte Bare Filename Stubs That Fail to Provide Prompt Context *(Agent Tooling & LLM Prompts)*
- **Location:** `site-visit-copilot\AGENTS.md:1`
- **Evidence:** site-visit-copilot\AGENTS.md:1: `CLAUDE.md` (length 9 bytes)
site-visit-copilot\GEMINI.md:1: `CLAUDE.md` (length 9 bytes)
Neither file contains markdown links, symlinks, or prompt context.
- **Impact:** Modern agent runtimes that natively read `AGENTS.md` (e.g. OpenAI/Cursor/Antigravity) or `GEMINI.md` (e.g. Gemini Code Assist) load a single unparsed 9-character token instead of project rules, architecture guidelines, or security boundaries.
- **Recommendation:** Make `AGENTS.md` and `GEMINI.md` proper symlinks to `CLAUDE.md` or populate them with explicit directives instructing agents to read `CLAUDE.md` and `docs/WORKFLOW.md`.
- **GitHub Context / Partial Overlap:** Verified git ls-tree origin/main stores AGENTS.md and GEMINI.md as mode 120000 symlinks to CLAUDE.md, so they work on macOS/Linux/GitHub but degrade to 9-byte plain text stubs on Windows checkouts with core.symlinks=false.

#### R25.10 `[P2-MEDIUM]` Stale Test Failure Disclaimer in e2e.sh and Zero Frontend Verification in CI *(CI & Testing)*
- **Location:** `site-visit-copilot\scripts\e2e.sh:21`
- **Evidence:** site-visit-copilot\scripts\e2e.sh:21:
`echo "  (2 failures in tests/test_reonic_ground_truth.py are known and also on main)"`
site-visit-copilot\.github\workflows\security.yml:12-48 (only tests python backend)
- **Impact:** `scripts/e2e.sh` prints a stale, embarrassing disclaimer claiming test failures on main that no longer exist (all 6 tests in `test_reonic_ground_truth.py` currently pass). Meanwhile, CI completely ignores `backoffice/`, allowing broken TypeScript, failed linting, or broken frontend builds to pass pull requests unnoticed.
- **Recommendation:** Remove the stale failure disclaimer from `e2e.sh` and add a `backoffice` lint/build verification job to `.github/workflows/security.yml`.

---

## Wave 4: Backoffice React / Vite / TypeScript Frontend (R26–R35)

### R26 — Roast 26: Backoffice App.tsx & Build Config (`4.5/10`)

**Summary Roast:** `backoffice/src/App.tsx` is a 1,019-line single-file demo facade bolted onto a Windows-broken `vite.config.ts`. The biggest immediate showstopper is `vite.config.ts:9`, where `new URL('./src', import.meta.url).pathname` produces `/C:/...` on Windows (verified `fs.existsSync === false`), breaking every `@/` import on Windows dev/build. Functionally, despite a 15-route FastAPI + SSE backend and README instructions for `VITE_API_URL`, `App.tsx` doesn't even import `useEffect`, never calls `GET /api/visits` or SSE `/events`, fakes the 4-stage pipeline with uncleaned `setTimeout`s, and fires `void syncItemPatch(...)` into the void with zero error handling or optimistic rollback. Under live demo interaction, uncleaned timers + stale `activeVisitId` closures corrupt state across demo resets/navigation, double-clicking the HAK demo button duplicates photos/React keys, missing `key={visit.id}` bleeds open notes/chat drafts across customers, and the simulated HAK pipeline silently clobbers `lockedByUser` fields while pretending they're still user-locked. No ErrorBoundary exists in `main.tsx` or `App.tsx`. Visually slick in a happy-path macOS demo, but fragile under Windows builds, API mode, or a judge clicking around for 60 seconds.

**Verified Strengths:**
- `tsconfig.app.json` enables strict TypeScript checking (`strict`, `noUnusedLocals`, `noUnusedParameters`, `noFallthroughCasesInSwitch`, `noUncheckedSideEffectImports`), and `eslint.config.js` uses a clean modern ESLint 9 flat config with `react-hooks` and `react-refresh` plugins.
- All favicon, Apple touch icon, mask icon, webmanifest, and demo photo assets referenced in `index.html` and `DEFERRED_HAK_PHOTO` actually exist in `backoffice/public/`, avoiding broken 404 icon/image requests in standalone demo mode.
- `cloneInitialVisits()` uses `structuredClone(INITIAL_VISITS)` (`App.tsx:31-33`) rather than shallow copies, preventing accidental mutation of module-level seed fixtures across demo resets.
- Immutable functional state updates (`setVisits((prev) => ...)`) are consistently used inside `updateCurrentVisit`, and `src/index.css` provides a clean system fallback font stack behind Google Fonts `Geist` in `index.html`.

#### R26.1 `[P0-BLOCKER]` Windows-breaking `@` path alias in vite.config.ts (`URL.pathname` leading slash) *(Build / Windows Cross-Platform)*
- **Location:** `site-visit-copilot/backoffice/vite.config.ts:7-11 & tsconfig.node.json:5`
- **Evidence:** vite.config.ts:9 sets `'@': decodeURIComponent(new URL('./src', import.meta.url).pathname)`. On Windows (verified with Node v24.13.1), `new URL('./src', import.meta.url).pathname` returns `'/C:/Users/.../backoffice/src'` with a leading slash; `path.resolve(p, 'App.tsx')` becomes `'C:\\C:\\Users\\...\\src\\App.tsx'` (`fs.existsSync === false`). Root cause: package.json omits `@types/node` and tsconfig.node.json:5 hacks `"lib": ["ES2023", "DOM"]` instead of using `fileURLToPath`.
- **Impact:** Every `@/*` import in App.tsx:3-29 and all components fails to resolve on Windows, breaking `npm run dev` and `npm run build` out of the box on Windows machines.
- **Recommendation:** Add `@types/node` to devDependencies, set `"types": ["node"]` in tsconfig.node.json, and replace line 9 with `'@': fileURLToPath(new URL('./src', import.meta.url))` from `'node:url'`.

#### R26.2 `[P0-BLOCKER]` Backoffice App.tsx is 100% client-side mock with zero GET/SSE/flag/export/upload backend wiring *(API vs Demo Mode / Fake Stubs)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:1,4,41-42,82-123,718-730,783-787 & src/lib/api.ts:5-9`
- **Evidence:** App.tsx:1 does not even import `useEffect`; App.tsx:41 initializes state strictly from hardcoded `INITIAL_VISITS`. Across all of `backoffice/src`, `EventSource` appears 0 times and `fetch` appears only in `src/lib/api.ts:21` (`syncItemPatch`). `isBackendConfigured()` (`api.ts:7-9`) is dead code. `triggerIncrementalPipeline` (`App.tsx:82-123`) and `onRerunPipeline` (`App.tsx:783-787`) are pure `setTimeout` animations (450ms/1050ms). `handleExportJson` (`App.tsx:718-730`) exports a custom frontend JSON instead of calling `GET /api/visits/{id}/export/reonic`.
- **Impact:** Despite README quickstart (`VITE_API_URL=http://127.0.0.1:8000 npm run dev`) and 15 FastAPI/SSE endpoints in `app/api/routes.py`, the backoffice is 100% disconnected from the backend: no visit loading, no SSE live updates, no photo uploads, no flag PATCHes, no real eval metrics, and no Demo-vs-Live mode indicator or switcher. A judge inspecting Network traffic during the 5-minute demo will immediately catch that the UI is purely simulated.
- **Recommendation:** Wire an explicit `apiMode` state gated on `isBackendConfigured()` (with a visible TopBar badge/toggle), fetch visits via `GET /api/visits` + `GET /api/visits/{id}/checklist-y`, subscribe to `/api/visits/{id}/events` with `EventSource` + cleanup, and route flag/export/eval actions to the real FastAPI endpoints when enabled.

#### R26.4 `[P1-HIGH]` Uncleaned `setTimeout` timers, stale `activeVisitId` closure, and double-click HAK photo duplication race *(State Management / Timers & Stale Closures)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:66-125,399-483,754-766,790-795`
- **Evidence:** Five `window.setTimeout` calls (`App.tsx:68, 96, 108, 759, 763`) are never stored in refs or cleared on unmount, visit change, or `onResetDemo` (`App.tsx:790-795`). `updateCurrentVisit` (`App.tsx:73-80`) closes over `activeVisitId`. In `handleSimulateHakPhoto` (`App.tsx:399-483`), `hasHakPhoto` (`App.tsx:125`) remains `false` for 1050ms until the timeout completes, and none of the four trigger buttons (`PhotoSlotsCard.tsx:149`, `CustomerSupportPanel.tsx:184`, `ChecklistCard.tsx:357`, `StatusAndFlagsCard.tsx:333`) disable on `isRerunning`.
- **Impact:** (1) Clicking 'Demo zurücksetzen' within 1s of simulating the HAK photo causes the orphaned 1050ms callback to re-inject `DEFERRED_HAK_PHOTO` onto the freshly reset demo. (2) Switching visits mid-run leaks global `isRerunning` onto the new visit and pops Visit 1's completion toast on Visit 2. (3) Double-clicking the HAK demo button within 1050ms prepends `DEFERRED_HAK_PHOTO` twice, causing React duplicate key collisions on `key={photo.file}` (`PhotoSlotsCard.tsx:171`) and duplicate timeline entries.
- **Recommendation:** Track all timeout IDs in a ref and clear them on unmount, visit switch, and demo reset; make `isRerunning` per-visit (or block/cancel on navigation); guard `handleSimulateHakPhoto` with `if (hasHakPhoto || isRerunning) return` AND deduplicate inside the `setVisits` updater (`if (curr.photos.some(p => p.slotId === 'slot_hak')) return curr`).

#### R26.5 `[P1-HIGH]` Missing `key={visit.id}` on stateful child panels causes cross-visit data corruption (notes, drafts, chat bleed) *(State Management / Cross-Visit State Bleed)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:127-134,866-1003`
- **Evidence:** `handleNavigateVisit` (`App.tsx:127-134`) and `VisitListDrawer.onSelectVisit` (`App.tsx:991-994`) only call `setActiveVisitId` and `setEditMode(false)`. Stateful per-visit children `<CustomerSupportPanel>` (`App.tsx:867`), `<BlocksAndTimeline>` (`App.tsx:927`), `<RightSidebar>` (`App.tsx:936`), `<CopilotBar>` (`App.tsx:963`), and `<FollowUpModal>` (`App.tsx:998`) are rendered without `key={visit.id}`. In `RightSidebar.tsx:52-53`, `editingNotes` and `draftNotes` persist across visit switches.
- **Impact:** If a user starts editing notes on Visit 1 (`V-1390`) and navigates to Visit 2 (`V-1391`), the open textarea still contains Visit 1's notes—clicking Save silently overwrites Visit 2's notes with Visit 1's data. Similarly, `CopilotBar` chat history (`CopilotBar.tsx:34`), CS outreach `customDraft` (`CustomerSupportPanel.tsx:37`), and unsubmitted timeline comments bleed across unrelated customer records.
- **Recommendation:** Pass `key={visit.id}` to `<CustomerSupportPanel>`, `<BlocksAndTimeline>`, `<RightSidebar>`, `<CopilotBar>`, and `<FollowUpModal>` (or lift/reset per-visit draft state on visit switch), and clear `highlightedItemId` and `inspectedEvidence` when changing `activeVisitId`.

#### R26.6 `[P1-HIGH]` Simulated HAK pipeline clobbers `lockedByUser` fields and preserves `source: 'user'` disguise *(Domain Logic / Data Integrity)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:310-320,413-453`
- **Evidence:** `handleUpdateItem` (`App.tsx:316-317, 329`) sets `source: 'user', lockedByUser: true` and promises `'gegen KI-Überschreibung gesperrt'` (badge `'Planer-Sperre'`). However, `handleSimulateHakPhoto` (`App.tsx:413-453`) overwrites `photo_house_connection_box` and `main_fuse_rating` (`value: '3×63 A'`, `confidence: 0.92`) without checking `if (item.lockedByUser) return item`, while spreading `...item` which retains `source: 'user'` and `lockedByUser: true`.
- **Impact:** Directly breaks the app's headline human-lock invariant during a live demo: if a judge edits `main_fuse_rating` manually (locking it) and then triggers the deferred HAK photo demo, the simulated AI pipeline silently overwrites the planner's locked value AND leaves it disguised as a user-locked edit.
- **Recommendation:** Skip overwriting any item where `item.lockedByUser` is true inside `handleSimulateHakPhoto` (log a conflict/note instead of clobbering `value`), and explicitly set `source: 'pipeline'` when pipeline updates an unlocked field.

#### R26.7 `[P1-HIGH]` No ErrorBoundary in main.tsx or App.tsx plus unguarded `visits[0]` dereferences *(Runtime Crash Risk / Error Handling)*
- **Location:** `site-visit-copilot/backoffice/src/main.tsx:6-10 & src/App.tsx:42,60-64,125,768`
- **Evidence:** `main.tsx:6-10` renders `<StrictMode><App /></StrictMode>` with no React `ErrorBoundary` anywhere in `backoffice/src`. `App.tsx:42` indexes `INITIAL_VISITS[0].id` unconditionally, and `App.tsx:64, 125, 768` dereference `visit.photos` / `visit.items` with no empty-array guard.
- **Impact:** Any unexpected runtime error in a child component or malformed API payload white-screens the entire live demo tab with zero recovery button; transitioning `visits` to async `[]` loading immediately throws `TypeError: Cannot read properties of undefined`.
- **Recommendation:** Wrap `<App />` in `main.tsx` with a resilient `ErrorBoundary` offering a 'Demo zurücksetzen / Neu laden' recovery action, and guard `if (!visit) return <EmptyState />` before dereferencing `visit.*` in `App.tsx`.

#### R26.8 `[P2-MEDIUM]` Missing Vite `/api` proxy and Windows-unfriendly `127.0.0.1` dev server configuration *(Build Config / Vite Proxy & CORS)*
- **Location:** `site-visit-copilot/backoffice/vite.config.ts:12-15`
- **Evidence:** `vite.config.ts:12-15` configures only `server: { port: 5173, host: '127.0.0.1' }` with no `server.proxy` rule for `/api`. Meanwhile `README.md:168` recommends POSIX-only `VITE_API_URL=http://127.0.0.1:8000 npm run dev`, and `app/security.py:22-27` only allows `localhost`/`127.0.0.1` ports `5173` and `3000`.
- **Impact:** Running `npm run dev` without `VITE_API_URL` silently disables backend calls; the README command fails in Windows PowerShell; binding strictly to `127.0.0.1` rejects IPv6 `localhost` (`::1`) connections on Windows and prevents testing from a mobile device on the same LAN.
- **Recommendation:** Add `server.proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } }` so relative `/api/...` calls work out of the box with zero CORS/env friction across Windows and macOS, and remove the restrictive `127.0.0.1`-only host lock when local/LAN dev is desired.

#### R26.9 `[P2-MEDIUM]` Flag/task toggle state inversion in `handleToggleFlagResolved` and unguarded hardcoded `handleResolveConflict` *(State Management / Logic Bugs)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:341-397,575-594`
- **Evidence:** (1) `handleToggleFlagResolved` (`App.tsx:580-592`) sets linked task `done: !t.done` instead of matching the flag's new `resolved` value, while `handleToggleTask` (`App.tsx:204-247`) does not sync linked flags. (2) `handleResolveConflict` (`App.tsx:341-389`), invoked from `CopilotBar` on ANY visit via `handleResolveHotWaterWithPhoto` (`App.tsx:391-397, 967`), does not verify `itemId` exists in `curr.items` and hardcodes `'Widerspruch Warmwasserbereitung aufgelöst'` on line 380.
- **Impact:** Checking off a task in `WorkflowHandoffBar` and then resolving its linked flag causes the flag resolution to RE-OPEN the completed task (`true -> false`). Clicking the CopilotBar hot-water shortcut on clean visits (`V-1391`, `V-1389`) injects a bogus hot-water conflict resolution into their timeline and fires a broken PATCH for a nonexistent `hot_water_supply` item.
- **Recommendation:** In `handleToggleFlagResolved`, compute `const nextResolved = !targetFlag.resolved` and set linked task `done: nextResolved` (or derive task completion from flag state). In `handleResolveConflict`, guard `if (!curr.items.some(i => i.id === itemId)) return curr` and interpolate `target.label` instead of hardcoding 'Warmwasserbereitung'.

#### R26.10 `[P2-MEDIUM]` Blob URL memory leak & false EXIF-strip claim in `handleUploadLocalPhoto`, plus synchronous `revokeObjectURL` race in `handleExportJson` *(Memory Leak / Browser Compatibility / Misleading UI Claim)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:485-520,718-730,790-795`
- **Evidence:** `handleUploadLocalPhoto` (`App.tsx:486`) allocates `URL.createObjectURL(file)` and stores it in `visit.photos`, but never calls `URL.revokeObjectURL` on unmount or `onResetDemo` (`App.tsx:791`); duplicate filenames also collide on `key={photo.file}` (`PhotoSlotsCard.tsx:171`), and the client-only handler performs zero EXIF stripping despite `PhotoSlotsCard.tsx:116` stating 'EXIF/GPS beim Upload automatisch entfernt'. In `handleExportJson` (`App.tsx:727-728`), `URL.revokeObjectURL(url)` runs synchronously immediately after `link.click()`.
- **Impact:** Repeated photo uploads and demo resets leak Blob memory until tab close, duplicate filenames trigger React key warnings/broken cards, the EXIF-removal UI promise is untrue in local mode, and synchronous `revokeObjectURL` after `link.click()` can abort JSON export downloads in WebKit/Safari.
- **Recommendation:** Track created object URLs in a ref and revoke them on reset/unmount; use a unique `id` (not `file`) as photo React key; upload via backend `/api/visits/{id}/photos` (or canvas-reencode client-side) before claiming EXIF removal; and defer `URL.revokeObjectURL(url)` in `handleExportJson` with a short timeout (e.g. 1000ms).
- **GitHub Context / Partial Overlap:** Backend/iOS EXIF stripping is tracked in #25/#41, whereas this covers Backoffice `URL.createObjectURL` leaks, duplicate keys, `revokeObjectURL` race, and client-only upload never hitting backend.

---

### R27 — Roast 27: Backoffice API Client & Utilities (`2.5/10`)

**Summary Roast:** The backoffice API layer is essentially a Potemkin village. Behind a polished Tailwind facade, the client implements exactly ONE of FastAPI's 17 endpoints (a 5.9% integration score), while zero GET requests exist in the entire codebase—meaning the app cannot fetch a single visit or checklist from the backend and runs exclusively on static in-memory mock data. When edits are saved, the mutation is fired with `void syncItemPatch(...)`, discarding the Promise and flashing a triumphant success toast even if the backend returns HTTP 500 or network failure. Real-time SSE streaming is completely absent, replaced by a pair of shameless `window.setTimeout` calls (450ms and 1050ms) that masquerade as an AI pipeline rerun. Optimistic locking headers (If-Match, expected_item_revision) are omitted, forcing the backend to inject an emergency compatibility shim that destroys its own concurrency safety. To top it off, domain types are infected with demo hacks like `isDeferredDemoPhoto` and hardcoded consultant names (`Berater (Uwe)`), while Reonic JSON export generates an ad-hoc schema that violates Reonic's strict contract.

**Verified Strengths:**
- The fetch call in `syncItemPatch` safely encodes URI parameters using `encodeURIComponent(visitId)` and `encodeURIComponent(itemId)`, preventing path traversal attacks.
- `buildReonicExportPayload` cleanly strips UI-only reactivity states and produces deterministic JSON payloads formatted with 2-space indentation.
- `lib/utils.ts` cleanly exports standard `cn` merging `clsx` and `tailwind-merge` with proper `ClassValue[]` typing.

#### R27.1 `[P0-BLOCKER]` 16 of 17 FastAPI endpoints completely unwired (5.9% API coverage, zero read endpoints) *(Missing Endpoints & Architectural Isolation)*
- **Location:** `site-visit-copilot/backoffice/src/lib/api.ts:11-37`
- **Evidence:** site-visit-copilot/app/api/routes.py defines 17 endpoints (GET /health, GET /visits, POST /visits, POST /visits/batch, POST /visits/{id}/photos, GET /visits/{id}/photos/{photo_id}, POST /visits/{id}/sync, GET /visits/{id}/checklist-y, PATCH /visits/{id}/items/{item_id}, PATCH /visits/{id}/flags/{flag_id}, GET /visits/{id}/events, GET /visits/{id}/export/reonic, POST /d3/preview, GET /visits/{id}/sync-pack, GET /visits/{id}/audit-events, POST /checklists, GET /eval). In backoffice/src/lib/api.ts, lines 11-37, exactly ONE endpoint is implemented: PATCH /api/visits/${visitId}/items/${itemId}. 0 GET endpoints exist anywhere in the backoffice frontend.
- **Impact:** 16 out of 17 FastAPI endpoints (94.1%) are completely absent from the backoffice client. The backoffice cannot fetch visits from the database (GET /visits), cannot fetch Checklist Y state (GET /checklist-y), cannot mutate review flags (PATCH /flags/{id}), cannot fetch photos, and cannot retrieve audit events. The entire backoffice is an isolated UI island decoupled from backend storage and pipeline execution.
- **Recommendation:** Build a typed API client covering the backend contracts: GET /api/visits, GET /api/visits/{id}/checklist-y, PATCH /api/visits/{id}/flags/{flag_id}, and GET /api/visits/{id}/audit-events, replacing static mock arrays with React Query or SWR hooks.

#### R27.3 `[P1-HIGH]` Missing `If-Match` and item revisions bypasses backend optimistic concurrency protection *(Concurrency & Optimistic Locking)*
- **Location:** `site-visit-copilot/backoffice/src/lib/api.ts:21-28`
- **Evidence:** site-visit-copilot/backoffice/src/lib/api.ts:21-28:
`const response = await fetch(`${API_BASE_URL}/api/visits/${encodeURIComponent(visitId)}/items/${encodeURIComponent(itemId)}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ value, resolved_by: 'user' }) })`
Compare with backend ItemPatchRequest in site-visit-copilot/app/contracts/ui_views.py:481-494:
`expected_item_revision: int = Field(ge=1)` and Idempotency-Key header.
- **Impact:** api.ts sends neither `expected_item_revision`, nor `If-Match` header, nor `Idempotency-Key`. Because of this omission, backend orchestrator.py:934-935 had to implement a loose fallback hack `actual_rev = state.item_revisions.get(item_id, 1)` that injects the current server revision. This completely defeats optimistic concurrency control, permitting blind clobbering between mobile consultants and backoffice planners.
- **Recommendation:** Track `itemRevision` on each ChecklistItem, pass `expected_item_revision: item.itemRevision` and `If-Match: "${item.itemRevision}"` with a unique `Idempotency-Key` header, and handle HTTP 409 RevisionConflictError explicitly in the UI.

#### R27.4 `[P1-HIGH]` Zero SSE event coverage: Live pipeline updates faked with hardcoded `window.setTimeout` timers *(Real-time Streaming & Simulation Stubs)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:82-120`
- **Evidence:** Backend exposes GET /api/visits/{visit_id}/events streaming SSEEventPayload (y_delta, d3_update, flag_update, sync_ack) in site-visit-copilot/app/api/routes.py:480-539. In backoffice/src, there are 0 EventSource references. Instead, site-visit-copilot/backoffice/src/App.tsx:82-120 implements:
```typescript
const triggerIncrementalPipeline = useCallback((steps, onDone) => {
  setIsRerunning(true)
  ...
  window.setTimeout(() => { updateCurrentVisit(... fill: 'running' ...) }, 450)
  window.setTimeout(() => { updateCurrentVisit(... fill: 'done', crosscheck: 'done' ...) setIsRerunning(false); onDone?.() }, 1050)
})
```
- **Impact:** SSE listener coverage is exactly 0%. Real-time multi-agent sync, audio transcription deltas, and vision updates from the field are completely faked in the UI using two client-side setTimeout delays (450ms and 1050ms). Backoffice users cannot see live updates happening on the mobile copilot or background pipeline.
- **Recommendation:** Connect an EventSource listener to `/api/visits/${visitId}/events` that responds to real `y_delta`, `flag_update`, and `sync_ack` events instead of running a fake setTimeout timer.

#### R27.5 `[P1-HIGH]` `buildReonicExportPayload` generates proprietary JSON incompatible with ReonicStrictExport contract *(Contract Mismatch & Fake Stubs)*
- **Location:** `site-visit-copilot/backoffice/src/lib/api.ts:39-73 & site-visit-copilot/backoffice/src/App.tsx:719-730`
- **Evidence:** site-visit-copilot/backoffice/src/lib/api.ts:39-73 constructs `buildReonicExportPayload` with keys `{ visit_id, order_number, project_code, review_status, exported_at, items: {...}, flags: [...] }`.
Backend defines canonical Reonic export contract in site-visit-copilot/app/contracts/ui_views.py:598-605:
`class ReonicStrictExport(BaseModel): model_config = ConfigDict(extra="forbid"); checklistType: ChecklistParentType = "h360Offer"; templateName: str | None = None; answers: dict[str, ReonicExportAnswer]`.
FastAPI provides GET /visits/{visit_id}/export/reonic at routes.py:543.
- **Impact:** The client-side export bypasses the backend export endpoint and generates a homebrewed JSON payload that violates the Reonic import schema. Reonic's API expects `{ checklistType, templateName, answers }` indexed by Checklist X UUIDs; attempting to import the client-generated file into Reonic will fail schema validation immediately due to forbidden extra fields (`visit_id`, `items`, `flags`).
- **Recommendation:** Replace `buildReonicExportPayload` with a call to `GET /api/visits/${visitId}/export/reonic` to download the verbatim, schema-compliant `ReonicStrictExport` payload produced by the backend orchestrator.

#### R27.6 `[P1-HIGH]` Complete schema divergence between frontend ChecklistItem and backend ItemView/FieldStatus *(Contract Mismatch & Domain Inaccuracy)*
- **Location:** `site-visit-copilot/backoffice/src/types/visit.ts:1-75 vs site-visit-copilot/app/contracts/ui_views.py:358-383`
- **Evidence:** In site-visit-copilot/backoffice/src/types/visit.ts:60-75, ChecklistItem defines fields `id`, `label`, `type`, `options`, `value`, `lockedByUser`, `evidence`.
In site-visit-copilot/app/contracts/ui_views.py:358-383, ItemView defines `item_id`, `title`, `item_type`, `item_revision`, `parts`, `selected_part_id`, `text_value`, `provenance`, `review_reasons`.
Backend FieldStatus (common.py:11) has values `filled`, `needs_human`, `missing`, `not_applicable`, `hidden`, while frontend ItemStatus (visit.ts:1) has `filled`, `missing`, `conflict`, `needs_human`.
- **Impact:** The frontend types in `visit.ts` were written in complete isolation from the backend's Pydantic schemas in `ui_views.py`. The backoffice cannot consume `GET /api/visits/{id}/checklist-y` without an extensive object mapper; field name mismatches (e.g. `label` vs `title`, `options` vs `parts`) and enum mismatches (`not_applicable` missing, `conflict` invented) would cause silent render failures or undefined errors.
- **Recommendation:** Generate TypeScript types directly from FastAPI's OpenAPI schema (via openapi-typescript or swagger-codegen) or align `visit.ts` with `ItemView` and `ChecklistYView`.

#### R27.7 `[P2-MEDIUM]` Dead `isBackendConfigured` check enables unannounced silent standalone mock mode *(Silent Fallback & Configuration Gaps)*
- **Location:** `site-visit-copilot/backoffice/src/lib/api.ts:7-9 & site-visit-copilot/backoffice/src/App.tsx:41-42`
- **Evidence:** site-visit-copilot/backoffice/src/lib/api.ts:7-9:
`export function isBackendConfigured(): boolean { return API_BASE_URL.length > 0 }`
In site-visit-copilot/backoffice/src/App.tsx:41-42:
`const [visits, setVisits] = useState<VisitRecord[]>(cloneInitialVisits)`
`isBackendConfigured()` is never imported or called in any component across the backoffice.
- **Impact:** `isBackendConfigured()` is dead code. When running without `VITE_API_URL` (the default dev mode), `syncItemPatch` exits quietly with `{ synced: false }` without logging or raising an alert. The UI provides zero feedback to users or judges that it is executing in an isolated mock sandbox rather than talking to the FastAPI backend.
- **Recommendation:** Call `isBackendConfigured()` in `TopBar.tsx` or `App.tsx` and render a prominent status pill indicating whether the application is connected to the live FastAPI backend or running in offline standalone mock mode.

#### R27.8 `[P2-MEDIUM]` Domain types polluted with hardcoded demo strings ('Berater (Uwe)', 'isDeferredDemoPhoto') *(TypeScript Type Holes & Domain Hardcoding)*
- **Location:** `site-visit-copilot/backoffice/src/types/visit.ts:47, 100, 133-134`
- **Evidence:** site-visit-copilot/backoffice/src/types/visit.ts:47:
`speaker?: 'Berater (Uwe)' | 'Hausbesitzer'`
site-visit-copilot/backoffice/src/types/visit.ts:100:
`isDeferredDemoPhoto?: boolean`
site-visit-copilot/backoffice/src/types/visit.ts:133-134:
`dateGroup: string; time: string;`
site-visit-copilot/backoffice/src/lib/api.ts:5:
`const API_BASE_URL = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? ''`
- **Impact:** Hardcoding consultant name 'Berater (Uwe)' in an evidence union type breaks TypeScript checks for any other consultant in a multi-tenant environment. Baking `isDeferredDemoPhoto` into core production domain types pollutes business logic with demo presentation hacks. Demanding pre-formatted German date strings (`dateGroup: 'Heute · 28. Nov. 2026'`) breaks chronological sorting and prevents parsing ISO datetime strings from backend `VisitEvent.recorded_at`. Unchecked `as string | undefined` on Vite env bypasses type safety.
- **Recommendation:** Refactor `speaker` to `{ role: 'consultant' | 'homeowner'; name?: string }`, remove demo flags from core interfaces, and store standard ISO 8601 timestamps (`timestamp: string`) formatted via Intl.DateTimeFormat in components.

#### R27.9 `[P2-MEDIUM]` Evidence `text` field silently dropped during Reonic export mapping *(Silent Data Loss)*
- **Location:** `site-visit-copilot/backoffice/src/lib/api.ts:55-61`
- **Evidence:** In site-visit-copilot/backoffice/src/types/visit.ts:48-49:
`quote?: string; text?: string;`
In site-visit-copilot/backoffice/src/lib/api.ts:55-61:
```typescript
evidence: item.evidence.map((ev) => ({
  type: ev.type,
  fact_id: ev.fact_id,
  file: ev.file,
  segment: ev.segment,
  quote: ev.quote,
}))
```
- **Impact:** `EvidenceItem` defines both `quote` and `text` for transcript excerpts. Audio transcript snippets in the backoffice are frequently stored under `text` (as seen in modal views). When `buildReonicExportPayload` exports evidence, it only maps `quote: ev.quote`, completely omitting `ev.text`. All transcript citations stored under `text` are silently deleted during export.
- **Recommendation:** Normalize evidence text fields to a single canonical property or map `quote: ev.quote ?? ev.text` during export so transcript citations are preserved.

#### R27.10 `[P3-NIT]` API client discards structured backend JSON error responses and updated ItemView response bodies *(Incomplete Error Handling & Response Discard)*
- **Location:** `site-visit-copilot/backoffice/src/lib/api.ts:29-32`
- **Evidence:** site-visit-copilot/backoffice/src/lib/api.ts:29-32:
```typescript
if (!response.ok) {
  return { synced: false, error: `Backend antwortete mit HTTP ${response.status}` }
}
return { synced: true }
```
- **Impact:** FastAPI returns detailed JSON error payloads with `error_code`, `message`, `detail`, and `request_id` (see app/api/routes.py:195-208 for 409 REVISION_CONFLICT). `api.ts` never inspects `response.json()`, discarding the server's explanation. On 200 OK, FastAPI returns the full updated `ItemView` body, but `api.ts` ignores the response body and returns `{ synced: true }`, depriving the caller of updated server revisions and recomputed pipeline state.
- **Recommendation:** Parse `await response.json()` on error to expose `data.message` and `data.error_code`, and on success return the deserialized `ItemView` to keep the client synchronized with server revision increments.
- **GitHub Context / Partial Overlap:** Distinct from #51 (which tracks App.tsx:302,342 ignoring syncItemPatch's return value); this covers api.ts itself discarding structured backend error JSON and updated ItemView response bodies.

---

### R28 — Roast 28: Backoffice Demo Visits Data (`3.5/10`)

**Summary Roast:** The backoffice demo data in `demoVisits.ts` is a masterclass in frontend stagecraft that completely bypasses the rest of the application. Despite having a full FastAPI backend with SSE streaming, ClickHouse flywheel models, and strict Reonic export contracts in Python, `demoVisits.ts` operates as a disconnected sandbox: React state is initialized from a local structuredClone, pipeline re-runs are simulated with window.setTimeout (450ms / 1050ms), and AI extractions are hardcoded into button click handlers. More critically, the checklist items use arbitrary string slugs instead of the real UUIDs from Reonic's `checklist.example.en.json`, making the 'Reonic JSON Export' feature completely invalid and rejected by Reonic's actual schema. Furthermore, Birkenweg 4 is an outright copy-paste fabrication that recycles Lindenweg 7's photos and deferred HAK image, and the ClickHouse Eval Scorecard modal claims live database metrics while displaying 3 non-existent benchmark visits from a static array. It's a gorgeous UI shell that masks the total absence of frontend-to-backend integration.

**Verified Strengths:**
- Rich, beautifully detailed German field domain terminology (NH00-Hauptsicherung, TA Lärm, VDE-AR-N 4100, Frankfurter Pfanne, Diazed Schraubsicherungen).
- High-fidelity visual design with crisp local photo assets located in public/demo-photos/ that load cleanly offline when served from root.
- Comprehensive scenario coverage illustrating the core value proposition: handling exceptions (HAK-Raum abgeschlossen), customer support follow-up, and planner review.

#### R28.1 `[P0-BLOCKER]` Demo data and fake timer pipeline mask complete absence of live backend wiring *(fake-demo-mocking)*
- **Location:** `site-visit-copilot\backoffice\src\App.tsx:31-121, site-visit-copilot\backoffice\src\lib\api.ts:1-37`
- **Evidence:** `site-visit-copilot\backoffice\src\App.tsx:31-42`:
```typescript
function cloneInitialVisits(): VisitRecord[] {
  return structuredClone(INITIAL_VISITS)
}
...
const [visits, setVisits] = useState<VisitRecord[]>(cloneInitialVisits)
```
And in `site-visit-copilot\backoffice\src\App.tsx:82-121`:
```typescript
triggerIncrementalPipeline(['triage', 'facts', 'fill', 'crosscheck'], ...) {
  window.setTimeout(() => { ... }, 450)
  window.setTimeout(() => { ... onDone?.() }, 1050)
}
```
And `site-visit-copilot\backoffice\src\lib\api.ts:11-37` only exports `syncItemPatch`. There is no `fetchVisits`, `getChecklistY`, or SSE EventSource connection.
- **Impact:** The entire backoffice is a Potemkin village disconnected from the Python FastAPI backend. The FastAPI server implements GET /api/visits, GET /api/visits/{id}/checklist-y, POST /api/visits/{id}/photos, and GET /api/visits/{id}/events (SSE streaming), but the React backoffice never calls any of them on load or for pipeline runs. It runs a fake timer simulation in local memory.
- **Recommendation:** Wire the backoffice into the FastAPI backend by fetching `GET /api/visits` on load, subscribing to `GET /api/visits/{id}/events` via EventSource, and invoking backend pipeline endpoints instead of simulating delays with `setTimeout`.

#### R28.2 `[P0-BLOCKER]` Item IDs are synthetic slugs instead of valid Reonic UUIDs, breaking export and API compatibility *(contract-mismatch)*
- **Location:** `site-visit-copilot\backoffice\src\data\demoVisits.ts:195-481, site-visit-copilot\backoffice\src\lib\api.ts:39-74`
- **Evidence:** In `site-visit-copilot\data_reonic_big_hack\checklist.example.en.json` and `site-visit-copilot\app\contracts\ui_views.py:598-605` (`ReonicStrictExport`), all checklist item and part IDs are RFC 4122 UUIDs (e.g. `9e18fc3f-02f8-4064-bc94-9179ee9393de` for meter cabinet replacement).
In `site-visit-copilot\backoffice\src\data\demoVisits.ts:195-481`:
Item IDs are arbitrary strings like `'roof_tile_type'`, `'garage_roof_asbestos'`, `'meter_cabinet_replacement'`, `'photo_house_connection_box'`.
In `site-visit-copilot\backoffice\src\lib\api.ts:39-74`, `buildReonicExportPayload` serializes:
```typescript
items: Object.fromEntries(visit.items.map((item) => [item.id, ...]))
```
which exports `{ "roof_tile_type": { ... }, "garage_roof_asbestos": { ... } }`.
- **Impact:** The downloaded "Reonic Checkliste (JSON Export)" is completely incompatible with Reonic's API and the backend's `ReonicStrictExport` schema (which enforces `model_config = ConfigDict(extra="forbid")` and verbatim UUIDs). Importing this payload into Reonic will immediately fail validation.
- **Recommendation:** Map items to actual Reonic UUIDs from `checklist.example.en.json` (or use the backend's canonical key compiler) and align `buildReonicExportPayload` with `ReonicStrictExport`.

#### R28.3 `[P1-HIGH]` Birkenweg visit is fabricated and recycles Lindenweg photo assets wholesale *(data-integrity)*
- **Location:** `site-visit-copilot\backoffice\src\data\demoVisits.ts:837-1086`
- **Evidence:** In `site-visit-copilot\backoffice\src\data\demoVisits.ts:837-1086`:
Visit `complete-birkenweg` (Birkenweg 4, Martin & Julia Hoffmann, DHH Bj. 1984) reuses the exact photo URLs from Lindenweg 7:
```typescript
url: '/demo-photos/demo-lindenweg/02_roof_tile_closeup.jpg'
url: '/demo-photos/demo-lindenweg/05_meter_cabinet_old.jpg'
url: '/demo-photos/demo-lindenweg/08_hak_service_connection_box.jpg'
url: '/demo-photos/demo-lindenweg/09_hp_outdoor_location_narrow.jpg'
```
Even `08_hak_service_connection_box.jpg` (the deferred photo Uwe allegedly missed at Lindenweg) is recycled here. There are no Birkenweg photos in `public/demo-photos/` and no Birkenweg visit in `fixtures/visits/`.
- **Impact:** Judges or reviewers inspecting network requests or photo assets will notice Birkenweg is a pure copy-paste facade recycling Lindenweg 7's house images for a different address, year, and customer.
- **Recommendation:** Provide real, dedicated photo assets for Birkenweg or align the visits strictly with the verified golden fixtures (`01_old_house_hazards` and `02_modern_clean_baseline`).

#### R28.4 `[P1-HIGH]` Eval scorecard falsely claims ClickHouse query results with non-existent benchmark visits *(misleading-claims)*
- **Location:** `site-visit-copilot\backoffice\src\data\demoVisits.ts:1409-1456, site-visit-copilot\backoffice\src\components\BackofficeModals.tsx:348-351`
- **Evidence:** In `site-visit-copilot\backoffice\src\components\BackofficeModals.tsx:348-351`:
```tsx
<Database className="h-3 w-3" />
ClickHouse `eval_runs` · Transparente Qualitätsmessung inkl. Schwächen
```
In `site-visit-copilot\backoffice\src\data\demoVisits.ts:1409-1456`:
`EVAL_BENCHMARK_METRICS` is a hardcoded array of 5 visits: `demo-lindenweg`, `new-build-clean`, `dark-basement`, `missing-photos`, and `listed-neighbour`.
In `site-visit-copilot\eval\visits\`, only `demo-lindenweg` and `new-build-clean` exist. Neither `dark-basement`, `missing-photos`, nor `listed-neighbour` exist anywhere in the repository.
- **Impact:** The modal falsely advertises live ClickHouse `eval_runs` telemetry with 5 test visits and 94%–100% accuracy metrics, when in reality 3 of the 5 visits are completely fabricated strings in a static JavaScript array.
- **Recommendation:** Either fetch real eval metrics from a backend ClickHouse endpoint or honestly label the scorecard as hardcoded static demo metrics without claiming active ClickHouse database queries.

#### R28.5 `[P1-HIGH]` Inconsistent item ID namespaces across visits breaks uniform data modeling *(data-integrity)*
- **Location:** `site-visit-copilot\backoffice\src\data\demoVisits.ts:195, 944, 1246`
- **Evidence:** In `site-visit-copilot\backoffice\src\data\demoVisits.ts`:
- Lindenweg: `id: 'roof_tile_type'`, `id: 'meter_cabinet_replacement'` (lines 195, 260)
- Birkenweg: `id: 'bw_roof'`, `id: 'bw_meter_cabinet'`, `id: 'bw_hak_fuse'`, `id: 'bw_hp_dist'` (lines 944, 967, 989, 1012)
- Sonnenallee: `id: 'roof_tile_type_clean'`, `id: 'meter_cabinet_clean'`, `id: 'hp_distance_clean'` (lines 1246, 1270, 1293)
- **Impact:** Item IDs are prefixed and suffixed per visit instead of using consistent template item IDs. Any generic logic or exporter that looks up checklist items across visits fails because every visit defines its own ad-hoc item ID namespace.
- **Recommendation:** Standardize item IDs across all visits to use consistent template keys or canonical IDs.

#### R28.6 `[P2-MEDIUM]` Demo visits diverge significantly from backend golden fixtures and eval definitions *(fixture-inconsistency)*
- **Location:** `site-visit-copilot\backoffice\src\data\demoVisits.ts:48-1406, fixtures\visits\01_old_house_hazards\visit.json:1-32, eval\visits\new-build-clean\expected.json:1-96`
- **Evidence:** 1. `fixtures/visits/01_old_house_hazards/visit.json:16-21`: PLZ `86150`, City `Augsburg`, VNB `swa Netze`. In `demoVisits.ts:126-127`: PLZ `14469`, City `Potsdam`.
2. `fixtures/visits/02_modern_clean_baseline/visit.json:14-18`: PLZ `86316`, City `Friedberg`, construction year `2019`. In `demoVisits.ts:1194-1196`: PLZ `14473`, City `Potsdam`, construction year `2022`.
3. In `eval/visits/new-build-clean/expected.json:84-91`: `photo.hak_photo` has `status: "missing"` and `followups_include: ["hak_photo"]`. In `demoVisits.ts:1149`: `submissionCompleteness: 'complete'`, and the HAK photo slot is omitted completely.
4. In `eval/visits/demo-lindenweg/expected.json:11`: `07_basement_blurry_dark.jpg` is `heater_nameplate`. In `demoVisits.ts:622`: it is categorized as `basement_access`.
- **Impact:** The frontend demo visits contradict the backend test fixtures and eval ground-truth data in terms of location, year, completeness, and photo categorization.
- **Recommendation:** Align `demoVisits.ts` with the golden test fixtures and eval definitions so that data matches across backend, tests, and backoffice.

#### R28.7 `[P2-MEDIUM]` Hallucinated checklist items presented as native Reonic questions *(domain-inaccuracy)*
- **Location:** `site-visit-copilot\backoffice\src\data\demoVisits.ts:230-308, data_reonic_big_hack\checklist.example.en.json:1-1153`
- **Evidence:** In `site-visit-copilot\backoffice\src\data\demoVisits.ts:230-258`:
Item `garage_roof_asbestos` (`Nebendach / Garage belegbar?`) is treated as a checklist item.
In `site-visit-copilot\backoffice\src\data\demoVisits.ts:296-308`:
Item `main_fuse_rating` (`Absicherung Hausanschluss (Hauptsicherung)`) is treated as a checklist item.
Neither question exists in Reonic's `checklist.example.en.json`. In the backend architecture (`app/pipeline/d3_engine.py`, `rules_dag.py`), asbestos is a regional/statutory safety rule and review flag, not an interactive checklist field.
- **Impact:** Misrepresents Reonic's checklist domain model by inventing form questions that do not exist in the official checklist definition.
- **Recommendation:** Treat asbestos as a D3 risk flag rather than an interactive Reonic checklist item, and drop fabricated questions that have no counterpart in Reonic's template.

#### R28.8 `[P2-MEDIUM]` Hardcoded root-relative image URLs break under subpaths or preview deployments *(deployment-gotcha)*
- **Location:** `site-visit-copilot\backoffice\src\data\demoVisits.ts:36, 216, 537, 1262`
- **Evidence:** In `site-visit-copilot\backoffice\src\data\demoVisits.ts`:
Lines 36, 216, 224, 246, 254, 537, 1262, etc.:
All photo URLs are hardcoded root-relative strings:
`url: '/demo-photos/demo-lindenweg/01_roof_overview_main.jpg'`
`url: '/demo-photos/new-build-clean/01_roof_modern_clean.jpg'`
- **Impact:** If the backoffice SPA is hosted on any non-root path (e.g. GitHub Pages `/repo/`, a preview subpath, or FastAPI mount `/backoffice/`), all image URLs fail with 404 because they bypass Vite asset resolution.
- **Recommendation:** Use Vite asset imports or `new URL('/demo-photos/...', import.meta.url).href` to ensure correct base path resolution regardless of deployment subpath.

#### R28.9 `[P2-MEDIUM]` Document list contains fake 'PDF' and 'REONIC' formats that merely trigger UI modals and toasts *(fake-demo-mocking)*
- **Location:** `site-visit-copilot\backoffice\src\data\demoVisits.ts:800-820, site-visit-copilot\backoffice\src\components\RightSidebar.tsx:476-479`
- **Evidence:** In `site-visit-copilot\backoffice\src\data\demoVisits.ts:800-820`:
`BRF-2026-07` is listed with format `'PDF'`, and `REO-SYNC-4821` with format `'REONIC'`.
In `site-visit-copilot\backoffice\src\components\RightSidebar.tsx:476-479`:
Clicking the PDF item opens `onOpenHouseBrief()` (an HTML modal, not a PDF). Clicking the REONIC item calls `onNotify('Reonic-Synchronisation (REO-SYNC-4821): Checkliste bereit zur Übergabe.')` (a toast message). No PDF or Reonic sync exists.
- **Impact:** Misleads the user into thinking PDF generation and Reonic live sync are operational features when they are purely UI stubs.
- **Recommendation:** Either implement actual PDF export and backend Reonic synchronization or explicitly label them as preview stubs.

#### R28.10 `[P3-NIT]` Frozen static timestamps and unrealistic Hollywood 555 phone numbers *(code-smell)*
- **Location:** `site-visit-copilot\backoffice\src\data\demoVisits.ts:52, 63, 123, 888, 1190`
- **Evidence:** In `site-visit-copilot\backoffice\src\data\demoVisits.ts`:
Line 52: `createdAtLabel: '28. November 2026 um 14:22'`
Line 63: `lastActivityLabel: 'KI Cross-Check · Heute 14:34'`
Line 123: `phone: '+49 30 5550192'`
Line 888: `phone: '+49 30 5550177'`
Line 1190: `phone: '+49 30 5550144'`
- **Impact:** Static hardcoded timestamps show frozen time that looks stale if the demo is run at any other time. The phone numbers use American television 555 area exchanges formatted as German phone numbers.
- **Recommendation:** Use dynamic relative time formatters and valid German test numbers (e.g. BNetzA designated test number ranges).

---

### R29 — Roast 29: Backoffice ChecklistCard (`4.5/10`)

**Summary Roast:** ChecklistCard.tsx looks polished on the surface with its Shopify-inspired pills and colored block bands, but beneath the styling lies a minefield of hackathon shortcuts. Its inline editing suffers from a catastrophic shared-state bug where toggling global editMode binds every Freetext input to a single draftText string, overwriting all fields at once. Reonic schema fidelity is severely compromised: Checkbox multi-select has no editing UI whatsoever (and displays 'kein Foto zugeordnet' when empty), Signature items are permanently locked with 'KI gesperrt' making 100% completion impossible, and the ConditionalAction visibility DAG is completely ignored. To make matters worse, optimistic locking and 409 REVISION_CONFLICT errors are completely unhandled and silently swallowed, and undefined confidence scores render as 'KI · NaN %'.

**Verified Strengths:**
- Clean visual hierarchy inspired by Shopify Polaris with color-coded Reonic block badges, status pills, and prominent short codes.
- Evidence pill inspection allows 1-click modal viewing of both photographic proof and verbatim audio transcripts with timestamps.
- Side-by-side conflict card layout attempts to surface conflicting evidence directly in context rather than hiding it behind nested sub-menus.

#### R29.1 `[P0-BLOCKER]` Shared Single draftText State in Global Edit Mode Corrupts All Freetext Fields Simultaneously *(State Management & Data Corruption)*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:109-110, 244, 320-335`
- **Evidence:** Lines 109-110 declare component-wide draft state: `const [editingItemId, setEditingItemId] = useState<string | null>(null)` and `const [draftText, setDraftText] = useState('')`. At line 244: `const isEditing = editingItemId === item.id || (editMode && item.type !== 'Signature' && item.type !== 'Image')`. Lines 320-327 render `<input type="text" value={draftText} onChange={(e) => setDraftText(e.target.value)} ... />` bound to the single `draftText`.
- **Impact:** When global `editMode` is toggled on, every Freetext item in the checklist is forced into edit mode simultaneously, bound to the same `draftText`. Typing in any input updates all Freetext fields live with the exact same text, erasing existing values and causing catastrophic data corruption during a live demo.
- **Recommendation:** Isolate draft text state per item (e.g. `Record<string, string>`) or extract each checklist item row into an autonomous subcomponent (`ChecklistItemRow`) with its own localized state initialized to `item.value`.

#### R29.2 `[P0-BLOCKER]` Complete Absence of 409 REVISION_CONFLICT and Optimistic Locking UX (Silent Write Failures) *(Concurrency & API Contract Mismatch)*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:20-29, 97-106`
- **Evidence:** `FRONTEND_HANDOFF.md:461` and `README.md:38` specify optimistic concurrency with `409 REVISION_CONFLICT` via `expected_item_revision` and diff resolution. `ChecklistCard.tsx` has zero props, error states, or UI for 409 conflicts. `App.tsx:302` and `App.tsx:342` invoke `void syncItemPatch(visit.id, itemId, value)` without awaiting or checking error responses, while `lib/api.ts:26` omits `expected_item_revision` entirely.
- **Impact:** If another user or background pipeline run updates the visit, the planner's inline edit or conflict resolution is rejected by the server with HTTP 409, but `ChecklistCard` optimistically renders it as saved, locked, and offer-ready. The user is misled, and changes are silently discarded.
- **Recommendation:** Pass mutation error state and conflict rollback callbacks into `ChecklistCard`. When a 409 occurs, display a revision conflict banner or modal showing server vs. local values with an option to force overwrite or re-sync.
- **GitHub Context / Partial Overlap:** While App.tsx:302,342 silent sync failure toasts are tracked in #51, ChecklistCard.tsx's complete lack of 409 REVISION_CONFLICT / optimistic locking diff UX is net-new.

#### R29.3 `[P1-HIGH]` Inability to Edit Checkbox Items and 'kein Foto zugeordnet' Misnomer on Empty Selections *(Functional & Schema Support)*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:140-143, 284-365, 482-501`
- **Evidence:** Lines 284-365 only branch on `isEditing && item.options && item.type === 'Radio'` and `isEditing && item.type === 'Freetext'`. No branch exists for `item.type === 'Checkbox'`. When clicking 'Ändern' (L482) on a Checkbox item (e.g. `hot_water_supply` in `demoVisits.ts:335`), it falls into the non-editing display branch. Furthermore, line 141 in `formatDisplayValue`: `Array.isArray(item.value) ? (item.value.length > 0 ? item.value.join(', ') : '— kein Foto zugeordnet') : item.value` assumes every array is a photo.
- **Impact:** Multi-select Checkbox items cannot be edited, toggled, or saved. Clicking 'Ändern' on a Checkbox field does nothing. Furthermore, any empty Checkbox field (`value: []`) absurdly displays '— kein Foto zugeordnet'.
- **Recommendation:** Implement a Checkbox editor allowing multiple options to be toggled and saved as an array of selected option strings or part IDs. Update `formatDisplayValue` to return '— keine Auswahl' for non-Image array values.

#### R29.4 `[P1-HIGH]` Signature Items Permanently Locked Without Any Human Signing or Unlock Mechanism *(Workflow & Completion Blocker)*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:244, 482, 502-507, 546-550`
- **Evidence:** Lines 502-507 hardcode `<span ...><Lock className="h-3 w-3" /> KI gesperrt</span>` for `item.type === 'Signature'`. Lines 244 and 482 explicitly disable editing (`item.type !== 'Signature'`). There is no button, dialog, or canvas for a human/customer to sign, upload a signature, or mark it as signed.
- **Impact:** Because `Signature` items (e.g. `customer_signature`) cannot be filled by a human in this interface, they remain stuck at `status: 'needs_human'`. As a result, `issueCount` can never reach 0, and the checklist can never achieve 'Vollständig & planungsbereit' (L546).
- **Recommendation:** Add a human verification / signature action (e.g. 'Unterschrift erfassen / bestätigen') so consultants or planners can complete signature items and unblock offer readiness.

#### R29.5 `[P1-HIGH]` Omission of Reonic ConditionalAction Visibility DAG, Title, Description, and Image Multi-Slots *(Reonic Domain & Schema Fidelity)*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:112-137, 210-256, 354-364`
- **Evidence:** Reonic specification (`checklist.types.ts`) mandates `ConditionalAction` DAG visibility (`action: 'show' | 'hide'`, `condition: { type: 'partFilled' }`), `Title` items, `Description` items, and `Image.parts[]` multi-slot uploads. `ChecklistCard.tsx` contains zero logic for `ConditionalAction` or `status: 'hidden'` (violating `FRONTEND_HANDOFF.md:1139`), lacks renderers for `Title`/`Description`, and hardcodes a single button `Demo: HAK-Foto zuordnen` calling `onSimulateHakPhoto` for any missing image item (L354-L364).
- **Impact:** Items conditioned out by `ConditionalAction` are not hidden and artificially inflate the missing denominator. Uploading real Reonic JSON schemas fails or produces broken layouts, and non-HAK image slots are un-fillable.
- **Recommendation:** Filter out hidden items/segments/blocks per `ConditionalAction` rules from both rendering and count denominators. Render display-only `Title` and `Description` items cleanly, and render individual upload slots for `Image` items.

#### R29.6 `[P2-MEDIUM]` Evidence Conflict Resolver Hardcodes Assumptions, Biases Option 0, and Disables Transcript Inspection *(UX & Conflict Resolution)*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:409-476`
- **Evidence:** Line 417 hardcodes `<span ...>Regel: Foto &gt; Schätzung</span>` for every conflict. Lines 420-455 assume conflicts only ever occur between 1 photo (`photoEv`) and 1 transcript (`transcriptEv`). In line 446, `transcriptEv` is rendered as an unclickable `<div>` while `photoEv` is a clickable button. Lines 465-472 style the first conflict option as already selected (`shopify-primary-pill` with `<Check />`) before the user has resolved it.
- **Impact:** Pre-selecting option 0 with a checkmark misleads operators into thinking the conflict is already resolved. Conflicts between two photos or two transcripts fail to render properly, and transcript evidence inside the conflict card cannot be clicked to open the transcript viewer.
- **Recommendation:** Render conflict cards dynamically based on all competing evidence sources, make transcript cards clickable, remove premature checkmarks from options, and eliminate hardcoded heuristic strings.

#### R29.7 `[P2-MEDIUM]` item.confidence !== null Check Renders 'KI · NaN %' on Undefined Confidence *(Rendering & Visual Bug)*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:265-274`
- **Evidence:** Line 270: `item.confidence !== null ? (...) : null`. In JavaScript, if `item.confidence` is `undefined`, `undefined !== null` evaluates to `true`. Line 272 computes `Math.round(undefined * 100)`, which evaluates to `NaN`, rendering `"KI · NaN %"`. Furthermore, when `item.lockedByUser` is true, the confidence badge is removed completely.
- **Impact:** Checklist items with omitted confidence scores display an unsightly and uncalibrated `"KI · NaN %"` badge. Locking an item erases the AI's original confidence audit trail from the UI.
- **Recommendation:** Use `typeof item.confidence === 'number' && !isNaN(item.confidence)` before rendering the badge, and retain the AI confidence score alongside the user-lock badge.

#### R29.8 `[P2-MEDIUM]` Deceptive Grounding Rate: User Entries Counted as Grounded and Empty Lists Show 100% *(Metric Accuracy & Misleading Claims)*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:115-119, 530-536`
- **Evidence:** Lines 115-118 calculate `groundedFilledCount` by including `i.source === 'user'`. Line 532 claims "Jede KI-Antwort an fact_id gebunden" in the summary table, even though user-edited items have no fact_id. Furthermore, when `filledCount === 0`, `groundingRate` defaults to `100 % belegt` in bold green (`#15803D`).
- **Impact:** The UI falsely reports 100% grounding on an empty checklist, and counts human manual entries toward the AI grounding rate metric, misrepresenting compliance to judges and auditors.
- **Recommendation:** Calculate grounding rate solely over AI-filled items (`i.source === 'pipeline'`), and display `0 %` or `—` when no items are filled.

#### R29.9 `[P2-MEDIUM]` Severe Accessibility Violations: Radio Buttons Without ARIA Roles and Unlabeled Inputs *(Accessibility (a11y))*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:164-170, 186-199, 289-306, 320-326`
- **Evidence:** Lines 289-306 render Radio options as raw `<button>` elements without `role="radiogroup"`, `role="radio"`, or `aria-checked`. The Search input (L164-L170) and Freetext input (L320-L326) have no `<label>` or `aria-label`. Filter tabs (L186-L199) lack `role="tablist"` and `aria-selected`. Item headings (L278) are plain `<p>` tags without semantic heading structure.
- **Impact:** Fails WCAG 2.1 AA. Screen-reader users cannot perceive the radio selection state, cannot identify the purpose of text inputs, and have no heading hierarchy to navigate sections.
- **Recommendation:** Implement ARIA radiogroup roles with `aria-checked={selected}`, provide `aria-label` attributes for inputs, use `role="tablist"` on filter tabs, and structure item titles with appropriate heading tags (`<h3>`).

#### R29.10 `[P3-NIT]` Deep Link Jump Fails When Item Filtered Out, Missing Freetext Cancel, and German Pluralization Bug *(UX & Interaction)*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:120-134, 320-340, 549`
- **Evidence:** (1) Lines 120-134 filter items; when `highlightedItemId` is set (e.g. via `onJumpToItem` in `App.tsx:754`), if the item is filtered out by `filter` or `query`, `checklist-item-${itemId}` does not exist in the DOM and `scrollIntoView` fails silently. (2) Freetext editor (L320-L340) lacks an 'Abbrechen' (Cancel) button, Enter-to-save, and Escape-to-cancel. (3) Line 549 hardcodes `${issueCount} Punkte vor Angebot klären`, printing `'1 Punkte'` on singular.
- **Impact:** Deep-linking from flags/tasks to checklist items breaks if a filter is active; keyboard UX for freetext editing is frustrating; noticeable German grammar error on single issue.
- **Recommendation:** Reset filters when `highlightedItemId` changes; add keyboard shortcuts (Enter/Escape) and a cancel button to Freetext editing; conditionally pluralize German text (`issueCount === 1 ? '1 Punkt' : ...`).

---

### R30 — Roast 30: Backoffice PhotoSlots & EvidenceModal (`4.5/10`)

**Summary Roast:** PhotoSlotsCard and EvidenceModal deliver a sleek Shopify-esque facade that looks great in a screenshot, but completely falls apart under genuine user interaction. Manual photo upload is fundamentally broken: clicking 'Manuell hochladen' on ANY missing slot hijacks the upload into 'slot_basement', leaves the clicked slot unfilled, and completely fails CONTEXT.md Goal 4 by never updating checklist items or resolving flags. Once uploaded or classified, photos cannot be reassigned to the right slot because no slot-editing UI exists. The header slot counter has an embarrassing math bug that counts empty optional slots as already filled, while completely hiding optional slots from view. The claimed EXIF/GPS automatic removal is 100% fake (raw browser File is passed directly to createObjectURL), the evidence lightbox lacks visual bounding boxes and PDF rendering, and the modal completely flunks accessibility with zero Escape key handling or focus trapping.

**Verified Strengths:**
- Clean, polished Shopify-inspired visual design with generous rounded-24px cards, smooth hover scaling, and clear quality/risk pill badges.
- Helpful filtering tabs (Alle, Auffällig / Risiko, Fehlende Slots) allowing planners to quickly triage problematic photos and missing required slots.
- EvidenceModal provides side-by-side secondary evidence rendering for conflict resolution (e.g. spoken homeowner statement vs photo evidence).
- Simulated HAK photo quick-action button enables seamless, repeatable demonstration of exception-to-offer resolution in live demos.

#### R30.1 `[P0-BLOCKER]` Photo Upload Hijacks Slot to 'slot_basement' and Fails CONTEXT.md Goal 4 (Checklist Never Updates) *(Functional Bug / Contract Violation)*
- **Location:** `site-visit-copilot/backoffice/src/components/PhotoSlotsCard.tsx:65-86, 156-164 & site-visit-copilot/backoffice/src/App.tsx:485-504`
- **Evidence:** In PhotoSlotsCard.tsx (lines 65-86, 156-164), missing slots invoke fileInputRef.current?.click() without passing the slot ID:
`<button type="button" onClick={() => fileInputRef.current?.click()}><span>Manuell hochladen</span></button>`
In App.tsx (lines 485-504), handleUploadLocalPhoto hardcodes:
`slotId: 'slot_basement', slotLabel: 'Manueller Upload (Backoffice)', linkedItemIds: []`
No checklist items in curr.items are updated or re-evaluated.
- **Impact:** Violates CONTEXT.md Goal 4 ('Let the user refine it: correct a field or add a photo, and the checklist updates'). Clicking 'Manuell hochladen' on missing Zählerschrank or Dachflächen uploads the photo to Kellerzugang ('slot_basement') instead, leaves the targeted slot missing, and fails to update any checklist answers or resolve missing-photo flags.
- **Recommendation:** Pass targetSlotId from PhotoSlotsCard through onUploadLocalPhoto(file: File, targetSlotId?: string). In App.tsx, update visit.items matching the slot, resolve the missing-photo flag, and recalculate checklist completion.

#### R30.2 `[P1-HIGH]` No Photo Reassignment Capability for Misclassified Images *(Functional Bug / UX Gap)*
- **Location:** `site-visit-copilot/backoffice/src/components/PhotoSlotsCard.tsx:170-252`
- **Evidence:** In PhotoSlotsCard.tsx (lines 170-252), each photo card displays slotLabel as a static text span (`<span className="truncate text-[13px] font-semibold text-[#1B1D20]">{photo.slotLabel}</span>`). There is no <select> dropdown, modal action, drag-and-drop handler, or onReassignSlot callback in PhotoSlotsCardProps.
- **Impact:** Consultants and planners cannot correct misclassified photos. If an image was auto-classified incorrectly (e.g., boiler classified as meter cabinet) or uploaded into the wrong slot, the user is permanently locked out of reassigning it, defeating a core premise of the hackathon review workflow.
- **Recommendation:** Add a slot reassignment dropdown/action menu to each photo card calling onReassignPhoto(photoFile: string, newSlotId: string) that updates both the photo's slotId and the corresponding checklist item attachments.

#### R30.3 `[P1-HIGH]` Broken Slots Counter Math and Total Invisibility of Optional Slots *(Display Bug / Mathematical Inconsistency)*
- **Location:** `site-visit-copilot/backoffice/src/components/PhotoSlotsCard.tsx:36-37, 60, 123-128`
- **Evidence:** PhotoSlotsCard.tsx lines 36-37 & 60:
`const filledSlotIds = new Set(photos.map((p) => p.slotId))`
`const missingSlots = slots.filter((s) => s.required && !filledSlotIds.has(s.id))`
`{photos.length} Fotos · {slots.length - missingSlots.length}/{slots.length} Slots`
Furthermore, lines 123-128 only map missingSlots:
`{showMissingSlots && missingSlots.map((slot) => ...)}`
- **Impact:** missingSlots only filters required slots, while slots.length includes optional slots (e.g. slot_garage). As a result, (slots.length - missingSlots.length) counts all empty optional slots as already filled! With 0 photos uploaded, the header falsely claims slots are filled (e.g. '1/7 Slots'). Furthermore, empty optional slots are completely invisible and impossible to upload photos to.
- **Recommendation:** Calculate filled slot count as slots.filter(s => filledSlotIds.has(s.id)).length. Render optional slots in a distinct 'Optionale Slots' section so planners can view them and upload files.

#### R30.4 `[P1-HIGH]` Deceptive Privacy Claim: EXIF/GPS Removal is Completely Fake in Client Upload *(Security / Privacy Deception)*
- **Location:** `site-visit-copilot/backoffice/src/components/PhotoSlotsCard.tsx:115-117 & site-visit-copilot/backoffice/src/App.tsx:485-487`
- **Evidence:** PhotoSlotsCard.tsx lines 115-117:
`<span className="text-[11px] text-[#71717A]">EXIF/GPS beim Upload automatisch entfernt</span>`
App.tsx line 486:
`const objectUrl = URL.createObjectURL(file)`
The raw File instance is directly wrapped in an object URL without reading, parsing, or stripping EXIF tags or GPS metadata.
- **Impact:** Misleading security/privacy claim during code inspection and live demo. If a judge or security auditor checks uploaded photos, all embedded EXIF/GPS geolocation metadata and camera serials remain completely intact in the browser.
- **Recommendation:** Either implement actual client-side canvas re-encoding/piexif tag stripping before storing the blob, or remove the inaccurate claim from the UI.
- **GitHub Context / Partial Overlap:** Backend/iOS EXIF stripping is tracked in #25/#41, whereas this specifically flags Backoffice UI displaying an EXIF-removed promise on a client-only URL.createObjectURL handler that never uploads or strips EXIF.

#### R30.5 `[P1-HIGH]` EvidenceModal Fails WCAG Dialog Patterns (No Escape Key, No Focus Trap, No Scroll Lock) *(Accessibility)*
- **Location:** `site-visit-copilot/backoffice/src/components/EvidenceModal.tsx:20-30`
- **Evidence:** EvidenceModal.tsx lines 20-30:
The modal sets `role="dialog"` and `aria-modal="true"`, but has no `useEffect` or keydown listener for the `Escape` key, no focus trap to prevent `Tab` from cycling behind the modal into background DOM elements, and does not lock body scrolling (`overflow: hidden`).
- **Impact:** Violates WCAG 2.1 SC 2.1.2 (No Keyboard Trap) and WAI-ARIA Modal Dialog patterns. Keyboard-only users cannot dismiss the lightbox with the Escape key, and tabbing leaks into the underlying page.
- **Recommendation:** Add an Escape key event listener in a useEffect, trap focus within the modal container, and set document.body.style.overflow = 'hidden' while open.

#### R30.6 `[P2-MEDIUM]` Lightbox 'Highlight' is Just a Corner Badge without Visual Image Grounding *(UX / Contract Mismatch)*
- **Location:** `site-visit-copilot/backoffice/src/components/EvidenceModal.tsx:58-63 & site-visit-copilot/backoffice/src/components/PhotoSlotsCard.tsx:184`
- **Evidence:** EvidenceModal.tsx lines 58-63:
`<div className="absolute left-4 top-4 inline-flex items-center gap-1.5 rounded-full bg-[#1B1D20]/84 px-3 py-1 text-[12px] font-semibold text-white backdrop-blur-xs"><ShieldAlert className="h-3.5 w-3.5 text-[#FFDA44]" /><span>{evidence.highlightLabel}</span></div>`
PhotoSlotsCard.tsx line 184:
`highlightLabel: photo.riskBadge ?? photo.slotLabel`
- **Impact:** The claimed 'photo highlight' is merely a static text pill badge positioned in the top-left corner of the container. There is no bounding box, coordinate overlay, region zoom, or visual grounding on the image itself. When opened from PhotoSlotsCard, no related transcript quote is linked or shown.
- **Recommendation:** Support optional normalized bounding boxes (e.g. [ymin, xmin, ymax, xmax]) with SVG overlay highlights on the image, and query photo.linkedItemIds to display relevant transcript quotes side-by-side.

#### R30.7 `[P2-MEDIUM]` Zero PDF Support Despite 6 Reonic Slots Allowing Document Attachments *(Domain / Contract Mismatch)*
- **Location:** `site-visit-copilot/backoffice/src/components/PhotoSlotsCard.tsx:68 & site-visit-copilot/backoffice/src/components/EvidenceModal.tsx:51-57`
- **Evidence:** In the Reonic schema (app/mappings/reonic_h360_offer_en.json), 6 of the 18 ImagePart slots (e.g., Vollmacht/power of attorney, meter reading documents) specify allowed_attachment_type: 'Both'.
However, PhotoSlotsCard.tsx line 68 strictly specifies:
`accept="image/jpeg,image/png,image/webp"`
And EvidenceModal.tsx line 53 blindly passes evidence.url into `<img src={evidence.url} />`.
- **Impact:** Backoffice rejects PDF document uploads (Vollmachten, EVU meter documents) permitted by Reonic's schema. If a PDF URL were passed to EvidenceModal, `<img />` fails to render it, with zero iframe, embed, or download fallback.
- **Recommendation:** Expand accept to include application/pdf for slots permitting documents, and render an `<iframe>` or PDF preview viewer with an external link fallback in EvidenceModal.

#### R30.8 `[P2-MEDIUM]` No Broken Image Fallbacks on Photo Thumbnails and Evidence Lightbox *(Robustness / Error Handling)*
- **Location:** `site-visit-copilot/backoffice/src/components/PhotoSlotsCard.tsx:191 & site-visit-copilot/backoffice/src/components/EvidenceModal.tsx:53-57, 115-119`
- **Evidence:** In PhotoSlotsCard.tsx line 191:
`<img src={photo.url} alt={photo.slotLabel} loading="lazy" className="h-full w-full object-cover ..." />`
In EvidenceModal.tsx lines 53-57 & 115-119:
`<img src={evidence.url} alt={evidence.file ?? title} ... />`
No onError callback or fallback image state is defined on any <img> element.
- **Impact:** If a demo photo fails to load (e.g., missing public asset, network glitch, or revoked blob URL), the user sees a broken image icon. In the lightbox, it results in an empty black rectangle with no retry action or error indication.
- **Recommendation:** Add an onError fallback state rendering a fallback icon (e.g., ImageIcon) with a 'Bild konnte nicht geladen werden' message.

#### R30.9 `[P2-MEDIUM]` Backoffice Truncates 18 Reonic ImagePart Slots to 7 Hardcoded Mock Slots *(UI / Contract Mismatch)*
- **Location:** `site-visit-copilot/backoffice/src/data/demoVisits.ts:483-532 & site-visit-copilot/backoffice/src/components/PhotoSlotsCard.tsx:120-166`
- **Evidence:** The backend pipeline and README boast support for 'all 18 Reonic ImagePart slots' (e.g., scaffolding areas, roof tile closeup, open meter cabinet, HAK, indoor/outdoor heat pump paths).
In contrast, demoVisits.ts only configures 7 hardcoded slots for Lindenweg (lines 483-532) and 4 for the clean demo visit. PhotoSlotsCard has no block grouping, segment hierarchy, or pagination for 18 slots.
- **Impact:** The backoffice UI is disconnected from the backend's full 18-ImagePart compile schema. If the full 18 slots are supplied, PhotoSlotsCard dumps them in an unorganized flat 3-column grid without segment grouping.
- **Recommendation:** Organize PhotoSlotsCard by Checklist Block/Segment (PV Dach, Zählerschrank, Wärmepumpe) to accurately represent all 18 Reonic ImagePart slots as compiled by the backend projector.

#### R30.10 `[P3-NIT]` Ambiguous Action Buttons for Assistive Technologies in PhotoSlotsCard *(Accessibility)*
- **Location:** `site-visit-copilot/backoffice/src/components/PhotoSlotsCard.tsx:156-163, 174-188`
- **Evidence:** PhotoSlotsCard.tsx lines 156-163:
`<button type="button" onClick={() => fileInputRef.current?.click()} className="shopify-pill-btn justify-center py-1 text-[12px]"><Upload className="h-3 w-3" /><span>Manuell hochladen</span></button>`
Photo thumbnail button lines 174-188 has no explicit aria-label describing the inspected slot.
- **Impact:** Screen readers announce identical 'Manuell hochladen' buttons repeatedly with zero context on which slot is missing. The photo inspection button lacks descriptive action text (e.g. 'Beleg für Zählerschrank vergrößern').
- **Recommendation:** Add aria-label={`Foto für ${slot.label} manuell hochladen`} to slot upload buttons and aria-label={`Beleg für ${photo.slotLabel} im Inspektor öffnen`} to photo preview buttons.

---

### R31 — Roast 31: Backoffice Status, Flags & RightSidebar (`4.8/10`)

**Summary Roast:** StatusAndFlagsCard and RightSidebar present an attractive, Shopify-polished facade that unfortunately masks deep architectural disconnections from the core Python/ClickHouse backend. While the backend boasts an Empirical-Bayes D3 flywheel and an SSE-driven flag patch endpoint (`PATCH /api/visits/{id}/flags/{flag_id}`), the backoffice frontend completely ignores both: flag clicks are purely ephemeral React in-memory state updates, and D3 Bayesian priors are never displayed or updated. Critical statutory hazards (asbestos criminal liability and mandatory VDE 4100 meter cabinet replacements) are trivialized to generic 'Abhaken' toggles with no audit notes or item locking, while the primary review gate permits instant approval of hazard-riddled visits. Compounding this, un-guarded phone string manipulations and un-synchronized draft notes introduce runtime crash risks and cross-visit data contamination.

**Verified Strengths:**
- Polished Shopify Polaris-inspired design system with clean micro-interactions, badge styling, and clear typography.
- Explicit representation of German regulatory concepts (VDE-AR-N 4100 meter cabinet rules, GefStoffV asbestos risk, and TA-Lärm acoustic constraints) in flag domain content.
- Clear visual indication of evidence links, including thumbnail previews and jump-to-item highlighting in the checklist.
- Comprehensive team ownership and workflow stage handoff model (Support Lisa -> Planner Christoph -> Sales Jonas).

#### R31.1 `[P0-BLOCKER]` Flag resolutions never persist to backend and do not trigger ClickHouse D3 Bayesian prior updates *(Contract mismatch / Silent Failure)*
- **Location:** `site-visit-copilot\backoffice\src\components\StatusAndFlagsCard.tsx:362-370, App.tsx:575-594, lib/api.ts:1-37`
- **Evidence:** `StatusAndFlagsCard.tsx:362-370`:
```tsx
{flag.id !== 'flag_hot_water' && flag.id !== 'flag_hak_missing' && (
  <button
    type="button"
    onClick={() => onToggleFlagResolved(flag.id)}
    className="rounded-full border border-[#E5E5E5] bg-white px-2.5 py-1 text-[12px] font-medium text-[#4A4A4A] hover:bg-[#F5F5F5] cursor-pointer"
  >
    {flag.resolved ? 'Wieder öffnen' : 'Abhaken'}
  </button>
)}
```
In `App.tsx:575-594`:
```tsx
function handleToggleFlagResolved(flagId: string) {
  const now = nowTimeString()
  updateCurrentVisit((curr) => ({
    ...curr,
    lastActivityLabel: `Christoph Thiel · ${now}`,
    flags: curr.flags.map((f) =>
      f.id === flagId ? { ...f, resolved: !f.resolved } : f,
    ),
    ...
```
In `lib/api.ts:1-74`: No flag patch API function exists. Only `syncItemPatch` is defined.
- **Impact:** The backend provides `PATCH /api/visits/{visit_id}/flags/{flag_id}` (`routes.py:466`) that drives `d3_engine.confirm_flag_and_update_flywheel` (`orchestrator.py:1798`) to recalculate ClickHouse Empirical Bayes posteriors and stream SSE `d3_update` events. In the backoffice frontend, toggling a flag strictly mutates local in-memory React state, never calls the backend flag endpoint, never triggers the Bayesian flywheel, and lacks an SSE listener. In a real deployment or on page refresh, all flag resolutions are lost and priors remain frozen.
- **Recommendation:** Implement `patchFlag(visitId, flagId, { status, actor, resolution_note })` in `lib/api.ts` pointing to `PATCH /api/visits/{id}/flags/{flag_id}`. Call this endpoint in `handleToggleFlagResolved` and connect the frontend to the SSE event bus `/api/visits/{id}/events` to update D3 prior cards live.

#### R31.2 `[P1-HIGH]` Severe statutory hazards (Asbestos & VDE 4100 meter cabinet) lack structured resolution and audit notes *(Domain inaccuracies / Safety & Compliance)*
- **Location:** `site-visit-copilot\backoffice\src\components\StatusAndFlagsCard.tsx:362-370`
- **Evidence:** `demoVisits.ts:632-666`:
```ts
id: 'flag_asbestos',
level: 'high',
title: 'Möglicher Asbest auf Garagendach',
text: 'Wellfaserzementplatten auf Garage (Baujahr 1968). PV-Montage rechtlich unzulässig ohne Asbest-Negativbefund.',
...
id: 'flag_meter',
level: 'high',
title: 'Zählerschrank-Tausch zwingend erforderlich',
text: 'Alte Zählertafel mit Schraubsicherungen und Ferraris-Zähler ohne SLS/ÜSS-Platz.',
```
In `StatusAndFlagsCard.tsx:362-370`, both fall through to:
```tsx
<button onClick={() => onToggleFlagResolved(flag.id)}>
  {flag.resolved ? 'Wieder öffnen' : 'Abhaken'}
</button>
```
- **Impact:** Under German law (GefStoffV / TRGS 519), mounting solar panels on asbestos-containing corrugated roofs is a criminal offense, and VDE-AR-N 4100 mandates complete meter cabinet retrofits for grid connection (+€2.4k–€3.2k). Trivializing these high-liability hazards to a simple toggle button without requiring a structured resolution reason (e.g. 'Garage excluded from PV layout' vs 'Negative asbestos lab certificate') or updating underlying checklist fields creates substantial commercial and legal exposure.
- **Recommendation:** For high-risk statutory flags, replace the generic 'Abhaken' button with a structured modal or disposition dropdown requiring the reviewer to record an auditable note, select a resolution pathway (e.g. 'Excluded from mounting' or 'Scope added to offer'), and automatically lock the corresponding checklist item.

#### R31.3 `[P1-HIGH]` Premature approval gate bypass allows unverified visits with high-risk flags to be marked as approved *(Business Logic / Gating Defect)*
- **Location:** `site-visit-copilot\backoffice\src\components\StatusAndFlagsCard.tsx:96-111, App.tsx:249-270`
- **Evidence:** `StatusAndFlagsCard.tsx:96-111`:
```tsx
<button
  type="button"
  onClick={() =>
    onChangeReviewStatus(isApproved ? 'needs_review' : 'approved')
  }
  className="shopify-primary-pill rounded-r-none pr-3"
>
  {isApproved ? (
    <>
      <Check className="h-3.5 w-3.5" />
      <span>Geprüft (Zurücksetzen)</span>
    </>
  ) : (
    <span>Als „geprüft“ markieren</span>
  )}
</button>
```
In `App.tsx:258-270`:
```ts
reviewStatus: status,
workflowStage: status === 'approved' ? 'offer_ready' : ...,
currentOwnerId: status === 'approved' ? 'sales-jonas' : ...,
```
- **Impact:** The primary action button 'Als „geprüft“ markieren' has zero gating. A reviewer can click it while 3 critical high-risk flags (`flag_asbestos`, `flag_meter`, `flag_hot_water`) and missing photos remain completely open. This moves the workflow to `offer_ready` and reassigns ownership to Sales Jonas. The header displays 'Geprüft & für Planung freigegeben' with a green checkmark while open red hazard flags are rendered directly beneath it.
- **Recommendation:** Disable or require explicit override confirmation on 'Als „geprüft“ markieren' whenever `highCount > 0` or `openFlags.length > 0`. Prevent transitions to `offer_ready` while unresolved high-risk blockers persist.

#### R31.4 `[P1-HIGH]` Un-guarded `phone.replace` call in `RightSidebar.tsx` causes fatal React runtime crash if phone is missing *(Null-dereference / Crash Risk)*
- **Location:** `site-visit-copilot\backoffice\src\components\RightSidebar.tsx:243-248`
- **Evidence:** `RightSidebar.tsx:243-248`:
```tsx
<a
  href={`tel:${visit.customer.phone.replace(/\s+/g, '')}`}
  className="flex items-center gap-1.5 text-[#4A4A4A] hover:text-[#1A1A1A]"
>
  <Phone className="h-3.5 w-3.5 shrink-0 text-[#616161]" />
  <span>{visit.customer.phone}</span>
</a>
```
- **Impact:** `visit.customer.phone` is called directly with `.replace(...)` without optional chaining or a null check. If a visit intake arrives with an empty, null, or undefined phone number (e.g. web inquiries without telephone), this expression immediately throws `Uncaught TypeError: Cannot read properties of undefined (reading 'replace')`, crashing the entire React sidebar during execution.
- **Recommendation:** Use safe optional chaining and fallback: `href={visit.customer.phone ? \`tel:\${visit.customer.phone.replace(/\\s+/g, '')}\` : '#'}` and render a placeholder if the phone number is missing.

#### R31.5 `[P1-HIGH]` One-sided conflict resolution button ignores transcript evidence and hides contradictory quotes *(UX / Domain Logic)*
- **Location:** `site-visit-copilot\backoffice\src\components\StatusAndFlagsCard.tsx:215-240, 320-328`
- **Evidence:** `StatusAndFlagsCard.tsx:320-328`:
```tsx
{!flag.resolved && flag.id === 'flag_hot_water' && (
  <button
    type="button"
    onClick={onResolveHotWaterWithPhoto}
    className="shopify-primary-pill px-3 py-1.5 text-[12px]"
  >
    <Check className="h-3.5 w-3.5" />
    <span>Foto vertrauen (Speicher)</span>
  </button>
)}
```
In `StatusAndFlagsCard.tsx:215-240`, only `photoEv` is rendered as a thumbnail; the conflicting transcript quote (`transcriptEv`) is completely omitted from the card list view.
- **Impact:** On the conflict flag `flag_hot_water` (photo showing a tank vs transcript quote where homeowner mentions a 'kleiner Durchlauferhitzer'), only one resolution is offered: 'Foto vertrauen (Speicher)'. If the physical tank in the photo is actually an old decommissioned tank and the homeowner was right, the reviewer cannot choose the transcript option from this card. Furthermore, because the quote is not rendered in the card, the reviewer cannot evaluate the contradiction without opening a secondary modal.
- **Recommendation:** Render both conflicting evidence sources side-by-side (photo thumbnail + verbatim transcript quote) and provide balanced resolution buttons ('Foto übernehmen' vs 'Aussage übernehmen' vs 'Vor Ort nachfragen').

#### R31.6 `[P2-MEDIUM]` Hardcoded '100 % verifiziert' Belegquote presents misleading metric when items lack grounding *(Misleading claims / Fake stubs)*
- **Location:** `site-visit-copilot\backoffice\src\components\RightSidebar.tsx:370-376`
- **Evidence:** `RightSidebar.tsx:370-376`:
```tsx
<div className="flex items-center justify-between gap-2">
  <dt className="flex items-center gap-2 text-[#4A4A4A]">
    <Sparkles className="h-4 w-4 text-[#616161]" />
    <span>Belegquote</span>
  </dt>
  <dd className="font-medium text-[#15803D]">100 % verifiziert</dd>
</div>
```
- **Impact:** In Section 5 ('Analyse & Qualität'), the Belegquote is hardcoded as `100 % verifiziert` in green text. Even when a visit has missing mandatory photos (`flag_hak_missing`), ungrounded checklist items, or unverified facts, the UI statically claims 100% verification to judges and planners.
- **Recommendation:** Compute Belegquote dynamically from the visit: `const groundedPct = Math.round((visit.items.filter(i => i.evidence.length > 0).length / Math.max(visit.items.length, 1)) * 100)` and render the calculated percentage.

#### R31.7 `[P2-MEDIUM]` Unsynchronized `draftNotes` state in `RightSidebar.tsx` leaks previous visit notes into subsequent visits *(React Lifecycle / State Sync)*
- **Location:** `site-visit-copilot\backoffice\src\components\RightSidebar.tsx:52-53`
- **Evidence:** `RightSidebar.tsx:52-53`:
```tsx
const [editingNotes, setEditingNotes] = useState(false)
const [draftNotes, setDraftNotes] = useState(visit.notes)
```
- **Impact:** `useState(visit.notes)` executes only on initial component mount. When the active visit changes in `App.tsx` via `handleNavigateVisit` or the visit drawer, `draftNotes` retains the text of the previously viewed visit. If a planner was editing notes or opens the editor after switching visits, clicking 'Speichern' overwrites the new visit's notes with the old visit's text, causing cross-customer data corruption.
- **Recommendation:** Sync state with prop changes using `useEffect(() => { setDraftNotes(visit.notes) }, [visit.id, visit.notes])` or give `RightSidebar` a `key={visit.id}` in `App.tsx` to force remounting on visit switches.

#### R31.8 `[P2-MEDIUM]` Missing optional chaining on `visit.houseBrief.topTakeaways` risks crash on accordion expansion *(Null-dereference / Crash Risk)*
- **Location:** `site-visit-copilot\backoffice\src\components\RightSidebar.tsx:413-415`
- **Evidence:** `RightSidebar.tsx:413-415`:
```tsx
{showBriefDetails && (
  <div className="rounded-xl border border-[#E5E5E5] bg-white p-3 text-[12.5px] space-y-2">
    <p className="font-semibold text-[#1A1A1A]">{visit.houseBrief.headline}</p>
    <ul className="list-disc space-y-1 pl-4 text-[#4A4A4A]">
      {visit.houseBrief.topTakeaways.map((point) => (
        <li key={point}>{point}</li>
      ))}
    </ul>
```
- **Impact:** `visit.houseBrief.topTakeaways.map(...)` does not use optional chaining (`visit.houseBrief?.topTakeaways?.map`). If an ingested visit from the backend does not include a pre-compiled `houseBrief` object or if `topTakeaways` is null/undefined, expanding the '5-Minuten-Objektbrief' section throws an uncaught TypeError that crashes the sidebar.
- **Recommendation:** Add optional chaining and default fallback: `(visit.houseBrief?.topTakeaways ?? []).map((point) => ...)`.

#### R31.9 `[P2-MEDIUM]` Excessive sidebar vertical bloat buries primary Reonic export actions below the fold *(Information Overload / Visual Hierarchy)*
- **Location:** `site-visit-copilot\backoffice\src\components\RightSidebar.tsx:84-493`
- **Evidence:** `RightSidebar.tsx:84-493`:
The sidebar stacks 8 distinct vertical modules in a single column:
1. `Zuständigkeit & Stand` (lines 86-154)
2. `Interne Notizen` (lines 156-206)
3. `Kunde` (lines 208-270)
4. `Objektadresse & Gebäudedaten` (lines 272-314)
5. `Berater vor Ort` (lines 316-334)
6. `Analyse & Qualität` (lines 336-427)
7. `Tags` (lines 429-464)
8. `Dokumente & Exporte` (lines 466-492)
- **Impact:** The right sidebar suffers from extreme vertical bloat (>1,400px height), pushing the critical 'Dokumente & Exporte' actions (JSON and PDF exports for Reonic handover) far below the fold on standard displays. Furthermore, contact buttons ('CS-Klärung öffnen', 'Foto-Link senden') duplicate controls in the `WorkflowHandoffBar` and `CustomerSupportPanel`, while property specifications duplicate data from `ChecklistCard`.
- **Recommendation:** Move 'Dokumente & Exporte' to the top or into the main action header, consolidate redundant customer contact buttons into a unified action menu, and use tabs or collapsible accordions for building metadata.

#### R31.10 `[P3-NIT]` Hardcoded consultant name ('Uwe') and initials ('UL') break multi-consultant support *(Code quality / Hardcoding)*
- **Location:** `site-visit-copilot\backoffice\src\components\StatusAndFlagsCard.tsx:143-144, RightSidebar.tsx:321-322`
- **Evidence:** `StatusAndFlagsCard.tsx:143-144`:
```tsx
<Clock className="h-4 w-4 text-[#B45309]" />
<span>Status: In Rückfrage mit Uwe</span>
```
`RightSidebar.tsx:321-322`:
```tsx
<span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#1A1A1A] text-[11px] font-semibold text-white">
  UL
</span>
```
- **Impact:** The consultant's name ('Uwe') is hardcoded in the CTA status dropdown, and the initials ('UL') are hardcoded in the sidebar consultant avatar. If any other consultant is assigned in the database, the UI displays inaccurate names and initials, signaling brittle demo mock code to code reviewers.
- **Recommendation:** Derive the status label and initials dynamically: `visit.consultant.name ? visit.consultant.name.split(' ').map(n => n[0]).join('') : '??'`.

---

### R32 — Roast 32: Backoffice Modals & WorkflowHandoffBar (`3.8/10`)

**Summary Roast:** BackofficeModals and WorkflowHandoffBar look polished on the surface, but underneath lies a minefield of cosmetic stubs and broken contracts. The follow-up SMS/Push button makes zero network requests and purely fakes activity in React memory; the Eval Scorecard shamelessly advertises ClickHouse eval_runs while rendering a static hardcoded array; the Reonic export generates an ad-hoc JSON blob that violates the backend's strict Pydantic schema; and the entire UI is trapped in a 3-visit sandbox with no new visit ingestion or sync-pack/D3 inspection modals. It's a high-fidelity facade that would crumble under 30 seconds of live judge DevTools inspection.

**Verified Strengths:**
- Visual styling and typography align well with modern enterprise B2B tools, featuring clean badges, responsive status indicators, and clear typography.
- The 5-stage workflow stepper concept (Vor-Ort -> KI-Check -> Klärung -> Planung -> Angebot) accurately reflects solar/heat pump installation operational handoffs.
- Customer Support vs Planner workspace role view toggling provides clean separation of concerns between technical reviewers and customer-facing teams.
- Backoffice queue in VisitListDrawer provides intuitive filtering between 100% complete visits and praxis-exception submissions.

#### R32.1 `[P0-BLOCKER]` Fake Follow-Up Dispatch ('Nachforderung absenden') Claims SMS/Push but Executes Zero Network Calls *(Fake / Stubbed Functionality)*
- **Location:** `BackofficeModals.tsx:291-300 & App.tsx:700-716`
- **Evidence:** In `BackofficeModals.tsx` lines 291-300:
```tsx
<button
  type="button"
  onClick={() => {
    onSend(recipient, message)
    onClose()
  }}
  className="shopify-primary-pill"
>
  <Send className="h-3.5 w-3.5" />
  <span>Nachforderung absenden</span>
</button>
```
Wired in `App.tsx` lines 700-716:
```ts
function handleSendFollowUp(recipient: 'uwe' | 'customer', message: string) {
  const now = nowTimeString()
  const targetLabel = recipient === 'customer' ? 'Hausbesitzer (SMS)' : 'Uwe (Vor-Ort App)'
  updateCurrentVisit((curr) => ({
    ...curr,
    lastActivityLabel: `Nachforderung gesendet · ${now}`,
    timeline: [
      {
        id: `ev-${Date.now()}`,
        dateGroup: 'Heute · 28. Nov. 2026',
        time: now,
        kind: 'follow_up',
        role: 'support',
        author: 'Sophie Lindner (Support)',
        text: `Nachforderung an ${targetLabel}: "${message.slice(0, 100)}${message.length > 100 ? '...' : ''}"`,
        badge: 'SMS / Push',
      },
      ...curr.timeline,
    ],
  }))
  notify(`Nachforderung an ${targetLabel} gesendet`)
}
```
- **Impact:** The UI claims to send a 'Sicherer Upload-Link (SMS)' to the homeowner or 'Push + Sprachhinweis' to Uwe's iOS app. In reality, it triggers ZERO network calls, generates no tokenized links, contacts no backend or notification API, and only appends a dummy item to local React state. Any network inspector or judge checking DevTools during a live demo will immediately catch this as pure mock theater.
- **Recommendation:** Wire `FollowUpModal` to a real backend dispatch endpoint (e.g. `POST /api/visits/{id}/outreach` or `/notifications`), generate an actual secure upload token URL, and handle real HTTP loading/error states.
- **GitHub Context / Partial Overlap:** Real homeowner SMS is parked in #15, but this finding is kept because the UI actively pretends SMS/Push dispatch succeeded with zero network calls.

#### R32.2 `[P0-BLOCKER]` EvalScorecardModal Fakes ClickHouse `eval_runs` Integration with Hardcoded Static Array *(Misleading Marketing / Fake Telemetry)*
- **Location:** `BackofficeModals.tsx:16, 318-326, 348-351 & app/api/routes.py:590-601`
- **Evidence:** In `BackofficeModals.tsx` lines 348-351:
```tsx
<p className="flex items-center gap-1 text-[12px] text-[#616161]">
  <Database className="h-3 w-3" />
  ClickHouse `eval_runs` · Transparente Qualitätsmessung inkl. Schwächen
</p>
```
Backed by lines 16 & 318-326:
```ts
import { EVAL_BENCHMARK_METRICS, TEAM_OWNERS } from '@/data/demoVisits'
...
const avgAccuracy = Math.round(
  EVAL_BENCHMARK_METRICS.reduce((acc, m) => acc + m.fieldAccuracy, 0) /
    EVAL_BENCHMARK_METRICS.length,
)
```
Meanwhile, FastAPI backend in `app/api/routes.py` lines 590-601 implements a real `GET /eval` endpoint querying live ClickHouse benchmark metrics:
```python
@router.get("/eval")
async def get_eval_summary(pipeline: PipelineDep, suite_id: Annotated[str | None, Query()] = None) -> dict[str, Any]:
    """Return live ClickHouse 10-bin ECE calibration, leaderboard, and cost-saved metrics."""
```
- **Impact:** The modal claims to present live ClickHouse `eval_runs` telemetry, but it completely ignores the backend's `GET /eval` route and instead displays hardcoded synthetic numbers from a static JavaScript array in `demoVisits.ts`. This constitutes deceptive hackathon smoke-and-mirrors that fails code inspection.
- **Recommendation:** Fetch real benchmark results from `GET /eval` inside `EvalScorecardModal` using `useEffect` or React Query, displaying actual ClickHouse calibration bins and leaderboard metrics instead of static fixture mocks.

#### R32.3 `[P1-HIGH]` Reonic Export Bypasses Backend `ReonicStrictExport` Endpoint & Emits Invalid Schema Without Preview *(Contract Mismatch / Missing Preview)*
- **Location:** `BackofficeModals.tsx, App.tsx:718-729, api.ts:39-74 & app/contracts/ui_views.py:598-605`
- **Evidence:** In `App.tsx` lines 718-729 & `api.ts` lines 39-74:
```ts
function handleExportJson() {
  const payload = buildReonicExportPayload(visit)
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  ...
}

export function buildReonicExportPayload(visit: VisitRecord) {
  return {
    visit_id: visit.id,
    order_number: visit.orderNumber,
    project_code: visit.customer.projectCode,
    review_status: visit.reviewStatus,
    exported_at: new Date().toISOString(),
    items: Object.fromEntries(visit.items.map(...)),
    flags: visit.flags.map(...),
  }
}
```
Contrast with backend `app/api/routes.py` line 543 and `app/contracts/ui_views.py` lines 598-605:
```python
class ReonicStrictExport(BaseModel):
    """Zero-leakage export containing verbatim Reonic Checklist X UUIDs only."""
    model_config = ConfigDict(extra="forbid")
    checklistType: ChecklistParentType = "h360Offer"
    templateName: str | None = None
    answers: dict[str, ReonicExportAnswer] = Field(default_factory=dict)
```
- **Impact:** The backoffice provides no preview modal for Reonic export and completely bypasses the backend route `GET /visits/{visit_id}/export/reonic`. The client-side `buildReonicExportPayload` produces an ad-hoc JSON structure with unmapped fields (`visit_id`, `items`, `flags`) that directly violates the strict `extra="forbid"` Pydantic schema in `ReonicStrictExport`, meaning the exported JSON cannot be ingested by Reonic.
- **Recommendation:** Implement a dedicated `ReonicExportPreviewModal` that calls `GET /visits/{visit_id}/export/reonic`, previews the mapped Checklist X UUIDs and answers, and allows downloading the strictly validated export artifact.

#### R32.4 `[P1-HIGH]` Workflow Stepper Allows Bypassing Quality Gates to Auto-Approve Incomplete Visits *(Workflow Integrity / Gate Bypass)*
- **Location:** `WorkflowHandoffBar.tsx:137-184 & App.tsx:182-186`
- **Evidence:** In `WorkflowHandoffBar.tsx` lines 137-184:
```tsx
{STAGES.map((stage, idx) => {
  ...
  return (
    <button
      key={stage.id}
      type="button"
      onClick={() => onChangeWorkflowStage(stage.id)}
      ...
```
Wired in `App.tsx` lines 182-186:
```ts
updateCurrentVisit((curr) => ({
  ...curr,
  workflowStage: stage,
  reviewStatus: stage === 'offer_ready' ? 'approved' : curr.reviewStatus,
  ...
}))
```
Meanwhile, task list flags tasks with `task.blockingOffer && !task.done` (lines 264-268):
```tsx
{task.blockingOffer && !task.done && (
  <span className="rounded-full bg-[#FEE2E2] px-2 py-0.5 text-[10.5px] font-semibold text-[#B91C1C]">
    Blockiert Angebot
  </span>
)}
```
- **Impact:** The UI advertises a strict completeness and quality gate, yet all 5 stepper buttons are unconstrained interactive buttons. Any user can click '5. Angebot' at any time, which unconditionally sets `reviewStatus: 'approved'`, completely bypassing unfinished tasks that explicitly say 'Blockiert Angebot' and unresolved critical flags.
- **Recommendation:** Disable or guard workflow transitions when blocking conditions exist (`hasBlockingTasks`, unresolved critical flags, or missing HAK photo), requiring explicit supervisor override or confirmation.

#### R32.5 `[P1-HIGH]` Zero New Visit Creation or Ingestion Flow in Backoffice UI *(Missing Feature / Ingestion Gap)*
- **Location:** `BackofficeModals.tsx:39-189 & app/api/routes.py:327-337`
- **Evidence:** `BackofficeModals.tsx` lines 39-189 (`VisitListDrawer`):
```tsx
export function VisitListDrawer({
  open,
  visits,
  activeVisitId,
  onSelectVisit,
  onClose,
}: VisitListDrawerProps) { ... }
```
FastAPI backend route in `app/api/routes.py` lines 327-337:
```python
@router.post("/visits", status_code=201, response_model=ChecklistYView)
def create_visit(intake: D1Intake, pipeline: PipelineDep) -> ChecklistYView: ...
```
- **Impact:** The Backoffice has zero visit creation or ingestion flow. `VisitListDrawer` is purely a read-only list over static mock records. There is no modal, form, or button to trigger `POST /visits`, upload customer data, or ingest a real site visit. As a result, the entire backoffice is a closed sandbox locked to the 3 demo cases.
- **Recommendation:** Add a 'Neuer Besuch' / 'Besuch importieren' action and modal to `VisitListDrawer` that accepts D1 intake JSON or photo payloads and invokes `POST /visits`.

#### R32.6 `[P1-HIGH]` Offline Sync Pack and ClickHouse D3 Decision Preview Modals Completely Missing in UI *(Missing Feature / Feature Gap)*
- **Location:** `BackofficeModals.tsx & app/api/routes.py:554-563`
- **Evidence:** Backend routes in `app/api/routes.py` lines 554-563:
```python
@router.post("/d3/preview", response_model=CompiledDecisionBatch)
async def preview_d3(intake: D1Intake, pipeline: PipelineDep) -> CompiledDecisionBatch:
    """Run instant <5 ms ClickHouse D3 pre-visit preview without persisting a visit."""
    ...

@router.get("/visits/{visit_id}/sync-pack", response_model=SyncPackResponse)
def get_sync_pack(visit_id: str, pipeline: PipelineDep) -> SyncPackResponse:
    """Serve compact (<150 KB) offline basement sync pack for field co-pilot."""
    ...
```
Search across all files in `backoffice/src` confirms zero occurrences of `d3` or `sync-pack` / `sync_pack`.
- **Impact:** Two of the backend's core value propositions—the <5ms ClickHouse D3 pre-visit decision preview and the <150KB offline basement sync pack—are completely invisible and unrepresented in the backoffice. Staff and judges cannot preview pre-visit decisions or inspect the offline sync pack payload.
- **Recommendation:** Create a `SyncPackModal` and `D3PreviewModal` in `BackofficeModals.tsx` to let backoffice staff inspect the compiled D3 decision rules and download/test the offline mobile sync pack.

#### R32.7 `[P2-MEDIUM]` Workflow Handoff Operations (Stage, Owner, Tasks) Are Ephemeral and Never Persisted *(Data Persistence / State Management)*
- **Location:** `WorkflowHandoffBar.tsx:112, 141, 236 & src/lib/api.ts:1-74`
- **Evidence:** In `WorkflowHandoffBar.tsx`:
- Line 112: `onChange={(e) => onChangeOwner(e.target.value)}`
- Line 141: `onClick={() => onChangeWorkflowStage(stage.id)}`
- Line 236: `onClick={() => onToggleTask(task.id)}`
In `App.tsx`:
- `handleChangeOwner` (line 136)
- `handleChangeWorkflowStage` (line 173)
- `handleToggleTask` (line 202)
All three only update local `useState` via `updateCurrentVisit(...)`. In `src/lib/api.ts`, only `syncItemPatch` is defined; there are no API functions for workflow stage, owner, or tasks.
- **Impact:** All workflow operations performed in `WorkflowHandoffBar` are purely ephemeral in-memory React state. Refreshing the browser or switching away immediately wipes out owner handoffs, completed task states, and stage progressions. Nothing is saved to SQLite or the backend.
- **Recommendation:** Add backend persistence endpoints (e.g. `PATCH /visits/{id}/workflow` or `PATCH /visits/{id}/handoff-tasks/{taskId}`) and wire `WorkflowHandoffBar` callbacks to update the backend database.

#### R32.8 `[P2-MEDIUM]` FollowUpModal Hardcodes HAK Message for All Visits and Discards Drafts on Close *(State Management / UX Bug)*
- **Location:** `BackofficeModals.tsx:201-206`
- **Evidence:** In `BackofficeModals.tsx` lines 201-205:
```tsx
const [recipient, setRecipient] = useState<'uwe' | 'customer'>('customer')
const [message, setMessage] = useState(
  'Bitte noch 1 scharfes Foto vom Hausanschlusskasten (HAK) mit lesbarer Hauptsicherung sowie eine neue Aufnahme vom Kellerzugang mit Licht über unseren sicheren Upload-Link senden.',
)
```
Combined with line 206: `if (!open) return null`.
- **Impact:** 1) The follow-up message is hardcoded to HAK and Kellerzugang regardless of the active visit's actual missing data (e.g. Visit 2 has a missing Dachdeckung detail, Visit 3 has meter cabinet issues).
2) Because the component unmounts whenever `open` is false, closing the modal immediately discards any custom message typed by the user, resetting it back to the HAK template on next open.
- **Recommendation:** Contextualize the default follow-up draft based on `visit.flags.filter(f => !f.resolved)` or missing item IDs, and elevate draft state to parent or retain it across modal open/close cycles.

#### R32.9 `[P2-MEDIUM]` Task Jump ('Zum Feld →') Silently Fails When ChecklistCard Is Filtered or Searched *(DOM / Component Sync Bug)*
- **Location:** `WorkflowHandoffBar.tsx:282, App.tsx:754-765 & ChecklistCard.tsx:107-108`
- **Evidence:** In `WorkflowHandoffBar.tsx` line 282:
```tsx
<button
  type="button"
  onClick={() => onJumpToItem(task.linkedItemId!)}
  ...
```
Wired in `App.tsx` lines 754-765:
```ts
function handleJumpToItem(itemId: string) {
  if (roleView === 'support') setRoleView('overview')
  setHighlightedItemId(itemId)
  window.setTimeout(() => {
    const el = document.getElementById(`checklist-item-${itemId}`)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, 50)
  ...
}
```
In `ChecklistCard.tsx` line 107-108:
```tsx
const [filter, setFilter] = useState<FilterTab>('all')
const [query, setQuery] = useState('')
```
- **Impact:** If the user has filtered `ChecklistCard` (e.g. tab set to 'missing' or 'issues', or a search query typed), the DOM node `checklist-item-${itemId}` does not exist in the DOM. `handleJumpToItem` does not clear the filter or search query, and the hardcoded 50ms timeout races against React DOM rendering. The jump fails silently with zero user feedback.
- **Recommendation:** Pass an `onResetFilter` callback to reset ChecklistCard's filter and search query when jumping to an item, and verify element existence before scrolling.

#### R32.10 `[P3-NIT]` All Modals Lack Escape Key Dismissal, Focus Trapping, and Focus Restoration *(Accessibility (a11y))*
- **Location:** `BackofficeModals.tsx:58-64, 210-216, 328-334, 448-454`
- **Evidence:** In `BackofficeModals.tsx`:
- `VisitListDrawer` (line 58)
- `FollowUpModal` (line 210)
- `EvalScorecardModal` (line 328)
- `HouseBriefModal` (line 448)
All four modals use `<div role="dialog" aria-modal="true" ...>` with plain backdrop click handlers, but lack:
1) An `Escape` key listener (`window.addEventListener('keydown', ...)`)
2) A focus trap (Tab key escapes behind modal to background DOM)
3) Initial focus management or focus restoration to trigger elements upon close.
- **Impact:** Keyboard and screen-reader users cannot dismiss modals via the standard Escape key and will tab out of the modal into hidden background elements, violating WCAG 2.1 AA modal dialog requirements.
- **Recommendation:** Add standard `Escape` key listeners and implement a focus trap (or use `@radix-ui/react-dialog`) to properly trap and restore keyboard focus.

---

### R33 — Roast 33: Backoffice TopBar, Timeline & CopilotBar (`4.5/10`)

**Summary Roast:** TopBar, BlocksAndTimeline, and CopilotBar provide an attractive Shopify-inspired facade, but underneath lies a theatre of hardcoded mocks: the 'Reonic KI Copilot' is a static substring matcher that hallucinates Visit 1's asbestos garage and HAK issues onto unrelated visits; the 'KI-Pipeline neu ausführen' action is a fake 1-second setTimeout; the microphone button sends hardcoded text with zero voice capability; and clicking a paperclip icon injects hardcoded German text about meters instead of attaching files. Furthermore, block progress math breaks whenever a filter is applied, and the live SSE stream promised in documentation is completely absent from the frontend.

**Verified Strengths:**
- High-fidelity Tailwind CSS design closely echoing Shopify Polaris and Reonic brand aesthetics (#FBFAF7 background, #1C71EF accents, and subtle backdrop blurs).
- Proper accessibility attributes (aria-label, aria-haspopup, aria-expanded, aria-modal) implemented across interactive elements.
- Clean outside-click mousedown listener with proper event unmounting lifecycle in TopBar.tsx dropdown menu.

#### R33.1 `[P1-HIGH]` Fake Pipeline Execution & Total Absence of Live SSE/Backend Status Indicators *(Deceptive AI / Mock Facade)*
- **Location:** `site-visit-copilot/backoffice/src/components/TopBar.tsx:181-192`
- **Evidence:** In TopBar.tsx (lines 181-192), 'KI-Pipeline neu ausführen' triggers onRerunPipeline(), which App.tsx (lines 82-120) implements as two setTimeout delays (450ms and 1050ms) toggling fake 'running' to 'done' states. In api.ts (lines 5-9), API_BASE_URL is empty by default and isBackendConfigured() is never imported or invoked anywhere in the backoffice. TopBar (lines 97-100) displays '<Sparkles /> reonic · Copilot' and menu item 'Eval-Scorecard (ClickHouse)', yet zero SSE connection (e.g. /api/visits/{id}/events) exists.
- **Impact:** During a live judge demo, clicking 'KI-Pipeline neu ausführen' or expecting live SSE updates from the backend/mobile app runs a synthetic 1-second timeout that never communicates with FastAPI or ClickHouse, contradicting submission claims about real-time streaming.
- **Recommendation:** Connect TopBar to an actual EventSource/SSE subscriber or at least import isBackendConfigured() to show an explicit 'Demo / Offline Mode' badge instead of masquerading as a live connected Reonic Copilot.

#### R33.2 `[P1-HIGH]` CopilotBar Keyword Matcher Hallucinates Visit 1 Defects (Asbestos, HAK) on All Visits *(Cross-Visit Data Contamination)*
- **Location:** `site-visit-copilot/backoffice/src/components/CopilotBar.tsx:36-58`
- **Evidence:** In CopilotBar.tsx (lines 49-55): if (q.includes('nachricht')) returns 'Entwurf für ${visit.customer.name}: ... benötigen wir noch ein kurzes Foto Ihres Hausanschlusskastens (HAK) im Keller sowie eine kurze Rückbestätigung zum Warmwasserspeicher.' and if (q.includes('kosten')) returns 'Kostentreiber laut belegten Fotos (${visit.orderNumber}): • Zählerschrank-Tausch ... • Garagendach Wellfaserzement (Fotos 03/04): ohne Asbest-Negativbefund...'. Lines 124-134 permanently display '→ Konflikt Warmwasser mit Foto lösen'.
- **Impact:** On Visit 2 (V-1391, Birkenweg 4) and Visit 3 (V-1389, Sonnenallee 12), neither missing HAK, nor hot water conflict, nor asbestos garage exists. The Copilot hallucinates non-existent defects and specific photo citations (Fotos 03/04/05) from Visit 1 on unrelated properties.
- **Recommendation:** Generate dynamic prompt responses from visit.flags and visit.items, conditionally render quick action buttons based on whether flags actually exist, and avoid hardcoding Visit 1 facts.

#### R33.3 `[P1-HIGH]` Block Completion Fraction Corrupted by Active Filter & Search Query *(UI Math / State Bug)*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:210-238`
- **Evidence:** In ChecklistCard.tsx (lines 211 & 237): const blockItems = filteredItems.filter((i) => i.blockId === block.id); ... {blockItems.filter((i) => i.status === 'filled').length}/{blockItems.length}. In contrast, lines 120-134 filter items based on the active tab ('issues', 'filled', 'missing') and text search query.
- **Impact:** When filtering by 'missing', a block with 4 filled items and 1 missing item displays '0/1' instead of '4/5'. When filtering by 'filled', it displays '4/4' (falsely indicating 100% completion). Searching for a keyword that matches 1 filled item causes the header to display '1/1'. Block progress math is computed against the filtered subset instead of the block total.
- **Recommendation:** Compute total block items from visit.items (or block.items) so that block completion fraction remains invariant to active search/status filters: e.g. `${totalFilledInBlock}/${totalInBlock}`.

#### R33.4 `[P2-MEDIUM]` Copilot Chat History Persists and Leaks Across Visit Switching *(State Leak)*
- **Location:** `site-visit-copilot/backoffice/src/components/CopilotBar.tsx:34-35`
- **Evidence:** In CopilotBar.tsx (lines 34-35): const [messages, setMessages] = useState<CopilotMessage[]>([]). CopilotBar does not include an effect on visit.id, nor does App.tsx supply key={visit.id} when mounting CopilotBar (App.tsx:963-968).
- **Impact:** When switching between visits in the top bar or queue drawer, previous chat messages (referencing the previous visit's order number, customer name, and address) remain in the Copilot chat window, leaking context across customer records.
- **Recommendation:** Add useEffect(() => { setMessages([]) }, [visit.id]) in CopilotBar or render CopilotBar with key={visit.id} in App.tsx.

#### R33.5 `[P2-MEDIUM]` Fake Microphone Voice Control & Misleading Audio Waveform Icon for Eval Modal *(Deceptive UX / Dead Control)*
- **Location:** `site-visit-copilot/backoffice/src/components/CopilotBar.tsx:224-241`
- **Evidence:** In CopilotBar.tsx (lines 224-232): <button onClick={() => handleAsk('Was blockiert die Angebotsfreigabe?')} title="Gradium Voice-Zusammenfassung" aria-label="Voice-Zusammenfassung"><Mic className="h-4 w-4" /></button>. Lines 233-241: <button onClick={onOpenEvalModal} title="Eval-Scorecard (ClickHouse)" aria-label="Eval-Scorecard öffnen"><AudioLines className="h-4 w-4" /></button>.
- **Impact:** The microphone icon with tooltip 'Gradium Voice-Zusammenfassung' does not record audio or call any voice service; it hardcodes sending a text question. The AudioLines waveform icon is used to open an evaluation metrics modal, misleading judges and users expecting audio transcription playback.
- **Recommendation:** Replace the Mic icon with a proper text prompt icon, or connect real browser MediaStream/speech-to-text; replace AudioLines with BarChart3 or Database icon to accurately reflect the Eval Scorecard.

#### R33.6 `[P2-MEDIUM]` Timeline Role Filter Omits 'sales' Role Despite Defined Sales Events *(Contract Mismatch)*
- **Location:** `site-visit-copilot/backoffice/src/components/BlocksAndTimeline.tsx:56-57`
- **Evidence:** In BlocksAndTimeline.tsx (lines 44-48, 56, 182-191): ROLE_META defines 'sales' ('Angebots-Team'). In App.tsx (line 743), handleCreateOfferDraft creates an event with role: 'sales'. However, line 56 specifies: type TimelineFilter = 'all' | 'planner' | 'support' | 'field' | 'system', omitting 'sales' entirely from filter options.
- **Impact:** Whenever offer draft events or sales handoffs occur, users filtering by role cannot view or isolate sales activities. When any specific role filter is active, sales entries are silently excluded with no dedicated filter tab.
- **Recommendation:** Add 'sales' to TimelineFilter union and append a '{ id: \"sales\", label: \"Angebot\" }' filter pill in BlocksAndTimeline.tsx.

#### R33.7 `[P2-MEDIUM]` Paperclip & Smile Icons Hijacked to Inject Hardcoded Visit 1 Text Snippets *(Confusing UX / Deceptive Controls)*
- **Location:** `site-visit-copilot/backoffice/src/components/BlocksAndTimeline.tsx:258-296`
- **Evidence:** In BlocksAndTimeline.tsx (lines 259-296): <button onClick={() => setCommentText(QUICK_SNIPPETS[0])}><Smile ... /></button>, <button onClick={() => setCommentText(QUICK_SNIPPETS[2])}><Paperclip ... /></button>. QUICK_SNIPPETS[0] is '@Lisa (CS) Bitte HAK-Upload-Link per SMS an Familie Weber schicken.' and snippet 2 is 'Zählerschrank-Tausch (VDE-AR-N 4100)...'.
- **Impact:** A user clicking a paperclip icon expects a file attachment picker, but gets a hardcoded string about Zählerschrank-Tausch injected. Clicking the smiley face injects a hardcoded message referencing 'Familie Weber' regardless of the active customer.
- **Recommendation:** Replace file/emoji icons with clear snippet or template icons (e.g. MessageSquareQuote, Bookmark) and parameterize customer names dynamically.

#### R33.8 `[P2-MEDIUM]` Naive Timeline Date Grouping Algorithm & Hardcoded 2026 Date Strings *(Data Integrity / Algorithmic Fragility)*
- **Location:** `site-visit-copilot/backoffice/src/components/BlocksAndTimeline.tsx:87-95`
- **Evidence:** In BlocksAndTimeline.tsx (lines 87-95): for (const ev of visibleEvents) { const last = groupedEvents[groupedEvents.length - 1]; if (last && last.dateGroup === ev.dateGroup) { last.events.push(ev); } else { groupedEvents.push({ dateGroup: ev.dateGroup, events: [ev] }); } }. In App.tsx, all 14 new event constructors hardcode 'dateGroup: \"Heute · 28. Nov. 2026\"'.
- **Impact:** The grouping algorithm assumes events are pre-grouped consecutively by dateGroup; if events are not strictly sequential, duplicate date headers appear. Furthermore, hardcoding November 28, 2026 for any created comment or event produces invalid historical records on subsequent dates.
- **Recommendation:** Group events using a Map/Record keyed by dateGroup or sort by timestamp before grouping, and generate dateGroup dynamically from new Date().

#### R33.9 `[P2-MEDIUM]` 'Nachforderung' Inaccessible on Mobile & Visit Navigation Bypasses Queue Filters *(Responsive UX & Queue Navigation)*
- **Location:** `site-visit-copilot/backoffice/src/components/TopBar.tsx:105-112`
- **Evidence:** In TopBar.tsx (lines 105-112), 'Nachforderung' is styled with 'hidden sm:inline-flex' and is omitted from the 'Weitere Aktionen' dropdown menu (lines 149-222). Additionally, prev/next buttons (lines 226-248) navigate visits via index modulo totalVisits in App.tsx (lines 127-134), ignoring any active filter selected in VisitListDrawer.
- **Impact:** On screens narrower than 640px, users cannot access the 'Nachforderung' action from the top bar. Moreover, if a user filters the queue drawer for 'Ausnahmen' and then clicks next visit, navigation ignores the filter and loads complete/approved visits.
- **Recommendation:** Include 'Nachforderung' inside the 'Weitere Aktionen' menu on mobile, and pass the filtered queue index to TopBar navigation so chevrons respect active queue filters.

#### R33.10 `[P3-NIT]` 'Checklisten-Blöcke' Header in BlocksAndTimeline Only Hosts Add-Block Picker *(Layout Inconsistency)*
- **Location:** `site-visit-copilot/backoffice/src/components/BlocksAndTimeline.tsx:100-168`
- **Evidence:** In BlocksAndTimeline.tsx (lines 15-20, 100-168): The component renders an <h2> 'Checklisten-Blöcke', but its props (BlocksAndTimelineProps) do not receive visit.blocks or active items. It only renders a dashed box with a 'Block hinzufügen' button for extra blocks. Active blocks are rendered separately inside ChecklistCard.tsx. Once added, there is no way to remove or deactivate an extra block.
- **Impact:** The section title 'Checklisten-Blöcke' at the bottom of the page is misleading because none of the active blocks are shown there—only unactivated extra blocks can be added, and added blocks cannot be undone.
- **Recommendation:** Rename section to 'Zusatzblöcke hinzufügen' (or move extra block management directly into ChecklistCard) and support block removal.

---

### R34 — Roast 34: CustomerSupportPanel & CSS (`3.5/10`)

**Summary Roast:** CustomerSupportPanel is a classic hackathon Potemkin village: it looks like a sleek Shopify Polaris app on the surface (literally, right down to the unrenamed `.shopify-card` and `.shopify-pill-btn` CSS classes), but beneath the hood it is entirely staged for a single demo script. The open items list completely discards real flag data from the pipeline and replaces EVERY missing flag with canned Lindenweg HAK text. Tapping tabs wipes out user drafts, 'sending' outreach does nothing but append a dummy object to local state, the upload link is a dead RFC 2606 .example domain, and the entire panel speaks German despite CONTEXT.md mandating English. It's a gorgeous facade that crumbles the moment you test any visit other than Lindenweg 7.

**Verified Strengths:**
- Aesthetically polished Shopify-style UI surface with clean borders, shadows, and subtle micro-interactions.
- Excellent conceptual separation of concerns between Field, Planner, and Support roles, anticipating real-world operational handoffs in solar/heat-pump installations.
- Realistic German domain templates for customer outreach (HAK clarification, phone scripts, polite SMS upload requests).
- Clean Lucide icon usage (Headphones, Send, CheckCircle2, MessageSquare, Phone) providing immediate visual clarity for channel selection.

#### R34.1 `[P1-HIGH]` Completely Fake Flag Parsing — Hardcoded Canned Strings Mask Real Checklist Issues *(Logic & Fake UI)*
- **Location:** `site-visit-copilot\backoffice\src\components\CustomerSupportPanel.tsx#L39-L70`
- **Evidence:** CustomerSupportPanel.tsx lines 43-67:
if (flag.kind === 'missing') {
  points.push({ id: flag.id, title: 'Foto Hausanschlusskasten (HAK) nachreichen', detail: 'Raum war beim Termin abgeschlossen...', kind: 'missing' })
} else if (flag.kind === 'quality') {
  points.push({ id: flag.id, title: 'Helles Foto vom Kellerzugang / Treppe', detail: 'Das Vor-Ort-Foto war zu dunkel...', kind: 'missing' })
} else if (flag.kind === 'conflict') {
  points.push({ id: flag.id, title: 'Kurze Rückbestätigung: Warmwasserspeicher', detail: 'Neben dem Gaskessel steht ein ~150-L-Speicher...', kind: 'conflict' })
}
- **Impact:** The panel completely discards the actual flag title, description, and recommendation from the pipeline! If a visit has missing roof photos, missing battery pics, or multiple missing flags, every single one gets converted to the verbatim Lindenweg HAK text ('Foto Hausanschlusskasten nachreichen'). Furthermore, 'overlooked' flags (such as asbestos) are completely ignored.
- **Recommendation:** Derive open customer action points dynamically from flag.title, flag.recommendedAction, and flag.text rather than hardcoding static German strings keyed on flag.kind.

#### R34.2 `[P1-HIGH]` Potemkin Outreach & Staged Photo Simulation Route *(Contract & Mock Architecture)*
- **Location:** `site-visit-copilot\backoffice\src\components\CustomerSupportPanel.tsx#L81, L181-L190`
- **Evidence:** CustomerSupportPanel.tsx lines 81, 181-182:
https://upload.reonic-demo.example/${visit.orderNumber.toLowerCase()}
{!hasHakPhoto && visit.id === 'demo-lindenweg' && (
  <button type="button" onClick={onSimulateHakPhoto} ...>
App.tsx lines 454-482 & 522-551:
onLogCustomerOutreach only updates in-memory React state `timeline: [...]`.
- **Impact:** The customer follow-up flow is a 100% staged Potemkin village. The upload URL uses an unresolvable RFC 2606 .example domain. The simulation button is hardcoded to `demo-lindenweg` and injects static mock data ('08_hak_service_connection_box.jpg', '3×63 A'). Outreach messages trigger no API or backend delivery.
- **Recommendation:** Connect outreach logging to an actual backend endpoint or export webhook, use a real relative customer upload route, and make the simulation/upload logic accept arbitrary photos for any visit.
- **GitHub Context / Partial Overlap:** Real homeowner SMS/upload are parked in #15/#17 and the predictable order-number URL token at CustomerSupportPanel.tsx:81 is in #51, but the Potemkin outreach UI and staged HAK photo simulation button are net-new.

#### R34.3 `[P1-HIGH]` Language Mismatch: Challenge Mandates English, Panel Is Hardcoded German/Denglish *(Requirements / Challenge Compliance)*
- **Location:** `site-visit-copilot\backoffice\src\components\CustomerSupportPanel.tsx#L104, L140, L199-L202, L253-L262`
- **Evidence:** CONTEXT.md line 54:
"Everything is in **English** and **fictional**."
CustomerSupportPanel.tsx lines 104, 140, 256, 261:
"Customer Support · Kundenklärung"
"Was wir vom Kunden brauchen (ohne Fachjargon)"
"Anruf als erledigt loggen"
"Senden & in Chronik loggen"
- **Impact:** The challenge specification requires everything to be in English, but the customer support copilot is written in German and Denglish, with English channel IDs ('sms', 'email', 'phone') and English signature fallbacks mixed in. If a judge tests standard English challenge inputs, the hardcoded German templates clash jarringly.
- **Recommendation:** Standardize UI labels and outreach templates to English (or provide an i18n switcher) so the challenge benchmark visits and transcripts align with the UI language.

#### R34.4 `[P2-MEDIUM]` Channel Tab Switching Silently Destroys User-Edited Drafts *(UX & State Management)*
- **Location:** `site-visit-copilot\backoffice\src\components\CustomerSupportPanel.tsx#L208-L213`
- **Evidence:** CustomerSupportPanel.tsx lines 208-213:
<button
  key={tab.id}
  type="button"
  onClick={() => {
    setChannel(tab.id)
    setCustomDraft(null)
  }}
- **Impact:** If a support agent or user spends several minutes drafting custom text or editing instructions in the textarea and then switches tabs (e.g., from Email to Phone to check the phone script), `setCustomDraft(null)` unconditionally wipes out their entire draft without confirmation.
- **Recommendation:** Maintain independent draft state per channel (e.g., `draftsByChannel: Record<Channel, string>`) so switching channels preserves the user's edits.

#### R34.6 `[P2-MEDIUM]` Blatant Copypasta: .shopify-* CSS Classes and Bypassed Design Tokens *(CSS Architecture & Code Quality)*
- **Location:** `site-visit-copilot\backoffice\src\index.css#L25-L71`
- **Evidence:** index.css lines 24-71 & CustomerSupportPanel.tsx lines 116, 123, 185, 251:
/* Reonic rounded-[24px] surface card with warm hairline border */
.shopify-card { ... }
.shopify-pill-btn { ... }
.shopify-primary-pill { ... }
- **Impact:** CSS class names (.shopify-card, .shopify-pill-btn, .shopify-primary-pill) are residual artifacts from a copy-pasted Shopify dashboard. Simultaneously, CustomerSupportPanel ignores all CSS variables defined in :root (--reonic-blue, --reonic-border) and hardcodes 15+ raw hex codes (#F3E8FF, #6B21A8, #EFEFEF, #FAFAFA, etc.).
- **Recommendation:** Refactor .shopify-* classes to .reonic-* classes or Tailwind utility compositions, and bind color classes to the design system CSS variables in index.css.

#### R34.7 `[P2-MEDIUM]` Invalid Font Weight 550 Defined in index.css for Geist Typography *(Typography & Styling)*
- **Location:** `site-visit-copilot\backoffice\src\index.css#L65, L89`
- **Evidence:** index.css lines 65, 89 vs index.html line 19:
index.css: `font-weight: 550;`
index.html: `href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&display=swap"`
- **Impact:** Discrete weight 550 is requested in CSS, but Google Fonts only loads 400, 500, 600, and 700. Browsers will clamp or artificially synthesize this non-standard weight, causing visual inconsistency between Chromium, Gecko, and WebKit engines.
- **Recommendation:** Use standard Tailwind font weight `font-medium` (500) or `font-semibold` (600), or load a variable font axis range `wght@400..700`.

#### R34.8 `[P3-NIT]` Unconstrained Textarea Horizontal Resize and Suppressed Focus Outline *(Accessibility & Layout)*
- **Location:** `site-visit-copilot\backoffice\src\components\CustomerSupportPanel.tsx#L241`
- **Evidence:** CustomerSupportPanel.tsx line 241:
className="w-full rounded-xl border border-[#DCDCDC] bg-white p-3 text-[12.5px] leading-relaxed text-[#1A1A1A] focus:border-[#1A1A1A] focus:outline-none"
- **Impact:** Removing outline (`focus:outline-none`) without providing an accessible focus ring (`focus:ring-2`) violates WCAG 2.4.7 (Focus Visible). Additionally, omitting `resize-y` allows users to drag the textarea horizontally, breaking out of the grid column layout.
- **Recommendation:** Add `resize-y` or `resize-none`, remove `focus:outline-none`, and use `focus:ring-2 focus:ring-[#1C71EF]/20 focus:border-[#1C71EF]`.

#### R34.9 `[P3-NIT]` Non-Wrapping Header Flex Container Overflows on Small Viewports *(Responsiveness & Overflow)*
- **Location:** `site-visit-copilot\backoffice\src\components\CustomerSupportPanel.tsx#L98-L111`
- **Evidence:** CustomerSupportPanel.tsx lines 98-107:
<div className="flex flex-wrap items-center justify-between gap-2">
  <div className="flex items-center gap-2.5">
    ...
    <h2 className="text-[15px] font-semibold tracking-[-0.01em] text-[#1A1A1A]">
      Customer Support · Kundenklärung
    </h2>
    <span className="rounded-full bg-[#F3E8FF] px-2.5 py-0.5 text-[11.5px] font-semibold text-[#6B21A8]">
      {openCustomerPoints.length > 0 ? `${openCustomerPoints.length} Punkte für Kunden` : 'Kein Rückfragebedarf'}
    </span>
  </div>
- **Impact:** The inner title container lacks `flex-wrap`. On viewports ≤ 400px or when docked into narrow split views, the icon, long heading, and status badge overflow horizontally beyond the parent container card.
- **Recommendation:** Add `flex-wrap` to the title wrapper `<div className="flex flex-wrap items-center gap-2">` and apply `truncate` to the heading if constrained.

---

### R35 — Roast 35: Backoffice Judge UX & Demo Critique (`4/10`)

**Summary Roast:** As a Reonic Product/UX Judge, this Backoffice UI is a gorgeous, Shopify-grade Figma prototype that accidentally forgot to plug into its own Ferrari engine. Your team built a legitimately impressive FastAPI + ClickHouse D3 + `gemini-decision-1` backend with 76 real Reonic UUID items, live SSE, Empirical-Bayes flywheel updates, and a real `/api/eval` calibration endpoint—and then left the entire React Backoffice running on static `INITIAL_VISITS` JSON and 1.05-second `setTimeout` spinners! Across the 4 demo moments in CONTEXT.md §9: Moment 1 (photos + transcript/voice in) doesn't exist and local photo upload silently dumps files into `slot_basement` while falsely claiming EXIF removal; Moment 2 shows 12 pre-filled mock items with none of your D3/VNB/UUID magic; Moment 3 breaks the instant you click 'Ändern' on a Checkbox, desyncs edits from flags, and exposes hardcoded Lindenweg scripts plus a fake 'Gradium Voice' mic button that hallucinates asbestos onto a 2022 new build; Moment 4 commits the cardinal hackathon sin of labeling 3 non-existent hardcoded test visits as 'ClickHouse eval_runs'. Wire the real backend you already built into this sleek shell before judging, and this goes from 'pretty smoke-and-mirrors' to a finalist contender.

**Verified Strengths:**
- Genuine visual craft and Reonic-aligned brand warmth (`#F7F5EF`, `#1C71EF`, crisp typography, calm Shopify-inspired two-column hierarchy) that immediately feels like an enterprise backoffice product rather than a raw hackathon dashboard.
- Strong Reonic domain empathy in the operational UX: the 'Vollständig vs. Praxis-Ausnahme' completeness gate, 5-stage handoff stepper (`WorkflowHandoffBar.tsx`), role workspace switcher (Overview / Planner / Customer Support), and cost/compliance impacts (VDE-AR-N 4100 meter cabinet `+2.400–3.200 €`, TRGS 519 asbestos garage, TA Lärm `< 5 m`).
- Click-to-evidence lightbox (`EvidenceModal.tsx`) and inline side-by-side photo-vs-transcript conflict resolver (`ChecklistCard.tsx:409-477`) clearly communicate the core 'photo > homeowner guess' trust model when inspecting Lindenweg's hot-water conflict.
- Clean component decomposition (`TopBar`, `WorkflowHandoffBar`, `StatusAndFlagsCard`, `ChecklistCard`, `PhotoSlotsCard`, `RightSidebar`, `EvidenceModal`) with zero bundled secrets and accessible dialog semantics (`role="dialog"`, `aria-modal`).

#### R35.1 `[P0-BLOCKER]` Backoffice UI is 100% Disconnected from the Live Backend (Pure setTimeout Pipeline Theater) *(Architecture / Demo Honesty)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:41-123,302,342 & lib/api.ts:5-37`
- **Evidence:** `backoffice/src/App.tsx:41` initializes solely from static `cloneInitialVisits()`. `triggerIncrementalPipeline` (`App.tsx:82-123`) fakes the 4-step pipeline via `window.setTimeout(..., 450)` and `window.setTimeout(..., 1050)` with zero API calls. `backoffice/src/lib/api.ts:21` holds the ONLY `fetch()` in the entire frontend (`syncItemPatch`), its return value is discarded (`void syncItemPatch(...)` at `App.tsx:302,342`), `isBackendConfigured()` (`lib/api.ts:7`) is never imported anywhere, and none of the 15+ FastAPI routes (`GET/POST /api/visits`, `POST /photos`, `POST /sync`, `GET /checklist-y`, `GET /events` SSE, `PATCH /flags/{id}`, `GET /export/reonic`, `GET /eval`) are called. Even if `VITE_API_URL` is set, `syncItemPatch` sends mock IDs (`demo-lindenweg`, `roof_tile_type`) rather than backend UUIDs.
- **Impact:** The entire Backoffice UI is a disconnected static mock despite a real FastAPI + ClickHouse D3 + `gemini-decision-1` backend existing in `app/`. A judge opening DevTools Network tab or clicking 'KI-Pipeline neu ausführen' (`TopBar.tsx:181-192`) will immediately expose pure `setTimeout` theater.
- **Recommendation:** Wire `backoffice/src/lib/api.ts` to the real FastAPI endpoints (`GET/POST /api/visits`, `GET /checklist-y`, `POST /photos`, `PATCH /items/{id}` with `expected_item_revision` + `Idempotency-Key`, `PATCH /flags/{id}`, `EventSource /events`, `GET /export/reonic`, `GET /eval`) with a clearly labeled Offline Fallback toggle instead of silent mock theater.
- **GitHub Context / Partial Overlap:** While App.tsx:302,342 ignored sync failure toasts are tracked in #51, the overarching 100% backend disconnection and setTimeout pipeline theater are net-new.

#### R35.2 `[P0-BLOCKER]` Demo Moment 1 Cannot Happen: Zero Visit/Transcript/Voice Intake & Broken Local Photo Upload *(Demo Moment 1 / Missing Core Capability)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:485-520 & components/PhotoSlotsCard.tsx:65-86,116,156-163`
- **Evidence:** No component in `backoffice/src/` offers a 'New Visit' form, transcript upload/paste, or voice-note recorder. Clicking 'Foto hochladen' (`PhotoSlotsCard.tsx:78-85`) or 'Manuell hochladen' inside the missing `slot_hak` card (`PhotoSlotsCard.tsx:156-163`) calls `handleUploadLocalPhoto` (`App.tsx:485-520`), which creates a local `URL.createObjectURL(file)`, hardcodes `slotId: 'slot_basement'`, `slotLabel: 'Manueller Upload (Backoffice)'`, `linkedItemIds: []`, never runs AI triage, leaves `slot_hak` still missing, and never strips EXIF despite the banner claiming `'EXIF/GPS beim Upload automatisch entfernt'` (`PhotoSlotsCard.tsx:116`).
- **Impact:** Fails Demo Moment 1 of CONTEXT.md §9 ('A visit happens: photos and a transcript or voice note go in'). If a judge drags in a real photo during Q&A, it lands in the wrong slot (`slot_basement`), does not update any checklist field, and exposes a false privacy claim about EXIF removal.
- **Recommendation:** Add a real 'Neuer Besuch / Eingabe' intake modal calling `POST /api/visits` (PLZ, build year, scope), `POST /api/visits/{id}/photos` (passing target `hint_part_id` when uploaded from a slot), and `POST /api/visits/{id}/sync` for transcript/voice-note ingestion so judges witness live filling from empty state.

#### R35.3 `[P0-BLOCKER]` 'ClickHouse Eval Scorecard' Fabricates 3 Non-Existent Test Visits & Ignores Live GET /api/eval *(Demo Moment 4 / Credibility & Smoke-and-Mirrors)*
- **Location:** `site-visit-copilot/backoffice/src/components/BackofficeModals.tsx:315-434 & data/demoVisits.ts:1409-1456`
- **Evidence:** `EvalScorecardModal` (`BackofficeModals.tsx:346,350`) advertises `'Eval-Scorecard · 5 synthetische Test-Besuche'` and `'ClickHouse eval_runs'` and hardcodes `<p>0</p>` for `'Erfindungen (0-Beleg)'` (`line 379`). It never fetches `GET /api/eval` (`app/api/routes.py:590-601`). Instead, it renders static `EVAL_BENCHMARK_METRICS` (`demoVisits.ts:1409-1456`) containing 3 non-existent test visits (`dark-basement`, `missing-photos`, `listed-neighbour` with invented metrics `91%`, `96%`, `86%`/`83%`) when `eval/visits/` only has 2 visits (`demo-lindenweg`, `new-build-clean`) and `fixtures/visits/` only has 2 (`01_old_house_hazards`, `02_modern_clean_baseline`).
- **Impact:** Presenting fabricated test cases under a 'ClickHouse eval_runs' banner is a severe trust violation during Demo Moment 4 ('How you know it works: your own test cases, edge cases, and where it still fails'). If a judge asks to open `listed-neighbour`, it does not exist.
- **Recommendation:** Fetch live data from `GET /api/eval` to render actual ClickHouse `eval_runs`, 10-bin ECE calibration, and cost-saved telemetry, and strictly list only real test fixtures that exist in the repository.

#### R35.4 `[P1-HIGH]` Flagship Backend Differentiators (D3 Priors, Flywheel, 76-Item Reonic UUID Schema) Completely Missing from UI *(Demo Moments 2 & 4 / Product Differentiation Gap)*
- **Location:** `site-visit-copilot/backoffice/src/lib/api.ts:39-74 & data/demoVisits.ts:193-482`
- **Evidence:** `README.md:37-60` and `docs/FRONTEND_HANDOFF.md:172-219,429-449` showcase 76 real Reonic items (18 `ImagePart` slots, 7 signatures, conditional DAG), ClickHouse `D3InsightCard` priors, VNB TAB rules, TA Lärm dB(A) acoustic margins, live Empirical-Bayes flywheel posteriors, and zero-leakage Reonic UUID export (`GET /api/visits/{id}/export/reonic`). Yet the Backoffice renders only 12 hardcoded items for Lindenweg (4 for Birkenweg, 3 for Sonnenallee) (`demoVisits.ts:193-482,942-1032,1244-1313`), shows zero D3/VNB/flywheel/ECE UI, and `buildReonicExportPayload` (`lib/api.ts:39-74`) exports invented slug IDs (`roof_tile_type`) instead of Reonic Checklist X UUIDs.
- **Impact:** Hides the team's most defensible technical innovations (ClickHouse D3 engine, `gemini-decision-1` zero-output-token scoring, strict Reonic UUID schema compliance) from judges watching the UI demo.
- **Recommendation:** Project the real `ChecklistYView` blocks/segments/items from `GET /api/visits/{id}/checklist-y`, surface `d3_insights` (VNB TAB, prior→posterior flywheel badge, TA Lärm margin) in `StatusAndFlagsCard`, and wire JSON export to `GET /api/visits/{id}/export/reonic`.

#### R35.5 `[P1-HIGH]` 'Reonic KI' Copilot & 'Gradium Voice' Mic Are Canned Lindenweg Scripts That Hallucinate on Other Visits *(UX Smoke-and-Mirrors / Cross-Visit Bug)*
- **Location:** `site-visit-copilot/backoffice/src/components/CopilotBar.tsx:34-58,124-133,224-232`
- **Evidence:** `CopilotBar.tsx:36-58` (`generateReply`) uses 3 hardcoded `q.includes(...)` branches returning Lindenweg prose on EVERY visit—asking about costs on clean 2022 new-build `Sonnenallee 12` (`V-1389`) hallucinates `'Zählerschrank-Tausch (Foto 05): ca. 2.400–3.200 €'` and `'Garagendach Wellfaserzement (Fotos 03/04)'` (`line 54`). The mic icon (`lines 224-232`) has `title="Gradium Voice-Zusammenfassung"` but runs zero audio/Gradium integration and just sends `'Was blockiert die Angebotsfreigabe?'`. `messages` (`line 34`) never clears on visit switch, and quick action `'→ Konflikt Warmwasser mit Foto lösen'` (`lines 124-133`) appears on visits with no hot-water item and logs a bogus resolution event into their timeline.
- **Impact:** One curious click from a judge on the Gradium mic button or asking a Copilot question on Visit #3 exposes canned fake AI and triggers blatant cross-visit hallucinations.
- **Recommendation:** Remove fake Gradium mic tooltips unless backed by real STT/TTS, reset chat state on `visit.id` change, gate conflict quick-actions on `visit.items.some(i => i.status === 'conflict')`, and dynamically synthesize answers solely from the active visit's actual items/flags (or wire to Gemini).

#### R35.6 `[P1-HIGH]` Checkbox Items Cannot Be Edited & Global Edit Mode Shares One Empty Freetext Buffer *(Demo Moment 3 / Functional UI Bug)*
- **Location:** `site-visit-copilot/backoffice/src/components/ChecklistCard.tsx:109-110,244,284-365,482-501`
- **Evidence:** In `ChecklistCard.tsx:244,482`, `Checkbox` items (including the marquee conflict `hot_water_supply`, `demoVisits.ts:335`) display an `'Ändern'` button and enter `isEditing = true`. However, lines `284-340` only implement editors for `item.type === 'Radio'` and `item.type === 'Freetext'`—there is NO `Checkbox` editor branch, so clicking `'Ändern'` falls through to read-only text (`line 341`). Additionally, toggling global `'Bearbeiten'` (`editMode`) opens all `Freetext` fields simultaneously bound to a single shared `draftText` state initialized to `''` (`line 110`) rather than each item's value.
- **Impact:** Directly breaks CONTEXT.md §7 Minimum Goal 4 ('correct a field... and the checklist updates') during Demo Moment 3: clicking 'Ändern' on `hot_water_supply` does nothing, and global 'Bearbeiten' mode empties/collides Freetext values.
- **Recommendation:** Add a multi-select pill/checkbox editor branch for `item.type === 'Checkbox'` and store `draftTexts` in a `Record<string, string>` keyed by `item.id` seeded from each item's current string value.

#### R35.7 `[P1-HIGH]` Checklist Edits and Flag Resolutions Desync Instead of Updating Each Other *(Demo Moment 3 / State Consistency Bug)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:301-339,575-594`
- **Evidence:** `handleUpdateItem` (`App.tsx:301-339`) sets `status: 'filled'` and `lockedByUser: true` on the edited item, then runs a no-op `crosscheck` timeout without updating matching `visit.flags` or `visit.handoffTasks`. Conversely, `handleToggleFlagResolved` (`App.tsx:575-594`) toggles `flag.resolved` and `handoffTasks` without updating the linked `item.status` (e.g., `garage_roof_asbestos` stays `needs_human`) and never calls `PATCH /api/visits/{id}/flags/{flag_id}` (so the ClickHouse flywheel never fires).
- **Impact:** During Demo Moment 3, manually filling `main_fuse_rating`, `basement_access_quality`, or `garage_roof_asbestos` in the checklist leaves their red warning flags and blocker badges open—contradicting the promise that fixing a field updates the checklist and risk posture.
- **Recommendation:** Either derive state from the backend after `PATCH /api/visits/{id}/items/{item_id}` and `PATCH /api/visits/{id}/flags/{flag_id}`, or synchronize `items`, `flags`, and `handoffTasks` bidirectionally when either side is resolved.

#### R35.8 `[P1-HIGH]` Hardcoded Lindenweg Copy, 'Demo:' Buttons & Recycled Photos Break Multi-Visit Exploration *(Demo Polish / Fragile Hardcoding)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:380,399-483 & components/CustomerSupportPanel.tsx:39-87 & BackofficeModals.tsx:200-204 & data/demoVisits.ts:1040-1085`
- **Evidence:** (1) Four buttons literally read `'Demo: HAK-Foto empfangen'`, `'Demo: HAK-Foto von Uwe'`, `'Demo: HAK-Foto zuordnen'`, and `'Demo: Kunde lädt HAK-Foto über Link hoch'` (`StatusAndFlagsCard.tsx:337`, `PhotoSlotsCard.tsx:153`, `ChecklistCard.tsx:361`, `CustomerSupportPanel.tsx:188`), wired to static `DEFERRED_HAK_PHOTO` (`App.tsx:399-483`). (2) `handleResolveConflict` (`App.tsx:380`) hardcodes `'Widerspruch Warmwasserbereitung aufgelöst'` for any item. (3) `CustomerSupportPanel.tsx:43-67,86` hardcodes Lindenweg's HAK/basement/150-L-tank/garage-roof copy for any flag on any visit, and `FollowUpModal` (`BackofficeModals.tsx:202-204`) initializes `message` once with Lindenweg HAK text and never updates when switching visits. (4) Visit #2 (`complete-birkenweg`, `demoVisits.ts:1040-1085`) recycles `/demo-photos/demo-lindenweg/{02,05,08,09}_*.jpg` verbatim as a different 1984 house.
- **Impact:** Stepping slightly off the scripted Visit #1 click path—opening Follow-Up on Visit #3, switching to CS on Visit #2, or flipping visits with top-right `^ v`—immediately breaks immersion with stale Lindenweg text and duplicate photos.
- **Recommendation:** Generate CS points and `FollowUpModal` drafts dynamically from `visit.flags` (resetting state via `key={visit.id}` or `useEffect`), replace `'Demo: ...'` buttons with real photo upload/simulate-webhook controls, and use distinct photos from `reonic-challenge/images/` for Visit #2.

#### R35.9 `[P2-MEDIUM]` Hardcoded '100 % verifiziert' Grounding Badge & Cross-Visit Note Leak in RightSidebar *(UX Accuracy / State Hygiene)*
- **Location:** `site-visit-copilot/backoffice/src/components/RightSidebar.tsx:52-53,321,374`
- **Evidence:** `RightSidebar.tsx:374` hardcodes `<dd className="font-medium text-[#15803D]">100 % verifiziert</dd>` instead of computing grounding rate from `visit.items` (contrast `ChecklistCard.tsx:115-118`). `RightSidebar.tsx:321` hardcodes consultant initials `'UL'`. `RightSidebar.tsx:52-53` keeps `editingNotes` and `draftNotes` without resetting when `visit.id` changes, allowing an open note editor to overwrite another visit's notes after clicking `^ v`.
- **Impact:** Hardcoded '100 % verifiziert' undermines trust in the grounding audit (especially if an item has no evidence), and switching visits while editing notes silently leaks notes across customers.
- **Recommendation:** Compute `groundingRate` dynamically in `RightSidebar` using the same evidence check as `ChecklistCard`, derive initials from `visit.consultant.name`, and pass `key={visit.id}` (or reset local editor state on `visit.id` change).

#### R35.10 `[P2-MEDIUM]` No First-Class Transcript Viewer & German-Only UI Misaligned with English Challenge Dataset *(Judge UX / Transcript Visibility & Language Fit)*
- **Location:** `site-visit-copilot/backoffice/src/data/demoVisits.ts:776-778 & components/BlocksAndTimeline.tsx:376-397`
- **Evidence:** All Backoffice copy, checklist labels, and quotes are German-only (`demoVisits.ts`), whereas `CONTEXT.md:55`, `checklist/examples/`, `transcripts/`, and the backend's `reonic_h360_offer_en.json` are English. Moreover, there is no dedicated transcript panel—only 3 hardcoded excerpt lines buried inside a collapsed `'Transkript anzeigen'` button on a timeline item (`demoVisits.ts:776-778`, `BlocksAndTimeline.tsx:376-397`).
- **Impact:** Non-German judges at Big Berlin Hack face friction evaluating domain accuracy, and neither consultants nor planners can inspect the full conversation transcript alongside extracted fields to verify nothing was missed.
- **Recommendation:** Add a first-class Transcript & Voice Notes viewer tab/drawer with clickable timestamped segments linked to checklist items, and support English (or DE/EN toggle) matching Reonic's English hackathon schema and transcripts.

---

## Wave 5: Live-Copilot Field App & Mobile Web Client (R36–R42)

### R36 — Roast 36: Live-Copilot Core Session & Processors (`4.5/10`)

**Summary Roast:** The live-copilot core presents clever conceptual ideas around camera-state honesty and adaptive frame gating, but the execution suffers from amateur real-time systems bugs. The pipeline runner has zero exception guards around `await runner.run(task)`, meaning any WebRTC blip or API 429 leaves unfinalized SQLite sessions and leaks session handles in memory. On client connection, it blindly requests screenVideo for mobile field inspections, spawning a 100 Hz busy-wait spin loop on a null track. The much-touted 'best sharp frame' buffer is placed AFTER the egress rate throttle, evaluating only the 1 frame every 1.33 seconds that squeaks past and discarding 97% of candidate shots. Throw in synchronous PIL JPEG encoding and SQLite disk writes right on the asyncio event loop while streaming real-time audio, a burst timer that refuses to extend when the user keeps talking, and an OpenAI backend that completely ignores tools, and this pipeline is primed for audio stuttering and dropped sessions during a live demo.

**Verified Strengths:**
- Clean conceptual decoupling between video gating, camera-state honesty injection, and SQLite event persistence.
- Pure-NumPy implementation of Laplacian sharpness calculation avoids heavyweight OpenCV dependencies in lightweight container environments.
- Smart recognition of dual-VAD conflict issues between transport-level VAD and server-side Gemini Live turn detection, addressed with patient_turn_detection settings.

#### R36.1 `[P0-BLOCKER]` Unhandled pipeline execution exceptions permanently leak active handles and leave SQLite sessions unfinalized *(Concurrency & Lifecycle)*
- **Location:** `live-copilot/core/session.py:172-174`
- **Evidence:** runner = PipelineRunner(handle_sigint=False)
await runner.run(task)
logger.info(f"session {session_id}: finished")
- **Impact:** If `runner.run(task)` crashes or raises (e.g. Gemini API quota 429, invalid auth token, WebRTC ICE connection drop, or network timeout), `on_client_disconnected` is never triggered and there is no `finally` block. As a result, `store.end_session(session_id)` is never invoked (session is left open indefinitely in SQLite with ended_at=NULL), `on_session_end` is skipped, and `runtime.active_handles[session_id]` leaks in FastAPI server memory indefinitely.
- **Recommendation:** Wrap `await runner.run(task)` in a `try...finally` block that guarantees calling `store.end_session(session_id)`, invoking `on_session_end`, cleaning up `transport`, and removing the session from `active_handles` regardless of how the pipeline terminates.

#### R36.2 `[P1-HIGH]` Ghost screen-share capture spawns a 100 Hz busy-wait loop on mobile site visits *(Resource Leak & Performance)*
- **Location:** `live-copilot/core/session.py:146-147`
- **Evidence:** @transport.event_handler("on_client_connected")
async def on_client_connected(transport, client):
    logger.info(f"session {session_id}: client connected")
    await transport.capture_participant_video("camera")
    await transport.capture_participant_video("screenVideo")
- **Impact:** Calling `await transport.capture_participant_video("screenVideo")` causes SmallWebRTC to spawn `_receive_video(SCREEN_VIDEO_SOURCE)`. When client is a mobile site inspection user with no screen-share track, `read_video_frame` hits `if video_track is None: await asyncio.sleep(0.01); continue`, executing a 100 Hz busy-wait spin loop for the entire duration of the inspection, burning host CPU and degrading real-time audio latency.
- **Recommendation:** Remove `await transport.capture_participant_video("screenVideo")` from `on_client_connected`. Only capture screen video if the client explicitly negotiates a screen-sharing track.

#### R36.3 `[P1-HIGH]` Best-frame quality filter only scores throttled frames, discarding 97% of candidate shots *(Domain Logic & Video Processing)*
- **Location:** `live-copilot/core/processors.py:321-326`
- **Evidence:** interval = self._burst_interval if now < self._burst_until else self._base_interval
if now - self._last_passed < interval:
    return
self._last_passed = now
self._prev_sample = self._sample(frame)
self._update_frame_buffer(frame, now)
- **Impact:** The best-frame quality scoring (`_update_frame_buffer`) is placed AFTER the framerate throttle (`if now - self._last_passed < interval: return`). At 30 FPS incoming video and `target_fps = 0.75`, 39 out of every 40 frames (~97.5%) are discarded before sharpness is evaluated. The 'sharpest recent frame buffer' only selects between the 2-4 throttled frames that happened to pass, ignoring all clear frames that occurred in between and defeating the purpose of buffering the sharpest shot for evidence capture.
- **Recommendation:** Update the sharp-frame buffer on every incoming `ImageFrame` (or at a higher sampling rate) before the egress rate throttle, or run a lightweight sharpness check on unthrottled frames so evidence snapshots actually capture the highest-quality moment.

#### R36.4 `[P1-HIGH]` Synchronous JPEG encoding and disk writes on the asyncio event loop induce audio stutter *(Performance & Backpressure)*
- **Location:** `live-copilot/core/processors.py:261-290`
- **Evidence:** img = _frame_to_pil(frame)
if img is None:
    return None
...
img.save(path, format="JPEG", quality=self._config.jpeg_quality)
...
if self._store and self._session_id is not None:
    self._store.log_artifact(...)
- **Impact:** `capture_evidence_photo` is called directly inside async tool handlers (`handle_capture`) and FastAPI route handlers (`/api/sessions/{session_id}/snap`). Executing synchronous PIL JPEG compression (`img.save`) and synchronous SQLite database disk writes (`log_artifact`) directly on the asyncio event loop blocks WebRTC audio streaming, causing audio packet loss, stutter, and latency spikes during live conversation.
- **Recommendation:** Offload image encoding (`img.save`) and SQLite persistence to an async thread executor via `asyncio.to_thread` or a background worker pool so the event loop remains unblocked.

#### R36.5 `[P1-HIGH]` Burst rate limiter rejects burst extensions, causing framerate collapse mid-speech *(Gating & Rate Limiting)*
- **Location:** `live-copilot/core/processors.py:185-191`
- **Evidence:** def _start_burst(self, now: float, reason: str) -> bool:
    if now < self._burst_until:
        return False
    self._burst_until = now + self._config.burst_duration_s
    self.bursts += 1
    logger.info(f"[gate] {reason} burst #{self.bursts}")
    return True
- **Impact:** If a burst is already active, `_start_burst` immediately returns `False` without extending `self._burst_until`. If motion continues or the user keeps talking at second 7.9 of an 8.0-second burst, the burst abruptly terminates at second 8.0 and throttles down to 0.75 FPS right in the middle of active inspection, ignoring continuous user actions.
- **Recommendation:** Extend the burst window on subsequent trigger events (e.g. `self._burst_until = max(self._burst_until, now + self._config.burst_duration_s)` subject to a maximum burst ceiling).

#### R36.6 `[P1-HIGH]` Camera-off detection fails silently when audio is muted and falsely triggers on network jitter *(Failure Recovery & State Machine)*
- **Location:** `live-copilot/core/processors.py:333-340`
- **Evidence:** elif isinstance(frame, InputAudioRawFrame):
    # Audio keeps flowing when video stops, so it doubles as the clock
    # for noticing that video stopped.
    if (
        self._camera_on
        and time.monotonic() - self._last_frame_at > self._config.camera_off_after_s
    ):
        await self._set_camera_state(False)
- **Impact:** Camera-off state detection piggybacks exclusively on incoming `InputAudioRawFrame` events. If the user mutes their microphone, if audio transport stalls, or if the connection abruptly drops (e.g. entering a basement Faraday cage), no `InputAudioRawFrame` arrives and `_set_camera_state(False)` never executes. The system remains stuck in `camera_on = True`. Conversely, any network jitter exceeding 4 seconds triggers an `LLMRunFrame` with `CAMERA_OFF_NOTE`, interrupting the user with spurious blindness warnings even if video recovers 50ms later.
- **Recommendation:** Use a dedicated periodic asyncio timer/heartbeat task to detect feed stalls rather than relying on audio frames, and implement debouncing before injecting camera-off state frames into the LLM context.

#### R36.7 `[P1-HIGH]` OpenAI Realtime backend silently ignores tools and tool handlers *(Contract Mismatch & API Parity)*
- **Location:** `live-copilot/core/openai_backend.py:21-54`
- **Evidence:** def create_llm(config: VisionConfig) -> OpenAIRealtimeLLMService:
    ...
    return OpenAIRealtimeLLMService(
        api_key=config.api_key,
        video_frame_detail="high",
        settings=OpenAIRealtimeLLMSettings(
            model=config.model or DEFAULT_MODEL,
            system_instruction=config.system_instruction,
            session_properties=SessionProperties(...),
        ),
    )
- **Impact:** While `core/gemini_backend.py` wires `config.tools` and registers `config.tool_handlers`, `core/openai_backend.py` completely ignores both `config.tools` and `config.tool_handlers`. Selecting `backend='openai'` silently disables all live tools (photo capture, checklist observation logging, hazard flags), breaking the promised pluggable backend abstraction without warning.
- **Recommendation:** Pass tools into `OpenAIRealtimeLLMSettings` and register function handlers on `OpenAIRealtimeLLMService`, or raise an explicit `NotImplementedError` if tool calling is unsupported on OpenAI Realtime.

#### R36.8 `[P2-MEDIUM]` Streaming TTSTextFrame fragments assistant transcripts into token-level SQLite transactions *(Data Integrity & Persistence)*
- **Location:** `live-copilot/core/processors.py:365-368`
- **Evidence:** elif name == "TTSTextFrame":
    text = getattr(frame, "text", "")
    if text:
        self._store.log_event(self._session_id, "transcript", "assistant", text)
- **Impact:** `GeminiLiveLLMService` pushes `TTSTextFrame` incrementally token by token as text streams from the server. `SessionLogger` inserts every individual token chunk into SQLite via `self._store.log_event` inside the live pipeline. This causes dozens of SQLite lock acquisitions and insert transactions per second on the main pipeline, fragmenting assistant utterances into hundreds of single-word rows in `events`.
- **Recommendation:** Buffer `TTSTextFrame` tokens until `LLMFullResponseEndFrame` or `TTSStoppedFrame` before logging the consolidated sentence/turn to SQLite.

#### R36.9 `[P2-MEDIUM]` Subsampled Laplacian variance aliases high-frequency noise against hardcoded blur threshold *(Algorithm & Computer Vision)*
- **Location:** `live-copilot/core/processors.py:101-124`
- **Evidence:** step = max(1, min(w, h) // 160)
sub = arr[::step, ::step]
...
lap = (
    -4.0 * gray[1:-1, 1:-1]
    + gray[:-2, 1:-1]
    + gray[2:, 1:-1]
    + gray[1:-1, :-2]
    + gray[1:-1, 2:]
)
return float(lap.var())
- **Impact:** `step` scales with resolution (step=6 for 1080p, step=1 for test images). Applying a discrete Laplacian filter across a raw subsampled grid without anti-aliasing causes severe spatial aliasing: high-frequency noise from dim German basements gets magnified into false high variance, while fine text (fuse ratings, serial numbers) is skipped between strides. Comparing this variable-stride variance to a hardcoded constant (`blur_threshold = 65.0`) causes false positives on noisy low-light images and false negatives on high-res camera feeds.
- **Recommendation:** Use proper area downsampling (e.g. `cv2.resize` or Pillow thumbnail with box filter) to a fixed canonical resolution (e.g. 320x240) before computing the Laplacian variance, ensuring variance scale remains invariant to input camera resolution.

#### R36.10 `[P2-MEDIUM]` Session runner mutates shared VisionConfig in-place, risking cross-session state corruption *(Concurrency & Shared State)*
- **Location:** `live-copilot/core/session.py:120-123`
- **Evidence:** if bind_tools is not None:
    tools_schema, tool_handlers = bind_tools(handle)
    config.tools = tools_schema
    config.tool_handlers = tool_handlers
- **Impact:** `run_vision_session` mutates the passed `config: VisionConfig` instance in-place by assigning session-bound `tools` and `tool_handlers` closures (which capture `handle`). If a single `VisionConfig` is shared across concurrent site inspections or reconnections, sessions overwrite each other's tool handlers and leak previous session handles into new connections.
- **Recommendation:** Shallow-copy or clone `VisionConfig` (e.g. `dataclasses.replace(config, ...)`) inside `run_vision_session` before attaching session-specific tools and handlers.

---

### R37 — Roast 37: Live-Copilot Model Backends (`5.5/10`)

**Summary Roast:** While `gemini_backend.py` is reasonably well constructed around Pipecat 1.5.0 and Gemini Live, the codebase falls prey to the classic hackathon trap of a 'paper backend': `openai_backend.py` is an unverified, untested facade that completely drops all 4 Reonic tool schemas and handlers, hardcodes high-resolution image detail that burns OpenAI's 128k context window in 3 minutes, and cannot even authenticate because the runtime only looks for GEMINI_API_KEY. Worse, both backends suffer from a reality disconnect: the advertised 1.5 FPS adaptive motion burst is silently dropped by Pipecat's 1-second interval clamp, and the comment claiming unpinned bilingual language detection is contradicted by Pipecat's hardcoded 'en-US' default.

**Verified Strengths:**
- Gemini backend cleanly utilizes modern Pipecat 1.5.0 `GeminiLiveLLMSettings` canonical configuration instead of deprecated top-level service kwargs.
- Correctly implements context window compression (`ContextWindowCompressionParams(enabled=True)`) on Gemini Live, which is critical for long-running multimodal video calls.
- Turn detection parameters for Gemini Live properly marry `EndSensitivity.END_SENSITIVITY_LOW` with custom `silence_duration_ms` to avoid interrupting natural thinking pauses.
- Gemini backend cleanly maps resolution enums from string inputs (`LOW`, `MEDIUM`, `HIGH`) to `GeminiMediaResolution`.

#### R37.1 `[P0-BLOCKER]` OpenAI backend completely drops tool definitions and handlers, rendering all 4 Reonic inspection tools dead *(Contract Mismatches & Broken Abstractions)*
- **Location:** `live-copilot\core\openai_backend.py:21-54`
- **Evidence:** In core/openai_backend.py (lines 21-54), `create_llm` receives `config: VisionConfig`, but never references `config.tools` or `config.tool_handlers`. Compare with gemini_backend.py (lines 52-54, 68-69):
```python
service_kwargs = {}
if config.tools is not None:
    service_kwargs['tools'] = config.tools
...
for tool_name, handler in (config.tool_handlers or {}).items():
    llm.register_function(tool_name, handler)
```
In openai_backend.py, OpenAIRealtimeLLMService is initialized with only model, system_instruction, and audio properties. Neither `tools` nor `llm.register_function` are ever invoked.
- **Impact:** The docstring of openai_backend.py claims 'everything above it — frame gating, camera-state injection, memory, the pipeline itself — is unchanged', but switching to the OpenAI backend silently breaks every single function-calling tool. When running with OpenAI, the assistant cannot capture evidence photos (`capture_evidence_photo`), cannot log observations (`log_checklist_observation`), cannot flag safety hazards (`flag_site_hazard_or_conflict`), and cannot query missing items (`get_missing_checklist_items`), reducing the copilot to a passive voice chatbot.
- **Recommendation:** Wire `tools` into OpenAIRealtimeLLMService (or `session_properties.tools`) and iterate over `config.tool_handlers.items()` to call `llm.register_function(name, handler)` exactly like `gemini_backend.py`. Add automated tests for openai_backend in `tests/test_backends.py`.

#### R37.2 `[P1-HIGH]` Language unpinning comment is false: Pipecat defaults to 'en-US', corrupting German site visit speech *(Domain Inaccuracies & Silent Failures)*
- **Location:** `live-copilot\core\gemini_backend.py:27-35`
- **Evidence:** In core/gemini_backend.py (lines 27-35):
```python
# Left unset, ASR re-detects the language on every utterance and will
# happily transcribe an English speaker into Korean mid-session. Only pin
# it when the session really is monolingual — a bilingual site visit mixing
# English and German technical terms should leave it free (None).
if config.language is not None:
    settings_kwargs['language'] = (
        config.language if isinstance(config.language, Language) else Language(config.language)
    )
```
Runtime inspection confirms that Pipecat's `GeminiLiveLLMSettings` hardcodes `language='en-US'` by default (`self.Settings(..., language='en-US')`). When `config.language is None`, `settings_kwargs` leaves `language` omitted, causing Pipecat to pass `language_code='en-US'` into `SpeechConfig(language_code=language)`.
- **Impact:** Contrary to the code comment, leaving `config.language=None` does NOT leave speech recognition unpinned or free. Gemini Live is explicitly commanded to transcribe using US English. During a site visit in Germany where electricians and inspectors speak German or mix technical jargon ('Zählerschrank', 'Wechselrichter', 'Sicherungsautomat'), Gemini ASR forcefully maps German speech into English phonetic garbage.
- **Recommendation:** Explicitly configure language based on the visit locale (e.g. `de-DE` or pass `None` directly into Pipecat settings if the underlying SDK supports auto-detection) rather than assuming omitting it leaves it unpinned. Do not rely on Pipecat defaults which silently force `en-US`.

#### R37.3 `[P1-HIGH]` Advertised 1.5 FPS video burst is dead code: Pipecat hardcodes a 1-second frame drop guard *(Latency & Cost Traps)*
- **Location:** `live-copilot\core\config.py:40, processors.py:157, and gemini_backend.py:55`
- **Evidence:** In core/config.py (lines 39-42) and README.md:
```python
target_fps: float = 0.75
burst_fps: float = 1.5
```
VideoGate in core/processors.py (lines 156-158) calculates `_burst_interval = 1.0 / 1.5 = 0.667s`. However, Pipecat's `GeminiLiveLLMService._send_user_video` and `OpenAIRealtimeLLMService._send_user_video` both hardcode an internal 1-second rate-limiter:
```python
now = time.time()
if now - self._last_sent_time < 1:
    return  # Ignore if less than 1 second has passed
```
- **Impact:** Every single burst frame pushed by `VideoGate` at 1.5 fps (interval ~667ms) is silently discarded by Pipecat's `_send_user_video` check (`now - _last_sent_time < 1`). The much-touted adaptive motion/speech burst mechanism is completely neutralized at the backend boundary and cannot exceed 1.0 fps in practice.
- **Recommendation:** Either document the 1 fps ceiling imposed by Pipecat's service layer or subclass/override `_send_user_video` to respect `config.burst_fps` when bursts are triggered.

#### R37.4 `[P1-HIGH]` Hardcoded high video detail and lack of context pruning causes fatal OpenAI token blowup within 3 minutes *(Latency & Cost Traps)*
- **Location:** `live-copilot\core\openai_backend.py:40`
- **Evidence:** In core/openai_backend.py (line 40):
```python
return OpenAIRealtimeLLMService(
    api_key=config.api_key,
    video_frame_detail='high',
    settings=OpenAIRealtimeLLMSettings(...),
)
```
Notice `video_frame_detail='high'` is hardcoded, ignoring `config.media_resolution`. Furthermore, `OpenAIRealtimeLLMService` pushes every video frame as a permanent conversation message (`events.ConversationItem(type='message', role='user', content=[events.ItemContent(type='input_image', ...)])`). OpenAIRealtime has no context window compression configured (unlike Gemini Live's `ContextWindowCompressionParams(enabled=True)`).
- **Impact:** High-detail image frames in OpenAI Realtime cost ~765 tokens per image. At 1 frame/second, a site inspection generates 60 frames/min = ~45,000 input tokens per minute. Within 3 minutes of live camera inspection, the 128,000 token context window is completely exhausted, resulting in a fatal `context_length_exceeded` crash and high unexpected API billing.
- **Recommendation:** Map `config.media_resolution` to `video_frame_detail` ('low' for standard streaming). Implement periodic pruning of old image conversation items from the OpenAI Realtime conversation state via client events.

#### R37.5 `[P1-HIGH]` Zero reconnection logic or error recovery in either backend for field disconnects *(Reliability & Exception Handling)*
- **Location:** `live-copilot\core\gemini_backend.py:24-71 & core/openai_backend.py:21-54`
- **Evidence:** In both core/gemini_backend.py (lines 24-71) and core/openai_backend.py (lines 21-54), there is not a single `try/except` block, error callback handler, or session resumption configuration. Neither backend configures Pipecat's `session_resumption` handle nor hooks into `on_error` callbacks.
- **Impact:** Site visits frequently encounter spotty Wi-Fi and 4G/5G dead zones when inspecting basements, attics, or metal meter cabinets. When the WebSocket connection drops or encounters a temporary timeout, the entire pipeline terminates abruptly. The user gets no spoken or visual cue that the session died, and all in-flight inspection state is lost.
- **Recommendation:** Configure session resumption (`SessionResumptionConfig` with persistent handle) for Gemini Live, and register error handlers on the LLM services that push descriptive speech or visual alerts through SmallWebRTC before failing.

#### R37.6 `[P2-MEDIUM]` OpenAI backend auth fails by default due to Gemini-specific environment key resolution *(Contract Mismatches & Broken Abstractions)*
- **Location:** `live-copilot\reonic_copilot\server.py:78 & core/openai_backend.py:39`
- **Evidence:** In reonic_copilot/server.py (line 78):
```python
self.api_key = api_key or os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY') or ''
```
In server.py:162-171, `VisionConfig(api_key=runtime.api_key)` is created using only the Gemini/Google API key. Neither `server.py` nor `openai_backend.py` inspects `os.environ.get('OPENAI_API_KEY')`.
- **Impact:** Calling `run_vision_session(..., backend='openai')` or trying to use the OpenAI backend fails with 401 Unauthorized or an invalid API key error unless the user bizarrely put their OpenAI key inside `GEMINI_API_KEY`.
- **Recommendation:** Check `os.environ.get('OPENAI_API_KEY')` in `openai_backend.py` if `config.api_key` is empty or belongs to Google (`AIza...`), or make `VisionConfig` backend-aware regarding auth credentials.

#### R37.7 `[P2-MEDIUM]` Unchecked `Language(config.language)` constructor crashes server on common language names *(Input Validation & Crash Risks)*
- **Location:** `live-copilot\core\gemini_backend.py:33-34`
- **Evidence:** In core/gemini_backend.py (lines 31-34):
```python
if config.language is not None:
    settings_kwargs['language'] = (
        config.language if isinstance(config.language, Language) else Language(config.language)
    )
```
In reonic_copilot/server.py (line 154), `language = body.get('language')` accepts raw user input from POST /api/offer. Passing string values like `'German'`, `'Deutsch'`, `'English'`, or `'DE'` causes Python's Enum constructor `Language('German')` to raise `ValueError: 'German' is not a valid Language`.
- **Impact:** An unhandled `ValueError` in `create_llm` crashes the `/api/offer` FastAPI request with an unhandled 500 error before WebRTC SDP negotiation can even begin.
- **Recommendation:** Wrap `Language(config.language)` in a try/except block or normalize input strings (e.g. lowercase, ISO code mapping) before attempting Enum conversion.

#### R37.8 `[P3-NIT]` Plaintext API key leaked in dataclass string representation and error logs *(Security & Secret Management)*
- **Location:** `live-copilot\core\config.py:21`
- **Evidence:** In core/config.py (lines 14-22):
```python
@dataclass
class VisionConfig:
    api_key: str
```
`api_key` is a standard dataclass field without `repr=False`.
- **Impact:** Whenever `VisionConfig` is formatted in logs (e.g. `logger.info(f'{config}')`), serialized, or dumped in test assertion errors / unhandled traceback logs, the production Google or OpenAI API key is leaked in plaintext into server logs.
- **Recommendation:** Declare `api_key: str = field(repr=False)` in `VisionConfig` to prevent accidental credential leakage in log streams and exception traces.
- **GitHub Context / Partial Overlap:** #48 covers PII in site-visit-copilot/app/ logs, not VisionConfig.api_key repr in live-copilot/.

---

### R38 — Roast 38: Live-Copilot Memory & SQLite DB (`3/10`)

**Summary Roast:** SessionStore tries to be a lightweight embedded visit repository, but it combines several classic database anti-patterns: it leaks open SQLite connections on every query by misusing `with conn as c:`, hammers `PRAGMA journal_mode=WAL` on every single insert, blocks the Pipecat real-time async event loop with synchronous disk I/O on every transcription frame, and locks the event loop for up to 6 seconds on client disconnect with a synchronous Gemini LLM call. To top it off, the committed `reonic_copilot.db` file in `data/` triggers a fatal `unable to open database file` crash on startup on Windows when launching `python -m reonic_copilot.server`. Zero indexes exist across all child tables, and sensitive homeowner transcripts and interior photos are persisted unencrypted without even a `.gitignore` to prevent committing them to Git.

**Verified Strengths:**
- Clean separation of visit data concerns (sessions, events, usage, artifacts, observations, flags) matching the Reonic audit bundle format.
- Strict anti-hallucination guard in `end_session()`: skips LLM summarization if the user never spoke, preventing greeting-only hallucination loops across sessions.
- All DML operations correctly use parameterized queries (`?`) preventing standard SQL injection vectors.
- Session scoping mechanism (`scope="reonic:{property_id}"`) enables multi-property visit separation in memory.

#### R38.1 `[P0-BLOCKER]` Fatal Startup Crash: Default Server Boot Crashes on Committed reonic_copilot.db with OperationalError *(Runtime Crash / Windows Deployment)*
- **Location:** `live-copilot/core/memory.py:46-52 and live-copilot/reonic_copilot/server.py:79-82, 320-341`
- **Evidence:** Traceback from starting `python -m reonic_copilot.server`:
  File "live-copilot\reonic_copilot\server.py", line 79, in __init__
    self.store = SessionStore(self.data_dir / "reonic_copilot.db", ...)
  File "live-copilot\core\memory.py", line 44, in __init__
    self.init_db()
  File "live-copilot\core\memory.py", line 52, in init_db
    with self._lock, self._conn() as c:
  File "live-copilot\core\memory.py", line 48, in _conn
    conn.execute("PRAGMA journal_mode=WAL")
sqlite3.OperationalError: unable to open database file
- **Impact:** Any judge following the official README quickstart instructions (`cd live-copilot; python -m reonic_copilot.server`) experiences an immediate fatal crash on boot because `reonic_copilot.db` is pre-committed in `live-copilot/data/` with WAL header flags (bytes 18-19 = [2, 2]) without write/shared-memory access, killing the demo before any WebRTC session starts.
- **Recommendation:** Catch operational errors on startup, resolve canonical paths with `Path.resolve()`, do not commit pre-created `.db` files into the repo, and gracefully fall back to a freshly initialized database or temporary path if disk WAL locking fails.

#### R38.2 `[P1-HIGH]` Synchronous SQLite Disk I/O Invoked Inside Pipecat Real-Time Streaming Frame Loop *(Concurrency / Performance)*
- **Location:** `live-copilot/core/processors.py:355-376 and live-copilot/core/memory.py:96-101`
- **Evidence:** In `live-copilot/core/processors.py` lines 355-376:
```python
async def process_frame(self, frame: Frame, direction: FrameDirection):
    ...
    if name == "TranscriptionFrame":
        text = getattr(frame, "text", "")
        if text:
            self._store.log_event(self._session_id, "transcript", "user", text)
    elif name == "TTSTextFrame":
        text = getattr(frame, "text", "")
        if text:
            self._store.log_event(self._session_id, "transcript", "assistant", text)
```
In `live-copilot/core/memory.py` lines 96-101:
```python
def log_event(self, session_id: int, kind: str, role: str, text: str):
    with self._lock, self._conn() as c:
        c.execute("INSERT INTO events ...", (session_id, time.time(), kind, role, text))
```
- **Impact:** Synchronous file I/O and SQLite operations are executed inside the Pipecat real-time streaming pipeline directly on the asyncio event loop. For every incoming transcription and TTS chunk, synchronous DB I/O blocks the event loop, causing audio buffer under-runs, WebRTC packet delay, and speech stuttering during live Gemini Live conversations.
- **Recommendation:** Offload database writes to an asyncio executor via `asyncio.to_thread` or buffer log events in an in-memory `asyncio.Queue` consumed by a background worker task.

#### R38.3 `[P1-HIGH]` Blocking Synchronous Gemini HTTP Call in Async Client Disconnect Handler *(Concurrency / Latency)*
- **Location:** `live-copilot/core/session.py:161-162 and live-copilot/core/memory.py:270-277, 288-295`
- **Evidence:** In `live-copilot/core/session.py` lines 154-162:
```python
@transport.event_handler("on_client_disconnected")
async def on_client_disconnected(transport, client):
    ...
    if store and session_id is not None:
        store.end_session(session_id)
```
In `live-copilot/core/memory.py` lines 270-277, 288-290:
```python
def _llm_summary(self, lines: list[tuple[str, str]]) -> str:
    from google import genai
    transcript = "\n".join(f"{role}: {text}" for role, text in lines)[:24000]
    client = genai.Client(api_key=self._summary_api_key)
    resp = client.models.generate_content(model=self._summary_model, contents=SUMMARY_PROMPT + transcript)
    return (resp.text or "").strip()
```
- **Impact:** When a client disconnects, `end_session()` triggers a synchronous, blocking HTTP call to Google Gemini (`client.models.generate_content`) right inside the async event loop. This freezes the entire asyncio event loop for 2 to 6+ seconds, stopping all concurrent WebRTC handshakes, heartbeats, and frame processing.
- **Recommendation:** Make `end_session` async or run the summarizer via `asyncio.to_thread` / `client.aio.models.generate_content` as a detached background task so client disconnect does not stall the server.

#### R38.4 `[P1-HIGH]` Connection and File Handle Leak: `with self._conn()` Never Closes SQLite Connections *(Resource Management)*
- **Location:** `live-copilot/core/memory.py:46-49, 52, 90, 97, 104, 125, 154, 171, 179, 187, 210, 228, 247, 256, 296, 303, 320, 329`
- **Evidence:** In `live-copilot/core/memory.py` lines 46-49 and across all query methods:
```python
def _conn(self):
    conn = sqlite3.connect(self.db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn
```
Called as:
```python
with self._lock, self._conn() as c:
    ...
```
- **Impact:** In Python's standard `sqlite3` library, using a connection object as a context manager (`with conn as c:`) only manages transaction commit/rollback; it NEVER closes the underlying database connection. Every call to `start_session`, `log_event`, `log_usage`, `get_artifacts`, `get_flags`, etc. leaks an open SQLite connection. On Windows, this retains open file locks on `reonic_copilot.db`, `reonic_copilot.db-wal`, and `reonic_copilot.db-shm`, eventually causing `Too many open files` or `PermissionError`.
- **Recommendation:** Either keep a persistent connection or use a proper context manager pattern `with closing(self._conn()) as conn: with conn: ...`, ensuring `conn.close()` is always invoked.

#### R38.5 `[P1-HIGH]` Redundant `PRAGMA journal_mode=WAL` Executed on Every Query Connection *(Database Lock Contention)*
- **Location:** `live-copilot/core/memory.py:46-49`
- **Evidence:** In `live-copilot/core/memory.py` lines 46-49:
```python
def _conn(self):
    conn = sqlite3.connect(self.db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn
```
- **Impact:** `PRAGMA journal_mode=WAL` is a persistent database header setting that requires an exclusive write lock to verify. Executing this PRAGMA on every single connection open—which occurs multiple times per second for transcript events, metrics, and API polling—causes severe lock contention and `sqlite3.OperationalError: database is locked` under concurrency.
- **Recommendation:** Set `PRAGMA journal_mode=WAL` once during `init_db()`. In `_conn()`, only set lightweight connection pragmas such as `PRAGMA busy_timeout = 5000` and `PRAGMA synchronous = NORMAL`.

#### R38.6 `[P2-MEDIUM]` Missing Foreign Keys and Missing Indexes Cause Full Table Scans and Broken Relational Integrity *(Schema Design / Performance)*
- **Location:** `live-copilot/core/memory.py:53-87`
- **Evidence:** In `live-copilot/core/memory.py` lines 53-87:
```sql
CREATE TABLE IF NOT EXISTS sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, started_at REAL, ended_at REAL, summary TEXT, scope TEXT DEFAULT 'default')
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, ts REAL, kind TEXT, role TEXT, text TEXT)
CREATE TABLE IF NOT EXISTS usage (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, ts REAL, prompt_tokens INTEGER, completion_tokens INTEGER)
CREATE TABLE IF NOT EXISTS artifacts (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, ts REAL, photo_id TEXT, slot_id TEXT, label TEXT, filename TEXT, path TEXT, sharpness REAL, is_blurry INTEGER, trigger TEXT, notes TEXT)
CREATE TABLE IF NOT EXISTS observations (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, ts REAL, item_id TEXT, value TEXT, evidence TEXT, confidence TEXT)
CREATE TABLE IF NOT EXISTS flags (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, ts REAL, kind TEXT, severity TEXT, title TEXT, details TEXT, photo_id TEXT)
```
- **Impact:** 1) Zero indexes exist on foreign reference keys (`events.session_id`, `artifacts.session_id`, `observations.session_id`, `flags.session_id`, `sessions.scope`). Every polling request from the frontend to `session_state` or `get_last_summary` executes full table scans.
2) No `FOREIGN KEY (session_id) REFERENCES sessions(id)` definitions exist, nor is `PRAGMA foreign_keys = ON` executed. Deleting or invalidating sessions creates orphaned rows with no relational integrity.
- **Recommendation:** Add proper foreign key constraints with `ON DELETE CASCADE` and create indexes on `(session_id, ts)`, `(scope, id)`, and `(session_id, kind)`.

#### R38.7 `[P2-MEDIUM]` Fragile Migration Anti-Pattern Swallowing All OperationalErrors *(Schema Evolution / Error Handling)*
- **Location:** `live-copilot/core/memory.py:58-61`
- **Evidence:** In `live-copilot/core/memory.py` lines 58-61:
```python
try:
    c.execute("ALTER TABLE sessions ADD COLUMN scope TEXT DEFAULT 'default'")
except sqlite3.OperationalError:
    pass
```
- **Impact:** `init_db()` attempts an ad-hoc schema migration by blindly swallowing `sqlite3.OperationalError`. This hides real database issues (e.g., read-only filesystem, corrupt SQLite tables, lock timeouts) and provides zero versioning for future schema updates. If a table definition changes, existing databases fail silently without proper schema migrations.
- **Recommendation:** Use `PRAGMA user_version` to track schema version numbers and execute explicit, versioned migration steps rather than catch-all exception suppression.

#### R38.8 `[P2-MEDIUM]` Unencrypted PII Stored in Local DB Without `.gitignore` in live-copilot *(Security / Privacy (GDPR))*
- **Location:** `live-copilot/core/memory.py:53-87, 99 and live-copilot/data/reonic_copilot.db`
- **Evidence:** In `live-copilot/core/memory.py`:
- `events` stores verbatim audio transcript text
- `artifacts` stores photo paths and descriptions of private homeowner electrical installations, meters, and rooms
- `sessions` stores `scope = "reonic:<property_id>"` and LLM visit summaries
In filesystem:
`live-copilot/data/reonic_copilot.db` is stored unencrypted in the repository, and `live-copilot/` lacks a `.gitignore` file.
- **Impact:** Customer PII (homeowner conversations, home address/property IDs, interior electrical panel photos) is persisted in cleartext SQLite with no encryption at rest. Because `live-copilot/` has no `.gitignore`, private customer data and captured site photos are at severe risk of accidental git commit into public source control, violating GDPR.
- **Recommendation:** Add a `.gitignore` in `live-copilot/` ignoring `data/*.db` and `data/captures/`, and provide encryption at rest (or SQLCipher / field-level AES encryption) for sensitive audio transcripts and homeowner identifiers.
- **GitHub Context / Partial Overlap:** #47 and #51 cover site-visit-copilot/data/ and its .gitignore, whereas live-copilot/ sits outside the repo and was excluded from the security review.

#### R38.9 `[P2-MEDIUM]` Unbounded Data Growth with No Session Retention or GDPR Erasure Mechanism *(Data Lifecycle / GDPR)*
- **Location:** `live-copilot/core/memory.py:1-358`
- **Evidence:** Throughout `live-copilot/core/memory.py` and `live-copilot/reonic_copilot/server.py`, there is not a single `DELETE`, `DROP`, `VACUUM`, or retention pruning routine. The database only performs `INSERT`, `SELECT`, and `UPDATE`.
- **Impact:** Storage grows indefinitely without bounds. Customer audio transcripts and photos can never be pruned or purged. The system fails compliance with GDPR 'right to erasure' (Article 17) and site visit retention limits.
- **Recommendation:** Implement `delete_session(session_id)` that purges session records and unlinks associated capture files, along with an automated retention cleanup policy and `VACUUM` scheduling.
- **GitHub Context / Partial Overlap:** #25 and #47 track GDPR erasure for site-visit-copilot visits, not live-copilot SQLite SessionStore.

---

### R39 — Roast 39: Live-Copilot Schema Prompt vs Ground Truth (`2.5/10`)

**Summary Roast:** Every single schema bug explicitly documented in REONIC_GROUND_TRUTH.md §5 is STILL unfixed in live-copilot/reonic_copilot/schema_prompt.py — and empirical testing against data_reonic_big_hack/checklist.example.en.json reveals the breakage is even worse than warned. Feeding the official 76-item Reonic checklist into parse_reonic_schema() strips 100% of Radio answer choices (0/20 options extracted), collapses 18 ImageParts into 16 parent item UUIDs (losing the boiler nameplate and non-covered roof slots while falsely marking 6 optional slots REQUIRED), flattens all 3 multi-part Checkboxes (10 optional parts) into REQUIRED booleans, and injects 12 Titles, 2 Descriptions, and 7 human-only Signatures as REQUIRED fillable text fields — inflating 26 genuine AI-fillable required tasks into 54 (55.6% bogus required items). On top of that, there is zero ConditionalAction support, and build_reonic_instruction() dumps an 11,885-char (~3k-token) ungrouped wall of 76 raw 36-char UUIDs with 14 duplicate-label collisions directly into Gemini Live with no short aliases or server-side UUID validation. Unit tests stayed green only because DEFAULT_REONIC_SCHEMA and test_reonic_copilot.py use a completely invented toy schema and never once parse checklist.example.en.json. If a judge uploads the real Reonic schema via POST /api/schema during the demo, both live tool calling and Stage-2 handoff collapse immediately.

**Verified Strengths:**
- Clean, dependency-free module layout (pure dataclasses + stdlib) that is easy to refactor cleanly once aligned with checklist.types.ts.
- Strong live-voice coaching guardrails in build_reonic_instruction() (lines 282-324): crisp consultant vs homeowner personas, safety rule against asking homeowners to touch wiring/unscrew covers, explicit prohibition on claiming 100% lab certainty for asbestos, camera-state honesty rules, and immediate blur-retake coaching.
- Stage-1/Stage-2 architecture cleanly shares ParsedChecklist across prompt generation (schema_prompt.py), tool definitions (tools.py), and synthesis (handoff.py) — meaning fixing schema_prompt.py will immediately unlock downstream correctness across the whole live-copilot stack.

#### R39.1 `[P0-BLOCKER]` Image.parts[] completely ignored: 18 slots collapsed to 16 parent UUIDs & 6 optional slots marked REQUIRED *(schema-mismatch)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:213-236, 258-259`
- **Evidence:** schema_prompt.py:213-236 creates one ChecklistItem per ImageItem using parent item['id'] and `required=bool(item.get("required", True))`, never reading `item["parts"]`. In checklist.types.ts:110-127, ImageItem has NO top-level `required`; each ImagePart carries `{id, title, description, required, maxAttachments, allowedAttachmentType}`. Running `parse_reonic_schema()` on checklist.example.en.json collapses 18 ImageParts into 16 parent item UUIDs, dropping `842e9534-7f80-452a-b4af-4f8159b44e9a` ("Roof surfaces to cover") / `c917b002-098d-4a22-bc66-b1846b33a641` ("Roof surfaces not to cover") (lines 247-263) and `a154952f-5a94-4b6b-b528-904b8e5683f7` ("Current heating system") / `02baa8c8-cfca-40e3-a872-f7e2c1b1221e` ("Nameplate of the current heating system") (lines 493-510), while marking all 6 optional Grid Registration Image items (required=false on parts, lines 881-943, 1089-1119) as REQUIRED.
- **Impact:** REONIC_GROUND_TRUTH.md §5 bug STILL PRESENT. Live photos are tagged with parent ImageItem UUIDs instead of ImagePart UUIDs, breaking Reonic slot routing; multi-slot items mark complete after 1 photo (silently missing the boiler nameplate and non-covered roof); and the copilot nags users for 6 optional PDF/photo uploads (e.g. Power of Attorney).
- **Recommendation:** Expand every `Image` item over `item["parts"]`, emitting one photo slot per `ImagePart` keyed by `(item["id"], part["id"])` with `part["title"]`, `part["required"]`, `maxAttachments`, and `allowedAttachmentType`.

#### R39.2 `[P0-BLOCKER]` All 20 Radio items lose 100% of their options and part UUIDs (0/20 extracted) *(schema-mismatch)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:221-224, 261-262`
- **Evidence:** schema_prompt.py:221-224 reads `item.get("options") or item.get("choices") or []` and `o.get("label") or o.get("value")`. In checklist.types.ts:95-108, RadioItem uses `parts: RadioPart[]` with `{id, text}`. Empirically verified on checklist.example.en.json: all 20 parsed `select` items have `options == []` (0/20 populated). Prompt renders `- 6c27d96c-a094-4a04-a792-66b929c22029 (REQUIRED): Desired system size in kWp` with zero answer choices or RadioPart UUIDs.
- **Impact:** Every single Radio question in the live prompt and Stage-2 handoff (`handoff.py:155`) is stripped of its allowed enum choices and part UUIDs. Gemini Live will hallucinate free-text strings (e.g., "about 8 kW" instead of `7-10 kWp` / `20008972-5d23-4df1-8f6b-8f0933b4e24c`) that cannot map back to Reonic RadioPart selections.
- **Recommendation:** Parse `item["parts"]` for `Radio` items, preserving both `part["id"]` and `part["text"]`, render allowed option texts in the prompt, and resolve selected text back to `part.id` deterministically server-side.

#### R39.3 `[P0-BLOCKER]` Display-only items (Title/Description/etc.) and human-only Signatures injected as REQUIRED fillable text fields *(schema-mismatch)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:188-198, 232, 255-269`
- **Evidence:** `_normalize_type()` (schema_prompt.py:188-198) defaults every unknown type (`Title`, `Description`, `Signature`, `PlannedLayout`, `Datasheets`, `ComponentList`, `CircuitPlan`) to `"text"`. Because `Title` and `Description` omit `required` (checklist.types.ts:156-164), `bool(item.get("required", True))` (line 232) marks all 12 Titles, 2 Descriptions, and 7 Signatures as REQUIRED fillable fields. On checklist.example.en.json, 54 items are marked REQUIRED vs only 26 genuinely required AI-fillable tasks (30/54 = 55.6% false-positive REQUIRED items). Prompt literally orders Gemini to call `log_checklist_observation` for `6d9e0476-771e-44d3-85ce-acdcaf314f5e (REQUIRED): Building` and 7 Signatures (`checklist.types.ts:142`: "Never derived from collected data").
- **Impact:** REONIC_GROUND_TRUTH.md §5 bug STILL PRESENT. `get_missing_checklist_items()` (`tools.py:36-70`) can never reach `complete: True` unless Gemini hallucinates values for section titles and forges 7 human signatures. `build_offline_synthesis()` (`handoff.py:69-115`) generates homeowner follow-up SMSes asking them to send `"Customer's PV product wishes"` and `"Building"`.
- **Recommendation:** Explicitly handle all 11 `ChecklistItemType` variants from `checklist.types.ts:35-48`: exclude `Title`, `PlannedLayout`, `Datasheets`, `ComponentList`, `CircuitPlan` from fillable fields; attach `Description` items as non-fillable contextual instructions; track `Signature` items separately as `needs_human` and never expose them to `log_checklist_observation`.

#### R39.4 `[P0-BLOCKER]` Checkbox flattened to a single REQUIRED boolean, dropping all 10 CheckboxPart options & UUIDs *(schema-mismatch)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:194-195, 213-236`
- **Evidence:** `_normalize_type("Checkbox")` returns `"boolean"` (schema_prompt.py:194-195), ignoring `parts: CheckboxPart[]` (`checklist.types.ts:80-92`). Because `CheckboxItem` has no top-level `required`, line 232 marks all 3 Checkbox items as REQUIRED even though all 10 `CheckboxPart`s in checklist.example.en.json (lines 407-423, 945-971, 1121-1147) have `required: false`. Prompt renders `- b4da743f-5a00-4b3f-b8d5-2a2760ad8a3a (REQUIRED): How is hot water supplied?` with neither `"Hot water storage tank"` nor `"Instantaneous water heater"`, and two identical `- Photo quality check` lines missing all 4 quality sub-tasks.
- **Impact:** REONIC_GROUND_TRUTH.md §5 bug STILL PRESENT. Breaks the exact hot-water contradiction scenario advertised in line 311 (cannot select tank vs instantaneous heater parts) and prevents populating any of the 4 `Photo quality check` checkbox sub-tasks in Blocks 2 & 3.
- **Recommendation:** Parse `Checkbox` items into their individual `CheckboxPart` entries (`id`, `text`, `required`), represent multi-select part arrays in observations/handoff, and default `required` to `False` if omitted at item level.

#### R39.5 `[P1-HIGH]` Zero ConditionalAction parsing or DAG evaluation breaks Any-Checklist support *(missing-feature)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:13-22, 201-270`
- **Evidence:** `ChecklistItem` dataclass (schema_prompt.py:13-22) and `parse_reonic_schema()` (lines 201-238) completely discard `conditionalAction` on `ChecklistBlock`, `ChecklistSegment`, and `ChecklistItem` (`checklist.types.ts:19-20, 29-30, 55-76`). Neither `_format_checklist_for_prompt()` nor `compute_missing_items()` (`tools.py:19-70`) evaluates `show`/`hide` `partFilled` conditions.
- **Impact:** REONIC_GROUND_TRUTH.md §5 bug STILL PRESENT. Violates `checklist.types.ts:60-68` ("hidden elements are not filled out; parts of a hidden item count as not filled"). On any judge-supplied checklist with conditional branching, the copilot will prompt for hidden items and falsely flag hidden required items as missing.
- **Recommendation:** Preserve `conditionalAction` at block, segment, and item levels; implement a deterministic `evaluate_visibility(checklist, state)` DAG evaluator (handling cascading block->segment->item hiding where hidden parts count as `filled: false`); filter hidden items out of both the prompt and `compute_missing_items()`.

#### R39.6 `[P1-HIGH]` ~3k-token prompt dumps 76 raw UUIDs with zero block/segment grouping and 14 duplicate-label collisions *(prompt-engineering-hallucination)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:241-270; live-copilot/reonic_copilot/tools.py:89-123, 195-249`
- **Evidence:** Feeding checklist.example.en.json into `build_reonic_instruction()` yields 11,885 chars (~2,971 tokens, 102 lines) with 76 raw 36-char UUIDv4 strings. `_format_checklist_for_prompt()` (lines 253-270) discards `it.block` and `it.segment`, producing 14 sets of identical duplicate labels with different UUIDs and zero disambiguating context (e.g., two identical `Photo of meter 1.8.0`, two `Meter number`, two `Meter location`, two `Photo quality check`, four `Consultant's signature`). Furthermore, `tools.py:89-123` uses unconstrained `type: "string"` (no enum) and `handle_capture`/`handle_observation` (`tools.py:195-249`) never validate returned UUIDs against `checklist.item_ids()`.
- **Impact:** Asking `gemini-3.1-flash-live-preview` to copy random 36-char hex UUIDs verbatim from a ~3k-token prompt during real-time speech/vision streaming causes UUID transcription errors and wrong-block collisions (PV vs Heat Pump grid registration). Any single mistyped character silently orphans the photo/observation so `compute_missing_items()` never marks the slot filled.
- **Recommendation:** Group items by `[Block > Segment]` in the prompt, assign compact deterministic aliases (e.g., `P01`..`P18`, `F01`..`F39`) with enum constraints in `FunctionSchema`, resolve aliases to exact `(item_id, part_id)` UUIDs server-side, and reject/error on unknown IDs in tool handlers.

#### R39.7 `[P1-HIGH]` Hardcoded PV/HP/roof prompts contradict Any-Checklist claim, while toy DEFAULT_REONIC_SCHEMA masked all bugs in tests *(domain-hardcoding-test-gap)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:71-185, 308-315, 340-341; live-copilot/tests/test_reonic_copilot.py:44-72`
- **Evidence:** `build_reonic_instruction()` (lines 308-315) hardcodes PV/HP/German assumptions (`Outdated Meter Cabinet (Zählerschrank)`, `Possible Asbestos Roof (Wellasbest / Eternit)`, `Durchlauferhitzer/Speicher`, `meter cabinet, HAK, roof, heating room, inverter wall`) and `build_reonic_greeting()` (line 341) hardcodes `"meter-cabinet, roof, or heating issues"`. Meanwhile `DEFAULT_REONIC_SCHEMA` (lines 71-185) uses an invented mock JSON format (`id: "photo_meter_cabinet_open"`, `type: "select"`, `options: [...]`, `hint: "..."`) that violates `checklist.types.ts`, and `test_reonic_copilot.py:44-71` only tests custom mock dicts (even asserting `"possible_asbestos_roof" in prompt` for a Garage Wallbox checklist) and NEVER parses `checklist.example.en.json`.
- **Impact:** Contradicts the docstring's "Works with any Reonic schema.json" claim on non-PV/HP checklists (e.g., Wallbox or electrical installation) and gave the team 100% green unit tests while hiding total breakage against the real Reonic challenge schema.
- **Recommendation:** Replace `DEFAULT_REONIC_SCHEMA` with a schema strictly conforming to `checklist.types.ts`, add a pytest regression suite parsing `checklist.example.en.json` + a synthetic `ConditionalAction` checklist, and gate PV/roof/HP domain heuristics on active checklist content or make hazard guidance schema-adaptive.

#### R39.8 `[P2-MEDIUM]` Silent fallback to full 76-item checklist when target_slots does not match leaks full form in homeowner mode *(prompt-hygiene-silent-fallback)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:247-251`
- **Evidence:** `_format_checklist_for_prompt()` (schema_prompt.py:247-251): `filtered = [i for i in items if i.item_id in wanted]; if filtered: items = filtered`. If `target_slots` passes real `ImagePart` UUIDs or any mismatched ID, `filtered` is empty and the function silently falls back to dumping ALL 76 checklist items into the prompt.
- **Impact:** In `mode="homeowner"` (intended for targeted missing-photo capture), passing real `ImagePart` UUIDs silently fails to scope the session and exposes all 76 internal consultant fields (competitor offers, DOB, § 14a EnWG, signatures) to the homeowner.
- **Recommendation:** Match `target_slots` against both `part_id` and `item_id`, and raise a 400 validation error (or return an explicit empty-target warning) when `target_slots` is non-empty but matches nothing.

#### R39.9 `[P2-MEDIUM]` Ignores ChecklistParentType (`type`) and leaks raw `<mark>` HTML tags into voice system prompt *(schema-fidelity)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:204, 234, 257`
- **Evidence:** `parse_reonic_schema()` (schema_prompt.py:204) ignores `raw.get("type")` (`ChecklistParentType`, e.g. `"h360Offer"`), falling back to `"Reonic Site Visit Checklist"` whenever optional `name` is omitted (`checklist.types.ts:6-10`, `checklist.example.en.json:1-2`). Line 234 also injects raw Markdown/HTML tags verbatim from descriptions into the spoken-copilot prompt (`**<mark>Note all other customer wishes here</mark>**` at `checklist.example.en.json:115`, `<mark>These measurements...</mark>` at line 521).
- **Impact:** Loses checklist lifecycle stage context (`h360Offer` vs `h360Installation` vs `electricalOffer`) and leaks HTML markup noise into the real-time voice system instruction.
- **Recommendation:** Capture `checklist_type = raw.get("type")` on `ParsedChecklist` (using it in the fallback title when `name` is omitted) and strip HTML tags (`<mark>`, etc.) from descriptions when building voice prompts.

---

### R40 — Roast 40: Live-Copilot Server, Tools & Handoff (`4/10`)

**Summary Roast:** `live-copilot` works as an isolated local WebRTC toy, and `site-visit-copilot` has solid D2 contracts — but the 'seamless integration' between them is pure theater. `LiveCopilotBridge` is 447 lines of unwired, untested dead code; `live-copilot` exports JSON to the user's clipboard instead of calling `POST /api/visits/{id}/sync`; every default `live-copilot` photo slot and field ID misses `LiveCopilotBridge` and `D2Ingestor`'s Reonic lookups; Stage-2 Gemini synthesis (`handoff.py`) never even sends photo bytes to Gemini; sharpness scaling mismatches mark every fallback upload blurry while fabricating 0.85 reflection/brightness compliance scores; and `server.py` exposes unauthenticated arbitrary-extension file upload directly into a `StaticFiles` mount (instant Stored XSS + OOM DoS) alongside multi-user session hijacking and a broken mountability docstring.

**Verified Strengths:**
- `VideoGate` (`live-copilot/core/processors.py:82-296`) implements clean pure-NumPy Laplacian sharpness scoring, a sliding sharp-frame buffer (`sharp_window_s`), and camera-off state injection (`CAMERA_OFF_NOTE` + `LLMRunFrame`) with zero OpenCV dependency.
- `site-visit-copilot/app/contracts/d2_ingest.py` defines crisp, strictly typed Pydantic v2 ingest/sync/feed contracts (`D2EventEnvelope`, `PhotoCapturePayload`, `VisionObservationPayload`, `TranscriptChunkPayload`, `CopilotFeedView`) with clean camelCase/snake_case `AliasChoices`.
- `LiveCopilotBridge` (`live_copilot_bridge.py`) implements deterministic SHA-256 idempotency keys (`_make_idempotency_key`), filters out assistant/copilot self-speech to prevent feedback-loop fact ingestion (lines 359-361), and conforms to the `D2InputAdapter` protocol.
- `live-copilot/reonic_copilot/handoff.py` includes a deterministic fallback (`build_offline_synthesis`) and structured Pydantic output schema (`SynthesizedVisit`), and `live-copilot/tests/test_reonic_copilot.py` tests the standalone tool + runtime loop cleanly.

#### R40.1 `[P0-BLOCKER]` Live-Copilot and Site-Visit-Copilot are completely disconnected; LiveCopilotBridge is unwired dead code and ignores handoff.py synthesis *(Disconnected Integration / Dead Glue)*
- **Location:** `live-copilot/reonic_copilot/handoff.py:49-59, live-copilot/reonic_copilot/server.py:298-314, site-visit-copilot/app/adapters/live_copilot_bridge.py:110-350`
- **Evidence:** Repo-wide search confirms `LiveCopilotBridge` (`site-visit-copilot/app/adapters/live_copilot_bridge.py:110-447`) has zero callers, zero imports in `app/main.py`, `app/api/routes.py`, `app/adapters/__init__.py`, and zero tests in `site-visit-copilot/tests/`. Meanwhile `live-copilot/reonic_copilot/server.py` (port 8092) is never mounted into `site-visit-copilot/app/main.py` and never HTTP-POSTs to `POST /api/visits/{visit_id}/sync`; its UI export button (`live-copilot/reonic_copilot/client/app.js:347-355`) only calls `navigator.clipboard?.writeText(JSON.stringify(bundle, null, 2))`. Even if a `/bundle?synthesize=true` response (`server.py:308-313`) were fed to `LiveCopilotBridge.translate_bundle()`, the bridge ignores `bundle["synthesis"]` (`SynthesizedVisit` from `handoff.py:49-59`) entirely and only reads raw top-level `photos`, `observations`, `flags`, and `transcript` (`live_copilot_bridge.py:152-350`).
- **Impact:** There is NO live end-to-end data flow between `live-copilot` and `site-visit-copilot` during a demo; the two backends are completely siloed processes, and Stage-2 Gemini synthesis (`handoff.py`) is dead weight to the main pipeline.
- **Recommendation:** Wire an actual HTTP handoff endpoint/client (e.g. `POST /api/sessions/{id}/handoff` posting `LiveCopilotBridge.translate_bundle()` envelopes to `POST /api/visits/{visit_id}/sync` plus uploading raw photo bytes to `POST /api/visits/{visit_id}/photos`), expose `LiveCopilotBridge` via `site-visit-copilot`, and add an end-to-end integration test.
- **GitHub Context / Partial Overlap:** An uncommitted local diff (not on origin/main d176b59) adds POST /visits/{visit_id}/live-bundle calling LiveCopilotBridge, but live-copilot server remains unmounted and handoff.py synthesis is still unused.

#### R40.2 `[P0-BLOCKER]` Total ID/schema mismatch between live-copilot and LiveCopilotBridge/D2Ingestor causes silent fact & photo drop *(Contract Mismatch / Silent Data Drop)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:71-238, site-visit-copilot/app/adapters/live_copilot_bridge.py:31-49,168,187,285, site-visit-copilot/app/pipeline/d2_ingest.py:59-134`
- **Evidence:** `live-copilot/reonic_copilot/schema_prompt.py:83-179` (`DEFAULT_REONIC_SCHEMA`) uses IDs `photo_meter_cabinet_open`, `photo_hak`, `photo_roof_overview`, `photo_heating_room`, `photo_inverter_wall` and fields `meter_cabinet_compliant`, `roof_material`, `hot_water_type`, `cable_routing_notes`. `LiveCopilotBridge` (`live_copilot_bridge.py:31-49`) looks up Reonic UUIDs (`_ITEM_ID_TO_CANONICAL`) and `slot.*` keys (`_SLOT_KEY_TO_PART_ID`, e.g. `slot.electrical_meter_cabinet_open` from `reonic_h360_offer_en.json:379-614`), silently falling back to the raw string (`live_copilot_bridge.py:168,285`). None of `live-copilot`'s default IDs exist in `_ITEM_ID_TO_CANONICAL`, `_SLOT_KEY_TO_PART_ID`, or `CANONICAL_KEY_ALIASES` (`site-visit-copilot/app/pipeline/d2_ingest.py:59-134`). Worse, `parse_reonic_schema()` (`schema_prompt.py:201-238`) ignores Reonic's `parts[]` (`ImagePart`/`RadioPart`/`CheckboxPart` in `reonic_schema.py:127-189`) and turns all 14 `Title`/`Description` and 7 `Signature` items into required `"text"` fields if fed real `checklist.example.en.json`. Also `storage_uri=raw_photo.get("path")` (`live_copilot_bridge.py:187`) passes a local disk path from `live-copilot` that `site-visit-copilot`'s `GET /api/visits/{id}/photos/{photo_id}` cannot serve.
- **Impact:** Every default `live-copilot` photo slot and field observation translates into unmapped orphan keys (`photo_slot.photo_meter_cabinet_open`, `meter_cabinet_compliant`) that never populate Reonic Checklist Y or strict export UUIDs; loading the real Reonic schema into `POST /api/schema` corrupts the prompt and coverage math.
- **Recommendation:** Map `live-copilot`'s default IDs to canonical `slot.*` / canonical keys (or add explicit aliases in `LiveCopilotBridge`), update `parse_reonic_schema()` to expand `ImageItem.parts` and skip display-only/signature items, and upload photo bytes rather than passing local filesystem paths in `storage_uri`.
- **GitHub Context / Partial Overlap:** An uncommitted local diff (not on origin/main) adds 4 photo slot aliases to live_copilot_bridge.py, but still omits photo_inverter_wall and all 4 default field IDs.

#### R40.3 `[P1-HIGH]` Unauthenticated arbitrary-extension file upload served via StaticFiles enables Stored XSS and unbounded OOM/disk DoS *(Security / Stored XSS & DoS)*
- **Location:** `live-copilot/reonic_copilot/server.py:247-288,332`
- **Evidence:** `upload_fallback_photo()` (`live-copilot/reonic_copilot/server.py:247-288`) executes `raw = await file.read()` with no byte limit (line 256), trusts any uploaded filename suffix via `ext = Path(file.filename or "photo.jpg").suffix.lower() or ".jpg"` with zero extension allowlist and zero magic-byte sniffing (line 263), writes raw bytes to `captures/session_{session_id}/{filename}` (line 267), and `create_app()` mounts the entire directory publicly at `/captures` via `StaticFiles` (line 332) with no `X-Content-Type-Options: nosniff` or CSP headers. It also never verifies that `session_id` exists in SQLite.
- **Impact:** Any unauthenticated caller can upload `payload.html` or `payload.svg` to `/api/sessions/1/upload-photo` and achieve instant same-origin Stored XSS at `/captures/session_1/unassigned_<id>.html`, or exhaust server RAM/disk with multi-GB uploads. Instant red flag on Aikido/SAST or security review (especially contrasting with `site-visit-copilot/app/security.py`).
- **Recommendation:** Enforce a strict byte size cap (e.g., 15 MB), allowlist image extensions (`.jpg/.jpeg/.png/.webp`), validate magic bytes (or re-encode via PIL), verify `session_id` exists before writing, and serve captures through a route with `Content-Type` allowlisting, `X-Content-Type-Options: nosniff`, and CSP headers.
- **GitHub Context / Partial Overlap:** Analogous upload/auth issues (#36, #38, #41, #51) apply only to site-visit-copilot/app/; live-copilot/ sits outside the repo and was not covered by the security review.

#### R40.4 `[P1-HIGH]` Zero authentication, unguarded Gemini API billing endpoints, global schema mutation, and client DOM XSS *(Security / Auth, CORS & DOM XSS)*
- **Location:** `live-copilot/reonic_copilot/server.py:116-341, live-copilot/reonic_copilot/client/app.js:105-161`
- **Evidence:** `live-copilot/reonic_copilot/server.py:116-341` binds `0.0.0.0:8092` (line 339) with zero authentication, zero rate limiting, zero `CORSMiddleware`, and zero security headers. Any caller can spawn paid Gemini Live WebRTC sessions (`POST /api/offer`, line 138), trigger paid Gemini synthesis (`GET /api/sessions/{id}/bundle?synthesize=true`, line 298), overwrite the global checklist for all users (`POST /api/schema`, line 132), and dump all sessions' transcripts/photos/PII (`GET /api/sessions`, `/state`, `/bundle`, `/captures/...`). Additionally, `live-copilot/reonic_copilot/client/app.js:105-161` interpolates server/LLM strings (`f.title`, `f.details`, `p.label`, `o.value`, `o.evidence`, `m.label`) directly into `.innerHTML` without HTML escaping.
- **Impact:** Exposing port 8092 over ngrok/tunnel for a mobile hackathon demo lets anyone drain the `GEMINI_API_KEY` quota, read other properties' data, poison the active schema, or trigger DOM XSS via prompt-injected Gemini tool arguments or uploaded filenames.
- **Recommendation:** Add bearer/session token auth (or at minimum a demo access token), explicit `CORSMiddleware` + security headers matching `site-visit-copilot/app/security.py`, per-IP rate limiting on `/api/offer` and `?synthesize=true`, and replace `.innerHTML` template strings in `app.js` with `textContent` / DOM element builders.
- **GitHub Context / Partial Overlap:** Analogous issues (#36, #37, #38, #51) cover site-visit-copilot/app/ and backoffice/, not live-copilot/ which sits outside the repo and was excluded from the d176b59 security review.

#### R40.5 `[P1-HIGH]` Stage-2 Gemini synthesis in handoff.py is blind to captured photos, hardcodes stale model ID, and mislabels visual evidence as transcript_quote *(Misleading Implementation / Blind Synthesis)*
- **Location:** `live-copilot/reonic_copilot/handoff.py:6-9,21,78-87,130-172`
- **Evidence:** `handoff.py:6-9` claims Stage-2 Gemini synthesis `"synthesizes the full transcript, captured photos, live observations, and flags..."`, yet `synthesize_visit_with_gemini()` (`handoff.py:145-169`) passes ONLY a text string containing `json.dumps(bundle, indent=2)` to `client.models.generate_content(model="gemini-2.5-flash", contents=prompt, ...)`. It never loads or attaches a single JPEG byte to `contents`, hardcodes stale `DEFAULT_SYNTHESIS_MODEL = "gemini-2.5-flash"` (`handoff.py:21`) instead of `site-visit-copilot/app/config.py`'s `MODEL_VISION`/`MODEL_FAST`, and calls `SynthesizedVisit.model_validate_json(resp.text)` (line 168) without guarding `resp.text is None` (silently degrading on failure). In `build_offline_synthesis()` (`handoff.py:78-87`), `transcript_quote` is copied directly from `obs.get("evidence", "")` (duplicating `reasoning`) even for purely visual observations, while `bundle["transcript"]` is ignored.
- **Impact:** Judges inspecting `handoff.py` will immediately see that Stage-2 synthesis is blind to all captured photos (it cannot verify blur, door-closed, or OCR claims from Stage 1), uses an unaligned model ID, and fabricates `transcript_quote` from visual evidence in fallback mode.
- **Recommendation:** Load captured photo bytes (with a sensible cap/resize) as `types.Part.from_bytes(..., mime_type="image/jpeg")` in `contents` so Stage 2 actually performs multimodal visual verification, read the model name from env/config, guard `if not resp.text`, and keep `transcript_quote` empty when evidence is visual-only.

#### R40.6 `[P1-HIGH]` Live Gemini tools perform zero ID/value validation, truncate slot hints to 6 items, pollute photo slots on flags, and lie on persistence failure *(Tool Execution Bug / Data Corruption)*
- **Location:** `live-copilot/reonic_copilot/tools.py:19-70,89-96,195-286`
- **Evidence:** In `live-copilot/reonic_copilot/tools.py`: (1) `handle_observation()` (lines 227-249) accepts any hallucinated `item_id`, unvalidated `value` (including empty string `""`), and `compute_missing_items()` (line 32) marks an item complete via `filled_fields = {o["item_id"] for o in observations}` regardless of empty/low-confidence/`"Unknown"` values; (2) `capture_schema` (lines 89-96) omits `enum` and truncates the hint to `photo_slot_ids[:6]` (dropping slots 7-18 on real Reonic checklists), and `handle_capture()` never validates `slot_id`; (3) `handle_flag()` (line 257) defaults `capture_photo` to `True` (`args.get("capture_photo", True)`) and logs an artifact with `slot_id=f"flag_{kind}"` (line 262), which pollutes `routed_photos` (`handoff.py:88-97`) and `detected_slot_part_ids` (`live_copilot_bridge.py:205-206`) with bogus slot IDs; (4) when `handle.store is None` or `handle.session_id is None`, `handle_observation`/`handle_flag` skip DB writes yet return `{"logged": True}` / `{"flagged": True}` (lines 234-249, 270-286).
- **Impact:** Gemini Live hallucinations silently pass as completed checklist items, missing-item prompts lie about completion, real 18-slot checklists cannot be routed reliably, and hazard flags inject invalid `flag_*` slot IDs into photo routing.
- **Recommendation:** Validate `item_id` and `slot_id` against `checklist` (returning corrective errors + valid IDs to Gemini on mismatch), reject empty/`Unknown` values in `compute_missing_items()`, pass full slot/field enums when small or list all IDs, keep hazard snapshots out of checklist `slot_id` routing, and return `logged: False` when persistence is unavailable.

#### R40.7 `[P1-HIGH]` Sharpness scale mismatch falsely flags all fallback uploads as blurry while LiveCopilotBridge fabricates 0.85 photo-quality compliance scores *(Sharpness & Quality Score Contract Bug)*
- **Location:** `live-copilot/reonic_copilot/server.py:276, live-copilot/core/config.py:47, site-visit-copilot/app/adapters/live_copilot_bridge.py:79-89,192-202, site-visit-copilot/app/pipeline/d2_ingest.py:862,966-1000`
- **Evidence:** `live-copilot/core/config.py:47` sets `blur_threshold = 65.0` (so Laplacian variance `65.0..112.4` is sharp) and `server.py:276` hardcodes `sharpness=100.0, is_blurry=False` for every fallback upload. `LiveCopilotBridge._normalize_sharpness()` (`live_copilot_bridge.py:89`) divides raw sharpness by `250.0`, turning `100.0` into `0.40` (and `65..112.4` into `0.26..0.4496`). Then `D2Ingestor.ingest_vision_observation()` (`site-visit-copilot/app/pipeline/d2_ingest.py:862`) flags any photo with `sharpness < 0.45` as `"blurry"`. Simultaneously, `live_copilot_bridge.py:194-199` fabricates `"no_reflections": 0.85, "good_brightness": 0.85, "no_fingers_shadows": 0.85` on every photo even though `live-copilot` never measures those criteria, causing `D2Ingestor._update_photo_quality_facts()` (`d2_ingest.py:966-1000`) to auto-pass Reonic's Block 2/3 photo-quality compliance checkboxes.
- **Impact:** Every fallback-uploaded photo and moderately sharp live photo is falsely flagged `"blurry"` by `D2Ingestor`, while unmeasured reflection/brightness/obstruction compliance checks are silently fabricated as passing (`0.85`).
- **Recommendation:** Align `_normalize_sharpness()` with `VideoGate`'s `blur_threshold` (e.g. map `blur_threshold` -> `0.45` or honor `is_blurry`), stop fabricating `0.85` scores for unmeasured quality dimensions (omit keys not actually evaluated), and align `server.py:276` fallback upload sharpness accordingly.

#### R40.8 `[P1-HIGH]` Multi-user session hijacking via discoverLatestSessionId(), leaked active_handles on crash, and global mutable checklist state *(Concurrency / Session Lifecycle & Hijacking Bug)*
- **Location:** `live-copilot/reonic_copilot/server.py:91-113,132-202, live-copilot/reonic_copilot/client/app.js:75-85,209`
- **Evidence:** In `live-copilot/reonic_copilot/server.py:158-199`, `POST /api/offer` creates a DB session before WebRTC completes and spawns `asyncio.create_task(run_vision_session(...))` without keeping a task reference or exception callback — if `run_vision_session` errors before `on_client_disconnected`, `on_end` never runs and `runtime.active_handles[session_id]` leaks permanently. Worse, `live-copilot/reonic_copilot/client/app.js:75-85,209` ignores `answer["session_id"]` returned by `POST /api/offer` (`server.py:201`) and instead calls `GET /api/sessions` and picks `list[0].id`. Finally, `POST /api/schema` (`server.py:132-136`) mutates global `runtime.checklist` in place, which retroactively changes coverage calculations (`server.py:95,303`) for all active and historical sessions.
- **Impact:** Two concurrent users (e.g. judge + presenter) silently hijack each other's active session for snaps, uploads, polling, and export; crashed WebRTC sessions leak memory/handles; swapping a schema mid-demo corrupts coverage for earlier visits.
- **Recommendation:** Bind `session_id` from the `/api/offer` response (or create sessions explicitly before WebRTC), attach a `try/finally` cleanup inside `run_vision_session` / task done-callback so `active_handles.pop` and `end_session` always run, and snapshot the checklist schema per session.

#### R40.9 `[P2-MEDIUM]` Broken mountability docstring, blocking sync I/O on WebRTC event loop, chunked-encoding body drop, and missing Pydantic/404 guards *(API Contract / Event-Loop Blocking & Broken Docstring)*
- **Location:** `live-copilot/reonic_copilot/server.py:6-8,116,146-151,207-245,247-314, live-copilot/reonic_copilot/tools.py:201,261`
- **Evidence:** (1) `live-copilot/reonic_copilot/server.py:6-8` documents `app.include_router(create_reonic_copilot_router(data_dir="data", api_key=GEMINI_API_KEY))`, but line 116 defines `def create_reonic_copilot_router(runtime: CopilotRuntime) -> APIRouter:` — immediate `TypeError` for anyone following the docstring, and mounting the router alone omits `/captures` StaticFiles so every photo `url` 404s. (2) `async def snap_photo` (`server.py:229-245`), `async def upload_fallback_photo` (`server.py:247-288`), and async tool handlers (`tools.py:201,235,261,271`) execute synchronous PIL JPEG encoding, disk I/O, and SQLite lock writes directly on the asyncio event loop. (3) `server.py:224,234` checks `request.headers.get("content-length") not in (None, "0")`, silently dropping JSON payloads sent with `Transfer-Encoding: chunked` (common behind reverse proxies/tunnels). (4) `server.py:146-151,207-217` indexes `body["sdp"]`/`body["pc_id"]` without Pydantic validation (500 `KeyError` on bad input), and `GET /api/sessions/{id}/state` & `/bundle` return 200 with synthetic empty data for nonexistent session IDs.
- **Impact:** Broken mountability claim, audio/video stutters during JPEG saves on the live WebRTC loop, silently dropped `slot_id`/`property_id` over chunked proxies, and raw 500 tracebacks on malformed requests.
- **Recommendation:** Fix the docstring (or support constructing `CopilotRuntime` inside `create_reonic_copilot_router` and serve `/captures` from the router), offload PIL/disk/SQLite I/O with `asyncio.to_thread`, read raw body bytes instead of checking `Content-Length`, use Pydantic request models, and return 404 for unknown `session_id`.

#### R40.10 `[P2-MEDIUM]` LiveCopilotBridge overwrites duplicate Block 2/3 image slot part_ids and misclassifies all live-copilot speakers (including homeowners) as consultant *(Translation Bug / Data Loss & Misattribution)*
- **Location:** `site-visit-copilot/app/adapters/live_copilot_bridge.py:41-45,366-367, live-copilot/reonic_copilot/server.py:51-59`
- **Evidence:** In `site-visit-copilot/app/adapters/live_copilot_bridge.py`: (1) `_load_reonic_lookups()` (lines 41-45) builds `slot_to_part = {slot["slot_key"]: slot["part_id"] ...}` over `reonic_h360_offer_en.json:379-614`, where `slot.grid_meter_180` (lines 537 & 589) and `slot.grid_power_of_attorney` (lines 576 & 602) appear twice for Block 2 (PV Grid) and Block 3 (HP Grid) with distinct `part_id`s — silently overwriting Block 2's `part_id` with Block 3's; (2) lines 366-367 unconditionally map `raw_role == "user"` to `speaker_role = "consultant"`, even though `live-copilot/core/processors.py:364` logs ALL human speech (consultant AND homeowner, including in `mode="homeowner"`) as `role="user"`, disabling `D2Ingestor.infer_speaker_roles()` (`d2_ingest.py:511-512`) and misattributing homeowner quotes as authoritative consultant measurements; (3) `live-copilot/reonic_copilot/server.py:51-59` `_load_env_file()` does not strip quotes (`"..."`) around `.env` values, breaking `GEMINI_API_KEY` if quoted.
- **Impact:** Block 2 PV grid meter/POA photos can never be mapped via `slot_key`; homeowner statements in live mode are misclassified as consultant authority (corrupting adjudication/conflict resolution); quoted `.env` keys fail Gemini auth silently.
- **Recommendation:** Map `slot_key` to `list[str]` of all matching `part_id`s (fanning out duplicate Block 2/3 image slots), map `live-copilot` `role="user"` to `speaker_role="unknown"` (or `"homeowner"` when session mode is homeowner) so `infer_speaker_roles()` runs, and strip surrounding quotes in `_load_env_file()`.

---

### R41 — Roast 41: Live-Copilot Mobile Web Client (`4.5/10`)

**Summary Roast:** The Vision Duo mobile client has the aesthetic polish of an Apple Keynote demo, but underneath the slick CSS lies an architectural minefield that will detonate the moment a hackathon judge tests it on a real phone. It is completely blind to browser security standards: running over local HTTP (how 99% of local mobile testing happens) instantly kills getUserMedia with no helpful diagnostic. The drawer is a textbook XSS playground, dumping unescaped LLM outputs and raw uploaded filenames straight into innerHTML every 2 seconds on a dumb polling loop that destroys DOM nodes, flickers images, and wrecks scroll position. Audio playback failures from mobile autoplay restrictions are silently swallowed into the void, teardown leaks camera and mic hardware tracks forever, and the clipboard export fails on iOS because awaiting Gemini's synthesis destroys the transient user activation window. It's a gorgeous mock-up held together by esm.run CDN links and wishful thinking.

**Verified Strengths:**
- Clean, minimalist dark-mode mobile UI designed specifically for single-handed field walkthroughs with visible status badges and hazard counters.
- Smart integration of Screen WakeLock API (with visibilitychange re-acquisition) to prevent mobile screens from dimming during live site inspections.
- Dual-path redundancy: thoughtful inclusion of a file-input fallback button (UP) with capture='environment' allowing technicians to upload photos when WebRTC is blocked.
- Support for multi-camera enumeration and rear-facing camera auto-preference (/back|rear|environment/i) critical for electrical panel and heat pump inspections.

#### R41.1 `[P0-BLOCKER]` Stored and DOM XSS via unescaped LLM and user string interpolation in innerHTML *(Security / XSS)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:105-162`
- **Evidence:** $("flagsList").innerHTML = flags.map(f => `<div class="card ${f.severity}"><strong>[${f.severity.toUpperCase()}] ${f.title}</strong><div class="muted">${f.kind} — ${f.details}</div></div>`).join(""); $("photosGrid").innerHTML = photos.map(p => `<img src="${p.url}" alt="${p.label}"><div class="photo-meta"><div><strong>${p.slot_id}</strong></div><div class="muted">${p.label}</div>...</div>`).join(""); $("obsList").innerHTML = obs.map(o => `<div class="card"><strong>${o.item_id}:</strong> ${o.value}<div class="muted">${o.evidence} (${o.confidence})</div></div>`).join("");
- **Impact:** Stored & DOM Cross-Site Scripting. An attacker or hostile homeowner can upload a photo with an XSS vector in the filename (which is sent via uploadInput as label) or trigger prompt injection via spoken audio / visual text that the LLM regurgitates into tool calls (log_flag / log_observation), executing arbitrary JS in the field consultant's authenticated browser session.
- **Recommendation:** Stop using innerHTML for dynamic data. Construct elements via DOM APIs (document.createElement) using textContent for text nodes, or use a proper HTML sanitizer (e.g. DOMPurify) before inserting into the DOM.
- **GitHub Context / Partial Overlap:** #51 explicitly checked only backoffice/ for XSS and never audited live-copilot/reonic_copilot/client/app.js.

#### R41.2 `[P0-BLOCKER]` Mobile Camera/Mic Failure: Missing Secure Context (HTTPS) Enforcement for getUserMedia *(Browser Compatibility / Permissions)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:50, 188-243 & live-copilot/reonic_copilot/server.py:339-341`
- **Evidence:** async function connect() { ... client = new PipecatClient({ transport: new SmallWebRTCTransport(), enableMic: true, enableCam: true, ... }); await client.connect({ connection_url: "/api/offer", ... }); } server.py: uvicorn.run(create_app(), host=host, port=port)
- **Impact:** Modern mobile browsers (iOS Safari, Android Chrome) strictly enforce Secure Contexts (window.isSecureContext === true). When field engineers or judges load the app over local Wi-Fi / LAN IP (http://192.168.x.x:8092), navigator.mediaDevices is undefined or getUserMedia rejects with SecurityError. The app crashes into a generic "WebRTC blocked or offline" toast with zero explanation that HTTPS is required.
- **Recommendation:** Add a preflight check for window.isSecureContext and navigator.mediaDevices.getUserMedia before attempting connection, displaying an informative HTTPS requirement banner. Provide mkcert / self-signed HTTPS or reverse proxy (e.g., Caddy/ngrok) instructions in README and server runner.

#### R41.3 `[P1-HIGH]` MediaStreamTrack hardware and memory leak on teardown *(Resource Leaks / Lifecycle)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:246-261`
- **Evidence:** function teardown() { connected = false; stopPolling(); if (activeSessionId) pollState(); try { wakeLock?.release(); } catch {} wakeLock = null; $("preview").srcObject = null; $("botAudio").srcObject = null; ... }
- **Impact:** Setting HTMLMediaElement.srcObject = null does NOT stop the underlying MediaStreamTrack hardware capture. The camera light stays on and the microphone remains active in the background. Subsequent reconnects re-request new tracks without releasing the old ones, rapidly causing memory leaks, battery drain, and mobile browser crashes.
- **Recommendation:** Explicitly enumerate and terminate active tracks on teardown: $("preview").srcObject?.getTracks().forEach(t => t.stop()); $("botAudio").srcObject?.getTracks().forEach(t => t.stop()); client?.disconnect(); client = null;

#### R41.4 `[P1-HIGH]` Broken Clipboard Export: User gesture token expiration and silent failure on HTTP *(API Contract / Web APIs)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:347-361`
- **Evidence:** $("exportBtn").onclick = async () => { ... const res = await fetch(`/api/sessions/${activeSessionId}/bundle?synthesize=true`); const bundle = await res.json(); await navigator.clipboard?.writeText(JSON.stringify(bundle, null, 2)); showToast("Reonic Visit Bundle copied to clipboard!", "ok"); };
- **Impact:** 1) In mobile browsers (especially Safari iOS), navigator.clipboard.writeText requires transient user activation; awaiting a multi-second Gemini synthesis fetch consumes the activation window, causing writeText to reject with NotAllowedError. 2) In non-HTTPS contexts, navigator.clipboard is undefined, so optional chaining evaluates to undefined and the UI falsely toasts 'copied to clipboard' when nothing was copied.
- **Recommendation:** Check if navigator.clipboard?.writeText exists; provide a modal or downloadable JSON file fallback (Blob + download anchor) instead of exclusively relying on asynchronous clipboard access after an API roundtrip.

#### R41.5 `[P1-HIGH]` Multi-client session collision and state hijacking via discoverLatestSessionId *(Concurrency / State Synchronization)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:75-85 & live-copilot/core/memory.py:302-317`
- **Evidence:** async function discoverLatestSessionId() { try { const res = await fetch("/api/sessions"); const list = await res.json(); if (Array.isArray(list) && list.length > 0) { activeSessionId = list[0].id; ... } } catch {} }
- **Impact:** Because list[0] is simply the most recently inserted row (ORDER BY id DESC), multi-client usage or simultaneous judge evaluations cause race conditions where client A latches onto client B's live session, polling B's checklist, attributing manual snaps to B's visit, and exporting B's report.
- **Recommendation:** Pass a client-generated UUID or session ID in client.connect() requestData, or retrieve session_id directly from the SDP offer/answer handshake rather than sniffing global database records via GET /api/sessions.

#### R41.6 `[P1-HIGH]` Zero reconnect or retry logic on WebRTC transport drop *(Reliability / Network Resilience)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:193-216`
- **Evidence:** onTransportStateChanged: async (state) => { if (state === "ready") { ... } else if (state === "disconnected" || state === "error") { teardown(); } else { setStatus(state); } }
- **Impact:** Mobile network connections on job sites (basements, electrical rooms, roofs) frequently experience temporary packet loss or ICE re-negotiations. Instantly tearing down the entire session with zero exponential backoff, reconnect attempt, or ICE restart abruptly kills the consultant's live visit with no recovery path.
- **Recommendation:** Implement an active reconnecting state with automatic ICE restart and retry backoff before calling teardown(). Preserve activeSessionId and checklist progress so a momentary network drop does not reset the entire session.

#### R41.7 `[P2-MEDIUM]` Silent bot audio failure due to unhandled mobile autoplay policy rejection *(UX / Media Playback)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:68-72`
- **Evidence:** function attachTrack(track, participant) { ... } else if (track.kind === "audio" && !isLocal) { const audio = $("botAudio"); audio.srcObject = new MediaStream([track]); audio.play?.().catch(() => {}); }
- **Impact:** Mobile WebKit/Blink aggressively block unmuted autoplay if not triggered by direct user interaction. Catching and swallowing audio.play() failure without UI intervention results in complete silence from the AI copilot, misleading the user into thinking the voice agent is non-responsive.
- **Recommendation:** Detect autoplay rejection, surface an unmute banner/button in the UI ('Tap to enable AI audio'), and unlock the HTMLAudioElement/AudioContext upon user tap.

#### R41.8 `[P2-MEDIUM]` Unconditional 2-second DOM wiping and image thrashing in state polling *(Performance / DOM Thrashing)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:164-181`
- **Evidence:** function startPolling() { stopPolling(); pollState(); pollTimer = setInterval(pollState, 2000); } async function pollState() { if (!activeSessionId) return; try { const res = await fetch(`/api/sessions/${activeSessionId}/state`); if (res.ok) renderState(await res.json()); } catch {} }
- **Impact:** Every 2 seconds, renderState completely overwrites four sections of the DOM with innerHTML, even if data hasn't changed. This destroys user scroll position inside the drawer, resets image loading states, causes visible photo card flickering, and burns battery/CPU on mobile devices.
- **Recommendation:** Compare incoming state hash/timestamp against previous state before re-rendering, or surgically update checklist nodes and append new photos rather than destroying and recreating the entire DOM tree every 2 seconds.

#### R41.9 `[P2-MEDIUM]` Fragile unbundled runtime CDN dependencies and fake PWA installability *(Architecture / Supply Chain)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:1-2 & live-copilot/reonic_copilot/client/index.html:14`
- **Evidence:** import { PipecatClient } from "https://esm.run/@pipecat-ai/client-js"; import { SmallWebRTCTransport } from "https://esm.run/@pipecat-ai/small-webrtc-transport"; index.html: <link rel="manifest" href="manifest.json">
- **Impact:** 1) Core WebRTC libraries are fetched directly from external esm.run CDN at runtime, failing completely if the inspection site has restricted outbound web access or if CDN experiences downtime. 2) No Service Worker is registered despite shipping manifest.json, failing PWA installability criteria and leaving zero offline caching for assets.
- **Recommendation:** Vendor or bundle client dependencies locally into the FastAPI static files directory, and register a basic service worker for offline shell caching.

#### R41.10 `[P2-MEDIUM]` Hardcoded property scope and dead in-flight mode selector *(Field Usability / State Management)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:186, 235, 317 & live-copilot/reonic_copilot/client/index.html:29-32`
- **Evidence:** connect(): requestData: { mode, property_id: "site-visit-001" }; uploadInput: body: JSON.stringify({ property_id: "site-visit-001" }); index.html: <select id="modeSelect" class="pill-select">
- **Impact:** 1) property_id is hardcoded to 'site-visit-001', permanently polluting cross-session SQLite memory across different real-world sites. 2) modeSelect dropdown remains enabled during live calls, but has no change event handler to update the agent's instructions, misleading users into thinking they changed modes when the AI prompt remains unchanged.
- **Recommendation:** Allow dynamic property selection or URL parameter passing (?property_id=...), and either disable modeSelect once connected or send a session instruction update RPC when changed.

---

### R42 — Roast 42: Live-Copilot Tests & README (`5.5/10`)

**Summary Roast:** live-copilot presents an ambitious dual-model vision (Gemini Live 2.0 WebRTC voice agent + Gemini 2.5 Flash synthesis), but in practice it lives on an isolated island. The test suite deadlocks indefinitely on Windows event loops, silently skips the only HTTP integration test due to Starlette/FastAPI incompatibilities, and tests only trivial string-concatenation fallbacks while completely bypassing actual Gemini inference. Worse, the promised two-line mounting into the main application is fictional: the main app never includes the router, the 447-line live_copilot_bridge is completely orphaned, and mounting only the router per README drops all static captures and UI assets with 404s.

**Verified Strengths:**
- Well-designed pure-NumPy blur detection algorithm in VideoGate using separable 1D convolution kernel [-1, 2, -1] avoiding heavy OpenCV/SciPy dependencies.
- Clean separation between Stage-1 real-time voice-first exploration (Gemini Live) and Stage-2 structured post-visit synthesis (Gemini 2.5 Flash with Pydantic schemas).
- Thoughtful frame gating state machine in VideoGate combining sharpness thresholding, motion/difference gating, and camera-off detection to minimize token burn and bandwidth.

#### R42.1 `[P0-BLOCKER]` Pytest Deadlocks Indefinitely on Windows Event Loop Creation in live-copilot/tests *(Testing / Runtime Hang)*
- **Location:** `live-copilot/tests/test_reonic_copilot.py:90, live-copilot/tests/test_video_gate.py`
- **Evidence:** pytest live-copilot/tests/ deadlocks indefinitely on Windows Python 3.13. Thread trace via faulthandler:
socket.py:295 in accept
asyncio\\proactor_events.py:784 in _make_self_pipe
asyncio\\proactor_events.py:118 in __init__
asyncio\\windows_events.py:321 in __init__
asyncio\\events.py:734 in new_event_loop
test_reonic_copilot.py:90: loop = asyncio.new_event_loop()
- **Impact:** Tests cannot run to completion in default Windows developer environments or CI pipelines without hanging forever.
- **Recommendation:** Avoid manual event loop instantiation inside sync test fixtures or configure WindowsSelectorEventLoopPolicy / proper pytest-asyncio loop fixtures to prevent socketpair self-pipe deadlocks.

#### R42.2 `[P1-HIGH]` FastAPI Endpoint Integration Test Silently Skips on Project Default Dependencies *(Testing / API Compatibility)*
- **Location:** `live-copilot/tests/test_reonic_copilot.py:304-311`
- **Evidence:** test_fastapi_endpoints_schema_upload_and_bundle in test_reonic_copilot.py:304-311:
if fastapi_version < (0, 135, 0) and starlette_version >= (1, 0, 0):
    pytest.skip(f"fastapi {fastapi.__version__} with starlette {starlette.__version__} has known on_startup incompatibility")
The active environment has fastapi 0.115.0 and starlette 1.10.0 (pinned by site-visit-copilot/pyproject.toml).
- **Impact:** The sole API endpoint test covering /schema, /handoff, and /bundle silently skips in the project's standard environment, leaving HTTP routes completely unverified.
- **Recommendation:** Replace deprecated @app.on_event("startup") in server.py with modern asynccontextmanager lifespan handlers compatible with all Starlette/FastAPI versions, and pin fastapi>=0.135.0 if necessary.

#### R42.3 `[P1-HIGH]` Architectural Disconnect: Live Copilot Router Unmounted and Bridge Adapter Orphaned *(Architecture / Integration Gap)*
- **Location:** `live-copilot/README.md:144-154, site-visit-copilot/app/main.py:1-60, site-visit-copilot/app/adapters/live_copilot_bridge.py:1-447`
- **Evidence:** live-copilot/README.md lines 144-154 claim: 'Mount into the team's main FastAPI app in two lines: from reonic_copilot.server import create_reonic_copilot_router ... app.include_router(router, prefix="/api/live-copilot")'.
However, site-visit-copilot/app/main.py never imports or mounts create_reonic_copilot_router. Additionally, site-visit-copilot/app/adapters/live_copilot_bridge.py (447 LOC) is never imported or used anywhere in site-visit-copilot.
- **Impact:** The live copilot is an isolated rogue service running on port 8092 with zero runtime integration into the main site-visit-copilot application (port 8011). Judges evaluating the primary submission cannot trigger or ingest live copilot sessions.
- **Recommendation:** Actually mount create_reonic_copilot_router or wire live_copilot_bridge into site-visit-copilot/app/main.py and add an end-to-end test verifying bundle ingestion.
- **GitHub Context / Partial Overlap:** An uncommitted local diff (not on origin/main d176b59) wires LiveCopilotBridge via POST /visits/{visit_id}/live-bundle, while create_reonic_copilot_router remains unmounted in app/main.py.

#### R42.4 `[P1-HIGH]` README Mounting Guide Leaves Static Asset and Frontend Mounts Missing *(Documentation / Runtime Failure)*
- **Location:** `live-copilot/README.md:144-154, live-copilot/reonic_copilot/server.py:332-334`
- **Evidence:** live-copilot/README.md lines 144-154 instruct users to mount create_reonic_copilot_router(runtime).
However, server.py lines 332-334 mount static directories in create_app(), not inside the router:
app.mount("/captures", StaticFiles(directory=runtime.capture_dir), name="captures")
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
- **Impact:** Following the README integration instructions results in 404 Not Found for all captured image URLs (/captures/session_<id>/...) and completely omits the web client UI.
- **Recommendation:** Provide an include_live_copilot(app: FastAPI, ...) helper that mounts both the APIRouter and the required StaticFiles mounts, or update README documentation to include static mounts.

#### R42.5 `[P1-HIGH]` Default Server Startup Crashes on SQLite Database Permission Failure *(Runtime / Storage Crash)*
- **Location:** `live-copilot/reonic_copilot/server.py:100-101, 280-283`
- **Evidence:** server.py line 281: CopilotRuntime(data_dir=data_dir) defaults to ROOT / "data". CopilotRuntime.__init__ creates SessionStore(db_path=self.data_dir / "reonic_copilot.db").
When launched with an existing pre-created database file under restricted OS permissions, sqlite3.connect raises sqlite3.OperationalError: unable to open database file.
- **Impact:** Out-of-the-box startup with default arguments crashes immediately on SQLite initialization before any requests can be served.
- **Recommendation:** Do not commit binary SQLite databases into source control; ensure directory and file write permissions are validated with clear exception messages and fallback to a configurable path.

#### R42.6 `[P2-MEDIUM]` Unpinned and Unlocked Dependencies in requirements.txt *(Dependency Management)*
- **Location:** `live-copilot/requirements.txt:1-11`
- **Evidence:** live-copilot/requirements.txt lists:
fastapi>=0.115.0
pipecat-ai[webrtc,google]
uvicorn[standard]
python-multipart
loguru
google-genai
pillow
numpy
pydantic
pytest
httpx
10 out of 11 packages have no upper or exact version pins. None are declared in pyproject.toml or uv.lock.
- **Impact:** pipecat-ai (currently 1.5.0) and google-genai are rapidly evolving libraries with breaking API changes across minor versions. Unpinned installs guarantee future build and runtime failures on fresh environments.
- **Recommendation:** Pin exact or compatible minor versions for all dependencies in requirements.txt or consolidate live-copilot dependencies into pyproject.toml.

#### R42.7 `[P2-MEDIUM]` Tests Only Exercise Offline Fallbacks, Completely Bypassing Gemini Multimodal & Live Logic *(Test Quality / Mock Blindspot)*
- **Location:** `live-copilot/tests/test_memory.py:18-20, live-copilot/tests/test_reonic_copilot.py:165-298`
- **Evidence:** In live-copilot/tests/test_memory.py:18-20:
store = SessionStore(db_path=db_path, summary_api_key=None)
Only tests the 14-line string-concatenation _fallback_summary.
In live-copilot/tests/test_reonic_copilot.py:270-298:
Only build_offline_synthesis fallback is tested; synthesize_visit_with_gemini (Stage-2 structured output) is never invoked or mocked.
Tools are only tested by manually instantiating FakeToolParams and calling synchronous methods; WebRTC signaling, audio streaming, and Gemini Live tool call frames are completely unexercised.
- **Impact:** Tests pass while the entire real-time Gemini Live multimodal interaction pipeline and structured Gemini 2.5 Flash synthesis remain completely untested.
- **Recommendation:** Add mocked Gemini client integration tests that validate synthesize_visit_with_gemini and pipeline frame processing under realistic payloads.

#### R42.8 `[P3-NIT]` server.py Module Docstring Contradicts create_reonic_copilot_router Signature *(Code Quality / API Signature Mismatch)*
- **Location:** `live-copilot/reonic_copilot/server.py:7-8, 116`
- **Evidence:** live-copilot/reonic_copilot/server.py lines 7-8 docstring:
router = create_reonic_copilot_router(data_dir="data", api_key=GEMINI_API_KEY)
However, line 116 definition is:
def create_reonic_copilot_router(runtime: CopilotRuntime) -> APIRouter:
- **Impact:** Developers or judges attempting to use the router as documented in the module's docstring encounter an immediate TypeError: unexpected keyword argument 'data_dir'.
- **Recommendation:** Update the module docstring in server.py to reflect the true signature taking a CopilotRuntime instance.

---

## Wave 6: Tests, Real Reonic Transcripts, Seams, Domain & Judges (R43–R50)

### R43 — Roast 43: E2E & Reonic Ground Truth Tests (`5/10`)

**Summary Roast:** While the test suite demonstrates commendable discipline around deterministic data structures, strict export schemas, and revision concurrency, calling this an 'End-to-End' test suite is generous. The test suite operates entirely in-memory via ASGITransport, sets MOCK_GEMINI=1 to completely deactivate the AI photo vision pipeline, bypasses photo analysis by manually injecting hardcoded facts, uploads 16x16 dummy rectangles, leaves the hackathon image archive zipped on disk, checks 0 assertions on the core ConditionalAction DAG / FieldStatus.HIDDEN logic, and omits tests for the live SSE streaming endpoint (/visits/{id}/events) altogether. Ground truth tests check as few as two fields per transcript and contain tautological assertions like 0 <= ECE <= 1. It is a solid contract and state-machine integration suite, but an incomplete E2E test.

**Verified Strengths:**
- Comprehensive deterministic pipeline state assertions covering revision incrementation, optimistic concurrency conflicts (HTTP 409), and human pin locks preventing AI overwrites.
- Rigorous zero-leakage enforcement on ReonicStrictExport ensuring no synthetic d3:* keys or auto-signed SignatureItems ever escape into downstream CRM exports.
- Clean Empirical-Bayes Dirichlet-multinomial flywheel verification in test_6, asserting exact posterior updates (0.750 -> 0.7727) upon flag confirmation.
- Strong duplicate item pairing assertions in test_4 verifying exact value matching across 8 Block 2 and Block 3 duplicate UUIDs.

#### R43.1 `[P1-HIGH]` SSE Event Stream Endpoint (/visits/{id}/events) Completely Untested *(Coverage & Feature Completeness)*
- **Location:** `site-visit-copilot/tests/test_pipeline_e2e.py:74-99, 550-610 in routes.py`
- **Evidence:** File: site-visit-copilot/tests/test_pipeline_e2e.py (lines 1-1003) and tests/test_reonic_ground_truth.py (lines 1-402).
The SSE route `@router.get("/visits/{visit_id}/events")` (app/api/routes.py:550-610) streams `y_delta`, `flag_delta`, heartbeats, and supports `Last-Event-ID`.
Neither test file contains a single call to `/events` or tests SSE streaming. Furthermore, `SyncASGIClient` (test_pipeline_e2e.py:74-99) only implements non-streaming HTTP requests via `client.request()` that cannot consume an infinite event-stream.
- **Impact:** The core real-time collaboration feature of the copilot (live SSE streaming between field mobile PWA and backoffice) is completely unverified in CI and E2E tests, risking silent socket disconnections, buffer deadlocks, or malformed SSE frames during a live demo.
- **Recommendation:** Add an async SSE test using `httpx.AsyncClient` with `client.stream("GET", f"/api/visits/{visit_id}/events?max_events=3")` to verify initial state push, heartbeat emission (`hb-1`), and live `y_delta` reception when an item is patched.
- **GitHub Context / Partial Overlap:** #51 tracks SSE subscriber limit and 0.5s heartbeat, not missing E2E test coverage for /events.

#### R43.2 `[P1-HIGH]` AI Photo Vision Pipeline Completely Bypassed via MOCK_GEMINI and Synthetic Ingestion *(Mocking & Testing Fidelity)*
- **Location:** `site-visit-copilot/tests/test_pipeline_e2e.py:158-179, 276-277, 438-452`
- **Evidence:** File: site-visit-copilot/tests/test_pipeline_e2e.py:276-277:
`monkeypatch.setenv("MOCK_GEMINI", "1")`
In app/pipeline/orchestrator.py:265-274, `self._ai_enabled()` returns `False` when `MOCK_GEMINI=1`, causing `_ai_photo_analysis` to immediately return `[], None`.
In test_4 (lines 438-452), photos are uploaded with `params={"defer_recompute": "true"}`, and line 162-178 manually injects hardcoded `"extracted_facts": {"hot_water.tank_present": True, "grid.meter_number": "1ESY1161204937", ...}` directly into the sync payload.
- **Impact:** The test claims to be an E2E pipeline test, but the multimodal AI vision model never touches the uploaded image. The test merely checks that pre-cooked JSON payloads update the state, disguising an ingest test as an end-to-end vision pipeline test.
- **Recommendation:** Provide a deterministic mock vision provider or pre-recorded Gemini response cassette in `ai_call` that actually processes image byte hashes and exercises `_ai_photo_analysis`, rather than bypassing `_ai_photo_analysis` entirely and manually supplying pre-cooked facts.

#### R43.3 `[P1-HIGH]` Zero Assertions on ConditionalAction DAG and FieldStatus.HIDDEN Visibility *(Domain Logic & Visibility DAG)*
- **Location:** `site-visit-copilot/tests/test_pipeline_e2e.py:469-570; test_reonic_ground_truth.py:40-72`
- **Evidence:** File: site-visit-copilot/app/pipeline/checklist_compiler.py:86-130 and app/pipeline/projector.py:130-165 implement the O(N) backward-scoped `ConditionalAction` DAG evaluator which sets `status = FieldStatus.HIDDEN`.
However, across both `test_pipeline_e2e.py` and `test_reonic_ground_truth.py`, the token `HIDDEN` appears exactly zero times. Not a single test asserts that unfulfilled conditions hide segments/items or that setting a prerequisite dynamically unhides them.
- **Impact:** A regression in conditional form logic (e.g., questions appearing when they should be hidden, or hidden items being illegally exported to Reonic API) will pass all E2E and ground truth tests undetected.
- **Recommendation:** Add explicit assertions in `test_pipeline_e2e.py` verifying that conditional items (e.g. sub-options for heat pump buffer tanks or secondary meters) start with `FieldStatus.HIDDEN` and transition to `MISSING`/`FILLED` once their parent trigger condition is met.

#### R43.4 `[P1-HIGH]` 14 of 18 ImagePart Slots Untested and Hackathon Photo Archive Skipped *(Test Coverage & Ground Truth Fidelity)*
- **Location:** `site-visit-copilot/tests/test_pipeline_e2e.py:827; tests/test_reonic_ground_truth.py:391-396`
- **Evidence:** In `test_8_sync_pack_d3_preview_list_visits_and_eval` (test_pipeline_e2e.py:827):
`assert len(pack.photo_slots) == 18` is the only check for photo slots.
Across `test_pipeline_e2e.py`, only 4 photo slots (meter 1.8.0, POA, roof, HAK) are ever referenced.
In `test_reonic_ground_truth.py:381-402` (`test_reonic_drop_smoke_helper`), `run_reonic_drop_smoke` is called with `images_dir=None`, while the actual hackathon images (`data_reonic_big_hack/Hackathon Images (1).zip`) sit unextracted on disk.
- **Impact:** 14 out of the 18 required Reonic ImagePart slots (inverter, cable path, grounding, potential equalization, etc.) are never tested end-to-end, and the actual hackathon image dataset is completely ignored during ground truth evaluation.
- **Recommendation:** Unpack the hackathon image dataset and add an E2E test that maps real images to all 18 photo slots, verifying slot routing, EXIF stripping, and attachment array persistence across both Block 2 and Block 3.

#### R43.5 `[P2-MEDIUM]` Tautological Boundedness Assertions on Calibration ECE and Precision *(Test Quality & Verification Gaps)*
- **Location:** `site-visit-copilot/tests/test_reonic_ground_truth.py:130-131`
- **Evidence:** File: site-visit-copilot/tests/test_reonic_ground_truth.py:125-138:
`assert 0.0 <= gold["ece_10bin"] <= 1.0`
`assert 0.0 <= gold["precision_at_autofill"] <= 1.0`
These assertions are mathematical tautologies; probabilities, ECE, and precision are bounded in [0.0, 1.0] by definition.
- **Impact:** If model calibration degrades completely (e.g., ECE spikes to 0.85 or precision drops to 0.05), these assertions will still pass green. The test fails to guard against catastrophic calibration drift.
- **Recommendation:** Enforce tight upper and lower bounds based on benchmark standards, e.g., `assert gold["ece_10bin"] < 0.15` and `assert gold["precision_at_autofill"] >= 0.85`.

#### R43.6 `[P2-MEDIUM]` No Real Socket/Network Multipart Testing (In-Memory ASGITransport Only) *(Testing Architecture & Network Simulation)*
- **Location:** `site-visit-copilot/tests/test_pipeline_e2e.py:74-89, 101-115`
- **Evidence:** File: site-visit-copilot/tests/test_pipeline_e2e.py:74-89:
`SyncASGIClient` dispatches directly via `httpx.ASGITransport(app=self.app)` without an actual ASGI server or network socket.
In `_make_valid_jpeg_bytes()` (lines 101-106), images are synthetic 16x16 pixel solid blocks, and in `_make_valid_pdf_bytes()` (lines 109-115), PDFs are 4-line dummy strings.
- **Impact:** Tests do not test real network multipart streaming, chunked transfer encoding, socket timeouts, proxy buffer sizes, or uvicorn header parsing under high-payload conditions typical of 5-10 MB smartphone photos.
- **Recommendation:** Complement the in-memory ASGI tests with at least one live server test using `uvicorn` on a loopback socket (`http://127.0.0.1:{port}`) uploading realistic multi-megabyte JPEG files with full EXIF metadata.

#### R43.7 `[P2-MEDIUM]` Duplicate Item Re-projection Unverified in Backoffice Shorthand PATCH Test *(Assertion Depth & Contract Verification)*
- **Location:** `site-visit-copilot/tests/test_pipeline_e2e.py:901-908`
- **Evidence:** File: site-visit-copilot/tests/test_pipeline_e2e.py:901-908 (`test_9`):
`r_compat = client.patch(f"/api/visits/{visit_id}/items/{B2_METER_NUM_ITEM_ID}", json={"value": "1ESY9988776655", "resolved_by": "user"})`
`assert patched["text_value"] == "1ESY9988776655"`
`assert patched["locked_by_user"] is True`
The test asserts only on the patched item itself and never checks whether the duplicate item `B3_METER_NUM_ITEM_ID` (`8d990f28-3dc4-43fc-9476-e34b06c5bb4f`) received the mirrored update and revision bump.
- **Impact:** The core synchronization guarantee between Block 2 and Block 3 is unverified when using the backoffice shorthand PATCH endpoint. A regression where backoffice edits fail to mirror to duplicate checklist items will pass this test silently.
- **Recommendation:** Add an assertion fetching `ChecklistYView` after the shorthand PATCH to verify that `items[B3_METER_NUM_ITEM_ID].text_value == "1ESY9988776655"` and `items[B3_METER_NUM_ITEM_ID].locked_by_user is True`.

#### R43.8 `[P2-MEDIUM]` Live-Bundle Route Only Checks HTTP 200 and Event Count, Not Projected State *(Assertion Depth & Coverage)*
- **Location:** `site-visit-copilot/tests/test_pipeline_e2e.py:994-998`
- **Evidence:** File: site-visit-copilot/tests/test_pipeline_e2e.py:961-998 (`test_10`):
The test submits `observations: [{"item_id": "meter_cabinet_replacement_needed", "value": "Yes", "confidence": "high", "photo_id": "live_meter_01"}]` to `/api/visits/{visit_id}/live-bundle`.
It asserts `assert sync_resp.status_code == 200` and `assert len(sync_resp.accepted_event_ids) == 4`, but never queries `/checklist-y` to assert that `meter_cabinet_replacement_needed` was projected into the checklist or that any flag was created.
- **Impact:** Passing an observation in a bundle is only tested up to event acceptance, not projection. If bundle observations fail to map to canonical facts or Checklist Y items, the test still passes.
- **Recommendation:** Fetch the checklist state after the live-bundle POST and assert that the item corresponding to `meter_cabinet_replacement_needed` is set to `FieldStatus.FILLED` with value `"Yes"`.
- **GitHub Context / Partial Overlap:** /live-bundle and test_10 currently exist only in the local uncommitted diff, not yet on origin/main d176b59.

#### R43.9 `[P2-MEDIUM]` Real Transcript Regression Tests Only Check 2 Out of 200+ Form Fields *(Ground Truth Depth)*
- **Location:** `site-visit-copilot/tests/test_reonic_ground_truth.py:274-283, 337-372`
- **Evidence:** File: site-visit-copilot/tests/test_reonic_ground_truth.py:229-286 and 288-375:
In `test_reonic_transcript_2_listed_and_solar_thermal_and_strict_export`, only 2 items out of the entire checklist are checked: `e38f2040...` (listed=No) and `1de0a7b5...` (solar_thermal=Yes).
In `test_reonic_transcript_1_asap_timeline_meters_merging_and_strict_export`, only 2 items are checked: `9e6950c6...` (timeline=As soon as possible) and `bbb6898c...` (meters_need_merging=Yes).
In `test_reonic_transcript_3_self_correction_and_strict_export` (lines 177-227), checklist items in Checklist Y are not asserted at all (only canonical facts).
- **Impact:** Checking 2 isolated items out of a 200+ question Reonic checklist creates a false sense of security. 98% of the fields extracted from the real hackathon transcripts remain completely unasserted.
- **Recommendation:** Expand the ground truth assertions for each transcript to verify at least 15-20 key domain fields (grid operator, meter count, roof pitch, battery capacity, wallbox suitability) against human-annotated gold labels.

#### R43.10 `[P3-NIT]` 80% of Ground Truth Tests Silently Skip If External Folder Is Missing *(CI/CD & Environment Sensitivity)*
- **Location:** `site-visit-copilot/tests/test_reonic_ground_truth.py:32-37`
- **Evidence:** File: site-visit-copilot/tests/test_reonic_ground_truth.py:32-37, 173-176, 229-232, 288-291, 377-380:
Four out of the five tests in `test_reonic_ground_truth.py` are decorated with `@pytest.mark.skipif(not HAS_REONIC_DROP)`.
`REONIC_DROP_DIR` points to `REPO_ROOT.parent / "data_reonic_big_hack"`, which is outside the repository tree.
- **Impact:** In standard CI/CD pipelines (e.g. GitHub Actions checking out only the repository root), 80% of `test_reonic_ground_truth.py` skips silently without warning, producing a green run with almost zero actual ground-truth testing.
- **Recommendation:** Bundle canonical gold transcript fixtures directly inside `site-visit-copilot/fixtures/reonic/` so ground truth evaluation runs unconditionally in CI without relying on external folder layouts.

---

### R44 — Roast 44: Contracts, D3 & Compiler Tests (`5.5/10`)

**Summary Roast:** The contracts, D3 engine, and compiler tests present an impressive mathematical facade—accurate ETRS89-LAEA map projections, hemispherical TA Laerm acoustic calculations, and strict v1beta Gemini Decision serialization. However, peeling back the surface reveals that arbitrary non-example Reonic checklists with complex `ConditionalAction` chains are practically untested: `test_hardening_d3_compiler.py` contains zero conditional actions, `test_contracts.py` has a single 4-line test with a misleading name claiming to test all item types, and negative condition predicates (`filled: False`) are entirely absent from the test suite. Worse, critical domain bugs slip through because assertions are overfitted to fixed counts: always-on safety rules bypass project scope filtering, resulting in heat pump refrigerant clearance checks being compiled for PV-only rooftop visits while `test_d3_engine.py` blindly asserts `len(batch.questions) == 6`. Additionally, `ReonicExportAnswer` lacks a discriminator, corrupting `notApplicable: true` answers across all item types into radio button answers. The test suite verifies snapshot parity against a single 76-item example file rather than genuine system resilience.

**Verified Strengths:**
- Solid pure-Python mathematical implementation of the ETRS89-LAEA (EPSG:3035) 1 km INSPIRE projection (`latlon_to_gitter_id_1km`) with accurate Destatis Zensus 2022 cell matching.
- Physically rigorous dual-zone TA Laerm acoustic immission modeling with geometric divergence and reflection boundary coefficients (+3 dB wall, +6 dB corner) producing compliant margins.
- Effective runtime caching of compiled checklists by SHA-256 fingerprint, ensuring idempotent compile operations and fast fallback.
- Clean v1beta Gemini decisions question serialization with strict regex validation (`^[A-Za-z0-9_-]{1,64}$`) and automated normalization for choice, noul, and score questions.

#### R44.1 `[P1-HIGH]` Always-on safety rules bypass project scope filtering, leaking heat pump refrigerant rules into PV-only visits *(Domain Accuracy / Logic Error)*
- **Location:** `site-visit-copilot\app\pipeline\d3_engine.py:755-765 and site-visit-copilot\tests\test_d3_engine.py:169-184`
- **Evidence:** site-visit-copilot\app\pipeline\d3_engine.py:755-765:
if is_always_on:
    q = self._compile_question(rule, always_on_safety=True)
    if q.q_id not in seen_q_ids:
        seen_q_ids.add(q.q_id)
        questions.append(q)
    rule_to_q_ids.setdefault(rule_code, []).append(q.q_id)
    continue
- **Impact:** A consultant conducting a PV-only rooftop visit is prompted by the copilot to photograph and verify heat pump refrigerant safety clearances (DIN 378 / R290). Conversely, heat-pump-only visits are prompted for rooftop asbestos (TRGS 519). The test suite masks this bug by asserting fixed question counts without checking scope validity.
- **Recommendation:** Add `and _rule_matches_scope(str(rule.get("rule_domain", "general")), d1.project_scope)` to the always-on question compilation condition, and update `test_d3_silent_by_default_triggered_by_zensus_share_2010_plus` to assert that heat pump rules never compile for PV-only visits.

#### R44.2 `[P1-HIGH]` Arbitrary checklists with complex ConditionalAction chains are completely untested and unvalidated *(Testing Gap / Test Suite Blind Spot)*
- **Location:** `site-visit-copilot\tests\test_contracts.py:561-572, site-visit-copilot\tests\test_hardening_d3_compiler.py:306-520, and site-visit-copilot\tests\test_d3_engine.py:293-485`
- **Evidence:** site-visit-copilot\tests\test_contracts.py:561-572:
def test_reonic_conditional_action_and_all_item_types() -> None:
    cond = ConditionalAction(
        action="show",
        condition=PartFilledCondition(
            filled=True,
            itemId="1de0a7b5-efbc-484b-8b99-b7894753754a",
            partId="1e25cf27-ece9-4fd2-9654-33b056c08c90",
        ),
    )
    assert cond.condition.type == "partFilled"
    assert ConditionalAction.model_validate(cond.model_dump()) == cond
- **Impact:** Arbitrary non-example Reonic checklists with complex conditions are completely untested. There is zero coverage for: (1) negative condition predicates (`filled: False`), (2) forward references across blocks/segments, (3) dangling item/part UUIDs, (4) circular dependencies, or (5) mutual exclusion. In `test_hardening_d3_compiler.py`, the word 'conditional' appears zero times. An arbitrary customer checklist with out-of-order or inverted conditions can silently evaluate visibility incorrectly without error.
- **Recommendation:** Implement comprehensive DAG stress tests covering multi-level cascading, `filled: False` triggers, forward references, dangling UUID references, and mutual exclusion, verifying that cyclic dependencies and invalid item references trigger explicit validation errors rather than silent fallback.

#### R44.3 `[P1-HIGH]` ReonicExportAnswer union lacks discriminator, causing ambiguous answers (notApplicable: true) to misclassify as ReonicRadioAnswer *(Contract Mismatch / Deserialization Defect)*
- **Location:** `site-visit-copilot\app\contracts\ui_views.py:589-595 and site-visit-copilot\tests\test_contracts.py:366-393`
- **Evidence:** site-visit-copilot\app\contracts\ui_views.py:589-595:
ReonicExportAnswer = (
    ReonicRadioAnswer
    | ReonicFreetextAnswer
    | ReonicCheckboxAnswer
    | ReonicImageAnswer
    | ReonicSignatureAnswer
)
- **Impact:** Because `ReonicExportAnswer` lacks a discriminator (`Field(discriminator="type")`), any answer dict serialized without an explicit `"type"` field (e.g. `{"notApplicable": true}`) automatically matches the first member of the union: `ReonicRadioAnswer`. Freetext, Checkbox, Image, and Signature answers marked not applicable are silently coerced into `ReonicRadioAnswer(type='Radio', selectedPartId=None, notApplicable=True)`, corrupting export integrity.
- **Recommendation:** Add `Annotated[..., Field(discriminator="type")]` to `ReonicExportAnswer` to ensure strict, unambiguous union deserialization, and add negative tests in `test_contracts.py` verifying that every answer type preserves its distinct discriminator.

#### R44.4 `[P1-HIGH]` D3Engine links decision questions and risk cards without checking item visibility *(Integration / Architectural Disconnect)*
- **Location:** `site-visit-copilot\app\pipeline\d3_engine.py:401-421 and site-visit-copilot\tests\test_d3_engine.py:88-142`
- **Evidence:** site-visit-copilot\app\pipeline\d3_engine.py:401-421:
def _linked_targets(self, canonical_keys: list[str]) -> tuple[list[str], list[str]]:
    for key in canonical_keys:
        ...
        targets = self.compiler.project_canonical_fact(
            candidate, compiled=self.compiled_checklist
        )
- **Impact:** `D3Engine` compiles decision questions and pre-visit insight cards and links them directly to checklist item UUIDs without checking item visibility. If an item is conditionally hidden (e.g., in a hidden block or triggered by an unselected radio option), D3Engine still attaches decision questions and insight cards to it, causing the copilot UI and review feed to generate prompts for invisible items.
- **Recommendation:** Thread evaluated item visibility into D3Engine's question and insight card compilation so that conditionally hidden items are filtered out or tagged as conditional targets.

#### R44.5 `[P2-MEDIUM]` Aggregated Zensus cell share_2010_plus >= 0.70 triggers silent_by_default even for pre-1970 buildings *(Logic / Domain Defect)*
- **Location:** `site-visit-copilot\app\pipeline\d3_engine.py:736-741 and site-visit-copilot\tests\test_d3_engine.py:169-184`
- **Evidence:** site-visit-copilot\app\pipeline\d3_engine.py:736-741:
share_2010_plus = float(zensus_cell.get("share_2010_plus") or 0.0)
silent_by_default = (
    bool(ctx.get("silent_by_default", False))
    or share_2010_plus >= 0.70
    or era_bucket == EraBucket.ERA_2010_PLUS
)
- **Impact:** Using an unqualified `or` condition means that if a 1 km grid cell has >= 70% modern houses, `silent_by_default` is activated even if the specific building being surveyed is an unrenovated 1965 house (`construction_year=1965`). Critical pre-visit electrical (VDE 4100) and asbestos (TRGS 519) warnings are completely silenced for old houses located in newly developed areas.
- **Recommendation:** Only apply `share_2010_plus >= 0.70` as a silent-by-default trigger when the building's specific `construction_year` and `era_bucket` are unknown. When an old building era is explicitly provided, it must override neighborhood aggregate statistics.

#### R44.6 `[P2-MEDIUM]` Test suites skip silently or degrade if external directory data_reonic_big_hack is missing *(Brittle Tests / External Path Dependency)*
- **Location:** `site-visit-copilot\tests\test_contracts.py:79-81, 614-617 and site-visit-copilot\tests\test_d3_engine.py:28-30, 237-241`
- **Evidence:** site-visit-copilot\tests\test_contracts.py:79-81, 614-617:
REONIC_EXAMPLE_PATH = (
    REPO_ROOT.parent / "data_reonic_big_hack" / "checklist.example.en.json"
)
...
if not REONIC_EXAMPLE_PATH.exists():
    pytest.skip("External Reonic challenge file not present in this environment")
- **Impact:** Both `test_contracts.py` and `test_d3_engine.py` rely on traversing outside the repository root (`REPO_ROOT.parent / 'data_reonic_big_hack'`). In standalone clones, CI containers, or judge review environments where only the repo is mounted, core tests silently skip and `_make_engine()` silently falls back to `compiled_checklist=None`, degrading test execution without warning.
- **Recommendation:** Embed test fixtures inside `site-visit-copilot/tests/fixtures/` and ensure the test suite is 100% self-contained with no external relative directory assumptions.

#### R44.7 `[P2-MEDIUM]` confirm_flag_and_update_flywheel accepts invalid PLZ, unknown era buckets, and bogus rule codes without validation *(Untested Failure Modes / Missing Validation)*
- **Location:** `site-visit-copilot\app\pipeline\d3_engine.py:921-944 and site-visit-copilot\tests\test_d3_engine.py:204-236`
- **Evidence:** site-visit-copilot\app\pipeline\d3_engine.py:921-944:
def confirm_flag_and_update_flywheel(
    self,
    visit_id: str,
    plz: str,
    era_bucket: str | EraBucket,
    rule_code: str,
    confirmed: bool = True,
) -> FlywheelProvenance:
    era_str = era_bucket.value if isinstance(era_bucket, EraBucket) else str(era_bucket)
    resolved_code = _RULE_CODE_ALIASES.get(rule_code.upper(), rule_code)
    res = self.store.record_flag_confirmation(...)
- **Impact:** Calling `confirm_flag_and_update_flywheel('v1', '99999', 'ERA_UNKNOWN', 'NONEXISTENT_RULE')` executes cleanly without error, fabricating a default prior (`0.25`) and updating it (`0.3182`). There is zero validation that `rule_code` exists in statutory rules or that `era_bucket` is a valid enum value. Furthermore, `test_d3_engine.py` only tests `confirmed=True`, leaving negative feedback (`confirmed=False`) completely untested.
- **Recommendation:** Validate `rule_code` against registered statutory rules and reject invalid era bucket strings with a ValueError. Add test assertions for `confirmed=False` to verify that negative evidence properly decrements the posterior.

#### R44.8 `[P2-MEDIUM]` test_reonic_conditional_action_and_all_item_types tests zero item types and validates only 4 lines of code *(Shallow Assertions / Misleading Test Name)*
- **Location:** `site-visit-copilot\tests\test_contracts.py:561-572`
- **Evidence:** site-visit-copilot\tests\test_contracts.py:561-572:
def test_reonic_conditional_action_and_all_item_types() -> None:
    cond = ConditionalAction(
        action="show",
        condition=PartFilledCondition(
            filled=True,
            itemId="1de0a7b5-efbc-484b-8b99-b7894753754a",
            partId="1e25cf27-ece9-4fd2-9654-33b056c08c90",
        ),
    )
    assert cond.condition.type == "partFilled"
    assert ConditionalAction.model_validate(cond.model_dump()) == cond
- **Impact:** The test is named `test_reonic_conditional_action_and_all_item_types`, but it does not test any of the 11 Reonic item types (`CheckboxItem`, `RadioItem`, `ImageItem`, `FreetextItem`, `SignatureItem`, `TitleItem`, `DescriptionItem`, `PlannedLayoutItem`, `DatasheetsItem`, `ComponentListItem`, `CircuitPlanItem`). It only instantiates a single `ConditionalAction` model. This creates a misleading impression of contract test coverage in the test summary.
- **Recommendation:** Rename the test accurately and add parameterized serialization and validation tests covering all 11 Reonic checklist item types, verifying optional fields and type discriminator matching.

#### R44.9 `[P3-NIT]` Reonic export answer models lack extra="forbid", silently ignoring injected or unknown payload fields *(Schema Laxity)*
- **Location:** `site-visit-copilot\app\contracts\ui_views.py:537-587 and site-visit-copilot\tests\test_contracts.py:366-393`
- **Evidence:** site-visit-copilot\app\contracts\ui_views.py:537-587:
class ReonicRadioAnswer(BaseModel):
    type: Literal["Radio"] = "Radio"
    selectedPartId: str | None = None
    notApplicable: bool = False
- **Impact:** While `ReonicStrictExport` enforces `model_config = ConfigDict(extra="forbid")`, the individual answer models (`ReonicRadioAnswer`, `ReonicFreetextAnswer`, `ReonicCheckboxPartAnswer`, etc.) inherit directly from `BaseModel` without `extra="forbid"`. As a result, injected or misspelled attributes in answer objects are silently ignored and stripped rather than failing validation.
- **Recommendation:** Add `model_config = ConfigDict(extra="forbid")` to all Reonic export answer sub-models and add negative tests in `test_contracts.py` ensuring extra fields are rejected.

#### R44.10 `[P3-NIT]` Overfitted magic number assertions on single example template across multiple test suites *(Brittle Tests)*
- **Location:** `site-visit-copilot\tests\test_contracts.py:580-589 and site-visit-copilot\tests\test_d3_engine.py:246-252`
- **Evidence:** site-visit-copilot\tests\test_contracts.py:580-589:
assert mapping["stats"]["blocks"] == 4
assert mapping["stats"]["segments"] == 9
assert mapping["stats"]["total_items"] == 76
assert mapping["stats"]["image_parts"] == 18
assert mapping["stats"]["duplicate_canonical_keys"] == 8
- **Impact:** Both `test_contracts.py` and `test_d3_engine.py` assert hardcoded magic numbers (4 blocks, 9 segments, 76 items, 18 image parts, 8 duplicate keys) overfitted to the single challenge example file `checklist.example.en.json`. They verify static snapshot parity rather than compiler robustness against structural variations.
- **Recommendation:** Replace hardcoded magic number assertions with structural invariants and property-based tests that validate compiler correctness across dynamically generated checklists of varying block and segment structures.

---

### R45 — Roast 45: ClickHouse, Gemini, Store & Security Tests (`3.8/10`)

**Summary Roast:** The security and hardening test suite is a textbook case of security theater: high test count and immaculate green checkmarks covering up simulated mocks, dead cryptographic routines, and verified data loss. The crowning jewel is test_gemini_cache.py, which verifies Fernet encryption on two helper methods that the production Gemini client never calls—production writes raw, unencrypted JSON cache files directly to disk. Meanwhile, VisitStore's 'self-healing' recovery test actively asserts that customer addresses are permanently wiped and replaced with '[REDACTED]', MIME sniffing can be trivially bypassed by any polyglot file starting with JPEG magic bytes, and the 220-line ClickHouse CTE query is mocked by string equality against a Python dictionary generator with zero SQL syntax verification. The codebase looks hardened on the surface, but the armor is made of cardboard.

**Verified Strengths:**
- Robust Pydantic v2 schemas across visit store, Gemini client models, and ingestion payloads ensuring type correctness.
- Well-structured circuit breaker with closed/open/half-open state transitions and jittered backoff in ClickHouseStore.
- Detailed atomic write pattern (_atomic_write_json) using temporary files and replacement to guard against truncated file writes on sudden crashes.
- Clear event-sourced append-only ledger pattern (events.jsonl) with monotonic sequence numbers and digest hashing.

#### R45.2 `[P1-HIGH]` Destructive 'Self-Healing': Snapshot recovery permanently overwrites real homeowner addresses with [REDACTED] *(Data Integrity / Fault Tolerance)*
- **Location:** `site-visit-copilot/tests/test_visit_store.py:272-304 and site-visit-copilot/app/adapters/visit_store.py:275-293`
- **Evidence:** test_visit_store.py:304 asserts 'assert reloaded.intake.street_address == "[REDACTED]"' as passing test behavior. In app/adapters/visit_store.py:275-293: when snapshot.json is missing or corrupt, _recover_from_disk recreates the state from events.jsonl. Because events.jsonl redacts PII by default (redact_event_pii=True), the replayed state has street_address="[REDACTED]". The store then writes this redacted state back to snapshot.json as 'self-healing'.
- **Impact:** Permanent customer data destruction. If snapshot.json is corrupted or temporarily unreadable, self-healing permanently erases the homeowner's street address from the system and replaces it with '[REDACTED]', while tests celebrate this data loss as successful recovery.
- **Recommendation:** Preserve unredacted intake snapshots in an encrypted backup snapshot or separate secure store, or avoid overwriting snapshot.json with redacted WAL state during automatic recovery.

#### R45.4 `[P1-HIGH]` Polyglot Upload Bypass: File upload validation relies on shallow prefix magic bytes *(Security / File Upload)*
- **Location:** `site-visit-copilot/tests/test_security.py:131-142 and site-visit-copilot/app/security.py:154-204`
- **Evidence:** In app/security.py:154-204, sniff_media_mime checks magic bytes (e.g., data.startswith(b"\xff\xd8\xff") for JPEG or data.startswith(b"%PDF-") for PDF). In test_security.py:131-142, the test only passes simple text string '<html>bad</html>' renamed to '.jpg'.
- **Impact:** Polyglot files (e.g., valid JPEG header followed by HTML/JS script, or PDF containing malicious embedded actions) satisfy the sniff check completely. The tests provide false confidence that malicious file uploads are blocked.
- **Recommendation:** Validate internal container structure (e.g. using PIL/Pillow for image re-encoding or pypdf validation) rather than naive 3-byte prefix sniffing.
- **GitHub Context / Partial Overlap:** Related to #41 (EXIF/GPS fail-open on HEIC/PDF/corrupt images) and #51 (inline PDFs), but neither tracks shallow prefix magic-byte polyglot upload bypass in sniff_media_mime / test_security.py.

#### R45.5 `[P1-HIGH]` ClickHouse SQL Hardening Tests are Pure Mock Mirage with Zero Dialect Validation *(Testing / Mock Realism)*
- **Location:** `site-visit-copilot/tests/test_clickhouse_hardening.py:45-184 and site-visit-copilot/app/adapters/clickhouse_store.py:1300-1460`
- **Evidence:** In tests/test_clickhouse_hardening.py:45-184, _StatefulFakeClickHouseClient intercepts _SQL_D3_CONTEXT_SINGLE_CTE and _SQL_FLAG_CONFIRM_PRECHECK via Python string equality and returns synthetic rows from _build_d3_cte_row. In app/adapters/clickhouse_store.py:1454-1457, any ClickHouse error is caught by 'except Exception: self._trip_circuit_locked()' and falls back to JSON.
- **Impact:** The 220-line complex CTE ClickHouse query is never parsed or verified by any real database engine or SQL linter. If ClickHouse dialect syntax breaks or type mismatches occur in production, tests won't catch it; the system will silently fail over to JSON and trip the circuit breaker.
- **Recommendation:** Add an integration test running against an ephemeral ClickHouse instance or testcontainers, or at least validate the CTE query syntax with sqlglot against ClickHouse dialect.

#### R45.6 `[P2-MEDIUM]` Windows Reserved Device Filename Crash in VisitStore Path Resolution *(Platform / Windows Compatibility)*
- **Location:** `site-visit-copilot/tests/test_visit_store.py:38-42 and site-visit-copilot/app/adapters/visit_store.py:100-106`
- **Evidence:** In app/adapters/visit_store.py:39 and 100-106, validate_visit_id() tests '^[a-zA-Z0-9_-]{1,64}$'. In tests/test_visit_store.py:38-42, valid visit IDs like 'visit_001' are checked, but reserved Windows device names ('CON', 'PRN', 'AUX', 'NUL', 'COM1', 'LPT1') match the regex.
- **Impact:** On Windows environments (like the user host), initializing a visit with ID 'CON' or 'NUL' crashes with WinError 87 / PermissionError / FileNotFoundError when calling Path.mkdir(parents=True), causing an unhandled server error during demo or ingestion.
- **Recommendation:** Explicitly disallow Windows reserved device names in validate_visit_id() using a blacklist: {'CON', 'PRN', 'AUX', 'NUL', 'COM1'..'COM9', 'LPT1'..'LPT9'}.
- **GitHub Context / Partial Overlap:** #51 covers visit_id='.' and regex divergence, but does not mention Windows reserved device names (CON, PRN, AUX, NUL, COM1, LPT1).

#### R45.8 `[P2-MEDIUM]` In-Process Locking Fails Under Multi-Worker ASGI Deployments *(Concurrency / Architecture)*
- **Location:** `site-visit-copilot/tests/test_visit_store.py:114-138 and site-visit-copilot/app/adapters/visit_store.py:203-209`
- **Evidence:** In app/adapters/visit_store.py:203-209, concurrency protection relies on 'self._lock = threading.RLock()' and 'self._async_lock = asyncio.Lock()'. tests/test_visit_store.py:114-138 verifies multi-threaded writes within a single Python process.
- **Impact:** In a realistic production or demo deployment using multi-worker ASGI (e.g. 'uvicorn --workers 4' or multiple container instances), these in-process locks do not synchronize across processes. Simultaneous requests to the same visit directory will corrupt the un-locked events.jsonl file.
- **Recommendation:** Use file-level advisory locking (such as portalocker or fcntl/msvcrt) when opening and writing to events.jsonl and snapshot.json.

#### R45.9 `[P3-NIT]` Synchronous Coroutine Driving Bypasses Real Event Loop Scheduling *(Testing / Async Realism)*
- **Location:** `site-visit-copilot/tests/test_clickhouse_hardening.py:496-503 and site-visit-copilot/tests/test_gemini_hardening.py:39-46`
- **Evidence:** In tests/test_clickhouse_hardening.py:496-503 and tests/test_gemini_hardening.py:39-46, '_drive_coroutine(coro)' executes coroutines via 'coro.send(None)' and asserts that StopIteration is raised immediately. If a coroutine actually yields to the event loop, it throws an AssertionError.
- **Impact:** Tests fake async execution by forcing synchronous step-through, relying on monkeypatched 'asyncio.to_thread'. Real async event loop scheduling, race conditions, event loop cancellation, and task timeouts are bypassed and untested.
- **Recommendation:** Use pytest-asyncio or anyio test fixtures to run async functions within an actual event loop instead of manual coroutine stepping.

---

### R46 — Roast 46: Real Reonic Transcripts Stress Audit (`4.5/10`)

**Summary Roast:** Running the actual Reonic transcripts (transcript-1, transcript-2, transcript-3) through D2Ingestor -> CanonicalFactStore -> DeterministicRulesEngine -> Decision1Adjudicator exposes a stark gap between the clean full-file happy path and real-world/live-demo execution. First, D2Ingestor is stateless across chunks: streaming transcript-1/2/3 in 10-segment chunks flips consultant/homeowner roles on 4/17 chunks of transcript-1 (dropping 5 facts and reverting the final 4–6 month timeline back to stale 'ASAP') and breaks transcript-2's merged meter extraction so the mother's secondary meter overwrites the main meter. Second, _augment_with_llm hard-slices all transcripts at 24,000 chars—silently amputating the final 1,633–5,385 chars of all 3 real visits right where DOBs, final timelines, smart-EMS confirmations, and roof-pitch invoice corrections happen—while skipping any key regex already touched. Third, transcript-3 silently drops the attic instantaneous water heater (false consultant regex hit + facts.py subset suppression boosting confidence to 0.89), auto-fills the WRONG narrowest passage height (198 cm door instead of 185 cm stair beam) as FILLED, corrupts the measured 3.6 m neighbour distance to 3.0 m in TA Lärm, and leaves 20/22 extracted items trapped in NEEDS_HUMAN due to an adjudicator tau=0.90 vs w_s=0.90/0.95 calibration deadlock. Finally, d2_ingest.py is visibly overfit to verbatim phrases from the 3 sample files yet still misses all 6 Freetext notes, R290 lightwell/drainage-shaft hazards, and 8+ explicit checklist facts while firing bogus conflicts on every single transcript.

**Verified Strengths:**
- Full-transcript deterministic extraction accurately decodes spoken German electricity meter IDs (1ESY1161204937, 1EMH0015882306, 1ESY1161842907, 1EBZ0104472318, 1ITR0057214869) and spoken English DOBs (1966-03-17, 1946-02-11), and cleanly ignores the mid-visit phone call in transcript-2 (segs 215-217).
- CanonicalFactStore cleanly projects shared Block 2 (PV) and Block 3 (Heat Pump) grid-registration facts across distinct UUIDs while guarding semantically distinct items (hp_grid.apply_for_meter vs pv_grid.meters_need_merging / pv_grid.meter_change_needed).
- Core domain detections work end-to-end on full transcripts for headline cases: transcript-1 3-flat meter merging (1ESY + 1EMH), transcript-2 1920 non-listed heritage ('No') + solar thermal ('Yes'), and transcript-3 seg 24 oil-heating self-correction ('oil', 2005) + Ferraris spinning-disc meter -> VDE4100-FERRARIS flag + meter_change_needed='Yes' + roofer invoice pitch update (40 -> 35 deg).
- Decision1Adjudicator._enforce_hard_invariants strictly guarantees zero AI-signed Signature items, zero AI-cleared statutory hazards, and zero ungrounded D3-prior fills.

#### R46.1 `[P0-BLOCKER]` Stateless per-chunk ingestion breaks diarization, meter merging, timelines, and multi-turn context under live streaming *(Streaming State Bug)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:502-541, 1080, 1114-1116`
- **Evidence:** d2_ingest.py:1080 calls infer_speaker_roles(segments) per call without persisting roles; d2_ingest.py:1114-1116 stores meter_numbers_seen, hw_mentions_by_speaker, and last_fact_by_key_speaker as local variables. Streaming in 10-seg chunks: transcript-1 drops 5/25 facts (neighbour distance 14 m, desired_size_kwp, existing_pv, competing_offer) and keeps stale timeline 'As soon as possible' instead of 'In 4-6 months' (Speaker 2 flipped to 'consultant' in 4/17 20-seg chunks); transcript-2 loses pv_grid.merged_meter_numbers and overwrites grid.meter_number with the mother's meter 1EBZ0104472318; transcript-2 chunk[40:60] misclassifies recorded testimonial Speaker 4 as 'homeowner'; transcript-3 flips hp.hot_water_supply into a false conflict.
- **Impact:** Real-time chunked D2 ingestion (the primary live-copilot UX) silently loses facts, inverts speaker roles, overwrites primary meter numbers, and reverts revised timelines.
- **Recommendation:** Persist speaker role scores/assignments, trailing 3-segment context window, meter_numbers_seen, and hw_mentions_by_speaker on D2Ingestor (and serialize them in to_dict/from_dict). Only lock/update roles monotonically as cue evidence accumulates.

#### R46.2 `[P0-BLOCKER]` _augment_with_llm hard-truncates all 3 real Reonic transcripts at 24,000 chars and blocks LLM from fixing bad regex hits *(LLM Context Truncation)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:1988-2011, 2050-2051`
- **Evidence:** d2_ingest.py:1993 slices `transcript_block = "\n".join(numbered_lines)[:24000]`. Actual formatted lengths of the 3 Reonic transcripts are 27,638 chars (transcript-1: chops 3,638 chars after seg 279, dropping final timeline seg 294 & DOB seg 316), 29,385 chars (transcript-2: chops 5,385 chars after seg 271, dropping smart EMS confirmation seg 276 & final timeline seg 315), and 25,633 chars (transcript-3: chops 1,633 chars after seg 272, dropping roofer-invoice pitch correction seg 285). Worse, d2_ingest.py:2050 (`if canonical_key in existing_keys: continue`) bars the LLM from correcting wrong/partial regex extractions.
- **Impact:** Even in live Gemini mode, the final ~15–20% of every real 30-minute Reonic visit—where consultants collect DOB, final timelines, and late corrections—is silently amputated before the LLM ever sees it.
- **Recommendation:** Remove the 24k hard slice (Gemini 3.x handles 1M+ tokens; a 30-min transcript is ~7k tokens) or use overlapping segment windows, and allow LLM candidates to coexist with deterministic candidates (or supersede low-confidence/incomplete regex hits) instead of skipping existing_keys.
- **GitHub Context / Partial Overlap:** #44 covers key allowlist/quote fallback security in _augment_with_llm, not the 24,000-char truncation or blocking LLM fixes on regex hits.

#### R46.3 `[P0-BLOCKER]` transcript-3 silently drops 'Instantaneous water heater' via false-positive consultant hit + facts.py subset suppression *(Silent Data Loss / Misextraction)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:1166, 1596-1613; site-visit-copilot/app/pipeline/facts.py:182-184, 756-804`
- **Evidence:** In transcript-3.json, seg 26 mentions the 300 L solar hot water tank and seg 142 (Speaker 2) explicitly states "the washbasin up here has its own little electric water heater under the sink." However, d2_ingest.py:1598 falsely extracts "Hot water storage tank" from consultant seg 70 ("The storage tank is the critical part... seventy-one works" — discussing moving the NEW HP tank through the cellar door), while d2_ingest.py:1166 (`is_short_question`) skips consultant seg 143 ("Ah, a small instantaneous heater. Okay. Those are the roof windows?"). In facts.py:756-804, consultant (prio=3) beats homeowner (prio=2), and _values_conflict (facts.py:184) treats subset `{'hot water storage tank'} ⊂ {'hot water storage tank', 'instantaneous water heater'}` as non-conflicting—dropping 'Instantaneous water heater' AND boosting confidence from 0.84 to 0.89.
- **Impact:** The attic instantaneous water heater in transcript-3 is silently deleted from the multi-select Checkbox item with boosted confidence and zero conflict warning.
- **Recommendation:** For additive multi-select Checkbox keys (hp.hot_water_supply), compute the union of active non-negated options rather than discarding the superset; only skip pure questions without declarative clauses; exclude delivery/passage mentions of "storage tank" from existing hot-water extraction.

#### R46.4 `[P1-HIGH]` transcript-3 auto-fills WRONG narrowest passage height (198 cm instead of 185 cm stair beam) as FILLED *(Safety / Physical Clearance Bug)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:1639-1662`
- **Evidence:** In transcript-3.json, seg 63 (Speaker 1): "One eighty-five. To the underside of the beam.", seg 68 (Speaker 1): "Seventy-one wide, and one ninety-eight high." (boiler door), seg 70 (Speaker 1): "So the lowest point is the beam on the stairs." d2_ingest.py:1641-1661 only parses single-segment `wide ... high` pairs, ignoring seg 63 and seg 70 and emitting `71 cm wide x 198 cm high` (conf=0.90). adjudicator.py auto-fills this as `status=FILLED` (conf=0.855 >= 0.82) with no review reason.
- **Impact:** Auto-fills a physically wrong vertical clearance (198 cm instead of 185 cm) as verified FILLED; a 190 cm heat pump tank cleared by this report would physically fail to pass the stair beam on installation day.
- **Recommendation:** Track narrowest width and lowest height independently across passage-measurement segments (taking min(widths) and min(heights) when multiple bottlenecks like stair beam + door frame are measured), or delegate cross-turn passage synthesis to the LLM.

#### R46.5 `[P1-HIGH]` Adjudicator threshold deadlock traps 79% of extracted facts in NEEDS_HUMAN while noisy-OR inflates same-speaker repeats *(Confidence Calibration Deadlock)*
- **Location:** `site-visit-copilot/app/pipeline/adjudicator.py:69-95, 163-177, 1168-1173, 1264-1271`
- **Evidence:** Running all 3 real transcripts through D2Ingestor -> DeterministicRulesEngine -> Decision1Adjudicator yields only 6/26 FILLED on transcript-1, 7/22 FILLED on transcript-2, and 2/22 FILLED on transcript-3 (55/70 = 79% dumped into NEEDS_HUMAN low_confidence). In adjudicator.py:77-95, HIGH_THRESHOLD_KEYS require tau=0.90, while source_weight('transcript', key) is 0.90 for visual-prefix keys (grid.meter_number, electrical.meter_cabinet_replacement) and 0.95 for others (grid.customer_dob, grid.enwg_14a_module, pv_grid.meters_need_merging). Thus single-mention transcript confidences (0.86–0.92) produce 0.810–0.874 < 0.90—mathematically unable to auto-fill even in live mode for w_s=0.90 keys unless p_dec1==1.0. Meanwhile, adjudicator.py:1168-1173 skips facts.py's same-speaker collapse, so noisy-OR double-counts the same speaker repeating a phrase (e.g., Speaker 2 in transcript-1 triggering building.ownership_status twice -> 0.9629 FILLED).
- **Impact:** During a live judge demo on transcript-3, almost the entire checklist shows red/amber NEEDS_HUMAN despite crystal-clear spoken DOB, meter number, §14a, and EEBUS answers, while accidental duplicate regex hits from one speaker inflate to 96%+ FILLED.
- **Recommendation:** Collapse same-speaker/same-modality duplicate candidates before noisy-OR fusion (matching facts.py:_collapse_same_source_updates) so repetition by one speaker never inflates confidence, and recalibrate tau_fill / w_s for speech-native keys (DOB, §14a, timeline, desired kWp, spoken meter numbers) so clean consultant/homeowner statements can clear auto-fill.
- **GitHub Context / Partial Overlap:** #51 separately tracks decision-1 override replacing candidate confidence; this finding is about the HIGH_THRESHOLD_KEYS tau=0.90 deadlock and noisy-OR repeat inflation.

#### R46.6 `[P1-HIGH]` R290 lightwell/drainage-shaft hazards never fire DIN378-R290 and all 6 Freetext checklist fields are 100% missing *(Statutory Safety Rule Gap)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:1104-1976; site-visit-copilot/app/pipeline/rules_dag.py:1257-1290`
- **Evidence:** rules_dag.py:1220-1319 (_eval_din378_r290) only scans vision_observations, hp.outdoor_area_notes, hp.r290_safety_zone_violation, and hazard.* records. d2_ingest.py has zero extractors for hp.outdoor_area_notes, hp.r290_safety_zone_violation, or any of the 6 Freetext notes fields (pv.other_customer_wishes, building.more_info, hp.hot_water_more_info, hp.boiler_room_notes, hp.outdoor_area_notes, pv_grid.existing_pv_details) or building.construction_year. Consequently, DIN378-R290 NEVER fires on transcript-1 (seg 186 "Lizard. There, in the light well" near the outdoor HP spot + seg 256 "Refrigerant is R290") or transcript-3 (segs 155-163 drainage shaft + R290 propane clearance discussion), and key domain facts (1920 build, insulated timber roof, 9 m² solar thermal with 2 broken collectors, 202 cm boiler ceiling + €715 low-tank surcharge, backup/island mode, groundwater flooding, balcony PV 2x400W/800W 2024) are 100% MISSING across all 3 transcripts.
- **Impact:** Safety-critical R290 propane Schutzbereich discussions in real transcripts never trigger DIN378-R290-SCHUTZBEREICH, and all 6 Reonic Freetext technical note fields remain empty in deterministic mode.
- **Recommendation:** Extract R290/lightwell/drainage-shaft mentions into hazard.r290_safety_zone / hp.outdoor_area_notes, extract building.construction_year (feeding TRGS 519 pre-1993 era checks even without D1 intake), and populate the 6 Freetext notes fields (especially pv_grid.existing_pv_details and hp.boiler_room_notes/hp.outdoor_area_notes).

#### R46.7 `[P1-HIGH]` TA Lärm rule overwrites exact measured 3.6 m distance with synthetic '< 5 m' bucket midpoint 3.0 m *(Domain Math / Rule Bug)*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:317-326, 1149-1166`
- **Evidence:** In rules_dag.py:1149-1166 (_eval_ta_laerm_rules), dist_candidates collects BOTH hp.neighbour_distance_m (3.6 m in transcript-3 seg 169) AND parse_distance_m(hp.neighbour_distance_bucket) where parse_distance_m("< 5 m") returns hardcoded 3.0 (rules_dag.py:317-318). Line 1166 then takes `distance_m = min(dist_candidates)` = min(3.6, 3.0) = 3.0 m! Output flag on transcript-3 reports `TA Laerm acoustic risk at 3.0 m (margin -4.5 dB(A))` instead of the measured 3.6 m (margin -2.9 dB(A)).
- **Impact:** Whenever an exact measured neighbour distance is larger than its bucket's synthetic midpoint (3.01–4.99 m, 7.51–9.99 m), TA Lärm calculations silently discard the real measurement and compute false acoustic immission margins.
- **Recommendation:** Only fall back to hp.neighbour_distance_bucket when no exact numeric distance (hp.neighbour_distance_m / intake.hp_neighbour_distance_m) is present.

#### R46.8 `[P1-HIGH]` Self-correction handler only covers heating.*, runs all 23 other extractors on retracted text, and misfires on polite 'sorry'/'I mean' *(Self-Correction Fragility)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:151-153, 1168-1214`
- **Evidence:** d2_ingest.py:151-153 (`_SELF_CORRECTION_RE`) and lines 1169-1214 ONLY split prefix/suffix for `_extract_heating_from_clause`. Extractors #1–#23 (lines 1216-1948) still run against the full unsplit `text`/`low` including any retracted prefix! Meanwhile `_SELF_CORRECTION_RE` matches polite "sorry" and filler "I mean" in real transcripts (transcript-1 seg 242 "Hello! Sorry, I'm late.", seg 290 "I'm getting more offers. Sorry.", transcript-2 seg 174 "And, I mean, I underpinned..."), bypassing the `else` branch for heating extraction on any segment containing polite "sorry" or "I mean".
- **Impact:** Inline self-corrections on any non-heating checklist field (e.g., "Module 2, sorry, Module 1" or "Beaver tail, I mean Frankfurt pan tile") fail or extract the retracted value, while conversational "I mean" / "sorry" can silently suppress valid heating facts.
- **Recommendation:** Apply self-correction splitting selectively when retraction markers separate conflicting domain tokens (not polite greetings or "I mean" discourse fillers), and run ALL extractors on the post-correction suffix rather than only heating.*.

#### R46.9 `[P2-MEDIUM]` d2_ingest.py is visibly overfit to verbatim sample phrases yet still misses 8+ explicit facts across transcript-{1,2,3} *(Overfitting & Real-Transcript Misses)*
- **Location:** `site-visit-copilot/app/pipeline/d2_ingest.py:608-650, 696, 1271, 1296, 1335, 1381, 1702-1707, 1752, 1786, 1844, 1925`
- **Evidence:** d2_ingest.py hardcodes verbatim phrases from transcript-{1,2,3}.json (`my heat pump was put in` L696, `ten,?\s*eleven is plenty` L1271, `"hers" in prev_text` L1706, `no\.?\s*forget it|keep it simple` L1752, `plug-in thing on his balcony` L1786, `the meter i have,?\s*(cellar hallway|...)` L1844, `don't want yet another meter` L1925). Despite this overfitting, it STILL misses explicit answers in those exact 3 transcripts: (1) transcript-1 misses hp.has_solar_thermal='No' (segs 23-25), falsely infers competing_offer_received='No' from "I'm getting more offers" (L1335), and misses consultant DOB echo seg 317 because "date of birth" is 5 segs back; (2) transcript-2 misses pv.smart_energy_management='Yes' (seg 276 "If it all talks to each other, that's what I want" — L1296 checks prev_text instead of low!), building.ownership_status (seg 37-38 "lived here since" is in prev_text, not low!), hp_grid.apply_for_meter='No' (segs 129-134), and pv_grid.existing_pv_details (segs 85-90); (3) transcript-3 misses building.property_type (seg 208 "mid-terrace house"). Also _extract_dob (L608-650) only parses "<ordinal> of <month>", failing on "March 17, 1966" or "17/03/1966".
- **Impact:** Code-inspecting judges will spot blatant test-set phrase hardcoding in d2_ingest.py, and any slight rephrasing or unseen Reonic transcript will suffer steep recall collapse—while even the 3 provided transcripts still miss 8+ explicit checklist facts.
- **Recommendation:** Make Gemini structured extraction (with full un-truncated context and verbatim quote verification) the primary extractor for general phrasing, keeping deterministic regexes clean, non-overfit, and focused on structured formats (meter IDs, ISO/EN/DE dates, numeric units) plus fixing the low/prev_text checks.

#### R46.10 `[P2-MEDIUM]` Spurious conflicts triggered on all 3 real transcripts from resolved corrections and synonymous Freetext locations *(False Positive Conflicts)*
- **Location:** `site-visit-copilot/app/pipeline/facts.py:192-196, 668-693, 770-792`
- **Evidence:** All 3 real transcripts trigger bogus CONFLICT flags in facts.py: (1) transcript-1 `pv.roof_tile_type` conflicts 'Beaver tail' (homeowner hedged guess seg 211) vs 'Frankfurt pan tile' (consultant immediate correction seg 212, conceded by homeowner seg 213 "Ah. Okay."); (2) transcript-2 `pv_grid.existing_pv_system` conflicts 'No' (Speaker 3 wife seg 82) vs 'Yes' (Speaker 2 husband seg 83 + wife concedes seg 84 "Oh, that. Right, yes, I forgot about that" + consultant verifies 2.8.0=112 kWh seg 125) because facts.py:677 keys physical collapse by exact speaker label; (3) transcript-3 `grid.meter_location` conflicts "Out in the hall, by the stairs." (seg 113) vs "cellar hallway" (seg 254) due to exact lowercase string inequality in facts.py:196, flagging BOTH Block 2 and Block 3 as conflicted.
- **Impact:** Routine conversational clarifications and synonymous Freetext descriptions pollute the Review Queue with fake conflicts, eroding trust in genuine cross-modal conflicts (like photo vs transcript).
- **Recommendation:** Do not treat a hedged homeowner guess corrected by the consultant in an adjacent turn (or a spouse concession like "I forgot about that") as an active conflict; for Freetext fields like grid.meter_location, prefer semantic/token-overlap comparison or consultant synthesis instead of exact string equality.

---

### R47 — Roast 47: Cross-System Integration Seam Audit (`2.5/10`)

**Summary Roast:** This codebase is not one integrated product — it is THREE separate standalone apps glued together by READMEs, handoff docs, and a demo playbook. (1) `live-copilot` (port 8092) ends its workflow by copying JSON to the clipboard (`app.js:354`), never pushes to `site-visit-copilot` (port 8000), omits `image_base64` so every real captured photo returns HTTP 404 from `site-visit-copilot`, logs default field IDs that `LiveCopilotBridge` cannot map, and breaks if you POST the real Reonic `checklist.example.en.json` to `/api/schema`. (2) `site-visit-copilot` backend has a legitimately impressive FastAPI/ClickHouse/Gemini pipeline — that NOTHING in the UI actually calls. (3) `site-visit-copilot/backoffice` (port 5173) is a 100% hardcoded React prototype (`INITIAL_VISITS`, `setTimeout` fake pipeline, hardcoded "ClickHouse" eval table, leaking mock JSON export) whose single wired backend call (`syncItemPatch`) is fire-and-forget and guaranteed to 404/400 (and even blocked by CORS if you copy `.env.example`). Any judge opening Chrome DevTools during a live 5-minute demo will immediately see that Uwe's phone, FastAPI, ClickHouse, and the Backoffice UI are not actually talking to each other.

**Verified Strengths:**
- The `site-visit-copilot` backend (`app/api/routes.py`, `app/pipeline/orchestrator.py`, `app/pipeline/d2_ingest.py`) is genuinely well-architected internally: verbatim Reonic UUID compilation (`reonic_h360_offer_en.json`), per-visit async locking, EXIF GPS stripping, magic-byte validation, SSE streaming with `Last-Event-ID`, ClickHouse circuit breaker, and strict zero-leakage `ReonicStrictExport`.
- `live-copilot` (`core/session.py`, `reonic_copilot/tools.py`, `reonic_copilot/handoff.py`) is a solid standalone WebRTC + Gemini Live prototype with real Laplacian sharpness scoring, 4 live tool handlers, and deterministic offline fallback synthesis.
- `site-visit-copilot/backoffice` delivers polished German domain UX (workflow stages, role views, click-to-evidence modal, conflict resolution controls) and clean visual craft.
- `LiveCopilotBridge` (`app/adapters/live_copilot_bridge.py`) and `POST /api/visits/{id}/live-bundle` (`routes.py:455`) prove the team began designing an idempotent adapter seam with partial slot-alias translation (`photo_meter_cabinet_open`, `photo_hak`, `photo_roof_overview`, `photo_heating_room`).

#### R47.1 `[P0-BLOCKER]` Backoffice React UI is a 100% hardcoded local-state shell with zero live reads, zero SSE, and fake setTimeout pipeline runs *(Disconnected Seam / Fake Integration)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:41-42,82-123,485-520,575-594; BackofficeModals.tsx:315-434; WorkflowHandoffBar.tsx:49-296; lib/api.ts:1-74`
- **Evidence:** App.tsx:41 initializes state strictly from hardcoded INITIAL_VISITS (`useState<VisitRecord[]>(cloneInitialVisits)`). Grep across all of `backoffice/src/` confirms ZERO calls to `GET /api/visits`, `GET /api/visits/{id}/checklist-y`, `GET /api/visits/{id}/events` (SSE), `POST /api/visits/{id}/photos`, `PATCH /api/visits/{id}/flags/{flag_id}`, `GET /api/eval`, or `GET /api/visits/{id}/export/reonic`. `triggerIncrementalPipeline` (App.tsx:82-123) fakes a 4-stage pipeline with `window.setTimeout(..., 450)` and `window.setTimeout(..., 1050)`. `handleUploadLocalPhoto` (App.tsx:485-520) creates a browser-only `URL.createObjectURL(file)`. `handleToggleFlagResolved` (App.tsx:575-594) only mutates local React state. `EvalScorecardModal` (BackofficeModals.tsx:349-351,395) labels hardcoded `EVAL_BENCHMARK_METRICS` as "ClickHouse `eval_runs`". `WorkflowHandoffBar.tsx` mutations (`onChangeOwner`, `onChangeWorkflowStage`, `onToggleTask`) have no backend endpoints at all.
- **Impact:** The flagship 35/65 live split-screen demo promised in HACKATHON_WINNING_DEMO_PLAYBOOK.md:14,56-59 is impossible in code: nothing captured on Uwe's phone or processed by FastAPI/Gemini/ClickHouse can ever appear in the Backoffice UI, and the ClickHouse Bayesian flywheel never fires from UI flag actions.
- **Recommendation:** Wire `backoffice/src/lib/api.ts` to hydrate visits via `GET /api/visits` and `GET /api/visits/{id}/checklist-y`, subscribe to `EventSource(/api/visits/{id}/events)` for live updates, POST uploads to `/api/visits/{id}/photos`, PATCH flags via `/api/visits/{id}/flags/{flag_id}`, and fetch live ClickHouse metrics from `GET /api/eval`.

#### R47.2 `[P0-BLOCKER]` The only wired backend call in Backoffice (`syncItemPatch`) fails silently with 404/400 on every edit *(Contract Mismatch / Silent Failure)*
- **Location:** `site-visit-copilot/backoffice/src/lib/api.ts:11-37; App.tsx:301-303,341-343; demoVisits.ts:49,195,331; site-visit-copilot/app/pipeline/orchestrator.py:920-983,1803-1810`
- **Evidence:** `App.tsx:302,342` calls `void syncItemPatch(visit.id, itemId, value)`, discarding the returned `{ synced, error }` object. Even when `VITE_API_URL=http://127.0.0.1:8000` is set per `site-visit-copilot/README.md:168`, this sole HTTP call fails 3 ways in sequence: (1) `site-visit-copilot/data/visits/` is empty (0 visits), so `visitId='demo-lindenweg'` (`demoVisits.ts:49`) returns 404 `VISIT_NOT_FOUND`; (2) `demoVisits.ts:195,331` sends custom slugs (`roof_tile_type`, `hot_water_supply`, `bw_roof`) while `orchestrator.py:932-935` looks up `state.compiled.items_by_id.get(item_id)` which contains only Reonic UUIDs -> 404 `ITEM_NOT_FOUND`; (3) `demoVisits.ts` sends German labels (`'Frankfurter Pfanne'`, `['Warmwasserspeicher']`) against English `reonic_h360_offer_en.json` labels (`'Frankfurt pan tile'`), so `build_backoffice_compat_patch()` (`orchestrator.py:956-965`) falls back to `selected_part_id='Frankfurter Pfanne'`, which `patch_item()` (`orchestrator.py:1805-1810`) rejects with 400 `BAD_REQUEST`. In addition, the Checkbox compat branch (`orchestrator.py:967-982`) drops all array values after `selected_list[0]`.
- **Impact:** Pointing Backoffice at the live backend per README instructions produces silent 404/400 errors in Chrome DevTools on every single edit while the UI falsely toasts "Feld gespeichert".
- **Recommendation:** Seed demo visits in backend on startup or load real backend visits with real Reonic item/part UUIDs in Backoffice; surface `syncItemPatch` errors in UI instead of `void`-ing them; and send canonical `ItemPatchRequest` with `expected_item_revision` and `Idempotency-Key`.
- **GitHub Context / Partial Overlap:** The ignored failure / false success toast at App.tsx:302,342 is tracked in #51, but the underlying visit-ID and slug-vs-UUID contract mismatch causing guaranteed 404/400 failures on every edit is net-new.

#### R47.3 `[P0-BLOCKER]` Zero live transport between `live-copilot` (8092) and `site-visit-copilot` (8000) — handoff is copy-to-clipboard *(Disconnected Seam / Missing Transport)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:347-362; live-copilot/reonic_copilot/server.py:6-8,119,178-181,340; site-visit-copilot/app/main.py:20-53; site-visit-copilot/app/api/routes.py:322,455-472`
- **Evidence:** `live-copilot` runs standalone on port 8092 (`live-copilot/reonic_copilot/server.py:340`) with SQLite `data/reonic_copilot.db`; `site-visit-copilot` runs on port 8000 (`README.md:160`) with `data/visits/`. In `live-copilot/reonic_copilot/client/app.js:352-355`, clicking Export calls `fetch('/api/sessions/${activeSessionId}/bundle?synthesize=true')` and `navigator.clipboard?.writeText(...)` — it never POSTs to `site-visit-copilot`'s `POST /api/visits/{visit_id}/live-bundle`. `server.py:178-181` `on_end` only pops `runtime.active_handles` with no webhook push. `site-visit-copilot/app/main.py:20-53` never mounts `create_reonic_copilot_router` despite `VISION_DUO_HANDOFF.md:54-64` advertising a 2-line mount; attempting that mount collides on `GET /api/health` (`routes.py:322` vs `server.py:119`) and fails because `pipecat-ai` and `loguru` are absent from `site-visit-copilot/pyproject.toml`.
- **Impact:** `live-copilot` and `site-visit-copilot` are two completely separate projects with no runtime wire between them; live field sessions cannot reach the backend pipeline without manual copy-paste/curl glue.
- **Recommendation:** Add a configurable `SITE_VISIT_API_URL` webhook push in `live-copilot`'s `on_end` and a "Send to Reonic Backoffice" POST call in `app.js` targeting `POST /api/visits/{visit_id}/live-bundle` (or prefix `live-copilot` routes under `/live` before mounting in a shared venv).

#### R47.4 `[P0-BLOCKER]` Photo bytes contract mismatch: real `live-copilot` bundles omit `image_base64`, causing 100% 404 on `GET /photos/{photo_id}` *(Payload Incompatibility / Broken Media Seam)*
- **Location:** `live-copilot/core/memory.py:186-207,327-358; live-copilot/reonic_copilot/server.py:298-303; site-visit-copilot/app/pipeline/orchestrator.py:1405-1445,1474-1486; site-visit-copilot/app/adapters/live_copilot_bridge.py:191-198`
- **Evidence:** `live-copilot`'s `SessionStore.get_visit_bundle()` (`core/memory.py:194-205,354`) + `session_bundle()` (`server.py:301-302`) emit photos with `{ts, photo_id, slot_id, label, filename, path, sharpness, is_blurry, trigger, notes, url}` and NEVER emit `image_base64`. In `site-visit-copilot/app/pipeline/orchestrator.py:1407-1409`, `ingest_live_bundle()` only decodes/persists photo bytes if `photo.pop("image_base64", None)` is present; otherwise `decoded_photos` is empty (also skipping `run_photo_ai` at line 1443). `LiveCopilotBridge.translate_bundle()` (`live_copilot_bridge.py:197`) then stores `raw_photo.get("path")` (`live-copilot/data/captures/...`) as `storage_uri`. When any client calls `GET /api/visits/{visit_id}/photos/{photo_id}`, `get_photo_bytes()` (`orchestrator.py:1481-1484`) checks `file_path.is_relative_to(media_root)` (`site-visit-copilot/data/visits/{visit_id}/media`), which is `False` -> raises HTTP 404 `PhotoNotFoundError`. Backend tests (`test_ai_layer_bridge.py:463`, `test_pipeline_e2e.py:973`) masked this by injecting synthetic `image_base64`.
- **Impact:** Even if a real `live-copilot` bundle is POSTed to `/api/visits/{id}/live-bundle`, 100% of its captured photos return HTTP 404 from `site-visit-copilot`, breaking click-to-evidence rendering and disabling `run_photo_ai`.
- **Recommendation:** Add `include_base64: bool = False` (defaulting `True` on handoff push) to `live-copilot`'s `GET /api/sessions/{id}/bundle` to base64-encode captured JPEGs from disk, or have `live-copilot` upload photos via `POST /api/visits/{id}/photos/batch` before posting the bundle.

#### R47.5 `[P1-HIGH]` `live-copilot` default field IDs and Stage-2 `handoff.py` synthesis are silently dropped by `LiveCopilotBridge` *(Schema / Key Mapping Mismatch)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:90-179; live-copilot/reonic_copilot/handoff.py:49-59,130-172; site-visit-copilot/app/adapters/live_copilot_bridge.py:31-59,294-310; site-visit-copilot/app/pipeline/d2_ingest.py:59-134,471-500`
- **Evidence:** `live-copilot/reonic_copilot/schema_prompt.py:90-179` (`DEFAULT_REONIC_SCHEMA`) logs observations with `item_id` values `meter_cabinet_compliant`, `roof_material`, `hot_water_type`, and `cable_routing_notes`, plus photo slot `photo_inverter_wall`. In `live_copilot_bridge.py:294-295`, `raw_item_id` is looked up in `_ITEM_ID_TO_CANONICAL` (Reonic UUIDs only), then falls through to `d2_ingest.py:486` `CANONICAL_KEY_ALIASES` (`d2_ingest.py:59-134`), where NONE of those 4 keys exist; nor is `photo_inverter_wall` in `_SLOT_KEY_TO_PART_ID` (`live_copilot_bridge.py:47-55`). Additionally, `LiveCopilotBridge.translate_bundle()` completely ignores `bundle["synthesis"]` produced by `live-copilot/reonic_copilot/handoff.py:49-59,130-172` (`SynthesizedVisit`: `filled_fields`, `missing_required_items`, `recommended_followup_message`).
- **Impact:** All non-photo observations from `live-copilot`'s default schema become unbound orphan facts in `CanonicalFactStore` that never populate Checklist Y, and the entire Stage-2 `gemini-2.5-flash` structured synthesis (`handoff.py`) is discarded on ingest.
- **Recommendation:** Add explicit aliases in `live_copilot_bridge.py` / `CANONICAL_KEY_ALIASES` for `meter_cabinet_compliant` (with value mapping to `Yes`/`No`), `roof_material`, `hot_water_type`, and `photo_inverter_wall`, and ingest `bundle.get("synthesis", {}).get("visit", {}).get("filled_fields")` when present.
- **GitHub Context / Partial Overlap:** Local uncommitted diff adds 4 photo slot aliases in live_copilot_bridge.py, but still omits photo_inverter_wall, default item_id mappings, and Stage-2 handoff.py synthesis (and is not on origin/main).

#### R47.6 `[P1-HIGH]` Loading real Reonic `checklist.example.en.json` into `live-copilot` (`POST /api/schema`) corrupts options, image slots, and required counts *(Schema Parser Incompatibility)*
- **Location:** `live-copilot/reonic_copilot/schema_prompt.py:188-239; data_reonic_big_hack/checklist.example.en.json:15-48,196-264; live-copilot/reonic_copilot/tools.py:19-70`
- **Evidence:** The official Reonic checklist (`data_reonic_big_hack/checklist.example.en.json:15-48,196-264`) stores Radio/Checkbox options in `item["parts"][i]["text"]` and Image upload slots in `item["parts"][i]["id"]` (18 `ImagePart` UUIDs inside 16 `Image` items), and omits `"required"` on `"type": "Title"` display headers. In `live-copilot/reonic_copilot/schema_prompt.py:188-238`, `parse_reonic_schema()` (1) reads only `item.get("options") or item.get("choices") or []` (line 223), dropping 100% of Radio/Checkbox options; (2) emits only parent `Image` item UUIDs instead of `ImagePart` UUIDs, breaking `PART_ID_TO_IMAGE_CANONICAL_KEY` matching in `site-visit-copilot`; and (3) normalizes `"Title"` and `"Signature"` to `item_type="text"` (`line 198`) with `required=bool(item.get("required", True))` (`line 232`), turning all 14 display-only `Title` headers into required text fields that `compute_missing_items()` (`tools.py:48-55`) flags as missing forever.
- **Impact:** Calling `POST /api/schema` on `live-copilot` with the real hackathon Reonic checklist breaks prompt generation, photo-slot routing, and completion tracking — invalidating the "works for any Reonic `schema.json`" claim.
- **Recommendation:** Update `parse_reonic_schema()` to skip display-only types (`Title`, `Description`, `PlannedLayout`, `Datasheets`, `ComponentList`, `CircuitPlan`) and non-auto-fillable `Signature` items, expand `Image` items into one `ChecklistItem` per `part["id"]`, and extract Radio/Checkbox options from `parts[].text`.

#### R47.7 `[P1-HIGH]` Default `.env.example` and server CORS configs block cross-origin browser calls across ports 5173, 8000, and 8092 *(CORS & Port Misconfiguration)*
- **Location:** `site-visit-copilot/.env.example:29; site-visit-copilot/backoffice/vite.config.ts:12-15; site-visit-copilot/app/security.py:22-27,94-111; live-copilot/reonic_copilot/server.py:319-341`
- **Evidence:** `backoffice/vite.config.ts:13-14` explicitly binds Vite to `host: '127.0.0.1', port: 5173`, whereas `site-visit-copilot/.env.example:29` sets `ALLOWED_ORIGINS=http://localhost:5173,http://localhost:3000` (omitting `http://127.0.0.1:5173`). Because `app/security.py:96-97` replaces `DEFAULT_ALLOWED_ORIGINS` whenever `ALLOWED_ORIGINS` is non-empty, copying `.env.example` to `.env` (per `README.md:157`) immediately breaks CORS from Vite (`127.0.0.1:5173`) to FastAPI (`127.0.0.1:8000`). Neither `app/security.py:22-27` nor `.env.example:29` allows `live-copilot`'s origin (`http://localhost:8092` / `http://127.0.0.1:8092`). Conversely, `live-copilot/reonic_copilot/server.py:319-335` registers zero `CORSMiddleware`, blocking cross-origin fetches from Backoffice (`5173`) to `live-copilot` (`8092`).
- **Impact:** Out-of-the-box browser requests across the three dev ports (`5173`, `8000`, `8092`) are blocked by CORS preflight failures.
- **Recommendation:** Include `http://127.0.0.1:5173`, `http://localhost:8092`, and `http://127.0.0.1:8092` in `.env.example` and `DEFAULT_ALLOWED_ORIGINS`, and add explicit `CORSMiddleware` (for `5173`/`8000`) to `live-copilot/reonic_copilot/server.py`.

#### R47.8 `[P1-HIGH]` Backoffice JSON export bypasses `/api/visits/{id}/export/reonic` and emits a leaking non-Reonic mock payload *(Contract Mismatch / Export Leakage)*
- **Location:** `site-visit-copilot/backoffice/src/lib/api.ts:39-74; site-visit-copilot/backoffice/src/App.tsx:718-730; site-visit-copilot/app/api/routes.py:613-616`
- **Evidence:** The backend implements `GET /api/visits/{visit_id}/export/reonic` (`routes.py:613-616`) returning `ReonicStrictExport` (`{checklistType, templateName, answers: Record<UUID, ReonicExportAnswer>}`) with verbatim Checklist X UUIDs and zero internal leakage. However, `backoffice/src/App.tsx:718-730` (`handleExportJson`) never calls this endpoint; instead it downloads `buildReonicExportPayload(visit)` (`backoffice/src/lib/api.ts:39-74`), which emits `{visit_id, order_number, project_code, review_status, exported_at, items: {"roof_tile_type": {...}}, flags: [...]}` containing zero Reonic UUIDs and leaking internal `flags`, `confidence`, and `review_status`.
- **Impact:** Clicking "Checkliste als JSON exportieren" during a judge demo downloads a custom mock JSON that contradicts the backend's core "zero-leakage ReonicStrictExport using real Reonic UUIDs" claim.
- **Recommendation:** When backend is configured, have `handleExportJson` download directly from `GET ${API_BASE_URL}/api/visits/${visitId}/export/reonic` (falling back to a valid `ReonicStrictExport` shape using real Checklist X UUIDs when offline).

#### R47.9 `[P2-MEDIUM]` `LiveCopilotBridge` strips flag `kind`, `severity`, and `details`, silently dropping contradictions and access blockers *(Lossy Translation / Silent Flag Drop)*
- **Location:** `site-visit-copilot/app/adapters/live_copilot_bridge.py:228-235,331-357; live-copilot/reonic_copilot/tools.py:148-179,270-278; site-visit-copilot/app/pipeline/rules_dag.py:706,826,1236`
- **Evidence:** `live-copilot/reonic_copilot/tools.py:148-179,270-278` logs flags with structured `kind` (`outdated_meter_cabinet`, `possible_asbestos_roof`, `contradiction`, `blurry_photo`, `missing_access`, `other`), `severity`, `title`, `details`, and `photo_id`. In `site-visit-copilot/app/adapters/live_copilot_bridge.py:228-235,331-357`, only `title` (or `kind` if empty) is copied into `VisionObservationPayload.hazards_detected`; `kind`, `severity`, and `details` are discarded (apart from checking `details` for `"door closed"`/`"cover closed"`). Downstream `rules_dag.py` only emits `FlagView` entries when `hazards_detected` matches narrow regexes for asbestos (`line 706`), specific meter-cabinet keywords (`line 826`), or R290 (`line 1236`).
- **Impact:** Live `contradiction`, `missing_access`, `blurry_photo`, and any hazard whose key terms appear in `details` rather than `title` are silently dropped during bundle ingest and never surface in `ChecklistYView.flags`.
- **Recommendation:** Preserve `kind`, `severity`, and `details` in `LiveCopilotBridge` (e.g., compose `f"{kind}: {title} — {details}"` or pass explicit `FlagView`/structured hazard records) and handle `contradiction` / `missing_access` kinds in `rules_dag.py` / `projector.py`.

#### R47.10 `[P2-MEDIUM]` `live-copilot` PWA hardcodes `property_id: "site-visit-001"` and ignores `/api/offer` `session_id` in favor of a racy `list[0]` lookup *(Session Identity & Multi-Visit Seam Bug)*
- **Location:** `live-copilot/reonic_copilot/client/app.js:75-85,209,233-236,314-320; live-copilot/reonic_copilot/server.py:152-158,200-202`
- **Evidence:** `live-copilot/reonic_copilot/client/app.js:235,317` hardcodes `property_id: "site-visit-001"` for both WebRTC `/api/offer` and fallback `/api/sessions` (never reading `?visit_id=` or `?mode=` query params despite `VISION_DUO_HANDOFF.md:105`). Furthermore, although `POST /api/offer` returns `answer["session_id"] = session_id` (`server.py:201`), `app.js:75-85,209` ignores it and calls `discoverLatestSessionId()` which fetches `GET /api/sessions` and blindly picks `list[0].id`.
- **Impact:** Every field walkthrough collides under a single hardcoded `reonic:site-visit-001` memory scope (poisoning cross-property history), cannot correlate with a `site-visit-copilot` `visit_id`, and races if two devices connect simultaneously.
- **Recommendation:** Read `visit_id` (or `property_id`) and `mode` from `window.location.search` in `app.js`, capture `session_id` directly from the `/api/offer` response (or create the session before WebRTC connect), and propagate `visit_id` into the bundle handoff URL.

---

### R48 — Roast 48: Reonic Domain & German Regulatory Audit (`5.5/10`)

**Summary Roast:** Impressive domain ambition for a 24-hour hackathon — this team clearly researched German PV/HP regulations far beyond a generic LLM wrapper, nailed the base TA Lärm solid-angle math, and modeled real Reonic checklist quirks. However, a German Elektromeister or Reonic expert on the judging panel will still catch painful domain blunders in 30 seconds: classifying sheet metal (`Wellblech`) as asbestos, calling corrugated `Berliner Welle` flat artificial slate, safety-locking any heat-pump visit that merely mentions `"R290"` or `"No screw fuses"`, citing the wrong `§9 EEG` Solarspitzengesetz threshold (`>=7 kWp` instead of `>2 kWp`), citing `VDE-AR-N 4100 §7.4` (cabinet location) for SLS switches while omitting mandatory ÜSS/SPD completely, suppressing the HAK main-fuse photo as N/A on Heat-Pump + Wallbox visits (directly violating `CONTEXT.md` §8), contradicting its own `d3_engine.py` TA Lärm math inside `rules_dag.py`, zeroing out the KfW 458 subsidy to €0–€0, and assigning 9 major German cities (Hannover, Leipzig, Dresden, Dortmund, Freiburg, etc.) to the wrong VNB with fabricated MaStR IDs. Fix the regexes, thresholds, and VNB table before stepping on stage!

**Verified Strengths:**
- Core TA Lärm hemispherical acoustic propagation formula in `d3_engine.py:compute_ta_laerm_margin()` (`L_WA - 10*log10(4*pi*r^2) + K_0` with `K_0 = 3/6/9 dB`, equivalent to `L_WA - 20*log10(r) - 8/5/2 dB`) and post-2017 TA Lärm Nr. 6.1 e) WA 40 dB(A) / 6.1 f) WR 35 dB(A) night limits are mathematically and legally sound.
- Strong Reonic checklist domain modeling: handles Block 2 / Block 3 duplicate VNB fields, disambiguates `meter_cabinet_number` vs `meter_number`, marks `hp.solar_thermal_photo` as `not_applicable` (not `missing`) when `hp.has_solar_thermal == No`, and enforces an open-door meter cabinet QA gate (`VDE4100-OPENDOOR`).
- Solid architectural separation of a <2 ms deterministic offline rules engine with `safety_locked_item_ids` that prevents downstream LLM adjudication from clearing critical hazards to safe.
- Accurate Augsburg/Munich/Berlin/Hamburg/Cologne/Stuttgart/Frankfurt VNB entries (including Reonic HQ `swa Netze` in 86150 and `LEW Verteilnetz` in 86316), accurate MaStR `Energietraeger=2495` (solar) query filter, and pure-stdlib EPSG:3035 1 km LAEA projection matching Destatis Zensus 2022 grid IDs.

#### R48.1 `[P0-BLOCKER]` TRGS 519 flags corrugated sheet metal (Wellblech) as asbestos and misclassifies Berliner Welle as flat slate *(German Regulatory / TRGS 519)*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:123-127, 696-702, 758-778; site-visit-copilot/scripts/seed_d3_clickhouse.py:153-154`
- **Evidence:** rules_dag.py:123-127 includes `wellblech` and bare `corrugated` in `_ASBESTOS_POSITIVE_RE`. seed_d3_clickhouse.py:153-154 (`TRGS519-SLATE`) defines flat artificial slate as `"flat fibre-cement artificial slate shingles (Kunstschiefer / Berliner Welle)"`. rules_dag.py:696-702 computes `is_pre_1993` (`construction_year < 1993` OR `era_bucket in _PRE_1993_ERAS`, which includes `ERA_1984_1994`) but NEVER gates the rule on it — line 778 only appends it as text.
- **Impact:** A German roofer or Reonic expert will roast this on stage: `Wellblech` is corrugated sheet metal (steel/aluminum, zero asbestos), yet it triggers a safety-locked CRITICAL TRGS 519 asbestos stop-work flag. Conversely, `Berliner Welle` is a corrugated 5-wave fibre-cement sheet (`Welle` = wave), NOT flat artificial slate (`Kunstschiefer`). Also a 1994 house gets labeled `"Pre-1993 building era"`, while the actual German ban took effect 31.10.1993.
- **Recommendation:** Remove `wellblech` and bare `corrugated` from `_ASBESTOS_POSITIVE_RE` (use `wellasbest`, `welleternit`, `wellfaserzement`, `corrugated fibre/fiber-cement`, `berliner welle`). Move `Berliner Welle` from `TRGS519-SLATE` to `TRGS519-CORRUGATED`. Use `construction_year <= 1993` for the Oct 31, 1993 cutoff, and downgrade post-1994 fibre-cement hits unless unconfirmed roof age.
- **GitHub Context / Partial Overlap:** #51 covers the asbestos negation regex ('Eternit, kein Asbest') and missing fibre-cement trigger in ai_layer_bridge.py, not Wellblech false positives or Berliner Welle misclassification.

#### R48.2 `[P0-BLOCKER]` DIN EN 378 R290 regex safety-locks any benign mention of R290, ignores refrigerant type, and hardcodes flat 1 m zone *(Refrigerant Safety / DIN EN 378)*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:158-168, 1235-1319; site-visit-copilot/scripts/seed_d3_clickhouse.py:523-536`
- **Evidence:** rules_dag.py:158-163 `_R290_HAZARD_RE` matches bare `\br290\b`, `\bpropan\w*\b`, `\bschutzbereich\b`, and `\bdin\s*378\b`, and line 1243 triggers on `if "r290" in key_l and is_yes_value(f_val)`. Meanwhile `_eval_din378_r290` never checks `intake.hp_archetype_id` refrigerant, and both rules_dag.py:1311 and seed_d3_clickhouse.py:524,535 hardcode a flat `1 m` zone (`within 1 m`, `>=1 m`).
- **Impact:** Simply writing `"Customer wants R290 propane heat pump, Schutzbereich respected"` in `hp.outdoor_area_notes` or extracting `hp.r290_unit=True` fires a safety-locked CRITICAL `DIN378-R290-SCHUTZBEREICH` violation that AI can never clear! Conversely, selecting a non-R290 heat pump (`daikin_altherma_3_h_ht` R32) still triggers an R290 propane hazard. Hardcoding `1 m` also misstates DIN EN 378 / IEC 60335-2-40 / manufacturer rules: for 7–14 kW R290 monoblocks (0.7–1.5 kg charge), horizontal/downward protection zones reach 1–2 m+ depending on charge and mounting height.
- **Recommendation:** Require co-occurrence of an opening/drain/ignition hazard (`lightwell`, `cellar window`, `drain`, `ignition source`) rather than triggering on bare `r290`/`propane`/`schutzbereich`/`din 378`. Gate the rule on R290 refrigerant (skip for R32/R454C archetypes), and state charge-dependent `>=1–2 m (check manufacturer Schutzbereich diagram)` downward/horizontally.

#### R48.3 `[P1-HIGH]` TA Lärm in rules_dag.py contradicts d3_engine.py, ignores WR 35 dB(A) & HP archetype, and drops corner violations >=10 m *(Acoustics Physics / TA Lärm)*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:1166-1218; site-visit-copilot/app/pipeline/d3_engine.py:129-174, 531-555`
- **Evidence:** In rules_dag.py:1166-1218, `_eval_ta_laerm_rules` exits early on `if distance_m >= 10.0: return` (line 1167), hardcodes `lwa_night_db=DEFAULT_UNMITIGATED_LWA_NIGHT_DB` (59.0 dB, line 1182) ignoring `intake.hp_archetype_id`, evaluates only `DEFAULT_WA_NIGHT_LIMIT_DB` (40 dB), and sets `severity = "critical" if distance_m < 5.0 else "warning"` (line 1187) ignoring computed `margin_db`/`wr_compliant`.
- **Impact:** Direct contradiction between `d3_engine.py` and `rules_dag.py` plus missed violations: (1) At `r=10–12 m` in a `corner` (`K_0=9 dB`), `59 dB(A)` yields `37.0–35.4 dB(A)` — violating TA Lärm WR 35 dB(A) — yet `distance_m >= 10.0` silently drops it. (2) At `r=6 m` in a `corner`, `L_r = 41.5 dB(A)` violates BOTH WA (40 dB) and WR (35 dB), yet is downgraded to `"warning"` / `D3_SUPPOSITION`. (3) Selecting quiet `wolf_cha_07` (44 dB) at `7 m` passes `d3_engine.py` (+12.9 dB WR margin, no card) while `rules_dag.py` still emits a false-positive warning using 59 dB! Also omits TA Lärm tonal penalty `K_T` (+3/+6 dB) and 0.5 m open-window geometry.
- **Recommendation:** Resolve `lwa_night_db` from `intake.hp_archetype_id` (shared helper with `d3_engine.py`), remove the arbitrary `distance_m >= 10.0` cutoff, and drive flag emission and severity from actual computed `wa_compliant` / `wr_compliant` / `margin_db` (critical `HAZARD` when `wa_margin_db < 0` or `wr_margin_db < 0`).

#### R48.4 `[P1-HIGH]` Solarspitzengesetz (§9 EEG 2025) states wrong 7 kWp cap threshold (actual >2 kWp), leaks to HP-only visits, and has no DAG rule *(German Regulatory / §9 EEG 2025)*
- **Location:** `site-visit-copilot/scripts/seed_d3_clickhouse.py:403-430; site-visit-copilot/app/pipeline/d3_engine.py:355; site-visit-copilot/app/pipeline/rules_dag.py:537-584`
- **Evidence:** seed_d3_clickhouse.py:403-417 (`EEG9-SOLARSPITZEN`) sets `"rule_domain": "grid"` and instructs: `"Check whether PV system >=7 kWp or paired with smart energy management (HEMS) needs dynamic 60% feed-in limitation until iMSys + Steuerbox commissioning."` d3_engine.py:355 returns `True` for `domain == "grid"` regardless of scope. rules_dag.py:537-584 has no `_eval_eeg9_*` method.
- **Impact:** Under the Solarspitzengesetz (§9 Abs. 2 EEG, effective 25 Feb 2025), the 60% active feed-in cap until iMSys + Steuerbox commissioning applies to ALL new PV systems `> 2 kWp` (up to 100 kWp), NOT `>= 7 kWp` (7 kWp is the §29 MsbG mandatory iMSys rollout threshold). A 5–6.5 kWp PV system is still legally capped at 60%. Meanwhile, `rule_domain="grid"` causes this PV rule to fire on Heat-Pump-only visits, and `rules_dag.py` never deterministically flags `pv.desired_size_kwp > 2` at all.
- **Recommendation:** Fix the threshold wording to `> 2 kWp` for the 60% feed-in cap (noting `>= 7 kWp` separately for mandatory §29 MsbG iMSys rollout), change `rule_domain` to `"pv"`, and add a deterministic `_eval_eeg9_rules()` check in `rules_dag.py` when `ProjectScope.PV` is present and `pv.desired_size_kwp > 2`.

#### R48.5 `[P1-HIGH]` §14a EnWG misflags PV-only batteries, omits HP Heizstab power (<=4.2 kW), and misses Reonic apply_for_meter check *(German Regulatory / §14a EnWG)*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:1026-1124; site-visit-copilot/scripts/seed_d3_clickhouse.py:764-835; site-visit-copilot/app/contracts/canonical_keys.py:237`
- **Evidence:** rules_dag.py:1036-1038 unconditionally sets `has_controllable_scope = True` for `ProjectScope.BATTERY`, claiming it `"is subject to § 14a EnWG / BK6-22-300 (>4.2 kW)"` (line 1095). seed_d3_clickhouse.py:764-825 seeds 4 of 8 residential 7–10 kW HPs with `elec_max_kw <= 4.2` (`viessmann_vitocal_250a` 4.2, `bosch_compress_6800i_aw` 4.1, `buderus_logatherm_wlw186i` 4.1, `wolf_cha_07` 4.0). rules_dag.py:1076 reads non-canonical `meter_cabinet.free_slots` (aliased to `electrical.meter_cabinet_open_photo` in canonical_keys.py:237), never checks `hp_grid.apply_for_meter`, and line 1054 extracts any `kW` value (e.g. PV size) from `pv.other_customer_wishes`.
- **Impact:** Three §14a EnWG domain errors: (1) Home PV batteries without >4.2 kW AC *grid-charging* (`Netzbezugsleistung`) are NOT SteuVE under BK6-22-300. (2) Under BK6-22-300, heat pump electrical power MUST include the integrated electric backup heater (*Heizstab*, 6–9 kW) — real 7–10 kW monoblocks have 9–13 kW total electrical connection power, not 4.0–4.2 kW. (3) Module 2 requires a separate Zählpunkt (or Kaskadenmessung with PV), yet `rules_dag.py` ignores Reonic's own `hp_grid.apply_for_meter` field and queries a non-canonical key that resolves to `None`.
- **Recommendation:** Qualify `BATTERY` §14a checks on grid-charging power >4.2 kW; include Heizstab electrical power in `ref_hp_acoustic_archetypes.elec_max_kw` (or add a separate `backup_heater_kw` column); cross-check `grid.enwg_14a_module == "Module 2"` against `hp_grid.apply_for_meter == "No"`; and avoid matching PV kW/kWp strings in `pv.other_customer_wishes`.

#### R48.6 `[P1-HIGH]` Rule NA-5 marks HAK / House Connection Box photo N/A on Heat-Pump + Wallbox visits without PV *(Reonic Domain / CONTEXT.md §8)*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:670-677; site-visit-copilot/app/contracts/canonical_keys.py:68-70; CONTEXT.md:187`
- **Evidence:** rules_dag.py:670-677 marks every item with `meta.canonical_key.startswith(("pv.", "pv_grid.", ...))` as `not_applicable` whenever `ProjectScope.PV not in scope`. In canonical_keys.py:68-70, the HAK photo is `pv_grid.service_connection_box_photo` and meter swap is `pv_grid.meter_change_needed`. Meanwhile `HAK-35A-CAPACITY` (seed_d3_clickhouse.py:540-563) has zero deterministic evaluation in `rules_dag.py`.
- **Impact:** Directly contradicts `CONTEXT.md` §8 ("House connection box and main fuse: a heat pump plus a wallbox draw a lot of current. The main fuse rating matters"). On a Heat-Pump + Wallbox site visit (without PV), the copilot marks the HAK / main fuse photo and meter-change question as `NOT_APPLICABLE`, hiding one of the most critical electrical checks in Germany!
- **Recommendation:** Exempt `pv_grid.service_connection_box_photo` and `pv_grid.meter_change_needed` from PV-out-of-scope N/A suppression whenever `HEAT_PUMP` or `WALLBOX` is in `project_scope`, and add a deterministic `HAK-35A-CAPACITY` rule in `rules_dag.py` when `electrical.hak_fuse_amps <= 35` or illegible.

#### R48.7 `[P1-HIGH]` VDE-AR-N 4100 cites wrong section (§7.4 for SLS), omits mandatory ÜSS/SPD & 10/16 mm² SLS rules, and lacks regex negation guards *(Electrical Standards / VDE-AR-N 4100)*
- **Location:** `site-visit-copilot/scripts/seed_d3_clickhouse.py:201, 222-223, 259, 291; site-visit-copilot/app/pipeline/rules_dag.py:128-157, 895-1014`
- **Evidence:** (1) seed_d3_clickhouse.py:201 cites `VDE-AR-N 4100 §7.4` for SLS/screw fuses. (2) Neither seed_d3_clickhouse.py nor rules_dag.py has a rule for missing ÜSS / SPD (DIN VDE 0100-443 / 0100-534). (3) seed_d3_clickhouse.py:222 and rules_dag.py:943 prescribe `"35A/50A SLS"` without referencing 10 mm² vs 16 mm² wiring. (4) rules_dag.py:128-157 & 895-902 apply `_WOOD_BAKELITE_RE`, `_SCREW_FUSE_RE`, `_FERRARIS_RE`, `_APZ_MISSING_RE`, `_TNC_RE` across all electrical/building notes with ZERO negation guards.
- **Impact:** Multiple Elektromeister red flags: (1) VDE-AR-N 4100 Abschnitt 7.4 governs *Anordnung der Zählerschränke* (cabinet location/prohibited rooms), NOT SLS (which is Abschnitt 7.5; DIN/VDE also uses *Abschnitt*, never `§`). (2) A 2005 cabinet with an SLS but missing mandatory Type 1+2 SPD/ÜSS slips past completely. (3) Under VDE-AR-N 4100 Tabelle 7 (Dauerbetrieb for PV/HP/Wallbox), 10 mm² meter-field wiring is limited to 35 A SLS — installing a 50 A SLS without 16 mm² internal wiring is a code/thermal violation. (4) Writing `"No screw fuses, already converted from TN-C to TN-S"` in notes triggers safety-locked CRITICAL `VDE4100-SCREW-FUSE` and `VDE4100-TNC` hazards!
- **Recommendation:** Fix citation to `VDE-AR-N 4100 Abschnitt 7.5` (SLS) and `Abschnitt 7.2 / 6.2` (NAR/APZ/PEN) + `DIN VDE 0100-540`; add a dedicated `VDE0100-SPD-USS` rule (DIN VDE 0100-443/534); specify `35 A SLS (10 mm²) / 50 A SLS (only with 16 mm² Dauerbetrieb wiring)`; and add negation guards to all VDE regexes.

#### R48.8 `[P1-HIGH]` 9 major German cities mapped to wrong VNB grid operators with fabricated MaStR IDs labeled as exact BNetzA data *(German VNB / MaStR Reference Data)*
- **Location:** `site-visit-copilot/scripts/seed_d3_clickhouse.py:976-1421; site-visit-copilot/app/pipeline/d3_engine.py:682`
- **Evidence:** seed_d3_clickhouse.py:1262-1420 maps 30159 Hannover -> `Avacon`, 01067 Dresden -> `MITNETZ STROM`, 04109 Leipzig -> `MITNETZ STROM`, 44135 Dortmund -> `Westnetz`, 79098 Freiburg -> `Netze BW`, 76133 Karlsruhe -> `Netze BW`, 65183 Wiesbaden -> `Syna`, 14467 Potsdam -> `E.DIS`, 93047 Regensburg -> `Bayernwerk Netz`. Lines 980-1168 use synthetic/unverified `vnb_mastr_id` values (including `SNB931245678901`), yet d3_engine.py:682 labels them `prior_source="bnetza_mastr_exact_5digit"`.
- **Impact:** If a Reonic judge or installer enters any of those 9 major German cities during the live demo, the copilot confidently displays the WRONG grid operator (actual municipal VNBs: enercity Netz, SachsenNetze, Netz Leipzig, DONETZ, badenovaNETZE, SW Karlsruhe Netzservice, ESWE/Mainzer Netze, NGP Potsdam, Regensburg Netz) and fabricates a `"bnetza_mastr_exact_5digit"` provenance badge backed by placeholder SNB IDs — severely damaging trust.
- **Recommendation:** Replace the misattributed city VNBs with their real municipal DSOs and real MaStR `SNB` IDs (or run `--fetch-mastr` against the live BNetzA MaStR API for all 29 priority PLZs), and label hand-seeded fallback data transparently as `seeded_vnb_approximation` rather than `bnetza_mastr_exact_5digit`.

#### R48.9 `[P2-MEDIUM]` KfW 458 subsidy credit (-15k to -9k EUR) is silently clamped to €0–€0 and omits the 5% R290 Effizienzbonus *(German Subsidies / KfW 458)*
- **Location:** `site-visit-copilot/scripts/seed_d3_clickhouse.py:687-710; site-visit-copilot/app/pipeline/d3_engine.py:487-488`
- **Evidence:** seed_d3_clickhouse.py:693-694 sets `"cost_delta_eur_min": -15000, "cost_delta_eur_max": -9000` on `KFW458-UMFELD`. d3_engine.py:487-488 clamps `cost_min = max(0, int(rule.get("cost_delta_eur_min", 0)))` and `cost_max = max(cost_min, int(rule.get("cost_delta_eur_max", cost_min)))` (enforced by `D3InsightCard` `ge=0` in ui_views.py:142-143). Line 708 omits the 5% natural-refrigerant Effizienzbonus and €30k eligible-cost cap.
- **Impact:** The KfW 458 subsidy credit (`-€15,000` to `-€9,000`) is silently crushed to `€0–€0` on the rendered insight card! Additionally, overlooking the +5% KfW 458 Effizienzbonus for natural refrigerants (R290) misses a key German sales argument when 6 of 8 seeded heat pumps are R290.
- **Recommendation:** Support signed `cost_delta_eur_min/max` (or a dedicated `subsidy_credit_eur_min/max` field) so KfW 458 displays as `-€9,000 to -€15,000` (up to €21,000 = 70% of €30,000 cap for 1st WE), and note the +5% R290 Effizienzbonus alongside the 30% base + 20% Klimageschwindigkeitsbonus + 30% Einkommensbonus (capped at 70%).

#### R48.10 `[P2-MEDIUM]` Routine metering flags (Ferraris/APZ) misclassified as safety HAZARDs; Stiebel Eltron WPL-A refrigerant is stale *(Domain Triage & Hardware Catalog)*
- **Location:** `site-visit-copilot/app/pipeline/rules_dag.py:951-991; site-visit-copilot/scripts/seed_d3_clickhouse.py:788-796`
- **Evidence:** rules_dag.py:958 (`VDE4100-FERRARIS`) and line 979 (`VDE4100-APZ-RFZ`) emit `reason=ReviewReason.HAZARD`. seed_d3_clickhouse.py:788-796 lists `stiebel_eltron_wpl_a` (`WPL-A`) with `"refrigerant": "R454C"`, and line 536 recommends `R32/R454C` as fallback without distinguishing older WPL-A *Premium* (R454C) from current WPL-A *Plus/Trend* (R290).
- **Impact:** Tagging a routine Ferraris meter swap (MsbG) or missing APZ compartment as a safety `HAZARD` dilutes genuine stop-work hazards (asbestos, exposed live busbars, R290 explosion risk) in the planner queue. Listing generic `Stiebel Eltron WPL-A` as `R454C` is stale — Stiebel Eltron's current WPL-A Plus/Trend flagship series is R290, while R454C was the older WPL-A Premium generation.
- **Recommendation:** Classify `VDE4100-FERRARIS` and `VDE4100-APZ-RFZ` under a non-safety compliance/metering review reason (e.g. `D3_SUPPOSITION` or `COMPLIANCE_UPGRADE`), and clarify the Stiebel Eltron archetype as `WPL-A 07/10 HK 230 Premium (R454C)` or update to `WPL-A Plus (R290)`.

---

### R49 — Roast 49: README, Docs & Claims Fact-Check (`4/10`)

**Summary Roast:** The actual Python backend is impressively engineered (241 tests, 0 ruff SAST findings, real Reonic UUID compilation, real ClickHouse CTE + circuit breaker), which makes the documentation mess doubly painful. Your docs read like four different hackathons stapled together: README.md ships a broken Quickstart command (`--mock` crashes argparse immediately), omits the mandatory 'Known Limitations' section required by CONTEXT.md §11, and brags about a Fernet-encrypted 0o600 LLM cache whose encryption functions are uncalled dead code while 77 plaintext JSON files sit in cache/gemini/. Meanwhile, docs/API.md describes a nonexistent server (`GET /api/visits/{id}`, `fill.py`), docs/DEMO.md and docs/PITCH_LOOM_SCRIPT.md pitch phantom SwiftUI/Gradium/Modular-Checklist features and 5 eval visits when only 2 exist, HACKATHON_WINNING_DEMO_PLAYBOOK.md invents Gemini 4 Hydrogen/Carbon and 84k ClickHouse rows, and the React backoffice touted as wired to FastAPI is 99% hardcoded mock state. Clean up the docs ruthlessly before submission or judges will mistake real engineering for vaporware.

**Verified Strengths:**
- Backend code hygiene claims are verified: 'ruff check .' (with Bandit S rules) passes with 0 findings, 'uv lock --check' passes cleanly with google-genai 3.6.1 locked, and pytest actually collects 241 tests (exceeding the README's '170+ tests').
- Reonic checklist schema claims in README.md §1 (4 Blocks, 9 Segments, 76 Items, 18 ImagePart slots, 7 Signature items, 8 exact B2<->B3 duplicate pairs, 62 strict UUID answers in ReonicStrictExport) match both app/mappings/reonic_h360_offer_en.json and the real data_reonic_big_hack/checklist.example.en.json.
- ClickHouse dataset & hardening claims in README.md §2 & §4 are largely real: 19 VNB TAB profiles, 22 statutory DE rules, 53 KB fallback_demo_plzs.json, single-CTE parameterized SQL ({param:Type}), 15s circuit breaker, Pillow EXIF GPS stripping (orchestrator.py:221), and strict magic-byte upload sniffing (security.py:185) are all genuinely implemented.

#### R49.3 `[P0-BLOCKER]` README Quickstart eval command (--mock) crashes immediately with unrecognized argument error *(Broken Quickstart Command)*
- **Location:** `site-visit-copilot/README.md:71,153,168,180 vs site-visit-copilot/app/pipeline/eval.py:1219-1270 & pyproject.toml:4,9`
- **Evidence:** README.md:180 instructs 'uv run python -m app.pipeline.eval --mock'. In app/pipeline/eval.py:1219-1270, _build_arg_parser() accepts only --fixtures-dir, --gold-file, --write-clickhouse, --reonic-drop, --images-dir, --limit-photos, --suite-id, and --output-json — there is NO --mock flag (mock mode uses env var MOCK_GEMINI=1 at L125-129). Also README.md:168 uses POSIX-only 'VITE_API_URL=http://127.0.0.1:8000 npm run dev' (fails in Windows PowerShell/CMD), README.md:153 says Python 3.13 vs pyproject.toml:4 '>=3.12', and README.md:71 says 'google-genai >= 3.6.1' vs pyproject.toml:9 '>=3.2' (only uv.lock pins 3.6.1).
- **Impact:** Any judge copy-pasting step 3 of the README Quickstart immediately hits an argparse crash ('error: unrecognized arguments: --mock') before seeing any eval output.
- **Recommendation:** Fix README.md:180 to 'MOCK_GEMINI=1 uv run python -m app.pipeline.eval' (plus PowerShell equivalent '$env:MOCK_GEMINI="1"; ...') or add a real --mock flag in eval.py. Align VITE_API_URL Windows/POSIX syntax and pyproject.toml version strings.

#### R49.4 `[P0-BLOCKER]` DEMO.md, PITCH_LOOM_SCRIPT.md, and Playbook describe phantom SwiftUI/Gradium/Modular-Checklist/84k-row/Hydrogen architectures that do not exist in code *(Cross-Doc Contradictions & Phantom Features)*
- **Location:** `site-visit-copilot/docs/DEMO.md:31-80, site-visit-copilot/docs/PITCH_LOOM_SCRIPT.md:18-56, HACKATHON_WINNING_DEMO_PLAYBOOK.md:59-71`
- **Evidence:** Four docs contradict README.md and the actual codebase: (1) docs/DEMO.md:31-56,80 pitches a SwiftUI iOS app + Gradium STT/TTS, neither of which exists in the repo (live-copilot/ is a Gemini Live WebRTC PWA; 'Gradium' only appears as enum literals in common.py:87/d2_ingest.py:80 and static strings in demoVisits.ts:775/CopilotBar.tsx:228). (2) docs/PITCH_LOOM_SCRIPT.md:28-30,52-54 pitches 'Active Modular Checklists (Triggered by DB Flags)' unlocking an 'Asbestos Roof Check' module and a fill.py grounding check — neither exists in app/ or backoffice/. (3) HACKATHON_WINNING_DEMO_PLAYBOOK.md:59,68-71 invents models ('Gemini 4 Hydrogen', 'Carbon'), non-existent files ('/db/schema.sql', '.aikido.yaml'), non-existent UI ('[Aikido: 0 Findings]' pill, 'Sync to Reonic OS (REST API v3)'), and '50k–250k / 84k regional visits scanned' when seed_d3_clickhouse.py seeds 0 visit_events rows and only 3 eval_runs + 6 decision_outcomes.
- **Impact:** Triggers immediate 'vaporware' distrust if a technical judge opens docs/DEMO.md, docs/PITCH_LOOM_SCRIPT.md, or the Playbook and compares them to the actual code.
- **Recommendation:** Archive or clearly mark DEMO.md, PITCH_LOOM_SCRIPT.md, and HACKATHON_WINNING_DEMO_PLAYBOOK.md as legacy/superseded planning drafts, or rewrite them to match the actual D3Engine + gemini-decision-1 + live-copilot (Gemini Live) + ClickHouse pipeline.
- **GitHub Context / Partial Overlap:** SwiftUI iOS app IS implemented in open PR #35 (feat/ios-site-visit-app) and Gradium voice backend exists on unmerged branch origin/p-06-gradium-voice; however, the DB-triggered Modular Checklist engine, 84k-row, Hydrogen claims, and cross-doc contradictions in DEMO.md/PITCH_LOOM_SCRIPT.md/Playbook remain genuinely phantom and net-new.

#### R49.5 `[P1-HIGH]` docs/API.md is completely obsolete and contradicts app/api/routes.py on routes, payloads, and source-of-truth models *(Obsolete API Documentation)*
- **Location:** `site-visit-copilot/docs/API.md:1-41 vs site-visit-copilot/app/api/routes.py:341-479 & app/models.py`
- **Evidence:** docs/API.md:3 claims 'Source of truth in code: app/models.py (Pydantic). This file and the code only change in the same commit.' In reality, app/api/routes.py imports zero symbols from app/models.py (actual contracts live in app/contracts/). docs/API.md:10 documents POST /api/visits as multipart photos[] + transcript -> {visit_id}, whereas routes.py:341-350 takes JSON D1Intake and returns ChecklistYView (201). docs/API.md:11 documents GET /api/visits/{id} (returns 404; actual route is GET /api/visits/{visit_id}/checklist-y at routes.py:475). docs/API.md:41 cites fill.py, which does not exist.
- **Impact:** Anyone auditing the API contract via docs/API.md sees completely broken routes, wrong request/response shapes, and a nonexistent module, undermining confidence in contract discipline.
- **Recommendation:** Replace docs/API.md with the actual v1.0 contract from app/api/routes.py and app/contracts/ (or point directly to OpenAPI /docs and remove stale Result/fill.py/models.py references).

#### R49.6 `[P1-HIGH]` README.md §6 omits 2 active endpoints (/photos/batch and /live-bundle), and routes.py comments miscount routes (15 vs 19) *(Incomplete Endpoint Reference)*
- **Location:** `site-visit-copilot/README.md:125-146 vs site-visit-copilot/app/api/routes.py:1,318,391-425,455-473,620`
- **Evidence:** app/api/routes.py defines 19 @router endpoints, while README.md:125-146 documents only 17. Missing from README: (1) POST /api/visits/{visit_id}/photos/batch (routes.py:391-425, parallel batch photo upload up to 30 files) and (2) POST /api/visits/{visit_id}/live-bundle (routes.py:455-473, the bridge endpoint ingesting live-copilot Vision Duo sessions). Additionally, routes.py:1 docstring claims '11 MVP Core + 4 Bonus routes' (15), L318 says '11 Routes', and L620 says '4 Routes' (5 actually follow).
- **Impact:** Hides the exact live-copilot integration endpoint (/live-bundle) and batch photo endpoint from judges reviewing README.md §6.
- **Recommendation:** Add POST /api/visits/{id}/photos/batch and POST /api/visits/{id}/live-bundle to the README.md §6 route table and update the stale route counts in app/api/routes.py comments.
- **GitHub Context / Partial Overlap:** /photos/batch and /live-bundle currently exist only in the local uncommitted diff (not yet on origin/main d176b59), while routes.py comments already miscount endpoints on origin/main.

#### R49.7 `[P1-HIGH]` Docs repeatedly claim 5 synthetic test visits (incl. dark-basement & listed-neighbour), but only 2 exist in eval/visits/ and 2 in fixtures/visits/ *(Inflated Evaluation Claims)*
- **Location:** `site-visit-copilot/docs/DEMO.md:61-69, docs/PITCH_LOOM_SCRIPT.md:38, HACKATHON_WINNING_DEMO_PLAYBOOK.md:94 vs eval/visits/ & fixtures/visits/`
- **Evidence:** docs/DEMO.md:39,61-69, docs/PITCH_LOOM_SCRIPT.md:38,55, and HACKATHON_WINNING_DEMO_PLAYBOOK.md:59,94 all claim a 5-visit synthetic test suite in eval/visits/ (demo-lindenweg, new-build-clean, dark-basement, missing-photos, listed-neighbour). Inspecting the workspace shows eval/visits/ contains only 2 folders (demo-lindenweg and new-build-clean) — dark-basement, missing-photos, and listed-neighbour do not exist. Likewise, app.pipeline.eval defaults to fixtures/visits/ (eval.py:1226), which also contains only 2 golden visits (01_old_house_hazards and 02_modern_clean_baseline).
- **Impact:** Claiming 5 synthetic test visits (specifically touting failure-mode suites like dark-basement and listed-neighbour) when only 2 exist looks like padded metrics during code inspection.
- **Recommendation:** Reconcile all docs to accurately report the 2 golden visits in fixtures/visits/ + 32-fact gold_calibration.json + 3 Reonic transcripts (and the 2 photo visits in eval/visits/), or actually add the 3 missing eval fixtures before pitching '5 test visits'.
- **GitHub Context / Partial Overlap:** #10 (P-09, status:in-progress) is the plan issue to build 5 synthetic visits, whereas this finding flags pitch/demo docs falsely presenting all 5 as already built and benchmarked.

#### R49.8 `[P1-HIGH]` README implies live backoffice-to-backend integration via VITE_API_URL, but backoffice is 99% hardcoded demo state with only PATCH /items wired *(Misleading Frontend Integration Claim)*
- **Location:** `site-visit-copilot/README.md:167-168 vs site-visit-copilot/backoffice/src/lib/api.ts:1-74 & backoffice/src/App.tsx:41,82-120`
- **Evidence:** README.md:167-168 tells users to point backoffice at the live FastAPI server via VITE_API_URL=http://127.0.0.1:8000. Across all of backoffice/src/, VITE_API_URL is used in exactly one function: syncItemPatch() (backoffice/src/lib/api.ts:11-37, PATCH /api/visits/{visitId}/items/{itemId}). App.tsx:41 always initializes from hardcoded INITIAL_VISITS (demoVisits.ts) and fakes pipeline reruns with window.setTimeout (App.tsx:96-120); it never calls GET /api/visits, /checklist-y, /events (SSE), PATCH /flags, /eval, or /export/reonic. Furthermore, buildReonicExportPayload() (api.ts:39-73) emits a non-strict custom payload with order_number/flags/evidence rather than ReonicStrictExport.
- **Impact:** A judge running Quickstart steps 1 & 2 expects live FastAPI/ClickHouse/Gemini updates in the React UI, but gets static hardcoded demo visits and a non-strict export payload.
- **Recommendation:** Explicitly document in README.md §7 and Known Limitations that backoffice/ currently runs in standalone seeded-UI mode with only PATCH /items/{id} wired to FastAPI, or wire GET /visits, /checklist-y, SSE, and /export/reonic.

#### R49.9 `[P2-MEDIUM]` Undocumented/drifting Gemini model names across repos, nonexistent ReviewReason.PHOTO_QUALITY, and assumed cost constant presented as live benchmark *(Model Registry, Contract & Benchmark Inaccuracies)*
- **Location:** `site-visit-copilot/README.md:38,78-91,191 vs app/config.py:84-88, app/contracts/common.py:21-31, app/pipeline/adjudicator.py:74, app/pipeline/eval.py:1036, live-copilot/README.md:3-8`
- **Evidence:** (1) Model drift: README.md:191 lists only gemini-decision-1 & gemini-3.8-flash, omitting MODEL_OCR/MODEL_VISION='gemini-4-neon' actively called by validate.py:15,141 and ai_layer_bridge.py:23,562, and MODEL_LIVE='gemini-3.8-live' (config.py:84-88), while live-copilot/README.md:3-8 uses gemini-3.1-flash-live-preview & gemini-2.5-flash. None of the READMEs warn external judges that gemini-decision-1 / gemini-3.8-flash / gemini-4-neon are private Tier-3 hackathon codenames requiring MOCK_GEMINI=1 without hackathon credentials. (2) README.md:38 lists ReviewReason 'PHOTO_QUALITY', which does not exist in app/contracts/common.py:21-31 (actual enum has RETAKE_RECOMMENDED, DOOR_CLOSED, D3_SUPPOSITION, POST_EDIT_EVIDENCE_CONFLICT). (3) README.md:91 claims '~\$0.00033 / photo' under 'Live Verified Benchmark (python -m app.pipeline.eval)', but eval.py:1036 hardcodes cost_usd=0.0 and \$0.00033 comes solely from an assumed constant DECISION1_USD_PER_1K_INPUT_TOKENS=0.0001 in adjudicator.py:74.
- **Impact:** Technical judges verifying model IDs, enum contracts, and benchmark math will catch undocumented private model codenames, a nonexistent enum value, and an assumed cost constant presented as a live measurement.
- **Recommendation:** Add a unified Model Matrix table in README.md covering all active models across site-visit-copilot and live-copilot (noting Tier-3 hackathon access + MOCK_GEMINI=1 fallback), replace PHOTO_QUALITY with the real ReviewReason enum values, and label \$0.00033/photo explicitly as an estimate at \$0.0001/1k assumed pricing.

#### R49.10 `[P2-MEDIUM]` ClickHouse table count & unused SummingMergeTree MV read path in README, plus 8-vs-9 B2<->B3 contradiction and stale test count *(ClickHouse Schema & Domain Count Contradictions)*
- **Location:** `site-visit-copilot/README.md:37,47-60,176 vs scripts/seed_d3_clickhouse.py:1816-2094, app/adapters/clickhouse_store.py:240-270, REONIC_GROUND_TRUTH.md:53,56`
- **Evidence:** (1) README.md:47 headlines '7 Primary-Key Sorted MergeTree Tables + 3 Live Materialized Views', whereas scripts/seed_d3_clickhouse.py:1816-2094 actually creates 14 tables (7 ref_* + 4 operational event tables + 3 MV backing state tables) + 3 MVs. More importantly, README.md:58 implies mv_regional_risk_posterior (SummingMergeTree) powers live D3 posteriors, yet _SQL_D3_CONTEXT_SINGLE_CTE in app/adapters/clickhouse_store.py:240-270 never queries regional_risk_posterior/mv_regional_risk_posterior — it scans visit_events directly with argMax(confirmed, (event_ts, event_id)). (2) B2<->B3 duplicate count contradicts across docs: REONIC_GROUND_TRUTH.md:53,56 claims 9 shared fields (incorrectly including Block 3's 'Apply for a meter?'), whereas README.md:37, CHRIS_FIXTURE_HANDOFF.md:124, app/mappings/reonic_h360_offer_en.json:16-34, and the actual Reonic checklist.example.en.json confirm exactly 8 duplicate pairs. (3) README.md:176 states '170+ tests', underselling the 241 tests currently collected by pytest.
- **Impact:** ClickHouse judges reading the SQL in clickhouse_store.py will spot that the advertised SummingMergeTree MV isn't used on the D3 read path, and Reonic domain reviewers will see conflicting 8 vs 9 B2<->B3 counts across root docs.
- **Recommendation:** Fix README.md §2 to state '7 reference + 4 event + 3 MV state tables (14 total) + 3 MVs' and explain honestly why D3 reads argMax over visit_events (for idempotent vote-flipping). Fix REONIC_GROUND_TRUTH.md:53,56 from 9 to 8 B2<->B3 pairs, and update README test count to 241 tests.

---

### R50 — Roast 50: Final Hackathon Judge Assessment (`6.5/10`)

**Summary Roast:** UNFILTERED LEAD JUDGE VERDICT (6.5/10 right now; 9.5/10 ceiling if fixed before 14:00 submission): You built an undisputed 1st-place, staff-engineer-grade backend (ClickHouse D3 single-CTE + live Empirical-Bayes flywheel, `gemini-decision-1` zero-output-token adjudication, real Reonic UUID schema compilation & strict export, real Gemini Vision bbox/Laplacian photo pipeline, plus an awesome Gemini Live WebRTC field copilot in `live-copilot/`) — AND THEN YOU HID ALL OF IT BEHIND A 100% HARDCODED POTEMKIN-VILLAGE REACT UI! Because `CONTEXT.md §9` explicitly says "We judge what we see," right now a 5-minute demo in `backoffice/` fails Minimum Goals 1–4 end-to-end (local `URL.createObjectURL` fake photo upload, `setTimeout` fake pipeline, silently 404ing `syncItemPatch` on slug vs UUID mismatch, fake slug JSON export, and a "ClickHouse `eval_runs`" modal displaying fabricated numbers for 3 test visits that don't exist on disk). Meanwhile `live-copilot/` isn't even inside the submitted GitHub repo, `aikido-zen` isn't in `pyproject.toml`, `README.md` has zero Known Limitations and a broken `--mock` Quickstart command, and there is no pitch deck. Stop adding features immediately: spend the remaining hours wiring `backoffice/` to your real FastAPI + ClickHouse + Gemini backend, folding `live-copilot/` cleanly into the repo/demo, removing the 3 fictional eval rows, adding Known Limitations + pitch deck, and you go from "risky mock-UI trap" to an undisputed 1st-place sweep across Reonic, ClickHouse, and Gemini.

**Verified Strengths:**
- Backend engineering depth is genuinely 1st-place caliber: real Reonic schema compilation (4 blocks, 9 segments, 76 items, 18 ImagePart UUID slots, 7 never-auto-signed Signature items, backward-scoped ConditionalAction DAG, 8 Block 2 <-> Block 3 duplicate pairs) plus zero-leakage `ReonicStrictExport` (`app/pipeline/checklist_compiler.py`, `orchestrator.py`).
- Real end-to-end backend loop works over HTTP (`scripts/e2e_check.py`): multipart photo upload -> magic-byte check & EXIF GPS stripping -> Gemini Vision extraction with bounding boxes & pure-NumPy Laplacian sharpness (`ai_layer_bridge.py`, `validate.py`) -> deterministic German statutory rules (`VDE-AR-N 4100`, `TRGS 519`, `TA Lärm`) -> `gemini-decision-1` batched adjudication -> optimistic-locked human correction (`409 REVISION_CONFLICT`, cross-block duplicate mirroring) -> live SSE emission.
- Best-in-class ClickHouse showcase in the backend (`app/adapters/clickhouse_store.py`, `d3_engine.py`): single-CTE parameterized SQL joining Destatis Zensus 2022 1 km INSPIRE grid (with pure-Python EPSG:3035 LAEA math), BNetzA MaStR, IWU TABULA priors, 19 VNB TAB profiles, live Empirical-Bayes flywheel (`mv_regional_risk_posterior`), 10-bin ECE calibration (`mv_decision_calibration`), half-open circuit breaker, and offline JSON seed fallback.
- Strong Gemini technical depth: strict local `v1beta` `decisions.create` wire-schema validation for `gemini-decision-1` zero-output-token batched scoring (`app/clients/gemini.py`), plus `live-copilot/`'s genuine multimodal WebRTC Gemini Live pipeline with adaptive motion/speech `VideoGate`, camera-state honesty, and rolling-window sharp-frame capture.
- Serious privacy & security fundamentals (`app/security.py`, `.github/workflows/security.yml`): `.env` properly gitignored, `data_reonic_big_hack/` and `Hackathon Images/` kept outside git, SHA-256 verified custom synthetic test photos in `eval/visits/`, 100% parameterized ClickHouse SQL, magic-byte upload guards, EXIF GPS stripping, PII-redacted audit logs, and `ruff S` + `pip-audit` CI gate.

#### R50.1 `[P0-BLOCKER]` Split-Brain Demo: Backoffice UI Is 100% Hardcoded Mock Data Disconnected From the Real Backend *(minimum-goals-e2e-disconnect)*
- **Location:** `site-visit-copilot/backoffice/src/App.tsx:41-123,399-520,718-730`
- **Evidence:** backoffice/src/App.tsx:41 initializes state from hardcoded INITIAL_VISITS (`cloneInitialVisits`). `handleUploadLocalPhoto(file)` (App.tsx:485-520) only calls `URL.createObjectURL(file)` and pushes a local object with hardcoded `slotId: 'slot_basement'`, `quality: { ok: true, issues: [] }`, `linkedItemIds: []` — never calling `POST /api/visits/{id}/photos`. `handleSimulateHakPhoto` (App.tsx:399-483) and `triggerIncrementalPipeline` (App.tsx:82-123) fake pipeline progress via `window.setTimeout(..., 450/1050)` and inject hardcoded `DEFERRED_HAK_PHOTO` (`3×63 A`). Across the entire `backoffice/src/`, grep confirms ZERO calls to `GET /api/visits`, `GET /api/visits/{id}/checklist-y`, `POST /api/visits/{id}/photos`, `PATCH /api/visits/{id}/flags/{flag_id}`, `EventSource(/api/visits/{id}/events)`, `GET /api/visits/{id}/export/reonic`, or `GET /api/eval`.
- **Impact:** Fails Minimum Goals 1–4 in the live UI demo (`CONTEXT.md §7, §9`: "We judge what we see"). If a judge opens DevTools Network tab or asks to upload a new photo on stage, zero vision classification, slot sorting, or checklist re-projection happens — making a genuinely strong FastAPI backend look like smoke-and-mirrors vaporware.
- **Recommendation:** Wire `backoffice/` to the real FastAPI endpoints before pitching: fetch visits (`GET /api/visits`), load `ChecklistYView` (`GET /api/visits/{id}/checklist-y`), upload real photos via `POST /api/visits/{id}/photos`, subscribe to SSE (`GET /api/visits/{id}/events`), resolve flags via `PATCH /api/visits/{id}/flags/{flag_id}`, and download real `GET /api/visits/{id}/export/reonic`. Keep mock mode strictly behind an explicit `?demo=offline` fallback flag.

#### R50.2 `[P0-BLOCKER]` Only Frontend API Call (`syncItemPatch`) Silently 404s on Visit/UUID Mismatch; UI Export Bypasses Strict Reonic UUIDs *(contract-mismatch-silent-failure)*
- **Location:** `site-visit-copilot/backoffice/src/lib/api.ts:11-74; app/pipeline/orchestrator.py:920-1009`
- **Evidence:** backoffice/src/lib/api.ts:11-37 (`syncItemPatch`) is the ONLY `fetch()` call in the entire frontend, invoked fire-and-forget via `void syncItemPatch(visit.id, itemId, value)` (`App.tsx:302, 342`). It sends `visitId='demo-lindenweg'` and slug `itemId='hot_water_supply'` (`App.tsx:393`, `demoVisits.ts:49`), whereas `orchestrator.py:920-935` (`build_backoffice_compat_patch`) resolves visits from `data/visits/` (currently empty) and matches `item_id` against verbatim Reonic UUIDs in `state.compiled.items_by_id`, raising `ItemNotFoundError` (HTTP 404). Meanwhile `handleExportJson()` (`App.tsx:718-730`, `api.ts:39-74`) exports fake slug keys locally instead of calling `GET /api/visits/{id}/export/reonic`.
- **Impact:** Even when following `README.md:168` (`VITE_API_URL=http://127.0.0.1:8000 npm run dev`), every human refinement PATCH silently 404s in the background and UI JSON export breaks the advertised "zero-leakage Reonic Strict Export using real Reonic UUIDs" (`README.md:3, 86`).
- **Recommendation:** Seed a real persisted visit in `VisitPipeline` on startup (or create via `POST /api/visits`), render actual Reonic item UUIDs from `ChecklistYView`, await `PATCH /api/visits/{id}/items/{item_id}` with `expected_item_revision` + `Idempotency-Key`, handle `409 REVISION_CONFLICT`, and wire Export JSON directly to `GET /api/visits/{id}/export/reonic`.
- **GitHub Context / Partial Overlap:** The fire-and-forget ignored sync failure at App.tsx:302,342 is noted in #51, but the visit-ID/UUID mismatch causing 404s and UI export bypassing /export/reonic are net-new.

#### R50.3 `[P0-BLOCKER]` "ClickHouse `eval_runs`" UI Scorecard Displays Hardcoded Metrics for 3 Non-Existent Test Visits *(partner-tech-integrity-clickhouse)*
- **Location:** `site-visit-copilot/backoffice/src/components/BackofficeModals.tsx:315-434; backoffice/src/data/demoVisits.ts:1409-1456`
- **Evidence:** `BackofficeModals.tsx:345-351` displays "Eval-Scorecard · 5 synthetische Test-Besuche" and "ClickHouse `eval_runs` · Transparente Qualitätsmessung inkl. Schwächen", yet renders static `EVAL_BENCHMARK_METRICS` from `backoffice/src/data/demoVisits.ts:1409-1456` without calling `GET /api/eval` (`routes.py:660-671`). Worse, 3 of the 5 displayed test visits (`dark-basement`, `missing-photos`, `listed-neighbour`) do not exist anywhere on disk — `fixtures/visits/` only contains 2 visits (`01_old_house_hazards`, `02_modern_clean_baseline`) and `eval/visits/` only contains 2 visits (`demo-lindenweg`, `new-build-clean`).
- **Impact:** Severe credibility killer for both the Reonic Track ("How you know it works: your own test cases", `CONTEXT.md §9`) and the ClickHouse partner prize. If a judge inspects `GET /api/eval` or asks to see `dark-basement` or `listed-neighbour`, hardcoded fabricated numbers under a "ClickHouse `eval_runs`" label will tank trust immediately.
- **Recommendation:** Fetch `EvalScorecardModal` data live from `GET /api/eval` (ClickHouse `mv_eval_leaderboard` + 10-bin ECE `mv_decision_calibration`), and either actually create & run the 3 missing synthetic test visits (`dark-basement`, `missing-photos`, `listed-neighbour`) in `fixtures/visits/` / `eval/visits/` or show only the real visits that exist and pass.

#### R50.4 `[P0-BLOCKER]` Orphaned `live-copilot/` Is Outside the Submitted Git Repo and Unwired From `/api/visits/{id}/live-bundle` *(repo-fragmentation-live-copilot)*
- **Location:** `live-copilot/README.md:1-45; live-copilot/reonic_copilot/client/app.js:352-360; site-visit-copilot/app/main.py:41-50`
- **Evidence:** `BBH/live-copilot/` (Gemini Live `gemini-3.1-flash-live-preview` WebRTC voice/video copilot) is NOT inside the `site-visit-copilot` git repository (`live-copilot NOT a git repo`; remote `github.com/YockerFX/site-visit-copilot.git` contains zero `live-copilot/` files). `app/main.py:20-53` never mounts `create_reonic_copilot_router`, `site-visit-copilot/README.md` never mentions `live-copilot`, and `live-copilot/reonic_copilot/client/app.js:352-355` only copies the session bundle to the clipboard (`navigator.clipboard.writeText`) instead of POSTing to `POST /api/visits/{id}/live-bundle` (`routes.py:455-472`). Meanwhile `routes.py:318` explicitly has zero STT/TTS endpoints and `VoiceNotePayload` (`d2_ingest.py:86-94`) only accepts pre-transcribed text.
- **Impact:** Judges reviewing the submitted GitHub repo will never see the live camera/voice copilot at all — losing both the strongest "Voice notes on site" stretch goal (`CONTEXT.md §7`) and a flagship "Best Use of Gemini" Live API differentiator (`CONTEXT.md §10`). Even locally, field capture requires manual clipboard copy-paste into the backend.
- **Recommendation:** Vendor/merge `live-copilot/` into the submitted `site-visit-copilot` repo (or link a clean public repo in `README.md`), add a one-click "Send to Backoffice" button in `live-copilot/reonic_copilot/client/app.js` that POSTs directly to `POST /api/visits/{visit_id}/live-bundle`, and document the unified Gemini stack across Live + Decision-1 + Vision.

#### R50.5 `[P1-HIGH]` Submission Gaps: Missing Pitch Deck, Missing README "Known Limitations", Unlinked Demo Videos, and Broken Quickstart Command *(submission-package-readiness)*
- **Location:** `site-visit-copilot/README.md:151-181; app/pipeline/eval.py:1219-1270`
- **Evidence:** `CONTEXT.md §11` requires: (1) working demo + fallback recording, (2) GitHub README with setup, pipeline design, AND **known limitations**, and (3) a **short pitch deck** (problem, solution, how you tested it, value for installers). Grep of `site-visit-copilot/README.md` for `limitation|known|fail|caveat|deck|slide` returns 0 matches; no `.pptx` or pitch deck PDF exists anywhere in `BBH/` or `site-visit-copilot/`; the 5 recorded `.mp4` videos sit outside the repo at `BBH/*.mp4` and are not linked in `README.md`. Furthermore, `README.md:180` instructs judges to run `uv run python -m app.pipeline.eval --mock`, which immediately crashes because `_build_arg_parser()` (`app/pipeline/eval.py:1219-1270`) defines no `--mock` flag.
- **Impact:** Direct rubric deductions on submission completeness (`§11`) and technical honesty (`§9`: "where it still fails"). A judge cloning the repo and copy-pasting the Quickstart eval command hits an immediate CLI error.
- **Recommendation:** Add a candid "Known Limitations & Failure Modes" section to `README.md` (covering wide-angle distance estimation, dark/blurry photos, closed meter doors, unintegrated SMS/email), fix line 180 to `MOCK_GEMINI=1 uv run python -m app.pipeline.eval`, link the fallback demo recording URL, and finalize + export the short pitch deck PDF/slides.
- **GitHub Context / Partial Overlap:** Missing pitch deck, Known Limitations section, and demo videos are tracked by #12, while the broken 'eval --mock' quickstart command in README.md:180 is net-new (also in R49.3).

#### R50.6 `[P1-HIGH]` Aikido Zen Runtime Protection Is a Silent No-Op (`aikido-zen` Missing From `pyproject.toml` and CI) *(partner-tech-aikido-vaporware)*
- **Location:** `site-visit-copilot/app/security.py:241-256; pyproject.toml:5-16; .github/workflows/security.yml:1-48`
- **Evidence:** `README.md:104` highlights "Aikido Zen Hook: Automatic runtime instrumentation via `maybe_enable_aikido_zen()` in FastAPI lifespan when `AIKIDO_TOKEN` is configured." Yet `pyproject.toml:5-16` does NOT include `aikido-zen` in dependencies, so `importlib.import_module("aikido_zen")` (`app/security.py:247`) ALWAYS fails with `ImportError` and silently returns `False`. Likewise, `.github/workflows/security.yml` only runs `ruff` + `pip-audit` (no Aikido scan step), and `.githooks/pre-commit:15-21` falls back to a warning if `aikido-local-scanner` is absent.
- **Impact:** While actual security hygiene (`app/security.py`, `ruff S`, `pip-audit`, parameterized SQL, EXIF stripping) is genuinely solid, pitching Aikido Zen runtime protection as "automatic" when the package isn't even installed looks bolted-on to Aikido judges inspecting `pyproject.toml`.
- **Recommendation:** Either install and verify `aikido-zen` + run an actual Aikido scan and embed the real report/badge screenshot in `README.md` (as planned in `docs/DEMO.md:79`), or honestly frame Section 4 as "Aikido-aligned SAST/SCA & Privacy Hardening" without overclaiming an unbundled Zen runtime hook.

#### R50.7 `[P1-HIGH]` Stretch Goals Overpromised in UI/Docs: Fake SMS Upload Links, Zero Gradium/Vonage/Email Delivery, Hardcoded Extra Blocks *(stretch-goals-vaporware)*
- **Location:** `site-visit-copilot/backoffice/src/components/CustomerSupportPanel.tsx:80-87; backoffice/src/App.tsx:522-659,683-716; docs/DEMO.md:35-83`
- **Evidence:** `CustomerSupportPanel.tsx:81` generates fake SMS links to `https://upload.reonic-demo.example/${visit.orderNumber.toLowerCase()}`, and `handleSendFollowUp` / `handleLogCustomerOutreach` / `handleRequestRetake` (`App.tsx:522-573, 683-716`) only append mock entries to local React state — zero Vonage/email/SMS delivery exists. `docs/DEMO.md:35, 55, 80` promises "Gradium for voice", yet zero Gradium code exists anywhere in the repo. `handleAddExtraBlock` (`App.tsx:596-659`) hardcodes 2 static mock blocks instead of invoking the backend's real `POST /api/checklists` (`routes.py:646-657`).
- **Impact:** Stretch goals ("Ask for what's missing", "More sources", "Voice notes" in main repo) look like pure UI theater if clicked during Q&A, distracting from the genuinely working stretch goals (Laplacian+Gemini photo quality check in `ai_layer_bridge.py` and arbitrary checklist compilation in `checklist_compiler.py` / `POST /api/checklists`).
- **Recommendation:** Be transparent in pitch and UI badges: label SMS/email follow-up as "Generated Follow-Up Draft (Copy/Send)" backed by `ChecklistYView.homeowner_followup_draft`, remove stale Gradium claims from `docs/DEMO.md`, and expose the real `POST /api/checklists` dynamic template uploader in the demo instead of hardcoded mock blocks.
- **GitHub Context / Partial Overlap:** Real Vonage (#14) and SMS (#15) are parked, order-number upload link secret is in #51, and Gradium voice exists on origin/p-06-gradium-voice / PR #35; however, the UI pretending SMS/outreach succeeded via fake links and mock state plus hardcoded extra blocks remain net-new.

#### R50.8 `[P2-MEDIUM]` Raw Reonic Challenge Files Tracked in Public Git Repo; Control-Plane Keys Present in Local Runtime `.env` *(repo-hygiene-reonic-data-and-env)*
- **Location:** `site-visit-copilot/docs/knowledge-base/01 Challenge/Raw/; site-visit-copilot/.env; BBH/local.env`
- **Evidence:** `git ls-files` in `site-visit-copilot` confirms `docs/knowledge-base/01 Challenge/Raw/CONTEXT.md` and `docs/knowledge-base/01 Challenge/Raw/Reonic One-Pager.pdf` are tracked and pushed to public repo `github.com/YockerFX/site-visit-copilot.git` (`CONTEXT.md §12`: "Use the provided data only for this hackathon"). Separately, local `site-visit-copilot/.env` (untracked, good) contains ClickHouse Control Plane keys (`CLICKHOUSE_API_KEY_ID`, `CLICKHOUSE_API_KEY_SECRET`) contradicting `app/config.py:104` ("Control Plane keys stay out of runtime"), and plaintext `BBH/local.env` sits at the parent workspace root.
- **Impact:** Tracking Reonic's raw challenge PDF/brief in a public GitHub repo is sloppy submission hygiene (though credit: `data_reonic_big_hack/` transcripts/checklists and `Hackathon Images/` are properly kept out of git, and `eval/visits/` photos are verified synthetic). Leaving Control Plane keys in runtime `.env` violates the team's own least-privilege security posture.
- **Recommendation:** Remove `docs/knowledge-base/01 Challenge/Raw/` from git tracking (and ensure `.gitignore` covers challenge materials), strip `CLICKHOUSE_API_KEY_ID` / `CLICKHOUSE_API_KEY_SECRET` from runtime `.env`, and delete or relocate `BBH/local.env` before zipping/archiving anything.
- **GitHub Context / Partial Overlap:** Organiser's Reonic One-Pager.pdf in docs/knowledge-base/01 Challenge/Raw/ is already tracked in #51 (and .env exposure to agent scripts in #50), but tracked CONTEXT.md in Raw/ and control-plane keys stored in local runtime .env / BBH/local.env are not explicitly covered.

#### R50.9 `[P2-MEDIUM]` Fragmented Gemini Model Registry Across Repos & SDK Version Pin Mismatch (`>=3.2` vs `>=3.6.1`) *(gemini-model-consistency-risk)*
- **Location:** `site-visit-copilot/app/config.py:83-89; pyproject.toml:9; live-copilot/README.md:3-8`
- **Evidence:** `site-visit-copilot/app/config.py:84-88` defaults to hackathon preview models `gemini-decision-1`, `gemini-4-neon`, `gemini-3.8-flash`, `gemini-3.8-live`, while `live-copilot/README.md:3-8` uses `gemini-3.1-flash-live-preview` and `gemini-2.5-flash`. Additionally, `site-visit-copilot/pyproject.toml:9` pins `google-genai>=3.2` while `README.md:71` states `google-genai >= 3.6.1` is required for `v1beta` `decisions.create`.
- **Impact:** If a judge attempts to reproduce the backend with a standard non-Tier-3 Gemini API key after the hackathon (or installs `google-genai==3.2`), model 404s or SDK incompatibilities will break reproduction; and the two-repo model mismatch creates confusion during "Best Use of Gemini" Q&A.
- **Recommendation:** Bump `pyproject.toml` to `google-genai>=3.6.1`, document clearly in `README.md` which models require the Big Berlin Hack Tier-3 key vs public `gemini-2.5-flash` fallback (`MOCK_GEMINI=1` + cached replay for offline judges), and present a single unified architecture diagram covering both `gemini-decision-1` and Gemini Live.

---

## Bonus Deep-Dives: Legacy AI Layer & Offline Hang Root Cause (R51–R52)

### R51 — Roast 51: Parallel/Legacy AI Layer (models, vocab, forms, validate, transcript, ai_layer_bridge) (`4.0/10`)

**Summary Roast:** The codebase has split into two incompatible universes glued together by a 658-line adapter (`ai_layer_bridge.py`). Universe B (`app/models.py`, `forms/standard_v1.json`, `fact_keys_v1.json`, `vocab.py`, `validate.py`, `transcript.py`) extracts data in an arbitrary legacy taxonomy and wastes tokens on 13 immediately-discarded keys (`UNMAPPED_KEYS`) while silently dropping unguided `'other'` photo observations.

**Verified Strengths:**
- Bridge cleanly isolates legacy extraction code so it can be retired without rewriting Universe A contracts.

#### R51.1 `[P0-BLOCKER]` validate_photo silently drops 100% of observations when unguided photo classifies as 'other' *(Silent Data Loss)*
- **Location:** `site-visit-copilot/app/pipeline/validate.py:123-138`
- **Evidence:** When `slot_id` is missing/unmapped, triage runs; if Gemini returns `'other'` or an unrecognized slot, line 133 sets `asked = set()`, and line 138 (`if obs.key in asked`) drops every observation extracted from that photo.
- **Impact:** Real site hazards or facts visible in unguided/misc photos vanish silently.
- **Recommendation:** Preserve all valid schema observations even when photo slot classification falls back to `'other'`.

#### R51.2 `[P0-BLOCKER]` transcript.py local-window indexing desyncs from global segment_index in ai_layer_bridge *(Index Desync)*
- **Location:** `site-visit-copilot/app/pipeline/transcript.py:126-158; ai_layer_bridge.py:630-633; orchestrator.py:1060-1069`
- **Evidence:** Streaming segments arrive with global `seg.segment_index` (e.g. 20, 21, 22), but `transcript.py:134` numbers prompt lines locally `[0], [1], [2]` and `ai_layer_bridge.py:630-633` tries to remap back; filtering or reordering corrupts quote attribution.
- **Impact:** Evidence quotes and segment citations point to the wrong transcript lines.
- **Recommendation:** Pass global `segment_index` directly or retire `transcript.py` in favor of canonical `d2_ingest.py`.

#### R51.3 `[P1-HIGH]` app/models.py (210 lines) is dead duplicate boilerplate falsely claiming to be API source of truth *(Dead Code / Source of Truth)*
- **Location:** `site-visit-copilot/app/models.py:1-210`
- **Evidence:** Line 1 claims 'Single source of truth for API shapes (docs/API.md mirrors this file)', yet neither `app/main.py` nor `app/api/routes.py` imports a single symbol from `app/models.py`.
- **Impact:** Confuses judges and contributors; duplicates `app/contracts/*`.
- **Recommendation:** Delete `app/models.py` and point `docs/API.md` to `app/contracts/*`.

#### R51.4 `[P1-HIGH]` 13 Gemini-extracted keys in fact_keys_v1.json are immediately discarded in UNMAPPED_KEYS *(Token & Latency Waste)*
- **Location:** `site-visit-copilot/app/forms/standard_v1.json:1-419; fact_keys_v1.json:1-474; ai_layer_bridge.py:385-399`
- **Evidence:** `standard_v1.json` is ~85% dead (only photo slots read in `validate.py:59`), and `UNMAPPED_KEYS` throws away 13 extracted keys (`heating.power_kw`, `hot_water.tank_volume_l`, `customer.consumption_kwh`, etc.).
- **Impact:** Burns Gemini prompt/output tokens and latency on facts immediately thrown in the trash.
- **Recommendation:** Prune `UNMAPPED_KEYS` from prompts and prompt Gemini directly with canonical Reonic keys.

#### R51.5 `[P1-HIGH]` validate.py on-device draft reconciliation loop is 100% dead code in production *(Dead Feature)*
- **Location:** `site-visit-copilot/app/pipeline/validate.py:176-193; ai_layer_bridge.py:505`
- **Evidence:** `ai_layer_bridge.py:505` always passes `drafts=[]`, making `agreed`, `disagreements`, and `Disagreement` dead code.
- **Impact:** Misleading docstring and dead code bloat.
- **Recommendation:** Strip dead `drafts` diffing logic or wire real on-device drafts.
- **GitHub Context / Partial Overlap:** PR #35 implements on-device Gemma/Vision extraction on iOS, but neither PR #35 nor origin/main wires on-device drafts into ai_layer_bridge.py:505, which still hardcodes drafts=[].

#### R51.6 `[P1-HIGH]` FACT_SOURCE='ai_layer' runs both transcript.py and d2_ingest.py concurrently on same segments *(Duplicate Extraction)*
- **Location:** `site-visit-copilot/app/pipeline/orchestrator.py:1306-1315`
- **Evidence:** Orchestrator dumps both `transcript.py` LLM chunk extraction and `d2_ingest.py` extraction into the same fact store.
- **Impact:** Duplicate candidates, noisy-OR confidence inflation, and wasted latency.
- **Recommendation:** Unify transcript extraction into a single canonical extractor.

#### R51.7 `[P1-HIGH]` AI_SLOT_TO_REONIC_PART_IDS maps 'house_front' to empty tuple, orphaning required photos *(Photo Loss)*
- **Location:** `site-visit-copilot/app/pipeline/ai_layer_bridge.py:59`
- **Evidence:** `'house_front': ()` maps to zero Reonic ImagePart UUIDs.
- **Impact:** House front photos never attach to any Reonic checklist slot.
- **Recommendation:** Map `'house_front'` to the appropriate scaffolding/building photo slot.

#### R51.8 `[P1-HIGH]` retake_recommended stays True after orchestrator clears door_closed_detected *(State Desync)*
- **Location:** `site-visit-copilot/app/pipeline/ai_layer_bridge.py:555-570; orchestrator.py:1218-1220`
- **Evidence:** `analyze_photo` sets `retake=True` when cabinet door is closed, then `orchestrator.py:1218` sets `door_closed_detected=False` without recomputing `retake_recommended`.
- **Impact:** Frontend receives an unexplained retake warning with zero underlying defect flags.
- **Recommendation:** Recompute `retake_recommended` whenever `door_closed_detected` is modified.

#### R51.9 `[P2-MEDIUM]` transcript.py raises IndexError if a speaker has an empty votes Counter *(Crash Risk)*
- **Location:** `site-visit-copilot/app/pipeline/transcript.py:192`
- **Evidence:** `roles = {s: c.most_common(1)[0][0] for s, c in votes.items()}` crashes on empty `c`.
- **Impact:** Unhandled `IndexError` during role resolution.
- **Recommendation:** Guard `if c` before indexing `most_common(1)[0]`.
- **GitHub Context / Partial Overlap:** Low practical risk unless votes is externally mutated since setdefault() always increments by 1, but still unguarded on origin/main.

#### R51.10 `[P2-MEDIUM]` ai_layer_bridge manually invokes model_post_init(None) after model_copy *(Pydantic Lifecycle Hack)*
- **Location:** `site-visit-copilot/app/pipeline/ai_layer_bridge.py:443-455`
- **Evidence:** `_fold_lists` uses `model_copy` and calls private lifecycle hook `cand.model_post_init(None)`.
- **Impact:** Fragile across Pydantic minor upgrades.
- **Recommendation:** Construct a fresh validated instance or remove bridge.

#### R51.11 `[P2-MEDIUM]` app/vocab.py same_value() uses identity check (a is b) and is dead in production *(Dead Glue)*
- **Location:** `site-visit-copilot/app/vocab.py:60-65`
- **Evidence:** Only called from `validate.py:186` inside the dead `drafts=[]` diff loop.
- **Impact:** Dead code maintenance overhead.
- **Recommendation:** Delete `app/vocab.py` when unifying legacy AI layer.

#### R51.12 `[P2-MEDIUM]` validate.py performs zero German statutory validation *(Misleading Naming)*
- **Location:** `site-visit-copilot/app/pipeline/validate.py:1-3`
- **Evidence:** All statutory rules live in `rules_dag.py`, not `validate.py`.
- **Impact:** Confusing module boundaries for reviewers.
- **Recommendation:** Rename or merge into vision extraction.

---

### R52 — Roast 52: Offline Hang Root Cause & AI Layer Tests (`4.5/10`)

**Summary Roast:** Isolated two compounding P0 root causes behind the >15s offline hang in `test_security.py`, `test_pipeline_e2e.py`, and `test_visit_store.py`: eager ClickHouse Cloud TCP connects when `.env` omits `CLICKHOUSE_MODE`, plus a Windows `ProactorEventLoop` `_fallback_socketpair()` deadlock when loopback is blocked. Audited all 6 AI-layer test files (`test_ai_layer_bridge`, `test_form`, `test_models`, `test_transcript`, `test_validate`, `test_vocab`), revealing shallow assertions, silent skips, and near-zero negative coverage.

**Verified Strengths:**
- All 6 AI-layer unit test files pass quickly offline (0.2s-2.7s each).

#### R52.1 `[P0-BLOCKER]` ClickHouseStore.__init__ eagerly blocks 5-20s on cloud host when .env omits CLICKHOUSE_MODE *(Startup / Offline Hang)*
- **Location:** `site-visit-copilot/app/adapters/clickhouse_store.py:1402-1492; app/main.py:23-53; app/api/routes.py:135-141`
- **Evidence:** `.env` defines `CLICKHOUSE_HOST` without `CLICKHOUSE_MODE=fallback`; `ClickHouseStore.__init__` defaults to `'auto'` and calls `_try_connect_cloud()` (`connect_timeout=5`, `send_receive_timeout=20`), plus `app/main.py:53` executes `app = create_app()` at import time.
- **Impact:** Importing `app.main` or running tests/app on flaky venue Wi-Fi stalls startup for 7-25s per instantiation.
- **Recommendation:** Do not eagerly connect on module import; support lazy/non-blocking ClickHouse connection with short connect timeout (<=2s) and default test fixture `CLICKHOUSE_MODE=fallback`.

#### R52.2 `[P1-HIGH]` Windows ProactorEventLoop socket._fallback_socketpair() deadlocks in restricted network environments *(Windows Test Hang)*
- **Location:** `site-visit-copilot/tests/test_security.py:35; test_pipeline_e2e.py:89; test_visit_store.py:132`
- **Evidence:** `asyncio.run()` / Starlette `TestClient` invokes `socket.socketpair()` -> `_fallback_socketpair()` -> blocking `lsock.accept()` with no timeout when loopback connect is blocked.
- **Impact:** Tests hang indefinitely in network-restricted Windows CI/sandboxes.
- **Recommendation:** Use a session-scoped event loop or document Windows loopback requirements for ASGI tests.

#### R52.3 `[P1-HIGH]` test_ai_layer_bridge error recovery test verifies no logging, telemetry, or fallback facts *(Weak Test Assertions)*
- **Location:** `site-visit-copilot/tests/test_ai_layer_bridge.py:243, 271-279`
- **Evidence:** `test_model_failure_does_not_break_the_request` mocks `RuntimeError` and only checks `payload.photo_id and not deduped`; line 243 chains assertions with `and`.
- **Impact:** Masks silent failure regressions in photo analysis.
- **Recommendation:** Assert degraded status, structured warning logs, and fallback metadata.
- **GitHub Context / Partial Overlap:** Related to #45 (failed analysis looks like 'nothing found'): fixing #45 should also strengthen test_model_failure_does_not_break_the_request to assert error markers and logging.

#### R52.4 `[P1-HIGH]` test_form.py enforces unintuitive 'expects_number => kind == photo' rule *(Schema / Test Contract)*
- **Location:** `site-visit-copilot/tests/test_form.py:22-23`
- **Evidence:** `if s['expects_number']: assert s['kind'] == 'photo'` while `number` slots do not set `expects_number: True`.
- **Impact:** Confusing legacy form schema contract.
- **Recommendation:** Align or retire legacy form schema and tests.

#### R52.5 `[P1-HIGH]` test_models.py has near-zero negative validation across 7 domain models *(Coverage Gap)*
- **Location:** `site-visit-copilot/tests/test_models.py:56-74`
- **Evidence:** Only 2 invalid values tested on `Fact` and 1 on `Result`; 0 negative tests on `FollowUp`, `TriggerRule`, `VisitPacket`, `SyncBatch`, `SyncResponse`.
- **Impact:** False confidence in legacy model validation.
- **Recommendation:** Retire `app/models.py` and focus negative tests on `app/contracts/*`.

#### R52.6 `[P1-HIGH]` test_transcript.py silently skips real Reonic transcript check when fixture path is absent *(Silent Skip)*
- **Location:** `site-visit-copilot/tests/test_transcript.py:164-166`
- **Evidence:** `if not REAL.exists(): pytest.skip('real transcript not available')`.
- **Impact:** CI silently passes without testing real transcript parsing.
- **Recommendation:** Provide a committed synthetic long-transcript fixture alongside the optional real-drop check.

#### R52.7 `[P1-HIGH]` test_validate.py never verifies rejection/logging of invalid quality_issues ('nonsense') *(Silent Swallow)*
- **Location:** `site-visit-copilot/tests/test_validate.py:29, 42`
- **Evidence:** Passes `['blur', 'nonsense']` and only asserts `['blur']` survived, never verifying rejection warnings.
- **Impact:** Invalid model outputs silently vanish without telemetry.
- **Recommendation:** Assert unknown quality tags emit a warning or counter increment.

#### R52.8 `[P1-HIGH]` test_vocab.py is only 37 lines and misses unicode, negative numbers, scientific notation, and dedup *(Coverage Gap)*
- **Location:** `site-visit-copilot/tests/test_vocab.py:1-37`
- **Evidence:** Only tests a handful of happy-path ASCII literals.
- **Impact:** Core parser regressions slip through.
- **Recommendation:** Add boundary & Unicode cases or retire with legacy layer.

#### R52.9 `[P2-MEDIUM]` test_ai_layer_bridge superficial idempotency, magic UUIDs, and phantom deferred scheduling *(Test Quality)*
- **Location:** `site-visit-copilot/tests/test_ai_layer_bridge.py:102, 142-143, 324, 378-381`
- **Evidence:** Idempotency only compares `fact_id` (not values/confidences); `defer_recompute=True` never checks deferred scheduling.
- **Impact:** Values can drift silently across duplicate runs.
- **Recommendation:** Assert full candidate equality and deferred queue invocation.
- **GitHub Context / Partial Overlap:** Local uncommitted diff updates the defer_recompute test to assert revision/facts/recompute, but it is not yet on origin/main (d176b59) and the superficial fact_id-only idempotency check and magic UUIDs remain unfixed.

#### R52.10 `[P2-MEDIUM]` test_form.py uses sloppy 8-slot range (18 <= len <= 26) and assertionless validation *(Test Quality)*
- **Location:** `site-visit-copilot/tests/test_form.py:10, 16-17, 32-34`
- **Evidence:** Allows 8 missing or extra slots to pass without failing.
- **Impact:** Regressions in form slot count go undetected.
- **Recommendation:** Pin exact slot count and IDs.

#### R52.11 `[P2-MEDIUM]` test_transcript.py hides confidence=7 clamping inside happy-path quote test & uses index-coupled mocks *(Test Quality)*
- **Location:** `site-visit-copilot/tests/test_transcript.py:40, 52-57`
- **Evidence:** `responses[len(prompts) - 1]` breaks if chunk order changes.
- **Impact:** Brittle tests.
- **Recommendation:** Separate clamping test and match mocks by prompt content.

#### R52.12 `[P2-MEDIUM]` test_validate.py uses unparametrized loop for malformed bboxes and giant tuple assertions *(Test Quality)*
- **Location:** `site-visit-copilot/tests/test_validate.py:69-72, 139-141`
- **Evidence:** First failing bbox aborts the other 3 cases.
- **Impact:** Reduced failure diagnostics.
- **Recommendation:** Use `@pytest.mark.parametrize` and field-level assertions.

#### R52.13 `[P2-MEDIUM]` test_vocab.py chains assertions with `and` and omits 299/300/301 UTF-8 truncation bounds *(Test Quality)*
- **Location:** `site-visit-copilot/tests/test_vocab.py:10-12, 35-37`
- **Evidence:** Only checks `len('a'*500) == 300`.
- **Impact:** Multi-byte truncation bugs untested.
- **Recommendation:** Split assertions and test exact boundary + UTF-8 chars.

#### R52.14 `[P2-MEDIUM]` test_models.py chains 3 default checks with `and` *(Test Quality)*
- **Location:** `site-visit-copilot/tests/test_models.py:78`
- **Evidence:** `assert r.progress.triage == 'pending' and r.items == {} and r.facts == []`.
- **Impact:** Generic `assert False` diff on failure.
- **Recommendation:** Split into separate `assert` lines.

#### R52.15 `[P3-NIT]` Arbitrary sharpness thresholds, dummy b'img' bytes, and chained equality in legacy tests *(Test Hygiene)*
- **Location:** `site-visit-copilot/tests/test_ai_layer_bridge.py:119; test_form.py:28; test_validate.py:16; test_transcript.py:55-59`
- **Evidence:** Passes `b'img'` bypassing real image decoding and uses hardcoded float heuristics.
- **Impact:** Minor test readability & realism loss.
- **Recommendation:** Use minimal valid Pillow JPEG fixtures and separate field assertions.

---
