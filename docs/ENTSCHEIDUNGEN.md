# Entscheidungen & HACKs

Eine Zeile je Entscheidung. HACKs mit Datei.

- 2026-11-28 Stack Python/FastAPI + eine statische HTML-Seite: google-genai + Pydantic-Schemas, kein Frontend-Build.
- 2026-11-28 Kein OpenCV: Fotoqualität (blur, reflection, finger, dark) kommt aus dem Triage-Call von Gemini. Laplace-Check nachrüsten, nur falls Gemini Unschärfe in der Eval verpasst.
- 2026-11-28 Modell: Gemini im Kern (Side Challenge "Best use of Gemini" verlangt Gemini im Live-Pfad).
- 2026-11-28 Speicher: JSON auf Platte für den Demo-Pfad, ClickHouse für Belege + Eval-Läufe. Kein SQLite zusätzlich.
- 2026-11-28 Side Challenges: Gemini, Aikido, Gradium (Voice-Copilot), Vonage (2FA); ClickHouse mitnehmen, Tavily parken.
- 2026-11-28 Grounding: Antwort ohne existierende Fakt-ID wird im Code auf `missing` gesetzt, nicht dem Modell überlassen.
- 2026-11-28 Repo wird öffentlich (Gemini-Bedingung): Reonic-Daten unter `data/reonic/` gitignored, nur für den Hackathon.

- 2026-11-28 Foto und Voice/Transkript werden über das Thema verknüpft (jeder Fakt trägt item_ids), nicht über Zeitstempel: Reonic-Daten haben keine Verknüpfung, KI-Bilder vermutlich kein EXIF.

## HACKs

(noch keine)
