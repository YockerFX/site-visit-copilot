# 08 – Reonic: Produkt, Zielkunden & Abgrenzung

## Kernaussagen: Produkt & Zielkunden
- **Positionierung:** Reonic (Reonic GmbH, gegr. 2021, Standorte Augsburg, Berlin, London, São Paulo; 101–250 MA) bezeichnet sich als *"KI-Betriebssystem für Installateure erneuerbarer Energien"* und wird von über 4.500 Unternehmen genutzt.
- **Zielkunden:** Solarteure (Haushalt & Gewerbe), Wärmepumpenbauer / SHK-Betriebe sowie Stadtwerke & Regionalversorger (z. B. GASAG, SWB, EMB).
- **Kernfokus:** Sektorkopplung (*All-electric world*): durchgängige Plattform für PV, Batteriespeicher, Wärmepumpen und Wallboxen/E-Mobilität.
- **Funktionsumfang (End-to-End):** Leadgenerierung & -qualifizierung, CRM/Kanban, 3D-Dach- & PV-Planung inkl. Verschattung, Heizlastberechnung (DIN EN 12831) & hydraulischer Abgleich, Energiesimulation (< 400 ms, Rust-Backend), Digitaler Schaltplan, Angebotserstellung & digitale Signatur, Installationsmanagement, Zeiterfassung, Rechnungsstellung, Kundenportal sowie gebuchte Services (KfW/BEG-Förderung, Netzanmeldung, Photogrammetrie, Finanzierung, Baustellenservice/SchrottBienen).

## Bestehende Vor-Ort-, Mobile- & KI-Funktionen (NICHT nachbauen!)
- **Mobile App (iOS & Android, offline-fähig):**
  - Zeigt zugewiesene Projekte, Kalender/Agenda, Aufgaben, Zeiterfassung (mit GPS) und digitale Unterschriften.
  - **Fotodokumentation & Offline-Queue:** Fotos werden direkt dem Projekt zugeordnet und offline zwischengespeichert; Fotos vom technischen Vor-Ort-Termin wandern später automatisch ins Installationsprojekt.
  - **LiDAR-Aufmaß-App:** Raumscan mit iPhone Pro / iPad Pro zur automatischen Übernahme in die raumweise Heizlastberechnung.
  - **Meeting-Aufnahmen & Notizen:** Sprachaufnahmen in der App (fortsetzbar auch nach Schließen der App) sowie Team-Chat/Notizen mit automatischer Synchronisation.
- **3-Phasen-Checklisten (Baukasten + KI-Template-Generator):**
  1. *Qualification* (am Lead/Request: telefonische/schriftliche Vorqualifizierung)
  2. *Consultation* (am Offer/Angebot: strukturiertes Beratungsprotokoll für den **Vor-Ort-Termin**, auch in der Mobile App; erfasst To-dos/Infos zwischen Angebot und Montage wie Zugang, Zählerschrank-Fotos, Eigentumsnachweise)
  3. *Site documentation* (an der Installation: Baustellendoku & Übergabeprotokoll)
- **Bestehende KI-Funktionen (Stand Nov 2026):**
  - *WhatsApp KI-Assistent (Team)* & *WhatsApp Lead Assistant (Kunden)*: Sprachmemos transkribieren/zusammenfassen/zuordnen, Fotos/PDFs (inkl. Auslesen von Stromrechnungen) ans Projekt anhängen, Aufgaben/Leads per Chat anlegen.
  - *KI-Zusammenfassungen Vor-Ort-Termine:* Reonic transkribiert Sprachnotizen vom Termin, fasst sie zusammen und ordnet sie dem Lead/Projekt zu.
  - *Validierung:* Prüft geplante Varianten gegen unternehmensspezifische Regeln in natürlicher Sprache (aus dem *Reonic Wiki*), z. B. Wechselrichter-Speicher-Kompatibilität, Verstringung, Anlagengröße.
  - *Weitere KI-Tools:* *Call Agent* (Telefonannahme -> CRM), *Komponenten-KI* (Fehlercodes/Anleitungen vor Ort), *Building AI* (3D-Dach-Erkennung), *Ask AI* (Schaltplan editieren), *Vertriebs-KI* (Angebotsentwurf, Konkurrenzvergleich), *Autonome Agenten* (Follow-ups).

