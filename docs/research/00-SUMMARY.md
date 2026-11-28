# 00 – Summary: Site Visit Copilot
## Empfehlungen je Thema
- **01 UX Senioren:** Touch-Ziele 56–72 px in der Daumenzone, >= 7:1 Kontrast, 18 px Schrift, 4 lineare Screens ohne versteckte Gesten.
  Tap-to-Start/Stop PTT statt Always-Listening; < 1 Min Onboarding (1-Tap/QR) und lokale Upload-Queue mit Status-Anzeige.
- **02 Mobile Stack:** **Expo (SDK 58) mit Expo Go (TS)** – `expo-camera` (Overlay/Licht), `expo-audio` (`useAudioStream` 16 kHz PCM),
  `expo-sqlite` + `netinfo` laufen ohne Native Build. In Stunde 1 auf Demo-Handy per `--tunnel` testen; Android-PWA nur Plan B.
- **03 Gradium:** FastAPI-WS-Proxy + `gradium` Python-SDK (`stt_realtime`, `tts_realtime`, `eu.api.gradium.ai`), Stimme `Ronja` (`de`).
  Semantic VAD + `send_flush()` + Fachbegriff-Boost (`Hausanschlusskasten` etc.) für Voice-Warnungen; eigenes Side-Challenge-Feature.
- **04 ClickHouse:** ClickHouse Cloud (`eu-central-1`, $300 Trial) via `clickhouse-connect` `AsyncClient` für Append-Only `visit_events`, `eval_runs` & `mv_visit_flag_stats`.
  `ClickHouse/agent-skills` + Remote MCP (`mcp.clickhouse.cloud/mcp`) aktivieren; Langfuse Cloud (EU) für Gemini-Traces.
- **05 Gemini:** 3-Stufen-Routing: `gemini-decision-1` (150–250 ms) für Triage, `gemini-4-hydrogen` (`low`) parallel für 14 Fotos,
  `gemini-4-carbon` (`medium`, $2/$10 bis 30.11.) für Grounding & Konflikte. Kein Managed Agent live; `gemini-3.8-live` nur Backup.
- **06 Aikido:** Repo sofort verbinden, Secrets Pre-Commit-Hook & `@aikidosec/mcp@latest` für Agents aktivieren, `uv.lock` + JS-Lockfile committen.
  Parametrisierte ClickHouse-Queries, enge CORS/Security-Header, kein unnötiges `Dockerfile`; So 12:30 Code-Freeze für 0-Findings-Screenshot.
- **07 Backoffice UX:** `React 19 + Vite + TS + Tailwind v4 + shadcn/ui` (`satnaing/shadcn-admin`, kein deprecated Polaris) im 2/3+1/3-Grid.
  Sticky Eval-Leiste oben, Flags/Konflikte links oben, Tabs (`Checkliste` | `Fotos` | `Verlauf`), Inline-Beleg per `Sheet`.
- **08 Reonic:** Kein CRM, 3D-Dach, Heizlast oder WhatsApp-Bot nachbauen; Fokus auf belegte *Consultation Checklist* + Live-Lücken/Konflikte.
  In Reonic-Sprache pitchen und Export-Button für Reonic REST API v3 (`X-Authorization`) im Backoffice sichtbar machen.

## Entscheidungen, die wir jetzt treffen sollten
1. **Mobile-Zielgerät:** iOS oder Android mit Expo Go in Stunde 1 festlegen und `--tunnel` + Kamera/Mikro live testen.
2. **Audio-Architektur:** FastAPI-Proxy mit `gradium` Python-SDK (empfohlen) vs. direktes Client-WebSocket via Gradium-Token.
3. **Demo-Pfad vs. Voice:** Voice strikt als separates Side-Challenge-Feature entkoppeln, damit die 2-Min-Hauptdemo deterministisch bleibt.
4. **Gemini-Stufen:** `gemini-decision-1` + `hydrogen` + `carbon` fest verdrahten (`google-gemini/gemini-skills`) und `MOCK_GEMINI=1`-Cache einbauen.
5. **ClickHouse-Umfang:** Nur `visit_events` + `eval_runs` + Eval-Leiste/Flags bauen oder zusätzlich 1 h Budget für "Ask your Visits" via MCP.
6. **Backoffice-Start:** Direkt `satnaing/shadcn-admin` klonen oder minimales `vite` + `shadcn/ui` mit 2 Routes (`/visits`, `/visits/:id`).
7. **Reonic API-Zugang:** Haben wir vor Ort einen Reonic-Sandbox-API-Key für `api.reonic.com/rest/v3` oder bleibt der Export simuliert?
8. **Security-Workflow:** Wer verwaltet Aikido-Dashboard, setzt jetzt `uv.lock` + Pre-Commit-Hook auf und prüft So 12:30 den Report?