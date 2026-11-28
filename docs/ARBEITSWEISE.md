# ARBEITSWEISE — Hackathon-Edition: Demo-first, gegated, parallel

> Adaptiert aus der Resilix-Arbeitsweise (Spec-first, Dreischritt, Gate-Landkarte, Nachtmodus).
> **Bewusst entschlackt:** Resilix ist ein Produkt mit Nutzern, Bans und Closed-Source-Spiel; ein
> Hackathon ist ein Prototyp mit Deadline. Was wegfällt und warum, steht in §8.
>
> **Reading order:** [`CLAUDE.md`](../CLAUDE.md) → dieses Dokument.

---

## 0. Der Gedanke in einem Absatz

**Korrektheit soll billig zu prüfen und schwer zu überspringen sein, auch unter Zeitdruck.** Jede
Änderung passiert ein schnelles mechanisches **Gate**, bevor sie committet wird; "es läuft" behauptet
die Maschine, nicht die Session. Arbeit wird in **Mini-Pläne** geschnitten, damit mehrere Agents
parallel bauen können, ohne sich zu überschreiben. Wer etwas baut, belegt es im laufenden System.
Alles, was einen späteren Fehlschlag verdeckt (ein geratener API-Shape, ein übersprungener Klick-Test,
ein stiller Mock), ist ein Defekt, keine Abkürzung. **Abkürzungen sind erlaubt, wenn sie sichtbar sind.**

---

## 1. Vokabular

| Begriff | Bedeutung |
|---|---|
| **Demo-Pfad** | Der Happy Path, den die Jury sieht (CLAUDE.md Kopf). Einziger echter Anker des Projekts. |
| **Gate** | Die schnelle mechanische Suite vor jedem Commit (§2). |
| **Beleg** | Screenshot, `curl`-Antwort oder Log-Zeile aus dem laufenden System. Kein Beleg = nicht fertig. |
| **Mini-Plan** | ≤ 1 Bildschirmseite: Ziel, Dateien, Schnittstelle, Akzeptanz, Abbruch. Liegt unter `docs/plaene/`. |
| **Spike** | Zeitbox (15–30 min) in `scratch/`, um eine Unbekannte zu klären. Ergebnis ist eine Zeile, kein Code auf `main`. |
| **HACK** | Bewusste Abkürzung, im Code `// HACK: <warum>` und in `docs/ENTSCHEIDUNGEN.md` gelistet. |
| **STOPP** | Echter Blocker, der anhält statt still gepatcht zu werden (§6). |
| **Parkliste** | Ideen, die nicht in den aktuellen Slot passen. Eine Zeile je Idee, kein Code. |

---

## 2. Das Gate (Landkarte)

Drei Ebenen. **L1 ist Pflicht vor jedem Commit**, L2 vor jedem Merge auf `main`, L3 vor der Demo.

| Ebene | Inhalt | Dauer | Wann |
|---|---|---|---|
| **L1 — schnell** | Typecheck + Lint + Unit-Tests des berührten Bereichs (`uv run ruff check . && uv run pytest -q`) | < 1 min | vor **jedem** Commit |
| **L2 — läuft** | App startet mit dem Start-Befehl, Demo-Pfad einmal durchgeklickt bzw. per Skript/`curl` gefahren, ein Beleg gesehen | 2–5 min | vor jedem Merge auf `main` |
| **L3 — Demo** | Kompletter Demo-Pfad auf der Demo-Umgebung (Deploy-URL oder Demo-Laptop), mit geseedeten Daten, frischem Browser-Profil | 10 min | nach Feature-Freeze, vor Pitch, nach jedem Fix im Endspurt |

**Gate in einem Befehl** (am Anfang anlegen, 10 min Investition): `scripts/gate.sh` bzw. `bun run gate`,
der L1 für alle Bereiche fährt und mit Exit ≠ 0 abbricht. Wenn möglich zusätzlich ein Smoke-Skript
für L2 (`scripts/smoke.sh`: Server starten, Health-Endpoint + ein Demo-Request, Exit-Code).

**Wenn das Gate fehlschlägt:** anhalten, nicht grün hacken. Kein `--no-verify`, kein `skip`, kein
auskommentierter Test. Ursache in < 10 min nicht gefunden → letzte Änderung zurücknehmen, neu ansetzen.

---

## 3. Anker

