# 07 – Backoffice-UX (Planer-Portal)

## Kernaussagen: Shopify Admin Order-Detail-Muster

- **2-Spalten-Layout (2/3 + 1/3):** Auf Desktop links die operativen Arbeitsblöcke (2/3 Breite), rechts kompakte Kontext-Karten (1/3 Breite); auf Mobilgeräten vertikal gestapelt.
- **Header mit Status-Badges & Actions:** ID/Titel + Zeitstempel links, direkt daneben kompakte Status-Badges (z. B. `Paid`, `Unfulfilled`), rechts primäre und sekundäre Aktionen. Aktionen gehören in den Header, nicht in einen Seiten-Footer.
- **Container-Disziplin (Polaris-Regel):** Inhalte immer in klar abgegrenzte Cards/Sections auf einem 4-px-Grid packen – kein loser Text direkt auf dem grauen Seitenhintergrund. Maximal 1–2 Hinweis-Banner gleichzeitig, um Überforderung zu vermeiden.
- **Linke Hauptspalte (operativ):** Status- und Positionsblöcke (z. B. unerledigte vs. erledigte Items, Zusammenfassung) sowie die **Timeline (History)** mit System-Events (aufklappbar) und internen Team-Kommentaren inkl. `@mention` und Dateianhängen.
  - *Hinweis zur Shopify-Änderung 2026:* Shopify verschob die Timeline im Herbst 2026 ganz ans Seitenende unter alle Sidebar-Karten, was in der Praxis zu starkem Scroll-Aufwand führt – bei uns vermeiden.
- **Rechte Seitenleiste (Kontext-Karten):**
  - **Notes (Notizen):** Spezielle Auftrags-/Besuchsnotizen getrennt von der internen Kommentar-Timeline.
  - **Customer (Kundenkarte):** Name, E-Mail/Telefon, Objekt- und Rechnungsadresse direkt einseh- und bearbeitbar.
  - **Risk / Analysis:** Eigene Risiko-Karte für Auffälligkeiten (`Low`/`High risk`).
  - **Tags:** Kurze Filter-Badges zur Einordnung (bei Shopify max. 55 Zeichen).

## Übertragung auf "Besuch" (Reonic Planer-Portal)

| Shopify Order-Element | Besuch-Äquivalent (Planer-UI) | Konkrete Umsetzung für Demo & Alltag |
|---|---|---|
| Top-Navigation / Store-Bar | **Persistente Eval-Leiste** (ganz oben) | Immer sichtbar: `Eval: X % Felder richtig · Y/Z Fallen erkannt` + Pipeline-Status (`Triage → Fakten → Füllen → Abgleich`) |
| Order-Header (`#1268` + Badges) | **Besuch-Header** (`Besuch #Lindenweg-7`) | Datum, Berater (`Uwe`), Badges (`Prüfung nötig`, `2 HIGH-Flags`, `1 Konflikt`, `1 Fehlt`), Buttons `Foto nachladen` & `Freigeben` |
| Risk / Unfulfilled Items (links oben) | **Flags & Konflikte-Karte** (prominent oben) | `HIGH`-Flags (Asbest-Verdacht, Holz-Zählerschrank), Qualitäts-Flag (Kellerfoto unscharf), `missing` (Hausanschlusskasten), Konflikt-Diff Foto vs. Transkript nebeneinander mit Quick-Buttons (`Foto stimmt` / `Aussage stimmt`) |
| Line Items (links Mitte) | **Checklisten-Sektionen + Medien-Slots** | Gruppiert nach Gewerk (Dach, Zählerschrank, Hausanschluss, Heizung/WP). Jedes Feld mit Status-Badge (`gefüllt`/`fehlt`/`conflict`/`prüfen`). **Klick öffnet Beleg inline** (Foto aus Slot oder Transkript-Zitat mit Zeitstempel, kein Seitenwechsel) |
| Media / Files | **Slot-Galerie** | Fotos nach Checklisten-Slots sortiert inkl. Qualitäts-Badge (`ok`/`blur`/`dark`) + Dropzone zum Nachladen fehlender Slots |
| Timeline (links unten / Tab) | **Besuchs-Verlauf & Kommentare** | Chronologisch: Foto-Uploads, Gemini-Triage-Ergebnisse, Voice-Transkription, Konflikt-Auflösung, Planer-Notizen (kompakt oder als Tab neben Checkliste, nicht unter endlosem Scroll versteckt) |
| Customer Card (rechts) | **Hausbesitzer-Karte** | Name, Telefon, E-Mail, Adresse, Baujahr (`1968`), Wunsch-System (`PV + Speicher + WP`), Zeitplan-Wunsch |
| Notes Card (rechts) | **Notizen & Gesprächstranskript** | Ein-Satz-Kurzfassung, Voice-Notizen von Uwe und durchsuchbares Transkript mit Zeitstempel-Markern |
| Tags Card (rechts) | **System- & Prüf-Tags** | Filterbare Badges (`Altbau-1968`, `Asbest-Prüfung`, `ZS-Tausch`) |

