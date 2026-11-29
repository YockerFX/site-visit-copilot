# Site Visit Copilot — Research, Data Flywheel & AI Vision Duo Handoff

> **Prepared for:** Team Brainstorming & Planning (`YockerFX/site-visit-copilot`, Reonic Track, Big Berlin Hack 2026)  
> **Scope:** Consolidated output of 20 coordinated domain-research workstreams (15 projects/frameworks/partner tracks + 5 datasets/bottlenecks tracks) plus Matteo's working mobile-ready **AI Vision Duo (`live-copilot/`)** video infrastructure.  
> **Repo Alignment:** Cross-referenced directly against `CLAUDE.md`, `docs/DEMO.md` ("Lindenweg 7" / Uwe), `docs/API.md`, `docs/DECISIONS.md`, `app/config.py`, and GitHub Issues `#1`–`#17`.  
> **Model Note:** Per `app/config.py` and `docs/DECISIONS.md`, live API model IDs verified on Nov 28, 2026 are `gemini-4-neon` (`MODEL_VISION`) and `gemini-3.8-flash` (`MODEL_FAST`), with `gemini-3.1-flash-live-preview` used in `live-copilot/` for real-time WebRTC video/audio. Any `gemini-2.5-flash` references from external papers/repos below map directly onto our verified `MODEL_FAST` / `MODEL_VISION` constants.

---

## Table of Contents

