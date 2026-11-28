# Gemini-Ökosystem & Modellwahl (Stand Nov 2026)

## 1. Gemini 4 Modelle & Gemini 3.8 Flash im Vergleich

- **Gemeinsame Basis der Gemini-4-Familie:** Alle vier Modelle (`gemini-4-carbon`, `gemini-4-neon`, `gemini-4-hydrogen`, `gemini-4-argon`) teilen dasselbe API-Schema (`client.interactions.create` oder `generateContent`), ein **1M-Token-Kontextfenster**, **64K synchronen Output** (bis 1M via Background Long Decode) und multimodale Eingaben (Text, Bild, Audio, Video, PDF).
- **Wichtige API-Änderungen bei Gemini 4:** `temperature`, `top_p` und `top_k` werden ignoriert – Qualität/Latenz werden über `thinking_level` gesteuert. Explizites Context Caching (`caches.create`) wird nicht unterstützt; **Implicit Caching** greift automatisch ab 4.096 Tokens mit 95 % Rabatt auf Cache-Hits.

| Modell (`Model ID`) | Speed-Tier | Thinking-Levels (Default) | Preis Input / Output pro 1M Tokens | Free Tier | Kernstärke |
|---|---|---|---|---|---|
| **Gemini 4 Carbon** (`gemini-4-carbon`) | Deliberate | `low`, `medium` (**Default**), `high` | **$2.00 / $10.00** (Intro bis **30.11.2026**; ab 01.12.: $4.00 / $20.00) | Nein | Stärkstes Reasoning, deckt Diskrepanzen auf statt zu raten |
| **Gemini 4 Neon** (`gemini-4-neon`) | Moderate | `low`, `medium`, `high` (**Default**), `xhigh` | **$3.00 / $15.00** ($0.15 Cached) | Nein | Frontier-Qualität bei schnellerer End-to-End-Ausführung & Orchestrator |
| **Gemini 4 Hydrogen** (`gemini-4-hydrogen`) | Fast | `low`, `medium`, `high` (**Default**), `xhigh` | **$1.50 / $7.50** | **Ja** | Nachfolger von `3.8-flash`: >5x weniger Halluzinationen, parallele Tool-Calls |
| **Gemini 4 Argon** (`gemini-4-argon`) | Schneller als Carbon | `low`, `medium` (**Default**), `high` | **$2.00 / $10.00** (bis 30.11.2026; danach $4.00 / $20.00) | Nein | Älteres effizientes Frontier-Modell (Okt 2026) vor Carbon/Neon |
| **Gemini 3.8 Flash** (`gemini-3.8-flash`) | Vorgänger-Flash | `low`, `medium` (**Default**), `high` (`minimal` = Fehler!) | **$0.75 / $3.75** (Intro bis 31.12.2026; danach $1.50 / $7.50) | **Ja** | Günstigerer Vorgänger, aber höheres Halluzinationsrisiko als Hydrogen |

- **Exakte Millisekunden-Latenzwerte** für die Gemini-4-Modelle: **nicht gefunden** (Google dokumentiert nur qualitative Speed-Tiers *Deliberate / Moderate / Fast*).
- **Ultraleicht-Alternative für Massentriage:** `gemini-3.5-flash-lite` (Speed *Fastest*, `minimal` Thinking, $0.30 / $2.50).

---

## 2. Gemini Decision 1 (`gemini-decision-1` / Decisions API)

- **Was es ist (Release 11.11.2026):** Spezialisiertes multimodales Entscheidungsmodell (Text, Bild, Audio, Video, PDF bis 262.144 Tokens), das **keinen Text generiert (0 Output-Tokens)**, sondern bis zu **1.000 geschlossene Fragen** gegen einen gemeinsamen Input in einem einzigen Forward-Pass bewertet.
- **3 Fragetypen:**
  - `noul`: Ja/Nein → kalibrierte Wahrscheinlichkeit `0.01–0.99` + `confidence`.
  - `choice`: 2–255 Optionen → Gewinner-Option, Wahrscheinlichkeiten je Option + `confidence`.
  - `score`: 2–255 geordnete Rubrik-Stufen → gewichteter Score + `confidence`.
- **Latenz & Kosten:** **150–250 ms End-to-End** (50–100 ms Compute bis 16K Tokens). **$0.10 / 1M Input-Tokens, $0 Output** (Free Tier im AI Studio vorhanden; Hinweis: Produktiv-Apps im EWR/CH/UK erfordern laut Zusatzbedingungen Paid Tier). Kein Batch-Endpoint, kein Context Caching.
- **SDK-Voraussetzung:** `google-genai >= 3.2`, `api_version="v1beta"`, Endpoint `client.decisions.create` (REST: `POST /v1beta/decisions`).

