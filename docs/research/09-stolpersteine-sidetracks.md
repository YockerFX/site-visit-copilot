# 09 – Stolpersteine & Side-Challenge-Strategie

## Teil A: Stolpersteine (Risikoregister)

| Stolperstein | Wo | Wahrscheinlichkeit | Folge | Gegenmaßnahme (konkret, < 30 min) |
|---|---|---|---|---|
| **Inoffizielle Audio-Pakete brechen Expo Go** (z. B. `react-native-audio-api`, `@mykin-ai/expo-audio-stream`) | Mobile | hoch | App startet nicht in Expo Go; erfordert Custom Dev Build / Xcode | Ausschließlich SDK-58-Bordmittel nutzen (`expo-audio` `useAudioStream`, `expo-camera`, `expo-sqlite`, `expo-file-system`) – Smoke-Test in Stunde 1 auf Demo-Handy. |
| **iOS `expo-camera` fragt unerwartet nach Mikrofon & crasht** (`AVCaptureSession`-Bug) | Mobile | mittel | Absturz beim Öffnen des Suchers, wenn Mikrofon-Permission noch nicht erteilt wurde | `mute={true}` fest auf `<CameraView>` setzen oder Mikrofon- und Kamera-Berechtigung beim Start sauber nacheinander abfragen. |
| **Expo Go `--tunnel` (ngrok) im Event-WLAN blockiert** | Mobile | hoch | Handy hängt im Ladescreen (`Failed to download remote update`) | Plan B sofort testen: Handy per USB an Mac + **Reverse Internet Sharing** (`192.168.2.1`) oder eigenen Smartphone-Hotspot für Laptop + Testgerät aufspannen. |
| **Expo-`useAudioStream` liefert 48 kHz statt 16 kHz** (iOS/Android-Hardware ignoriert Zielrate) | Mobile / Gradium | hoch | Gradium STT versteht nur Micky-Maus-Audio oder wirft Formatfehler | Beim ersten Audio-Buffer `buffer.sampleRate` auslesen, im WS-Handshake ans Backend melden und bei Gradium explizit `input_format=f"pcm_{sr}"` (z. B. `pcm_48000`) setzen. |
| **Gradium-Audioformat & Chunk-Größe passen nicht** (Default `pcm` = 24 kHz STT / 48 kHz TTS) | Backend / Gradium | hoch | Verzerrtes Audio auf dem Handy oder abgehackte Transkription | TTS explizit mit `output_format="pcm_16000"` (oder `"wav"`) anfordern; STT in 80-ms-Frames streamen und am Turn-Ende `send_flush()` nutzen. |
| **Gradium Free-Tier-Session-Limit (1.500 Zeichen TTS)** | Gradium | niedrig | Fehler `1008: Session is too long` bei langen Antworten | System-Prompt für Copilot-Antworten auf max. 1–2 Sätze (< 250 Zeichen) begrenzen; Hackathon-Credits rechtzeitig im Account einlösen. |
| **Gradium erkennt deutsche Bau-Fachbegriffe falsch** (`Hausanschlusskasten`, `Zählerschrank`) | Gradium | mittel | Copilot meldet fälschlich fehlende Slots oder falscher Text im Transkript | `json_config={"language": "de", "rewrite_rules": "de", "keywords": {"words": [...], "boost": 3}}` beim Setup übergeben. |
| **Gemini `503 UNAVAILABLE` ("high demand")** (häufig bei `gemini-3.8-flash` / Free Tier) | Gemini / Backend | hoch | Komplette Foto-Triage-Pipeline bricht mitten in der Demo ab | Exponential Backoff mit Jitter (1 s, 2 s, 4 s) + Modell-Fallback (`gemini-4-hydrogen` → `gemini-3.8-flash` → `gemini-3.5-flash-lite`) + `MOCK_GEMINI=1`-Hash-Cache für die Demo. |
| **Veraltetes Gemini-SDK / falscher `response_format`-Parameter** | Gemini / Backend | mittel | `decisions.create` fehlt (< `google-genai 3.2`) oder Structured Output scheitert | `uv add "google-genai>=3.2"` pinnen, `gemini-api-dev` Skill laden (`npx skills add google-gemini/gemini-skills`) und `response_format={"type": "text", "mime_type": "application/json", "schema": ...}` nutzen. |
| **`gemini-3.8-live` Backup ohne Structured Outputs** | Gemini | mittel | Live-API gibt unstrukturierten Text statt JSON zurück, falls als Haupt-Pipeline genutzt | `gemini-3.8-live` nur als reines Voice-Backup einsetzen; Checklisten-Logik immer getrennt über `gemini-4-carbon` / `hydrogen` fahren. |
| **ClickHouse Cloud TLS/Port-Fehler oder IP-Blockade** | ClickHouse / Backend | mittel | `SSL_ERROR_SYSCALL` / `Connection reset` auf Port `8443` | In Cloud-Console *IP Access List* auf `Allow from anywhere` prüfen, für `clickhouse-connect` immer HTTP-Port `8443` + `secure=True` (`9440` ist nur Native!) nutzen. |
| **ClickHouse `AsyncClient` / Sync-Blockade & `Idle`-Read-Timeouts** | Backend / ClickHouse | mittel | FastAPI-Event-Loop friert ein oder `read timeout` nach Idle-Pause | Ausschließlich `clickhouse_connect.get_async_client(...)` verwenden, Events pro Besuch als Batch inserten und bei Bedarf einfache Retry-Wrapper um `query()`/`insert()` legen. |
| **Aikido SAST/SCA-Findings durch fehlende Lockfiles & f-Strings** | Backend / Backoffice / Aikido | hoch | Abwertung bei "Most Secure Build" durch ungelockte Subdependencies oder SQL-Injection-Flag | `uv.lock` + `package-lock.json` sofort committen, ClickHouse-Queries strikt parametrisieren (`{id:String}`), `@aikidosec/mcp@latest` für Agents aktivieren. |
| **API-Key versehentlich ins öffentliche Repo gepusht** (Gitleaks scannt Git-History) | Backend / Mobile / Aikido | hoch | Disqualifikation bei DeepMind & sofortiges Critical-Finding in Aikido | `.gitignore` für `.env*` vor erstem Commit anlegen, Aikido Secrets Pre-Commit Hook global installieren, `.env.example` nur mit `your_key_here` (keine Fake-Keys!). |
| **Expo-`EXPO_PUBLIC_*`-Variablen leaken Backend-Keys ins Bundle** | Mobile / Aikido | mittel | Keys landen im Client-JS-Bundle und lösen Aikido-Secret-Alert aus | Mobile App kommuniziert **nur** mit unserem FastAPI-Backend (`EXPO_PUBLIC_API_URL`); alle API-Keys (Gemini, Gradium, ClickHouse, Vonage, Tavily) bleiben serverseitig. |
| **Mobile-Offline-Upload hängt im Event-WLAN während Live-Demo** | Demo / Mobile | hoch | 14 Fotos laden 60+ s hoch, Timer läuft in der 2-Min-Demo ab | Fotos auf max. `1280px` / `quality: 0.7` komprimieren, Offline-Queue mit lokalem Demo-Preload-Button ("Demo-Begehung laden") absichern und Backoffice-Demo gegen vorbereitete/gecachte Fotos fahren. |
| **Zeitverlust durch Scope Creep / zu viele Side Tracks gleichzeitig** | Zeit (23 h Rest) | hoch | Weder Kernprodukt (Mobile + Backoffice) noch Side Challenges werden bis So 14:00 fertig | Striktes Timeboxing: Kernprodukt bis So 02:00/10:00 funktionsfähig machen; Voice entkoppeln; Tavily/Vonage nur als isolierte Zusatz-Module nach Kern-Freeze. |