Ein Hackathon hat wenige Anker, aber die gelten hart: **eine** Quelle je Anker, Abweichung = sofort
fixen oder STOPP, beim absichtlichen Ändern ziehen alle Spiegel im selben Commit mit.

| Anker | Quelle | Abweichung heißt |
|---|---|---|
| **Demo-Pfad** | CLAUDE.md Kopf | Demo-Pfad rot auf `main` → alles andere stoppt, erst reparieren |
| **API-Contract** | geteilte Typen (`<shared>/types.ts`) oder `docs/API.md` | Frontend und Backend driften → Contract-Änderung nur in einem eigenen Commit, beide Seiten mit |
| **DB-Schema** | eine Schema-Datei / Migration | Schema-Änderung ohne Seed-Update → Demo-Daten kaputt |
| **Env** | `.env.example` | Variable im Code, nicht im Example → nächster Teamkollege hängt 20 min |
| **Seed-Daten** | `<pfad>/fixtures/` + Seed-Befehl | Demo läuft gegen Zufallsdaten → Demo unberechenbar |
| **HACK-Liste** | `docs/ENTSCHEIDUNGEN.md` | `// HACK:` im Code ohne Listeneintrag → niemand weiß mehr, was echt ist |

---

## 4. Mini-Pläne

### 4.1 Wann

- Änderung > 2 Dateien oder berührt einen Anker aus §3.
- Arbeit, die ein Agent parallel übernehmen soll. **Ohne Plan kein Agent**: der Agent hat sonst nur
  Vermutungen und baut am Ziel vorbei.

### 4.2 Template (`docs/plaene/P-NN-<kurz>.md`)

```markdown
# P-NN — <Titel>
Status: ENTWURF | BEREIT | IN-ARBEIT | FERTIG | VERWORFEN   Owner: <Session/Agent>

## Ziel
Ein Satz. Welcher Schritt des Demo-Pfads wird dadurch möglich/besser?

## Scope
Dateien, die angefasst werden (vollständige Liste). Alles andere ist tabu.

## Schnittstelle
Exakte Shapes: Route + Request/Response-JSON, Props, DB-Spalten. Beispielwerte.

## Akzeptanz
- [ ] Gate L1 grün
- [ ] Beleg: <konkret, z. B. "curl POST /api/x liefert {id, status:'ok'}"; "Screenshot zeigt Liste mit 3 Einträgen">
- [ ] Demo-Pfad weiter grün

## Abbruch (STOPP)
Wann der Agent anhält statt improvisiert, z. B. "externe API liefert anderes Format", "Schema müsste sich ändern".

## Nicht-Ziele
Was ausdrücklich nicht gebaut wird.
```

### 4.3 Prüfung (leichtgewichtig)

