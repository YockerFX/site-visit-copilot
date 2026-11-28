# 04 – ClickHouse: Evidence-Store, Real-Time Analytics, Evals & MCP

## Kernaussagen & Jury-Hebel

- **Side-Challenge-Kriterien ("Best Build on ClickHouse"):** Spezifische Bewertungskriterien für Big Berlin Hack 2026: **nicht gefunden** (ClickHouse ist offizieller Technology Partner mit kostenlosen Credits).
- **Warum ClickHouse bei uns kein Alibi ist:** Unser Kernproblem im Außendienst/Backoffice ist ein **unveränderlicher Beleg- und Event-Stream** (Fotos, Triage-Fakten, Voice-Transkript-Segmente, Checklisten-Füllungen, Konflikte, Berater-Korrekturen) plus **Live-Evals** über mehrere Besuche und Modelle (`DEMO.md`). Dafür ist ein spaltenorientierter OLAP-Store (Append-Only `MergeTree` + Materialized Views) prädestiniert.
- **Drei starke Jury-Signale:**
  1. **Evidence- & Audit-Store ohne `UPDATE`-Mutations:** Jede KI-Aussage und jede Berater-Korrektur ("Foto stimmt") wird als Event gespeichert – lückenlose Nachvollziehbarkeit pro Besuch.
  2. **Echtzeit-Analytics & Eval-Leiste im Backoffice:** Materialized Views liefern sofortige Aggregationen (offene `HIGH`-Flags, fehlende Pflicht-Slots, Modell-Trefferquote, Halluzinationsrate, Latenz/Kosten pro Besuch).
  3. **Agentic Analytics via MCP:** Über den offiziellen ClickHouse-MCP-Server kann ein Planer-/Copilot-Agent ad-hoc SQL-Fragen über alle Baustellen beantworten ("Wo fehlt der Hausanschlusskasten?").

---

## ClickHouse Cloud Setup (< 5 Min)

- **Tarif/Credits:** Jede neue Organisation erhält **$300 Free-Trial-Credits für 30 Tage** (keine Kreditkarte nötig); Idle-Services skalieren automatisch auf Null (`scale to zero`).
- **Verbindung:** ClickHouse Cloud erzwingt TLS – für Python/HTTP Port `8443` (`secure=True`), für Native-CLI Port `9440`.
- **Schnellstes Setup per CLI (`clickhousectl`):** Schreiben der Zugangsdaten direkt in `.env.local` (Passwort wird bei Erstellung nur einmal angezeigt):

```bash
# 1. CLI installieren (macOS/Linux)
curl -fsSL https://clickhouse.com/cli | sh
export PATH="$HOME/.local/bin:$PATH"

# 2. Einloggen (API-Key aus ClickHouse Cloud Console -> Settings -> API Keys, Rolle: Admin)
clickhousectl cloud auth login --interactive

# 3. Service erstellen & .env.local automatisch befüllen
clickhousectl cloud service create \
  --name site-visit-copilot \
  --provider aws \
  --region eu-central-1 \
  --dotenv .env.local
```
*(Quellen: `clickhousectl` Doku & CLI-Guide; falls `eu-central-1` über CLI nicht wählbar, Region im Web-Wizard auf `https://clickhouse.cloud` wählen.)*

---

## Python-Integration in FastAPI (`clickhouse-connect`)

- **Wichtig für FastAPI:** `clickhouse-connect` bietet einen nativen `aiohttp`-basierten `AsyncClient` (`pip install "clickhouse-connect[async]"`). Niemals den synchronen Client in `async def`-Routen aufrufen (würde den Event-Loop blockieren).
- **Best Practices beim Schreiben:** Keine Einzelzeilen-Inserts im Tight-Loop; Daten pro Pipeline-Schritt sammeln und als Batch (`client.insert(...)`) schreiben oder `settings={"async_insert": 1, "wait_for_async_insert": 1}` nutzen. Immer parametrisierte Queries (`{param:Type}`) statt f-Strings verwenden.

```python
# app/db/clickhouse.py
import os
import clickhouse_connect
from clickhouse_connect.driver.asyncclient import AsyncClient

_ch_client: AsyncClient | None = None

async def get_ch() -> AsyncClient:
    global _ch_client
    if _ch_client is None:
        _ch_client = await clickhouse_connect.get_async_client(
            host=os.environ["CLICKHOUSE_HOST"],
            port=int(os.environ.get("CLICKHOUSE_HTTP_PORT", "8443")),
            username=os.environ.get("CLICKHOUSE_USER", "default"),
            password=os.environ["CLICKHOUSE_PASSWORD"],
            secure=os.environ.get("CLICKHOUSE_SECURE", "true").lower() == "true",
            database=os.environ.get("CLICKHOUSE_DATABASE", "default"),
        )
    return _ch_client

async def log_visit_events(rows: list[list]) -> None:
    """Batch-Insert von Evidence-/Flag-Events aus der Pipeline."""
    ch = await get_ch()
    await ch.insert(
        table="visit_events",
        data=rows,
        column_names=[
            "visit_id", "event_ts", "event_type", "slot_key",
            "source_type", "evidence_ref", "status", "severity",
            "confidence", "summary", "payload"
        ],
    )

async def get_eval_summary(suite_id: str) -> list[dict]:
    ch = await get_ch()
    res = await ch.query(
        """
        SELECT
            model_name,
            count() AS runs,
            round(avg(field_accuracy), 3) AS avg_accuracy,
            round(avg(flag_recall), 3) AS avg_flag_recall,
            sum(hallucinated_fields) AS hallucinations,
            round(avg(latency_ms)) AS avg_latency_ms
        FROM eval_runs
        WHERE suite_id = {suite_id:String}
        GROUP BY model_name
        ORDER BY avg_accuracy DESC
        """,
        parameters={"suite_id": suite_id},
    )
    return res.named_results()
```
*(API geprüft gegen `clickhouse-connect` `get_async_client`, `insert`, `query`.)*