---

## Teil B: Side Challenges (sortiert nach Aufwand/Nutzen)

> Hinweis zur Quellenlage: Die exakten internen Bewertungsrubriken einzelner Sponsor-Tracks von Big Berlin Hack 2026 sind öffentlich im Web **nicht gefunden**; Sponsor-Übersicht und Event-Agenda stammen von der offiziellen Eventseite. Nachfolgend sind die verifizierten Partner-Fakten und die Bedingungen aus dem Team-Briefing zusammengeführt.

### 1. Google DeepMind – "Best use of Gemini"
- **Was die Jury verlangt:** Einsatz von Gemini 4 (`Neon`/`Carbon`/`Hydrogen`), `Decision 1`, Managed Agents oder Multimodalität im Live-Kernpfad; öffentliches GitHub-Repo, saubere Commits, Dokumentation der genutzten Modelle, keine geleakten Keys (Co-Host *Frontier AI Models*).
- **Minimal-Umsetzung & Aufwand (~0,5–1 h zusätzlich zum Kern):**
  - 3-Stufen-Routing fest verdrahten: `gemini-decision-1` (Live-Foto-Qualität & Slot-Triage in ~200 ms) → `gemini-4-hydrogen` (`thinking_level="low"`, parallele Foto-Fakten) → `gemini-4-carbon` (`thinking_level="medium"`, Checklisten-Grounding + Cross-Modal-Konflikte).
  - Saubere `MODELS.md` / Abschnitt im `README.md` (welches Modell wo + warum `Decision 1` statt LLM-Text für Triage) + konsequente `git commit`-Hygiene ohne Keys.
