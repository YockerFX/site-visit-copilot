# CLAUDE.md — Hackathon-Guidance (Site Visit Copilot · Reonic-Track · Big Berlin Hack 2026)

Guidance für Claude Code in diesem Repo. Destilliert aus der Resilix-Arbeitsweise, umgebaut für
**Tempo**: Wir haben 27 Stunden, eine Jury und eine Live-Demo. Die Disziplin bleibt, die Bürokratie geht.

> **Reading order:** diese Datei → [docs/ARBEITSWEISE.md](docs/ARBEITSWEISE.md) (Loop, Gates,
> Modell-Routing, Agent-Prompt, Endspurt). Pläne liegen unter [docs/plaene/](docs/plaene/),
> Entscheidungen in [docs/ENTSCHEIDUNGEN.md](docs/ENTSCHEIDUNGEN.md) (eine Zeile je Entscheidung).

**Ziel (eine Zeile, vom Team festgelegt):** Fotos + Transkript eines Vor-Ort-Termins rein, Reonic-Checkliste füllt sich mit Beleg je Antwort, Asbestdach und alter Zählerschrank werden geflaggt, ein Konflikt wird korrigiert und die Checkliste aktualisiert sich, eigene Eval-Zahlen belegen, dass es funktioniert.
**Demo-Pfad (Happy Path, Klick für Klick):** 1. Besuch "Lindenweg 7" anlegen, 14 Fotos + Transkript reinziehen → 2. Pipeline-Schritte laufen sichtbar durch → 3. Checkliste gefüllt, Klick auf eine Antwort zeigt Foto/Zitat → 4. Flags: Asbest, Zählerschrank, Warmwasser-Konflikt, fehlendes Foto → 5. Konflikt auflösen + fehlendes Foto nachladen → Checkliste/Flags aktualisieren sich → 6. Eval-Leiste mit 5 Testbesuchen. 2 min live, keine Folien. Details: [docs/DEMO.md](docs/DEMO.md). Alles andere (Voice, 2FA) ist Kür.
**Deadline:** So 29.11.2026, 14:00. Feature-Freeze: Deadline minus 2 h (ARBEITSWEISE §7).

---

## 0. OBERSTE REGEL: Der Demo-Pfad ist immer grün

Jeder Commit auf `main` lässt den Demo-Pfad laufen. Nicht "kompiliert", sondern: App starten,
Happy Path durchklicken, es funktioniert. Ein kaputtes `main` 30 min vor der Deadline ist das
einzige wirklich teure Szenario dieses Wochenendes.

- **Build-Erfolg ≠ Feature-Erfolg.** "Fertig" heißt: im laufenden System gesehen (Screenshot,
  `curl`-Antwort, Log-Zeile). Ein Feature ohne Beleg ist ein Gerücht.
- **Nie raten bei Dingen, die crashen.** API-Shapes externer Dienste, Datenformate, Env-Variablen:
  einmal echt aufrufen, Antwort ansehen, dann bauen. 2 min Nachsehen sparen 40 min Debuggen.
- **Fake it, aber ehrlich.** Mock-Daten, hartkodierte Werte und Stubs sind erlaubt, wenn sie im Code
  mit `// HACK:` markiert und in [docs/ENTSCHEIDUNGEN.md](docs/ENTSCHEIDUNGEN.md) gelistet sind. Wir
  wissen jederzeit, was echt ist und was Kulisse.

---

## 1. Was das Projekt ist (und was nicht)

**Ist:** Copilot für Installateure (Reonic-Kunden). Berater fotografieren beim Vor-Ort-Termin und reden mit dem Hausbesitzer; danach füllt jemand von Hand die Checkliste aus, und teure Details (alter Zählerschrank, Asbest, fehlendes Foto) gehen unter. Wir füllen die Checkliste aus Fotos + Transkript in getrennten Schritten (Foto-Triage, Fakten-Extraktion, schema-getriebenes Füllen mit Belegpflicht, Abgleich), zeigen den Beleg je Antwort und flaggen Lücken, Konflikte und Übersehenes. Nutzer: Berater (vor Ort) und Planer (Büro).

**Ist nicht:** Kein Reonic-Import/Export, kein Multi-User/Rollenmodell, keine native App, kein Checklisten-Editor, keine Skalierung. Echte Kundendaten gibt es nicht (alles fiktiv, DSGVO).

