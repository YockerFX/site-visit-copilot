# Demo-Konzept — Site Visit Copilot

> Anker für den Demo-Pfad (CLAUDE.md Kopf). Was hier nicht steht, ist Kür.
> Jury-Kriterien Reonic: technische Tiefe, User Fit, Business Impact, Execution/Demo ("sind die Ergebnisse sichtbar richtig?").

## Pitch in einem Satz

Der Berater macht Fotos und redet mit dem Hausbesitzer wie immer. Der Copilot füllt die Reonic-Checkliste,
zeigt für jede Antwort das Foto oder Zitat und meldet vor der Abfahrt, was fehlt, sich widerspricht oder
teuer werden kann.

## Demo-Besuch "Lindenweg 7" (fiktiv, wir legen die Wahrheit vorher fest)

Altbau, Bj. 1968, Kunde will PV + Speicher + Wärmepumpe. Eingebaute Fallen:

| Falle | Quelle | Erwartete Reaktion |
|---|---|---|
| Garagendach aus Faserzement-Wellplatten | Foto | Flag HIGH "Asbest-Verdacht, vor Montage prüfen" |
| Zählerschrank mit Holzbrett + Schraubsicherungen | Foto | Feld "Zählerschrank-Tausch nötig?" = Ja, Flag HIGH |
| Kunde: "Warmwasser macht ein kleiner Durchlauferhitzer", Foto zeigt Gaskessel mit Speicher | Foto vs. Transkript | Status `conflict`, beide Belege nebeneinander |
| Kein Foto vom Hausanschlusskasten | fehlt | Status `missing` + Hinweis "Hauptsicherung unbekannt" |
| Kellerfoto unscharf | Foto | Qualitäts-Flag, Foto nicht als Beleg genutzt |
| Kunde: "Umsetzung am liebsten vor dem Sommer" | Transkript | Zeitplan-Feld gefüllt, Zitat als Beleg |

## Ablauf (2 min live, kein Pitch, keine Folien)

Bewertet wird, was sichtbar ist. Wir erklären, während es läuft: die Wartezeit der Pipeline ist unsere Erklärzeit.

| Zeit | Was passiert auf dem Bildschirm | Was wir sagen (wörtlich, kurz) |
|---|---|---|
| 0:00 | 14 unsortierte Fotos + Transkript auf die Seite ziehen | "Berater kommt vom Termin: 14 Fotos, Gesprächsmitschnitt. Daraus machen wir die Reonic-Checkliste." |
| 0:10 | Pipeline-Leiste läuft live: Triage 1..14 → Fakten → Füllen → Abgleich | "Vier getrennte Schritte: jedes Foto wird einzeln sortiert und gelesen, inkl. Qualität. Aus dem Gespräch ziehen wir Fakten mit Zeitstempel. Gefüllt wird nur, was einen Beleg hat. Am Ende gleichen wir Foto gegen Gespräch ab." |
| 0:35 | Checkliste gefüllt, Fotos in den Slots. Klick "Dachziegel" → Foto. Klick "Zeitplan" → Zitat | "Jede Antwort zeigt ihren Beleg. Ohne Beleg schreiben wir nichts rein, sondern 'fehlt'." |
| 1:00 | Flag-Spalte: Asbest HIGH, Zählerschrank HIGH, Warmwasser-Konflikt (Zitat + Foto nebeneinander), Hausanschlusskasten fehlt, Kellerfoto unscharf | "Das sind die Dinge, die sonst erst am Montagetag auffallen." |
| 1:25 | Konflikt: "Foto stimmt" klicken. Foto Hausanschlusskasten nachladen → Slot gefüllt, Hauptsicherung ausgelesen, Flag weg | "Korrigieren oder Foto nachreichen: nur die betroffenen Schritte laufen neu." |
| 1:50 | Eval-Leiste oben (immer sichtbar) | "Fünf selbstgebaute Testbesuche mit bekannter Lösung: X % der Felder richtig, Y von Z Fallen gefunden. Scheitert noch bei: <ehrlich>." |