## Lücke für unseren Hackathon (Unsere Abgrenzung)
In der öffentlichen Reonic-Doku **nicht gefunden** (und damit unser klares Alleinstellungsmerkmal):
- **Aktiver Echtzeit-Voice-Copilot während des Termins:** Reonic transkribiert/fasst Sprachnotizen *passiv im Nachgang* zusammen, warnt den Berater aber nicht live per Sprache, welche Pflichtfotos oder Fakten vor Abfahrt noch fehlen.
- **Automatisches Multi-Foto-Triage & Qualitätsprüfung:** Reonic speichert Fotos am Projekt, sortiert aber keine unsortierten Begehungsfotos automatisch inkl. Qualitäts-Check (unscharf/dunkel) in *Consultation*-Checklisten-Slots.
- **Strikter Beleg-Zwang (Grounding) pro Feld:** Keine öffentlich dokumentierte Kopplung, bei der jedes Checklisten-Feld klickbar auf die exakte Foto-Stelle oder das Transkript-Zitat verweist und ohne Beleg `missing` bleibt.
- **Cross-Modal-Widerspruchscheck & Baustellen-Risiko-Triage vor Planung:** Reonics *Validierung* prüft *fertige Planungen/Angebote* gegen Wiki-Regeln – nicht Rohfotos + Gesprächsmitschnitt vom Vor-Ort-Termin auf Widersprüche (z. B. Kunde sagt "Durchlauferhitzer", Foto zeigt Gaskessel) oder Asbest-/Zählerschrank-Risiken.

## Konkrete Empfehlung für UNS (24 h, 1–2 Entwickler + KI-Agents)
- **Kein Reonic-Klon:** Kein eigenes CRM, keine 3D-Dachplanung, keine Heizlastberechnung, keine Rechnungsstellung und keinen WhatsApp-Bot bauen – das hat Reonic alles bereits.
- **Als "Phase-2-Copilot" (Offer / Consultation) positionieren:** Unser Produkt speist genau Reonics *Consultation Checklist* (Übergang Vor-Ort-Termin -> Planung) mit geprüften, belegten Daten.
- **In Reonics Sprache pitchen:**
  - Begriffe nutzen: *Technischer Vor-Ort-Termin*, *Consultation Checklist*, *Segmente*, *Haushaltsprojekt (Residential)*, *AC-Installation / Zählerschrank*, *Validierung*, *Wissensdatenbank / Regeln*.
  - Kernargument: *"Ihr habt WhatsApp-Assistent, LiDAR-Aufmaß und Angebots-Validierung. Aber wenn 'Uwe' vor Ort 14 Fotos macht und mit dem Hausbesitzer redet, landen heute unsortierte Dateien im Projekt – und fehlende oder widersprüchliche Infos fallen erst am Montagetag auf. Unser Copilot macht aus diesem Roh-Termin in 25 Sekunden eine belegte, widerspruchsfreie Consultation Checklist."*
- **Integration im UI sichtbar machen:** Im Backoffice einen Button/Status *"An Reonic übergeben (REST API v3: Consultation Checklist + Files + Notes)"* einbauen, der zeigt, wie unser Output direkt in Reonics Datenmodell passt.

## Reonic API & Webhooks (für Export-Konzept / Pitch)
- **Öffentliche REST API v3:** Dokumentation unter `https://api.reonic.com/rest/v3/docs` (in jedem Workspace unter `Settings > API / Developers > API` aktivierbar).
- **Authentifizierung:** API-Key im Header `X-Authorization`.
- **Relevante Tag-Gruppen der API:** `Residential Projects`, `Checklists`, `Checklist Templates`, `Files`, `File Folders`, `Notes`, `Tasks`, `Activities`, `Webhooks`.
- **Konkrete Endpoint-Pfade & Payload-Schemas (z. B. für `Checklists` / `Files`):** **nicht gefunden** (vollständige OpenAPI-Spezifikation liegt hinter `api.reonic.com/rest/v3/docs` und ist im Webindex nicht im Detail abrufbar).
- **Webhooks:** JSON `POST` an öffentliche `https://`-URL (Antwort < 5 s), signiert via Secret (`whsec_…`), Event-Filter u. a. für `project`, `checklist`, `offer-signature`, `contact`; Test-Event sendet Header `X-Reonic-Event: test`.