**Bereiche:**
| Bereich | Stack | Gate (ARBEITSWEISE §2) |
|---|---|---|
| `app/` | Python 3.12 (uv), FastAPI, google-genai | `uv run ruff check . && uv run pytest -q` |
| `app/static/` | eine `index.html`, Vanilla JS, kein Build | Teil von L2 (`scripts/smoke.sh`) |
| `eval/` | Testbesuche (Fixtures) + `eval.py` | `uv run python eval/eval.py --fast` |

**Externe Systeme:** Gemini (Kern: Vision, Extraktion, Füllen, Abgleich, Testbild-Generierung), ClickHouse Cloud (Belege, Flags, Eval-Läufe), Gradium (Voice: STT/TTS, Kür), Vonage Verify (2FA, Kür), Aikido (Security-Scan des Repos). Ein Client-Modul je Dienst unter `app/clients/`, jeder mit Mock-Schalter (`MOCK_<DIENST>=1`). Zugänge stehen in `.env` (§6).

**Start in einem Befehl:** `uv run uvicorn app.main:app --reload` → http://localhost:8000 — wenn das nicht stimmt, ist das der erste Fix.

---

## 2. Sprache & Antwort-Stil

- **Deutsch**; Fachbegriffe englisch. Antworten kurz, Code vor Prosa.
- Keine Emojis in Code, Commits, Doku.
- Kommentare nur für das Warum, nicht für das Was.
- Behauptungen über das System ("Endpoint existiert", "Test grün", "Datei hat X Zeilen") nur mit
  Beleg aus dieser Session (Befehl + Kurz-Ergebnis). Nicht aus dem Gedächtnis.

---

## 3. Goldene Regeln

1. **Demo-Pfad zuerst, Breite später.** Erst ein dünner, durchgehender Faden vom UI bis zur Datenquelle
   (Walking Skeleton), dann Features daran aufhängen. Nie drei halbe Features statt einem ganzen.
2. **Gate vor jedem Commit** (ARBEITSWEISE §2). Schnell (< 1 min), aber nicht verhandelbar.
   Kein `--no-verify`, kein `@ts-ignore` ohne Kommentar, kein auskommentierter Test.
3. **Belegen, nicht behaupten.** Jede UI-/Verhaltensänderung: einmal echt ansehen (Screenshot mit dem
   Read-Tool anschauen oder `curl`). Bei Agents: der Beleg gehört in den Bericht.
4. **STOPP statt still patchen** — aber nur bei echten Blockern (ARBEITSWEISE §6): externer Dienst
   down/anders als gedacht, Scope-Frage, die das Team entscheiden muss, Gate rot ohne klare Ursache.
   Alles andere: entscheiden, in ENTSCHEIDUNGEN.md eine Zeile schreiben, weitermachen.
5. **Kleine Commits, oft pushen.** Jeder grüne Zwischenstand ist ein Rückzugspunkt für die Demo.
6. **Namens-Kollision greppen, bevor du taufst** (Routen, Komponenten, Env-Keys, DB-Tabellen).
7. **Ehrlich berichten.** Rot heißt rot, mit Ausgabe. Übersprungen heißt übersprungen.

---

## 4. Code-Konventionen

- **Schichten minimal, aber getrennt:** UI kennt keine SQL, API kennt kein DOM, externe Dienste nur
  über je ein Modul (`app/clients/<dienst>.py`). Das ist kein Purismus: so lässt sich ein Dienst
  in 5 min gegen einen Mock tauschen, wenn er in der Demo zickt.
- **Fehler sichtbar machen, nicht verschlucken.** Leeres `catch {}` ist verboten. Im UI lieber eine
  hässliche Fehlermeldung als ein ewiger Spinner.
- **Config/Secrets nur aus Env** (`os.environ`), Defaults für lokale Entwicklung.
- **Keine neue Dependency ohne Grund.** Erst Stdlib, dann Plattform, dann vorhandene Pakete.
  Eine Lib, die 2 h Arbeit spart: sofort rein. Eine, die 5 Zeilen spart: nein.
- **Tests:** dort, wo Logik verzweigt (Parser, Berechnung, Zustandsmaschine) ein kleiner Test.
  UI-Tests nur für den Demo-Pfad, und auch nur, wenn er sonst wiederholt bricht.
- **Performance:** egal, bis die Demo sichtbar ruckelt. Dann messen, nicht raten.