---

## Schema-Vorschlag (Event-/Evidence-Store + Eval-Leiste)

Folgt den Regeln aus `ClickHouse/agent-skills`: kein unnötiges `Nullable` (stattdessen Defaults / `LowCardinality(String)`), Append-Only statt `ALTER UPDATE`, native `JSON`-Spalte (GA seit ClickHouse 25.3) nur für dynamische Roh-Payloads, bekannte Filterspalten fest typisiert.

```sql
-- 1. Unveränderlicher Event-/Evidence-Store pro Besuch (Triage, Fakten, Checkliste, Flags, Overrides)
CREATE TABLE IF NOT EXISTS visit_events
(
    visit_id      LowCardinality(String),
    event_ts      DateTime64(3, 'UTC') DEFAULT now64(3),
    event_type    LowCardinality(String),   -- 'photo_triage' | 'transcript_fact' | 'checklist_fill' | 'flag' | 'user_override'
    slot_key      LowCardinality(String),   -- z.B. 'roof', 'meter_cabinet', 'main_fuse_box', 'heating', 'hot_water'
    source_type   LowCardinality(String),   -- 'photo' | 'transcript' | 'rule' | 'user'
    evidence_ref  String DEFAULT '',        -- Photo-Hash/URL oder Segment-ID + Zeitstempel
    status        LowCardinality(String),   -- 'filled' | 'missing' | 'conflict' | 'review'
    severity      LowCardinality(String),   -- 'none' | 'low' | 'medium' | 'high'
    confidence    Float32 DEFAULT 0.0,
    summary       String DEFAULT '',
    payload       JSON                      -- Dynamische Rohdaten (Gemini-Extraktion, Bounding-Box/Qualität, Zitat)
)
ENGINE = MergeTree
ORDER BY (visit_id, event_type, slot_key, event_ts);

-- 2. Echtzeit-Aggregation für das Planer-Backoffice (wird bei jedem Insert automatisch aktualisiert)
CREATE TABLE IF NOT EXISTS visit_flag_stats
(
    visit_id       LowCardinality(String),
    high_flags     UInt64,
    conflicts      UInt64,
    missing_slots  UInt64,
    photos_count   UInt64
)
ENGINE = SummingMergeTree
ORDER BY visit_id;

CREATE MATERIALIZED VIEW IF NOT EXISTS mv_visit_flag_stats
TO visit_flag_stats
AS SELECT
    visit_id,
    countIf(event_type = 'flag' AND severity = 'high') AS high_flags,
    countIf(status = 'conflict') AS conflicts,
    countIf(status = 'missing') AS missing_slots,
    countIf(event_type = 'photo_triage') AS photos_count
FROM visit_events
GROUP BY visit_id;

-- 3. Eval-Läufe für die dauerhaft sichtbare Eval-Leiste im Backoffice (DEMO.md)
CREATE TABLE IF NOT EXISTS eval_runs
(
    run_id               String,
    suite_id             LowCardinality(String),  -- z.B. 'reonic-5-visits-v1'
    visit_id             LowCardinality(String),
    model_name           LowCardinality(String),  -- z.B. 'gemini-4-neon', 'gemini-3.8-flash'
    prompt_version       LowCardinality(String),
    run_ts               DateTime64(3, 'UTC') DEFAULT now64(3),
    field_accuracy       Float32,
    flag_recall          Float32,
    false_positives      UInt16,
    hallucinated_fields  UInt16,
    latency_ms           UInt32,
    cost_usd             Float32 DEFAULT 0.0,
    details              JSON
)
ENGINE = MergeTree
ORDER BY (suite_id, model_name, run_ts, visit_id);
```

- **Hinweis zu Korrekturen:** Bei `"Foto stimmt"` kein `UPDATE` auf `visit_events`, sondern ein neues Event (`event_type = 'user_override'`) einfügen; der aktuelle Zustand pro `(visit_id, slot_key)` wird per `argMax(status, event_ts)` abgefragt (oder optional über `ReplacingMergeTree(event_ts)` + `FINAL` bei kleinen Tabellen).