- **Konkreter API/SDK-Aufruf:** `google-genai >= 3.2` mit `client.decisions.create(model="gemini-decision-1", ...)` (`v1beta`) und `client.interactions.create(model="gemini-4-carbon", response_format={...})` (Details in `05-gemini.md`).
- **Stolpersteine:** `503 UNAVAILABLE` auf Free-Tier-Keys, fehlende `google-genai`-Version (< 3.2), vergessener Key in frühem Commit.
- **Empfehlung:** **machen** (Pflicht – ist ohnehin unser Kernpfad und Co-Host-Haupthebel).

### 2. Aikido – "Most Secure Build"
- **Was die Jury verlangt:** Screenshot des finalen Aikido-Security-Reports; das Projekt mit den wenigsten Findings gewinnt (*"Secure everything devs build, ship & run"*).
- **Minimal-Umsetzung & Aufwand (~1–1,5 h verteilt über 24 h):**
  - GitHub-Repo sofort in `app.aikido.dev` verbinden, globalen Secrets Pre-Commit Hook und `@aikidosec/mcp@latest` für alle Coding-Agents aktivieren.
  - Python mit `uv.lock` und JS mit `package-lock.json` locken; FastAPI Security-Header-Middleware + enge `ALLOWED_ORIGINS` einbauen; **kein** unnötiges `Dockerfile` committen.
  - So 12:30 Code-Freeze → manuellen Re-Scan anstoßen → Screenshot mit **0 Findings** für Slide & Submission sichern.
- **Konkreter API/SDK-Aufruf / CLI:** `npx -y @aikidosec/mcp@latest` (Agent-Tool `aikido_scan_paths`) bzw. GitHub-App-Scan in `app.aikido.dev`.
- **Stolpersteine:** Ungelocktes `requirements.txt`, f-Strings in ClickHouse-Queries, Fake-Beispieldaten mit hoher Entropie in `.env.example` (Gitleaks-Fehlalarm), Vergessen des manuellen Re-Scans (Free Plan re-scannt automatisch nur alle 3 Tage).
- **Empfehlung:** **machen** (sehr hoher Nutzen bei minimalem Overhead; sichert gleichzeitig DeepMinds "keine Keys"-Regel ab).

### 3. ClickHouse – "Best Build on ClickHouse"
- **Was die Jury verlangt:** Konkrete Kriterien öffentlich **nicht gefunden**; Partner-Positionierung *"The leading database for AI"* – erwartet wird ein architektonisch sinnvoller Echtzeit-/Analytics-Einsatz statt bloßer Key-Value-Ablage.
- **Minimal-Umsetzung & Aufwand (~1,5–2 h):**
  - ClickHouse Cloud (`eu-central-1`, $300 Trial) per `clickhousectl` aufsetzen.
  - Append-Only `visit_events` (Belege, Triage, Flags, User-Overrides) + `eval_runs` + Materialized View `mv_visit_flag_stats` anlegen.
  - Backoffice-Eval-Leiste oben und Flag-Zähler live aus ClickHouse laden; optional `ClickHouse/agent-skills` + `mcp.clickhouse.cloud/mcp` einbinden.
- **Konkreter API/SDK-Aufruf:** `await clickhouse_connect.get_async_client(host=..., port=8443, secure=True)` → `ch.insert("visit_events", rows, ...)` und `ch.query(..., parameters={"suite_id": ...})` (Details in `04-clickhouse.md`).
- **Stolpersteine:** Port `9440` statt `8443` im Python-HTTP-Client, synchroner Client blockiert FastAPI, `Nullable`-Spalten oder `ALTER UPDATE` statt Append-Only.
- **Empfehlung:** **machen** (zahlt direkt auf unsere Kern-Story "lückenlose Belegkette + Live-Evals" ein).