```python
# Verifiziertes Auth-Pattern laut OpenAPI-Spezifikation (konkrete Pfade: nicht gefunden)
import httpx

headers = {
    "X-Authorization": "<REONIC_API_KEY>",  # securitySchemes: X-Authorization
    "Content-Type": "application/json",
}
# Vollständige Endpoint-Referenz: https://api.reonic.com/rest/v3/docs
```

## Quellen-URLs
- Reonic Übersicht & KI-Funktionen: [Reonic · Erneuerbare Lösungen](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFJ4Xkb5vW7rTJSk3VLBaH-HGSRzaMmmY6gyPg0cWSGh_JmoullnUgDPELu3LwfRPQ5fT5mJ9qrlLiatgQaCu15eT6Mxq-rbgaEUgIaEg68)
- Reonic AI Übersicht: [Reonic AI Documentation](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGfw9BtIEBO1mMS5mwBqXfdaSTEJCiHERSPJUyFlK_xJFLmg1_4e7YKRcxS4nBu-0zxubNlPFmkO2p7jF9MvEYPtLDn9jmN_7N82HXfqrJMCLl_VdTrVcOut1_raeq3cA==)
- Mobile App für Installateure: [Reonic · Mobile App](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGLjAaQV4oru1SvkC1tjOCgfuancZnkvdTjiPBWZoHVN7iLYzxFt2zK0Rkenve12PghHfHUSuMB1espLCr9VDzaAXJsoi7UfFmTo5NvVXYePIa0zq__JHQ6OcEe_QWqJkA=)
- Checklisten (3 Phasen): [Checklists: qualification, consultation, site documentation](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGtJcdCWUjiMpxUXD-gplsh8YDG-w6q6eGYX4COspqrRf03jRcCjFAy42N786UjFDCyzKN0Ay82P47lJG0ABg0PEcLLZrxdfHHmHZuAJFwNFrhbBhC6aaPQRLGfavR_Ke8J2S6vxgSzdPyOkGiyxTD81qIglY3Eh9LyXYnzGA==)
- Installationsmanagement & Checklisten: [Digitale Installationsverwaltung - Reonic](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFUElWMuTTboMrJtgkx5OIihgC0VDedha4VMHvmRPmf0nFqGvxE29ZHCQ651_r1FgG-4-lRn7G9WTHhEbxaQ2BEhMhic8fNenOU0fijdFukStKXaNxMfI7feRVwxASsj0b6QOHyqx5HcEo=)
- WhatsApp KI-Assistent & Lead Assistant: [Reonic WhatsApp KI-Assistent](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHpX8MuOVtlBmah3_NhjiUZK0SDVDmT4TRrmnfFkwlYOoDqUmt4kNjrXLd_4pYFjy_f3ghHelsZ94jIOhWeikklAMN_nbY2fpraFf5J45TSKO8bcwgCxUs-u-zI) · [WhatsApp Lead Assistant](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEDqo0hk526XLo1hbQ-bR9MLPsdwJCHT-zSNubW3yymq1UaeRnZueY4Rxyzp0G9PFtBnO8upBC-DChMBZ8rAv5gBhQoTuaeu2agRQdrwicxb8GJ1zqkt9h_AP3Vx6ObDCPr)
- Validierung & Vertriebs-KI: [Reonic Validierung](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFnT671f1d4YXqIA-G-2TFgUgSftXinThOPxQVt4qcrPSy1TCRv4bld0uam7XboyBNcC6c43dwef60Gewl054FYKC7yCViiiQwJxXwXx_VSdiBxd-QIQdITw2idFh4=) · [Reonic Vertriebs-KI](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFZMlYVq0gsOsm5k_8LUV6eEBhVmV4p-TXV1vqILMhQg5Bo1vtf61NErWyybzPldH4HyWY4n-5bbL_XDTJdNMWZSV2MsgK22MJb9aEePXZNG9l3IofEgizV)
- Reonic REST API & Webhooks: `https://api.reonic.com/rest/v3/docs` · [Use the Reonic REST API](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH8kS-6vaZnP8VldJ4tOc2R0MmxslKztRecqyB5DfXAlyElnXjhbSzIQQ8LDr8E9RhXx7amDintfj0P2UxSnTIGDkIzz34niHCAyvrednzskgwuBymyjj22gEUCxRD9da8XFf9AlyL-mCbVcxG7hlnvz15NwQ==) · [Reonic Webhooks API](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEMTHK-ayyIzOz6Lk3ZCoicNZs_XzcRlS3EQFVFPtQ2GMec96RTk5IYqUN8P5PGSqXQXKvxpwqdEvxPp0dASKYe_I0te3t6BJUI1bssMUA87ubd2eSquBeKArxtyxbZ-HGoELbqRbo=) · [Reonic Notes API (OpenAPI Tag Groups)](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQElqNqGPbx0M_JEUvDj0fWUoUUJt_5PEV2VGlaaHb6g3zhTzgTF54E9TK_py5SiNhcHtACTtQoqsWzfhixt3FfASIt6QOu3f0kQyRgAlEyISt5P7496xFDx4MFeDCg8Lr-H7Q6b-DRyHmu3Jw8=)
- Unternehmen & Standorte: [Reonic · Über uns](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFPZ00VwpvZ1oyuVjx3RMkgYeoQh8aIdYSdQDQNGS9hw4DjfvpVf4hWKQw_6VODE2cUAKWrdCRJaBJ1ktTSn72uo_mnpaGhG25RJdCik8f53FDHKqcizYtH) · [Startbase Profil](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGrLV6WtjLkrkji5qg6K3e2DmufLOid7pPBwBPEhAwtoPxElJQXembSO1AupwMWcRLqijLv32QwhavhlM8coslK7RHwlBA1_JUtbMtcPKVhvXxXS7N7uvCtmNQJjjikajoSuyuF6c1WJg==)
- Google Play App-Changelog: [Reonic – Apps bei Google Play](https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEV-0oqFtqouc_2EXBQpwVS-Cncnpik4lqtEudeLQqNc8Tp0cbomABKF1nyhlQy3yZ9PQkVyeYOghCh2LuDj59b8xx8rBk0whNtb50amS61PoqtjxxMnkHtvqqMZTxZ3-21NdE28lxn7NSqp6Ouopcxtd1b0A==)