## Open-Source-Komponenten & Admin-Templates (Stand Nov 2026)

### 1. Shopify Polaris – Status & Bewertung
- **Polaris React (`@shopify/polaris`) ist seit 01.10.2025 offiziell deprecated** (nur noch Maintenance-Mode, kein React-19-Support).
- **Nachfolger: Polaris Web Components** (v2.0 seit 22.10.2026 stabil, Tags wie `<s-page>`, `<s-section>`, `<s-badge>`, `<s-table>`, geladen per CDN-Script `polaris-2.js`).
- **Für uns ungeeignet:** Auf eingebettete Shopify-Admin-App-Home-Iframes und Shopify-CDN ausgelegt (`polaris.js` CDN-Lock-in), commerce-spezifisch und ohne fertige Split-Diff-/Evidence-Lightbox-Muster.

### 2. shadcn/ui (CLI v4 + Tailwind CSS v4 + React 19) – **Klare Empfehlung**
- **Code-Ownership & KI-Agent-Tauglichkeit:** Komponenten werden direkt ins eigene Repo kopiert (kein Black-Box-Dependency-Lock-in), Tailwind CSS v4 ohne Runtime-CSS-in-JS-Overhead, inkl. eingebautem `shadcn mcp` Server für Coding-Agents.
- **Direkt nutzbare Bausteine:** `card`, `badge`, `tabs`, `table`, `sheet` / `dialog` (für Inline-Beleg/Foto-Lightbox ohne Seitenwechsel), `accordion`, `scroll-area`, `separator`, plus `attachment` (für Upload-Slots mit Status `idle`, `uploading`, `processing`, `error`, `done`).
- **Timeline-Komponente:** Nicht im shadcn/ui-Core enthalten, aber als MIT-Copy-Paste-Komponente verfügbar (z. B. `shadcn-timeline` von Tim DeHof oder schlanker Tailwind-Block mit `Badge` + `w-0.5 bg-border` Rail).

### 3. Open-Source-Admin-Templates als Startrampe
- **`satnaing/shadcn-admin` (MIT, ~16k Stars):** React + Vite + TypeScript + TanStack Router + Tailwind CSS v4. Schlanke Admin-Shell mit Sidebar, globaler Command-Search (`Cmd+K`), Light/Dark-Mode. Ideal, da wir Python/FastAPI als Backend nutzen und kein Next.js-SSR brauchen.
- **Offizielle `ui.shadcn.com` Blocks (`dashboard-01`):** Per `npx shadcn@latest add dashboard-01` direkt als Dashboard-Grundgerüst installierbar.
- **`shadcnstore/shadcn-dashboard-landing-template` ("Chronicle", MIT):** Next.js 16 + React 19 + Base UI + Tailwind CSS v4 mit 31 Screens inkl. Detail-Ansichten – für 24 h aber meist schwergewichtiger als ein Vite-Setup.

## Konkrete Empfehlung für UNS (24 h, 1–2 Entwickler + KI-Agents)

