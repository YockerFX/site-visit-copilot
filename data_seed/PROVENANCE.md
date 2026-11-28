# D3 Dataset Provenance, Licenses & Empirical-Bayes Transparency

This document records the exact origin, licensing terms, and statistical provenance labeling for every Tier-1 `D3` reference dataset loaded into ClickHouse and bundled into `data_seed/fallback_demo_plzs.json`.

---

## 1. Dataset Inventory & Licenses

| ClickHouse Table(s) | Upstream Source | License | Attribution / Notes |
|---|---|---|---|
| `ref_statutory_rules_de` (22 rules) | German federal technical standards & statutes: `TRGS 519`, `VDE-AR-N 4100`, `§14a EnWG`, `§9 EEG 2025`, `TA Laerm`, `DIN EN 378-1`, `DGUV 201-011`, `BEG EM / KfW 458` | Public statutory & normative reference metadata (original authored rule parameters & `gemini-decision-1` prompt templates) | Curated for Reonic Site Visit Copilot; zero copied proprietary norm text. |
| `ref_hp_acoustic_archetypes` (8 models) | Public manufacturer acoustic datasheets (Viessmann, Vaillant, Bosch, Stiebel Eltron, Buderus, Daikin, Wolf, NIBE) | Factual technical specification figures (`LwA` day/night dB(A), refrigerant class, electrical max kW) | Used strictly for deterministic TA Laerm acoustic margin screening (`DIN ISO 9613-2`). |
| `ref_plz_de` (~8,300 PLZs via `--download-geonames`, 30 priority PLZs built-in) | GeoNames Postal Code Dataset (`DE.zip`, `https://download.geonames.org/export/zip/DE.zip`) | **CC BY 4.0** (`https://creativecommons.org/licenses/by/4.0/`) | Attribution: *Data source: GeoNames (https://www.geonames.org/), licensed under CC BY 4.0.* Coordinates projected to INSPIRE `EPSG:3035` 1 km LAEA grid IDs (`CRS3035RES1000mN...E...`). |
| `ref_zensus2022_1km` (100% DE via `--download-zensus`, 30 priority PLZs built-in) | Statistische Aemter des Bundes und der Laender — **Zensus 2022** (`1km-Gitter`, Gebaeude nach Baujahr & Heizungsart) | **Datenlizenz Deutschland – Namensnennung – Version 2.0 (`dl-de/by-2-0`)** (`https://www.govdata.de/dl-de/by-2-0`) | Attribution: *Statistische Aemter des Bundes und der Laender, Deutschland, 2024 (Zensus 2022), dl-de/by-2-0.* Built-in demo PLZ cells are grounded in Destatis Zensus 2022 distributions. |
| `ref_era_building_priors` (10 era buckets) | IWU **TABULA / EPISCOPE** German Residential Building Typology | Public research typology parameters (`U_wall`, baseline `kWh/m2a`) + empirical German PV/HP retrofit priors | Exact 10 canonical era buckets (`pre_1919` through `2010_plus`) aligned 1:1 with Zensus 2022. |
| `ref_plz_mastr_context` & `ref_vnb_tab_profiles` (Top-18 German VNBs + Duesseldorf) | Bundesnetzagentur **Marktstammdatenregister (MaStR)** public JSON endpoint (`pageSize=5`, zero AGPL `open-mastr` dependency) & public DSO TAB 2023 guidelines | **Datenlizenz Deutschland – Namensnennung – Version 2.0 (`dl-de/by-2-0`)** | Attribution: *Bundesnetzagentur fuer Elektrizitaet, Gas, Telekommunikation, Post und Eisenbahnen (MaStR), dl-de/by-2-0.* Explicitly avoids AGPLv3 `open-mastr` and Google Maps / OSM ODbL dependencies. |

---

## 2. Explicitly Excluded Sources (Legal / Compliance Guardrails)

- **Google Maps / Solar API:** Excluded (ToS §3.2.3 prohibits caching derived building attributes).
- **`open-mastr` Python package:** Excluded (AGPLv3+ license contamination; replaced by direct zero-key BNetzA public JSON calls).
- **OpenStreetMap Overpass / LoD2 / ALKIS:** Excluded (`ODbL 1.0` share-alike risk and false prefill hazard).
- **ClickHouse `CREATE DICTIONARY`:** Excluded (0 dictionaries; all 7 reference tables are PK-sorted `MergeTree` tables for 100% Cloud + Docker + Aikido compatibility).

---

## 3. Honest Empirical-Bayes Provenance Labeling

Every probability surfaced by `ClickHouseStore` and `D3Engine` carries an explicit provenance label and never fabricates fake site-visit history:

1. **`zensus_prior_bootstrap` ($\alpha_0 = 10.0$ pseudo-observations):**
   - Baseline risk priors (`p_prior_meter_swap`, `p_prior_asbestos`, `p_prior_tnc`, etc.) derive strictly from `ref_era_building_priors` + `ref_zensus2022_1km` + `ref_vnb_tab_profiles`.
   - Before any live field visit confirms or rejects a flag in `(plz, era_bucket, rule_code)`, `live_verified_count = 0` and `provenance_label = "zensus_prior_bootstrap"`.
2. **`live_verified_visit` (append-only `visit_events` -> `mv_regional_risk_posterior`):**
   - Each consultant confirmation/rejection via `PATCH /api/visits/{id}/flags/{flag_id}` appends an immutable row to `visit_events` with `event_type = 'flag_confirmation'` and `provenance_type = 'live_verified_visit'`.
   - `mv_regional_risk_posterior` (`SummingMergeTree`) updates `live_confirmed_count` and `live_verified_count` instantaneously (`<2 ms`).
   - Posterior formula:
     $$\hat{p} = \frac{\alpha_0 \cdot p_0 + k_{\text{live}}}{\alpha_0 + n_{\text{live}}}, \quad \alpha_0 = 10.0$$
   - Example (Augsburg `86150`, era `1958_1968`, `VDE4100-APZ-RFZ`, $p_0 = 0.75$):
     - Before confirmation ($n_{\text{live}}=0$): $\hat{p} = 7.5 / 10.0 = \mathbf{75.0\%}$ (`zensus_prior_bootstrap`).
     - After 1 confirmed visit ($k_{\text{live}}=1, n_{\text{live}}=1$): $\hat{p} = 8.5 / 11.0 = \mathbf{77.3\%}$ (`live_verified_visit`).
3. **Zero False Prefills by Construction:**
   - `D3` priors compile dynamic `gemini-decision-1` verification questions and `D3InsightCard` hints; they **never** set `ItemView.status = "filled"` without observed `D2` evidence or explicit human input.
4. **Silent-by-Default Safety Guard:**
   - When `zensus_cell.share_2010_plus >= 0.70`, pre-visit clutter cards are suppressed (`silent_by_default = True`), while all `prior_activation_threshold == 0.0` safety photo checks (`TRGS519-*`, `VDE4100-WOOD-BAKELITE`, `VDE4100-SCREW-FUSE`, `VDE4100-OPENDOOR`, `DIN378-R290-SCHUTZBEREICH`) remain unconditionally active on uploaded photos.