### 4. Gradium – "Best use of voice"
- **Was die Jury verlangt:** Konkrete Kriterien öffentlich **nicht gefunden**; Partner-Beschreibung *"Real-time voice AI API for voice agents"* / *"realtime voice API, App die zuhört und antwortet"*.
- **Minimal-Umsetzung & Aufwand (~2,5–3,5 h):**
  - FastAPI-WebSocket-Endpoint `/ws/voice/{visit_id}` mit `gradium` Python-SDK (`stt_realtime` + `tts_realtime`, `eu.api.gradium.ai`).
  - Deutsche Stimme `Ronja` (`6XwZeudK_gn719g5`), `language: "de"`, `rewrite_rules: "de"`, `keywords` (`Hausanschlusskasten`, `Zählerschrank`, `Asbest`), Semantic VAD (`inactivity_prob > 0.5`) + `send_flush()`.
  - In Expo Go: großer Tap-to-Start/Stop-Button auf Screen 3 (und nach Foto-Aufnahme) → App hört zu und antwortet per Sprache: *"Verstanden. Foto vom Hausanschlusskasten fehlt noch."*
- **Konkreter API/SDK-Aufruf:** `client.stt_realtime(model_name="default", input_format="pcm_48000", json_config={"language": "de", ...})` und `client.tts_realtime(voice_id="6XwZeudK_gn719g5", output_format="pcm_16000", ...)` (Details in `03-gradium.md`).
- **Stolpersteine:** Sample-Rate-Mismatch zwischen `expo-audio` (oft 48 kHz auf Hardware) und Gradium (`"pcm"` = 24 kHz), Rückkopplung (App-Lautsprecher triggert eigenes Mikrofon → beim TTS-Abspielen Mic-Stream pausieren!), instabiles Messe-WLAN.
- **Empfehlung:** **machen** (größtes Alleinstellungsmerkmal gegenüber Reonic; aber strikt vom Backoffice-Upload-Pfad entkoppeln, damit die Hauptdemo nie an Audio-Problemen scheitert).

### 5. Tavily – "Best use of Tavily"
- **Was die Jury verlangt:** Konkrete Kriterien öffentlich **nicht gefunden**; Partner-Beschreibung *"Connect your AI agents to the web"* / *"Real-time search, extraction, research, and web crawling"*.
- **Minimal-Umsetzung & Aufwand (~1–1,5 h):**
  - Nach Checklisten-Erstellung 1–2 gezielte Hintergrund-Abfragen über `AsyncTavilyClient`: z. B. bei erkanntem Altkessel + Bj. 1968 aktuelle **KfW-458-Förderboni** (Klimageschwindigkeits-Bonus) abrufen, oder bei Asbest-Verdacht offizielle **TRGS-519**-Pflichten nachschlagen und im Backoffice als *"Live-Regelcheck (via Tavily)"* mit Quellen-Link anzeigen.
  - Ergebnis in `visit_events` (ClickHouse) als `source_type="tavily"` loggen.
- **Konkreter API/SDK-Aufruf (`tavily-python`):**
  ```python
  # pip install tavily-python  (Free Tier: 1.000 Credits/Monat, Dev-Limit 100 req/min)
  from tavily import AsyncTavilyClient

  tavily = AsyncTavilyClient()  # liest TAVILY_API_KEY
  res = await tavily.search(
      query="KfW 458 Wärmepumpe Klimageschwindigkeitsbonus 2026 Voraussetzungen",
      search_depth="basic",           # 1 Credit (statt 2 bei "advanced")
      max_results=3,
      include_answer=True,
      include_domains=["kfw.de", "energiewechsel.de", "bafa.de"],
      country="germany",
  )
  ```
- **Stolpersteine:** Ohne explizites `search_depth="basic"` kann Tavily automatisch `"advanced"` (2 Credits, langsamer) wählen; schlechte Suchergebnisse ohne `include_domains`-Einschränkung (SEO-Spam statt Behörden-/Herstellerseiten); Risiko von Web-Latenz im kritischen Pfad (daher nur asynchron nach Pipeline-Ende ausführen!).
- **Empfehlung:** **nur wenn Zeit** (sehr leicht nachrüstbar als 60-Min-Sprint am Sonntagmorgen, falls Kern + Voice stehen; sonst weglassen).

### 6. Vonage – "Lock It Down with 2FA"
- **Was die Jury verlangt:** Konkrete Bedingungen öffentlich **nicht gefunden**; laut Briefing: Trigger → OTP via Vonage API → Verifikation → Ergebnis. Partner-Beschreibung: *"Communication APIs for voice, messaging, video and data"*.
- **Minimal-Umsetzung & Aufwand (~1,5–2,5 h):**
  - Passender Trigger für unser Produkt (ohne Uwes "< 1 min Onboarding" kaputtzumachen!): **Freigabe-Gate bei `HIGH`-Flags / Auftragsübergabe** – bevor ein Planer eine Baustelle mit Asbest-Verdacht / Zählerschrank-Tausch freigibt (oder der Hausbesitzer das Protokoll vor Ort abnimmt), wird ein 4-stelliger SMS-OTP an die verifizierte Nummer gesendet und geprüft.
  - FastAPI-Endpoints `POST /api/2fa/start` und `POST /api/2fa/verify`, Status als Event in ClickHouse loggen.
