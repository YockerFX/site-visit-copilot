# 01 — Mobile-UX für ältere, wenig technikaffine Nutzer im Außendienst

Zielnutzer: "Uwe" (60, kurz vor Rente, geringe Tech-Affinität, evtl. Arbeitshandschuhe, Sonne/dunkler Keller, Ein-Hand-Bedienung).

## Kernaussagen

- **Touch-Ziele & Abstände:**
  - WCAG 2.2 AA verlangt mind. 24 x 24 CSS px (SC 2.5.8), Enhanced AAA 44 x 44 CSS px (SC 2.5.5); Apple HIG fordert mind. 44 x 44 pt (12–24 pt Abstand), Material Design 3 mind. 48 x 48 dp (ca. 9 mm) mit mind. 8 dp Abstand.
  - Für 65+ / Außendienst mit Handschuhen empfehlen Field-Service-Guidelines 48–64 px für Standard-Buttons bzw. 15–20 mm (ca. 60–80+ px) für primäre Aktionen sowie volle Breite unten, um Fehltipps bei Tremor/Nässe zu vermeiden.
- **Schrift, Kontrast & Outdoor-Lesbarkeit:**
  - Basis-Fließtext mind. 16–17 pt/px (Apple HIG Body: 17 pt, Material 3: 16 sp); Zeilenhöhe >= 1,5x, Absatzabstand >= 2x (WCAG 2.2 SC 1.4.12); System-Schriftgrößenskalierung bis mind. 200 % ohne Überlappung unterstützen, Pinch-to-Zoom nicht sperren.
  - Kontrast: WCAG AA fordert 4,5:1 (Text) / 3:1 (großer Text & UI-Icons); für ältere Nutzer und direktes Sonnenlicht (10.000+ Lux) empfehlen W3C WAI und Field-UX **>= 7:1 (WCAG AAA)**.
  - Flache, matte Farbflächen mit klaren Rahmen statt Transparenz, Glassmorphismus, Gloss-Effekten oder Text direkt auf Fotos. Status nie nur über Farbe, sondern immer mit Icon + Textlabel.
- **Ein-Hand-Bedienung & Handschuhe:**
  - Laut Steven Hoober bedienen 49 % das Smartphone einhändig mit dem Daumen. Primäre Aktionen (Auslöser, Mikrofon, Weiter) gehören in die unteren 40–50 % des Screens (Thumb Zone). Keine kritischen Buttons in obere Ecken (Sturzrisiko beim Umgreifen).
  - Keine versteckten Gesten als einzige Option (kein Swipe-to-Delete oder Long-Press ohne sichtbaren Button; WCAG 2.2 SC 2.5.1 & 2.5.7).
  - Jede Berührung sofort multisensorisch bestätigen (deutliche Farbinversion + Haptik + kurzer Klickton), da Handschuhe Feedback dämpfen.
- **Geführter Schritt-für-Schritt-Fotoablauf (Camera Overlay):**
  - Dedizierte In-App-Kamera statt Absprung in die native System-Kamera, sonst gehen Overlay und Checklisten-Kontext verloren.
  - Aktiven Slot als kompaktes, hochkontrastiges Banner direkt im Sucher fixieren ("Schritt 3 von 6: Zählerschrank fotografieren"), plus Silhouetten-/Rahmen-Overlay (Weiß/Sicherheitsgelb) und großen Taschenlampen-Button für dunkle Keller.
  - On-Device-Qualitätswarnung statt starrer Cloud-Blockade: bei Unschärfe oder Dunkelheit weiche Warnung ("Unscharf – neu aufnehmen oder trotzdem behalten"), damit der Berater bei schwierigem Licht nicht steckenbleibt.
- **Voice-First UX im Außendienst:**
  - Push-to-Talk mit **Tap-to-Start / Tap-to-Stop (Einrasten)** ist Always-Listening überlegen: kein versehentliches Mitschneiden von Wind/Nebengeräuschen und kein Dauerdrücken (Arthritis/Handschuhe).
  - Eindeutiges Tri-State-Feedback (Bereit / Hört zu / Verarbeitet) mit mittlerem Frequenzton (besser hörbar bei Altersschwerhörigkeit) + starkem visuellem Rahmen + Live-Transkript. Großzügiges Silence-Timeout für Denkpausen; Touch-Fallback nach spätestens 2 Fehlversuchen.