1. [Executive Thesis: Why We Win Beyond What Reonic Already Ships](#1-executive-thesis-why-we-win-beyond-what-reonic-already-ships)
2. [Pillar 1: Pre-Visit <5 ms Proactive Risk Intelligence (ClickHouse + Zensus 2022 + TABULA + MaStR)](#2-pillar-1-pre-visit-5-ms-proactive-risk-intelligence)
3. [Pillar 2: In-Photo Visual QA/QC & Anti-"Text Trap" Cross-Modal Truth](#3-pillar-2-in-photo-visual-qaqc--anti-text-trap-cross-modal-truth)
4. [Pillar 3: Universal Browser Inter-Zone Spatial Twin (@xyflow/react + Known-Object DIN Ruler)](#4-pillar-3-universal-browser-inter-zone-spatial-twin)
5. [Pillar 4: Closed-Loop GDPR-Safe Homeowner Recovery & Aikido Zen Security](#5-pillar-4-closed-loop-gdpr-safe-homeowner-recovery--aikido-zen-security)
6. [Leveraging Open Datasets & ClickHouse: Reonic's Self-Improving Data Flywheel](#6-leveraging-open-datasets--clickhouse-reonics-self-improving-data-flywheel)
7. [AI Vision Duo (`live-copilot/`): Mobile-Tailored Live Video Infrastructure](#7-ai-vision-duo-live-copilot-mobile-tailored-live-video-infrastructure)
8. [Verified Hackathon Winners, OSS Frameworks & License Audit](#8-verified-hackathon-winners-oss-frameworks--license-audit)
9. [Side-Challenge Partner Execution Matrix (6 Partners)](#9-side-challenge-partner-execution-matrix)
10. [Mapping Directly Onto Our Existing Repo, Demo ("Lindenweg 7") & GitHub Issues (#1-#17)](#10-mapping-directly-onto-our-existing-repo-demo--github-issues)
11. [Open Decisions for Team Brainstorming](#11-open-decisions-for-team-brainstorming)

---

## 1. Executive Thesis: Why We Win Beyond What Reonic Already Ships

### 1.1 Public Reonic Baseline (Do Not Rebuild What Already Exists)
Audit of Reonic's public product (`reonic.com`, founded 2021 in Augsburg/Berlin; EUR 13M Series A in Sept 2024 led by Northzone with Point Nine and Puzzle Ventures; 3x ARR growth in the 6 months prior to Series A; serving thousands of European renewable SMEs out of 200,000+ target installers) confirms that **Reonic already ships**:
- **WhatsApp AI Assistant:** Per-user WhatsApp bot supporting voice memos (transcribed, summarized, attached to project), lead/contact updates, quick catalog system drafts, in-chat checklist completion, and basic "What is still undocumented?" probing.
- **Offline Baustellen-App:** Offline checklists, photo uploads, customer signatures, reconnect sync.
- **iOS Pro LiDAR & AR:** Single-room LiDAR floor plans and AR 3D heat-pump placement (locked to iPhone/iPad Pro hardware).
- **AI Productivity Suite:** PDF/CSV-to-checklist template builder, *Meeting-KI* (meeting summaries/tasks), *Komponenten-KI* (manual/warranty/error-code Q&A), 3D roof planning, and DIN EN 12831 / VDI 4645 heat-load sizing.

### 1.2 The Uncontested White Space (Where Judges See Real Value)
Pitching "an AI voice checklist" risks immediate pushback from Reonic judges ("our WhatsApp assistant and Baustellen-App already do that"). Also per our team's Reonic mentor check, we can ignore Reonic's existing field app UX and focus purely on solving the core site-visit challenge while framing our architecture as an easy bolt-on integration. Every core idea in this handoff targets **four concrete gaps Reonic does not solve today**:

| What Reonic Already Does | Remaining Real-World Failure | Our Net-New Edge |
|---|---|---|
| WhatsApp checks *whether* a photo/item was submitted | Blurry nameplates, closed *Zählerschrank* doors, unflagged VDE-AR-N 4100 / TRGS 519 blockers, and spoken-vs-photo contradictions slip into quotes | **Pillar 2 + AI Vision Duo:** Real-time frame sharpness gating (`VideoGate`) + In-Photo Visual QA/QC + 2-Pass Blind Visual-First Anti-"Text Trap" Cross-Check + Symbiote 3-Way Grounding |
| Starts every site visit cold with a generic checklist | 64.7% of German dwellings are pre-1980; 50-67% of *Altbau* homes (>70-80% pre-1990) hit surprise EUR 1,500-4,500+ meter-cabinet swaps or EUR 16.5k-49.5k+ asbestos roofs; techs waste up to 1h figuring out building layout & utility placement | **Pillar 1 (Silent-by-Default):** `<5 ms` ClickHouse Pre-Visit Intelligence fusing Zensus 2022 + TABULA + MaStR to **quietly tailor the checklist** and fire 1-2 crisp warnings **only when triggered** (zero homeowner interrogation, zero long van reports) |
| Single-room LiDAR / AR locked to iPhone/iPad Pro; roof 3D isolated from basement | Field crews on standard iPhones or EUR 150 Androids lack LiDAR; nobody links `Roof -> Shaft -> Utility Room -> Zählerschrank -> Wallbox / Outdoor HP Pad` across multi-year visits | **Pillar 3:** Universal Browser Inter-Zone Spatial Twin (`@xyflow/react` + zero-GPU Known-Object DIN `18 mm` / Door `2.0 m` / PV `1.72 m` Ruler + Persistent Property Memory) |
| Manual phone tag or EUR 250-495 2nd truck roll when a photo is missing; raw customer photos carry GDPR risk | 15-25% revisit rate; faces, plates, house numbers, and utility-bill IBANs trigger GDPR Art. 5/25/32 & EDPB 3/2019 exposure; technicians hate installs/accounts | **Pillar 4 + WhatsApp Link UX:** Zero-install mobile web link (sent via WhatsApp / SMS) for both Uwe and homeowner follow-ups, live SSE updates, selective PII blurring, and `aikido_zen` RASP |

### 1.3 Defensible Business ROI (Separating Empirical Baselines From Modeled Gains)
To make the business case bulletproof for Reonic and VC judges, we explicitly separate **verified German industry baselines** from **modeled copilot impact**:
- **Empirical German Market & Bottleneck Baselines:**
  - **Building Stock (Destatis Zensus 2022, Stichtag 15.05.2022):** ~20.0M residential buildings (`19,957,268`) / ~43.1M dwellings (`43,106,589`); **64.7%** of dwellings (~27.9M) built **pre-1980**; **78.6%** of buildings heated by fossil gas (**53.9%**) or oil (**24.7%**); only **4.2%** on heat pumps in 2022.
  - **Installation Volume vs. Skilled Labor Wall:** **17.5-17.7 GWp/yr** PV installed (BSW-Solar 2024-2025; 118.2 GWp cumulative) and **~299,000** heat pumps sold in 2025 (+55% YoY, BWP) colliding with up to **~100,000 open electrical positions** (ZVEH) and tens of thousands of open SHK roles (ZVSHK). Installers cannot hire their way out; doubling existing surveyor throughput is the primary scaling lever.
  - **Site-Visit Time, Revisit & Soft-Cost Toll:** Combined PV + heat-pump on-site visits take **1.5-3.0 hours** (plus **60-90 min** manual back-office photo sorting/entry). Residential retrofit revisit rates run **15%-25%** (solar photo/data-gap change orders: **10%-20%**, avg revisit truck roll **~$475-$495**, avg rework **~$583**, **~10 days** delay, costing a 100-120 install/yr firm **$100k-$130k/yr** per SolarSurvey.ai / SiteCapture / Aurora benchmarks). German soft costs (*weiche Kosten*) consume **35%-50%** of residential system costs. Post-survey cancellation rates run **15%-30%**, driven heavily by late-discovered *Zählerschrank* or asbestos cost shocks.
- **Modeled Copilot Throughput (`~4.0 hr -> ~1.75-2.0 hr` per completed survey = `20 -> 40 visits/week` per team):**
  - Pre-visit prep: `20-30 min -> <1 min` (ClickHouse `<5 ms` priors + remote roof baseline).
  - On-site capture: `150 min avg -> 45-60 min` (live guided capture + `VideoGate` sharp-frame snap + voice notes).
  - Back-office photo routing & checklist entry: `60-90 min -> 5-10 min` (evidence-grounded auto-fill + 1-click conflict resolution).
  - Revisit penalty: `15%-25% -> <3%` (caught live on site OR resolved remotely via homeowner magic link).

---

## 2. Pillar 1: Pre-Visit `<5 ms` Proactive Risk Intelligence (Silent-by-Default & Schema-Tailoring)

### 2.1 UX Design Principle: Zero-Report, Exception-Only, Zero Homeowner Burden
A 60-year-old German technician (Uwe) will **never** read a multi-page pre-visit PDF in the van, and asking the homeowner to fill out technical building questionnaires upfront is unrealistic (confirmed with Reonic mentors). Therefore, the Pre-Visit Intelligence Layer follows **four strict rules**:
1. **Silent in Normal Cases (~90% rule):** If open data shows a modern build (`>2009`) with no regional/era red flags, **show zero warnings** — Uwe just taps the customer from his agenda/WhatsApp link and goes straight to the camera/capture grid.
2. **Zero Homeowner Interrogation:** Never burden the homeowner for build year, heating typology, or grid operator before the visit. Pull those automatically from Reonic CRM address + German open datasets (`Zensus 2022`, `TABULA`, `MaStR`, `LoD2`) in `<5 ms` via ClickHouse.
3. **1-2 Crisp Actionable Exceptions Only When Triggered:** When open priors cross a statutory/cost threshold, surface **only 1-2 ultra-short pre-visit cards** right on Uwe's start screen (and inject them into the AI's system prompt):
   - *Asbestos / Era Cutoff:* System already knows `Baujahr 1968 <= 1993` -> instead of asking Uwe *"What year was the house built?"*, it dynamically adds/elevates the conditional check: **"1968 build: if corrugated roof, verify re-roof date or `AF` stamp (TRGS 519 PV ban)"**.
   - *Electrical Era Shock:* Regional/era cluster flags `68% outdated Zählerschrank` -> **"Check meter cabinet first (expect screw fuses / missing APZ)"**.
   - *Building Typology & Mechanical Placement Orientation:* German housing patterns (`TABULA` `SFH`/`MFH`/`RH` + era) predict where energy hardware sits (e.g., basement vs. first-floor utility closet vs. shared multi-apartment *Zählerraum* / *Hausanschlussraum*). Telling Uwe upfront *"1968 MFH/row archetype: meter bank likely in shared basement corridor, boiler in rear cellar"* saves him from spending 30-60 minutes orienting himself inside an unfamiliar layout.
4. **Dynamic Checklist Tailoring (Schema-Driven, Not Static):** The Pre-Visit Engine does not replace `schema.json`—it **pre-populates known preconditions** (e.g., `building_year`, `vnb_name`, `roof_orientation`) and **activates conditional checklist checks** (like the pre-1993 asbestos verification check or 3m neighbor setback check) before the visit even starts, so rare regional traps aren't omitted from a generic checklist.

### 2.2 Exact Open Datasets Powering Pillar 1 (Verified URLs & Schemas)

| Dataset | Authority | Exact URL / Endpoint | Format & License | Granularity & Key Columns |
|---|---|---|---|---|
| **Destatis Zensus 2022 (Buildings & Dwellings)** | Statistisches Bundesamt | UI/CSV: `https://ergebnisse.zensus2022.de/` · REST API: `https://ergebnisse.zensus2022.de/api/rest/2020/` (`/data/table`, `/catalogue/tables`) · INSPIRE Gitterdaten via `zensus2022.de` | CSV, ZIP, JSON REST API (`dl-de/by-2-0`) | 100m, 1km, 10km INSPIRE grids + Gemeinde/PLZ: construction decade (`<1919`..`2020+`), heating energy carrier (gas/oil/HP/district), building type |
| **TABULA / EPISCOPE Building Typology** | Institut Wohnen und Umwelt (IWU) | Portal: `https://www.building-typology.eu/country.html` · Workbook: `https://episcope.eu/fileadmin/tabula/public/calc/tabula-calculator.xlsx` · Brochure: `DE_TABULA_TypologyBrochure_IWU.pdf` | `.xlsx` -> CSV via Python | DE archetypes (`SFH`, `MFH`, `TH`, `AB`) x 11 eras (`<1918`..`2016+`): wall/roof/window U-values, A/V ratio, baseline heating demand (`kWh/m2a`), typical legacy heating |
| **Marktstammdatenregister (MaStR)** | Bundesnetzagentur (BNetzA) | Bulk: `https://www.marktstammdatenregister.de/MaStR/Datendownload` · Python ETL: `https://github.com/OpenEnergyPlatform/open-MaStR` (cleaned Zenodo exports) | Compressed XML/CSV, SOAP (`dl-de/by-2-0`) | Millions of registered PV, battery, and heat-pump units; `<30 kW` residential units aggregate cleanly by `PLZ` (`pv_installations_count`, `pv_total_kwp`, `hp_installations_count`, `vnb_name`) |
| **EU Building Stock Observatory (BSO)** | European Commission (DG ENER) | `https://buildings-data.ec.europa.eu/` | Country tables | EU27 EPC distributions, renovation rates, heating shares for cross-border expansion (FR/IT/UK) |
| **State 3D LoD2 / ALKIS & Solar APIs** | LDBV Bayern, Geobasis NRW, HVBG Hessen, Google, EU JRC | `https://geodaten.bayern.de` (LoD2-BY, `CC BY 4.0`) · Google Solar API `solar.googleapis.com/v1/buildingInsights:findClosest` · EU JRC PVGIS `https://re.jrc.ec.europa.eu/api/v5_2/PVcalc` (free, zero key) | CityGML/GeoJSON, JSON | Pre-visit roof facet geometry (pitch, azimuth, usable m2) + EU-wide solar yield fallback when Google Solar returns 404 in rural areas |

### 2.3 How It Upgrades "Lindenweg 7" (`docs/DEMO.md`)
Lindenweg 7 is a **1968 single-family home** planning PV + battery + heat pump. Before Uwe starts capturing photos, `<5 ms` ClickHouse priors (`ref_era_risk_priors` joined with `dict_zensus_plz` `COMPLEX_KEY_HASHED()` dictionary + `ref_mastr_plz_density`) surface:
- **1958-1968 / pre-1978 era bracket:** `p_meter_cabinet_full_replace = 0.75-0.85` (high probability of *klassische Nullung* TN-C, open *Zählertafel*, or DIAZED screw fuses; expected CapEx delta **EUR 1,500-4,500+**, up to EUR 8,000 w/ rewiring).
- **1950-1993 asbestos window (TRGS 519 cutoff `1993-10-31`):** High alert for corrugated fiber-cement (*Wellasbest* / garage roof) and pre-1993 asbestos backing boards.
- **Local VNB & Grid Density (`ref_mastr_plz_density`):** Active neighborhood PV count and VNB enforcement profile (`VDE-AR-N 4100` + `§ 14a EnWG` + Feb 2025 *Solarspitzengesetz* 60% feed-in cap without iMSys + *Steuerbox*).

---

## 3. Pillar 2: In-Photo Visual QA/QC & Anti-"Text Trap" Cross-Modal Truth

### 3.1 Why Single-Pass VLM Prompts Fail ("Text Traps")
Multimodal fact-checking literature (**DEFAME**, ICML 2025 [`multimodal-ai-lab/DEFAME`]; **SNIFFER**, CVPR 2024 [`MischaQI/Sniffer`]; **TRENT** [`stevejpapad/evidence-triangulation`]; **AgentFact** [`xudanni0927/AgentFact`]; **VILLAIN** [`ssu-humane/VILLAIN`]; **VERITE** [`S-Abdelnabi/OoC-multi-modal-fc`]; **HallusionBench** [`rayguan/HallusionBench`]) proves that feeding spoken text and images into a single multimodal prompt triggers **text dominance**: the model rationalizes away visual counter-evidence to agree with a confident spoken statement (e.g., agreeing with "small instantaneous water heater" even when the photo shows a 300L *Warmwasserspeicher*).

### 3.2 Recommended Multi-Stage Pipeline (Directly Aligned With `P-01`..`P-04`)
1. **Stage 0/1 — Deterministic Quality Gate (Client + Server):**
   - *Live/Edge (`<10 ms`):* Pure-NumPy / HTML5 Canvas 2D Laplacian variance + luminance histogram + highlight clipping (`>18%` pixels `>245` catches flashlight glare on glass meters!) + 4x4 block-variance occlusion detection (finger on lens / pocket shot). Calibrated on **Kwentar Blur** (`CC0`), **ExDark** (`BSD-3-Clause`), and **Copel-AMR** (2,500 illegible field meters).
   - *ROI Sharpness Check:* Even if a basement wall is sharp, check Laplacian variance and glare *specifically inside* the meter or *Typenschild* crop so unreadable serial plates trigger `RETAKE_REQUIRED` instead of hallucinated OCR.
2. **Stage 2 — Blind Visual-First Extraction (`P-01` `triage.py`, Zero Transcript Access):**
   - Analyze each photo **with zero transcript context** using `MODEL_VISION` (`gemini-4-neon` or `gemini-3.8-flash`), extracting `room_bucket`, `image_quality` (`SHARP | BLURRY | DARK | GLARE_OVEREXPOSED | OCCLUDED`), `equipment_type`, `component_presence` (`SLS`, `ÜSS/SPD`, `APZ/RfZ`, `DIAZED`), `ocr_text`, `visual_defects`, and Gemini-native normalized bounding boxes `bbox_norm_1000: [ymin, xmin, ymax, xmax]`.
   - **Closed-Door Guardrail:** If `cabinet_door_state == "CLOSED"`, emit `has_sls = "UNKNOWN"` (triggers `VDE4100-OPENDOOR-02`), never a false `false`.
   - **WaRM Spectral Asbestos Guardrail:** Per the **WaRM Spectral Library** (`https://zenodo.org/records/7414740`, CC BY), RGB appearance/moss cannot distinguish asbestos from asbestos-free fiber-cement. Vision only extracts `roof_material_visual` and `fiber_cement_stamp` (`AF | NT | C | NONE | UNREADABLE`); the deterministic rule engine enforces the `building_year <= 1993` `HARD_BLOCKER`.
3. **Stage 3 — Transcript Facts, Jargon Normalization & Temporal State Patches (`P-02` `facts.py`):**
   - Run a deterministic Post-ASR compound/homophone normalizer (`zähler schrank -> Zählerschrank`, `vieh schalter -> FI-Schutzschalter`, `s l s -> SLS-Schalter`, `kW peak -> kWp`) plus a **Colloquial-to-Canonical Slang Map** (*"alte Schraubsicherungen / Bakelit-Tafel"* -> `SCREW_FUSE_BOARD`, *"Welleternit / graue Wellplatten"* -> `CORRUGATED_FIBER_CEMENT`, *"Kraftstrom"* -> `400V three-phase`, *"Frankfurter Pfanne"* -> `CONCRETE_TILE`).
   - Emit ordered temporal patches (`ADD | UPDATE | RETRACT`) so technician self-corrections (*"cabinet is 2018... wait no, that's the sub-panel, main cabinet is 1968"*) update cleanly without creating false self-contradictions.
4. **Stage 4 — Dynamic `schema.json` 6-Pass Compiler & Exact Grounding (`P-03` `fill.py`):**
   - Compile any unseen Reonic `Block -> Segment -> Item` `schema.json` per-block (flattening depth `<= 3` to avoid Gemini constrained-decoding `400 INVALID_ARGUMENT` state-space limits; ordering `evidence_quote` / `reasoning` *before* `value` via `propertyOrdering`; offloading `enum > 25` to post-hoc `RapidFuzz`; preserving our repo's code-enforced rule in `docs/DECISIONS.md` that any answer without a valid existing `fact_id` becomes `missing`).
   - Add `google/langextract`-style (`CharInterval(start_pos, end_pos)`) exact quote alignment against the transcript (zero fabricated offsets).
5. **Stage 5 — 4-Way NLI Cross-Check, Calibration, Deterministic German Rules & EVPI Planner (`P-04` `crosscheck.py` + `rules.py`):**
   - **4-Way NLI Adjudicator** (`ENTAILMENT | CONTRADICTION | UNVERIFIABLE_QUALITY | MISSING`, grounded in `e-ViL / SNLI-VE` [`maximek3/e-ViL`]) across 6 German SHK/PV contradiction classes (`EQUIPMENT_MISMATCH`, `SPEC_MISMATCH`, `REGULATORY_CONTRADICTION`, `CONDITION_CONTRADICTION`, `ANCHOR_MISMATCH`, `UNVERIFIABLE_QUALITY`).
   - **Uncertainty Calibration & Selective Abstention:** Inspired by **vlm-uncertainty** (`sinatayebati/vlm-uncertainty`, 70-85% ECE drop, +22% AUROC) and **VisionSemanticEntropy** (`TruhnLab/VisionSemanticEntropy`), run 3-sample consistency on `CRITICAL`/`HIGH` conflicts and separate `visual_confidence`, `transcript_confidence`, and `adjudication_confidence` so blurry frames abstain cleanly to `RETAKE_PHOTO`.
   - **EVPI Active-Questioning Ranker:** Inspired by **SAGE-Agent / ClarifyBench** (`MananSuri27/ClarifyBench`) and **MEDIQ** (`stellali7/MediQ`), rank missing slots by `BlockerWeight + CostImpact + RegulatoryRisk - UserEffort` so Uwe and homeowners are only prompted for high-impact blockers (e.g., EUR 2.5k-4.5k meter cabinet check) rather than low-value fields.
   - **Symbiote 3-Way Visual Grounding** (*HackIllinois 2026* winner): For `HIGH` compliance flags, pass `(1) Compliant VDE-AR-N 4100 / AF-stamp reference + (2) Statutory norm diagram + (3) Field photo` and display them side-by-side in an expandable backoffice modal so planners trust every flag immediately.

### 3.3 Exact German Statutory Rulebook (Deterministic `app/rules.py`, Never Pure Vector-RAG)

| Rule Code | Statutory Norm | Exact Trigger & Visual/Metadata Criteria | Severity & Real-World Impact |
|---|---|---|---|
| `VDE4100-01`..`09` | **VDE-AR-N 4100 / Local VNB TAB** | Adding PV/HP/Wallbox voids *Bestandsschutz* (*wesentliche Änderung*). Fails on: open wood/Bakelite *Zählertafel*, legacy `950 mm` height (compliant = `1,100-1,500 mm` w/ `300 mm` NAR & `300 mm` AAR), DIAZED/NEOZED screw fuses (needs `SLS` `35 A` / `50 A` on 5-pole busbar), missing `ÜSS/SPD` Type 1+2, missing `RfZ`/`APZ` (RJ45 + power for Smart Meter Gateway), analog spinning-disc Ferraris meter, **TN-C (*klassische Nullung*)** 4-wire PEN without TN-S split & RCD/FI, `10 mm2` on `>44 A` continuous load (needs `16 mm2`), or invalid clearance/room (needs `0.80-1.80 m` height, `>=1.20 m` depth x `>=2.00 m` height x `>=1.00 m` width; banned in wet rooms/bathrooms/above stairs/escape routes). | **HARD_BLOCKER / UPGRADE_REQUIRED:** Partial retrofit **EUR 500-1,500**; full SFH swap **EUR 1,500-3,500** (up to **EUR 4,000-8,000+** w/ TN-C->TN-S or asbestos board); **2-6+ months** VNB approval/meter-swap commissioning delay if caught late. (BEG subsidizes HP *Umfeldmaßnahme* 30-70%; PV gets 0% MwSt.) |
| `VDE4100-OPENDOOR-02` | **VDE-AR-N 4100 Visual Gate** | Meter cabinet door closed or NAR/breakers obscured in photo. | **CONDITIONAL_CHECK -> RETAKE_PHOTO:** Blocks false compliance verdict. |
| `TRGS519-ASBESTOS-01` | **TRGS 519 / § 11 & Anhang II GefStoffV / REACH / § 326 StGB** | Corrugated fiber-cement (*Wellasbest* / *Eternit*) or *Kunstschiefer* AND (`building_year <= 1993` [ban effective `1993-10-31`] OR unknown) AND no visible `AF`/`NT`/`C` stamp or certified lab clearance. **Zero-exception *Überbauungsverbot*:** even non-penetrating clamps or elevated over-roofing are strictly illegal (fines EUR 50k+, criminal liability `§ 326 StGB`). | **HARD_BLOCKER:** ~700M m2 remains in Germany. Certified abatement (**EUR 30-80/m2** + **EUR 100-300/t** landfill) + re-roof (**EUR 80-250/m2**) = **EUR 16.5k-49.5k+** on 150 m2 roof. Early catch converts lost deal into bundled *"Asbest runter - PV rauf"* renovation + BEG insulation upsell. |
| `ENWG14A-STEUERBAR-01` | **§ 14a EnWG** (eff. `01.01.2024`, BK6-22-300) + **Solarspitzengesetz** (Feb 2025, `§ 9 EEG`) + **GEG § 71** | Any controllable consumer `>4.2 kW` electrical draw (heat pumps *including integrated Heizstab*, wallboxes, grid-charging batteries; summed per category) requires VNB registration + iMSys + *Steuerbox* in APZ/RfZ (Modules 1-3 grid-fee discounts; min 4.2 kW guaranteed). Under Feb 2025 *Solarspitzengesetz*, new PV `<100 kWp` without tested iMSys + *Steuerbox* is capped at **60% grid feed-in**. | **UPGRADE_REQUIRED:** Ties electrical cabinet APZ/RfZ readiness directly into PV yield and heat-pump commissioning eligibility. |

---

## 4. Pillar 3: Universal Browser Inter-Zone Spatial Twin

### 4.1 Why This Creates a Clear "Wow Factor" Over Reonic's iOS LiDAR
- **No Hardware Lock-In:** Reonic's LiDAR/AR feature requires iPhone/iPad Pro. A browser-native spatial twin + reference-scaled photo ruler works on **any EUR 150 Android or standard iPhone** and renders directly inside the backoffice (`backoffice/`).
- **Avoids Heavy 3D Traps:** Our research (`agent_03_spatial_wow.md`) explicitly rejected live `Nerfstudio` 3DGS training (2-15 min GPU training, 300-700 MB `.ply`, basement motion-blur floaters), `MASt3R-SLAM`, `SpatialLM`, `IFC.js` (residential homes have no `.ifc` BIM files), and primary WebXR `hit-test` (broken/limited on iOS Safari).

### 4.2 The "Goldilocks" 3-Layer Spatial Stack (Zero Stage Fragility)
1. **Layer 1 — Pre-Visit Exterior Roof Twin + Remote-vs-On-Site True-Up Diff (Scanifly Pattern):**
   - `MapLibre GL JS` + **Google Solar API** (`buildingInsights` / `googlemaps-samples/js-solar-potential`) with free **EU JRC PVGIS `PVcalc`** fallback pre-loads roof facets (pitch, azimuth, usable m2) from the address.
   - On-site roof photos overlay `TUMFTM/RID`'s 8-class German aerial obstruction taxonomy (`PV Module`, `Dormer`, `Window` [skylight], `Ladder`, `Chimney`, `Tree`, `Shadow`, `Unknown`) and surface a **True-Up Diff** (catching shading trees, chimneys, or a RED `TRGS 519` asbestos *Überbauungsverbot* overlay missed by satellite imagery).
2. **Layer 2 — Interactive Inter-Zone MEP Topology Graph (`@xyflow/react`):**
   - Models `Roof -> Attic / Penetration -> Cable Shaft -> Utility Room -> Zählerschrank -> Driveway / Wallbox / Outdoor HP Pad` with Red/Amber/Green readiness badges and cable/pipe-run edges.
   - Includes automated **Outdoor Heat Pump Pad 3 m neighbor boundary / TA Lärm acoustic clearance** check (aligns directly with our repo's `listed-neighbour` test visit in `docs/DEMO.md`!).
   - **Shared Backoffice Contract:** `{ zone_id, asset_id, visit_id, evidence_ids[], mask_polygon, depth_meters }` — clicking any graph node filters the checklist and photos; clicking any evidence pill highlights the node.
3. **Layer 3 — Zero-GPU Known-Object DIN Ruler (`react-konva`) + Multi-Year House Timeline:**
   - **Known-Object Calibration (`±5%` accuracy, zero GPU cold starts):** Tap 2 points on a flat-ish photo anchored to standardized German hardware already in frame: **1 DIN circuit-breaker module = `18 mm`**, electricity meter faceplate = **`~175 mm`**, standard German door = **`2.00 m x 0.86 m`**, PV module = **`1.72 m x 1.13 m`** (optionally enhanced with Gemini `box_3d` or `apple/ml-depth-pro` / `microsoft/MoGe`). Estimates legacy `950 mm` vs. compliant `1,100+ mm` cabinet height and free wall space instantaneously.
   - **Persistent Multi-Visit Property Memory:** Toggle `Visit 1 (Solar PV)` -> `Visit 2 (Heat Pump + Wallbox)` using `pvlib/pvcollada` / `BuildingSync` / `RealEstateCore` entity hierarchy (`Property -> Zone -> Asset -> VisitSnapshot -> Evidence`) and `evcc-io/evcc` (MIT) EU inverter/wallbox/battery device specs — so the second technician never re-surveys the same basement.

### 4.3 Backoffice Evidence Workbench Upgrades (`#8 P-07`)
Keep our repo's clean Shopify-order-style layout (`React + Vite + TypeScript + Tailwind + shadcn/ui`) and borrow high-leverage OSS primitives:
- **Single custom recursive `Block -> Segment -> Item` renderer** inspired by `extend-hq/ui` (`ReviewField` with inline bounding-box citations) — avoid stacking heavy form frameworks (`RJSF` + `json-render`).
- **Click-to-Evidence Photo Zoom:** `BetterTyped/react-zoom-pan-pinch` with resolution-independent CSS `%` overlay converting Gemini `bbox_norm_1000: [ymin, xmin, ymax, xmax]`.
- **Linked Audio/Transcript Evidence:** `wavesurfer.js` seeking to `timestamp_ms` with exact `char_start/char_end` span highlight + **Encircle-style bilingual crew-to-German translation** (`original_language` + `translated_quote_de`).
- **Commercial ROI Bridge:** 1-click **`+ Add Quote Delta (EUR 2,500-4,500)`** chips on `UPGRADE_REQUIRED` hazard cards + **Two-Stage `Preview -> Commit`** confirmation (`Symbiote` pattern) + **ClaimSight-style live "Agent Brain" pipeline stepper** (`triage -> facts -> fill -> crosscheck`).

---

## 5. Pillar 4: Closed-Loop GDPR-Safe Homeowner Recovery & Aikido Zen Security

### 5.1 Zero-Collateral Selective Image & Transcript PII Firewall (GDPR Art. 5 / 25 / 32)
Reonic explicitly flagged GDPR sensitivity on real site photos and transcripts. Under **EDPB 3/2019 ("Mosaic Effect")**, blurring faces alone is legally insufficient if a license plate, house number, or utility bill name/IBAN still identifies the homeowner — **yet naive full-text blurring would destroy the meter serial number and OBIS readings needed for quoting**.

Our 4-step **Zero-Collateral Privacy Pipeline** resolves this cleanly:
1. **EXIF Strip (`Pillow`, MIT):** Extract relative `captured_offset_ms` first (for time-based linking `#16`), run `ImageOps.exif_transpose()`, and re-save pixel buffer with zero EXIF GPS/device tags.
2. **Faces & License Plates (`Meta EgoBlur Gen 2`, Apache 2.0):** Commercially safe replacement for AGPL-3.0 YOLOv8 face/plate detectors (`21 ms` GPU / `~350-600 ms` CPU @ 1024px).
3. **Selective Scene-Text Redaction (`RapidOCR` Apache 2.0 + `Microsoft Presidio` MIT + Technical Allowlist):**
   - `RapidOCR` (`rapidocr-onnxruntime`, PP-OCRv4/v5 ONNX) beats Tesseract on angled/metallic German cabinets without heavy `paddlepaddle` deps.
   - `Presidio` (`de_core_news_lg` + `en_core_web_lg` + German address/IBAN/phone recognizers) irreversibly blurs `PERSON` (e.g., handwritten `"Familie Müller"` cabinet stickers), `IBAN_CODE`, `PHONE_NUMBER`, `EMAIL_ADDRESS`, `STREET_ADDRESS`, `GERMAN_PLZ_CITY`, and exterior `HOUSE_NUMBER`.
   - **Explicit Technical Allowlist (NEVER Blurred):** OBIS codes (`1.8.0`, `2.8.0`), `Zählernummer`, `MaLo-ID` / `MeLo-ID` (`^DE[0-9A-Z]{31}$`), ratings & units (`kWh`, `kWp`, `B16`, `C32`, `3x63A`, `10/16 mm2`, `SLS`, `ÜSS`, `APZ`, `VDE-AR-N 4100`), asbestos-free stamps (`AF`, `NT`), and OEM brands (`Hager`, `ABB`, `Siemens`, `SMA`, `Fronius`, `Huawei`, `Viessmann`, `Vaillant`, `Bosch`).
4. **Bilingual Transcript Pseudonymization & Prompt-Injection Defense:**
   - Reversible session-scoped pseudonymization (`Herr Müller` -> `<PERSON_1>`) via `Presidio` (`<10 ms` streaming) + optional `urchade/gliner_multi_pii-v1` (batch ASR noise).
   - `llm-guard` `PromptInjection` scanner + XML Spotlighting (`<untrusted_transcript>`, `<untrusted_ocr>`) to block adversarial sticky-note or spoken injection attacks, pinned to EU inference endpoints (Vertex AI EU `europe-west3` / Paid Gemini ZDR + `eu.api.gradium.ai`).

### 5.2 Aikido "Most Secure Build" Stack (`#11 P-10`)
Beyond basic hygiene (committed `uv.lock`/`package-lock.json`, zero hardcoded secrets, parameterized ClickHouse SQL), winning the Aikido prize uses all three Aikido defense layers:
1. **Supply Chain (`@aikidosec/safe-chain`):** Wraps `npm`/`pip`/`uv` installs against typosquatted or hallucinated packages.
2. **Repo & CI Scanning (`aikido-local-scanner` + GitHub Integration):** Full git-history secret scan, Opengrep SAST, SCA (0 AGPL-3.0/GPL-3.0 production traps), IaC, and container scans targeting **0 Critical / 0 High open findings**.
3. **Runtime RASP (`aikido_zen` in FastAPI + `@aikidosec/firewall` in Node):**
   - Put `import aikido_zen; aikido_zen.protect()` at the very top of `app/main.py` (`AIKIDO_TOKEN`, `AIKIDO_BLOCK=true`).
   - Actively blocks SQLi, SSRF (crucial on photo/webhook fetches), path traversal (`../../etc/passwd` — easy 10-second live proof for judges), command injection, and brute-force abuse on magic-link/OTP routes with `<1 ms` overhead.
   - Ship a concise `SECURITY.md` mapping STRIDE + OWASP Top 10 + OWASP LLM01 + GDPR Art. 5/25/32 to exact controls.

### 5.3 Closed-Loop Vonage Homeowner Recovery (`#14`, `#15`, `#17`)
When the planner clicks 1 button on a missing/blurry item (e.g., closed meter cabinet or missing HAK in `Lindenweg 7`):
- **Path A — Magic Upload Link (SMS / WhatsApp Sandbox + Instant QR Code):**
  - Single-use HS256 JWT (`{visit_id, gap_ids, jti, exp: +24h}`, **zero PII in URL/SMS**, `jti` burned atomically on upload -> `410 Gone` replay guard).
  - Mobile page `/m/{token}` opens native camera (`<input type="file" accept="image/*" capture="environment">`) OR launches **`AI Vision Duo` in `homeowner` mode** (see Section 7!).
  - Upload passes magic-byte check (`JPEG`/`PNG`/`WEBP` <= 10 MB) -> Stage 1 EXIF/PII firewall -> `POST /api/visits/{id}/photos` -> live SSE update (`AWAITING_HOMEOWNER -> VERIFIED`).
  - **Germany `+49` & Stage Demo Gotchas Solved:** Strip `+`/`00` for Vonage Messages API; never use blocked German generic Sender IDs (`INFO`, `SMS`, `ALERT` — use `"Reonic"` or LVN); pin `api-eu.vonage.com` in prod (isolate `messages-sandbox.nexmo.com` strictly to `ENV=hackathon_demo`); verify every webhook JWT with `vonage_jwt.verify_jwt.verify_signature`; display an inline **QR code** of the exact `magic_url` + an 8-second `"Simulate Homeowner Upload"` fallback in case conference-hall cellular lags.
- **Path B — Vonage Voice + Gradium EU AI Call (for high-EVPI yes/no or SLA escalation):**
  - Thin ~120-LoC FastAPI Dual-WebSocket bridge (adapted from `nexmo-se/elevenlabs-agent-ws-connector`) outperforms heavy wrappers by preserving exact `eu.api.gradium.ai` pinning, `pronunciation_id`, `4 x 640 B -> 2,560 B (80 ms)` inbound ASR batching, `640 B (20 ms)` `pcm_16000` outbound TTS pacing, and instant `{"action": "clear"}` + `websocket:cleared` barge-in flushing Vonage's ~60s outbound buffer.
- **Path C — Vonage Verify v2 OTP Sign-Off (`#14`):**
  - Default workflow to **`SMS -> Voice`** (`locale="de-de"`), avoiding the Meta WABA approval blocker required for Verify v2 WhatsApp in `<24h`.

---

## 6. Leveraging Open Datasets & ClickHouse: Reonic's Self-Improving Data Flywheel

### 6.1 Complete Catalog of 40+ Verified Open Datasets (D1-D5) & Their Exact Gaps

| Domain | Verified Open Datasets (URLs / DOIs, Sizes, Licenses) | Critical Public Dataset Gap |
|---|---|---|
| **D1: Electrical Panels, Meters & HVAC** (`agent_16`) | - **`control-panel-azure/control-panels`** (`https://universe.roboflow.com/control-panel-azure/control-panels`, YOLOv8/COCO — **#1 DACH match:** explicitly labels German `SLS -selektiver Leitungsschutzschalter-`, `analoger Stromzahler`, `digital electrical meter`, `NH-fuse`, `RCBO`, `circuit breaker 1/2/3-pole`)<br>- **`aiadc/electrical-panel-ylezn`** (CC BY 4.0) & **`objectdetectionseperatemodels/electric-panel`** (MIT)<br>- **`UFPR-AMR`** (`github.com/raysonlaroca/ufpr-amr-dataset`, 2k imgs / 10k digits, academic), **`Copel-AMR`** (`github.com/raysonlaroca/copel-amr-dataset`, 12.5k imgs incl. **2,500 illegible/faulty meters** for quality-gate calibration, academic), **`UFPR-ADMR-v2`** (`github.com/gabriel-salomon/ufpr-admr-v2-dataset`, 5k imgs / 22.4k dials, academic)<br>- Commercial-safe Roboflow meters: **`wattwise/electric-meter-wzeeg-zk5fd`** (~1,813 imgs), **`indian-institute-of-technology-varanasi/smart-meter`** (~1,540 imgs), **`watermeter/utility-meter-reading-dataset-for-automatic-reading-yolo`** (~1,943 imgs), **`seathru/meters-4gwok`** (862 analog gauges)<br>- HVAC proxies: `hcmus/air-conditioner-dr0fw` (~2,314 imgs, CC BY 4.0), `cobidding-plumbing-model` (~4,813 imgs w/ `water heater`), `sergiudanstan/motor-nameplate` (HF), LVIS, Open Images V7 | **Gap #1:** Zero open EU basement dataset exists for complete German *Zählerschränke* (Hager/ABB/Striebel), SMA/Fronius/Huawei inverters, BYD/Sonnen batteries, or Viessmann/Vaillant/Bosch heat pumps & *Warmwasserspeicher*. |
| **D2: Roofs, Asbestos & Solar PV** (`agent_17`) | - **`TUMFTM/RID`** (`github.com/TUMFTM/RID`, **1,880 Bavarian aerial imgs** @ 10cm/px, 12,359 polygons across 8 classes: `PV Module`, `Dormer`, `Window`, `Ladder`, `Chimney`, `Tree`, `Shadow`, `Unknown`, CC BY 4.0)<br>- **`RID2`** (`zenodo.org/records/14062580`, 6,583 NL imgs, CC BY 4.0)<br>- **`BDAPPV`** (`zenodo.org/records/7358126` & `github.com/gabrielkasmi/bdappv`, 45,733 FR/BE imgs, CC BY 4.0) & **`PV01`/`PV03`/`PV08`** (`doi.org/10.5281/zenodo.5171712`, 3,716 masks incl. 0.1m UAV roof material backgrounds, CC BY 4.0)<br>- **`RoofNet`** (`kaggle.com/datasets/noellelaw/roofnet`, 51.5k+ pairs, 14 roof material classes, CC BY-NC 4.0) & **`OverfitTeam Geneva`** (HF `raphaelattias/overfitteam-geneva-satellite-images`)<br>- **`WaRM Spectral Library`** (`zenodo.org/records/7414740`, 26 reflectance spectra incl. `corrugated asbestos-cement sheets`, CC BY)<br>- Damage/structure: `roboflow-100/solar-panels-taxvb` (CC BY 4.0), `keyan/roof-damage-detection` & `reworked/roof-damage-ebuyf` (CC BY 4.0), `SegCODEBRIM` (`10.5281/zenodo.10071534`, MIT), `VNWoodKnot` (`10.17632/vnst548g5n.1`, CC BY 4.0), `Historical_Building_Crack_2019` (`10.17632/xfk99kpmj9.1`, CC BY 4.0) | **Gap #2:** Zero large public smartphone dataset for European *Wellasbest* corrugated sheets, `AF`/`NT` overlap stamps, or interior attic rafters (*Sparren*). Resolving 5-6 cm corrugation requires `<=3 cm/px` GSD (ground/drone), and RGB color alone cannot certify asbestos-free. |
| **D3: Quality, PII & Rooms** (`agent_18`) | - **Quality:** `kwentar/blur-dataset` (Kaggle, **CC0**, 1,050 matched sharp/defocus/motion triplets), `ExDark` (`github.com/cs-chan/Exclusively-Dark-Image-Dataset`, **BSD-3**, 7,344 dark imgs), `KonIQ-10k` (`doi:10.18419/darus-777`, CC BY 4.0, 10,073 imgs), `SPAQ` (`github.com/h4nwei/SPAQ`, 11,125 smartphone imgs w/ EXIF), `PaQ-2-PiQ/FLIVE`, `LOLv2-Real`<br>- **Rooms:** `Places365-Validation` (HF `dpdl-benchmark/Places365-Validation`, 36.5k imgs: `basement`, `attic`, `utility_room`, `building_facade`), `MIT Indoor67`, `ADE20K`, `CubiCasa5k` (`doi:10.5281/zenodo.2613548`, CC BY-NC 4.0)<br>- **PII/OCR:** **Meta `EgoBlur Gen 2`** (`github.com/facebookresearch/EgoBlur`, **Apache 2.0**), `keremberke/license-plate-object-detection` (HF, CC BY 4.0, 8,832 imgs), `CCPD` (MIT, 300k+ plates), `WIDER FACE`, `SVHN`, `TextOCR` (CC BY 4.0), `SROIE` (CC BY 2.0), `CORD v2` (CC BY 4.0) | **Gap #3:** Public indoor room sets lack German technical spaces (*Zählerplatz*, *Hausanschlussraum* / HAK, *Heizungsraum*) and paired PII-plus-technical-spec cabinet overlays. |
| **D4: Audio, Jargon & Evals** (`agent_19`) | - **Speech/Code-Switching/Noise:** `Shelton1013/SwitchLingua_audio` (DE-EN), `FBK-MT/Speech-MASSIVE` (DE slot-filling), `google/fleurs` (`de_de`), `mozilla-foundation/common_voice_17_0`, `facebook/voxpopuli`, `uhh-lt/kaldi-tuda-de`, `corti/med-dictate`, `SwissDial`/`Betthupferl`, `microsoft/DNS-Challenge`, `OpenSLR 28 RIRS_NOISES`, `treble-technologies/Treble10-RIR`, `chimechallenge/chime3-background-noise`, `OpenSLR 17 MUSAN`, `karolpiczak/ESC-50`, `FSD50K`<br>- **Ontologies & Multimodal Benchmarks:** `OpenEnergyPlatform/ontology` (OEO), `OpenEnergyPlatform/open-MaStR`, `BrickSchema`, `INFERLab/BuildingQA`, `nielsr/xfund` (`de`), `letxbe/BoundingDocs`, `lmms-lab/DocVQA`, `rayguan/HallusionBench`, `kiddothe2b/contract-nli`, `MMStar-Benchmark/MMStar`, `yuweihao/MM-Vet`, `explodinggradients/ragas`, `TimSchoonbeek/IndustReal` | **Gap #4:** Zero open noisy German/DE-EN installer walkthrough audio corpus with compound HVAC/electrical jargon, concrete basement reverb, and colloquial-to-Reonic-schema ground truth. |
| **D5: Building Stock & Grid** (`agent_20`) | - **Destatis Zensus 2022**, **IWU TABULA/EPISCOPE**, **BNetzA MaStR / `open-MaStR`**, **State LoD2/ALKIS**, **Google Solar API**, **EU JRC PVGIS**, **EU BSO** (URLs in Section 2.2) | **Gap #5:** Public building registries know *exterior* age and fuel share, **never interior electrical/roof defect rates** or local VNB enforcement friction. |

### 6.2 ClickHouse as an Active 5-Loop Brain (Upgrading `#9 P-08`)
Winning ClickHouse hackathon projects (**VitalSignal** 1st Place and **RedBot** 2nd Place, NYC AI Agents Hackathon) prove judges reward ClickHouse when it drives **runtime decisions in one query** rather than acting as a passive log sink. Our ClickHouse design (`agent_11_clickhouse_analytics.md`) consolidates OLAP, flexible JSON, HNSW vector search, native Full-Text Search, and H3 geospatial indexing into one engine:

1. **Loop 1 — `<5 ms` Pre-Visit Proactive Risk Briefing:** Joins `dict_zensus_plz` (`COMPLEX_KEY_HASHED()`), `ref_era_risk_priors`, `ref_mastr_plz_density`, and observed `regional_risk_summary` in one parameterized SQL query.
2. **Loop 2 — Single-Query Hybrid Vector + FTS Regulatory & Case Precedent Retrieval:** Combines `vector_similarity('hnsw', 'cosineDistance', 768, 'bf16', 32, 256)` (or `QBit` + `cosineDistanceTransposed` for zero-RAM-bloat precision tuning) with `tokenbf_v1` / `hasToken` FTS (`VDE-AR-N 4100`, `TRGS 519`, `§ 14a EnWG`) and metadata filters (`bundesland`, `baujahr_decade`) across `regulatory_chunks` and historical `defect_flags`, plus `tavily_audit_cache`.
3. **Loop 3 — Live Closed-Loop Learning (`checklist_item_events` + `defect_flags`):** Every planner edit (`was_corrected = 1` when `ai_value != final_value`), conflict resolution, and homeowner follow-up writes directly into ClickHouse, updating `regional_risk_summary_mv` (`SummingMergeTree`) and `mv_installer_roi_telemetry_mv` (`AggregatingMergeTree`) in real time.
4. **Loop 4 — Langfuse-on-ClickHouse Synthetic Eval Lab (`eval_case_results` -> `eval_run_summary_mv`):** Stores per-case decoupled scores (`schema_format_score`, `field_f1`, `sted_similarity`, `photo_routing_acc`, `conflict_recall`, `hazard_recall`, `abstention_auarc`, `ece`, `ker_asr`, `pii_leak_count`, `spec_ocr_preservation_rate`, `p95_latency_ms`, `token_cost_usd`) plus raw `confusion_cells` and `per_sample_confidences` in native typed `JSON` to power an interactive backoffice Eval Lab with live confidence-threshold sliders.
5. **Loop 5 — Natural-Language "Fleet Risk Brain" (`ClickHouse/mcp-clickhouse`):** Read-only SQL tool (`readonly=1`) letting planners or judges query fleet risk patterns live; paired with `chdb` (`init_chdb.sql` parity fallback using `LEFT JOIN` + exact `cosineDistance`) so CI/pytest and offline demos run identically without Docker.

*Implementation Detail:* For local ClickHouse Docker cold-boot (`<10 s`), mount `experimental.xml` into `/etc/clickhouse-server/config.d/` setting `allow_experimental_json_type=1` and `allow_experimental_vector_similarity_index=1` (ClickHouse Cloud already supports these natively).

### 6.3 Evaluation: How Copilot Submissions Fill the 5 Dataset Gaps & Power Self-Improvement Over Time
This is one of the strongest long-term strategic moats we can present to Reonic's leadership and judges:

1. **Passive Ground-Truth Collection Closing Gaps #1-#4 Automatically:**
   - Every time an office planner reviews a visit and edits a field (`checklist_item_events`: `ai_value != final_value`, `was_corrected = 1`), resolves a conflict (`conflict_resolved`), or confirms/rejects a hazard (`defect_flags.resolution_status IN ('resolved', 'false_positive')`), ClickHouse captures a **domain-expert-verified tuple** linking `(PII-scrubbed photo crop + bbox_norm_1000, normalized transcript span, predicted value, verified ground truth, actual quote delta EUR)`.
   - Because Stage 1 already stripped EXIF GPS and selectively blurred faces, plates, names, and IBANs *while preserving meter serials, OBIS codes, breaker curves, and roof textures*, routine daily usage across Reonic's thousands of installers passively builds **Europe's first GDPR-clean proprietary training corpus** of German *Zählerschränke*, *Wellasbest* vs. `AF`/`NT` roofs, *Typenschild* nameplates, and regional craftsperson slang — directly closing all four blind spots in open datasets without hiring a labeling team.

2. **Bayesian Context-Layer Evolution Closing Gap #5 (Static Census -> Live Hyper-Local Truth):**
   - Day 1 starts with static `ref_era_risk_priors` + `Zensus 2022` + `TABULA` priors (e.g., `p_meter_cabinet_full_replace = 0.80` for pre-1978).
   - As verified visits accumulate inside `regional_risk_summary_mv` keyed by `(bundesland, plz_prefix, h3_res6, baujahr_decade, flag_category)`, a Refreshable Materialized View computes **Bayesian-smoothed posterior hazard rates**:
     $$\hat{p}_{\text{region,era}} = \frac{\alpha_0 \cdot p_{\text{prior}} + \text{confirmed\_flags}}{\alpha_0 + \text{total\_verified\_visits}}$$
   - Result: The `<5 ms` Pre-Visit Context Layer automatically sharpens from Germany-wide averages to **VNB- and neighborhood-specific reality** (e.g., discovering that 1970s row houses in a specific Munich `H3` hex underwent 1990s electrical modernization so cabinet-swap risk drops from 75% to 22%, while a specific rural VNB strictly rejects external APZ enclosures).
   - Simultaneously, verified `defect_flags.description_embedding` vectors turn ClickHouse into a **living historical precedent store**, feeding similar past resolved cabinets/roofs into the VLM's context window via one hybrid HNSW + `hasToken` query.

3. **Three Concrete Self-Improvement Functions:**
   - **Auto-Expanding Regression Eval Suite:** Any anonymized production case with `was_corrected = 1` or `resolution_status = 'false_positive'` is automatically exported from ClickHouse into `eval/visits/` (Promptfoo + UK AISI `Inspect AI` + `amazon-science/sted` order-invariant tree F1) so prompt or model upgrades (`gemini-3.8-flash` -> `gemini-4-neon`) can never regress on real field failure modes.
   - **Per-Item Confidence Calibration & Abstention Auto-Tuning:** Aggregating logged `confidence` vs. `was_corrected` in ClickHouse computes live **ECE** and **AUARC** per checklist item — automatically tightening abstention thresholds (`RETAKE_PHOTO` / `needs_human`) on high-CapEx compliance items (`TRGS 519`, `SLS/APZ`) while expanding hands-free auto-fill on high-precision fields.
   - **Model Distillation & Margin Expansion:** Once 5,000-10,000 PII-clean, bounding-box-grounded, planner-verified crops accumulate per equipment class (`SLS`, `ÜSS`, `DIAZED`, `Typenschild`, `Wellasbest`), Reonic can fine-tune compact Apache-2.0 detectors (**RF-DETR / RT-DETR**, **SigLIP 2**) and specialized OCR heads — cutting VLM inference cost and latency by 5-10x while outperforming frontier models on DACH-specific hardware.

4. **Honest Engineering Guardrails on the Flywheel:**
   - **Selection & Confirmation Bias:** Technicians photograph problematic cabinets more often than clean ones, and busy planners may rubber-stamp AI fills. Mitigate via Bayesian smoothing (`alpha_0` pseudo-count weighting) for low-volume PLZs, logging planner review dwell-time, and reserving a small audited sample for calibration.
   - **GDPR Purpose Limitation (Art. 5 / 6 DSGVO):** Model fine-tuning on customer site photos requires explicit B2B DPA opt-in with installer customers, strict pre-storage EXIF/PII scrubbing, retention TTLs on raw utility bills, and salted `HMAC-SHA256[:16]` phone hashes (zero raw phone numbers) in analytics tables.
   - **Hackathon Transparency:** The ClickHouse schema, Materialized Views, Bayesian fusion SQL, and Eval Lab are 100% real and wired for the demo; historical fleet density is synthetically seeded until Reonic runs a 2-week live installer pilot.

---

## 7. AI Vision Duo (`live-copilot/`): Mobile-Tailored Live Video Infrastructure

### 7.1 What Already Exists & Works Today (Built by Matteo)
Matteo has already built and adapted his **AI Vision Duo** video infrastructure specifically for Reonic under `BBH/live-copilot/` (ready to push as a feature PR once the team aligns on integration in brainstorming). It is a clean, modular, standalone or 1-line-mountable FastAPI + Pipecat WebRTC live multimodal vision/voice engine designed specifically for mobile field walkthroughs:

- **Two-Stage Multi-Model Gemini Architecture:**
  - **Stage 1 (Real-Time Eyes & Voice, `core/gemini_backend.py` + `core/session.py`):** Runs `GeminiLiveLLMService` (default `models/gemini-3.1-flash-live-preview`, configurable via `VisionConfig.model`) over Pipecat `SmallWebRTCTransport` with `GeminiMediaResolution.HIGH`, `ContextWindowCompressionParams(enabled=True)`, patient dual-VAD tuning (`SileroVADAnalyzer` locally + `EndSensitivity.END_SENSITIVITY_LOW`, `silence_duration_ms = 800` server-side so technicians aren't cut off while inspecting a fuse box), and optional OpenAI Realtime backend swappability (`core/openai_backend.py`).
  - **Stage 2 (Post-Visit Structured Synthesis, `reonic_copilot/handoff.py`):** Uses `google-genai` Structured Outputs (`response_schema=SynthesizedVisit`, wired to our verified `MODEL_FAST` / `MODEL_VISION` constants) to turn the live transcript, captured JPEGs, live tool observations, and flags into a grounded Reonic checklist bundle — with a **100% deterministic offline fallback** (`build_offline_synthesis`) built straight from the live tool logs if the synthesis API call fails!
- **Custom VisionDuo Engineering Layer (`core/processors.py` — Load-Bearing for Mobile & Cost):**
  - **Adaptive `VideoGate`:** Throttles raw 30 fps phone camera streams down to **`0.75 fps` baseline** (`target_fps`), then automatically bursts to **`1.5 fps` for `8.0 s`** (`burst_fps`, `burst_duration_s`) whenever prime-stride `[::173]` scene motion exceeds `motion_threshold = 16.0` (diffed against the last frame the *model* actually saw) OR when `UserStartedSpeakingFrame` fires. Prevents blowing Gemini token quotas while keeping visual context sharp during pan/speech moments.
  - **Camera-State Honesty:** Uses continuous incoming `InputAudioRawFrame` packets as the clock to detect when video stops arriving (`camera_off_after_s = 4.0 s`), injecting `[system note: camera feed stopped — you can NOT see anything now...]` + an explicit `LLMRunFrame()` so the model never hallucinates about a stale basement frame.
  - **Sub-Millisecond Pure-NumPy Blur Scoring + 3.0s Rolling Sharpest-Frame Buffer (`compute_sharpness`):** Strides frames down to ~`160 px` short edge and computes 2D discrete Laplacian variance in `<1 ms` CPU (zero OpenCV dependency!). Continuously retains the sharpest frame inside a `3.0 s` rolling window (`sharp_window_s`). When Gemini calls `capture_evidence_photo` or the user taps **SNAP**, it saves that sharpest JPEG (`jpeg_quality = 88`) and checks `sharpness < blur_threshold (65.0)` — returning `is_blurry: true` with an instant coaching hint so the copilot asks Uwe to hold steady and retake on the spot!
  - **Non-Poisoning Scoped Property Memory (`core/memory.py`):** Persists sessions, transcripts, token usage, artifacts, observations, and flags scoped by `memory_scope = f"reonic:{property_id}"`. Critically, `end_session()` **only summarizes sessions containing actual user speech**, preventing bare-greeting memory hallucination from poisoning future visits at the same house.
- **4 Native Live Gemini Function-Calling Tools (`reonic_copilot/tools.py`):**
  1. `capture_evidence_photo(slot_id, label, notes)` — grabs sharpest frame from `VideoGate`, scores blur, logs artifact.
  2. `log_checklist_observation(item_id, value, evidence, confidence)` — records visually/verbally grounded checklist answers live.
  3. `flag_site_hazard_or_conflict(kind, severity, title, details, capture_photo)` — flags `outdated_meter_cabinet`, `possible_asbestos_roof`, `contradiction`, `blurry_photo`, `missing_access` and auto-snaps evidence.
  4. `get_missing_checklist_items()` — computes exact remaining required slots (including `needs_retake_blurry` slots!) before leaving site.
- **Dynamic Schema Parsing + Dual Mobile Modes (`reonic_copilot/schema_prompt.py` + `client/`):**
  - Accepts **any** Reonic `Block -> Segment -> Item` `schema.json` at runtime via `POST /api/schema`.
  - Ships a thumb-friendly mobile PWA (`index.html`, `manifest.json`, `app.js`, `style.css`) with **two built-in modes**:
    - **`consultant` (Uwe Mode):** Brief 1-2 sentence hands-free engineering coaching, rear camera auto-selected + `FLIP`, Screen Wake Lock with `visibilitychange` re-acquisition, big bottom buttons (`MIC`, `FLIP`, `Start`, `SNAP`, `UP`), live evidence drawer with flags/photos/observations/missing counts.
    - **`homeowner` (Quick Check Mode):** Warm, jargon-free guidance with explicit electrical safety guardrails ("never touch live wiring or unscrew covers") — directly enabling Parking Issues **`#15` (Homeowner missing photo via SMS)** and **`#17` (Homeowner pre-visit mode)** with zero app install!
  - **Built-in Wi-Fi / Basement Static Upload Fallback:** `POST /api/sessions` + `POST /api/sessions/{id}/upload-photo` (via the `UP` button using `<input type="file" accept="image/*" capture="environment">`) ensures the demo and field capture never break if WebRTC is blocked.
- **1-Line FastAPI Mountability (`reonic_copilot/server.py`):**
  ```python
  from reonic_copilot.server import CopilotRuntime, create_reonic_copilot_router
  runtime = CopilotRuntime(data_dir="data", api_key=os.environ["GEMINI_API_KEY"])
  app.include_router(create_reonic_copilot_router(runtime))
  ```
- **Offline Test Coverage (`live-copilot/tests/`):** Unit tests covering `VideoGate` throttling, speech/motion bursting, camera-off honesty, Laplacian sharpness scoring, 3s sharpest-frame selection, dynamic schema parsing, all 4 Gemini Live tools, deterministic offline synthesis, and FastAPI endpoints.

### 7.2 Targeted Improvements to Make AI Vision Duo Production-Grade for Mobile & Our Team Repo
To upgrade `live-copilot/` into the unified video backbone of `YockerFX/site-visit-copilot`, we should apply **6 concrete upgrades**:
1. **Unify Storage & API Contract With `app/` (`#1 P-00` & `#9 P-08`):**
   - Route `capture_evidence_photo`, `log_checklist_observation`, and `flag_site_hazard_or_conflict` directly into our shared `docs/API.md` visit store (`POST /api/visits/{id}/photos` + SSE `/api/visits/{id}/events`) and ClickHouse (`site_visits`, `checklist_item_events`, `defect_flags`) rather than maintaining a separate SQLite DB (`docs/DECISIONS.md`: "No additional SQLite").
   - Align `handoff.py` model default to `app/config.py`'s verified `MODEL_VISION` / `MODEL_FAST` (`gemini-4-neon` / `gemini-3.8-flash`), and route all captured photos through **Stage 2 Blind Visual Verification (`P-01` / `P-04`)** so live observations are double-checked against the anti-"Text Trap" pipeline.
2. **Expand `VideoGate` Quality Scoring Beyond Blur (`core/processors.py`):**
   - Add `<1 ms` NumPy **mean luminance (`<45` = dark cellar)**, **highlight glare ratio (`>18%` pixels `>245` = flash reflection on glass meters)**, and **4x4 block variance occlusion** alongside existing `compute_sharpness` Laplacian variance — returning structured `{is_blurry, is_dark, has_glare, coaching_hint}` to Gemini Live tools.
3. **Pre-Visit ClickHouse Risk Injection Into `build_reonic_instruction()`:**
   - Pass Pillar 1's `<5 ms` ClickHouse era/PLZ risk briefing (`p_meter_cabinet_full_replace`, `p_asbestos_roof_hazard`, `mandatory_checklist_traps`) straight into the Gemini Live system instruction so the video copilot *proactively* steers Uwe to inspect the 1968 *Zählerschrank* and corrugated garage roof on Lindenweg 7!
4. **Hardened Mobile PWA UX (iOS Safari + Concrete Basement Resilience):**
   - Add **`Dexie.js` (IndexedDB) offline outbox queue** so photos snapped in zero-signal basements queue locally and auto-flush via `POST /api/visits/{id}/photos` on reconnect.
   - Guard iOS Safari `getUserMedia` constraints: use `{ facingMode: { ideal: "environment" } }` (avoid `exact`), never force `sampleRate: 16000` (prevents `OverconstrainedError`), probe `track.getCapabilities()?.torch` (falling back to native `"HD Flash Snap"` `<input capture="environment">` where iOS restricts live torch), and expose a **`Walkthrough Replay` demo toggle** streaming a pre-recorded Lindenweg 7 clip through the *real* `VideoGate` if venue Wi-Fi stalls.
   - Add **Known-Object DIN/Door 2-Tap Ruler (`react-konva`)** on captured evidence frames right inside the evidence drawer / backoffice.
5. **Clean Voice Split Between Gemini Live & Gradium EU (`#7 P-06` — Zero Dual-Audio Collision):**
   - Never run Gemini Live native audio output and Gradium TTS simultaneously on the same phone speaker. Instead, make the split crystal clear and intentional:
     - **Live Video Walkthrough Mode (`AI Vision Duo`):** `Gemini Live` bidirectional WebRTC video+voice for continuous hands-free camera coaching (maximizes **"Best Use of Gemini"**).
     - **Push-to-Talk Voice Notes + Pre-Departure Voice Summary + Homeowner Vonage Call (`Gradium EU`):** Dedicated `eu.api.gradium.ai` STT (`keywords` `boost: 3`, German compound normalizer, `vad[3]` patience) + sub-300ms TTS (`214 ms` P50, `pronunciation_id`) for Uwe's PTT dictation and post-visit follow-up (maximizes **"Gradium Side Challenge"**) — OR plug `pipecat-ai[gradium]` (`GradiumSTTService` + `GradiumTTSService`) as an optional Pipecat voice pipeline mode alongside Gemini!
6. **Pre-Storage GDPR Scrubbing Hook:**
   - Run Stage 1 EXIF strip (`Pillow`) + selective PII redaction (`EgoBlur Gen 2` + `RapidOCR` + `Presidio` Technical Allowlist) inside `capture_evidence_photo` and `upload_fallback_photo` before exposing `/captures/...` to the backoffice or ClickHouse.

### 7.3 Architectural Decision for Mobile (`#6 P-05`): Zero-Install WhatsApp/Agenda Web Link (`AI Vision Duo`) vs. Native SwiftUI

From our team discussion, Uwe already has **WhatsApp** on his phone—and hates app installs, accounts, and menus. Compare the two delivery models:

| Option | Strengths | Risks in `<24h` | Recommendation |
|---|---|---|---|
| **Option A: Zero-Install Web Link via WhatsApp / Agenda (`AI Vision Duo` Mobile PWA)** | **Zero install, zero login, zero App Store/Xcode friction.** Uwe taps one WhatsApp/SMS link tied to today's visit -> sees top header (`Solar + Heat Pump · Lindenweg 7 · 1968`), 1-2 triggered pre-visit exception warnings (if any), and opens **straight to Camera + Mic (or simple Roof / Meter / Basement grid)**. Works on *any* iPhone or EUR 150 Android, and the exact same link pattern powers `#15/#17` Homeowner uploads. Easily framed to Reonic as a drop-in webview inside their existing app OR standalone WhatsApp flow. | Needs quick UI polish to match Uwe's 60pt ultra-simple guided-slot aesthetic and `Dexie.js` offline queue. | **Highest leverage if prioritizing speed, cross-platform demos, and zero Xcode provisioning risk** (also honors `#6` 20-min STOP rule). |
| **Option B: Hybrid (Native SwiftUI Guided Capture for Uwe + `AI Vision Duo` for Live Video & Homeowner Link)** | Keeps `#6 P-05` SwiftUI linear slot UX for Uwe AND mounts `AI Vision Duo` (`WKWebView` tab or HTTPS link) for Live Video Coaching + `#15/#17` Homeowner Quick Checks. | Two mobile surfaces to maintain in `<24h`; Xcode dev-build signing risk. | **Best if `#6 P-05` SwiftUI builds cleanly within 20 min** and the team prefers native iOS for Beat 1-2. |

---

## 8. Verified Hackathon Winners, OSS Frameworks & License Audit

### 8.1 Hackathon Winners & Proven Judge Mechanics (`agent_01`, `agent_03`, `agent_14`)
- **ClaimSight** (*Gemini Live Agent Challenge*, `https://devpost.com/software/claimsight`): 6 Google ADK + Gemini agents; **"Agent Brain" live observability panel**, severity-coded photo overlays, 3-layer narrative consistency check.
- **Symbiote** (*HackIllinois 2026*, [MLH] Best Use of AI + Caterpillar Hon. Mention, `https://hackillinois-2026.devpost.com`): **3-Way Visual Grounding** (good reference + schematic + live field photo) + **Two-Stage `Preview -> Commit` HITL gate**.
- **Embers** (*LA Hacks 2025*, Google Gemini Track Winner): Walkthrough video -> multi-frame NMS deduplicated cropped equipment cards before VLM reasoning.
- **drone-copilot** (*Gemini Live Agent Challenge* Live Agents Winner, `https://github.com/BryenInsights/drone-copilot`), **ORION** (Grand Prize), & **Relay** (Hon. Mention): Stateful FastAPI + Gemini Live streaming + strict Pydantic tool schemas + zero-hands physical workflow + 3D digital twin.
- **Home Memory & Mechanic** (*Alexa+ MCP Hackathon*): Data-plate (*Typenschild*) photo -> fills 5-8 technical fields + triggers instant code/age checks.
- **Form Wizard Pro** (*1st Place OpenAI Real-Time & Cartesia*) & **ClearPath** (*YC Voice Agents Hackathon*): Live split-screen voice-to-schema field hydration + sub-100ms barge-in + **Cekura evals**.
- **KitchenGuard** (*Lablab.build*) & **FreightVoice** (*YC Voice Hackathon*): Spoken contradiction detection + room-state memory + continuous eval scorecard.
- **VitalSignal (1st) & RedBot (2nd)** (*ClickHouse NYC AI Agents Hackathon*): ClickHouse computing live region-specific risk scores & ROI-aware remediation rather than passive logging.
- **Commercial Benchmarks:** *SiteCaptureAI* (pre-departure photo QA/QC), *Spectora Match* (voice-to-photo pairing), *CompanyCam* (walkthrough notes + tags), *Hover* (non-LiDAR smartphone measurement), *Scanifly* (remote-vs-onsite True-Up Diff), *Encircle* (multilingual crew-to-German reporting), *SafetyCulture* (deficiency-to-action tickets).

### 8.2 Commercial License Audit (Critical for Aikido SCA & Production SaaS)
| Avoid in Production Code | License Trap | Commercial-Safe Replacement (Apache 2.0 / MIT / BSD) |
|---|---|---|
| `ultralytics` (YOLOv8/v11) & `YOLO-World` | **AGPL-3.0 / GPL-3.0** | **`RF-DETR`** (`rfdetr` base, avoid `[plus]` PML), **`RT-DETR`** (`PekingU/rtdetr_r50vd`), **`Grounding DINO`** (`IDEA-Research/grounding-dino-base`), **`SAM 2.1`** (all **Apache 2.0**) |
| `chaofengc/IQA-PyTorch` (`pyiqa`) | **PolyForm Noncommercial 1.0.0** | Pure-NumPy Laplacian (`live-copilot/core/processors.py`) + **`opencv-contrib-python`** (`QualityBRISQUE`, **Apache 2.0**). Restrict `pyiqa` strictly to offline eval benchmarks if used. |
| `SolarNet_plus` | **GPL-3.0** (non-commercial) | `MapLibre GL JS` + Google Solar API + EU JRC PVGIS + `TUMFTM/RID` (CC BY 4.0) |
| AGPL face/plate detectors | **AGPL-3.0** | **Meta `EgoBlur Gen 2`** (**Apache 2.0**) + **`RapidOCR`** (`rapidocr-onnxruntime`, **Apache 2.0**) + **`Microsoft Presidio`** (**MIT**) + **`SigLIP 2`** (`google/siglip2-base-patch16-384`, **Apache 2.0**) |

---

## 9. Side-Challenge Partner Execution Matrix

| Partner | Track Status in Repo | Concrete Technical Implementation | Visible Jury Proof (2-5 Min Demo) |
|---|---|---|---|
| **Google Gemini** | Core (`#2`..`#5`, `#10`, `#12`) | **Multi-Model Pipeline:** `AI Vision Duo` (`gemini-3.1-flash-live-preview` Live WebRTC + `VideoGate` + 4 native tools) + `MODEL_VISION` (`gemini-4-neon`) blind visual triage & 3-way grounding + `MODEL_FAST` (`gemini-3.8-flash`) dynamic `schema.json` structured extraction & cross-check + hash cache (`app/clients/gemini.py`). | Live camera coaching catching blurry meter box & screw fuses + 4-stage pipeline bar + verified schema-grounded checklist + honest model docs in `README.md`. |
| **ClickHouse** | Core (`#9 P-08`) | **5-Loop Brain & Data Flywheel:** `<5 ms` Pre-Visit Risk Briefing (`dict_zensus_plz` + `ref_era_risk_priors` + `ref_mastr_plz_density`), hybrid HNSW + `hasToken` regulatory/case retrieval, `checklist_item_events` + `regional_risk_summary_mv` Bayesian flywheel, `eval_case_results` -> `eval_run_summary_mv`, `mv_installer_roi_telemetry`, optional `mcp-clickhouse`, `chdb` fallback. | `<5 ms` pre-visit warning on Lindenweg 7 (1968), live backoffice feed, interactive Eval Lab A/B metrics & confidence slider queried from ClickHouse MVs, plus ROI telemetry (`20 -> 40 visits/week`). |
| **Gradium** | Core (`#7 P-06`) | **EU-Pinned Field Voice (`eu.api.gradium.ai`):** Streaming STT (`delay_in_frames=12`, single-token Reonic German/EN `keywords` `boost: 3`, Semantic `vad[3]`, Post-ASR compound normalizer) + sub-300ms TTS (`214 ms` P50, `pcm_16000`, `rewrite_rules="de"`, `pronunciation_id`) + synthetic noisy German eval audio generation. | Uwe speaks German HVAC/electrical jargon (*"Hausanschlusskasten"*, *"Durchlauferhitzer"*, *"Zählerschrank"*) -> accurate transcript + `<3 s` spoken German response telling him what's missing; KER reduction shown in Eval Lab. |
| **Aikido Security** | Core (`#11 P-10`) | **Defense-in-Depth + GDPR Firewall:** `@aikidosec/safe-chain` + `aikido-local-scanner` / GitHub CI (0 Critical/High, clean Apache/MIT SCA) + **`aikido_zen.protect()`** (FastAPI) & **`@aikidosec/firewall`** (Node) with `AIKIDO_BLOCK=true` + selective PII blurring (EXIF strip + `EgoBlur Gen 2` + `RapidOCR` + `Presidio` Technical Allowlist) + `llm-guard` + `SECURITY.md`. | Clean Aikido dashboard screenshot (0 Critical/High), 1-click **"GDPR Shield Before/After"** toggle (face/IBAN blurred, `1.8.0`/`Zählernummer` crisp), and live `aikido_zen` RASP block on a path-traversal probe. |
| **Vonage** *(Promote from Parking `#14`, `#15`?)* | Parking -> High-ROI Stretch | **Closed-Loop Homeowner Recovery:** 1-click Messages API (SMS / WhatsApp Sandbox, `+49` brand sender `"Reonic"`, `api-eu.vonage.com`) single-use JWT magic link + inline QR code (+ 8s fallback) opening mobile camera / `AI Vision Duo` Homeowner mode -> live SSE update. Optional thin 120-LoC Voice + Gradium EU bridge & Verify v2 `SMS -> Voice` 2FA sign-off. | Planner clicks "Request missing HAK photo" -> real phone/QR upload updates Lindenweg 7 live via SSE (`missing -> filled`) without a second truck roll. |
| **Tavily** *(Parking `#13`)* | Parking -> Zero-Risk Lazy Add-On | **On-Demand Regulatory Verification:** Deterministic `app/rules.py` renders in `<5 ms`; clicking *"Verify Live (Tavily)"* in the flag drawer runs 2-stage `tavily.search` -> `tavily.extract(extract_depth="advanced")` + quote round-tripping, cached in ClickHouse `tavily_audit_cache`. | Optional live citation verification on `TRGS 519` or `VDE-AR-N 4100` flags with zero latency risk on the main demo path. |

---

## 10. Mapping Directly Onto Our Existing Repo, Demo ("Lindenweg 7") & GitHub Issues

| Repo Issue | Current Plan | Concrete High-Leverage Upgrade From This Research |
|---|---|---|
| `#1 P-00` Backend skeleton | FastAPI + `app/models.py` + JSON store + SSE | Add `POST /api/risk-priors` (`<5 ms` ClickHouse lookup) and optional `bbox_norm_1000: [ymin, xmin, ymax, xmax]` + `regulatory_code` + `quote_delta_eur` fields on `Result` in `docs/API.md` before parallel agents start. |
| `#2 P-01` Photo triage | Gemini vision + quality per photo | Enforce **strict transcript blindness** (anti-"Text Trap"), add pure-NumPy Laplacian/luma/glare check (reused from `live-copilot/core/processors.py`), closed-door `"UNKNOWN"` rule, and WaRM anti-RGB-asbestos guardrail. |
| `#3 P-02` Voice facts | Transcript -> facts w/ quotes | Add Post-ASR compound/homophone normalizer (`Hausanschlusskasten`, `Zählerschrank`, `FI-Schutzschalter`), Colloquial-to-Canonical slang table, and `ADD/UPDATE/RETRACT` temporal patches for self-corrections. |
| `#4 P-03` Schema fill | Per-segment fill + code grounding check | Apply the 6-pass dynamic schema compiler (constant depth `<= 3`, `propertyOrdering` quotes-before-value, `enum > 25` RapidFuzz offload) + `langextract`-style exact quote span offsets. |
| `#5 P-04` Cross-check & flags | Flags + rules + partial rerun | Wire deterministic `VDE4100-01..09`, `VDE4100-OPENDOOR-02`, `TRGS519-ASBESTOS-01`, `ENWG14A-STEUERBAR-01`, 4-way NLI adjudicator (`ENTAILMENT | CONTRADICTION | UNVERIFIABLE_QUALITY | MISSING`), EVPI missing-slot ranker, and 3-way reference grounding images. |
| `#6 P-05` iOS / Mobile for Uwe | Native SwiftUI dev build | Decide between **Hybrid** (SwiftUI guided slots + mounted `AI Vision Duo` for live video & homeowner mode) vs. **`AI Vision Duo` Mobile PWA** as primary cross-platform surface (eliminates Xcode provisioning risk and iPhone-Pro hardware lock-in). |
| `#7 P-06` Gradium voice | PTT STT + TTS `<3 s` | Pin `eu.api.gradium.ai`, use single-token `keywords` (`boost: 3`), `delay_in_frames=12`, `vad[3]` patience, `pcm_16000` TTS with `close_ws_on_eos: false` and `pronunciation_id`, and `noiseSuppression: false` on client if server denoising runs. |
| `#8 P-07` Backoffice | Shopify-order layout + SSE | Add `react-zoom-pan-pinch` BBox zoom, `wavesurfer.js` quote seek, **Symbiote 3-Way Grounding Modal**, `+ Add Quote Delta (EUR)` action chips, **Spatial House Twin tab** (`@xyflow/react` + `react-konva` DIN `18 mm` ruler + Visit 1/2 timeline), and **"GDPR Shield Before/After"** toggle. |
| `#9 P-08` ClickHouse | `visit_events` + `eval_runs` + live feed | Upgrade to the **5-Loop ClickHouse Brain & Data Flywheel** (`dict_zensus_plz`, `ref_era_risk_priors`, `ref_mastr_plz_density`, `regional_risk_summary_mv`, `eval_run_summary_mv`, `mv_installer_roi_telemetry`, `chdb` fallback). |
| `#10 P-09` Eval suite | 5 fictional visits + `eval.py` | Ground fixtures with real open dataset samples (`control-panel-azure/control-panels`, `Copel-AMR`, `TUMFTM/RID`, `Kwentar Blur`, `ExDark`), add Albumentations blur/glare degradations + Gradium TTS noisy German mixes, and score decoupled 7-layer metrics (`v1-naive` vs `v2-blind-crosscheck`, `STED`, 6-class Conflict Recall, `ECE`/`AUARC`, `KER`, `pii_leak_count`). |
| `#11 P-10` Aikido & security | Repo scan + hygiene | Add `@aikidosec/safe-chain`, `aikido_zen.protect()` (`AIKIDO_BLOCK=true`), Apache-2.0 selective PII firewall (`Pillow` + `EgoBlur Gen 2` + `RapidOCR` + `Presidio` allowlist), `llm-guard`, and `SECURITY.md`. |
| `#13`-`#17` Parking lot | Tavily, Vonage, Homeowner SMS/Pre-visit, EXIF time link | **`#15` + `#17` are nearly free** using `AI Vision Duo`'s built-in `homeowner` mode + Vonage single-use magic link + QR code; **`#13` Tavily** stays lazy/cached off the hot path; **`#16`** preserves `captured_offset_ms` pre-EXIF-strip for `t +/- 3s` deictic anchors. |

---

## 11. Open Decisions for Team Brainstorming

To convert this handoff into locked `docs/DECISIONS.md` lines and `status:ready` GitHub issues before parallel build agents launch:

1. **Mobile Delivery & Video Infrastructure (`#6 P-05`):** Do we adopt **zero-install WhatsApp/agenda web links (`AI Vision Duo` PWA)** as Uwe's primary mobile surface (zero app install, zero login, instant camera/grid + Homeowner mode), or run a **hybrid** with native SwiftUI + mounted `AI Vision Duo` for live video coaching and `#15/#17`?
2. **Pre-Visit ClickHouse Priors (`#9 P-08`):** Confirm seeding `ref_era_risk_priors`, `ref_zensus_plz_grid`, and `ref_mastr_plz_density` in ClickHouse Cloud as a **silent-by-default exception & dynamic-checklist-tailoring engine** (zero homeowner pre-interrogation, 1-2 crisp warnings only when era/layout/asbestos/electrical triggers fire) + pitching the Bayesian self-improving Data Flywheel.
3. **Spatial Twin Scope (`#8 P-07`):** Confirm adding a lightweight **Spatial Twin tab** (`@xyflow/react` inter-zone MEP graph + `react-konva` `18 mm` DIN-breaker ruler + `Visit 1 -> Visit 2` toggle) inside the backoffice visit page — high visual wow factor with zero GPU/LiDAR fragility.
4. **Vonage Promotion (`#15`):** Confirm whether to promote Vonage Messages API (SMS + QR magic upload link + 8s fallback) from Parking to Tier-1 so Beat 3 demonstrates a live remote homeowner recovery, or keep core 4 (`Gemini`, `ClickHouse`, `Gradium`, `Aikido`) locked until the walking skeleton is green.
5. **Aikido Runtime (`#11 P-10`):** Confirm adding `aikido_zen.protect()` in `app/main.py` + selective GDPR PII redaction (`EgoBlur Gen 2` + `RapidOCR` + `Presidio` allowlist) so we actively contend for the Aikido "Most Secure Build" prize.
6. **API Contract Extension (`#1 P-00` / `docs/API.md`):** Before launching parallel build agents on `P-01`..`P-08`, lock optional additive fields (`bbox_norm_1000`, `regulatory_code`, `quote_delta_eur`, `privacy_manifest`, `risk_priors`) in `docs/API.md` and `app/models.py` once so frontend and backend stay 1:1 aligned.