- **Konkreter API/SDK-Aufruf (`vonage` Python SDK v4.x+):**
  ```python
  # pip install vonage
  from vonage import Auth, Vonage
  from vonage_verify import VerifyRequest, SmsChannel, StartVerificationResponse, CheckCodeResponse

  client = Vonage(
      Auth(
          application_id=os.environ["VONAGE_APPLICATION_ID"],
          private_key=os.environ["VONAGE_PRIVATE_KEY_PATH"],  # oder Private-Key-String
      )
  )  #

  # 1. Trigger: OTP per SMS senden (EU-E.164 mit +49...)
  start: StartVerificationResponse = client.verify.start_verification(
      VerifyRequest(
          brand="SiteVisitCopilot",
          workflow=[SmsChannel(to="+491701234567")],  # Optional Fallback: VoiceChannel(...)
      )
  )

  # 2. Verifikation: Code prüfen
  check: CheckCodeResponse = client.verify.check_code(
      request_id=start.request_id,
      code="1234",
  )  #
  ```
- **Stolpersteine:**
  - **Trial-Mode-Falle (`Non-Whitelisted Destination`):** Im Free/Demo-Account blockiert Vonage jede Nummer, die nicht vorab im Dashboard als **Test Number** registriert wurde – Jury kann bei Live-Test nicht einfach ihre eigene Nummer eintippen!
  - **Silent Auth funktioniert nicht im Event-WLAN:** `check_url` erfordert zwingend Mobilfunkdaten (kein Wi-Fi) und Native SDK → nur klassisches SMS-OTP nutzen.
  - **Auth-Verwirrung:** `Auth(api_key, api_secret)` funktioniert zwar als Basic Auth für einfache REST-Calls, für volle SDK-v4-Nutzung und `SilentAuth`/Callbacks ist aber eine Vonage Application mit `application_id` + `.key`-Datei nötig.
  - **UX-Widerspruch:** 2FA beim App-Start widerspricht dem Ziel "Uwe (60) startet in < 1 Minute".
- **Empfehlung:** **lassen** (oder nur als allerletzter Baustein, falls So 10:30 alles inklusive Gradium + Tavily stabil läuft – Aufwand für Account-Setup/Whitelisting/SMS-Zustellung im Verhältnis zum Story-Fit zu hoch).

---

## Zeitplan-Empfehlung bis So 14:00 (Start: jetzt Sa 15:00, 23 h Restzeit)

*Hinweis zum offiziellen Event-Schedule: Sa 19:00 Dinner, So 12:30 Lunch, So 14:00 Submission Deadline.*