```python
import base64
from google import genai

client = genai.Client(http_options={"api_version": "v1beta"})
with open("foto.jpg", "rb") as f:
    image_b64 = base64.b64encode(f.read()).decode("utf-8")

result = client.decisions.create(
    model="gemini-decision-1",
    input=[
        {"type": "text", "text": "Baustellenfoto einer PV-/Wärmepumpen-Begehung."},
        {"type": "image", "data": image_b64, "mime_type": "image/jpeg", "resolution": "medium"},
    ],
    questions={
        "unusable_quality": {
            "type": "noul",
            "instructions": "Ist das Foto unscharf, zu dunkel oder verdeckt, sodass Details nicht erkennbar sind?",
        },
        "slot": {
            "type": "choice",
            "instructions": "Welcher Checklisten-Kategorie entspricht das Foto?",
            "criteria": {
                "dach": "Dachfläche, Ziegel, Garage oder Carport",
                "zaehlerschrank": "Zählerschrank, Sicherungskasten, Verteiler",
                "hak": "Hausanschlusskasten / Panzersicherung",
                "heizung": "Heizkessel, Wärmespeicher, Warmwasserbereitung",
                "wp_ort": "Außenbereich / Aufstellort für Wärmepumpe",
            },
        },
        "asbestos_suspicion": {
            "type": "noul",
            "instructions": "Sind Faserzement-Wellplatten mit Asbest-Verdacht sichtbar?",
        },
    },
)
```
*(Schema nach offizieller Decisions-API-Doku)*

---

## 3. Managed Agents (Antigravity)

- **Was es ist:** Voll gehostete Agent-Runtime in der Gemini API (`agent="antigravity-preview-09-2026"`, `environment="remote"`). Ein API-Call provisioniert eine ephemere Linux-Sandbox mit Code Execution, Dateisystem, Google Search, URL Context, remote MCP-Servern, Credentials-Proxy und eingebundenen `AGENTS.md`/`SKILL.md`-Dateien.
- **Modellwahl:** Standardmäßig `gemini-4-hydrogen`, überschreibbar über `agent_config={"type": "antigravity", "model": "gemini-4-carbon"}`.
- **Bewertung für UNS (24 h):** Für die Live-Demo-Pipeline (< 25 s für 14 Fotos) **nicht geeignet**, da Sandbox-Boot und autonome Agent-Loops unvorhersehbare Latenz erzeugen. Nur als optionaler Hintergrund-Job (z. B. PDF-/Report-Generierung) sinnvoll – für die DeepMind Side Challenge erfüllen **Gemini 4 Carbon/Hydrogen + Decision 1 im Live-Kernpfad** das Kriterium schneller und stabiler.

---

## 4. Gemini Live API vs. Gradium

- **Gemini Live API (`gemini-3.8-live` / `gemini-3.8-live-extended-thinking`):**
  - Bidirektionales WebSocket-Streaming über `client.aio.live.connect` (`api_version="v1beta"`) für Audio (16-bit PCM, 16 kHz in 20–40 ms Chunks), Bilder/Video-Frames und Text.
  - **Latenz:** Als „sub-second conversational latency“ dokumentiert (exakter ms-Medianwert in der Modellkarte: **nicht gefunden**).
  - **Deutsch-Support:** Ja (`de` ist unter den 99 unterstützten Sprachen; per `system_instruction` fest auf Deutsch fixieren).
  - **Stärken:** Native Barge-in-Unterstützung (`"interrupted": true`), `custom_vocabulary` Speech Biasing (bis 1.000 Fachbegriffe wie „Hausanschlusskasten“), Proactive Audio und Function Calling (manuell via `session.send_tool_response`), plus `gemini-3.5-transcribe-live` für reines Streaming-STT.
  - **Kosten & Limit:** Free Tier verfügbar; Paid $3.50/1M Input (~$0.0053/min Audio) und $21.00/1M Output (~$0.0315/min Audio). **Wichtig:** `Structured outputs` werden in `gemini-3.8-live` **nicht unterstützt**.
- **Abwägung gegen Gradium:**
  - Gradium liefert extrem niedrige EU-Latenz (~49–70 ms erste Chunks bzw. 214 ms Median-TTFA) mit explizitem Deutsch-Support und ist **eigene Side Challenge („Best use of voice“)**.
  - **Empfehlung:** **Gradium bleibt unser primärer Voice-Stack** (STT + TTS für „Uwe“ vor Ort). **Gemini Live API (`gemini-3.8-live`) als starkes Backup**, falls Gradium-Credits/-WebSockets Probleme machen, oder falls wir zusätzlich live Kamerabilder + Sprache in einem Stream testen wollen.

```python
import asyncio
from google import genai
from google.genai import types

client = genai.Client(http_options={"api_version": "v1beta"})

async def voice_session(pcm_chunk: bytes):
    config = {
        "response_modalities": ["AUDIO"],
        "system_instruction": "Du bist ein knapper Baustellen-Assistent auf Deutsch. Nenne fehlende Fotos.",
    }
    async with client.aio.live.connect(model="gemini-3.8-live", config=config) as session:
        await session.send_realtime_input(
            audio=types.Blob(data=pcm_chunk, mime_type="audio/pcm;rate=16000")
        )
```
*(Codebasis nach Gemini Live API Python SDK Quickstart)*

