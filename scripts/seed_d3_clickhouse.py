"""Idempotent ClickHouse D3 schema DDL, Tier-1 dataset seeder, and offline fallback emitter.

Creates the 7 PK-sorted MergeTree reference tables (zero CREATE DICTIONARY),
operational flywheel/calibration/eval tables, and 3 live Materialized Views
(mv_regional_risk_posterior, mv_decision_calibration, mv_eval_leaderboard).

Always emits ``data_seed/fallback_demo_plzs.json`` (<150 KB) so
``InMemorySeedFallback`` provides 100% API parity offline.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import sys
import zipfile
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
FALLBACK_JSON_PATH = REPO_ROOT / "data_seed" / "fallback_demo_plzs.json"
ENV_PATH = REPO_ROOT / ".env"

ALPHA_PRIOR_DEFAULT = 10.0

ERA_BUCKETS: tuple[str, ...] = (
    "pre_1919",
    "1919_1948",
    "1949_1957",
    "1958_1968",
    "1969_1978",
    "1979_1983",
    "1984_1994",
    "1995_2001",
    "2002_2009",
    "2010_plus",
)

# ---------------------------------------------------------------------------
# Pure-Python WGS84 (lat, lon) -> INSPIRE EPSG:3035 1 km LAEA Grid ID
# ---------------------------------------------------------------------------

_GRS80_A = 6378137.0
_GRS80_F = 1.0 / 298.257222101
_GRS80_E2 = 2.0 * _GRS80_F - _GRS80_F * _GRS80_F
_GRS80_E = math.sqrt(_GRS80_E2)
_LAEA_LAT0 = math.radians(52.0)
_LAEA_LON0 = math.radians(10.0)
_LAEA_FE = 4321000.0
_LAEA_FN = 3210000.0


def _laea_q(phi: float) -> float:
    sin_phi = math.sin(phi)
    e_sin = _GRS80_E * sin_phi
    return (1.0 - _GRS80_E2) * (
        sin_phi / (1.0 - e_sin * e_sin)
        - (1.0 / (2.0 * _GRS80_E)) * math.log((1.0 - e_sin) / (1.0 + e_sin))
    )


_LAEA_QP = _laea_q(math.pi / 2.0)
_LAEA_Q0 = _laea_q(_LAEA_LAT0)
_LAEA_BETA0 = math.asin(_LAEA_Q0 / _LAEA_QP)
_LAEA_RQ = _GRS80_A * math.sqrt(_LAEA_QP / 2.0)
_LAEA_D = (
    _GRS80_A
    * (math.cos(_LAEA_LAT0) / math.sqrt(1.0 - _GRS80_E2 * math.sin(_LAEA_LAT0) ** 2))
    / (_LAEA_RQ * math.cos(_LAEA_BETA0))
)


def round_privacy_coord(val: float) -> float:
    """Round WGS84 coordinate to 3 decimals (~100 m privacy grid, zero PII)."""
    return round(float(val), 3)


def latlon_to_gitter_id_1km(lat: float, lon: float) -> str:
    """Convert WGS84 (lat, lon) degrees to Destatis Zensus 2022 1 km INSPIRE grid ID."""
    phi = math.radians(lat)
    lam = math.radians(lon)
    q = _laea_q(phi)
    beta = math.asin(max(-1.0, min(1.0, q / _LAEA_QP)))
    d_lam = lam - _LAEA_LON0

    denom = (
        1.0
        + math.sin(_LAEA_BETA0) * math.sin(beta)
        + math.cos(_LAEA_BETA0) * math.cos(beta) * math.cos(d_lam)
    )
    b_val = _LAEA_RQ * math.sqrt(2.0 / max(denom, 1e-12))
    easting = _LAEA_FE + b_val * _LAEA_D * math.cos(beta) * math.sin(d_lam)
    northing = _LAEA_FN + (b_val / _LAEA_D) * (
        math.cos(_LAEA_BETA0) * math.sin(beta)
        - math.sin(_LAEA_BETA0) * math.cos(beta) * math.cos(d_lam)
    )
    n_1km = math.floor(northing / 1000.0) * 1000
    e_1km = math.floor(easting / 1000.0) * 1000
    return f"CRS3035RES1000mN{n_1km}E{e_1km}"


# ---------------------------------------------------------------------------
# 1. ref_statutory_rules_de (22 Real German PV/HP Statutory Rules)
# ---------------------------------------------------------------------------


def build_statutory_rules() -> list[dict[str, Any]]:
    """Return the 22 binding German PV/HP statutory rules with decision-1 templates."""
    rules: list[dict[str, Any]] = [
        {
            "rule_code": "TRGS519-CORRUGATED",
            "rule_domain": "roof",
            "title_en": "Possible asbestos corrugated fibre-cement roof (TRGS 519)",
            "norm_ref": "TRGS 519 / GefStoffV Anh. II Nr. 1",
            "severity": "high",
            "prior_activation_threshold": 0.0,
            "cost_delta_eur_min": 8000,
            "cost_delta_eur_max": 25000,
            "delay_weeks_max": 12,
            "decision_q_id": "trgs519_corrugated_check",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Inspect the roof surface photo for grey weathered corrugated fibre-cement sheets "
                "(Eternit Welle) typical of pre-1993 asbestos roofing."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "Corrugated fibre-cement roofing sheets visible",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["roof.asbestos_suspect", "roof.covering_material"],
            "action_prompt_en": (
                "Stop PV mounting clearance and order certified TRGS 519 asbestos material test "
                "before roof work."
            ),
        },
        {
            "rule_code": "TRGS519-SLATE",
            "rule_domain": "roof",
            "title_en": "Possible asbestos artificial-slate roof shingles (TRGS 519)",
            "norm_ref": "TRGS 519 / GefStoffV Anh. II Nr. 1",
            "severity": "high",
            "prior_activation_threshold": 0.0,
            "cost_delta_eur_min": 10000,
            "cost_delta_eur_max": 28000,
            "delay_weeks_max": 12,
            "decision_q_id": "trgs519_artificial_slate_check",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Inspect the roof covering photo for flat fibre-cement artificial slate shingles "
                "(Kunstschiefer / Faserzementplatten) manufactured before 1993."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "Fibre-cement artificial slate shingles visible",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["roof.asbestos_suspect", "roof.tile_type"],
            "action_prompt_en": (
                "Verify roof year and commission laboratory asbestos check before drilling or "
                "replacing tiles."
            ),
        },
        {
            "rule_code": "VDE4100-WOOD-BAKELITE",
            "rule_domain": "electrical",
            "title_en": "Legacy wood or Bakelite meter board requires cabinet replacement",
            "norm_ref": "VDE-AR-N 4100 §7 / DIN VDE 0603",
            "severity": "high",
            "prior_activation_threshold": 0.0,
            "cost_delta_eur_min": 1800,
            "cost_delta_eur_max": 3500,
            "delay_weeks_max": 4,
            "decision_q_id": "vde4100_wood_bakelite_board",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Inspect the meter cabinet photo for a wooden backing board, dark brown/black "
                "Bakelite meter panel, or open non-finger-safe busbars."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "Legacy wooden or Bakelite meter board visible",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["meter_cabinet.replacement_needed", "meter_cabinet.board_type"],
            "action_prompt_en": (
                "Include full VDE-AR-N 4100 meter cabinet replacement (EUR 1.8k-3.5k) in the offer."
            ),
        },
        {
            "rule_code": "VDE4100-SCREW-FUSE",
            "rule_domain": "electrical",
            "title_en": "Diazed/Neozed screw fuses without SLS switch in meter cabinet",
            "norm_ref": "VDE-AR-N 4100 §7.4",
            "severity": "high",
            "prior_activation_threshold": 0.0,
            "cost_delta_eur_min": 1500,
            "cost_delta_eur_max": 3200,
            "delay_weeks_max": 3,
            "decision_q_id": "vde4100_screw_fuse_check",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Inspect the meter cabinet photo for porcelain Diazed/Neozed screw-in fuses "
                "or missing 3-pole SLS selective main circuit breaker below the meter."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "Screw fuses present or SLS breaker missing",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["meter_cabinet.replacement_needed", "meter_cabinet.sls_present"],
            "action_prompt_en": (
                "Plan meter cabinet retrofit or full replacement with 35A/50A SLS switch and "
                "Type 1+2 surge protection (SPD)."
            ),
        },
        {
            "rule_code": "VDE4100-OPENDOOR",
            "rule_domain": "electrical",
            "title_en": "Meter cabinet photographed with door closed or obstructed",
            "norm_ref": "VDE-AR-N 4100 / Reonic QA Gate",
            "severity": "medium",
            "prior_activation_threshold": 0.0,
            "cost_delta_eur_min": 0,
            "cost_delta_eur_max": 350,
            "delay_weeks_max": 1,
            "decision_q_id": "vde4100_cabinet_door_closed",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Check whether the meter cabinet door is closed or the cabinet interior is "
                "obscured so the meter field, lower connection space (NAR), and breakers "
                "cannot be inspected."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "true_description": (
                        "Meter cabinet door is closed or cabinet interior is obscured/illegible."
                    ),
                    "false_description": (
                        "Meter cabinet door is fully open and interior components are clearly visible."
                    ),
                    "criterion": "Meter cabinet door is closed or interior is obscured",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["meter_cabinet.photo_open_verified"],
            "action_prompt_en": (
                "Retake meter cabinet photo with the door fully open so NAR, SLS, and APZ fields "
                "are legible."
            ),
        },
        {
            "rule_code": "VDE4100-APZ-RFZ",
            "rule_domain": "electrical",
            "title_en": "Missing APZ/RfZ smart-meter communication compartment",
            "norm_ref": "VDE-AR-N 4100 §7.2 / TAB 2023",
            "severity": "high",
            "prior_activation_threshold": 0.25,
            "cost_delta_eur_min": 1400,
            "cost_delta_eur_max": 3000,
            "delay_weeks_max": 3,
            "decision_q_id": "vde4100_apz_rfz_space",
            "decision_q_type": "choice",
            "decision_q_instructions": (
                "Inspect the meter cabinet for a dedicated APZ/RfZ compartment (communication "
                "field for Smart Meter Gateway / control box) and free 3-point/eHZ meter slot."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "choices": [
                        "apz_present",
                        "apz_missing_retrofittable",
                        "replacement_required",
                        "not_visible",
                    ]
                }
            ),
            "target_canonical_keys": ["meter_cabinet.replacement_needed", "meter_cabinet.apz_status"],
            "action_prompt_en": (
                "Check VNB APZ strictness; quote new meter cabinet or external APZ enclosure if "
                "VNB enforces TAB 2023 strictly."
            ),
        },
        {
            "rule_code": "VDE4100-TNC",
            "rule_domain": "electrical",
            "title_en": "Legacy 4-wire TN-C / missing equipotential bonding (PEN split)",
            "norm_ref": "VDE-AR-N 4100 §6.2 / DIN VDE 0100-410",
            "severity": "high",
            "prior_activation_threshold": 0.20,
            "cost_delta_eur_min": 600,
            "cost_delta_eur_max": 2200,
            "delay_weeks_max": 2,
            "decision_q_id": "vde4100_tnc_earthing_check",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Check electrical room photos or transcript for legacy 4-wire TN-C mains feed "
                "or missing main equipotential bonding rail (Potentialausgleichsschiene / Erder)."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "Legacy TN-C wiring or missing earthing busbar suspected",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["electrical.earthing_upgrade_needed"],
            "action_prompt_en": (
                "Inspect PEN split at HAK and verify foundation earthing / Tiefenerder before "
                "PV and heat-pump commissioning."
            ),
        },
        {
            "rule_code": "VDE4100-FERRARIS",
            "rule_domain": "grid",
            "title_en": "Black analog Ferraris disc meter requires bidirectional meter swap",
            "norm_ref": "MsbG / VDE-AR-N 4100",
            "severity": "medium",
            "prior_activation_threshold": 0.15,
            "cost_delta_eur_min": 0,
            "cost_delta_eur_max": 250,
            "delay_weeks_max": 6,
            "decision_q_id": "vde4100_ferraris_meter_check",
            "decision_q_type": "choice",
            "decision_q_instructions": (
                "Identify the electricity meter type visible in the meter photo."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "choices": [
                        "ferraris_analog",
                        "modern_digital_1way",
                        "bidirectional_280",
                        "smart_meter_imsys",
                        "unclear",
                    ]
                }
            ),
            "target_canonical_keys": ["grid.meter_change_needed", "grid.meter_type"],
            "action_prompt_en": (
                "Flag 'Meter change needed = Yes' in VNB registration and request Zweirichtungszaehler "
                "(1.8.0 / 2.8.0) early."
            ),
        },
        {
            "rule_code": "ENWG14A-CONTROLLABLE",
            "rule_domain": "grid",
            "title_en": "Controllable consumption device >4.2 kW subject to §14a EnWG",
            "norm_ref": "§14a EnWG / BK6-22-300",
            "severity": "medium",
            "prior_activation_threshold": 0.10,
            "cost_delta_eur_min": 250,
            "cost_delta_eur_max": 900,
            "delay_weeks_max": 4,
            "decision_q_id": "enwg14a_control_interface",
            "decision_q_type": "choice",
            "decision_q_instructions": (
                "Determine whether the planned heat pump, battery, or wallbox exceeds 4.2 kW "
                "electrical draw and which VNB control interface (EEBUS vs Relay) is preferred."
            ),
            "decision_q_criteria_json": json.dumps(
                {"choices": ["eebus_digital", "relay_contact", "not_applicable"]}
            ),
            "target_canonical_keys": ["grid.enwg14a_module", "grid.control_box_connection"],
            "action_prompt_en": (
                "Configure §14a EnWG Module 1/2 and align control box connection (EEBUS vs Relay) "
                "with the local VNB TAB profile."
            ),
        },
        {
            "rule_code": "ENWG14A-MODUL2-METER",
            "rule_domain": "grid",
            "title_en": "§14a EnWG Module 2 requires a dedicated second meter slot",
            "norm_ref": "§14a EnWG Modul 2",
            "severity": "medium",
            "prior_activation_threshold": 0.20,
            "cost_delta_eur_min": 400,
            "cost_delta_eur_max": 1800,
            "delay_weeks_max": 4,
            "decision_q_id": "enwg14a_modul2_slot_check",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Check if a second free meter slot exists in the meter cabinet when the customer "
                "requests §14a EnWG Module 2 percentage grid-fee reduction."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "Free second meter slot available for Module 2 metering",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["grid.enwg14a_module", "meter_cabinet.free_slots"],
            "action_prompt_en": (
                "Recommend Module 1 flat discount if no second meter slot exists, or quote a "
                "2-field meter cabinet for Module 2."
            ),
        },
        {
            "rule_code": "EEG9-SOLARSPITZEN",
            "rule_domain": "grid",
            "title_en": "Solarspitzengesetz 60% feed-in cap / iMSys + control box requirement",
            "norm_ref": "§9 EEG 2025 (Solarspitzengesetz)",
            "severity": "low",
            "prior_activation_threshold": 0.10,
            "cost_delta_eur_min": 150,
            "cost_delta_eur_max": 600,
            "delay_weeks_max": 2,
            "decision_q_id": "eeg9_solarspitzen_ems",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Check whether PV system >2 kWp without iMSys + Steuerbox or paired with smart "
                "energy management (HEMS) requires a 60% active feed-in cap under §9 EEG 2025."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "HEMS / dynamic feed-in control required under §9 EEG",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["pv.smart_energy_management", "pv.desired_size_kwp"],
            "action_prompt_en": (
                "Enable inverter 60% active feed-in limit and prepare HEMS/EEBUS interface for "
                "iMSys + Steuerbox."
            ),
        },
        {
            "rule_code": "TALAERM-WR-35DB",
            "rule_domain": "hp_acoustic",
            "title_en": "TA Laerm purely residential (WR) night limit 35 dB(A) at neighbour window",
            "norm_ref": "TA Laerm Nr. 6.1 f) (WR: 35 dB(A) Nacht)",
            "severity": "high",
            "prior_activation_threshold": 0.15,
            "cost_delta_eur_min": 500,
            "cost_delta_eur_max": 2500,
            "delay_weeks_max": 3,
            "decision_q_id": "talaerm_wr_35db_distance",
            "decision_q_type": "choice",
            "decision_q_instructions": (
                "Estimate the distance from the planned outdoor heat-pump location to the nearest "
                "neighbouring residential building window."
            ),
            "decision_q_criteria_json": json.dumps(
                {"choices": ["lt_5m", "5_to_10m", "10_to_20m", "20_to_50m", "gt_50m"]}
            ),
            "target_canonical_keys": ["hp.distance_to_neighbour", "hp.outdoor_acoustic_risk"],
            "action_prompt_en": (
                "Run TA Laerm night calculation (35 dB(A) WR); select low-noise archetype <=45 dB(A) "
                "night mode or acoustic hood if distance <10 m."
            ),
        },
        {
            "rule_code": "TALAERM-WA-40DB",
            "rule_domain": "hp_acoustic",
            "title_en": "TA Laerm general residential (WA) night limit 40 dB(A) at neighbour window",
            "norm_ref": "TA Laerm Nr. 6.1 e) (WA: 40 dB(A) Nacht)",
            "severity": "medium",
            "prior_activation_threshold": 0.15,
            "cost_delta_eur_min": 300,
            "cost_delta_eur_max": 1800,
            "delay_weeks_max": 2,
            "decision_q_id": "talaerm_wa_40db_check",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Check outdoor unit placement photos for close (<5 m) boundary or window "
                "proximity risking >40 dB(A) night immission."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "Outdoor HP placement within 5m of neighbour window/boundary",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["hp.distance_to_neighbour", "hp.outdoor_location_notes"],
            "action_prompt_en": (
                "Document exact distance to neighbour window and activate silent-night schedule "
                "on the heat pump."
            ),
        },
        {
            "rule_code": "TALAERM-CORNER-REFLECT",
            "rule_domain": "hp_acoustic",
            "title_en": "Building corner or courtyard wall adds +3 to +6 dB(A) acoustic reflection",
            "norm_ref": "TA Laerm / DIN ISO 9613-2 (Raumwinkelmass K0)",
            "severity": "medium",
            "prior_activation_threshold": 0.20,
            "cost_delta_eur_min": 400,
            "cost_delta_eur_max": 1600,
            "delay_weeks_max": 2,
            "decision_q_id": "talaerm_corner_reflection",
            "decision_q_type": "choice",
            "decision_q_instructions": (
                "Inspect the outdoor HP location photo for sound-reflecting geometry: free-standing, "
                "against one facade (+3 dB), or inside an L-corner/courtyard (+6 dB)."
            ),
            "decision_q_criteria_json": json.dumps(
                {"choices": ["free_field_0db", "single_wall_3db", "corner_6db", "unclear"]}
            ),
            "target_canonical_keys": ["hp.outdoor_reflection_geometry"],
            "action_prompt_en": (
                "Avoid placing the outdoor HP unit inside a tight L-corner facing neighbour windows; "
                "add +6 dB reflection penalty in acoustic check."
            ),
        },
        {
            "rule_code": "DIN378-R290-SCHUTZBEREICH",
            "rule_domain": "hp_safety",
            "title_en": "R290 propane safety zone (Schutzbereich) near cellar shafts, windows, drains",
            "norm_ref": "DIN EN 378-1 / VDMA 24020-3 (R290)",
            "severity": "high",
            "prior_activation_threshold": 0.0,
            "cost_delta_eur_min": 300,
            "cost_delta_eur_max": 1500,
            "delay_weeks_max": 2,
            "decision_q_id": "din378_r290_schutzbereich",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Inspect the outdoor HP location photo for cellar light wells (Lichtschacht), "
                "openable windows, doors, drains, or ignition sources within 1 m of the proposed unit."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "Cellar shaft, low window, drain, or ignition source within R290 safety zone",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["hp.r290_safety_zone_violation", "hp.outdoor_location_notes"],
            "action_prompt_en": (
                "Relocate R290 monoblock outdoor unit >=1 m away from cellar shafts, openings, "
                "and property boundaries (or specify R32/R454C alternative)."
            ),
        },
        {
            "rule_code": "HAK-35A-CAPACITY",
            "rule_domain": "electrical",
            "title_en": "House connection fuse (HAK) <=35 A or illegible with HP + PV/Wallbox",
            "norm_ref": "VDE-AR-N 4100 / DIN 18015-1",
            "severity": "high",
            "prior_activation_threshold": 0.20,
            "cost_delta_eur_min": 800,
            "cost_delta_eur_max": 4500,
            "delay_weeks_max": 8,
            "decision_q_id": "hak_main_fuse_rating",
            "decision_q_type": "choice",
            "decision_q_instructions": (
                "Inspect the service connection box (HAK) photo to determine whether the main "
                "fuse rating is legible and <=35 A, 50 A, >=63 A, or unreadable."
            ),
            "decision_q_criteria_json": json.dumps(
                {"choices": ["le_35a", "50a", "ge_63a", "illegible_or_missing"]}
            ),
            "target_canonical_keys": ["electrical.hak_fuse_amps", "electrical.hak_photo_legible"],
            "action_prompt_en": (
                "Request VNB grid-capacity check (Netzanschlusspruefung) if HAK is <=35 A or "
                "verify fuse rating on site."
            ),
        },
        {
            "rule_code": "ROOF-BIBERSCHWANZ-SLATE",
            "rule_domain": "roof",
            "title_en": "Special roof covering (Biberschwanz / natural slate) adds mounting surcharge",
            "norm_ref": "ZVDH Fachregeln / Reonic Mounting Matrix",
            "severity": "medium",
            "prior_activation_threshold": 0.25,
            "cost_delta_eur_min": 1200,
            "cost_delta_eur_max": 3800,
            "delay_weeks_max": 2,
            "decision_q_id": "roof_tile_type_check",
            "decision_q_type": "choice",
            "decision_q_instructions": (
                "Classify the roof tile type visible in the roof close-up photo."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "choices": [
                        "beaver_tail",
                        "flat_tile",
                        "pantile",
                        "frankfurt_pan_tile",
                        "slate_or_other",
                    ]
                }
            ),
            "target_canonical_keys": ["roof.tile_type"],
            "action_prompt_en": (
                "Include +10-25% Blechziegel / Biberschwanz mounting hardware surcharge and verify "
                "spare tile stock."
            ),
        },
        {
            "rule_code": "SCAFFOLD-2M-DROP",
            "rule_domain": "scaffold",
            "title_en": "Scaffolding obstacle or street-permit requirement (>2 m fall height)",
            "norm_ref": "DGUV Information 201-011 / TRBS 2121",
            "severity": "medium",
            "prior_activation_threshold": 0.20,
            "cost_delta_eur_min": 800,
            "cost_delta_eur_max": 2800,
            "delay_weeks_max": 3,
            "decision_q_id": "scaffold_access_obstacle",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Inspect the building exterior/scaffolding area photo for conservatories, "
                "steep terrain slopes, carports, or public sidewalk encroachment."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "Conservatory, slope, or sidewalk obstacle blocks standard scaffolding",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["building.scaffolding_feasible", "building.scaffolding_notes"],
            "action_prompt_en": (
                "Budget bridging scaffold or municipal sidewalk permit (Sondernutzungserlaubnis) "
                "in PV offer."
            ),
        },
        {
            "rule_code": "HERITAGE-DENKMALSCHUTZ",
            "rule_domain": "building",
            "title_en": "Listed heritage building (Denkmalschutz) or ensemble protection",
            "norm_ref": "Landesdenkmalschutzgesetz / §2 EEG",
            "severity": "high",
            "prior_activation_threshold": 0.30,
            "cost_delta_eur_min": 500,
            "cost_delta_eur_max": 3000,
            "delay_weeks_max": 10,
            "decision_q_id": "building_heritage_listed",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Check transcript or facade evidence for listed heritage status (Denkmalschutz), "
                "historic half-timbering, or strict local design statute (Gestaltungssatzung)."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "Building listed under heritage or strict ensemble protection",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["building.is_listed_heritage"],
            "action_prompt_en": (
                "Obtain written heritage authority approval (Denkmalschutzrechtliche Erlaubnis) "
                "and check all-black / roof-integrated module requirements."
            ),
        },
        {
            "rule_code": "HOTWATER-NO-TANK",
            "rule_domain": "hp_hydraulics",
            "title_en": "No domestic hot-water tank present (combi boiler / instantaneous heater)",
            "norm_ref": "VDI 4645 / Reonic HP Hydraulics",
            "severity": "medium",
            "prior_activation_threshold": 0.20,
            "cost_delta_eur_min": 1400,
            "cost_delta_eur_max": 3200,
            "delay_weeks_max": 1,
            "decision_q_id": "hp_hotwater_tank_check",
            "decision_q_type": "choice",
            "decision_q_instructions": (
                "Check heating room photo and transcript for how domestic hot water is currently "
                "supplied."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "choices": [
                        "hot_water_storage_tank",
                        "instantaneous_water_heater",
                        "both",
                        "unclear",
                    ]
                }
            ),
            "target_canonical_keys": ["hp.hot_water_supply_types"],
            "action_prompt_en": (
                "Include a 200-300 L heat-pump domestic hot water cylinder and confirm floor space "
                "in the utility room."
            ),
        },
        {
            "rule_code": "KFW458-UMFELD",
            "rule_domain": "subsidy",
            "title_en": "KfW 458 Heating Subsidy eligibility & Umfeldmassnahmen documentation",
            "norm_ref": "BEG EM / KfW Programm 458",
            "severity": "low",
            "prior_activation_threshold": 0.25,
            "cost_delta_eur_min": -15000,
            "cost_delta_eur_max": -9000,
            "delay_weeks_max": 2,
            "decision_q_id": "kfw458_oil_gas_replacement",
            "decision_q_type": "choice",
            "decision_q_instructions": (
                "Identify the existing fossil heating generator (oil boiler, gas >20y, night "
                "storage, etc.) to assess KfW 458 Klimageschwindigkeitsbonus eligibility."
            ),
            "decision_q_criteria_json": json.dumps(
                {"choices": ["oil_boiler", "gas_boiler", "electric_direct", "district_or_other"]}
            ),
            "target_canonical_keys": ["hp.current_heating_fuel", "hp.current_heating_year"],
            "action_prompt_en": (
                "Capture clear heating nameplate photo and owner-occupancy status to lock in "
                "30-70% KfW 458 grant including Umfeldmassnahmen."
            ),
        },
        {
            "rule_code": "PASSAGE-CELLAR-STAIRS",
            "rule_domain": "hp_hydraulics",
            "title_en": "Narrow or steep cellar passage risks indoor HP unit / tank delivery",
            "norm_ref": "Reonic HP Indoor Feasibility",
            "severity": "medium",
            "prior_activation_threshold": 0.20,
            "cost_delta_eur_min": 400,
            "cost_delta_eur_max": 1800,
            "delay_weeks_max": 2,
            "decision_q_id": "hp_indoor_passage_clearance",
            "decision_q_type": "noul",
            "decision_q_instructions": (
                "Check indoor feasibility photos or notes for narrow doors (<80 cm), low ceiling "
                "clearance (<195 cm), or tight 90-degree cellar stairs."
            ),
            "decision_q_criteria_json": json.dumps(
                {
                    "criterion": "Passage width <80 cm, height <195 cm, or tight staircase turn",
                    "positive_label": "yes",
                    "negative_label": "no",
                }
            ),
            "target_canonical_keys": ["hp.narrowest_passage_dimensions"],
            "action_prompt_en": (
                "Record exact width x height of the narrowest doorway/stairway and choose a split "
                "or compact-footprint indoor tank if <80 cm."
            ),
        },
    ]

    for rule in rules:
        if len(rule["decision_q_id"]) > 64:
            msg = f"decision_q_id exceeds 64 chars: {rule['decision_q_id']}"
            raise ValueError(msg)
    return rules


# ---------------------------------------------------------------------------
# 2. ref_hp_acoustic_archetypes (8 Flagship German Heat Pumps)
# ---------------------------------------------------------------------------


def build_hp_acoustic_archetypes() -> list[dict[str, Any]]:
    """Return 8 flagship German air-to-water heat pump acoustic archetypes."""
    return [
        {
            "archetype_id": "viessmann_vitocal_250a",
            "manufacturer": "Viessmann",
            "model_name": "Vitocal 250-A",
            "lwa_day_db": 54.0,
            "lwa_night_db": 48.0,
            "refrigerant": "R290",
            "elec_max_kw": 4.2,
            "thermal_nominal_kw": 10.0,
        },
        {
            "archetype_id": "vaillant_arotherm_plus",
            "manufacturer": "Vaillant",
            "model_name": "aroTHERM plus",
            "lwa_day_db": 54.0,
            "lwa_night_db": 46.0,
            "refrigerant": "R290",
            "elec_max_kw": 4.3,
            "thermal_nominal_kw": 10.5,
        },
        {
            "archetype_id": "bosch_compress_6800i_aw",
            "manufacturer": "Bosch",
            "model_name": "Compress 6800i AW",
            "lwa_day_db": 53.0,
            "lwa_night_db": 45.0,
            "refrigerant": "R290",
            "elec_max_kw": 4.1,
            "thermal_nominal_kw": 10.0,
        },
        {
            "archetype_id": "stiebel_eltron_wpl_a",
            "manufacturer": "Stiebel Eltron",
            "model_name": "WPL-A",
            "lwa_day_db": 52.0,
            "lwa_night_db": 47.0,
            "refrigerant": "R454C",
            "elec_max_kw": 4.5,
            "thermal_nominal_kw": 11.0,
        },
        {
            "archetype_id": "buderus_logatherm_wlw186i",
            "manufacturer": "Buderus",
            "model_name": "Logatherm WLW186i",
            "lwa_day_db": 53.0,
            "lwa_night_db": 45.0,
            "refrigerant": "R290",
            "elec_max_kw": 4.1,
            "thermal_nominal_kw": 10.0,
        },
        {
            "archetype_id": "daikin_altherma_3_h_ht",
            "manufacturer": "Daikin",
            "model_name": "Altherma 3 H HT",
            "lwa_day_db": 54.0,
            "lwa_night_db": 49.0,
            "refrigerant": "R32",
            "elec_max_kw": 4.8,
            "thermal_nominal_kw": 14.0,
        },
        {
            "archetype_id": "wolf_cha_07",
            "manufacturer": "Wolf",
            "model_name": "CHA-07",
            "lwa_day_db": 52.0,
            "lwa_night_db": 44.0,
            "refrigerant": "R290",
            "elec_max_kw": 4.0,
            "thermal_nominal_kw": 7.0,
        },
        {
            "archetype_id": "nibe_s2125",
            "manufacturer": "NIBE",
            "model_name": "S2125",
            "lwa_day_db": 51.0,
            "lwa_night_db": 45.0,
            "refrigerant": "R290",
            "elec_max_kw": 4.4,
            "thermal_nominal_kw": 8.0,
        },
    ]


# ---------------------------------------------------------------------------
# 3. ref_era_building_priors (10 Exact TABULA / Zensus 2022 Era Buckets)
# ---------------------------------------------------------------------------


def build_era_building_priors() -> list[dict[str, Any]]:
    """Return 10 TABULA/Zensus 2022 German building era priors."""
    return [
        {
            "era_bucket": "pre_1919",
            "u_wall": 1.70,
            "baseline_kwh_m2a": 220.0,
            "p_prior_meter_swap": 0.80,
            "p_prior_asbestos": 0.28,
            "p_prior_tnc": 0.55,
            "layout_hint": (
                "Historic masonry/timber construction; check heritage listing, steep cellar "
                "stairs, and historic electrical risers."
            ),
        },
        {
            "era_bucket": "1919_1948",
            "u_wall": 1.60,
            "baseline_kwh_m2a": 205.0,
            "p_prior_meter_swap": 0.78,
            "p_prior_asbestos": 0.35,
            "p_prior_tnc": 0.52,
            "layout_hint": (
                "Interwar brick or timber-frame house; frequent post-war roof retrofits and "
                "small utility niches."
            ),
        },
        {
            "era_bucket": "1949_1957",
            "u_wall": 1.45,
            "baseline_kwh_m2a": 195.0,
            "p_prior_meter_swap": 0.76,
            "p_prior_asbestos": 0.48,
            "p_prior_tnc": 0.50,
            "layout_hint": (
                "Post-war reconstruction stock; high Bakelite/screw-fuse prevalence and "
                "uninsulated cavity/hollow-block masonry."
            ),
        },
        {
            "era_bucket": "1958_1968",
            "u_wall": 1.25,
            "baseline_kwh_m2a": 180.0,
            "p_prior_meter_swap": 0.75,
            "p_prior_asbestos": 0.58,
            "p_prior_tnc": 0.45,
            "layout_hint": (
                "Wirtschaftswunder era; peak Eternit corrugated/artificial slate risk and "
                "pre-VDE-AR-N 4100 meter cabinets (75.0% baseline swap prior)."
            ),
        },
        {
            "era_bucket": "1969_1978",
            "u_wall": 1.00,
            "baseline_kwh_m2a": 165.0,
            "p_prior_meter_swap": 0.68,
            "p_prior_asbestos": 0.52,
            "p_prior_tnc": 0.32,
            "layout_hint": (
                "1970s oil-boiler era; large basement boiler rooms suitable for HP tanks, "
                "frequent asbestos-cement roofs and 35 A HAKs."
            ),
        },
        {
            "era_bucket": "1979_1983",
            "u_wall": 0.80,
            "baseline_kwh_m2a": 145.0,
            "p_prior_meter_swap": 0.55,
            "p_prior_asbestos": 0.38,
            "p_prior_tnc": 0.18,
            "layout_hint": (
                "First WSchV 1977 insulation standard; moderate meter cabinet upgrade need "
                "(missing APZ/SLS) and early concrete roof tiles."
            ),
        },
        {
            "era_bucket": "1984_1994",
            "u_wall": 0.60,
            "baseline_kwh_m2a": 125.0,
            "p_prior_meter_swap": 0.42,
            "p_prior_asbestos": 0.22,
            "p_prior_tnc": 0.08,
            "layout_hint": (
                "WSchV 1984 era; asbestos phased out by 1993, TN-S earthing common, check "
                "APZ/RfZ and SLS retrofit space."
            ),
        },
        {
            "era_bucket": "1995_2001",
            "u_wall": 0.42,
            "baseline_kwh_m2a": 95.0,
            "p_prior_meter_swap": 0.25,
            "p_prior_asbestos": 0.03,
            "p_prior_tnc": 0.03,
            "layout_hint": (
                "WSchV 1995 standard; asbestos-free construction, often low-temperature radiators "
                "or partial underfloor heating."
            ),
        },
        {
            "era_bucket": "2002_2009",
            "u_wall": 0.30,
            "baseline_kwh_m2a": 75.0,
            "p_prior_meter_swap": 0.14,
            "p_prior_asbestos": 0.01,
            "p_prior_tnc": 0.01,
            "layout_hint": (
                "EnEV 2002/2007 era; modern meter enclosures typically retrofittable, good "
                "heat-pump flow-temperature readiness."
            ),
        },
        {
            "era_bucket": "2010_plus",
            "u_wall": 0.20,
            "baseline_kwh_m2a": 48.0,
            "p_prior_meter_swap": 0.06,
            "p_prior_asbestos": 0.005,
            "p_prior_tnc": 0.005,
            "layout_hint": (
                "EnEV 2009 / GEG modern stock; Silent-by-Default pre-visit filtering applies "
                "when neighborhood share_2010_plus >= 0.70 (safety photo checks remain active)."
            ),
        },
    ]


# ---------------------------------------------------------------------------
# 4. ref_vnb_tab_profiles (Top-18 German VNBs + Duesseldorf)
# ---------------------------------------------------------------------------


def build_vnb_tab_profiles() -> list[dict[str, Any]]:
    """Return Top-18 German distribution system operator (VNB) TAB profiles."""
    return [
        {
            "vnb_mastr_id": "SNB935578300972",
            "vnb_name": "swa Netze",
            "tab_edition": "TAB-2023-BY",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 145.0,
            "notes": "Augsburg municipal grid (Reonic HQ); enforces VDE-AR-N 4100 APZ & EEBUS.",
        },
        {
            "vnb_mastr_id": "SNB983952647849",
            "vnb_name": "LEW Verteilnetz",
            "tab_edition": "TAB-2023-BY",
            "preferred_control_box": "BOTH",
            "apz_strictness": "moderate",
            "sls_default_amps": 35,
            "modul1_discount_eur": 152.0,
            "notes": "Swabia / Friedberg region; accepts EEBUS or relay contact under §14a EnWG.",
        },
        {
            "vnb_mastr_id": "SNB902975852968",
            "vnb_name": "Stromnetz Berlin",
            "tab_edition": "TAB-2023-BE",
            "preferred_control_box": "RELAY",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 138.0,
            "notes": "Berlin DSO; strict APZ/RfZ rules on legacy Altbau cabinets, relay fallback.",
        },
        {
            "vnb_mastr_id": "SNB979886730287",
            "vnb_name": "SWM Infrastruktur",
            "tab_edition": "TAB-2023-BY",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 148.0,
            "notes": "Munich municipal grid; strict TAB 2023 and digital EEBUS control preference.",
        },
        {
            "vnb_mastr_id": "SNB938221265008",
            "vnb_name": "Bayernwerk Netz",
            "tab_edition": "TAB-2023-BY",
            "preferred_control_box": "BOTH",
            "apz_strictness": "moderate",
            "sls_default_amps": 35,
            "modul1_discount_eur": 158.0,
            "notes": "Major Bavarian rural/suburban DSO; pragmatic retrofit guidance for APZ.",
        },
        {
            "vnb_mastr_id": "SNB982046657236",
            "vnb_name": "Westnetz",
            "tab_edition": "TAB-2023-NRW",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "moderate",
            "sls_default_amps": 35,
            "modul1_discount_eur": 162.0,
            "notes": "NRW/RLP regional DSO; supports EEBUS HEMS dimming with 50 A option on request.",
        },
        {
            "vnb_mastr_id": "SNB911191390456",
            "vnb_name": "Netze BW",
            "tab_edition": "TAB-2023-BW",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 154.0,
            "notes": "Baden-Wuerttemberg largest DSO; strong iMSys + EEBUS rollout.",
        },
        {
            "vnb_mastr_id": "SNB955806224735",
            "vnb_name": "E.DIS",
            "tab_edition": "TAB-2023-BB",
            "preferred_control_box": "BOTH",
            "apz_strictness": "moderate",
            "sls_default_amps": 35,
            "modul1_discount_eur": 169.0,
            "notes": "Brandenburg / MV grid; high Modul 1 discount due to regional grid fee level.",
        },
        {
            "vnb_mastr_id": "SNB943640284928",
            "vnb_name": "Avacon",
            "tab_edition": "TAB-2023-NI",
            "preferred_control_box": "BOTH",
            "apz_strictness": "moderate",
            "sls_default_amps": 35,
            "modul1_discount_eur": 160.0,
            "notes": "Lower Saxony / Saxony-Anhalt DSO; accepts both EEBUS and relay.",
        },
        {
            "vnb_mastr_id": "SNB991021249123",
            "vnb_name": "MITNETZ STROM",
            "tab_edition": "TAB-2023-SN",
            "preferred_control_box": "RELAY",
            "apz_strictness": "moderate",
            "sls_default_amps": 35,
            "modul1_discount_eur": 166.0,
            "notes": "Central Germany DSO (Saxony/Brandenburg/Thuringia); relay default for HP.",
        },
        {
            "vnb_mastr_id": "SNB974308339205",
            "vnb_name": "Syna",
            "tab_edition": "TAB-2023-HE",
            "preferred_control_box": "BOTH",
            "apz_strictness": "moderate",
            "sls_default_amps": 35,
            "modul1_discount_eur": 151.0,
            "notes": "Hesse / RLP / BW regional DSO.",
        },
        {
            "vnb_mastr_id": "SNB978436910324",
            "vnb_name": "RheinNetz",
            "tab_edition": "TAB-2023-NRW",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 144.0,
            "notes": "Cologne / Rhineland municipal grid; strict meter cabinet clearance checks.",
        },
        {
            "vnb_mastr_id": "SNB958756290328",
            "vnb_name": "Stromnetz Hamburg",
            "tab_edition": "TAB-2023-HH",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 149.0,
            "notes": "Hamburg municipal grid; EEBUS preferred for §14a controllable loads.",
        },
        {
            "vnb_mastr_id": "SNB928549203481",
            "vnb_name": "N-ERGIE Netz",
            "tab_edition": "TAB-2023-BY",
            "preferred_control_box": "BOTH",
            "apz_strictness": "moderate",
            "sls_default_amps": 35,
            "modul1_discount_eur": 150.0,
            "notes": "Nuremberg / Franconia regional DSO.",
        },
        {
            "vnb_mastr_id": "SNB965742910428",
            "vnb_name": "Mainova/NRM",
            "tab_edition": "TAB-2023-HE",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 142.0,
            "notes": "Frankfurt am Main (NRM Netzdienste Rhein-Main) municipal grid.",
        },
        {
            "vnb_mastr_id": "SNB912857492014",
            "vnb_name": "Stuttgart Netze",
            "tab_edition": "TAB-2023-BW",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 146.0,
            "notes": "Stuttgart municipal DSO; strict TAB 2023 APZ requirements.",
        },
        {
            "vnb_mastr_id": "SNB948271649203",
            "vnb_name": "wesernetz",
            "tab_edition": "TAB-2023-HB",
            "preferred_control_box": "BOTH",
            "apz_strictness": "moderate",
            "sls_default_amps": 35,
            "modul1_discount_eur": 147.0,
            "notes": "Bremen / Bremerhaven DSO.",
        },
        {
            "vnb_mastr_id": "SNB926471829304",
            "vnb_name": "Netzgesellschaft Duesseldorf",
            "tab_edition": "TAB-2023-NRW",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 143.0,
            "notes": "Duesseldorf municipal grid; strict VDE-AR-N 4100 cabinet compliance.",
        },
        {
            "vnb_mastr_id": "SNB986531940215",
            "vnb_name": "enercity Netz",
            "tab_edition": "TAB-2023-NI",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 146.0,
            "notes": "Hannover municipal DSO (enercity Netz GmbH); strict TAB 2023 APZ/EEBUS.",
        },
        {
            "vnb_mastr_id": "SNB938712490163",
            "vnb_name": "DONETZ",
            "tab_edition": "TAB-2023-NRW",
            "preferred_control_box": "BOTH",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 155.0,
            "notes": "Dortmund municipal DSO (Dortmunder Netz GmbH / DONETZ).",
        },
        {
            "vnb_mastr_id": "SNB919482736512",
            "vnb_name": "SachsenNetze",
            "tab_edition": "TAB-2023-SN",
            "preferred_control_box": "BOTH",
            "apz_strictness": "moderate",
            "sls_default_amps": 35,
            "modul1_discount_eur": 161.0,
            "notes": "Dresden and eastern Saxony DSO (SachsenNetze GmbH).",
        },
        {
            "vnb_mastr_id": "SNB947281936405",
            "vnb_name": "Netz Leipzig",
            "tab_edition": "TAB-2023-SN",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 159.0,
            "notes": "Leipzig municipal DSO (Netz Leipzig GmbH); strict TAB 2023 APZ checks.",
        },
        {
            "vnb_mastr_id": "SNB961482937504",
            "vnb_name": "MVV Netze",
            "tab_edition": "TAB-2023-BW",
            "preferred_control_box": "EEBUS",
            "apz_strictness": "strict",
            "sls_default_amps": 35,
            "modul1_discount_eur": 149.0,
            "notes": "Mannheim municipal DSO (MVV Netze GmbH); enforces TAB 2023 APZ & EEBUS.",
        },
    ]


# ---------------------------------------------------------------------------
# 5. Built-In Priority PLZs, Zensus 2022 1 km Profiles, and MaStR Context
# ---------------------------------------------------------------------------

# Compact specification per priority PLZ:
# (plz, city, bundesland, lat, lon, dominant_era, era_weights_dict,
#  building_count, share_gas, share_oil, share_hp, share_district, share_sfh,
#  vnb_mastr_id, vnb_name, pv_count, balcony_count, battery_count, pv_kwp)
_PRIORITY_PLZ_SPECS: list[tuple[Any, ...]] = [
    (
        "86150", "Augsburg", "Bayern", 48.3705, 10.8978, "1958_1968",
        {"pre_1919": 0.14, "1919_1948": 0.11, "1949_1957": 0.15, "1958_1968": 0.28,
         "1969_1978": 0.14, "1979_1983": 0.05, "1984_1994": 0.05, "1995_2001": 0.03,
         "2002_2009": 0.02, "2010_plus": 0.03},
        1420, 0.56, 0.12, 0.04, 0.24, 0.34,
        "SNB935578300972", "swa Netze", 312, 184, 148, 3420.5,
    ),
    (
        "86159", "Augsburg", "Bayern", 48.3489, 10.9012, "1969_1978",
        {"pre_1919": 0.05, "1919_1948": 0.08, "1949_1957": 0.11, "1958_1968": 0.21,
         "1969_1978": 0.24, "1979_1983": 0.09, "1984_1994": 0.08, "1995_2001": 0.05,
         "2002_2009": 0.04, "2010_plus": 0.05},
        1180, 0.58, 0.14, 0.05, 0.19, 0.48,
        "SNB935578300972", "swa Netze", 425, 210, 218, 4890.0,
    ),
    (
        "86161", "Augsburg", "Bayern", 48.3522, 10.9225, "1969_1978",
        {"pre_1919": 0.04, "1919_1948": 0.06, "1949_1957": 0.09, "1958_1968": 0.18,
         "1969_1978": 0.22, "1979_1983": 0.10, "1984_1994": 0.11, "1995_2001": 0.07,
         "2002_2009": 0.06, "2010_plus": 0.07},
        980, 0.54, 0.16, 0.06, 0.20, 0.52,
        "SNB935578300972", "swa Netze", 390, 175, 195, 4410.0,
    ),
    (
        "86179", "Augsburg", "Bayern", 48.3168, 10.9035, "1979_1983",
        {"pre_1919": 0.03, "1919_1948": 0.05, "1949_1957": 0.08, "1958_1968": 0.15,
         "1969_1978": 0.19, "1979_1983": 0.20, "1984_1994": 0.13, "1995_2001": 0.07,
         "2002_2009": 0.05, "2010_plus": 0.05},
        1340, 0.60, 0.18, 0.07, 0.11, 0.68,
        "SNB935578300972", "swa Netze", 615, 240, 342, 6920.0,
    ),
    (
        "86316", "Friedberg", "Bayern", 48.3568, 10.9806, "1969_1978",
        {"pre_1919": 0.06, "1919_1948": 0.05, "1949_1957": 0.08, "1958_1968": 0.16,
         "1969_1978": 0.23, "1979_1983": 0.11, "1984_1994": 0.12, "1995_2001": 0.08,
         "2002_2009": 0.06, "2010_plus": 0.05},
        1650, 0.51, 0.27, 0.09, 0.07, 0.76,
        "SNB983952647849", "LEW Verteilnetz", 1120, 310, 680, 14250.0,
    ),
    (
        "86356", "Neusaess", "Bayern", 48.3991, 10.8358, "1969_1978",
        {"pre_1919": 0.03, "1919_1948": 0.04, "1949_1957": 0.07, "1958_1968": 0.17,
         "1969_1978": 0.24, "1979_1983": 0.12, "1984_1994": 0.13, "1995_2001": 0.09,
         "2002_2009": 0.06, "2010_plus": 0.05},
        1490, 0.53, 0.24, 0.09, 0.08, 0.78,
        "SNB983952647849", "LEW Verteilnetz", 980, 265, 590, 12180.0,
    ),
    (
        "10115", "Berlin", "Berlin", 52.5323, 13.3846, "pre_1919",
        {"pre_1919": 0.42, "1919_1948": 0.09, "1949_1957": 0.07, "1958_1968": 0.11,
         "1969_1978": 0.08, "1979_1983": 0.04, "1984_1994": 0.05, "1995_2001": 0.05,
         "2002_2009": 0.04, "2010_plus": 0.05},
        1860, 0.28, 0.04, 0.02, 0.62, 0.08,
        "SNB902975852968", "Stromnetz Berlin", 142, 410, 58, 1680.0,
    ),
    (
        "10178", "Berlin", "Berlin", 52.5219, 13.4132, "1958_1968",
        {"pre_1919": 0.18, "1919_1948": 0.06, "1949_1957": 0.10, "1958_1968": 0.27,
         "1969_1978": 0.15, "1979_1983": 0.05, "1984_1994": 0.04, "1995_2001": 0.05,
         "2002_2009": 0.04, "2010_plus": 0.06},
        1520, 0.22, 0.03, 0.02, 0.69, 0.06,
        "SNB902975852968", "Stromnetz Berlin", 118, 365, 44, 1410.0,
    ),
    (
        "10557", "Berlin", "Berlin", 52.5286, 13.3688, "2010_plus",
        {"pre_1919": 0.05, "1919_1948": 0.02, "1949_1957": 0.02, "1958_1968": 0.03,
         "1969_1978": 0.03, "1979_1983": 0.02, "1984_1994": 0.02, "1995_2001": 0.02,
         "2002_2009": 0.03, "2010_plus": 0.76},
        620, 0.12, 0.01, 0.18, 0.66, 0.10,
        "SNB902975852968", "Stromnetz Berlin", 96, 220, 42, 1350.0,
    ),
    (
        "12045", "Berlin", "Berlin", 52.4812, 13.4384, "pre_1919",
        {"pre_1919": 0.51, "1919_1948": 0.11, "1949_1957": 0.08, "1958_1968": 0.10,
         "1969_1978": 0.06, "1979_1983": 0.03, "1984_1994": 0.04, "1995_2001": 0.03,
         "2002_2009": 0.02, "2010_plus": 0.02},
        1790, 0.58, 0.05, 0.02, 0.31, 0.09,
        "SNB902975852968", "Stromnetz Berlin", 134, 520, 49, 1520.0,
    ),
    (
        "14467", "Potsdam", "Brandenburg", 52.4009, 13.0591, "pre_1919",
        {"pre_1919": 0.36, "1919_1948": 0.12, "1949_1957": 0.06, "1958_1968": 0.08,
         "1969_1978": 0.09, "1979_1983": 0.04, "1984_1994": 0.05, "1995_2001": 0.07,
         "2002_2009": 0.06, "2010_plus": 0.07},
        1120, 0.34, 0.06, 0.05, 0.51, 0.32,
        "SNB955806224735", "E.DIS", 285, 290, 140, 3290.0,
    ),
    (
        "80331", "Muenchen", "Bayern", 48.1372, 11.5755, "pre_1919",
        {"pre_1919": 0.34, "1919_1948": 0.10, "1949_1957": 0.14, "1958_1968": 0.16,
         "1969_1978": 0.09, "1979_1983": 0.04, "1984_1994": 0.04, "1995_2001": 0.03,
         "2002_2009": 0.03, "2010_plus": 0.03},
        1310, 0.32, 0.06, 0.03, 0.55, 0.12,
        "SNB979886730287", "SWM Infrastruktur", 178, 290, 74, 2140.0,
    ),
    (
        "81675", "Muenchen", "Bayern", 48.1456, 11.6038, "1958_1968",
        {"pre_1919": 0.22, "1919_1948": 0.12, "1949_1957": 0.14, "1958_1968": 0.23,
         "1969_1978": 0.11, "1979_1983": 0.04, "1984_1994": 0.05, "1995_2001": 0.03,
         "2002_2009": 0.03, "2010_plus": 0.03},
        1240, 0.38, 0.08, 0.04, 0.46, 0.26,
        "SNB979886730287", "SWM Infrastruktur", 264, 340, 128, 3050.0,
    ),
    (
        "81829", "Muenchen", "Bayern", 48.1355, 11.6948, "2010_plus",
        {"pre_1919": 0.01, "1919_1948": 0.01, "1949_1957": 0.01, "1958_1968": 0.02,
         "1969_1978": 0.02, "1979_1983": 0.01, "1984_1994": 0.02, "1995_2001": 0.04,
         "2002_2009": 0.08, "2010_plus": 0.78},
        840, 0.14, 0.01, 0.22, 0.60, 0.38,
        "SNB979886730287", "SWM Infrastruktur", 412, 260, 235, 5120.0,
    ),
    (
        "93047", "Regensburg", "Bayern", 49.0195, 12.0975, "pre_1919",
        {"pre_1919": 0.44, "1919_1948": 0.10, "1949_1957": 0.09, "1958_1968": 0.12,
         "1969_1978": 0.09, "1979_1983": 0.04, "1984_1994": 0.04, "1995_2001": 0.03,
         "2002_2009": 0.02, "2010_plus": 0.03},
        1060, 0.62, 0.14, 0.04, 0.15, 0.36,
        "SNB938221265008", "Bayernwerk Netz", 340, 195, 175, 4120.0,
    ),
    (
        "90402", "Nuernberg", "Bayern", 49.4508, 11.0775, "1949_1957",
        {"pre_1919": 0.14, "1919_1948": 0.10, "1949_1957": 0.26, "1958_1968": 0.22,
         "1969_1978": 0.11, "1979_1983": 0.04, "1984_1994": 0.04, "1995_2001": 0.03,
         "2002_2009": 0.03, "2010_plus": 0.03},
        1390, 0.51, 0.09, 0.04, 0.32, 0.24,
        "SNB928549203481", "N-ERGIE Netz", 288, 260, 134, 3380.0,
    ),
    (
        "20095", "Hamburg", "Hamburg", 53.5503, 9.9979, "1949_1957",
        {"pre_1919": 0.20, "1919_1948": 0.13, "1949_1957": 0.22, "1958_1968": 0.17,
         "1969_1978": 0.09, "1979_1983": 0.04, "1984_1994": 0.04, "1995_2001": 0.03,
         "2002_2009": 0.03, "2010_plus": 0.05},
        1180, 0.40, 0.05, 0.03, 0.48, 0.16,
        "SNB958756290328", "Stromnetz Hamburg", 165, 310, 76, 1980.0,
    ),
    (
        "28195", "Bremen", "Bremen", 53.0793, 8.8017, "1958_1968",
        {"pre_1919": 0.19, "1919_1948": 0.14, "1949_1957": 0.18, "1958_1968": 0.21,
         "1969_1978": 0.10, "1979_1983": 0.04, "1984_1994": 0.04, "1995_2001": 0.03,
         "2002_2009": 0.03, "2010_plus": 0.04},
        1210, 0.64, 0.06, 0.04, 0.22, 0.42,
        "SNB948271649203", "wesernetz", 274, 245, 138, 3190.0,
    ),
    (
        "30159", "Hannover", "Niedersachsen", 52.3745, 9.7386, "1958_1968",
        {"pre_1919": 0.15, "1919_1948": 0.11, "1949_1957": 0.19, "1958_1968": 0.24,
         "1969_1978": 0.12, "1979_1983": 0.04, "1984_1994": 0.04, "1995_2001": 0.04,
         "2002_2009": 0.03, "2010_plus": 0.04},
        1320, 0.56, 0.06, 0.04, 0.30, 0.28,
        "SNB986531940215", "enercity Netz", 242, 280, 118, 2860.0,
    ),
    (
        "40210", "Duesseldorf", "Nordrhein-Westfalen", 51.2217, 6.7825, "1958_1968",
        {"pre_1919": 0.17, "1919_1948": 0.10, "1949_1957": 0.18, "1958_1968": 0.25,
         "1969_1978": 0.11, "1979_1983": 0.04, "1984_1994": 0.05, "1995_2001": 0.03,
         "2002_2009": 0.03, "2010_plus": 0.04},
        1480, 0.62, 0.07, 0.03, 0.24, 0.18,
        "SNB926471829304", "Netzgesellschaft Duesseldorf", 210, 350, 98, 2490.0,
    ),
    (
        "44135", "Dortmund", "Nordrhein-Westfalen", 51.5142, 7.4653, "1958_1968",
        {"pre_1919": 0.14, "1919_1948": 0.12, "1949_1957": 0.20, "1958_1968": 0.26,
         "1969_1978": 0.11, "1979_1983": 0.04, "1984_1994": 0.04, "1995_2001": 0.03,
         "2002_2009": 0.03, "2010_plus": 0.03},
        1540, 0.65, 0.08, 0.04, 0.19, 0.30,
        "SNB938712490163", "DONETZ", 318, 390, 165, 3720.0,
    ),
    (
        "45127", "Essen", "Nordrhein-Westfalen", 51.4566, 7.0123, "1958_1968",
        {"pre_1919": 0.12, "1919_1948": 0.11, "1949_1957": 0.21, "1958_1968": 0.27,
         "1969_1978": 0.12, "1979_1983": 0.04, "1984_1994": 0.04, "1995_2001": 0.03,
         "2002_2009": 0.03, "2010_plus": 0.03},
        1490, 0.63, 0.07, 0.04, 0.22, 0.27,
        "SNB982046657236", "Westnetz", 295, 360, 152, 3440.0,
    ),
    (
        "50667", "Koeln", "Nordrhein-Westfalen", 50.9384, 6.9599, "1949_1957",
        {"pre_1919": 0.13, "1919_1948": 0.09, "1949_1957": 0.25, "1958_1968": 0.23,
         "1969_1978": 0.12, "1979_1983": 0.04, "1984_1994": 0.04, "1995_2001": 0.03,
         "2002_2009": 0.03, "2010_plus": 0.04},
        1620, 0.58, 0.06, 0.03, 0.29, 0.15,
        "SNB978436910324", "RheinNetz", 232, 420, 112, 2740.0,
    ),
    (
        "60311", "Frankfurt am Main", "Hessen", 50.1109, 8.6821, "1958_1968",
        {"pre_1919": 0.16, "1919_1948": 0.09, "1949_1957": 0.18, "1958_1968": 0.23,
         "1969_1978": 0.11, "1979_1983": 0.04, "1984_1994": 0.05, "1995_2001": 0.04,
         "2002_2009": 0.04, "2010_plus": 0.06},
        1410, 0.46, 0.07, 0.04, 0.39, 0.14,
        "SNB965742910428", "Mainova/NRM", 198, 370, 96, 2380.0,
    ),
    (
        "65183", "Wiesbaden", "Hessen", 50.0826, 8.2400, "pre_1919",
        {"pre_1919": 0.38, "1919_1948": 0.11, "1949_1957": 0.11, "1958_1968": 0.15,
         "1969_1978": 0.09, "1979_1983": 0.04, "1984_1994": 0.04, "1995_2001": 0.03,
         "2002_2009": 0.02, "2010_plus": 0.03},
        1250, 0.62, 0.11, 0.04, 0.18, 0.32,
        "SNB974308339205", "Syna", 310, 290, 158, 3680.0,
    ),
    (
        "68159", "Mannheim", "Baden-Wuerttemberg", 49.4875, 8.4660, "1958_1968",
        {"pre_1919": 0.14, "1919_1948": 0.09, "1949_1957": 0.18, "1958_1968": 0.25,
         "1969_1978": 0.13, "1979_1983": 0.05, "1984_1994": 0.05, "1995_2001": 0.04,
         "2002_2009": 0.03, "2010_plus": 0.04},
        1360, 0.44, 0.08, 0.05, 0.39, 0.26,
        "SNB961482937504", "MVV Netze", 346, 310, 172, 4080.0,
    ),
    (
        "70173", "Stuttgart", "Baden-Wuerttemberg", 48.7775, 9.1800, "1958_1968",
        {"pre_1919": 0.18, "1919_1948": 0.11, "1949_1957": 0.17, "1958_1968": 0.22,
         "1969_1978": 0.12, "1979_1983": 0.04, "1984_1994": 0.05, "1995_2001": 0.04,
         "2002_2009": 0.03, "2010_plus": 0.04},
        1380, 0.57, 0.12, 0.05, 0.22, 0.25,
        "SNB912857492014", "Stuttgart Netze", 276, 330, 146, 3310.0,
    ),
    (
        "76133", "Karlsruhe", "Baden-Wuerttemberg", 49.0094, 8.4044, "1958_1968",
        {"pre_1919": 0.21, "1919_1948": 0.10, "1949_1957": 0.14, "1958_1968": 0.22,
         "1969_1978": 0.12, "1979_1983": 0.05, "1984_1994": 0.05, "1995_2001": 0.04,
         "2002_2009": 0.03, "2010_plus": 0.04},
        1290, 0.52, 0.13, 0.06, 0.25, 0.34,
        "SNB911191390456", "Netze BW", 384, 315, 204, 4620.0,
    ),
    (
        "79098", "Freiburg im Breisgau", "Baden-Wuerttemberg", 47.9959, 7.8522, "pre_1919",
        {"pre_1919": 0.28, "1919_1948": 0.11, "1949_1957": 0.15, "1958_1968": 0.16,
         "1969_1978": 0.10, "1979_1983": 0.04, "1984_1994": 0.05, "1995_2001": 0.04,
         "2002_2009": 0.03, "2010_plus": 0.04},
        1170, 0.50, 0.14, 0.08, 0.24, 0.38,
        "SNB911191390456", "Netze BW", 512, 390, 286, 6340.0,
    ),
    (
        "01067", "Dresden", "Sachsen", 51.0504, 13.7373, "1969_1978",
        {"pre_1919": 0.21, "1919_1948": 0.09, "1949_1957": 0.08, "1958_1968": 0.16,
         "1969_1978": 0.20, "1979_1983": 0.07, "1984_1994": 0.05, "1995_2001": 0.05,
         "2002_2009": 0.04, "2010_plus": 0.05},
        1340, 0.31, 0.05, 0.05, 0.55, 0.22,
        "SNB919482736512", "SachsenNetze", 268, 320, 144, 3210.0,
    ),
    (
        "04109", "Leipzig", "Sachsen", 51.3397, 12.3731, "pre_1919",
        {"pre_1919": 0.45, "1919_1948": 0.11, "1949_1957": 0.06, "1958_1968": 0.09,
         "1969_1978": 0.09, "1979_1983": 0.04, "1984_1994": 0.04, "1995_2001": 0.04,
         "2002_2009": 0.03, "2010_plus": 0.05},
        1510, 0.39, 0.04, 0.04, 0.49, 0.18,
        "SNB947281936405", "Netz Leipzig", 248, 380, 126, 2940.0,
    ),
]


def build_builtin_geo_records() -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    """Build deterministic built-in PLZ, Zensus 2022 1 km, and MaStR records."""
    plz_rows: list[dict[str, Any]] = []
    zensus_rows: list[dict[str, Any]] = []
    mastr_rows: list[dict[str, Any]] = []

    for spec in _PRIORITY_PLZ_SPECS:
        (
            plz,
            city,
            bundesland,
            lat,
            lon,
            dominant_era,
            era_shares,
            building_count,
            share_gas,
            share_oil,
            share_hp,
            share_district,
            share_sfh,
            vnb_mastr_id,
            vnb_name,
            pv_count,
            balcony_count,
            battery_count,
            pv_kwp,
        ) = spec
        gitter_id = latlon_to_gitter_id_1km(lat, lon)

        plz_rows.append(
            {
                "plz": plz,
                "city": city,
                "bundesland": bundesland,
                "lat": float(lat),
                "lon": float(lon),
                "gitter_id_1km": gitter_id,
            }
        )
        zensus_rows.append(
            {
                "gitter_id_1km": gitter_id,
                "plz": plz,
                "building_count": int(building_count),
                "share_pre_1919": float(era_shares["pre_1919"]),
                "share_1919_1948": float(era_shares["1919_1948"]),
                "share_1949_1957": float(era_shares["1949_1957"]),
                "share_1958_1968": float(era_shares["1958_1968"]),
                "share_1969_1978": float(era_shares["1969_1978"]),
                "share_1979_1983": float(era_shares["1979_1983"]),
                "share_1984_1994": float(era_shares["1984_1994"]),
                "share_1995_2001": float(era_shares["1995_2001"]),
                "share_2002_2009": float(era_shares["2002_2009"]),
                "share_2010_plus": float(era_shares["2010_plus"]),
                "dominant_era_bucket": dominant_era,
                "share_gas": float(share_gas),
                "share_oil": float(share_oil),
                "share_hp": float(share_hp),
                "share_district": float(share_district),
                "share_sfh": float(share_sfh),
            }
        )
        mastr_rows.append(
            {
                "plz": plz,
                "vnb_mastr_id": vnb_mastr_id,
                "vnb_name": vnb_name,
                "pv_count": int(pv_count),
                "balcony_solar_count": int(balcony_count),
                "battery_count": int(battery_count),
                "pv_total_kwp": float(pv_kwp),
            }
        )

    return plz_rows, zensus_rows, mastr_rows


# ---------------------------------------------------------------------------
# Optional Live Downloaders (GeoNames DE.zip, Destatis Zensus, BNetzA MaStR)
# ---------------------------------------------------------------------------


def download_geonames_de(existing_plzs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Download GeoNames DE.zip (CC BY 4.0) and merge with built-in priority PLZs."""
    url = "https://download.geonames.org/export/zip/DE.zip"
    print(f"[seed_d3] Downloading GeoNames DE postal codes from {url} ...")
    by_plz: dict[str, dict[str, Any]] = {row["plz"]: row for row in existing_plzs}
    try:
        with httpx.Client(timeout=30.0, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            raw_text = zf.read("DE.txt").decode("utf-8", errors="replace")
        for line in raw_text.splitlines():
            parts = line.split("\t")
            if len(parts) < 11:
                continue
            plz = parts[1].strip()
            if len(plz) != 5 or not plz.isdigit():
                continue
            if plz in by_plz:
                continue
            city = parts[2].strip()
            bundesland = parts[3].strip() or "Deutschland"
            try:
                lat = float(parts[9])
                lon = float(parts[10])
            except ValueError:
                continue
            by_plz[plz] = {
                "plz": plz,
                "city": city,
                "bundesland": bundesland,
                "lat": lat,
                "lon": lon,
                "gitter_id_1km": latlon_to_gitter_id_1km(lat, lon),
            }
        print(f"[seed_d3] Merged GeoNames DE: {len(by_plz)} total German PLZs.")
    except Exception as exc:  # noqa: BLE001 - optional GeoNames download falls back to built-in PLZs
        print(f"[seed_d3] GeoNames download skipped due to error ({type(exc).__name__}); using built-in seed.")
    return list(by_plz.values())


def fetch_mastr_live(
    existing_mastr: list[dict[str, Any]],
    limit_plzs: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Optionally refresh MaStR counts/VNB names via public BNetzA JSON (pageSize=5)."""
    by_plz: dict[str, dict[str, Any]] = {row["plz"]: dict(row) for row in existing_mastr}
    targets = limit_plzs or ["86150", "86159", "86316", "10115", "80331"]
    endpoint = (
        "https://www.marktstammdatenregister.de/MaStR/Einheit/EinheitJson/"
        "GetErweiterteOeffentlicheEinheitStromerzeugung"
    )
    print(f"[seed_d3] Querying live BNetzA MaStR public JSON for {len(targets)} PLZs...")
    with httpx.Client(timeout=15.0, follow_redirects=True) as client:
        for plz in targets:
            try:
                resp = client.get(
                    endpoint,
                    params={
                        "page": 1,
                        "pageSize": 5,
                        "filter": f"Postleitzahl~eq~'{plz}'~and~Energietraeger~eq~'2495'",
                    },
                    headers={"Accept": "application/json"},
                )
                if resp.status_code != 200:
                    continue
                payload = resp.json()
                total = int(payload.get("Total", 0) or 0)
                data_rows = payload.get("Data") or []
                if total > 0 and plz in by_plz:
                    by_plz[plz]["pv_count"] = total
                if data_rows and isinstance(data_rows[0], dict) and plz in by_plz:
                    first = data_rows[0]
                    vnb_name = first.get("NetzbetreiberName")
                    if isinstance(vnb_name, str) and vnb_name.strip():
                        by_plz[plz]["vnb_name"] = vnb_name.strip()
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                print(f"[seed_d3] MaStR fetch skipped for PLZ {plz} ({type(exc).__name__}).")
                continue
    return list(by_plz.values())


def download_zensus_1km(
    existing_zensus: list[dict[str, Any]],
    plz_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Optionally download Destatis Zensus 2022 1 km CSVs and map to known PLZ cells."""
    # Destatis Zensus 2022 1km Gitter CSVs are ~15-30 MB zipped; allow explicit opt-in.
    url_baujahr = (
        "https://www.zensus2022.de/static/Zensus_Veroeffentlichung/"
        "Zensus2022_Gebaeude_Baujahr_1km-Gitter.zip"
    )
    print(f"[seed_d3] Attempting Destatis Zensus 2022 1 km download from {url_baujahr} ...")
    by_gitter: dict[str, dict[str, Any]] = {row["gitter_id_1km"]: row for row in existing_zensus}
    plz_by_gitter: dict[str, str] = {row["gitter_id_1km"]: row["plz"] for row in plz_rows}
    try:
        with httpx.Client(timeout=45.0, follow_redirects=True) as client:
            resp = client.get(url_baujahr)
            resp.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            csv_names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            if not csv_names:
                return existing_zensus
            with zf.open(csv_names[0]) as fh:
                reader = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig"), delimiter=";")
                added = 0
                for row in reader:
                    gid = (row.get("GITTER_ID_1km") or "").strip()
                    if not gid or gid in by_gitter or gid not in plz_by_gitter:
                        continue
                    total_raw = row.get("Insgesamt") or "0"
                    try:
                        total = max(1, int(total_raw.replace("-", "0")))
                    except ValueError:
                        continue

                    def _share(
                        col_key: str,
                        current_row: dict[str, str] = row,
                        denom: int = total,
                    ) -> float:
                        raw = (current_row.get(col_key) or "0").strip()
                        if not raw or raw == "-":
                            return 0.0
                        try:
                            return round(float(raw) / denom, 4)
                        except ValueError:
                            return 0.0

                    shares = {
                        "pre_1919": _share("Vor1919"),
                        "1919_1948": _share("a1919bis1948"),
                        "1949_1957": _share("a1949bis1957"),
                        "1958_1968": _share("a1958bis1968"),
                        "1969_1978": _share("a1969bis1978"),
                        "1979_1983": _share("a1979bis1983"),
                        "1984_1994": _share("a1984bis1994"),
                        "1995_2001": _share("a1995bis2001"),
                        "2002_2009": _share("a2002bis2009"),
                        "2010_plus": _share("a2010undspaeter"),
                    }
                    dom = max(shares, key=lambda k: shares[k])
                    by_gitter[gid] = {
                        "gitter_id_1km": gid,
                        "plz": plz_by_gitter[gid],
                        "building_count": total,
                        **{f"share_{k}": v for k, v in shares.items()},
                        "dominant_era_bucket": dom,
                        "share_gas": 0.48,
                        "share_oil": 0.22,
                        "share_hp": 0.06,
                        "share_district": 0.14,
                        "share_sfh": 0.58,
                    }
                    added += 1
        print(f"[seed_d3] Enriched Zensus 2022 1 km cells: +{added} cells ({len(by_gitter)} total).")
    except Exception as exc:  # noqa: BLE001 - optional Zensus download falls back to built-in cells
        print(f"[seed_d3] Zensus live download skipped ({type(exc).__name__}); using built-in cells.")
    return list(by_gitter.values())


# ---------------------------------------------------------------------------
# Baseline Seeded Eval & Calibration Rows (Transparently Labeled)
# ---------------------------------------------------------------------------


def build_baseline_eval_seed() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return initial transparent baseline eval_runs & decision_outcomes for dashboard parity."""
    eval_runs = [
        {
            "run_id": "seed-eval-decision1-01",
            "suite_id": "baseline-seed-v1",
            "visit_id": "golden-86150-1968",
            "model_name": "gemini-decision-1",
            "prompt_version": "d3-compiled-v1",
            "field_accuracy": 0.94,
            "flag_recall": 0.96,
            "false_positives": 0,
            "hallucinated_fields": 0,
            "latency_ms": 620,
            "cost_usd": 0.0018,
            "details_json": json.dumps({"provenance": "seed_baseline", "batch_questions": 28}),
        },
        {
            "run_id": "seed-eval-flash-01",
            "suite_id": "baseline-seed-v1",
            "visit_id": "golden-86150-1968",
            "model_name": "gemini-3.8-flash",
            "prompt_version": "ocr-gated-v1",
            "field_accuracy": 0.91,
            "flag_recall": 0.92,
            "false_positives": 1,
            "hallucinated_fields": 0,
            "latency_ms": 1480,
            "cost_usd": 0.0095,
            "details_json": json.dumps({"provenance": "seed_baseline", "ocr_photos": 6}),
        },
        {
            "run_id": "seed-eval-neon-01",
            "suite_id": "baseline-seed-v1",
            "visit_id": "golden-86150-1968",
            "model_name": "gemini-4-neon",
            "prompt_version": "ocr-sharp-v1",
            "field_accuracy": 0.96,
            "flag_recall": 0.97,
            "false_positives": 0,
            "hallucinated_fields": 0,
            "latency_ms": 2350,
            "cost_usd": 0.0240,
            "details_json": json.dumps({"provenance": "seed_baseline", "ocr_photos": 6}),
        },
    ]

    decision_outcomes = [
        {
            "call_id": "seed-call-01",
            "visit_id": "golden-86150-1968",
            "question_id": "vde4100_wood_bakelite_board",
            "predicted_prob": 0.93,
            "confidence_bin": 9,
            "model_name": "gemini-decision-1",
            "is_correct": 1,
            "ground_truth_label": "yes",
            "is_first_in_call": 1,
            "cost_usd": 0.0018,
            "baseline_all_llm_cost_usd": 0.0240,
        },
        {
            "call_id": "seed-call-01",
            "visit_id": "golden-86150-1968",
            "question_id": "trgs519_corrugated_check",
            "predicted_prob": 0.87,
            "confidence_bin": 8,
            "model_name": "gemini-decision-1",
            "is_correct": 1,
            "ground_truth_label": "no",
            "is_first_in_call": 0,
            "cost_usd": 0.0018,
            "baseline_all_llm_cost_usd": 0.0240,
        },
        {
            "call_id": "seed-call-01",
            "visit_id": "golden-86150-1968",
            "question_id": "vde4100_ferraris_meter_check",
            "predicted_prob": 0.78,
            "confidence_bin": 7,
            "model_name": "gemini-decision-1",
            "is_correct": 1,
            "ground_truth_label": "ferraris_analog",
            "is_first_in_call": 0,
            "cost_usd": 0.0018,
            "baseline_all_llm_cost_usd": 0.0240,
        },
        {
            "call_id": "seed-call-02",
            "visit_id": "golden-86316-1974",
            "question_id": "din378_r290_schutzbereich",
            "predicted_prob": 0.84,
            "confidence_bin": 8,
            "model_name": "gemini-decision-1",
            "is_correct": 1,
            "ground_truth_label": "no",
            "is_first_in_call": 1,
            "cost_usd": 0.0016,
            "baseline_all_llm_cost_usd": 0.0220,
        },
        {
            "call_id": "seed-call-02",
            "visit_id": "golden-86316-1974",
            "question_id": "talaerm_wr_35db_distance",
            "predicted_prob": 0.66,
            "confidence_bin": 6,
            "model_name": "gemini-decision-1",
            "is_correct": 1,
            "ground_truth_label": "5_to_10m",
            "is_first_in_call": 0,
            "cost_usd": 0.0016,
            "baseline_all_llm_cost_usd": 0.0220,
        },
        {
            "call_id": "seed-call-03",
            "visit_id": "golden-10115-1908",
            "question_id": "building_heritage_listed",
            "predicted_prob": 0.72,
            "confidence_bin": 7,
            "model_name": "gemini-decision-1",
            "is_correct": 0,
            "ground_truth_label": "no",
            "is_first_in_call": 1,
            "cost_usd": 0.0017,
            "baseline_all_llm_cost_usd": 0.0230,
        },
    ]
    return eval_runs, decision_outcomes


def build_seed_street_twins(plz_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build compact anonymized street-twin priors around key demo PLZs (zero PII, 3-decimal grid)."""
    plz_by_code = {row["plz"]: row for row in plz_rows}
    specs: list[tuple[str, str, list[tuple[str, float, float, str, int, int, int]]]] = [
        (
            "86150",
            "1958_1968",
            [
                ("sfh", 0.001, 0.001, "concrete_tile", 1, 1, 0),
                ("sfh", -0.001, 0.002, "concrete_tile", 1, 0, 1),
                ("semi_detached", 0.002, -0.001, "concrete_tile", 1, 1, 0),
                ("mfh", -0.002, -0.001, "clay_pantile", 0, 0, 1),
            ],
        ),
        (
            "10115",
            "pre_1919",
            [
                ("mfh", 0.001, 0.001, "clay_pantile", 1, 0, 1),
                ("mfh", -0.001, 0.001, "slate", 1, 0, 0),
                ("mfh", 0.002, -0.001, "clay_pantile", 0, 0, 1),
                ("semi_detached", -0.001, -0.002, "biberschwanz", 1, 0, 1),
            ],
        ),
        (
            "80331",
            "pre_1919",
            [
                ("mfh", 0.001, 0.001, "biberschwanz", 1, 0, 1),
                ("mfh", -0.001, 0.002, "biberschwanz", 1, 0, 0),
                ("sfh", 0.002, -0.001, "clay_pantile", 0, 0, 1),
                ("mfh", -0.002, 0.000, "biberschwanz", 1, 0, 1),
            ],
        ),
        (
            "86316",
            "1969_1978",
            [
                ("sfh", 0.001, 0.001, "concrete_tile", 1, 1, 0),
                ("sfh", -0.001, 0.002, "concrete_tile", 0, 1, 0),
                ("semi_detached", 0.002, -0.001, "concrete_tile", 1, 0, 0),
                ("sfh", -0.002, -0.001, "clay_pantile", 1, 1, 1),
            ],
        ),
        (
            "68159",
            "1958_1968",
            [
                ("sfh", 0.001, 0.001, "concrete_tile", 1, 1, 0),
                ("semi_detached", -0.001, 0.002, "concrete_tile", 1, 1, 1),
                ("sfh", 0.002, -0.001, "clay_pantile", 1, 0, 0),
                ("mfh", -0.002, -0.001, "concrete_tile", 0, 1, 1),
            ],
        ),
    ]

    twins: list[dict[str, Any]] = []
    for plz, era_bucket, offsets in specs:
        base = plz_by_code.get(plz)
        if not base:
            continue
        base_lat = float(base["lat"])
        base_lon = float(base["lon"])
        for idx, (btype, dlat, dlon, tile, meter_swap, asbestos, tnc) in enumerate(offsets, start=1):
            twins.append(
                {
                    "visit_id": f"seed-twin-{plz}-{idx:02d}",
                    "plz": plz,
                    "era_bucket": era_bucket,
                    "building_type": btype,
                    "lat_approx": round_privacy_coord(base_lat + dlat),
                    "lon_approx": round_privacy_coord(base_lon + dlon),
                    "roof_tile_type": tile,
                    "meter_swap_confirmed": int(meter_swap),
                    "asbestos_confirmed": int(asbestos),
                    "tnc_confirmed": int(tnc),
                    "provenance_type": "anonymized_street_twin_geodistance",
                }
            )
    return twins


def build_benchmark_dataset(
    n_events: int,
    plz_rows: list[dict[str, Any]],
    zensus_rows: list[dict[str, Any]],
    rules: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate deterministic, zero-PII synthetic_benchmark rows for ClickHouse volume tests."""
    if n_events <= 0 or not plz_rows or not rules:
        return [], [], []

    zensus_by_plz = {row["plz"]: row for row in zensus_rows}
    rule_codes = [str(r["rule_code"]) for r in rules]
    roof_tiles = ("concrete_tile", "clay_pantile", "biberschwanz", "slate", "standing_seam")
    btypes = ("sfh", "semi_detached", "mfh")

    visit_events: list[dict[str, Any]] = []
    for i in range(n_events):
        plz_row = plz_rows[i % len(plz_rows)]
        plz = str(plz_row["plz"])
        z_row = zensus_by_plz.get(plz)
        era = str(z_row["dominant_era_bucket"]) if z_row else ERA_BUCKETS[i % len(ERA_BUCKETS)]
        rc = rule_codes[i % len(rule_codes)]
        confirmed = 1 if ((i * 7 + 3) % 10) < 6 else 0
        dlat = (((i % 7) - 3) * 0.001)
        dlon = ((((i // 7) % 7) - 3) * 0.001)
        tile = roof_tiles[i % len(roof_tiles)]
        visit_events.append(
            {
                "event_id": f"bench-ev-{i:07d}",
                "visit_id": f"bench-visit-{i // 3:07d}",
                "event_type": "flag_confirmation",
                "provenance_type": "synthetic_benchmark",
                "plz": plz,
                "era_bucket": era,
                "rule_code": rc,
                "confirmed": confirmed,
                "signed_confirmed_delta": 0,
                "signed_verified_delta": 0,
                "lat_approx": round_privacy_coord(float(plz_row["lat"]) + dlat),
                "lon_approx": round_privacy_coord(float(plz_row["lon"]) + dlon),
                "roof_tile_type": tile,
                "slot_key": "",
                "source_type": "synthetic_benchmark",
                "evidence_ref": "",
                "status": "confirmed" if confirmed else "rejected",
                "severity": "medium",
                "confidence": 0.85 if confirmed else 0.72,
                "summary": f"Synthetic benchmark {rc}",
                "payload_json": json.dumps({"provenance": "synthetic_benchmark", "idx": i}),
            }
        )

    n_twins = max(200, min(n_events // 5, 25000))
    benchmark_twins: list[dict[str, Any]] = []
    for j in range(n_twins):
        plz_row = plz_rows[j % len(plz_rows)]
        plz = str(plz_row["plz"])
        z_row = zensus_by_plz.get(plz)
        era = str(z_row["dominant_era_bucket"]) if z_row else ERA_BUCKETS[j % len(ERA_BUCKETS)]
        dlat = (((j % 5) - 2) * 0.001)
        dlon = ((((j // 5) % 5) - 2) * 0.001)
        benchmark_twins.append(
            {
                "visit_id": f"bench-twin-{j:06d}",
                "plz": plz,
                "era_bucket": era,
                "building_type": btypes[j % len(btypes)],
                "lat_approx": round_privacy_coord(float(plz_row["lat"]) + dlat),
                "lon_approx": round_privacy_coord(float(plz_row["lon"]) + dlon),
                "roof_tile_type": roof_tiles[j % len(roof_tiles)],
                "meter_swap_confirmed": 1 if era in {"pre_1919", "1919_1948", "1949_1957", "1958_1968", "1969_1978"} else 0,
                "asbestos_confirmed": 1 if era in {"1958_1968", "1969_1978"} and (j % 2 == 0) else 0,
                "tnc_confirmed": 1 if era in {"pre_1919", "1919_1948", "1949_1957"} and (j % 3 != 0) else 0,
                "provenance_type": "synthetic_benchmark",
            }
        )

    n_outcomes = max(100, min(n_events // 10, 10000))
    benchmark_outcomes: list[dict[str, Any]] = []
    bin_schedule = (5, 6, 7, 8, 8, 9, 9, 9, 9, 9)
    for k in range(n_outcomes):
        cbin = bin_schedule[k % len(bin_schedule)]
        prob = round(cbin * 0.10 + 0.03 + ((k % 5) * 0.01), 4)
        # Calibrated empirical precision: ~97% in bin 9, ~90% in bin 8, lower in bins 5..7.
        if cbin == 9:
            is_correct = 0 if (k % 33 == 0) else 1
        elif cbin == 8:
            is_correct = 0 if (k % 10 == 0) else 1
        else:
            is_correct = 1 if (k % 10) < (cbin + 1) else 0
        benchmark_outcomes.append(
            {
                "call_id": f"bench-call-{k // 5:06d}",
                "visit_id": f"bench-visit-{k // 5:07d}",
                "question_id": f"bench_q_{k % 22:02d}",
                "predicted_prob": min(0.99, prob),
                "confidence_bin": cbin,
                "model_name": "gemini-decision-1",
                "is_correct": is_correct,
                "ground_truth_label": "synthetic_benchmark",
                "is_first_in_call": 1 if (k % 5 == 0) else 0,
                "cost_usd": 0.0017,
                "baseline_all_llm_cost_usd": 0.0230,
            }
        )

    return visit_events, benchmark_twins, benchmark_outcomes


# ---------------------------------------------------------------------------
# ClickHouse DDL Statements (7 PK MergeTree Ref Tables + Operational + 3 MVs)
# ZERO CREATE DICTIONARY statements!
# ---------------------------------------------------------------------------

DDL_STATEMENTS: tuple[str, ...] = (
    # --- 7 Reference PK-Sorted MergeTree Tables ---
    """
    CREATE TABLE IF NOT EXISTS ref_statutory_rules_de
    (
        rule_code                  LowCardinality(String),
        rule_domain                LowCardinality(String),
        title_en                   String,
        norm_ref                   String,
        severity                   LowCardinality(String),
        prior_activation_threshold Float32,
        cost_delta_eur_min         Int32,
        cost_delta_eur_max         Int32,
        delay_weeks_max            UInt16,
        decision_q_id              String,
        decision_q_type            LowCardinality(String),
        decision_q_instructions    String,
        decision_q_criteria_json   String,
        target_canonical_keys      Array(String),
        action_prompt_en           String
    )
    ENGINE = MergeTree
    ORDER BY (rule_code)
    """,
    """
    CREATE TABLE IF NOT EXISTS ref_hp_acoustic_archetypes
    (
        archetype_id       LowCardinality(String),
        manufacturer       LowCardinality(String),
        model_name         String,
        lwa_day_db         Float32,
        lwa_night_db       Float32,
        refrigerant        LowCardinality(String),
        elec_max_kw        Float32,
        thermal_nominal_kw Float32
    )
    ENGINE = MergeTree
    ORDER BY (archetype_id)
    """,
    """
    CREATE TABLE IF NOT EXISTS ref_plz_de
    (
        plz           String,
        city          String,
        bundesland    LowCardinality(String),
        lat           Float64,
        lon           Float64,
        gitter_id_1km String
    )
    ENGINE = MergeTree
    ORDER BY (plz)
    """,
    """
    CREATE TABLE IF NOT EXISTS ref_zensus2022_1km
    (
        gitter_id_1km       String,
        plz                 String,
        building_count      UInt32,
        share_pre_1919      Float32,
        share_1919_1948     Float32,
        share_1949_1957     Float32,
        share_1958_1968     Float32,
        share_1969_1978     Float32,
        share_1979_1983     Float32,
        share_1984_1994     Float32,
        share_1995_2001     Float32,
        share_2002_2009     Float32,
        share_2010_plus     Float32,
        dominant_era_bucket LowCardinality(String),
        share_gas           Float32,
        share_oil           Float32,
        share_hp            Float32,
        share_district      Float32,
        share_sfh           Float32
    )
    ENGINE = MergeTree
    ORDER BY (plz, gitter_id_1km)
    """,
    """
    CREATE TABLE IF NOT EXISTS ref_era_building_priors
    (
        era_bucket         LowCardinality(String),
        u_wall             Float32,
        baseline_kwh_m2a   Float32,
        p_prior_meter_swap Float32,
        p_prior_asbestos   Float32,
        p_prior_tnc        Float32,
        layout_hint        String
    )
    ENGINE = MergeTree
    ORDER BY (era_bucket)
    """,
    """
    CREATE TABLE IF NOT EXISTS ref_plz_mastr_context
    (
        plz                 String,
        vnb_mastr_id        LowCardinality(String),
        vnb_name            LowCardinality(String),
        pv_count            UInt32,
        balcony_solar_count UInt32,
        battery_count       UInt32,
        pv_total_kwp        Float32
    )
    ENGINE = MergeTree
    ORDER BY (plz)
    """,
    """
    CREATE TABLE IF NOT EXISTS ref_vnb_tab_profiles
    (
        vnb_mastr_id          LowCardinality(String),
        vnb_name              String,
        tab_edition           LowCardinality(String),
        preferred_control_box LowCardinality(String),
        apz_strictness        LowCardinality(String),
        sls_default_amps      UInt16,
        modul1_discount_eur   Float32,
        notes                 String
    )
    ENGINE = MergeTree
    ORDER BY (vnb_mastr_id)
    """,
    # --- Operational Flywheel, Street Twin, Decision Calibration & Eval Tables ---
    """
    CREATE TABLE IF NOT EXISTS visit_events
    (
        event_id               String,
        visit_id               String,
        event_ts               DateTime64(3, 'UTC') DEFAULT now64(3),
        event_type             LowCardinality(String),
        provenance_type        LowCardinality(String),
        plz                    String,
        era_bucket             LowCardinality(String),
        rule_code              LowCardinality(String),
        confirmed              UInt8 DEFAULT 0,
        signed_confirmed_delta Int8 DEFAULT 0,
        signed_verified_delta  Int8 DEFAULT 0,
        lat_approx             Float64 DEFAULT 0.0,
        lon_approx             Float64 DEFAULT 0.0,
        roof_tile_type         LowCardinality(String) DEFAULT '',
        slot_key               LowCardinality(String) DEFAULT '',
        source_type            LowCardinality(String) DEFAULT 'user',
        evidence_ref           String DEFAULT '' CODEC(ZSTD(3)) TTL toDateTime(event_ts) + INTERVAL 30 DAY,
        status                 LowCardinality(String) DEFAULT 'confirmed',
        severity               LowCardinality(String) DEFAULT 'medium',
        confidence             Float32 DEFAULT 1.0,
        summary                String DEFAULT '' CODEC(ZSTD(3)) TTL toDateTime(event_ts) + INTERVAL 30 DAY,
        payload_json           String DEFAULT '{}' CODEC(ZSTD(3)) TTL toDateTime(event_ts) + INTERVAL 30 DAY
    )
    ENGINE = MergeTree
    ORDER BY (plz, era_bucket, rule_code, event_ts, visit_id)
    """,
    """
    CREATE TABLE IF NOT EXISTS regional_risk_posterior
    (
        plz                  String,
        era_bucket           LowCardinality(String),
        rule_code            LowCardinality(String),
        live_confirmed_count Int64,
        live_verified_count  Int64
    )
    ENGINE = SummingMergeTree
    ORDER BY (plz, era_bucket, rule_code)
    """,
    # Materialized View #1: Live Empirical-Bayes Regional Flywheel (handles signed vote-flips & bucket moves)
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_regional_risk_posterior
    TO regional_risk_posterior
    AS SELECT
        plz,
        era_bucket,
        rule_code,
        toInt64(if(signed_verified_delta != 0 OR signed_confirmed_delta != 0, signed_confirmed_delta, if(event_type = 'flag_confirmation', toInt8(confirmed), 0))) AS live_confirmed_count,
        toInt64(if(signed_verified_delta != 0 OR signed_confirmed_delta != 0, signed_verified_delta, if(event_type = 'flag_confirmation', 1, 0))) AS live_verified_count
    FROM visit_events
    WHERE event_type IN ('flag_confirmation', 'flag_confirmation_override')
      AND provenance_type = 'live_verified_visit'
    """,
    # Anonymized Street Twin table (3-decimal ~100 m privacy grid, zero PII)
    """
    CREATE TABLE IF NOT EXISTS verified_house_twins
    (
        visit_id             String,
        plz                  String,
        era_bucket           LowCardinality(String),
        building_type        LowCardinality(String),
        lat_approx           Float64,
        lon_approx           Float64,
        roof_tile_type       LowCardinality(String),
        meter_swap_confirmed UInt8,
        asbestos_confirmed   UInt8,
        tnc_confirmed        UInt8,
        provenance_type      LowCardinality(String),
        event_ts             DateTime64(3, 'UTC') DEFAULT now64(3)
    )
    ENGINE = MergeTree
    ORDER BY (era_bucket, plz, visit_id)
    TTL toDateTime(event_ts) + INTERVAL 90 DAY
    """,
    """
    CREATE TABLE IF NOT EXISTS decision_events
    (
        call_id                   String,
        visit_id                  String,
        event_ts                  DateTime64(3, 'UTC') DEFAULT now64(3),
        model_name                LowCardinality(String),
        stage                     LowCardinality(String),
        question_id               String,
        question_type             LowCardinality(String),
        predicted_label           String,
        predicted_prob            Float64,
        confidence_bin            UInt8,
        is_first_in_call          UInt8 DEFAULT 1,
        call_latency_ms           UInt32 DEFAULT 0,
        input_tokens              UInt32 DEFAULT 0,
        output_tokens             UInt32 DEFAULT 0,
        cost_usd                  Float64 DEFAULT 0.0,
        baseline_all_llm_cost_usd Float64 DEFAULT 0.0
    )
    ENGINE = MergeTree
    ORDER BY (model_name, question_type, event_ts, call_id, question_id)
    TTL toDateTime(event_ts) + INTERVAL 90 DAY
    """,
    """
    CREATE TABLE IF NOT EXISTS decision_outcomes
    (
        call_id                   String,
        visit_id                  String,
        question_id               String,
        outcome_ts                DateTime64(3, 'UTC') DEFAULT now64(3),
        predicted_prob            Float64,
        confidence_bin            UInt8,
        model_name                LowCardinality(String),
        is_correct                UInt8,
        ground_truth_label        String DEFAULT '',
        is_first_in_call          UInt8 DEFAULT 1,
        cost_usd                  Float64 DEFAULT 0.0,
        baseline_all_llm_cost_usd Float64 DEFAULT 0.0
    )
    ENGINE = MergeTree
    ORDER BY (model_name, confidence_bin, outcome_ts, call_id, question_id)
    TTL toDateTime(outcome_ts) + INTERVAL 90 DAY
    """,
    """
    CREATE TABLE IF NOT EXISTS decision_calibration_bins
    (
        model_name              LowCardinality(String),
        confidence_bin          UInt8,
        sample_count            UInt64,
        correct_count           UInt64,
        prob_sum                Float64,
        call_count              UInt64,
        total_cost_usd          Float64,
        total_baseline_cost_usd Float64
    )
    ENGINE = SummingMergeTree
    ORDER BY (model_name, confidence_bin)
    """,
    # Materialized View #2: Live 10-Bin ECE + Cost Saved vs All-LLM (via is_first_in_call)
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_decision_calibration
    TO decision_calibration_bins
    AS SELECT
        model_name,
        toUInt8(least(9, greatest(0, floor(toFloat64(predicted_prob) * 10)))) AS confidence_bin,
        toUInt64(1) AS sample_count,
        toUInt64(is_correct) AS correct_count,
        toFloat64(predicted_prob) AS prob_sum,
        toUInt64(is_first_in_call) AS call_count,
        if(is_first_in_call = 1, cost_usd, 0.0) AS total_cost_usd,
        if(is_first_in_call = 1, baseline_all_llm_cost_usd, 0.0) AS total_baseline_cost_usd
    FROM decision_outcomes
    """,
    """
    CREATE TABLE IF NOT EXISTS eval_runs
    (
        run_id              String,
        suite_id            LowCardinality(String),
        visit_id            String,
        model_name          LowCardinality(String),
        prompt_version      LowCardinality(String),
        run_ts              DateTime64(3, 'UTC') DEFAULT now64(3),
        field_accuracy      Float32,
        flag_recall         Float32,
        false_positives     UInt16,
        hallucinated_fields UInt16,
        latency_ms          UInt32,
        cost_usd            Float64 DEFAULT 0.0,
        details_json        String DEFAULT '{}'
    )
    ENGINE = MergeTree
    ORDER BY (suite_id, model_name, run_ts, visit_id)
    TTL toDateTime(run_ts) + INTERVAL 90 DAY
    """,
    """
    CREATE TABLE IF NOT EXISTS eval_leaderboard_state
    (
        suite_id                  LowCardinality(String),
        model_name                LowCardinality(String),
        run_count                 UInt64,
        sum_field_accuracy        Float64,
        sum_flag_recall           Float64,
        total_false_positives     UInt64,
        total_hallucinated_fields UInt64,
        sum_latency_ms            UInt64,
        total_cost_usd            Float64
    )
    ENGINE = SummingMergeTree
    ORDER BY (suite_id, model_name)
    """,
    # Materialized View #3: Live Model Eval Leaderboard
    """
    CREATE MATERIALIZED VIEW IF NOT EXISTS mv_eval_leaderboard
    TO eval_leaderboard_state
    AS SELECT
        suite_id,
        model_name,
        toUInt64(1) AS run_count,
        toFloat64(field_accuracy) AS sum_field_accuracy,
        toFloat64(flag_recall) AS sum_flag_recall,
        toUInt64(false_positives) AS total_false_positives,
        toUInt64(hallucinated_fields) AS total_hallucinated_fields,
        toUInt64(latency_ms) AS sum_latency_ms,
        cost_usd AS total_cost_usd
    FROM eval_runs
    """,
)


def _load_dotenv_if_present() -> None:
    """Load key=value pairs from site-visit-copilot/.env into os.environ if unset."""
    if not ENV_PATH.is_file():
        return
    for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def emit_fallback_json(
    rules: list[dict[str, Any]],
    hp_archetypes: list[dict[str, Any]],
    era_priors: list[dict[str, Any]],
    vnb_profiles: list[dict[str, Any]],
    plz_rows: list[dict[str, Any]],
    zensus_rows: list[dict[str, Any]],
    mastr_rows: list[dict[str, Any]],
    eval_runs: list[dict[str, Any]],
    decision_outcomes: list[dict[str, Any]],
    street_twins: list[dict[str, Any]] | None = None,
    output_path: Path = FALLBACK_JSON_PATH,
) -> Path:
    """Write compact offline fallback JSON (<150 KB) for InMemorySeedFallback."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Keep fallback strictly compact (<150 KB): only priority demo PLZs in fallback JSON.
    priority_set = {spec[0] for spec in _PRIORITY_PLZ_SPECS}
    compact_plz = [r for r in plz_rows if r["plz"] in priority_set]
    compact_zensus = [r for r in zensus_rows if r["plz"] in priority_set]
    compact_mastr = [r for r in mastr_rows if r["plz"] in priority_set]
    compact_twins = list(street_twins) if street_twins is not None else build_seed_street_twins(compact_plz)

    payload = {
        "schema_version": "1.0",
        "alpha_prior": ALPHA_PRIOR_DEFAULT,
        "provenance": {
            "mode": "zensus_prior_bootstrap",
            "sources": [
                "Destatis Zensus 2022 1km-Gitter (dl-de/by-2-0)",
                "GeoNames DE Postal Codes (CC BY 4.0)",
                "BNetzA MaStR Public API (dl-de/by-2-0)",
                "TABULA/EPISCOPE German Building Typology",
                "Binding DE Statutory Norms (TRGS 519, VDE-AR-N 4100, EnWG §14a, EEG §9, TA Laerm, DIN EN 378)",
            ],
        },
        "ref_statutory_rules_de": rules,
        "ref_hp_acoustic_archetypes": hp_archetypes,
        "ref_era_building_priors": era_priors,
        "ref_vnb_tab_profiles": vnb_profiles,
        "ref_plz_de": compact_plz,
        "ref_zensus2022_1km": compact_zensus,
        "ref_plz_mastr_context": compact_mastr,
        "seed_eval_runs": eval_runs,
        "seed_decision_outcomes": decision_outcomes,
        "seed_street_twins": compact_twins,
    }
    serialized = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
    output_path.write_text(serialized + "\n", encoding="utf-8")
    size_kb = output_path.stat().st_size / 1024.0
    print(f"[seed_d3] Emitted offline fallback JSON: {output_path} ({size_kb:.1f} KB)")
    if size_kb >= 150.0:
        msg = f"Fallback JSON exceeded 150 KB budget ({size_kb:.1f} KB)"
        raise RuntimeError(msg)
    return output_path


def _insert_dicts(
    client: Any,
    table: str,
    rows: list[dict[str, Any]],
    *,
    batch_size: int = 10000,
) -> None:
    if not rows:
        return
    columns = list(rows[0].keys())
    for start in range(0, len(rows), batch_size):
        chunk = rows[start : start + batch_size]
        data = [[row[col] for col in columns] for row in chunk]
        client.insert(table=table, data=data, column_names=columns)


_LOOPBACK_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})

# Static literal SQL constants for TRUNCATE (zero f-string SQL anywhere).
_TRUNCATE_REF_SQL: dict[str, str] = {
    "ref_statutory_rules_de": "TRUNCATE TABLE IF EXISTS ref_statutory_rules_de",
    "ref_hp_acoustic_archetypes": "TRUNCATE TABLE IF EXISTS ref_hp_acoustic_archetypes",
    "ref_era_building_priors": "TRUNCATE TABLE IF EXISTS ref_era_building_priors",
    "ref_vnb_tab_profiles": "TRUNCATE TABLE IF EXISTS ref_vnb_tab_profiles",
    "ref_plz_de": "TRUNCATE TABLE IF EXISTS ref_plz_de",
    "ref_zensus2022_1km": "TRUNCATE TABLE IF EXISTS ref_zensus2022_1km",
    "ref_plz_mastr_context": "TRUNCATE TABLE IF EXISTS ref_plz_mastr_context",
}

_TRUNCATE_OP_SQL: tuple[str, ...] = (
    "TRUNCATE TABLE IF EXISTS visit_events",
    "TRUNCATE TABLE IF EXISTS regional_risk_posterior",
    "TRUNCATE TABLE IF EXISTS verified_house_twins",
    "TRUNCATE TABLE IF EXISTS decision_events",
    "TRUNCATE TABLE IF EXISTS decision_outcomes",
    "TRUNCATE TABLE IF EXISTS decision_calibration_bins",
    "TRUNCATE TABLE IF EXISTS eval_runs",
    "TRUNCATE TABLE IF EXISTS eval_leaderboard_state",
)


def _connect_clickhouse(target: str) -> tuple[Any, str]:
    import clickhouse_connect

    database = os.environ.get("CLICKHOUSE_DATABASE", "default")
    if target in ("cloud", "auto") and os.environ.get("CLICKHOUSE_HOST"):
        host = os.environ["CLICKHOUSE_HOST"].strip()
        secure = os.environ.get("CLICKHOUSE_SECURE", "true").strip().lower() == "true"
        if not secure and host.lower() not in _LOOPBACK_HOSTS:
            msg = (
                f"Refusing insecure ClickHouse connection (CLICKHOUSE_SECURE=false) "
                f"to non-loopback host {host!r}"
            )
            raise ValueError(msg)
        client_kwargs: dict[str, Any] = {
            "host": host,
            "port": int(os.environ.get("CLICKHOUSE_HTTP_PORT", "8443")),
            "username": os.environ.get("CLICKHOUSE_USER", "default"),
            "password": os.environ.get("CLICKHOUSE_PASSWORD", ""),
            "secure": secure,
            "database": database,
            "connect_timeout": 15,
            "send_receive_timeout": 60,
        }
        if secure:
            client_kwargs["verify"] = True
        try:
            client = clickhouse_connect.get_client(**client_kwargs)
            client.command("SELECT 1")
            return client, "cloud"
        except Exception as exc:
            if target == "cloud":
                raise
            print(f"[seed_d3] Cloud connection failed ({type(exc).__name__}); trying local Docker...")

    if target in ("local", "auto"):
        local_host = os.environ.get("CLICKHOUSE_LOCAL_HOST", "localhost").strip()
        if local_host.lower() not in _LOOPBACK_HOSTS:
            msg = (
                f"Refusing insecure local ClickHouse connection to non-loopback host {local_host!r}"
            )
            raise ValueError(msg)
        client = clickhouse_connect.get_client(
            host=local_host,
            port=int(os.environ.get("CLICKHOUSE_LOCAL_PORT", "8123")),
            username=os.environ.get("CLICKHOUSE_LOCAL_USER", "default"),
            password=os.environ.get("CLICKHOUSE_LOCAL_PASSWORD", ""),
            secure=False,
            database=database,
            connect_timeout=5,
            send_receive_timeout=30,
        )
        client.command("SELECT 1")
        return client, "local"

    msg = f"Unsupported ClickHouse target: {target}"
    raise ValueError(msg)


def seed_clickhouse(
    *,
    target: str = "auto",
    reset_operational: bool = False,
    benchmark_events: int = 5000,
    rules: list[dict[str, Any]],
    hp_archetypes: list[dict[str, Any]],
    era_priors: list[dict[str, Any]],
    vnb_profiles: list[dict[str, Any]],
    plz_rows: list[dict[str, Any]],
    zensus_rows: list[dict[str, Any]],
    mastr_rows: list[dict[str, Any]],
    eval_runs: list[dict[str, Any]],
    decision_outcomes: list[dict[str, Any]],
    street_twins: list[dict[str, Any]] | None = None,
) -> str:
    """Create DDL tables/MVs and idempotently load all 7 reference tables."""
    client, mode = _connect_clickhouse(target)
    print(f"[seed_d3] Connected to ClickHouse ({mode} mode). Applying DDL...")

    for stmt in DDL_STATEMENTS:
        client.command(stmt)

    ref_tables_and_rows: list[tuple[str, list[dict[str, Any]]]] = [
        ("ref_statutory_rules_de", rules),
        ("ref_hp_acoustic_archetypes", hp_archetypes),
        ("ref_era_building_priors", era_priors),
        ("ref_vnb_tab_profiles", vnb_profiles),
        ("ref_plz_de", plz_rows),
        ("ref_zensus2022_1km", zensus_rows),
        ("ref_plz_mastr_context", mastr_rows),
    ]

    for table_name, rows in ref_tables_and_rows:
        client.command(_TRUNCATE_REF_SQL[table_name])
        _insert_dicts(client, table_name, rows)
        print(f"[seed_d3] Seeded {table_name}: {len(rows)} rows")

    if reset_operational:
        for truncate_sql in _TRUNCATE_OP_SQL:
            client.command(truncate_sql)
        print("[seed_d3] Reset operational tables (--reset-operational).")

    # Seed baseline eval_runs / decision_outcomes / verified_house_twins ONLY when empty (idempotent).
    existing_evals = int(client.query("SELECT count() FROM eval_runs").result_rows[0][0])
    if existing_evals == 0:
        _insert_dicts(client, "eval_runs", eval_runs)
        print(f"[seed_d3] Seeded initial eval_runs baseline: {len(eval_runs)} rows")

    existing_outcomes = int(client.query("SELECT count() FROM decision_outcomes").result_rows[0][0])
    if existing_outcomes == 0:
        _insert_dicts(client, "decision_outcomes", decision_outcomes)
        print(f"[seed_d3] Seeded initial decision_outcomes baseline: {len(decision_outcomes)} rows")

    demo_twins = list(street_twins) if street_twins is not None else build_seed_street_twins(plz_rows)
    existing_twins = int(client.query("SELECT count() FROM verified_house_twins").result_rows[0][0])
    if existing_twins == 0 and demo_twins:
        _insert_dicts(client, "verified_house_twins", demo_twins)
        print(f"[seed_d3] Seeded initial verified_house_twins demo priors: {len(demo_twins)} rows")

    if benchmark_events > 0:
        existing_bench = int(
            client.query(
                "SELECT count() FROM visit_events WHERE provenance_type = 'synthetic_benchmark'"
            ).result_rows[0][0]
        )
        if existing_bench == 0:
            bench_events, bench_twins, bench_outcomes = build_benchmark_dataset(
                benchmark_events, plz_rows, zensus_rows, rules
            )
            _insert_dicts(client, "visit_events", bench_events, batch_size=5000)
            _insert_dicts(client, "verified_house_twins", bench_twins, batch_size=5000)
            _insert_dicts(client, "decision_outcomes", bench_outcomes, batch_size=5000)
            print(
                f"[seed_d3] Seeded synthetic_benchmark volume: "
                f"visit_events={len(bench_events)}, verified_house_twins={len(bench_twins)}, "
                f"decision_outcomes={len(bench_outcomes)}"
            )

    print(f"[seed_d3] ClickHouse ({mode}) D3 seeding complete.")
    return mode


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed ClickHouse D3 Tier-1 tables and offline fallback JSON.")
    parser.add_argument(
        "--emit-fallback-only",
        action="store_true",
        help="Only emit data_seed/fallback_demo_plzs.json without connecting to ClickHouse.",
    )
    parser.add_argument(
        "--target",
        choices=("auto", "cloud", "local"),
        default="auto",
        help="ClickHouse connection target (default: auto).",
    )
    parser.add_argument(
        "--download-geonames",
        action="store_true",
        help="Download live GeoNames DE.zip (~8.3k German PLZs) before seeding ClickHouse.",
    )
    parser.add_argument(
        "--download-zensus",
        action="store_true",
        help="Download live Destatis Zensus 2022 1 km CSV archive before seeding ClickHouse.",
    )
    parser.add_argument(
        "--fetch-mastr",
        action="store_true",
        help="Refresh priority PLZs from live BNetzA MaStR public JSON (pageSize=5).",
    )
    parser.add_argument(
        "--reset-operational",
        action="store_true",
        help="Truncate operational flywheel/eval tables before seeding.",
    )
    parser.add_argument(
        "--benchmark-events",
        type=int,
        default=5000,
        help="Number of synthetic_benchmark visit_events to seed into ClickHouse (0..250000, default: 5000).",
    )
    args = parser.parse_args(argv)
    if args.benchmark_events < 0 or args.benchmark_events > 250000:
        parser.error("--benchmark-events must be between 0 and 250000")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    _load_dotenv_if_present()

    rules = build_statutory_rules()
    hp_archetypes = build_hp_acoustic_archetypes()
    era_priors = build_era_building_priors()
    vnb_profiles = build_vnb_tab_profiles()
    plz_rows, zensus_rows, mastr_rows = build_builtin_geo_records()
    eval_runs, decision_outcomes = build_baseline_eval_seed()
    street_twins = build_seed_street_twins(plz_rows)

    if args.download_geonames:
        plz_rows = download_geonames_de(plz_rows)
    if args.download_zensus:
        zensus_rows = download_zensus_1km(zensus_rows, plz_rows)
    if args.fetch_mastr:
        mastr_rows = fetch_mastr_live(mastr_rows)

    # Always emit compact offline fallback JSON (<150 KB).
    emit_fallback_json(
        rules=rules,
        hp_archetypes=hp_archetypes,
        era_priors=era_priors,
        vnb_profiles=vnb_profiles,
        plz_rows=plz_rows,
        zensus_rows=zensus_rows,
        mastr_rows=mastr_rows,
        eval_runs=eval_runs,
        decision_outcomes=decision_outcomes,
        street_twins=street_twins,
    )

    if args.emit_fallback_only:
        return 0

    seed_clickhouse(
        target=args.target,
        reset_operational=args.reset_operational,
        benchmark_events=args.benchmark_events,
        rules=rules,
        hp_archetypes=hp_archetypes,
        era_priors=era_priors,
        vnb_profiles=vnb_profiles,
        plz_rows=plz_rows,
        zensus_rows=zensus_rows,
        mastr_rows=mastr_rows,
        eval_runs=eval_runs,
        decision_outcomes=decision_outcomes,
        street_twins=street_twins,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