## Quellen (Grounding)
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFPZ00VwpvZ1oyuVjx3RMkgYeoQh8aIdYSdQDQNGS9hw4DjfvpVf4hWKQw_6VODE2cUAKWrdCRJaBJ1ktTSn72uo_mnpaGhG25RJdCik8f53FDHKqcizYtH
- startbase.de: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGrLV6WtjLkrkji5qg6K3e2DmufLOid7pPBwBPEhAwtoPxElJQXembSO1AupwMWcRLqijLv32QwhavhlM8coslK7RHwlBA1_JUtbMtcPKVhvXxXS7N7uvCtmNQJjjikajoSuyuF6c1WJg==
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGBD-aPZqmktNpV5gbDwrgXNbuPoD_KVEy8_-CJqHkmCkcfindWpQNo9lo4m1vAijXgtAGbB05EfHHVxqsFM5IDEizcFrAgffs75fFiwnar
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEIWeTIHUFuOdXhaffEboujtXOtr9Bo9csBbyFi3GvJoEQ7kcCwyMeRLwIqMOUsgZ1TJNqTP3E6H5gPkpOLH8LYdRzRUzm4Tfn6WcL4Z0UH9k1twA3xcaX1A-PJvaubTEEu6Q==
- bayern-innovativ.de: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF6IVHCEQEhPaciMAycDULeqqIeTH65-x7AprUdO9HmAmnalIWv2arGWiJMfey5jjftaqIdxIQF8apvy67RCximWYzybU2C9asRsJjoL5mQqimU3JR-FFMiyd9DrrSV538TLCByI0mUtCDv-JLRMQ==
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHiKKWmPFFOivoBn8JySggSECj9eAtFEJodTX44nBVt5JR0U9NYHU9SJLCY1rsi17B8iiF9Dv7yMlrRIIgNZpAwf4kIkBzE_1lNAllFoJS1QLZICo_NenuEeZtR5TABxEve7dfWunx6eBjJzSjBsA==
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGgORoXiA36Hvp2sEs75qo9MlTMB7tHrBMrx7gAmOF02mSjUd-xTuEv0XFcaOXibJbUSNirfzYk-z5JUKh4XsYpKoaffoe-CdBQPTbRMYI-KHfOQZocGI5nJPOQW3oHj__kuXqrwMqYnrxRSmQ=
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGeBPlx0eSvKaEEl-Ueli34sQvyYn12AB4BFmwc10gbZgoOb2zgm2mkDTxE5K0LY2AgXiEUrwq1rLWROArDfFdun_IA2ZBHJcjltl5-JtdleCO4x5xJZBw9UKa5BA==
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEGE1yHlfmTeuiWz1Ys1uYVkHi_zkvVeXYaMmq7pPcZt-LEyo8bA_1TtNJnQ4wbo4xYoiBXaD-BCqajOHcsQiiqoCrUCFGYGXTvCJ0ieySt
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFUElWMuTTboMrJtgkx5OIihgC0VDedha4VMHvmRPmf0nFqGvxE29ZHCQ651_r1FgG-4-lRn7G9WTHhEbxaQ2BEhMhic8fNenOU0fijdFukStKXaNxMfI7feRVwxASsj0b6QOHyqx5HcEo=
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHCNMzpM7kP2-h0_bXFJZeNDJs7-NA9d_GwhzIjH_tgunpAwOY7nXGUArABVMH4qs6N7tcHo919TAXULS6g3ev3xiYhHETa7VPhO2A8KRXihf9wliYwdvm8rb9S2n6dCmqjRkRCft-pSYUQVx3gDYfu5GqaztGRKmBfgs8kKVAeNKJJmV9AAaEA
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGLjAaQV4oru1SvkC1tjOCgfuancZnkvdTjiPBWZoHVN7iLYzxFt2zK0Rkenve12PghHfHUSuMB1espLCr9VDzaAXJsoi7UfFmTo5NvVXYePIa0zq__JHQ6OcEe_QWqJkA=
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHIltFiJOak24AoRYwduhcYG1Z73odlh2E8zqPS8BAiHCk3I6-rOUKbV8IllmSuxNSdC1vzgBYbGhfRaelbCrP4pDlUFtA73Q9_Gi0Pe_AS1EBOGaJzD2CRINfLonYTCEY=
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHma8oT3gLk6hNOwN04T2XveiKcbPCznsRkY-NGHgdmypJXlhpEjBuHBGbhuJLsYKp6NaxTQ--x_0BhBjtqifxyf7wq0uM4UU1Hq7dAdJOKczyDMksFC-BkjCExVUEUhLgX5eWNdIej1Sbj5o7dRT5pxw==
- google.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEV-0oqFtqouc_2EXBQpwVS-Cncnpik4lqtEudeLQqNc8Tp0cbomABKF1nyhlQy3yZ9PQkVyeYOghCh2LuDj59b8xx8rBk0whNtb50amS61PoqtjxxMnkHtvqqMZTxZ3-21NdE28lxn7NSqp6Ouopcxtd1b0A==
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGtJcdCWUjiMpxUXD-gplsh8YDG-w6q6eGYX4COspqrRf03jRcCjFAy42N786UjFDCyzKN0Ay82P47lJG0ABg0PEcLLZrxdfHHmHZuAJFwNFrhbBhC6aaPQRLGfavR_Ke8J2S6vxgSzdPyOkGiyxTD81qIglY3Eh9LyXYnzGA==
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGfw9BtIEBO1mMS5mwBqXfdaSTEJCiHERSPJUyFlK_xJFLmg1_4e7YKRcxS4nBu-0zxubNlPFmkO2p7jF9MvEYPtLDn9jmN_7N82HXfqrJMCLl_VdTrVcOut1_raeq3cA==
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG6wjLganUKdTnbh7t54zJoLrjg508cm5zL9TJ2ggYCmWM75tMPAKrH5brJOFaFBwglzQfrx9H_GFm4OVuOVFRp_s0PexTK5p5g55mnILjbsqsiGt9S2laWX0oxvDfvzhPEEVsaUFvEBu7CXJKROK0juhQ=
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHpX8MuOVtlBmah3_NhjiUZK0SDVDmT4TRrmnfFkwlYOoDqUmt4kNjrXLd_4pYFjy_f3ghHelsZ94jIOhWeikklAMN_nbY2fpraFf5J45TSKO8bcwgCxUs-u-zI
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQG5KJmhe-KHH4xUmEnG8BfBsQvfzoLtlq4Apphs4MOa4G4iOcj5jXqMBN0QRjBeYkcTFVe3_Fc_8GzzLdz4QFf1BaqK8KRbiDgsTjUpC4JWgLGy70rNDd6OUJ_g
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFZMlYVq0gsOsm5k_8LUV6eEBhVmV4p-TXV1vqILMhQg5Bo1vtf61NErWyybzPldH4HyWY4n-5bbL_XDTJdNMWZSV2MsgK22MJb9aEePXZNG9l3IofEgizV
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEDqo0hk526XLo1hbQ-bR9MLPsdwJCHT-zSNubW3yymq1UaeRnZueY4Rxyzp0G9PFtBnO8upBC-DChMBZ8rAv5gBhQoTuaeu2agRQdrwicxb8GJ1zqkt9h_AP3Vx6ObDCPr
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFnT671f1d4YXqIA-G-2TFgUgSftXinThOPxQVt4qcrPSy1TCRv4bld0uam7XboyBNcC6c43dwef60Gewl054FYKC7yCViiiQwJxXwXx_VSdiBxd-QIQdITw2idFh4=
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGxjVg5nUAkyHqkvYwRiPtCGDXeHowiFDqasEB6gSUvL4GAAK718f9PbjRFal2VxTYyC-c95qpRaZLxSZorn89jj4FpzehUYT0AJ478VMtD9LQ5Pda9iKM78GyoxHA=
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFIbEo2ZeV7W6vTwinM-mdC7YXiVKfL7Ox04lD1pVnO7Gjw1MSv0je7ivNARAtWyOwse2ZGd8cCUgpOT5skjwW8hlLRhOBxdxY43HSaGXeIRlkjSQKZqQ06U0g=
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQElL2qJ1mtOF8ulFESDNogCi3AQySGVS6cwVZ6o27tpKlAC8v1EilhJYFrhkMqvjlQ-xB2ayx2Z-PIOwSi12D6IRmRtqjjeiWGNDPyP-W1VuTKguqH18g==
- apievangelist.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQElqNqGPbx0M_JEUvDj0fWUoUUJt_5PEV2VGlaaHb6g3zhTzgTF54E9TK_py5SiNhcHtACTtQoqsWzfhixt3FfASIt6QOu3f0kQyRgAlEyISt5P7496xFDx4MFeDCg8Lr-H7Q6b-DRyHmu3Jw8=
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQGT7uQkJUu0n40CZYARCl1t-hJJrjQqbACmhBhbBvd2OiY6--N1f8B_HBg7jBXtkA2AlHegg1H1EISlRLjlx-m9lC_w4jiZcqDmpz5YN8c7ER-oKeoekwSmHCH4qFNJ19_zAjtIOd8916VsRg2nsbrnidOVOA==
- apis.io: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQEMTHK-ayyIzOz6Lk3ZCoicNZs_XzcRlS3EQFVFPtQ2GMec96RTk5IYqUN8P5PGSqXQXKvxpwqdEvxPp0dASKYe_I0te3t6BJUI1bssMUA87ubd2eSquBeKArxtyxbZ-HGoELbqRbo=
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQF6FxoEXakU4m5ObepZY-nNnXLwijR-tlwo8OdwrMf6-FtBtHXszv-SH7VMyxS4fZkm1-R57K80mK1fmVdUbR4ewHFA7x3rR8-qRJA16CipGMWWCZY66jp_TBSwiA6mAyVhTObOOr0KVaY=
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFF3rKXAMYCY02d_YYVYW3XmkbZtVeBQfDeszaZja9XIM5w4guCsG69TgLfWDIqDgVEl9jQ09qEPQ4etyyJZVVm1Uk48s3m0PlvhwWiohwh
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQFJ4Xkb5vW7rTJSk3VLBaH-HGSRzaMmmY6gyPg0cWSGh_JmoullnUgDPELu3LwfRPQ5fT5mJ9qrlLiatgQaCu15eT6Mxq-rbgaEUgIaEg68
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQHssdnFpEtHJOJFGTMCSCA_D1Q5MclCk5Rm37o-Ar6sE1ZG2UcmOFNRb9GR2OteiRopoljNH9vJY1yDLmhqXHiqjzyGl0g3hUAA59xuwRIeOnaOXo9hybtJN9edXb9p7GijP3DE2rULoW6uo34YMxzOet_9dKClGLY7t8wlGA==
- reonic.com: https://vertexaisearch.cloud.google.com/grounding-api-redirect/AUZIYQH8kS-6vaZnP8VldJ4tOc2R0MmxslKztRecqyB5DfXAlyElnXjhbSzIQQ8LDr8E9RhXx7amDintfj0P2UxSnTIGDkIzz34niHCAyvrednzskgwuBymyjj22gEUCxRD9da8XFf9AlyL-mCbVcxG7hlnvz15NwQ==