---

## 5. Security — Hackathon-Niveau

Bewusst gelockert. Das hier ist ein Prototyp, kein Produkt.

**Erlaubt:** hartkodierter Demo-User, offene CORS, kein Rate-Limit, SQLite-Datei im Repo-Ordner,
`localhost`-only-Shortcuts, Admin-Routen ohne Rollenmodell.

**Trotzdem Pflicht (kostet je < 5 min, kann das Wochenende retten):**
- `.env` ist gitignored, `.env.example` mit allen Keys (ohne Werte) ist eingecheckt.
- Keine API-Keys im Frontend-Bundle. LLM- und Bezahl-Keys nur serverseitig.
- Keine echten personenbezogenen Daten in Fixtures, Screenshots oder Commits.
- Wenn öffentlich deployed: kein Endpoint, der beliebige Shell-Befehle, Dateipfade oder SQL vom Client nimmt.
- `.env` nie per `cat` ausgeben, keine Tokens in Logs.

---

## 6. Secrets & Daten

- `.env` lokal, `.env.example` im Repo. Neue Variable = beide Dateien im selben Commit.
- Testdaten: `eval/visits/<id>/` (photos/, transcript.json, expected.json). Reonic-Originaldaten unter `data/reonic/` (nicht committen, nur für den Hackathon). Seed: keiner nötig, Demo lädt `eval/visits/demo-lindenweg/`. Die Demo läuft gegen geseedete, nicht
  gegen zufällige Daten.

---

## 7. Commits & Push

- **Ein Commit je logischer Einheit.** Präfix nach Bereich (`app:`, `ui:`, `eval:`, `docs:`), Subject ≤ 70 Zeichen.
- Vor jedem Commit: `git branch --show-current`, `git status --short` (keine Build-Outputs, `.env`, Riesen-Dateien).
- `main` = demo-fähig. Arbeit in Feature-Branches/Worktrees, Merge nach grünem Gate.
- Push nach jedem Merge. Kein Force-Push auf `main`.
- Trailer gemäß Session-Vorgabe.

---

## 8. Wann Plan, wann direkt

| Änderung | Vorgehen |
|---|---|
| ≤ 2 Dateien, klar | direkt machen, Gate, Commit |
| > 2 Dateien oder Schnittstelle (API-Shape, DB-Schema, geteilte Typen) | Mini-Plan (ARBEITSWEISE §4), dann bauen |
| Parallel durch einen Agent | Mini-Plan Pflicht (der Agent hat sonst keinen Kontext), Prompt nach ARBEITSWEISE §5.3 |
| Riskant/unklar (neue externe API, große Umstellung) | 15-min-Spike in `scratch/`, Ergebnis eine Zeile in ENTSCHEIDUNGEN.md, dann Plan |

---

## 9. Modell-Routing (Kurzform, Details ARBEITSWEISE §5)

| Rolle | Modell |
|---|---|
| Hauptsession: Planung, Integration, Demo-Bewertung | Opus |
| Ausführung eines Mini-Plans (parallel, Worktree) | Opus oder Sonnet |
| Gegenlesen eines Plans / Review vor Merge | frischer Agent (Sonnet reicht meist) |
| Codebase-Suche | Explore |

---

## 10. Wenn etwas kaputt ist

1. `git status` + `git log -5 --oneline`. Richtiger Branch?
2. Läuft der Start-Befehl aus §1? Env vollständig (`.env.example` vs. `.env`)?
3. Logs lesen (Browser-Konsole, Server-Log). Fehlermeldung wörtlich nehmen.
4. Externer Dienst? Einmal direkt mit `curl` aufrufen.
5. Letzter grüner Commit? `git bisect` ist schneller als Raten.

**Erst diagnostizieren, dann fixen.** Nach 20 min ohne Fortschritt: Mock einsetzen, `// HACK:`,
weiter. Die Jury sieht die Demo, nicht den Stacktrace.

---

## 11. Was NICHT tun

- Kein "fertig" ohne Gate + gesehenen Beleg.
- Keine Secrets ins Repo, keine Keys ins Frontend.
- Kein Refactoring nach dem Feature-Freeze.
- Keine neue Technologie, die niemand im Team kennt, nach Sa 20:00.
- Nicht still Scope erweitern: Ideen kommen in die Parkliste (ARBEITSWEISE §4.3), nicht in den Code.