---

## 5. Structured Output mit Bildern (Interactions API)

- **SDK:** `google-genai >= 2.3.0` (nicht das veraltete `google-generativeai`).
- **Schema-Syntax (Breaking Change Mai 2026):** In `client.interactions.create` wird `response_format` mit `type="text"`, `mime_type="application/json"` und `schema=MyModel.model_json_schema()` übergeben (`response_mime_type` gibt es nicht mehr).
- **Bilder einbinden:** Inline Base64 (Gesamt-Request < 20 MB) oder über `client.files.upload(...)` + URI.

```python
import base64
from google import genai
from pydantic import BaseModel, Field

class PhotoTriage(BaseModel):
    slot: str = Field(description="dach | zaehlerschrank | hak | heizung | wp_ort | sonstiges")
    usable: bool
    quality_issues: list[str]
    facts: list[str] = Field(description="Nur direkt sichtbare Fakten mit Detailangaben")
    flags: list[str] = Field(description="z.B. asbest_verdacht, alter_zaehlerschrank")

with open("foto.jpg", "rb") as f:
    image_b64 = base64.b64encode(f.read()).decode("utf-8")

client = genai.Client()
interaction = client.interactions.create(
    model="gemini-4-hydrogen",
    input=[
        {"type": "text", "text": "Analysiere dieses Baustellenfoto für eine PV-/WP-Checkliste."},
        {"type": "image", "data": image_b64, "mime_type": "image/jpeg"},
    ],
    generation_config={"thinking_level": "low"},
    response_format={
        "type": "text",
        "mime_type": "application/json",
        "schema": PhotoTriage.model_json_schema(),
    },
)
triage = PhotoTriage.model_validate_json(interaction.output_text)
```
*(Kombination aus offizieller Image-Understanding- und Structured-Outputs-Doku)*

---

## 6. Agent-Setup (`google-gemini/gemini-skills`)

- Das Repo verhindert, dass Coding-Agents veraltete SDKs (`google-generativeai`) oder alte Modellnamen nutzen.
- Enthaltene Skills: `gemini-api-dev` (Interactions API, Structured Output, Modelle), `gemini-live-api-dev` (WebSockets/Live API), `gemini-api-cli`, `gemini-omni-flash-api`.
- **Sofort installieren für unsere Coding-Agents:**
  - `npx skills add google-gemini/gemini-skills --skill gemini-api-dev --global`
  - `npx add-mcp "https://gemini-api-docs-mcp.dev"` (Live-Doku-Zugriff via MCP)

---

## 7. Konkrete Empfehlung für UNS (24 h Restzeit)

1. **Stufe 0 / Live vor Ort beim Fotografieren – `gemini-decision-1`:**
   - Nach jedem aufgenommenen Foto auf dem Handy (oder als Pre-Gate in der 14-Foto-Pipeline) mit `resolution="medium"` prüfen: *Foto unscharf/dunkel?* (`noul`), *Welcher Slot?* (`choice`), *Asbest-/Zählerschrank-Risiko?* (`noul`).
   - Vorteil: **~150–250 ms Latenz**, fast kostenlos ($0.10/1M Input, $0 Output), kalibrierte `confidence` für sofortiges Feedback an „Uwe“ („Foto unscharf – bitte nochmal“) und starker Jury-Punkt bei DeepMind.
2. **Stufe 1 – Foto-Triage & Fakten-Extraktion (parallel über alle 14 Fotos) – `gemini-4-hydrogen` (`thinking_level="low"`):**
   - Extrahiert je Foto parallele, strukturierte Beobachtungen + Qualitätsprüfung per `response_format` (Pydantic).
   - Warum `gemini-4-hydrogen` statt `gemini-3.8-flash`? Schnelles Gemini-4-Tier, Free Tier verfügbar, **>5x weniger erfundene Behauptungen**, hält die 14-Foto-Triage per `asyncio.gather` sicher unter unserem 25-Sekunden-Limit. (`gemini-3.8-flash` nur als Fallback bei Rate-Limits.)
3. **Stufe 2–4 – Transkript-Fakten, Checklisten-Grounding & Konflikt-Abgleich – `gemini-4-carbon` (`thinking_level="medium"`):**
   - Nimmt die Foto-Fakten (mit Foto-IDs) + das Transkript (mit Segment-IDs) und füllt die Checkliste strikt mit **Fakt-ID-Pflicht** (`status="missing"` ohne Beleg) sowie Cross-Modal-Konfliktprüfung (Foto vs. Transkript).
   - Warum `gemini-4-carbon`? Bis **30.11.2026** zum Intro-Preis **$2.00 / $10.00** (günstiger als `gemini-4-neon` mit $3/$15), und Carbon ist gezielt darauf trainiert, **Diskrepanzen offenzulegen statt fehlende Evidenz zu überspielen**.