- **Onboarding in < 1 Minute & Offline-Toleranz:**
  - Kein Passwort-Setup: 1-Tap über QR-Code vom Planer-Backoffice (Session-Token) oder Magic Link + 6-stelliger Fallback-Code (mit `POST`-Bestätigung, damit E-Mail-Scanner den Link nicht vorab entwerten). Berechtigungen (Kamera/Mikro) erst mit kurzer Vorab-Erklärung direkt vor Nutzung erfragen.
  - Lokaler Speicher als Single Source of Truth mit sichtbarer Upload-Queue (Lokal gespeichert vs. Hochgeladen vs. Fehler). Jedes Foto/Event bekommt sofort eine Client-UUID (Idempotenz). Warnung bei Logout mit ungesicherter Queue; Achtung bei iOS-PWAs wegen möglicher IndexedDB-Löschung (Storage Eviction).

## Konkrete Empfehlung für UNS (24 h, 1–2 Entwickler)

1. **Design-System auf 4 Regeln hart verdrahten:**
   - Alle interaktiven Buttons mind. `min-height: 56px`, primärer Auslöser / Voice-Button `64–72px` hoch und unten zentriert; mind. `12px` Abstand.
   - Hoher Kontrast ab Werk (z. B. `#111827` auf `#FFFFFF`, Primäraktion `#0B4F6C` oder `#000000` auf `#FFD60A` Sicherheitsgelb für Outdoor), Grundschrift `18px`, Buttons `18–20px` bold.
   - Null versteckte Gesten: jede Liste hat große beschriftete Buttons (`Foto machen`, `Sprechen`, `Überspringen`, `Rückgängig`).
2. **Konkrete Screen-Vorschläge für Uwes Ablauf (4 Screens, linear):**
   - **Screen 1 — Sofort-Start / Aufträge (< 1 min Onboarding):** Kein Login-Formular in der Demo. QR-Code-Scan oder 1-Tap-Auftragsliste ("Lindenweg 7 – Familie Weber – Starten" als riesige Karte). Oben rechts nur ein klarer Status-Chip (`Bereit` / `Offline: 2 Fotos warten`).
   - **Screen 2 — Geführter Foto-Scanner (Vollbild-Kamera):**
     - Oben: kompaktes Banner (`2 / 6: Zählerschrank`, grüner Haken bei erledigten Slots, großer Button `Überspringen / Fehlt`).
     - Mitte: dezenter gelber/weißer Sucher-Rahmen + Live-Hinweis (`Licht an` als großer Toggle links, falls Keller dunkel).
     - Unten (Daumenbereich): großer runder Auslöser (`72px`), links daneben `Zurück`, rechts `Slots-Übersicht`. Nach Aufnahme: 3-Sekunden-Vorschau mit zwei riesigen Buttons: `Passt, weiter` (Grün) und `Nochmal` (Weiß mit Rahmen).
   - **Screen 3 — Sprech-Notiz & Rückfragen (Voice-First):**
     - Großes Status-Feld oben: zeigt Live-Antwort des Copiloten als Text + Vorlesen (z. B. *"Foto vom Hausanschlusskasten fehlt noch"*).
     - Mitte: große bestätigte Fakten-Karten (mit großem `Löschen / Korrigieren`-Button).
     - Unten: riesiger `Antippen zum Sprechen` / `Stopp`-Button (`full-width`, `72px` hoch) mit starkem grünem Puls beim Zuhören. Darunter kleinerer Fallback-Button `Lieber tippen`.
   - **Screen 4 — Abschluss vor Abfahrt:**
     - Ampel-Checkliste: `Erledigt (Grün)`, `Fehlt noch (Gelb, 1-Tap springt direkt in den Foto-Slot)`, `Warnung erkannt (Rot, z. B. Asbest-Verdacht)`.
     - Ein großer Button: `Besuch abschließen & senden` + klares Sync-Badge (`Alles gesichert`).
