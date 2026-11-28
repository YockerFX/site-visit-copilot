# Board

Status: ENTWURF | BEREIT | IN-ARBEIT | FERTIG | VERWORFEN. Pläne werden erst BEREIT, wenn `schema.json` gelesen ist.
Parallel nur Pläne ohne gemeinsame Datei (ARBEITSWEISE §5.4).

| Plan | Ziel (Demo-Schritt) | Dateien | Hängt ab von | Status | Wann |
|---|---|---|---|---|---|
| P-00 Walking Skeleton | Start-Befehl, Gate, `.env.example`, Contract `app/models.py`, Stub-Pipeline liefert Fixture, UI zeigt sie | `pyproject.toml`, `app/main.py`, `app/models.py`, `app/static/index.html`, `scripts/` | – | ENTWURF | Sa 11:30–12:30, Leit-Session |
| P-01 Foto-Triage | Schritt 2/3 | `app/pipeline/triage.py`, `app/clients/gemini.py` | P-00 | ENTWURF | Sa 12:30, Agent A |
| P-02 Transkript-Fakten | Schritt 2/3 | `app/pipeline/transcript.py` | P-00 | ENTWURF | Sa 12:30, Agent B |
| P-03 Füllen + Grounding | Schritt 3 | `app/pipeline/fill.py`, `app/schema.py` | P-01, P-02 (nur Shapes) | ENTWURF | Sa 12:30, Agent C |
| P-04 Abgleich + Flags | Schritt 4 | `app/pipeline/crosscheck.py`, `app/rules.py` | P-03 | ENTWURF | Sa 15:00 |
| P-05 UI | Schritt 3–5 | `app/static/index.html` | P-00 Contract | ENTWURF | Sa 12:30, Agent D, gegen Fixture |
| P-06 Testbesuche + eval.py | Schritt 6 | `eval/` | P-00 Contract | ENTWURF | Sa 15:00 |
| P-07 ClickHouse | Schritt 6 | `app/clients/clickhouse.py`, `app/static/eval.html` | P-06 | ENTWURF | Sa 18:00 |
| P-08 Voice (Gradium) | Kür | `app/clients/gradium.py`, `app/voice.py` | P-03 | ENTWURF | Sa 20:00, wenn Kern grün |
| P-09 2FA (Vonage) | Kür | `app/clients/vonage.py`, `app/auth.py` | P-00 | ENTWURF | So 08:00 |
| P-10 Härten | Abgabe | README, Deck, Aikido-Fixes, Video | alles | ENTWURF | So 12:00–14:00 |

Feature-Freeze: **So 12:00**.

## Parkliste

- Hausbesitzer per Vonage-SMS nach fehlendem Foto fragen
- Tavily: Quellen zu Asbest-/Netzbetreiber-Regeln an Flags hängen
- E-Mails als weitere Quelle
- Zeitliche Verknüpfung Foto ↔ Sprachnotiz (EXIF / Aufnahme in eigener Capture-Seite) als zusätzliches Signal
- Beliebige Checklisten (sollte durch schema-getriebenes Füllen fast gratis sein; nur demonstrieren, wenn Zeit ist)