4. **Demo-Absicherung & Repo-Hygiene (DeepMind Side Challenge):**
   - Bild-Hash-Cache (`MOCK_GEMINI=1`) für alle Gemini-Calls einbauen.
   - Im öffentlichen Repo sauber dokumentieren: Welche Modell-ID in welchem Schritt läuft (`gemini-decision-1`, `gemini-4-hydrogen`, `gemini-4-carbon`), keine API-Keys committen.

---

## Quellen

- Latest Gemini Models & Choosing a model: https://aistudio.google.com/docs/models / https://aistudio.google.com/docs/choosing-a-model
- Pricing (Gemini 4 Carbon/Neon/Hydrogen/Argon, 3.8 Flash/Live, Decision 1): https://aistudio.google.com/docs/pricing
- Decisions API & `gemini-decision-1`: https://aistudio.google.com/docs/decisions-api / https://blog.google/innovation-and-ai/technology/developers-tools/gemini-decisions-api/
- Structured Outputs & Image Understanding (Interactions API): https://aistudio.google.com/docs/structured-outputs / https://aistudio.google.com/docs/image-understanding
- Managed Agents (Antigravity): https://aistudio.google.com/docs/managed-agents
- Gemini Live API (`gemini-3.8-live`): https://aistudio.google.com/docs/live-api
- Gemini Agent Skills & Docs MCP: https://github.com/google-gemini/gemini-skills / https://aistudio.google.com/docs/coding-agents.md / https://gemini-api-docs-mcp.dev
- Gemini 4 Neon Launch: https://blog.google/innovation-and-ai/models-and-research/gemini-models/introducing-gemini-4-neon/