| Zeitfenster | Fokus | Konkrete Deliverables (Definition of Done) |
|---|---|---|
| **Sa 15:00 – 16:00** | **Setup, Hardware- & Security-Basis** | GitHub-Repo + `.gitignore` + `uv.lock` + `package-lock.json`; **Aikido** verbinden + Pre-Commit-Hook + MCP; **ClickHouse Cloud** (`eu-central-1`) + Tabellen anlegen; **Expo Go** Smoke-Test (`CameraView` `mute={true}` + `useAudioStream` `buffer.sampleRate` auf echtem Demo-Handy per Tunnel/USB). |
| **Sa 16:00 – 19:00** | **Gemini-Kernpipeline & ClickHouse** | FastAPI-Pipeline: `gemini-decision-1` (Triage) → `gemini-4-hydrogen` (14 Fotos parallel) → `gemini-4-carbon` (Transkript, Checkliste mit Fakt-IDs, Konflikte); `MOCK_GEMINI=1`-Cache; Batch-Insert in ClickHouse `visit_events` + `eval.py` schreibt in `eval_runs`. |
| **Sa 19:00 – 19:45** | *Dinner & kurzer Abgleich* | Pipeline-Output (JSON + ClickHouse-Daten) gegen 2–3 reale Testbesuche prüfen. |
| **Sa 19:45 – 22:30** | **Backoffice (Web) im Shopify-Muster** | `Vite + React 19 + shadcn/ui`: Sticky Eval-Leiste (live aus ClickHouse), Besuch-Detail (`/visits/:id`) mit 2/3+1/3-Grid, Flags/Konflikte oben, Checkliste mit Inline-Beleg (`Sheet`), Slot-Foto-Nachlade-Dropzone (`Hausanschlusskasten.jpg`), Reonic-Export-Button (`REST API v3` Payload). |
| **Sa 22:30 – 01:00** | **Mobile App ("Uwe")** | 4 lineare Screens (1-Tap Start, geführter Foto-Scanner mit `Licht AN`/Overlay, Voice-Screen-Placeholder, Ampel-Abschluss), `56–72px` Touch-Ziele, Offline-Queue (`expo-sqlite` + `expo-file-system`), E2E-Upload ans FastAPI-Backend. |
| **So 01:00 – 08:00** | *Schlaf / Ausruhen (oder leichte Schicht-Übergabe)* | Mind. 6 h Schlaf einplanen, um am Sonntag fehlerfrei zu debuggen und zu pitchen. |
| **So 08:00 – 10:30** | **Gradium Voice-Copilot (Side Challenge)** | FastAPI WS-Proxy mit `gradium` Python-SDK (`Ronja`, `de`, Keywords, `send_flush()`), Anbindung an `useAudioStream` + Mic-Mute während TTS-Playback; Demo-Flow *"Foto vom Hausanschlusskasten fehlt noch"* testen. |
| **So 10:30 – 11:30** | **Entscheidungs-Gate: Puffer vs. Tavily** | Wenn Kern + Gradium rund laufen: **Tavily** KfW-458-/TRGS-519-Check (max. 1 h) nachrüsten. **Vonage 2FA weglassen**, falls noch Bugs in Mobile/Voice offen sind. |
| **So 11:30 – 12:30** | **E2E-Probe, Modell-Doku & Polish** | 5-Min-Probelauf auf echtem Handy + Backoffice (inkl. Fallback `MOCK_GEMINI=1`); `README.md` mit Modell-Doku für DeepMind finalisieren; Aikido-MCP-Check auf alle Files. |
| **So 12:30 – 13:15** | **Code-Freeze & Aikido Final Scan** (*parallel Lunch*) | Feature-Freeze; letzten Dependency-/SAST-Fix pushen; manuellen Re-Scan in Aikido starten; **0-Findings-Screenshot** exportieren. |
| **So 13:15 – 14:00** | **Demo-Video & Submission** (**Deadline 14:00**) | 2-Min-Screencast (sicherer Reonic-Demo-Pfad + Gradium-Voice-Clip + Eval-Leiste + Aikido-Screenshot), Repo-Sichtbarkeit auf `public` prüfen, Submission abschicken. |

---

## Quellen