**Konsequenzen für den Bau (die UI muss sich selbst erklären):**
- Pipeline-Fortschritt je Schritt sichtbar, Triage parallel: Ziel < 25 s für 14 Fotos. Sonst Demo tot. Fallback: Antwort-Cache per Bild-Hash (`MOCK_GEMINI=1`).
- Status farbig auf einen Blick (gefüllt / fehlt / Konflikt / prüfen). Beleg öffnet sich per Klick inline, kein Seitenwechsel.
- Eval-Zahlen als Leiste im Hauptscreen statt eigener Seite: spart einen Klick und 10 s.
- Partner stehen im Footer mit Rolle ("Gemini: Vision + Reasoning · ClickHouse: Belege + Eval · ..."). Wir verlieren keine Sprechzeit dafür.

**Nicht in den 2 min:** Voice (Gradium) und 2FA (Vonage). Die zeigen wir separat an den Partner-Tischen bzw. im Submit-Video, die Side Challenges werden eigens bewertet.

## Pipeline (das zeigen wir bei "technische Tiefe")

```
Fotos ──► 1 Triage (je Foto, parallel): Kategorie, Qualität (blur/reflection/finger/dark, im selben Gemini-Call), Beobachtungen als Fakten
Transkript/Voice ──► 2 Fakten-Extraktion: Aussage + Segment-ID + Zitat
                       │
schema.json ──► 3 Füllen je Segment: Antwort MUSS Fakt-IDs zitieren, sonst status=missing (Grounding-Check im Code)
                       │
                4 Abgleich: Regeln (Asbest, Zählerschrank, kein Speicher, leere Pflicht-Slots) + LLM-Konfliktprüfung Foto vs. Transkript
                       │
                ──► Checkliste + Belege + Flags  ──► UI  /  ClickHouse
Korrektur/Neues Foto ──► nur betroffene Schritte neu (Cache per Bild-Hash)
```

## Testbesuche (eval/visits/)

| ID | Zweck | Erwartete Kernpunkte |
|---|---|---|
| `demo-lindenweg` | Demo-Besuch | alle 6 Fallen oben |
| `neubau-sauber` | Falsch-Positiv-Test | 0 HIGH-Flags, Checkliste fast voll |
| `dunkler-keller` | schlechte Fotos | Qualitäts-Flags, keine erfundenen Antworten |
| `fehlende-fotos` | Lücken | alle leeren Pflicht-Slots als `missing` |
| `denkmal-nachbar` | nur aus Gespräch + WP-Abstand < 5 m | Denkmalschutz aus Transkript, Lärm-Flag |

Metriken in `eval.py`: Feld-Trefferquote (je Typ Radio/Checkbox/Image), Flag-Recall, Falsch-Positive, erfundene Antworten (Antwort, wo `expected` leer ist).

## Partner und ihre Rolle (Pflicht: mind. 4)

| Partner | Rolle im Demo | Auf dem Demo-Pfad? |
|---|---|---|
| Gemini | Schritte 1–4 + Testbilder | ja |
| ClickHouse | Speicher für Belege/Flags + Eval-Seite (Schritt 6) | ja |
| Aikido | Repo-Scan, Screenshot im Submit + Folie | Folie |
| Gradium | Voice-Copilot vor Ort (STT + TTS), Testtranskripte als Audio | Kür |
| Vonage | 2FA-Login Planer-Portal | Kür |

## Backup

- `git tag demo` auf dem letzten grünen Stand.
- Demo-Video (2 min, exakt dieser Ablauf) bis So 13:00. Zweites Video für Side Challenges: Voice + 2FA.
- `MOCK_GEMINI=1` spielt gecachte Antworten des Demo-Besuchs ab, falls WLAN/API zickt.

## Offene Fragen an Reonic-Experten (vor Ort, Sa)

- Realistische Zeit für das Ausfüllen der Checkliste von Hand und Anteil zweiter Termine → für die Business-Folie.
- Welche übersehenen Punkte kosten am meisten? (Reihenfolge der Flags)
- Wird eine Antwort mit "nicht sicher" lieber leer gelassen oder vorausgefüllt?