## Quellen (Grounding)
- the-decoder.de: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGe1-sn46v6qNdYzIQh9gPgEQ10P7BBmweqjb3RBAWxjBiXwoEnOLfMo52lZrZ1stPvGGTuRBHDrgOrS590slXMvEL5qcKugTC2VWHbaY_nrBR-gZaCj8wM80cob1u1i5XPop0II09gKljfx8OTBnfe6Q0EJtaSsMbK9BRXhPsByqTb3d9IlB1CkSVjaM8QF-m53W78EWVrkJUqTZUVU26q5AcF
- ahmetbalaman.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFkXmsfXATEBpj-Zg_RfWoV7wxCzJIgPESZnQRM6l5_DytFxTVkpuPJJ_JV033bBSxUC2X8sNr98weCfn7Z_qpFWeJQNHVq7Jlol498bi2QmkXU_59kbAkr237nd9izDtJlJzwnp1c0zo8wPF2Qme6IXSn8ZDHTZ-seCs7AKft7bDhgYwuyBVjF5p5onllva6tXH4ZaFagI
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF1HruJTkSo2Gg2P_fffLvrku_z88he4rKk9r3PFGFVwQmr54kyDHgSv_RECkag5qaoATlytnf04jIXLRZ8q60RG1oIBYO1VFarV2HdYWh9Xhrf6p2iojBfiT3Mwm2IE426_-E=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFbQWf_oKVxi9VFXU2p1Xn3694DLTb0B5kLi9ny0jyv5jV_soYwVsFmGrvvWDXsu5hgrmXB8UEIYOWi_BzknBpEArTf_BPCVmtR8_qNcrpvH0zKukYfWoBZk8ty51GoyKhCMPedt3XCRSZ1-4c=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGD9tOT6JuDLAYuOyDgDMXW4oPapTJOjKo8K26SGX9mHUOqKxRmQXtL-yvcEP9uwH5ujF7-o_o6m9kfm6Q9LCUtq-0F_q0mHrgQVyyHIibOvRnQyfjduN7y6Cp5b3dIEM0b5u33My1t
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEcC4vUf4pxoFRiV5iTCmQcUgUsbIKNRPLbdprH1VmndXTOOF09wesyBqldB2RE1BEpxqA_MCUal8qCe1wFyc_R8OxnwvmPo2GdzM98upr8vEy2d-zQH9bAEbtaDMX8m8DYbpUpqJN9QBjL6TdTlW-L2AU=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHoU9hTPfhpBEypIKNC3olR5EIVpYkuOZ4uQ3I3Xv8t0Mz9_6cFG2b5hUap_3vDVI74shzcCrycct3doWwxL2M-f47RRlJqDGqShdx9tjrjwPVBldtOS1gbLbdl2vOI3c-3UeMeUBmNHTNZyO7jtmf_
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGcFhFD7bh-CFCPNsmnPL4_NclPOWLceNNHtCKhaC79VQmF-4C4zEYdpUoIbX2tk-ksc_mPRE1cH0jfMv6F7YMYRQOj2D9cNCSP8ryBAWqdstqBb21sXQ3CaGYmpPkhmsMHBm6nCoU0
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF8y4_ly_citmy-E6xmUI8E48hnp2Qgp33JJne3ZMqIyhI_XGHtevj8pfozR1_pGn_cXuuF81XyaiqiQvorUM9oYTvDkUzVPui3DD2sQI0BYkNZFLBgYcMgtzG0Ngr2zA9C8Y2a
- blog.google: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGtRmdYj2mf6XznktyjMhLf8GkCmRgotJFWEZePj3qY7bSoNF2rFGW8AnbSezRutgMEiaNCC-dRd88z9VZa3YtkX-GqQkJ2ZADhgYXwixBDDv8zvKP_006XHY-hV_uZLIbRQQWrviYzgccixzKml5rkcLhoKSB-enHruzruHRqdIffeMuzViGm3IJfAU_xnH1-OqZZnsem_FzSY
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFLGQtY5UEezJ8_9jsGrDoLN3ephsG_MH0W_z_ugpJS7IryxwChp8RhEXftZhBBDLlwSDGPVzEfNTAwxJE31nDVwiJS8To8_vmdyYt7uVE6YOt1q_HQ6LrfTN-osuw=
- youtube.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEWhGvaEpXo-ULC1KdayhZaykMq4-TtrMEVkBhnsUyrnkoci0VsoNGGlDTbHKEWVPYYlojV-eoCzYJlUCsVhWIuy296qlvPxX8d8R-Zmgo5xUnqf2TWaHsmo1eUDqMpQUGO
- blog.google: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEalSbjPwOOJFJLfrE_LQnE_UcG5FqzkB4SkIv0SZ6Ti0eHhvLTImJ3ko8eo0SjVnZ_rQuW2Y0jd3hT6TwvFOv8uV1mm6BPghblWoOXcXROSCZaaisoKZ6W0Wg3tyyR748GON8FvyOgpZV3je4k-hQNk7aDTYUdo1IrHyAbprcXiLupc4YDR6EYpkcyYDqD9w2p_Hzubjwelg==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFFWVPr779WaOR_E0RtvJiYcD2hWs2H-tQbN6XuawW6sMbMmbVJ4UwGE0cjx6gxn4QFThuIrxmHd0I0X5HlAx-NVCVimUtPXcECQMpVz-T9QxyhsUg2OyfJIZqhbTbbm0BCpvlAGQo=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGWv9ix5FH7owTXmPf-PwgOrVtSpJ4gXUeWpmNeq81IoT6HRXBCpI_WWhdp9VbAaw65r8MdE6VfhFbiS4InB_viuetxpuOu7Hn-g9kztO_Cetf8f4WKBNLKXPyad7TlKHyaCAA1rlXf6COZbe2AxFs=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFqPmghw3YfGz_44R3iFKRglPtDJyKZMGSRDZ-h98xcYrD1EH2q1lCBJGRSNukJd6Oj1w3kJM80UKe1-4vXdkzfoXqjcBbbmXliOWRtMkyK-6H7aQh0LCV4DrTe5r9FiVW_EavYbwqD
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFtk-5dG_ZaTFFM7eCfxUyzZU_dePTN3_JX2eQpOTHOPH06oG3cOYoGALDmvUByVQNeaKDfXkKxPbSzb3cplDqjZg1OViJauZQbhJU6uoJTe4rYDnUoU5QnCWZZ4T6yvg==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEN6-iIPWonWuki-ZOQE0tZ4-5u6sRHBbdLBR9Yzc0V7Tvl25A1ERI4_-D2q0xT7o6ufT1lxUwnW2EoVbnVp3FsUhYQHt98qgXYjS7iEHxjeY3EkBW_nl5ndvCdrhU7
- thecloudcollective.es: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHbTuduTMv3_-XoeumI8eBxlPRpgG8TXFicLpZmiFxTcL-T8HEl1KG3TZZ1MlTtL59y7GBTAhbBfFdbW7iEZ37UbSvbFPxM_FmBlhQ6JsGu1Gy4r0Emn8EzpExL-AAO6wfL7QxH86MF-lvtmsPdx9ta2LcwRxNw5e9LWhHtun_kYkA=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHIF3PiOkWGYT2y-U9h23EDKV3sbrqAkBx0SdJ633LFo1KY5Z7Ip0KDXr7vt910oLdyQN174dQhIKzqUDjoef7lyxC7lGDd2omaC96-pq2LCA-3k_H8d56HIQV5SfU=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEyAbJveYINVbf4jZ6JkrbxcE2yJ1RkMO1KjX1fKIvq12UXOIxah-LoD4Tv2u3uVMXYKIRN5NwvdoAGz0t4j1PuV9qD-gh60q7Pt86bajagN5vQt5EriXelMAiiiAuzGhhuD6jv4BOSDyZwPWPWig==
- cekura.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGHbPssAm1YwxsPUQuGKqnyCruMK-M5LsmgVu1cbkW6YRAxovtaQf1uWMqDmfV7bhm5V-Jun7s7KEah17uJoh-H9kQRurhfSB1CvyIeYtTJrXahZJsMWO6KXKrZXDtByvmDxpc=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQECrZWsbwAhv4lKJNBD9SNYKBRh9WZEwpvkv1Qdc95fJcyjGldRStFmIZI7D4ka5TVpesuYpw8g3p4Cl5Ys_tkZ_Pifz7EAMTEvsp3q50yKyKopnFUVDPgRkDpyeOkwZkY8Tw2AMBNVy72XCMRr3Qg=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHnNeE6DRIhNaPjFaKTiNM02GPVn2wsVcRS9b9yAjb437c5uyXOEMf_D7N09sj4KVeDGNoTX8z5QDZkwZySn0CdTOc01D6o5zL3UkET4fi5pSYhEKIiiYCfRLbi6xaxqEbGpv6_33bASBpF
- kiweekly.de: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEMYr67qzRvfbImEQDdTiOu21thukx1HtcaNNQ1xXadTXJEk8Yq_hkSfpEK12q6abhIWqQ8V6_9kDp-XqnJ_4yzBJYkT3gZeadkPJqpLnYusVQCPeX3iUt_9xL2UbhRNEqnZHL2
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE7D0uWhZX7FBU3Ki9hTcbepcVWvDNCRf1u_XCrjE4j1Yy8iR5SaBZru613uz4CCOSZdXlf1kag4QKWB4FxtCLGuKeL89GX6A7jCL3z3Jx802ruvAlnToOUt2Sva7BKUbrdZ-nm
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGSg_Zf5XtOF7P09ID1wnjNFeJ4b647z8tyBiBbGpj95pNteVbUbJJ5BXlDh-dpYiqR4u-aD2DLQ-tSeJ7lYHeX_eLtmHJCgY3Z6-8-YBAKweIsVOdhygSTus-FHHfCLvtz-YAs6a95hLOL
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGPO0gX_ufc-62Jl2IWjSf2KcycVoHVs5L26XhsUewM3UXPKDhu69iWTYnrFE3fBndH5S_m2HagP3XFjZrOrbfeHpATZnN5UWG3USWSFoSKLvAtbQg930uz5cOBf3I21cX3rupv
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFQCT_wVwpWVqx5yVLZoEFaSlwPxQxPzmUBJqBzWWJQsPCLYTQM5BNVAQkZ3E61F4SCVQI8CbUIS0GSVtJbJTv7xO9qwAiZT_MwpwD9EZub8-ooBEcfZQ==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHZZHVczTtUN3s_KdRJs2DkGTundkUSKv2gk4e0FCmWgIWzAdL81weE-jTFjuk4dnbyDwhmYDdlY73egt0vUNJtMkBl96EaY6zTGkqL_yWUTw0pVYI-9DISCldhDnbB91Z88eeoiNg=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHtj3VyC4gdCzMZ6zt0VCCIRWVJWYqbN7_zCLlzne8y3R8UDvO-CJ6tO7rw-ABjfhGYCc78T5EY5EQf2iMCqtme297zMCAwxpp1ZMxKmbzaykI9wKkfQ_Bdb-NFKiwvcYpp1pU6HVSGig==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEILYysjQz05CNrJFQOwTuKLKcDCLlvBRlCtF2Ie6fzUNsrpIWefFjPrwqKDBjZDG4-XHDKTZizA6qX_XvVoPTS_RkWqLJl_pgOsy2vGikA4B2ilyaYgWuzF_aB_HvOtI5VwNl7L4YYyPpz6irAiYIA
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF4T6BMqpYm0CCNZJPaiHbOe9jYKL1ykH6sGcTAEv4amDWyo419ZuFjKbUuB-pLOMuBzeH5-nv6dTPi2_1pGZGj8GfjqsQfDC6_LQYR-KAoEsnssJHOkgwKEpIV-em9Bk3TBeRI4udZbmeIfh2lrk8=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEZBiii9LeicdoMwSJyKhWM3_Qbfe5-leM6PMu9xULCVqUdu1bNfFtL8N5LIljtJAP3XreRfzuW_2LVMVPI8Od6pxoGKNAof1cFglIeocAeNinH0CjrroLecXWha4jsI4K5P_haoQFldn1QK6k=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF4z0Rhzmc558OeiCVQR8QUTNtv-Jvvz_2_4kU0puXC30UHctvRepV5cjftoHEu0x54go6Rzu6bzeA4M4a9vPZt0nWMDrNdp2cAsNOiCPBB4G0pfNmLbuFEJXbO5LTfAoqWbKe4eeFci76wu4Z3gQ==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEmUzqST2tS0HMxvcwMs0nVoai_Kkm0GNdvUi3-lJwEy8feumT06d5bYbgjsUAFvGKepnist5ByxqeEM39C1H1BjHjUeftkR0cz9JSsRm9_mo1XYjDi8BmBwgbRLr15Zuv-bgHB
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHDvvXtz7q3nW5AwoHeh5xrUc1NxKSqQvB35LDPt9PCCh-jsJZx-zU00kYS2Dg8qO94eGRY6M8SLEaHKPO4BgF3eLuQ-ViD3yxNmJsYBhqy_qmyEOPfEneyP_U1OS4afo9hPc9IhZJNfqarwDApl9Grob5d6lhMyOuTIHvhV_Z9EgA86yDoTrKFyHYcgAfW7aF5HbnvgVJKmRO1EPZhDouAbewO15cZ1bmjvsG5oPt2AsjM5rKlgagHJJ73hB8jMWb5gMcTuNj3_Q_66IYl3RX6V9qTWt4kJuUS9njZwhACJFpnJC23hXDywKRwVoOejLGEEOWWAd66c0AzHjnRdgJwCum6hFkWnfbCO5KnO2nNA54-BIXMaSTV7qv2Sgx1epXNn2fhmCiKh6DxJ0j4aChy1CTVkqNWGfye7PRyXjI2lPBOoSnkQwMkh0f2tIZnfjpiSBzN2oX7Sg==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHpL15Zk262FevU59Ak69qsDLk0pcJlKA7mqrcLeajc7FwMtgieYqB_6hssAFAFv2Tql6A6QY0LeSNefDv3U2U8qViuNC7xj3Q_JPv9n3tOAZI-yLPuwcTZsr3RHmUB_VFfEZck67eJTQROfLA=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE5CL_N1jgBJ9ycnmFabQQFlQLmAzcwPgmPNkjfm8DznfcLKrC6lE8IE1gOFc_HUrzsrSMIV3xo82sniU_DQrm9haJPeaSN4zQl_8E3UUDVA1XtCVqpJFI64BoA1ztN9sApmS45YtPfvkegHlaCVPGYYcqnL5RdoGtmPebpW0hHl5G4WjQ6HVV_wjEmIwvyVHO6SOHAFIZFBJuOOhDP0m9HzrcfrkQT-ALKw2PGWQ_FIeI0MZxxSb89zEYAykhzw1B9vWis5lzoULB23qfKSaIdFNtuZYukN5oAKhHEy4yQd6mMnqTRbCca3sS90heBRw==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFObSsXugqFDunMbfshmeZ2pelKdAI4EGAnjDwAGMVvuZ-o4A7HtE3VEwmjh1S3iN4sJyZnXiY0ImR7Bwq9UjOqrdT_QMlAfizE78QNBGGf4GAwNo6uzPfhBcAL_MZbN9w_dhKVxQ==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHXhpAm1EnOeQspetbp63JLtsflzm3zYyg6vJ-PfhZa1NOxFDjHZt6CKvdcvuyRZ-U0QWV3kUss0aYyy5_97wH8Fr9USTHemr9x3fSYmB3aX-dPjqbNMKoeBKKpzoLuQyG8A6qVrWdf2rDHa4zoG34=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFYLtKUbYE_Ky7HBAGIyh_rYF42-M4lA1hWoLsjpvvZo3xDQ2SezwSv0ZwFn369Z1LdO9wYSUHJXVbCkjTHW2dINKHolu8DuEREkpT809nJi1GlVAyeHVdMd-9tUUD1iEKQiCLMI0TAlOISi4u23g==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH1UzZjVLU7lsOq2ZwMnNcFNiaWSMa4swrGttl3vxREokNhQ1UgkJ22H0WhNbFSeQHv5zYXkzqMf9hMR7Xrm87kxrN81UrBIuf5Lw9wZCi81LASf38CKdR9vNf8143b
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEqiomdDJ5UkuHRBsDDDFTs7cEXSZLb5nK1SP4E0MKtw07QsXWJAhSZqdc1hIGid8gYFtCkAQvJJLEAk-bRF0oulsfn5hobeBLVtG1eJ3YkEthoQuf1LR92MlnstHUx3xp8B8wHcHGHAjFFH87G
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEVDe9_e4Ssnps9a-o4Lboz4VJyMIxlIEinFSd-oS03TtPFNxKj_5VwMp-bvc2DLSx1KkaWfA9QoK2ypM95Us1htexfL66zOmt4dSoVH_9RsWsIjQx3D47ZF9Ln4MIhyD_jyQibF5fhyG2FaijF
- bland.ai: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGPylCqa27QtGww8tMfzK5nadyM67XnQxuAYhbHmIXM0hXuRwdahfxqetmluI4EHciIxKPHls4sxPfcsicrexkmNJpRgEGmy74eQYaL_0DjblEVFdlsu0TjEQQXjKETmFuhyobF-e0jBSG6
- edenai.co: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFlN0T7SMl-SOPe9l_15f2elDYqa72-vQJn_kCqPCsaOCGkx1Z5iAHJQ3EIJHJ-8qbHpiPeHeWa8aq84Kj2bcUON7tq3h7lsCGEBQcYnPHHoKorjG5_hqgAfs69LEk=
- baseten.co: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFMak50Cw4X20cEX1uUkosBpRmN9L-ZpiMQ3uYf-1a2QxBlFROt1bSTKgW0F0A_pJ6Db9CDwQns0H4TOxkAu-_LlVZkfcE8w7gOCAdQKJp4SdsJfN-AtumkbGOPa2uFoZjvw3VikyMrlLDgTVRJS95sZtkFd9wB-xAEg-X8pK1NrHMD4VvQ0Xcb
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE8i_PWvMaITX_8G913ZCVanzcqy_nGMqJrVyUcBZhtrHl6PPlEMKYzrNhganhpnJPBrxWUm9hJD_sK-KiaCOMK3kpAV0eC4EOa_3KIdR-pjhF9b41I8UJDgO-ZRr7aItefCo5K4Qs_xVx6-6Y=
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFwD-HkuB_jo_JI_qUiDuDpN7HpaX5d3iOV4tuQ62SHzyimwW4NEzSJRP9BXjLD8RGH1vXjmvYMI44dORXG5ZZtqcR75ohJsSgE2k3BNgtkDbmdieOXH2JWjYwmbgKX7FytVDwv
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG6d4YrnMw_8UTvocANwkf7DGenU75mw45Gsg1fGKIqKoq1irdxbDPwmZSJG3mvtVJ3YoBGycXPhw8VpycINh6Nhcj7Kkj_aeh9Fraf6R1IU4HMK7grJsVNunjKQsO5LKJqYJTDFqeJCA==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG-2BbyHreWg6gKLGCvTvyZy9fKjXEQwvkx23JR7y4hSrmOnk3yPm7pSldY0LAo-5wjcIed-oSajqXwtFVyhuBNSXtgheEnBAlgstUs77J3MOyP9peSWRxW-gHZ9-CgpZPNrYdXwrjWPjt3TBIr7rmA1Ii767G6QbfU-dRejw==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEVe4yUgbMRhjoBKP-KgM5xYR_2xZbL649VN4xDoF8wNE7MQRPN5FVzI7VVgCx-VYwO8QaR0qLt705x67Gpglhha2Q8K3EdkhJcB6e8OThJmJh3ZHiyB_BN4DA5IAhKvXf2E0Q1sqyUgXzf
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEjIhaYLKplsB9xhNVzN7gGxWgj5QPSGLr1NGu5Dl41hW1O1CCDZtT-cdFeCOVRwvrKDKYk_HnSxRVxQrsDO5X6QbIJE16Z8oidfUhB64TdWdNCIwprUJjjIP0OrVVDUMgrxGOd
- reddit.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFq6gsCqA2JKP_bFQn3Gm6fBSmHeuXxK14Z7rF3Izj07RiafZa2UxaNUZD4m5HFGjrinC6jGSyreRXWSlmA8tlu5CBpoVuOag_pTilzi4Alx5XGTKIjYq7C2KWtl-DEh9M2MVwytluMsfud8m3sli2w7MuIHd2avSZReJIixMZBwBgcI_D6hTi_cAa4WFcv5BYtfAUH-PoqXO3RMS4eSw==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGPRSdyQGeocWPMYYQ0KojZef9JgPWn05V3LRYuvw1Bx_xHLYbLYf0vR4KAK86SYbPEohHFcZRqPGAI1C7IB0ah-R8Vl_ADbLUApd3VhNEtd2CXdr78J8T5-syRbap7BkGjIlE=
- blog.google: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF3fg9ftmsqqDLG9BQk8LGvaZ4ILTzfBhljvHHmmKJ2ugVzNh922JVc9cNN0V12blBbMz90-16owaCRu-5JqXzNHFxbMJCZh7g4Q4T17fYmgp6vfJd7A8g8_02gg8_IWjY3bg7oeyvHEan1QvOp6uzHuumYwOhVyjfNGJwjD66ASc-008Lv_YGVgNNnkq0=
- youtube.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGlPQtarJSaVwH9Lmb2suUsiED_iOSDM5_hoHyHLmjfUTlCMMHJh9twdOwS7YuAubJ5ecsMgLmaF9iGbXI5axlrC4Dc3_9y0um4O2U3xum6GE8vUeebLVQ24KVVvTccbIpk
- voiceaispace.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHBtcOAfrpte2k7DMMOuXKpPsGsOuoX6Jlo6dgBoc_Dp20G1BBbC_G5rZBIbzu5PkZPx3lepWvXNoSKUd61ibe1N0H4L1rZPq8BPibCpTfRyQnUFIi9j7y-7j1W35PnaMW4U0WH-K99XiSohjK4vuY=