1. **Stack festzurren:** `React 19 + Vite + TypeScript + Tailwind CSS v4 + shadcn/ui` (optional Basis-Shell von `satnaing/shadcn-admin` klonen und Demo-Seiten entfernen). Kein Polaris, kein Next.js-Overhead.
2. **Nur 2 Views bauen:**
   - `/visits` – Kompakte Besuchsliste (Status-Badges, Flag-Count, Adress-Suche).
   - `/visits/:id` – Die **Besuchs-Detailseite** (unser Demo-Hauptscreen) im Shopify-2/3+1/3-Grid.
3. **Inline-Beleg statt Seitenwechsel:** Klick auf ein ausgefülltes Checklisten-Feld klappt entweder eine Inline-Beleg-Box auf oder öffnet rechts ein nicht-blockierendes `Sheet` mit dem Originalfoto (inkl. Zoom) bzw. dem Transkript-Zitat.
4. **Konflikt & Nachladen in den Vordergrund:** Den `conflict`-Block (Foto vs. Transkript nebeneinander) und die Dropzone zum Nachladen von `Hausanschlusskasten.jpg` ganz oben links platzieren – so ist der komplette 2-Minuten-Demo-Pfad ohne Scrollen sichtbar.
5. **Shopify-Fehler bei der Timeline vermeiden:** Timeline/History nicht ans untere Seitenende verbannen, sondern in der linken Spalte per `Tabs` (`Checkliste & Flags` | `Fotos nach Slots` | `Verlauf / History`) umschaltbar machen.

## Code- & CLI-Beispiele

### 1. Setup mit `shadcn` CLI v4 (Vite + React + Tailwind v4)

```bash
# Komponenten für die Besuch-Detailseite in einem Rutsch hinzufügen
npx shadcn@latest init
npx shadcn@latest add card badge tabs table sheet dialog accordion scroll-area separator button attachment
```

### 2. Grundgerüst Besuch-Detailseite (Shopify-2/3+1/3-Muster mit Inline-Beleg)

```tsx
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";

export function VisitDetailPage({ visit, activeEvidence, onSelectEvidence }: Props) {
  return (
    <div className="min-h-screen bg-muted/40">
      {/* Sticky Eval-Leiste (Demo-Pflicht: immer sichtbar) */}
      <div className="sticky top-0 z-20 border-b bg-background px-6 py-2 text-xs flex items-center justify-between">
        <span>Eval (5 Testbesuche): <strong>92 % Felder</strong> · <strong>6/6 Fallen</strong></span>
        <span className="text-muted-foreground">Pipeline: Triage → Fakten → Füllen → Abgleich</span>
      </div>

      <main className="mx-auto max-w-7xl p-6 space-y-6">
        {/* Order-Style Header: ID + Status-Badges + Actions */}
        <header className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">Besuch #{visit.code}</h1>
            <Badge variant="destructive">2 HIGH-Flags</Badge>
            <Badge className="bg-amber-100 text-amber-900">1 Konflikt</Badge>
            <Badge variant="outline">1 Slot fehlt</Badge>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="outline">Foto nachladen</Button>
            <Button>An Planung übergeben</Button>
          </div>
        </header>

        {/* Shopify 2/3 + 1/3 Grid (stackt auf Mobile) */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Linke Hauptspalte (2/3) */}
          <div className="space-y-6 lg:col-span-2">
            {/* Risk / Flags & Konflikte oben */}
            <Card className="border-destructive/40">
              <CardHeader><CardTitle>Offene Flags & Konflikte</CardTitle></CardHeader>
              <CardContent className="space-y-3">{/* Asbest HIGH, ZS HIGH, Warmwasser Foto vs. Zitat */}</CardContent>
            </Card>

            {/* Tabs statt langem Scrollen zur Timeline */}
            <Tabs defaultValue="checklist">
              <TabsList>
                <TabsTrigger value="checklist">Reonic-Checkliste</TabsTrigger>
                <TabsTrigger value="media">Fotos nach Slots ({visit.photos.length})</TabsTrigger>
                <TabsTrigger value="timeline">Verlauf & Kommentare</TabsTrigger>
              </TabsList>
              <TabsContent value="checklist">{/* Klick auf Feld -> onSelectEvidence(field) */}</TabsContent>
              <TabsContent value="media">{/* Slot-Galerie mit blur/dark-Badges */}</TabsContent>
              <TabsContent value="timeline">{/* Chronologische Events + Notizfeld */}</TabsContent>
            </Tabs>
          </div>

          {/* Rechte Seitenleiste (1/3): Kundenkarte, Notizen, Tags */}
          <aside className="space-y-6">
            <Card>
              <CardHeader><CardTitle>Hausbesitzer & Objekt</CardTitle></CardHeader>
              <CardContent className="text-sm space-y-1">{/* Name, Adresse, Bj. 1968, Kontakt */}</CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Berater-Notizen & Transkript</CardTitle></CardHeader>
              <CardContent className="text-sm">{/* Uwe-Notizen + Zeitstempel-Zitate */}</CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Tags</CardTitle></CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                <Badge variant="secondary">Altbau-1968</Badge>
                <Badge variant="secondary">Asbest-Prüfung</Badge>
              </CardContent>
            </Card>
          </aside>
        </div>
      </main>

      {/* Inline-Beleg ohne Seitenwechsel */}
      <Sheet open={!!activeEvidence} onOpenChange={() => onSelectEvidence(null)}>
        <SheetContent>
          <SheetHeader><SheetTitle>Beleg: {activeEvidence?.fieldLabel}</SheetTitle></SheetHeader>
          {/* Foto-Zoom oder Transkript-Zitat mit Zeitstempel */}
        </SheetContent>
      </Sheet>
    </div>
  );
}
```