3. **In 24 h weglassen:** On-Device-CV-Unschärfeprüfung (macht Gemini in Pipeline-Schritt 1 schneller und verlässlicher), Swipe-Gesten, komplexe Bild-Annotationen/Pfeile, Multi-Step-Profileinstellungen.

## Code-/Design-Snippet (CSS-Tokens & Push-to-Talk-Pattern)

```css
/* Outdoor- & Senioren-sichere Design-Tokens */
:root {
  --bg: #ffffff;
  --fg: #0f172a;          /* Kontrast > 15:1 auf Weiß */
  --accent: #003e9c;      /* Kontrast > 9:1 */
  --warn-bg: #ffd60a;     /* Sicherheitsgelb für Outdoor-Overlays */
  --warn-fg: #000000;
  --touch-min: 56px;
  --touch-primary: 72px;
  --font-base: 18px;
}

.btn-primary {
  min-height: var(--touch-primary);
  padding: 14px 24px;
  font-size: 20px;
  font-weight: 700;
  border-radius: 12px;
  border: 3px solid var(--fg);
  background: var(--accent);
  color: #ffffff;
  margin-top: 12px;
}

.btn-ptt[aria-pressed="true"] {
  background: #14532d;    /* Eindeutiger Aktiv-Zustand */
  outline: 4px solid var(--warn-bg);
}
```

## Quellen

- WCAG 2.2 Target Size Minimum (SC 2.5.8): https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html
- WCAG 2.2 Target Size Enhanced (SC 2.5.5): https://www.w3.org/WAI/WCAG22/Understanding/target-size-enhanced.html
- WCAG 2.2 Contrast Minimum (SC 1.4.3) & Text Spacing (SC 1.4.12): https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html | https://www.w3.org/WAI/WCAG22/Understanding/text-spacing.html
- WCAG 2.2 Pointer Gestures & Dragging Movements: https://www.w3.org/WAI/WCAG22/Understanding/pointer-gestures.html | https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html
- WCAG 2.2 Error Prevention & Status Messages: https://www.w3.org/WAI/WCAG22/Understanding/error-prevention-legal-financial-data | https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html
- W3C WAI Older Users: https://www.w3.org/WAI/older-users/ | https://www.w3.org/WAI/older-users/developing/
- Apple HIG (Buttons, Typography, Accessibility): https://developer.apple.com/design/human-interface-guidelines/buttons | https://developer.apple.com/design/human-interface-guidelines/typography | https://developer.apple.com/design/human-interface-guidelines/accessibility
- Material Design 3 (Structure, Spacing, Principles): https://m3.material.io/foundations/designing/structure | https://m3.material.io/styles/spacing | https://m3.material.io/foundations/overview/principles
- Android Accessibility Touch Targets: https://support.google.com/accessibility/android/answer/7101858?hl=en
- Nielsen Norman Group (Touch Target Size, Senior Citizens, Voice Audio Signifiers): https://www.nngroup.com/articles/touch-target-size/ | https://www.nngroup.com/articles/usability-for-senior-citizens/ | https://www.nngroup.com/articles/audio-signifiers-voice-interaction/
- Thumb Zone & Field/Glove UX: https://addyosmani.com/blog/touch-friendly-design/ | https://corvusintell.com/blog/field-apps/ruggedized-ux-military-operators/ | https://blog.olencontrol.com/post-touchscreen-gloves-wet.html
- Guided Field Photo Capture: https://vortyk.com/blog/complete-guide-field-photo-documentation | https://docs.oracle.com/en/cloud/saas/field-service/famai/t-capture-image-with-in-app-camera.html | https://www.theodo.com/blog/the-essential-checklist-for-integrating-camera-functions-in-mobile-apps
- Passwordless Onboarding & Magic Link Pitfalls: https://etodd.io/2026/03/22/magic-link-pitfalls/ | https://www.corbado.com/blog/magic-link-vs-email-otp | https://www.eleken.co/blog-posts/mobile-app-onboarding-best-practices
- Offline-First Mobile UX: https://androidengineers.substack.com/p/the-complete-guide-to-offline-first | https://particle41.com/insights/how-do-you-design-a-mobile-app-to-work-reliably-offline/ | https://www.strv.com/blog/two-writes-for-every-tap-optimistic-ui-in-offline-first-apps