- **Selbstprüfung** reicht für klare Pläne innerhalb eines Bereichs: Kaltstart-Probe ("könnte jemand
  ohne diese Session den Plan ausführen?"), Dateiliste vollständig, Akzeptanz messbar.
- **Fremdprüfung** (frischer Agent, read-only, 5 min) nur bei: Contract-/Schema-Änderung, Plänen,
  die mehrere Agents parallel betreffen, und allem, was öffentlich deployed wird. Auftrag: "Versuche,
  die Akzeptanzkriterien zu widerlegen; finde fehlende Dateien und Shape-Lücken."
- **Parkliste** unten in `docs/plaene/README.md`: jede Idee, die beim Planen auftaucht und nicht
  zum Ziel gehört. Wird nach dem Feature-Freeze nicht mehr angefasst.

---

## 5. Rollen, Modell-Routing, Agents

### 5.1 Rollen

Kurzfassung des Resilix-Dreischritts. Der Kern bleibt: **wer baut, bewertet nicht die eigene Arbeit
allein.** Was wegfällt, ist die strikte Trennung in drei Sessions für jede Kleinigkeit.

1. **Leit-Session (Hauptsession)** — hält den Gesamtkontext: schneidet Arbeit in Mini-Pläne,
   startet Agents, integriert (Merge, L2), bewertet Belege, pflegt Demo-Pfad und HACK-Liste.
   Schreibt selbst Code für kleine Dinge und Integrationsfixes.
2. **Bau-Agents** — frischer Kontext, eigener Worktree, genau ein Mini-Plan. Bauen, Gate, Beleg, Bericht.
3. **Review-Agent** — frischer Kontext, read-only, vor Merges mit Anker-Berührung und einmal vor dem
   Feature-Freeze über alles, was seit dem letzten Review gelandet ist.

### 5.2 Modell-Routing

| Schritt | Modell | Aufruf |
|---|---|---|
| Leit-Session, Planung, Integration | Opus | Hauptsession |
| Bau eines Mini-Plans | Opus (komplex) / Sonnet (klar umrissen) | `Agent`, `isolation: worktree`; ein Agent = ein Plan |
| Fremdprüfung eines Plans | Sonnet, frisch | `Agent` `general-purpose`, read-only |
| Review-Sweep | Opus oder `/code-review` | auf dem gelandeten Diff |
| Fix-Welle | Sonnet/Opus | ein Agent je Befund-Cluster |
| Codebase-/Doku-Suche | Explore | `Agent` `subagent_type: Explore` |
| Recherche (API-Doku, Libs) | Sonnet | `Agent` mit Web-Tools, parallel |

Faustregel: Opus dort, wo der ganze Kontext in einem Kopf sein muss (Planen, Integrieren, Bewerten).
Parallelisierbarer Bau geht auf den Modelltyp, der für den Plan reicht.

### 5.3 Prompt-Vertrag für Bau-Agents

Ein Bau-Agent bekommt **genau diese Blöcke**:

```
ROLLE: Bau-Agent. Lies zuerst CLAUDE.md, dann den Plan.
PLAN: docs/plaene/P-NN-<kurz>.md (Status: BEREIT)
WORKTREE: <Pfad>, Branch <name>, basiert auf main @ <sha>
GATE: <exakter L1-Befehl>; Beleg nach Plan §Akzeptanz
REIHENFOLGE: wo Logik verzweigt Test zuerst, dann Implementierung, dann Gate, dann Commit. Ein Commit je Schritt.
ABBRUCH: <aus Plan §Abbruch>. Bei STOPP: Stand committen (WIP-Branch), Befund in den Bericht, beenden.
VERBOTEN: Dateien außerhalb Plan-Scope; neue Dependencies ohne Begründung im Bericht; Suppression (--no-verify, @ts-ignore, skip);
          Secrets im Code/Log; Contract-/Schema-Änderung, die nicht im Plan steht; Merge auf main.
ZEITBOX: <z. B. 45 min>. Danach Stand committen und berichten, auch wenn unfertig.
BERICHT: je Commit SHA + letzte Zeilen der Gate-Ausgabe; Beleg (Screenshot-Pfad / curl-Ausgabe) oder "nicht belegt, weil …";
         gesetzte HACKs; offene Punkte.
```

Fehlt ein Block, startet der Agent nicht. Ein Agent ohne Plan ist ein Experiment und läuft in `scratch/`.

### 5.4 Parallelität

- **Ein Agent je Plan, ein Worktree je Agent.** Parallel nur Pläne, die **keine Datei teilen**.
  Geteilte Hotspots (Router-Registrierung, geteilte Typen, Schema, globales CSS) gehören einem Plan
  oder werden von der Leit-Session vorab angelegt (Stubs), damit Agents nur noch eigene Dateien füllen.
- **Contract zuerst:** Bei Frontend + Backend parallel zuerst die geteilten Typen/Shapes committen
  (Leit-Session, 10 min), dann beide Agents gegen diesen Commit starten. Das Frontend baut gegen einen
  Mock, bis das Backend landet.
- **Integration ist sequenziell:** Leit-Session merged einen Branch, fährt L2, nächster.
- Vor jedem Commit `git branch --show-current`.
- **Max. 3–4 Agents gleichzeitig.** Mehr Agents erzeugen mehr Merge-Konflikte als Fortschritt.

### 5.5 Wer einen Plan-Fehler findet

protokolliert ihn im Bericht und hält sich an §Abbruch des Plans. Er erfindet unterwegs keinen neuen
Plan. Kleine offensichtliche Lücken (fehlender Import, Tippfehler im Shape) darf er schließen und meldet sie.

---

## 6. STOPP-Befunde

**Anhalten und der Leit-Session/dem Team vorlegen:**
- Externer Dienst ist down, rate-limited oder liefert ein anderes Format als angenommen.
- Contract oder Schema müsste sich ändern, und der Plan sieht das nicht vor.
- Gate rot ohne erkennbare Ursache nach 10 min.
- Scope-Frage, die das Demo-Ziel verschiebt.
- Fremde, nicht committete Arbeit im Weg.

**Kein STOPP, sondern weitermachen:** Benennungen, Styling-Details, Wahl zwischen zwei gleichwertigen
Libs, fehlende Edge-Cases außerhalb des Demo-Pfads. Entscheiden, eine Zeile in ENTSCHEIDUNGEN.md, weiter.

---

## 7. Zeitplan & Endspurt

| Phase | Anteil der Zeit | Inhalt |
|---|---|---|
| **Setup** | erste ~10 % | Repo, Start-Befehl, Gate-Skript, `.env.example`, Seed, Walking Skeleton (UI → API → Daten, ein Klick) auf `main`, Deploy-Ziel einmal getestet |
| **Bauen** | ~60 % | Mini-Pläne, parallele Agents, sequenzielle Integration. Alle 2–3 h: L2 auf `main`, Review-Sweep über gelandeten Code, Fix-Welle |
| **Feature-Freeze** | Deadline − 2 h | Keine neuen Features. Nur noch Bugs auf dem Demo-Pfad, Seed-Daten, Texte, Optik |
| **Härten** | − 2 h bis − 30 min | L3 mehrfach, Fallbacks für wacklige externe Dienste (gecachte Antwort/Mock per Env-Schalter), Screenshots/Video als Backup, README |
| **Pitch** | letzte 30 min | Code-Freeze. Demo-Umgebung nicht mehr anfassen. Letzter grüner Commit wird getaggt (`git tag demo`) |

**Backup-Regel:** Es gibt immer einen getaggten, grünen Stand und eine aufgezeichnete Demo (Video/GIF).
Live-Demo stirbt → Video läuft.

---

## 8. Was aus Resilix bewusst NICHT übernommen wird

- **Strikter Dreischritt mit drei frischen Sessions für jeden Plan.** Zu teuer für 24–48 h. Übrig
  bleibt: Bau-Agent ≠ Bewertung, Fremdprüfung nur bei Contract/Schema/öffentlichem Deploy.
- **D-/P-Nummern mit Belegpflicht für jede Zahl und jeden Pfad.** Ersetzt durch: Belege für
  Systemaussagen in der Session, eine Zeile je Entscheidung.
- **Messprotokolle im Repo** unter `docs/messungen/`. Ersetzt durch Belege im Agent-Bericht;
  Screenshots nur für die Demo-Doku.
- **Spiel-Ampel, Signatur-Karte, Server-Policy-Checks, Lizenz-Header, Watchdogs.** Projektspezifisch
  für eine DLL in einem Closed-Source-Spiel; im Hackathon ohne Gegenstück.
- **Security- und Datenschutzregeln in Produkt-Tiefe** (Konto-ID-Regeln, Datei-Allowlists, Trust-Boundary-
  Validierung überall). Ersetzt durch das Pflicht-Minimum in CLAUDE.md §5.
- **Nachtmodus mit GitHub-Issue-Warteschlange.** Ersetzt durch `docs/plaene/README.md` als Board
  (Status-Spalte im Plan reicht). Wer nachts Agents laufen lässt: §5.3 gilt unverändert, Merge auf
  `main` nur mit grünem L2.

**Was bleibt, weil es sich auch in 24 h auszahlt:** Gate vor jedem Commit, Beleg statt Behauptung,
ein Agent = ein Plan = ein Worktree, Contract zuerst, sequenzielle Integration, STOPP statt still
patchen, ehrliche Berichte.

---

## 9. Verhaltensregeln für autonome Sessions/Agents

- **Ist der Auftrag klar, führ ihn zu Ende.** Nicht nach jedem Teilschritt zurückfragen. Verifizieren
  **und weitermachen**.
- **Nach einem Review kommt die Fix-Welle.** Eine Befundliste ist die Mitte der Arbeit, nicht das Ende.
- **Eine Regression durch den eigenen Fix heißt: Fix zurücknehmen**, nicht durchdrücken.
- **Nur bei echten STOPP-Befunden (§6) anhalten.**
- **Nie raten bei externen Shapes.** Einmal echt aufrufen, dann bauen.
- **Ergebnisse ehrlich berichten.** Rote Tests mit Ausgabe, übersprungene Schritte als übersprungen,
  HACKs als HACKs. "Fertig" nur, wenn fertig **und** belegt.

**Die Disziplin, die das trägt: Das Gate ist dasselbe, ob es 14 Uhr oder 4 Uhr morgens ist.
Zeitdruck ändert das Tempo und die Breite, nie den Maßstab für "fertig".**