---

## Agent-Skills & MCP-Server (Entwicklung & Produkt-Feature)

### 1. ClickHouse Agent Skills (`https://github.com/ClickHouse/agent-skills`)
- Enthält `clickhouse-best-practices` (36 priorisierte Regeln zu `ORDER BY`, Datentypen, Batch-Inserts, Materialized Views, JSON, Agent-Query-Safety) sowie `chdb`-Skills.
- **Sofort installieren**, damit unsere Coding-Agents (Claude Code / Cursor / Codex) idiomatisches ClickHouse-SQL schreiben:
  ```bash
  npx skills add clickhouse/agent-skills
  # oder über CLI:
  clickhousectl skills
  ```

### 2. Offizieller ClickHouse MCP Server (`https://github.com/ClickHouse/mcp-clickhouse`)
- **Zwei Betriebsmodi:**
  - **Managed Remote MCP (ClickHouse Cloud, Zero-Install):** Endpoint `https://mcp.clickhouse.cloud/mcp` in der Cloud-Console unter *Connect → Connect with MCP* aktivieren (OAuth 2.0 für IDE/Desktop, oder API-Key per HTTP Basic Auth für Headless-Agents). Alle Tools sind mit `readOnlyHint: true` markiert.
  - **Lokal (`mcp-clickhouse` v0.7.0 via `uvx`):** Bietet `list_databases`, `list_tables`, `run_select_query` (Read-Only per Default).
- **Einrichtung für unsere Coding-Agents (Claude Code):**
  ```bash
  # Option A: Remote Cloud MCP (empfohlen, kein lokales Setup)
  claude mcp add --transport http clickhouse-cloud https://mcp.clickhouse.cloud/mcp

  # Option B: Lokal via uvx
  claude mcp add clickhouse \
    --env CLICKHOUSE_HOST=<host>.clickhouse.cloud \
    --env CLICKHOUSE_PORT=8443 \
    --env CLICKHOUSE_USER=default \
    --env CLICKHOUSE_PASSWORD=<password> \
    --env CLICKHOUSE_SECURE=true \
    -- uvx mcp-clickhouse@0.7.0
  ```
- **Einbindung in eigene Python-Agents (z. B. Google ADK / PydanticAI):** Über `McpToolset` (Google ADK) oder `MCPServerStdio` (PydanticAI) direkt an `mcp-clickhouse` anbinden – eindrucksvolles Bonus-Feature für Planer ("Frag die Baustellen-Datenbank").

---

## LLM-Traces via Langfuse & Observability

- **Architektur-Fakt:** Langfuse ist seit Anfang 2026 Teil von ClickHouse und speichert sämtliche Traces, Observations und Scores intern in ClickHouse (OLAP) neben Postgres (OLTP), Redis und S3.
- **Self-Hosting vs. Cloud im 24-h-Sprint:** Self-Hosting per Docker Compose (6 Services inkl. ClickHouse, Postgres, Redis, MinIO, Worker) kostet erfahrungsgemäß **2–4 Stunden Setup/Tuning**. **Langfuse Cloud** (EU-Region `https://cloud.langfuse.com`, Free Tier) ist in 5 Minuten startklar und trackt Google-Gemini-Tokens & -Kosten out-of-the-box.
- **Python-Setup für Gemini + FastAPI:** `langfuse` + `openinference-instrumentation-google-genai` + `@observe()` Decorator (im FastAPI-Shutdown `langfuse.flush()` aufrufen).
- *(Hinweis zu Managed ClickStack: ClickHouse Cloud bietet auch Managed ClickStack für OTel-Logs/Traces inkl. MCP unter `https://mcp.clickhouse.cloud/clickstack` [<$0.03/GB], ist aber eher für Infra-APM als für Prompt-/Eval-Management optimiert.)*

```python
from google.genai import Client
from langfuse import get_client, observe
from openinference.instrumentation.google_genai import GoogleGenAIInstrumentor

GoogleGenAIInstrumentor().instrument()
langfuse = get_client()
gemini = Client()

@observe(as_type="generation", name="photo_triage")
def triage_photo(visit_id: str, image_bytes: bytes):
    langfuse.update_current_trace(session_id=visit_id)
    # ... gemini.models.generate_content(...)
```
*(Basis: Langfuse Google-GenAI-Doku & `@observe`-Pattern.)*

---

## Konkrete Empfehlung für UNS (24 h Restzeit)

1. **ClickHouse Cloud als einzige analytische Wahrheit:** In 5 Min. per `clickhousectl` (oder Web-Console) aufsetzen. Alle Pipeline-Outputs (Photo-Triage, Transkript-Fakten, Checklisten-Belege, Flags, Korrekturen) als Events in `visit_events` schreiben und die `eval_runs`-Tabelle aus `eval.py` direkt befüllen.
2. **Sichtbar auf dem Demo-Pfad (Backoffice):**
   - **Eval-Leiste oben im Backoffice** live per SQL aus `eval_runs` speisen (zeigt Modellvergleich `gemini-4-neon` vs. `gemini-3.8-flash` inkl. Halluzinationen = 0) (`DEMO.md`).
   - **Portfolio-/Flag-Karten** aus `mv_visit_flag_counts` laden und im Demo-Video/Footer explizit auf ClickHouse als Evidence- & Eval-Store hinweisen.