## Quellen-URLs

- Shopify Polaris Web Components v2.0 & CDN-Migration: https://shopify.dev/docs/api/app-home/v2.0
- Shopify Polaris Web Components Versioning: https://shopify.dev/docs/api/app-home/v2.0/web-components/versioning
- Shopify Polaris CDN-Endpoint (Web Components): https://cdn.shopify.com/shopifycloud/polaris.js
- Shopify Order Management & Timeline Doku: https://help.shopify.com/en/manual/orders/manage-orders/managing-orders
- shadcn/ui CLI & Installation: https://ui.shadcn.com/docs/cli
- shadcn/ui Komponenten & Blocks: https://ui.shadcn.com/docs/components, https://ui.shadcn.com/blocks
- Open-Source Vite Admin-Template (`satnaing/shadcn-admin`): https://github.com/satnaing/shadcn-admin
- Open-Source Next.js Admin-Template (`Chronicle`): https://github.com/shadcnstore/shadcn-dashboard-landing-template

## Quellen (Grounding)
- polarisviewcomponents.org: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGFOVMwL2ZzXaV5exJ6mIoyGNQb2d5sLSuEvWmwrQbq-ufO4p4GCVa4Fie78jQ0oTHUOiaf7xHuoMRelfPP7zZZsH7hDAc_N_uSjxX_wBugrV08GytHHkiH57qju_Ph49zpN0REpwAF8I6ItOVG3qEF_CDtYIONO_VvzU1JknsaN0HAMzsuUPUyILJ0JFc4avuds9bkUGsqoM5MTPhJ
- shopify.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH0u7XriMdGE8Q28jhUq8VLiHxdJJw8GfHxVnGmrPlQA-xHjsU9faXB_69QoNLASJYst4h3fZFgkz0ueHK0r9ZhmP7x0Tt5NJTRGQWxEfLLr0rMJE_rTMt9gGO5PHoEgGQrwkFKueCmhkAl6T4Q6tMOIK_ZjJ9k9PAC
- shopify.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFnFFzMKv8DXglNseGo7DaCwhPtts_xY4ntMzgIFl9x723BtzhcJmZSM2RT3mTgFT5Zl5Uik07uatlVNlLPkEs0AOf7_km36dxenNNoYSAnhnKT-x1GJcwubQFmkO4H4hiEwp3evja1W03vg-0CILSK-PDVkAJ3BQVQbLr4EA_D_UXJgMQokYIjQ0ty
- firebearstudio.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGqAgfZh8bL4HNjQQ5dkzVuf12_SNTMzQyYT5_GCIO3EWm9qjyUBf_s5Yq4oDLbECaE6qx41BnfGknCc1g8-UKBEYyfOG7zBYan5N0Q8SeCQ3fUt5P0MXnr1mtMGUCXDDqY3q3F1iBbCg==
- vibecodeapp.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHT6Uav2Qd8dalSFhZ8z_fTtyBp0AB2b6-TTpm1vXSd9uzZNA21Ym6BDPC2jZCpXfj-qK7wweriH6EDtwwiQXqhUj4v0HqtmIA5Is-XZqdaF9yHl2eT1LOEwfBZnwKGlTsFxks=
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGx1E_mlFh_LB8Q4UDPEf_eaDdJ8iBPngz0mUjHs_X_uzza3RgPm2EWtb7X4LWe0G-8sGbovZubJKOB9_SBWWdq3yJdrHokeoscmgOYnlorEefT5UfeJpBfcomHz-nPGNRaAUhzmcVXCA3Kx35sYp8lt7F3HYu0og==
- shopify.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGvua5ZyySbUu-vFtXxUugbcz2lffep3pvvUcx0J7-PARaKvF4CWW9nUdPskFhptB1RQkVEmwSkZ8zfX2qPI8oG6cwGYcYxlQpTGXHBOy5uNTZ4ggm6RSnZeSf4OlBzQFU-
- hostadvice.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGe5HsMPY64g1l5dIvHYJ4b-LWomi6PIBY13XJzI21bnzscs-KNjVlLjJML2CjcYHKVqHUSBG1U2B6nLXVNcL_ms1hTrbzwEHRzXq4qc2OotOPeJVIxQ9Pzso6AwXstrQ1-O5NpSPgZWZkfIxH3rrLo
- shopify.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGl0wob_FZ0eR0excXPSTNycmxE6bZlO5ynto6Q8qKJWQ0F5jjUIVs0bHegrZUDezN1dKoFsmXqZ_XWWxfZB68FR00BLG46sJcFJCrowaQL3RVJqRaA3O7OJKhCPD9PvlwUTaeA4qhU-hDKtBdPUTpJLmovZRfSuz7QP3RsyqJUWOrC
- aide.app: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFzjNF0ZJuuDmwyX7k12CGJjkmTpgRx7K-y0JD0CJ6Xi3bzWtS2CHFaZT_qXkbeysQm6zy7cJya_So5pMMsECsMSCUsqgXnpGEDgAdohA9RegLJB4VtHDcXr3zdCVtoyh5eNaa3
- ecom-store.pro: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEWTEqtZtyxiUje2zwnzkRHd_fU0sDC1w3GUkpNMk60dIGkJlzmSM3b3-buzHrINSE7Q-e77Hi8s9IC1WHbX48AvJLeukajyXl_9Ts191ilx08QhyRF39wVTfPjuwyOiNLokSgmBODdm_vWsmJ2FFWsw5ILjlTPfK8SHY-TW0W9
- shopify.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFT_536sOpF2MqBr-_wdp_WtEIaSXGuGcgzCGbe7pHT35EGBKMakv46Ty2WhLM_FqEW3ci8Qn47s-g7lLVBhiyvXHK5MmH45L-kdIlp1n3hMA7nU1NGGvtd81mTwJs0DqqHtz_S5QJJzSF0pFXmoFp3GvU9BLXJkNtPh1VGbWVI4YCU_1el5V_e8UppCeTpzWbzfMoavZ35
- shopline.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF69GJ7MLHaO9s81-OoYCKe1Uc41GCIzpx3DYAlCAyNrxk47jBoP5wqLgAmYlQDacorAQIDi_6lBIH2WTGHgZz5nDCgGuLogHf5WYBVHv-Ckcy48ylly2bHWFzYnOcecuP4PUiwQWtxh6DwS6rUVzkBV_NFuRDwtiV-28CWKLolBs9FJMprJCkrrFW-Usk=
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEdVBKAsnLwWIdmu5EzWIdLczUPDR7Eg9Kyrn9lMXpqHXN3mWGvszfhjKTruzr-PlSPqZ27EooTKxrLWbQJAHxx7icZs4EaASFdQOE37QLvbjJksQ_0-b-3MGp6GuJnhS6138hHXf4=
- nodusworks.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG4jWN32vUPrwVRC91RJerY2-b38ld3SGCJ-a2dgqLbdcp6c2UgyF5VNLfD0Ju7J1IF3QmRoCqYJMl9TxyEfPGUkrobq-E1wXK3SUAwQC5dE8TCJ5EFXSOFUtT6l7J_DmZW9qOB71BIco_3yX1RHTaPKKH-5qr6xId7h0vcjnm7OBJ-E3oLOI8TT-4kTP-GV6ZVpIAUJHQwpDTtSg==
- shopify.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHjsRAMNxt4TsqxooTOM_8G1gmyQSDy31dYI6OXZ2U7lun0yEzCPNDC6bg4pvt76FkT4iWfyEX4zcCiWTMIzfASTHXLCCzHtNSYIFS8FOwV6ZtKD6aRBnqz8S47_EU78Rk-uRJdxUF-FPhozOPM37E8rTWPbNd4zfWKdJHaon85iDJb_rBOz9HV
- optionwise.app: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEwaIFMMPQ2HLEWIWAPlyZJFCGr8j_qKLGaAhybKE2ras_yKHqQlQenT8NDSpXXBO8RAYNbaw7HwBp2doW0dkqmGmja70I94NNkFTOdb7FSxyBqXcxhmqCtiXWbHKayV2If0e8Ykr6YxJ608XWa
- shopify.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFEhv8wFTgnhFavjIRjzpQnjjPwP-BK1GYt3HalqVIZwn4SXF8ieDkuIjLVGJ8QFgHYMAmb44sSC4P0TRo7wLoDb-rlnHSceDmWnmp_21zOSCFM5R8Gf5CXybJ3R6F-Vv0cy9rI8toZLqMgMMOvPTzmzHvbJO8rsw==
- shopify.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHFNi_E7Eun9Kzb6cYA1QIWRGtdXP7TtOP05Vqx3DJ7d6wn-7nqyTKo9PczR1mtB-II7rgNObGWyV59b2ozi6_Ac3Z07gSsBC9ulLfFuMye830bOe8xBCUp_za9TSpEXtU5ElrQv1JNKR5BGGgyBQHj7pD-AbsB21c2T4QakAuUleVYt4GP56xv6A79sVCk
- shopify.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFhbnwuzeFC_1yMgdgG83zoWPWDsSunD-6zllLoDwTkL8VLedcozHoNBC9qa8fHBvZFNEBfpb588m3z91xtGBIp3BL2maVUptbMiVU5Y-MGtlkPqT4k0Ur20FAO5HKv7LPAtp4jOJgAC6otu-EcQ1Rg3VzjU1O5ZlQdZiRZP2W_9Sy_BXkJWn2WJgke4_bWkyyjOas66kArMzaA6f9w-8vf-N-zpuz3SuZqxviV
- shopify.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF1yeAWRD1UzmpMW_2Uxyo1RofyeW_fbtwaFs2ZVgbebKRP4-9eWDSqsyOcusGh3Z0VsFdwt8eYrbJKAfGbv1dmHFqcGHq5n82cvkXLFOF4blce2FNQNFFNmqBNQuVDWGw6eKZS4xCTYuVI9TExhBw55RtYvZAebwLs-bFPJ8V9a2sGsZ2I6n9KVTZO4w==
- designsystems.one: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGH3x8DLqMMQ4g5GSXc-_a5-Q5wiLSVGpM-p-pcQOX9Jb_MDBCckbI9mCUoAFm-5SXVGgrQHfPfdgXOmFAbye9WVUFuXfD-KJfBzi8tOeB0fa4D-7Kxsfw9mZE_Pn6EEf1BM5I782g0A4ja
- identityforge.io: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHMC_elPWGWO3HGtplji-fQxQhM43svMaWtxlJoap9FauQ3R_uB7oxkAd7LCN_-Z27ahcd7PsckO2Ngnxfozbw5zksOnf3-TiEeDwSnjPK01Rq7jFG4mEwsKk-utHhfcR2hFi1wBsLxWNvN_SAB8APjx2I=
- shopify.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG7kFcj3huE82amrht6RS5BJwjWu08FOtVImEQcHRSR8N9TGBX6d1cJERCantgHt8gqYtc0ufDquvJb3Ch1srVBlJJvND6Nq-UQbQrmo2EiPmDdBSgMuFskVNN1BW08JfhJOg==
- github.io: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHBr23rRE3qy4vjfOAzggVpcncTX90q4TEfFkM5KLCIthtjSFMh087X9J7qlvhy4oVaOn1MI-vVNu2biTPn8e6js-v_1jshCH86AcPJi-_L2UA6FSUuvZolmESHO4u7hJAHrxMlmwLAsG7f5g8138QRz3DWTypb3VaAnVMPQx-OrZwvyTI-7ErkIfKI176bVCFC2D5M61sIgA==
- shadcn.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEnhpVIRgoE_9dWnDTaScY7SrzYeYip8BxbkkPIfnXS6R0SF10psXtyS3VXtBx3jmB9IzxDo9UHdb0Y0qcNZXIWgjNoAWIqSOIVIpIGGa1zDU7g8zqKIRz5yYFlqnsZoxDN7FC9q5MgYg==
- webconsulting.at: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFtM2SAsGdGe_YAfiG9FMUUPxFr3--t5e966XUGHGAwoOC-_7PVsjmiv3D4nYrHO-crUFzQoSR4H2VyJNfoH6l1r4p4_JK5leehF7ytgMqk5I0hHsZZzGAnSGTTjfST2DTcabsYxkdEQ8_eToWNuu9y
- csdn.net: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHgOzNDVTBn_w8Po3DoTTFzBaV9lptgLjJ-nIwZhZKudyYLFVa6OJ6qjYs-A5svyv-H04DY5XiOyxyGd3imxh1omPUl8jIqPoKDUNBjOV-2jZKYtk1pHyhdOg1oo-RvO15sC_yGm4lsosRYh8uJrfSqhqvV
- shadcn.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEkPlRsGhSLmwViTkKc9PCGiTxVKvOtirrbG60SxChh_wjSKtZtOH8yHU7BdRND9iXty_6RVhaQH-tnbpCjDgVdYIlopQY4htIbpp2xmfZmG1HFJc0lRN6lN-lzpSTBMLpXvyKrw1JB89nyEQ==
- shadcn.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFFU2KEvjA0lG6CX-xozND2cAsrlTDZ6ewBYtKsomJoD42oCSFel978ERn1npL9Mx8JCOaTjkWBoaalcH9kP24TdJIGzRJnDDzWG_f4ngGDZP9e2AhiJez6qjniKHlM9LM4Pok5wzfLpmY=
- medium.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG8lp2I0zdsFLceNsIpZ6n4EMoTb8Me_m4oExdatSiCAPNNNIbvvtW5lNTRngNiS-5jaMlPlH6WwRlF1KtQMWtkTeBFKP3CSjgZ3lrLeT6BD5s1yM-1jmrKZ7b8C-1h4TlVhUaa-V-iFW55kq435CktJ9UiuFEVSqMY8V4lg9TqtAVNQd768mCdwg==
- reui.io: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQE717fXG4muOtJ2WQ6apBER-G0knE6T8A2EP65j-Ml1Be7UsU02t178xhfktSDhOBpNzKT_wPzkaYcu7mCCM5X4catrRuld0KPjHyj3WhjmHeg1UkvZPszd6g==
- allshadcn.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEF9J4hsE4_8Rcevie5uw7Py_YrrzyinF37XnwinmnDNT2jYR0YPACb3ZI44HsfmJ646x3bA_wae3CBT8AP6u3Vpys3X8gCz_VUDk9ZlAVUnLEwm97DLBRIVILlnI_3aN75Uo2bj1k=
- timdehof.dev: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG25Vncq5UL2pBf-lY0ByTqk5DJzhfldFhi05NfAnJ8iv6FZ__AdtFohKqphPSkJWhjOVDkgLvpLS1LAz-Nmwkg5d_-DBzgtu_RFm_goEttEeBPQSC1ZdNSkW91b_Fd0X6RDYs=
- shadcnexamples.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFdDX23BTnJSeHX2F_kLJRRv-LJcHdMzkTLCsiGyh45-dLEOPsz4v9nvkJ4CDNgjYGsHd-fcw8c6trwMsucf4SBq8zvgyj9EOcyt3PXDcdLuAfazxI9xJt7AQ==
- deepwiki.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEVRf38EDzDOnuOATQHfnyY3PEcSbEmKTzeoZKE_buYBGoVgzCsdhKRBEIX8yQticMQOOX3HrUTFZnQ27JvbZXgujcnhjPVW7FCukwEQiYF8C466NoOjrZqPuoEokLIi2Y=
- sourceforge.net: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGNLB-RHaE8W2cLl0RlgZzsf5vexQNPqU8N86LP3prF2v1SqQjJ3EJMZIr_6GO7ly5UHs-nyTczGVR36ZrQ6dlNBgGfDF2YkSJdnqyXMjAW9pUUegEyJ2SBmr_KdL7Uqw7t02jTuZ_a6oy0FPmuXV1bx-Ilb-Y=
- shadcn.io: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGhcNb6vYI1tzoM7qNXc7yuoVx3wKTqbiG_XJfa1uEaGB8BL35t31BaV5tcbenBrr-O8yv9qMO-d3Q8xo366JhwVIcFX9EnkwvTC4uLmqOupTTvmYEtKSZ_AhteolgosihVjeqcJQ==
- shadcn.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFfxk4vItO8DLX1Mi6lOOafnTrtlgwucPt0tLAdMKlp9TRGiHc4TRshvaY3xUcIeGE6Kr5tVnQ9VNC7jCkG5NoWi-JxKl3Zg8wi-Dl3gd2JMSeu
- github.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGLpR2PweOmaDXWBj6F-rvOa0QPwejYCFyG-UrAPc8JtjvGtjQQX-ynhZTlCekgNGf27c4iVZnuhECYKaZczZRXYBVP854aJK5BESdiw23lMyli-c6ao3Er_WD37C7CjMMpovmysaXC1RkFre0dGm12u1Bv4cBl
- shadcnstudio.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH32gmAY_JHZnNPP2qyNjVlNyE_xbVkgvXrXl1mPPABAl7P2mKT8Yh7LROKaJ2LvJFphIK7po7CbIiqVVvjXOL36CEwowWnCyNcTCAi0Qr5JQjVrQkPR4tM--eSzCV-v40L9RzyPYosf_QNyt9G
- powercommerce.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGBhsVHCiOz-cpgeAM5jXZijMtxVj3lcdCaU58fm1JoFzen48onQ8u_LLkvjxFO3GavERVv6ux93EXoKwZWzNawFD9E7S6iLClJTqBZs0_vAaGN-yAvAh4A5iq_1he-OOReip9SW_xYrPCkEdn6-q_crKdQ2qc4kqQTvicjDEc2NyqdzueKlc4MQUyxtH_qTtcBqhvoj9Rzyn6_p9yEKIuOQoCivuK2Q77DtZeFgJ8wEKR0u9rrqK-dOSn1-YVdr5aa6tM=
- selfnamed.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGzUqufZVoaekcIE-4rnCqC59RbWUn4Q4qOUVZ_WW4-zJfz8ljVRJoyWqvYHCmo0n6S1Rhn3QgtyXjKOwmMYVyb1FNvtCDlnHPE-XB2z5dMw_UJWs7hc76yz_GA-l9Q2NDwVOvx8MBkkMDudNn_J_uVaCKG_DBJvb3_DLDseIczupKRXWhI0RBY4vl0opyhJjk6
- ycombinator.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGwBiOK2iQdX_dGl27EIfVkT963dfFo3DnRD6wo7Pc2Bb5r1X7wN9rlu2RsuNn8j0ISPgd2snBVQbu8YY_CaXnlK0XW-nDZHi_DwTfKcPKV3Yh5q7lC9gDG4gwwXyXfnF-i5Pw=
- jqueryscript.net: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFbQhKkJEsq-gKCLqwFf0jQ1x_gni2v5PuQCOHmp-pYFnzlA0LgNy5S3u_pEkGWF1xxM3rWNZ9f_AsTMeVFtZwNetJXmQeiD1Wc_YVl5wzINpFsvQJGgSqit9j7-B3wXrVhS-UTit30SqX1oP1U7YI7