- Big Berlin Hack 2026 (Event, Partner & Schedule): [The Delta / Big Berlin Hack](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE2AA0XrM-Yjx_a0xNewzBO0W1hCoNFcFqjcCKxtCIC7DKyyd1_95xjyqtZ60WmY-g5bYIhTCwSw720L5r5m9dl3XaTpYZhS325AEbCbKiBLho3DYWNkY67gSsjzGUDobn7JsI5bR0Uv8eCm6eGfWKt9tbIyloiXM9tEqF5U7sG4EM=) · [Luma Event Page](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEBgSYvY-GQdVMCDFDsynG4fT_2dYFx67lkK6oDGXrpOy0cempSWL-DFwL4lnFSpCqqw_P_SGwfkW8xRgKiWgGyICNP46fJCIWSnhKk8JKUUDGgUA==)
- Expo (`expo-audio`, `expo-camera` iOS Mic Bug #27984, USB Reverse Internet Sharing & Tunnel): [Expo Audio Docs](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHVh5IrK7K4in1krhvUQo_1bH5wrlbpTgBvr_nXti2ii8eLce1TOoMzt72nLLXPEQDOVwIS3DBX3GGjruNqHpZCgp0RDlYwRuyWSLEWJeotTKAhK1UYumPl15xBNhf_139Mig9yTA==) · [Outspoken (`useAudioStream` 48 kHz Hardware-Fallback)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHh3QqcSSE-LH3Tiu6vfpBZePLphhoOoOsHISsq63mj1WOC4pWTPw56jGawO6nlAxLwQfoawc_3IKCA3qd19ie605pDKVIA6hyh0_s8C_8IbH6R-nM29EcljOmwyS-tJVyOV4Iw6Wzz627NdtMMdBeYzMo=) · [GitHub expo#27984 (`mute={true}`)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFIP7z-Hn-_RnSUaIRiq9SBXMgJpBgftY6jL4L0zdvA4gnDTUlHIJTuoVO6-xU8232blEnSIArMR7LKEVD3Hucmi4Aaf9fhSpMdzbtqlKxpXwym1Y73nr3JcE5R9Eh1) · [USB Reverse Internet Sharing (Reddit)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGMhoh7uYDehBw48FZ-V32LJEHT_imhR5PdMHy2DqdbUW9GqoL0BaYCB-_8YeSzXBK_Vq4H3D55-BedaHIu-qYyG4tSnIpDDI-qkIukYiZPkgDEOFxcHB_dmJY9T4PZ87xAAoLMVwk-i0O8XnBAcbEgA32x1qVTVpqUTN8AFof6oIrXVzOTegyni7M8YbKllg==) · [LocalCan Expo Tunnel Analyse](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHWoJP6c_ocrGOA9Cdj2YKXJNwTFUlsmwgAaTVtBDrj53GxNrDhx8u4mLMPCC_WkArygm-6nm0V0i4MAyH5ibMm02qKbjPsCO2XrTwBJgyON8LM71km1VFY-L0Yd9SWkXllzAaPtayaf165tGgu2_a7Z77THwCq)
- Gradium (Audioformate, Limits, STT): [Gradium Limits Docs](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG3oG_lS5CjWfKc4v7RE7B1y10oCMMqaBhNLxGioOfvdmTOTf06HISUs8Gauedq8LVMBSjvBPLppEoPRRCKwA7h2T4ML2aNpLfwD5RRVRBkWPXiFppmK1579hM=) · [Gradium STT WebSocket Docs](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH7ZQvzFAucXU1fIcXrEEmPVkIG9IDgMiWK37BOMa5WePJSihCU449s3wuqfHV-yzfgOc3FIkU7gwUrCTMBtTGee2_GJG2KGwqKY1f4ff878IZ5piFErnnO7G7DzQ_PFLjNSg==)
- Gemini (API-Fehler `503 UNAVAILABLE`, `3.8-flash` High Demand): [Gemini API Errors Docs](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFeMkLuqKrPdIquuF6zl2nAPlDbQYEGZJIdiWZP2kkVAg9kXAFZGTOkIUV2_6b_TS2eXkMTSiok3uHWGxLrhUIpTBHtkedfVPqDpDo90UKDMB_0WbPwLW8iGG8bBoz6_ag=) · [Google AI Developers Forum (`3.8-flash` 503)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF7LIhqtL4nXCRRTEL5jKnw7lvy5Mh3A3uQzbzcRduJwQIvEvFG74qlLYd821PQ6ZPpCTJqKXW6vjyCefF1p3CxelfDw6IO5aO2YEFIRUAyFiv18-7aLTBI-pSO-P7NpUEeTl6Z8L7hPCLSU3yuiuA9jtcQsUsHhB2IAu7za__foGCAoAwmZ53OgFcerxkVQig=) · [Data Studios 503-Analyse](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE-RDlQNXdI06uKjHKtGxBjy3baucrCGr-2hFoF4IbplhMn42xFoewNes7c9RMM-PsebrNdoKBx0n00l9A5jxkreqhUU5-191LVrH8hYxmTTmGgwHmus9OM4U5a-LoVtKsQp1sBwb_wf0N96morqzyf_ljwsbHlb01wSfe9de57p804SVcc6hJXFw==)
- ClickHouse Cloud (IP Access List, Ports `8443`/`9440`, Read-Timeout): [ClickHouse Access Troubleshooting](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFnDkJQRGMyj_W6RuinqAovEicLkN8TaCbDaD5h9GehXW0a0_MkmEloV-uJvDw1yqQ5RlKRv_-sYh7jYpUEbsH5DG66QQsO-leUO-VkENro4RmGCBGTkBRMtWe9lFGdBhCxZow9IUlq9AuFaC9Zad1XhdQZx8ck7HoD8N_MrbTdD8YJIpZvt5xwav1G4hahBYLDYh12lIR7LiRl1PmDoinW-tMIureKxw==) · [Setting IP Filters](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHLvPzzTZsAxf2NSVfXTMzg_YdljylUkWJgslF7o55D0rz-2o6SCXnEHUU5--1KDgj9_yoe4pMuJ2bH18EybQZuMbyOYdTKj1Oingmk9vr-N5h_y1X9upkrozOSEY3H2gV3aV_MPEwg0gFQIbOCPiCJXUHnLhfOjSDeewkBUeHjHSfr90jQ53FF4idnZfkr3C4=)
- Vonage Verify v2 (Python SDK v4, Auth, Check Code, Trial Whitelist): [Vonage Verify v2 Reference](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFFQF2iwZCVacXk7VwE60Jzn9OSrVV1HID1hcVqtFfqBlRnN6fJYRxpT9fPyxZDjt9P_k24PP-5SKOXAfRh8BDMHMX_dbWB1MVynMc8L_IY-tNjvh7UUqwKJJLM6GPkBlRpkxM=) · [Vonage Authentication Guide](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHg9zDI5LoeZxBiutzKecvMn0ktzArA-8z1hFqKSPHTb4wMEJP3v1m-ONzJWBPyr68cI9M4LcRMcjcwo4zXuxvUJnZ8KCBVcWoVYR6QPDS8UipkdmFAXuerEn8ThnYGfFGemISBCsg6B69P3r9h6OeluXB1CQ==) · [Check a Verification Code (Python)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFUTpkqS1Q-lAo_V9GEjHLYpJTlX2NCwuUv7cgthJo-5QO-5kKCP5DTRR-ahHUJCiCDH3jREiHpIVXVF7UeBp_wBa1J0Vj0JjMPmJjHBcZbwIJR_go3ZS-Cjo-JLUVcc4yjbhOlUTWpxkF8lKA7Oo-L7OXL2wjnnsKRSRiYEA7ZBbZWqpo=) · [Vonage Python SDK & Code Snippets](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFN37M38ivstEvAyQIn7nqW7agSYr7X8tjU4Vmnh4_0evb_CzXrLECt3LckucdqRJyNhUylKPqEhqOfQ2cPpQLdU-jhteMCz4k5uOTblt9her9G3PrHQY-ewXLiygxX6d4prbuO0FKc-Eve) · [Silent Auth Cellular-Requirement](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE2HWdutegVDIzo0kcajYYLQmfOk517mFYGraYp_NK6XZLuOExMYRvwSDamov0ixzY-JwuPSBLU5o3kwYpmTqTvWjJgwrPdv74QdbOy-DFyKo1ZUbHo-yb6ef3hTd6fCtkTWXqF9ZKQIzF_vuALH2zvtmqgflFxUwDlttjwA10P1ls7frghOfgJVvMJHwBZbPIftvzxqOeTmbBZcxh7qD5Moed4xfwPxtFWXRlE9hqkge-t4RlCNd-IwWpC1W872v-24KaG7gl1umyXUAEvi22b3-RSOWZF8CecWLEU1heKoTHv_LJS5g==) · [Trial Demo Mode Whitelist](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHhz06lcKTOgE1kifJNwtabkTVaP3SE9qzktdQdTEgxIhlhRO3pDoXgxroBlsesXkIfb2dehkr7XRD3SmhQO_dhOjde6yshNOfJKhOuUPRkF7_Sl4JyyIqDzA==)
- Tavily Search API (`tavily-python`, Pricing/Credits & Best Practices): [Tavily SDK Reference (GitHub)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFHQjPNEt4bvV60lRLavUe1mJyv661nPIEWshbSR0iEmJ6pMFGderZSaN7Pkv3ffkQbGJFp5bam8YANor1haiMPepxOtdF18HP6KXVp-EFmMSDr41esxnAZeHpulcQyDcrXkiwEiD5kHrB7_3qPxnwYb0yCOvfLSve0Pef1WN0VZ63iZRlk1my5Ihcdq3geKvmJ4w==) · [Tavily Credits & Pricing Docs](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHJyU8btXHpPRntqA9zA0mxbgu3JJJREGWn5ShSiuwBL3_ZxKE7MLvziZhOJ-rTUIsJZ6m-lE2FRgIPCXqre47FA88-NX-tlDpxZnkQ1c4uGVULIuqJLSQa529d22LO7Ttqfo5gyR2aNChe6dB7) · [Tavily API Guide & Search-Depth-Falle](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG2-S0P8JMOad7KqjzjuwFBR8EQgvc4VFzchgcHs5DAnAdOyL3W2zDcBQpvjL_vw1qODPwte3rYn_ZpBQTwl8mjiw52XgXoDk_XvY2wEmCkWGsAil1E2g_SBTp_tf_WspxNwy3FzQgEwBYwBsX_DVA=) · [Tavily API Latency (APIs.io)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF-E99BcQxkohphIgPKD1AJVtk8gCQEWi2_QUeBphf8mwaUhPsHNGK1c2-BwTGP4ynXetVb2iy-zuh7fwXBYBcohQ49TOzRpP6iogiET9c03JgDfXQkYaA=)