3. **Agent-Skills & MCP als Multiplikator:** `npx skills add clickhouse/agent-skills` jetzt im Repo ausführen; `https://mcp.clickhouse.cloud/mcp` in Claude Code/Cursor einhängen und – falls 1 h Zeit bleibt – ein kleines `"Ask your Visits"`-Suchfeld im Backoffice per MCP/Read-Only-SQL-Agent verdrahten.
4. **Langfuse Cloud statt Self-Hosting:** Langfuse Cloud (EU) in 10 Min. per `@observe` + `GoogleGenAIInstrumentor` anbinden, um Gemini-Latenzen und -Kosten für die Jury/DeepMind-Doku zu belegen – **keine** eigene Langfuse-Infra hosten.
5. **No-Gos im 24-h-Sprint:** Keine `ALTER UPDATE`/`DELETE`-Statements, kein `Nullable` auf String-Feldern, kein eigener ClickHouse-Docker-Cluster für Prod (Cloud nutzen, nur optional lokal für Tests).

---

## Quellen

- ClickHouse Agent Skills Repository: https://github.com/ClickHouse/agent-skills
- Introducing ClickHouse Agent Skills (Blog, Feb 2026): https://clickhouse.com/blog/agent-facing-analytics / https://github.com/ClickHouse/agent-skills/blob/main/skills/clickhouse-best-practices/SKILL.md
- Offizieller ClickHouse MCP Server: https://github.com/ClickHouse/mcp-clickhouse
- ClickHouse Cloud Remote MCP & ClickStack MCP: https://mcp.clickhouse.cloud/mcp und https://mcp.clickhouse.cloud/clickstack
- ClickHouse CLI (`clickhousectl`): https://github.com/ClickHouse/clickhousectl (Install: https://clickhouse.com/cli)
- ClickHouse Connect (Python Driver + `AsyncClient`): https://github.com/ClickHouse/clickhouse-connect / https://pypi.org/project/clickhouse-connect/
- ClickHouse Cloud Trial & Pricing: https://clickhouse.cloud / https://clickhouse.com/pricing
- Langfuse Architecture & Docs (ClickHouse OLAP & Gemini Integration): https://langfuse.com/docs
- Big Berlin Hack Partnerübersicht: https://hackathonhub.eu / Event-Listing (ClickHouse Technology Partner)

## Quellen (Grounding)
- hackevents.net: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFT7HaP6NZWJw09xLJFBjaBmGJSd3lnWRWm0-ed3CohGPbkby09zXQheRGaRgvyxxjxASFUifP5dPoCcbMTU4YzVx-OVo6UwdCdTorZGrXWk1jsFw2ACP_RQ1VQgUSDT289Y47WCMGZZ9PdnTrShpWbtyKSCSGnIteOtDmajVG3Or-Jwkv58SiHIqEJU-K-mgFDqOGk8hQCFh3mAzmW-5N3wvKGFxKC0iDw
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGSVSNfMLR27Ny6y2lk-6b7zslXuP5TmSkYsfQnCYCXwCU3LlnjQ5xmOoFEtcfLlX_Q53hL7CjPlj1KhVvlSDCofyYz6Ye0HkGvMPVGVyunASrF1EIL8J4nKtoHUZCBGO4AlbenQCE4YRA=
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEtaeZkv6_ssChhTBWD7HSfS_rLCIx2pO-8kUg2oUe6Y-c8zn_1N1NU8sHa_5bDbyzQIcS9uwgGt1SHfZ_698o331Obb2M3CTSe8muSQmD6jMj7ux39zKvoNzxZp0k2AUVddgkXoYWF7naWLDrRULQutPs4aJW8SRMgbLNdzsKu0xqtgZOEkvwk5h3XwRxdXj0=
- novaquantlab.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHSHWDBEth2BFmsMtzMWntmcQiI4XMqna2D7np29PZwkAvLxCKsHXXSIK0CIl-8_9dkpZzjyY0IuVr67PAUIrFA-eWcZaIjWpLpW7NgR1lLBhz-Hk18QnDERgyr8Gh4V5pj7cPSoBtRUW82dhoov8MN-vSqHS6Lo0UpgBbCsLLZ2uRD4Pd_bdA56CcmLU7eLSegqRsf-sbIS4qe0FJ11WjVdADQ8VGjjoP0YnFURHMO08PTxMBZBYRPoeubvWDucGWUYsnsSDOIiXxNYSxrjNmR
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFC6RSETEa2gjvZD7byjQGwjdhNlJNXW_XinKd3J8ThZDzQtr22UifgbqiDDPh3apl6ZK2T4xhz85LP4XOB7ot-pt4IRnvuHAQjSZef-wNb5jbOxVLP-eXrzvN1Gv5vumNDo1t5sFjRQPyKWPZGxF8l6Lef6LITO-EnouX4wbQUs1Hc
- langfuse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHLIcJsqaLoo4Kjeqf9EULKSaGdLnGqMHStHEThb8tzb_LzTqJ2qekzc4eKuJueHW_xD4DdP6BSyI0qR91UJIYNtT-HbOzwAN94aOlagqTbh2Xo5Q5tKdjOawjXX3OOGb6Gal40KCBR3Nn44O52GUSt1CvcSV_8PM7LwaRcxMU=
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHnLGiipnFYIwyMBM5r1Tp4alsmKQJtQRXg8lmCcVkfD65RpOwExnQrisbc8KodFCghKJRkq5ECs0cltuo4qtgCDyZANrq6sowad24mXut_WjLIWqVkEmL-BIBK-R4bL5qWWEhkJlb8b66g-hs=
- adk.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEWT_1j0KPNlzlGpSAqHr8MVfuIDQ2O3OVpqqqN6HTAMT1Dhp29D14phtvkWiC3lFMJX3XHHz3mvf1PZGR86cc_9BIhgttRX4O2dVdJiu4xAfL8HRi6Wa90-hXo43lO
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHFDGllyn_AJ0vCrysXSPzB_lSPWyrMNp-Hcu1gLkxfnwuZ7hORt9CvjGf8O6WvSeMRPcIXgKZVv2G59I-yLsZivBMtz7CgW88mSduy5cMi
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFRBNHEffcTBFO96RaSTVmx91iYn0FuRlpr6y68U_9BNl-7BYreEVCIR6rbjzyvX1KrDpSd-TOudcTHjSiUrgrbSpFZsXYdEp7ibVzeyetIvdhHUeqrfH3I-7PzDw_mJBk4uSpc1YEgWlgQ6DLRttQUQ_oQpjsw
- hypequery.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEzSV3FGlrux2UHz2Cqbam-X1cuMRmv0hyGdQgDyyR-t6P4lD8NjFgOnZJQTKMQm8PZYM-sS0Knpj2z3_bsSN_TTKI3qnqRlyxSHvsSJAUXyRQwWOMdE8kYiK5VqVueC3cOnqI9
- decision.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQExnLSbk7dz6yKyeMWiurLjB1wcFf0-t4dUvt5X6fj0hYQD3-ctCB4oirwy3Z7FYo__KkeGGVIiVdQfeTM1a8XmCi1Kshy0Lj2XhAFIKD5o8IHlk-kav6qmlV3u3ohmQjXuENDuivsjkfvw6yzyaOIBVgn5G4Ttg7eY0A==
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF4Cqlh-w2CJS0r5t-9cB5qcviWS169wBIJ1D69LHqYu_OLP-iBteU91gHUN_01WhkoqiDmzLOMPZsTf1UEHtuPMhNgciqqL0pv3QfvGIYHleOWDiPVpBhxt9YRy-myKhGyB97nWW3LK_OBfLTjQipnKBWVOUR1YTBHHmOEN0KNkIFz7ZkV31W7RqV-nAAO
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG-xlgLMgwF0ZAtEXM5Q751gXkBrp1Q3UD2A44RKVu82O_PCN7UIqgYRoiGn5U_HuM_dsI0aROjFWr5M6YQwpm13n_4RSWFBCMbwfmoTYV3a9JZqYEfF5EaW1R2PRwKk2vwcQspC5cIAlSHnlei0DvB8BE6WLMuC78iqlCYOaBSkFt-kdnJGopD
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHmqS_45-rYYFpeQ8DFyC05KMR4NxZ6VURScaq8vPA_787MQzXaA6nyJW4wEpV8KownbSvhIIRQ316HK2k5MY1KgR04n2FTQ1WVJyMMYpyAsGRPOQw4yrSzf17wZCDrSD8=
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGafcV08HcjybnIGIwo5KkXz7iWUD40DJhfycDUmOPu9AlNNlClMFEpj9FOQgu3L4681VZOlxoqIDy1X7ZhtD_n8H875nIZsk5KDqvbvPPFJrZEl8o3tpqRUv0fJbNCD3MBbL7Egr2k39o=
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF5lapTD4Xr5IFZOUpPlfPHNsag1YpFUmtol4lY8uPlmoVIdgH0kLRMcXP2M1x8y_-iO2xb3AX_xV1u0J35aokZlhjUQmmL93FPFxsYX-DmnjVwP35mSSqbTSvHkawpPhRvupHf_Ll8zUEQnHDRgOnL9JDOhSwM
- newreleases.io: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG_uWeKWqCfUG29kJEi5wbMUWNbCwM1rRAaFRiTR6oSAsqnIreoutQTquf6SJAWGbSyOwldPb8vionEVdES8Xr6xbDxV7iZ8WS0ZM0a9GmXFrIThCFWIerQUW_z3GwD4aYAp4bwOJnI7SzAy2tO8Ix9fHQbpMF9OiX3sVjxo5Qu9vtuUKvjsNnihLc8cw==
- dev.to: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHrlW4--Kcd7GwhuxZTYLm6W_1o4at9TP2zhX7rR0M03ZRRj0i5kjBDz6kpBFjpngVHoBkjuGICftMCgoxmSaJ9nYEV6gQiOauYiDQV-mbu-ntfOBTltcgy69YSx6K18-qW6NPXxE8zxIve7WFQbl1U3Dwm-EuM7gFZ5hZabWk2PVhTnAlbeKV8EPxonjenl87RtcSPpsTYFfD_qFXqHVv-XZ_hxopZDuJUsnbQ1Ho=
- csdn.net: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFwmYyE4Z5ppxWsvD6QMZ-Qco00Bx96VnrNcrZD0uPpfyLI0VuN2ZWVrFAfue9uuauFwd8MDOaqq0nkLlLEAXR1L6rC9Gf-CS9c2xsjkkmMB49xJrDHski1NxXG06fXYwr4gLSs_99XyCCSaCiHEM4iydHQbqg=
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHyrb80uZdzRu2KsOtJPFhHn7dIK11WYvEPJsyVTMd7IVAWQaWbJ1hVc9uNILJVLFyZ8SRQqvO8iPRUYMU5ZJZzxkwMz-J6SOPtA92PGUlCzRtKYqadpA9PmIZvr0_4LBzMJs337OxJI_F0MxcLF3bAOSd8uuM=
- novaquantlab.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFs3cy2iSwPJyt3FUMzK6wGi_xSNaXKbSjHMi_qjO3aaNtPVFoR8ZD9S4f-6ifixcQSHixDTsFDyqXv7Gt1eHqbZ0RDYPfr1MyqZFVfQabP5cKRIFs4CcpEH3RN5F2bJVfc-ptSBTJNGXP1k1P6MGk9o7i42u43R4HFLIGnTdgT8A3-iFyQaltyvJPHbQfTgVXv-qZFPzcC1gIadL2GYXbx-XMylRvVnNeO_Npyz2ZBEGHP9ZmtQyO8kVMsc5HvrdiXZCj08YZIjqxutqlJqaVi
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFA9GcRaSKX440sTEuXhju0vDoxf8vq6vyrHmljrye3Bf37dD7_hmVxfKe3XvxoVj3Jxy99_IiPKILNqGG67N6m6pGpe9tuqMnjWqTdNUnIr1xnxhBn35D2ZvDjfulOJzG6tlAqFu7cVKSFUVCyv-SaOzgWb3aYeOSdQCEsuldd98MIkoB8
- medium.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGmX04RAj9gfWS9-MnjSS-oyEezCZL6ZPOQG2ML1XIsHGr96HNYpVkUyF0-3M8SLVP-dz2gkZKC_0TISz8gnuT8YXInGfcDe2KpGQFz-ulF0mrWBDncnpSLydtIfMljsVQcGdHanbO-d199Hq22jAKXiS07wk6o--KG0WDa_TpBSukvhS5FOG5Owx2yoqqTUJtUHHeq2VoIjagf6-WgIn4KfM3BK9pa8yD0Ch6omTkzw65eONzKXh9EDIQG_w==
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGbWYyZBh3Rc4wkIlWXkb4wYcyx4IpEILvBXm03qakZSEyAJwgN6T2TCGhoe2AjK8Ipp4R8gQUdSZY_ORX2vbCne4digBhHuABDRoMBBVM5NpP7F4njgdn-E1saZl2hjw8=
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF-4bRRhUb3BI_8SoSo7hXnBO3B_sL2izGSSuZghkfGii73BnUJeNh-tKYk33uJdJjS10stIqt3eGox2zXSdolSGN-aETTp4h-lXH_9GRtaRczyLg2q4So2CsCnoDR20KAzFT1UdRsMUCdy9lKjZ8nPhp0z
- substack.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEnGBTddYXpNUoRR_8iV5j66IO4o8khBKeKlMlogSZHC8BlJqqC1LRnjDbG3c6CvIiobVC-JNw7xmQWqBLabc7qp-HIFqKy36euUuQeMVbX6bll7e1PNwB5GyjIWYzFgCnKc48Ar6XrLES5S3zYfehcnzy_bF1tqJorMijfUAa8Ig4riA==
- altinity.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGNmsGxOV6TofllDUdp7Si7w4NFSbGQlLigxbCMhIufNW7jrLX3jRp8BD5ytZp9hqfs2Sl9SvE5ensIdsOpK1wh3IWZ_UYE6rKuygerqNn61u-xMKc2qb2M_cZu1xFb30g7lgPX3InK36Jfv6tOgaKuE1gOs8azg_nq2wm5DnrEkyHym3iAaQL4LJXJxduFJv9KBjDM
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGJUU8-SvS0Dg3hhXiMNp1_y2DYXgaUiyyuu7pNH3pXY7kZh-eZK3cxzkYKwQFQ31uWezAkWkVJo3p-61jr4U_-Q3qSV4zRu6sh73gVHUmude7nPmrmXF5lLKxkEVBPP8_n2hoewH3tI95LvDiL4wbKYd2CAg==
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGKPZ2JygkC6HocqOezXgN9ESib6k4R09sGPAZPj9UZlMPUaDccfrmiVJqZMwHiBwtcWvpu0MswgmVC43Xso0Was42dNX0lp6Dh4RyM2ccFw3aoLTrTNCgT0LU8_QhkhlAvBy0cK-P32rUDYUYhZmGV7ptgM2DAlCNEnTms-Pk=
- hypequery.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHla6AlcYUWAUvh28CS9JRMUL0KgeJ3wTnsGfqr9Fw2wR0ju_vTY3mbQQf0JL4sZO1qc29_DTQwVAzQEed1iZjf7c6zXH8AG9DU9xmbvu26S-lsKSx42g8xUlVgBhshmlpUVmgBRvV6oXAOvlxNcI72
- docker.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHT0HuBlze6LfIJMVC9RhAANt-GcVOuA_f2Rqkj7tDt9eLVN6XAsIFbTC8_F2GUKQYNMSZ4zuTDjUtSP9P96aM7nC_EDsZr64qc9duLob-fwfIv77Z_1wXlcIvpTL61a8rwXQ==
- agenttaskatlas.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEnsP5U488fdgsF02M9AAYqfuJWDKuPWz2gNSCe72RQD7CEiXXEqOIzYixkphQLFgMSbZ37MvPTNWkrF5SA6qvVcI9m4jF5iyODArZIKpGsxrJLy1fxshiSmRzQOXAXAUlJ27YQMhpy-iUojWUM-8geeo-Q-jg6_-zm
- clauderules.net: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE3Gn64HeaLDRzvO0qtuCpqSAn-KNu4GhMGFFWp53ZB5vVr-fcXJ8ogogxY8hsgx1jKr9-MYpT4anI8qNankqekFXrhEnLvgj6KTox0xgjekVK77uZYwRqKBGToCFg1WmS5n4PAJcWMLjWO
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHgB25iiTyajIA5FxiB4OmMofenXiS5AJPmWDlXdLiN296OWDVwEm5sgqhotLYIfFy_WiGaCqrHFYJ8J1bjZQdmfD74kOyE7UW2CucPwu7qg_-woU-22wckkElcHsW8D3ch760ywyDY-Y93dHs=
- langfuse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQELbRMgMisEWoEZh8-x2DLZzRB482-Gu204zFKbdxtaCg94RReqpW95e5Hm9p2ibvysdh9SC0KL7u8mlKjAz4GHErYFQJlf0Gv3tPRn2r2ulJwqWNldYfyY7HJ9PtY_hguoiIj8X-w7inECH9Lgxff8ji1kVg==
- langfuse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHfRaIF3K4QNYng_N_wvF8YNLB7QKM11oPI3KTvwXRduUcnMITKgP01dYoHTIzSC2bH3kg9Y6ZJ42kFIq7kOK7rZNrAGfwc_-2QTuALC3fzwZBin4KwYARQMNrx_g_ZFAs-wMLN5ATvePcVP1bC09Z08yVO-JDH7jutgQ==
- enterprisedna.co: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQENa3tGpYCxrnjsoF3nUnmTDwOXDka2ezVa40lJOEj8jLT9z1zWOeuV5GKpdn2fbZhrwRyUrZ0t14EnOfps9ebP4382WY0ZcuXXKMGG894DIG6XneVeRVXXZ9F88qIoKOysxlmAl2wFgnTrgBVUutTfdL-jwRSnBW4Lob4=
- pondhouse-data.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFbUGaYFSC5XEqdVgogf-IzFOU4oQHWRhvkUBYSoLpG_83b3slx0Qnnqw4RtJK9EjhmsNnRUAfMxBwr4LEnqvQaY5Gd9Q8dFoT57-Skx6KVVJ0k_JKOJl2bTA_FrW-W1iuwZ-L3i2gOCy29u2HVqA1gMEZOaDnUSrIt
- enterprisedna.co: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH3V6rBxRWfRknJRNJEHTutxjseg59H9yAK5DarZBqJD3G6bjWnMP_xI3eaedpJ_Dg5ZAcxMIoPa5gXtQNfmAqTP2CkiwCFYseP7tIWEj6V-Vj5A2nLBUbxwx6pej-owTREvKoVrCLv8gO79IcTyscP0-bg9n_UbI8=
- langfuse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHVy6gXXR80e3a8wTOU6EY4CzzHjGJH5W1QGCmqqK_gc_3abA6f86k6MWXw_RSTdHNPFRzNr7WW-P5Aul5Fcao_4oqNQJppcNuSjtMVyL9di7NfgWqJ-TZi77LxpZ362cS99I_WI2Dr8ortpio=
- langfuse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG7fQCmDgzj7HQZgHXgyvKbVT6Gpi8vdR5MQROBPjZyjO0CYPn2RiTfomTPyer2MXt-QAhUTwxkbCIuFetfGBxsCP_8TS-0PhnSYzLFPa9PMOCeIIlNWuyGddizTxI8rqW7K5vAT7_Ott_pizxJ3VbUn2X_lg==
- aadarshadhakal.com.np: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFMmBlKu3Nm5IN3MkLXtd-22SGMGNEC0tKrJdH494P1pHl0Kvlw7vCwPcEz13n9CLlk_C6dFDJsNS_Nweoh2QvwF-yEUHz1gpWXQkClxXsUn-EtQBhXr7rpnRULk5kxfuNm5jalpWCOPK4AQ_h7B15ZKg==
- google.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEK8taT6FYJn7RRfRvGXx0X3-R83wwXbovYLme1as32yALFBCb-K5rWND1EIi-lEVS3AlixJSEoiDxSToby5k1he2ryYSk66Emt7gxrrrSNbOrVVD6ovBX59eYL06qHViQ3Md5REYD6i88OA16vLbuofFOv1xPUIJQVHa4hgrHozW0M4G7vURYyxFx8A2eUVBImjnBTxmnkuwqUOgbmv8IIk-qujJUjdJvKcKITH7yzmuHvPS-LaGDSScTM3GNvE7vCUsJvbAKRrxC2
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF2_MkdtkDO2uVasIzYJ0vIB3q8fzoIrE2OZEd4ybaiBNazBoXdeLpGtrARcyN4dlNRc3IZhW_rvQAiPGHx3tvyGHvq_qQ-YnZzRD6gMqt59Vlvw3xqQaXNNSmu9EkNwZeqTsaxPND0YLh_aswMcQWhLFXIPWo=
- clickhouse.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHgBATkHTMcuHYpIxgl2bH6Y691RoMnvyRZgC_MOsaMQEzGJ3R4OilszjTnPfis88iFonOZK2MUQ-UCbLoXFeQEzZznoRAVmXsRzaPVe_D92Vz70tVQVrZpWV0vP3ClCHWk-_Tr60OJSviqIPDvfA==
- youtube.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEH0N0rHBBMS5PSeJp9YaFoqLvLQLsTuSodyhfLBkmZTN_eNNBOvf9gaRVqLqlQXXbzAV0rYhYnheMI3BHgcHbCEa2O2hYfZOXJZBL8tE6Z696ShJQYwAX8FqLpgA4XxUjD
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHskNsiiWtQitNBoe2p_p2u5XopIxhXvFhAjJn-vfGk0RFKvvX3Wkh5L2HTupfD79EBlflqS8vFyzrF29R5S1z6vE3ZabJrnJPljLu-Mr8dwN6Fu_gxDzicCz0x54iKhdcIIW2thr6kkc4jyIeFl2atqxkphJ_-nl184k2hWxYHE5VIEDM5lOMW-28QMa3v6LGYVDu3
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHfoCvhKolq8tpv-lpWGSLuKtKLVUbh--LwnGyYU0QbcE49snT9CuiGIHpHmxdtJW2Fc4h8YgP92jGX_f_eAH6PtOQYMnFYNqoydjg0-ahw9hBovSGBIealPnWGkiktsBki0g==
- pypi.org: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFLx2SnUVYMLYwceoLxQrdKTtDod7aAbDbhmJrwpSauqt4ObhHmnXlp9KtMpqEXRDdVVTzGnVyNSrAJfIfHxmpkklW2AieNbZSwsC4tIaL-53Rts72Hp6bNpiF-tmJE5T6yNg==
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEVZ_BlT85HMAe9Y8cq0h2kRj_TlTyznCOrKwuunFBzFm81ohoxHpFCydZD9K7HjY2TdomI_jlEZSovTNI_qKut-BnVDX8lQ4GhvSSyKYgb3ounlVP4pK2inQH95tOP8vl9Hu_g87U3cGQ-4W-K_38eNC4lp5eVwx8vxTQ-yH-KBgmAA4Sjd79ZP4LCrbjC9QBr-F_c
- nuxt.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGpGG_6v0p8tQZZdm1hwrYnepXxE33f8uS11SYMIKZ_YeVFMMY-sSR9Ney1nbZK-qakcLbY8WUYvXySRATJJz--MBSJhibOPBSrqjExI0W42iCHpTZQJeo=
- hackathonhub.eu: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE1vrm1Y2_qRC5mKPl6rTpq1xJ5WoIYa_IieudgiVFQoI_5tmJQDt81XBsTw4DQWi5MSuP0qKyTQLitDjtOlU0x4a8x9NahaM0CDAkox9k58lQKZaFfrVLGSYEJKKaBY7-DN4hzrjgZNjBlaVHKV3rzlRMQ71xUPKuIFi0OKVK1AbNwBFZWqCNTzVn2WlJeoNgvyw==