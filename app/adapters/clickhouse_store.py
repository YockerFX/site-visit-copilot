"""Three-tier ClickHouse D3 & Flywheel store (Cloud -> Local Docker -> InMemorySeedFallback).

Hardening guarantees (A2 + B5):
- Single-CTE parameterized ClickHouse query for ``query_d3_context()`` (1 WAN round-trip)
  backed by a thread-safe 300 s TTL RAM cache for immutable statutory rules & HP archetypes.
- Concurrency-safe ``clickhouse-connect`` execution (``autogenerate_session_id=False``,
  strict ``_query_lock`` -> ``_state_lock`` hierarchy, and non-blocking ``*_async`` methods).
- Self-healing half-open Circuit Breaker (15 s cooldown, single-flight probe) so transient
  Cloud errors degrade gracefully for one cooldown window and automatically recover.
- Idempotent ``(visit_id, rule_code)`` flywheel confirmation with clean vote-flip support
  and synchronous write-through into ``InMemorySeedFallback`` so failover never regresses.

All SQL queries use strict ClickHouse named parameter binding (``{param:Type}``)
with zero f-string interpolation in SQL to keep Aikido/Bandit (``ruff S608``)
completely clean.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import threading
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from app.security import is_pii_key, redact_pii_dict, redact_pii_text

log = logging.getLogger("clickhouse_store")

ALPHA_PRIOR = 10.0
DEFAULT_CIRCUIT_COOLDOWN_S = 15.0
DEFAULT_REF_CACHE_TTL_S = 300.0
_LOOPBACK_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FALLBACK_PATH = REPO_ROOT / "data_seed" / "fallback_demo_plzs.json"
ENV_PATH = REPO_ROOT / ".env"

log = logging.getLogger("clickhouse_store")

EngineMode = Literal["cloud", "local", "fallback_json"]
CircuitState = Literal["closed", "open", "half_open"]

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
# Parameterized ClickHouse SQL Statements (Zero string interpolation!)
# ---------------------------------------------------------------------------

_SQL_SELECT_ONE = "SELECT 1"

# Single-CTE parameterized D3 context query (replaces 8-10 sequential WAN round-trips).
# Every scalar CTE lookup wraps in coalesce(nullIf(toString((SELECT ... LIMIT 1)), ''), ...)
# for ClickHouse 24+/25+ strict Nullable/LowCardinality supertype safety on zero-row results.
_SQL_D3_CONTEXT_SINGLE_CTE = """
WITH
    plz_match AS (
        SELECT
            toUInt8(1) AS _k,
            toUInt8(1) AS plz_found,
            plz AS plz_code,
            city AS plz_city,
            CAST(bundesland AS String) AS plz_bundesland,
            lat AS plz_lat,
            lon AS plz_lon,
            CAST(gitter_id_1km AS String) AS plz_gitter_id_1km
        FROM ref_plz_de
        WHERE plz = {plz:String}
           OR ({has_prefix3:UInt8} = 1 AND startsWith(plz, {prefix3:String}))
        ORDER BY (plz = {plz:String}) DESC, plz ASC
        LIMIT 1
    ),
    resolved_gitter AS (
        SELECT
            if(
                {req_gitter_id:String} != '',
                {req_gitter_id:String},
                coalesce(nullIf(toString((SELECT plz_gitter_id_1km FROM plz_match LIMIT 1)), ''), '')
            ) AS target_gitter
    ),
    zensus_match AS (
        SELECT
            toUInt8(1) AS _k,
            toUInt8(1) AS zensus_found,
            gitter_id_1km AS z_gitter_id_1km,
            plz AS z_plz,
            building_count AS z_building_count,
            share_pre_1919 AS z_share_pre_1919,
            share_1919_1948 AS z_share_1919_1948,
            share_1949_1957 AS z_share_1949_1957,
            share_1958_1968 AS z_share_1958_1968,
            share_1969_1978 AS z_share_1969_1978,
            share_1979_1983 AS z_share_1979_1983,
            share_1984_1994 AS z_share_1984_1994,
            share_1995_2001 AS z_share_1995_2001,
            share_2002_2009 AS z_share_2002_2009,
            share_2010_plus AS z_share_2010_plus,
            CAST(dominant_era_bucket AS String) AS z_dominant_era_bucket,
            share_gas AS z_share_gas,
            share_oil AS z_share_oil,
            share_hp AS z_share_hp,
            share_district AS z_share_district,
            share_sfh AS z_share_sfh
        FROM ref_zensus2022_1km
        WHERE (
            coalesce(nullIf(toString((SELECT target_gitter FROM resolved_gitter LIMIT 1)), ''), '') != ''
            AND gitter_id_1km = coalesce(nullIf(toString((SELECT target_gitter FROM resolved_gitter LIMIT 1)), ''), '')
        )
           OR plz = {plz:String}
           OR ({has_prefix3:UInt8} = 1 AND startsWith(plz, {prefix3:String}))
        ORDER BY
            (
                coalesce(nullIf(toString((SELECT target_gitter FROM resolved_gitter LIMIT 1)), ''), '') != ''
                AND gitter_id_1km = coalesce(nullIf(toString((SELECT target_gitter FROM resolved_gitter LIMIT 1)), ''), '')
            ) DESC,
            (plz = {plz:String}) DESC,
            plz ASC
        LIMIT 1
    ),
    era_match AS (
        SELECT
            toUInt8(1) AS _k,
            toUInt8(1) AS era_found,
            CAST(era_bucket AS String) AS era_bucket_str,
            u_wall AS era_u_wall,
            baseline_kwh_m2a AS era_baseline_kwh_m2a,
            p_prior_meter_swap AS era_p_prior_meter_swap,
            p_prior_asbestos AS era_p_prior_asbestos,
            p_prior_tnc AS era_p_prior_tnc,
            layout_hint AS era_layout_hint
        FROM ref_era_building_priors
        WHERE era_bucket = {req_era_bucket:String}
           OR era_bucket = coalesce(
                nullIf(toString((SELECT z_dominant_era_bucket FROM zensus_match LIMIT 1)), ''),
                '1958_1968'
           )
        ORDER BY (era_bucket = {req_era_bucket:String}) DESC
        LIMIT 1
    ),
    resolved_era_cte AS (
        SELECT
            coalesce(
                nullIf(toString((SELECT era_bucket_str FROM era_match LIMIT 1)), ''),
                nullIf({req_era_bucket:String}, ''),
                nullIf(toString((SELECT z_dominant_era_bucket FROM zensus_match LIMIT 1)), ''),
                '1958_1968'
            ) AS resolved_era
    ),
    mastr_match AS (
        SELECT
            toUInt8(1) AS _k,
            toUInt8(1) AS mastr_found,
            plz AS m_plz,
            CAST(vnb_mastr_id AS String) AS m_vnb_mastr_id,
            CAST(vnb_name AS String) AS m_vnb_name,
            pv_count AS m_pv_count,
            balcony_solar_count AS m_balcony_solar_count,
            battery_count AS m_battery_count,
            pv_total_kwp AS m_pv_total_kwp,
            if(plz = {plz:String}, 'exact_5digit', 'prefix_3digit') AS m_match_level
        FROM ref_plz_mastr_context
        WHERE plz = {plz:String}
           OR ({has_prefix3:UInt8} = 1 AND startsWith(plz, {prefix3:String}))
        ORDER BY (plz = {plz:String}) DESC, plz ASC
        LIMIT 1
    ),
    vnb_match AS (
        SELECT
            toUInt8(1) AS _k,
            toUInt8(1) AS vnb_found,
            toString(vnb_mastr_id) AS v_vnb_mastr_id,
            vnb_name AS v_vnb_name,
            toString(tab_edition) AS v_tab_edition,
            toString(preferred_control_box) AS v_preferred_control_box,
            toString(apz_strictness) AS v_apz_strictness,
            sls_default_amps AS v_sls_default_amps,
            modul1_discount_eur AS v_modul1_discount_eur,
            notes AS v_notes
        FROM ref_vnb_tab_profiles
        WHERE vnb_mastr_id = coalesce(
            nullIf(toString((SELECT m_vnb_mastr_id FROM mastr_match LIMIT 1)), ''),
            ''
        )
        LIMIT 1
    ),
    posteriors_agg AS (
        SELECT
            toString(rule_code) AS rule_code_str,
            greatest(0, toInt64(sum(live_confirmed_count))) AS live_confirmed_count,
            greatest(0, toInt64(sum(live_verified_count))) AS live_verified_count
        FROM regional_risk_posterior
        WHERE plz = {plz:String}
          AND era_bucket = coalesce(
              nullIf(toString((SELECT resolved_era FROM resolved_era_cte LIMIT 1)), ''),
              '1958_1968'
          )
        GROUP BY rule_code_str
    ),
    posteriors_pack AS (
        SELECT
            toUInt8(1) AS _k,
            groupArray(
                (toString(rule_code_str), live_confirmed_count, live_verified_count)
            ) AS post_entries
        FROM posteriors_agg
    ),
    resolved_coords AS (
        SELECT
            if(
                {has_req_lat:UInt8} = 1,
                {q_lat:Float64},
                if(
                    coalesce((SELECT plz_found FROM plz_match LIMIT 1), 0) = 1,
                    coalesce((SELECT plz_lat FROM plz_match LIMIT 1), 51.1657),
                    51.1657
                )
            ) AS target_lat,
            if(
                {has_req_lon:UInt8} = 1,
                {q_lon:Float64},
                if(
                    coalesce((SELECT plz_found FROM plz_match LIMIT 1), 0) = 1,
                    coalesce((SELECT plz_lon FROM plz_match LIMIT 1), 10.4515),
                    10.4515
                )
            ) AS target_lon
    ),
    street_twin_agg AS (
        SELECT
            toUInt8(1) AS _k,
            toUInt64(count()) AS twin_count,
            toUInt64(sum(meter_swap_confirmed)) AS twin_meter_swap_count,
            toUInt64(sum(asbestos_confirmed)) AS twin_asbestos_count,
            toUInt64(sum(tnc_confirmed)) AS twin_tnc_count,
            coalesce(
                nullIf(
                    toString(arrayElement(topKIf(1)(toString(roof_tile_type), roof_tile_type != ''), 1)),
                    ''
                ),
                ''
            ) AS twin_common_roof_tile
        FROM verified_house_twins
        WHERE era_bucket = coalesce(
                nullIf(toString((SELECT resolved_era FROM resolved_era_cte LIMIT 1)), ''),
                '1958_1968'
            )
          AND geoDistance(
                lon_approx,
                lat_approx,
                coalesce((SELECT target_lon FROM resolved_coords LIMIT 1), 10.4515),
                coalesce((SELECT target_lat FROM resolved_coords LIMIT 1), 51.1657)
            ) <= 500
    )
SELECT
    plz_match.plz_found AS plz_found,
    plz_match.plz_code AS plz_code,
    plz_match.plz_city AS plz_city,
    plz_match.plz_bundesland AS plz_bundesland,
    plz_match.plz_lat AS plz_lat,
    plz_match.plz_lon AS plz_lon,
    plz_match.plz_gitter_id_1km AS plz_gitter_id_1km,
    zensus_match.zensus_found AS zensus_found,
    zensus_match.z_gitter_id_1km AS z_gitter_id_1km,
    zensus_match.z_plz AS z_plz,
    zensus_match.z_building_count AS z_building_count,
    zensus_match.z_share_pre_1919 AS z_share_pre_1919,
    zensus_match.z_share_1919_1948 AS z_share_1919_1948,
    zensus_match.z_share_1949_1957 AS z_share_1949_1957,
    zensus_match.z_share_1958_1968 AS z_share_1958_1968,
    zensus_match.z_share_1969_1978 AS z_share_1969_1978,
    zensus_match.z_share_1979_1983 AS z_share_1979_1983,
    zensus_match.z_share_1984_1994 AS z_share_1984_1994,
    zensus_match.z_share_1995_2001 AS z_share_1995_2001,
    zensus_match.z_share_2002_2009 AS z_share_2002_2009,
    zensus_match.z_share_2010_plus AS z_share_2010_plus,
    zensus_match.z_dominant_era_bucket AS z_dominant_era_bucket,
    zensus_match.z_share_gas AS z_share_gas,
    zensus_match.z_share_oil AS z_share_oil,
    zensus_match.z_share_hp AS z_share_hp,
    zensus_match.z_share_district AS z_share_district,
    zensus_match.z_share_sfh AS z_share_sfh,
    era_match.era_found AS era_found,
    era_match.era_bucket_str AS era_bucket_str,
    era_match.era_u_wall AS era_u_wall,
    era_match.era_baseline_kwh_m2a AS era_baseline_kwh_m2a,
    era_match.era_p_prior_meter_swap AS era_p_prior_meter_swap,
    era_match.era_p_prior_asbestos AS era_p_prior_asbestos,
    era_match.era_p_prior_tnc AS era_p_prior_tnc,
    era_match.era_layout_hint AS era_layout_hint,
    mastr_match.mastr_found AS mastr_found,
    mastr_match.m_plz AS m_plz,
    mastr_match.m_vnb_mastr_id AS m_vnb_mastr_id,
    mastr_match.m_vnb_name AS m_vnb_name,
    mastr_match.m_pv_count AS m_pv_count,
    mastr_match.m_balcony_solar_count AS m_balcony_solar_count,
    mastr_match.m_battery_count AS m_battery_count,
    mastr_match.m_pv_total_kwp AS m_pv_total_kwp,
    mastr_match.m_match_level AS m_match_level,
    vnb_match.vnb_found AS vnb_found,
    vnb_match.v_vnb_mastr_id AS v_vnb_mastr_id,
    vnb_match.v_vnb_name AS v_vnb_name,
    vnb_match.v_tab_edition AS v_tab_edition,
    vnb_match.v_preferred_control_box AS v_preferred_control_box,
    vnb_match.v_apz_strictness AS v_apz_strictness,
    vnb_match.v_sls_default_amps AS v_sls_default_amps,
    vnb_match.v_modul1_discount_eur AS v_modul1_discount_eur,
    vnb_match.v_notes AS v_notes,
    posteriors_pack.post_entries AS post_entries,
    street_twin_agg.twin_count AS twin_count,
    street_twin_agg.twin_meter_swap_count AS twin_meter_swap_count,
    street_twin_agg.twin_asbestos_count AS twin_asbestos_count,
    street_twin_agg.twin_tnc_count AS twin_tnc_count,
    street_twin_agg.twin_common_roof_tile AS twin_common_roof_tile
FROM (SELECT toUInt8(1) AS _k) AS base
LEFT JOIN plz_match USING (_k)
LEFT JOIN zensus_match USING (_k)
LEFT JOIN era_match USING (_k)
LEFT JOIN mastr_match USING (_k)
LEFT JOIN vnb_match USING (_k)
LEFT JOIN posteriors_pack USING (_k)
LEFT JOIN street_twin_agg USING (_k)
"""

# Single-CTE precheck for record_flag_confirmation(): fetches zensus + era + deduplicated
# posterior counts + existing (visit_id, rule_code) disposition in ONE WAN round-trip.
_SQL_FLAG_CONFIRM_PRECHECK = """
WITH
    zensus_match AS (
        SELECT
            toUInt8(1) AS _k,
            toUInt8(1) AS zensus_found,
            gitter_id_1km AS z_gitter_id_1km,
            plz AS z_plz,
            building_count AS z_building_count,
            share_pre_1919 AS z_share_pre_1919,
            share_1919_1948 AS z_share_1919_1948,
            share_1949_1957 AS z_share_1949_1957,
            share_1958_1968 AS z_share_1958_1968,
            share_1969_1978 AS z_share_1969_1978,
            share_1979_1983 AS z_share_1979_1983,
            share_1984_1994 AS z_share_1984_1994,
            share_1995_2001 AS z_share_1995_2001,
            share_2002_2009 AS z_share_2002_2009,
            share_2010_plus AS z_share_2010_plus,
            CAST(dominant_era_bucket AS String) AS z_dominant_era_bucket,
            share_gas AS z_share_gas,
            share_oil AS z_share_oil,
            share_hp AS z_share_hp,
            share_district AS z_share_district,
            share_sfh AS z_share_sfh
        FROM ref_zensus2022_1km
        WHERE plz = {plz:String}
           OR ({has_prefix3:UInt8} = 1 AND startsWith(plz, {prefix3:String}))
        ORDER BY (plz = {plz:String}) DESC, plz ASC
        LIMIT 1
    ),
    era_match AS (
        SELECT
            toUInt8(1) AS _k,
            toUInt8(1) AS era_found,
            CAST(era_bucket AS String) AS era_bucket_str,
            u_wall AS era_u_wall,
            baseline_kwh_m2a AS era_baseline_kwh_m2a,
            p_prior_meter_swap AS era_p_prior_meter_swap,
            p_prior_asbestos AS era_p_prior_asbestos,
            p_prior_tnc AS era_p_prior_tnc,
            layout_hint AS era_layout_hint
        FROM ref_era_building_priors
        WHERE era_bucket = {era_bucket:String}
        LIMIT 1
    ),
    rule_posteriors AS (
        SELECT
            toUInt8(1) AS _k,
            greatest(0, toInt64(sum(live_confirmed_count))) AS live_confirmed_count,
            greatest(0, toInt64(sum(live_verified_count))) AS live_verified_count
        FROM regional_risk_posterior
        WHERE plz = {plz:String}
          AND era_bucket = {era_bucket:String}
          AND rule_code = {rule_code:String}
    ),
    visit_vote AS (
        SELECT
            toUInt8(1) AS _k,
            toUInt8(if(count() > 0, 1, 0)) AS has_existing_vote,
            coalesce(nullIf(toString(argMax(plz, (event_ts, event_id))), ''), '') AS existing_plz,
            coalesce(nullIf(toString(argMax(era_bucket, (event_ts, event_id))), ''), '') AS existing_era_bucket,
            toUInt8(argMax(confirmed, (event_ts, event_id))) AS existing_confirmed
        FROM visit_events
        WHERE rule_code = {rule_code:String}
          AND visit_id = {visit_id:String}
          AND event_type IN ('flag_confirmation', 'flag_confirmation_override')
          AND provenance_type = 'live_verified_visit'
    )
SELECT
    zensus_match.zensus_found AS zensus_found,
    zensus_match.z_gitter_id_1km AS z_gitter_id_1km,
    zensus_match.z_plz AS z_plz,
    zensus_match.z_building_count AS z_building_count,
    zensus_match.z_share_pre_1919 AS z_share_pre_1919,
    zensus_match.z_share_1919_1948 AS z_share_1919_1948,
    zensus_match.z_share_1949_1957 AS z_share_1949_1957,
    zensus_match.z_share_1958_1968 AS z_share_1958_1968,
    zensus_match.z_share_1969_1978 AS z_share_1969_1978,
    zensus_match.z_share_1979_1983 AS z_share_1979_1983,
    zensus_match.z_share_1984_1994 AS z_share_1984_1994,
    zensus_match.z_share_1995_2001 AS z_share_1995_2001,
    zensus_match.z_share_2002_2009 AS z_share_2002_2009,
    zensus_match.z_share_2010_plus AS z_share_2010_plus,
    zensus_match.z_dominant_era_bucket AS z_dominant_era_bucket,
    zensus_match.z_share_gas AS z_share_gas,
    zensus_match.z_share_oil AS z_share_oil,
    zensus_match.z_share_hp AS z_share_hp,
    zensus_match.z_share_district AS z_share_district,
    zensus_match.z_share_sfh AS z_share_sfh,
    era_match.era_found AS era_found,
    era_match.era_bucket_str AS era_bucket_str,
    era_match.era_u_wall AS era_u_wall,
    era_match.era_baseline_kwh_m2a AS era_baseline_kwh_m2a,
    era_match.era_p_prior_meter_swap AS era_p_prior_meter_swap,
    era_match.era_p_prior_asbestos AS era_p_prior_asbestos,
    era_match.era_p_prior_tnc AS era_p_prior_tnc,
    era_match.era_layout_hint AS era_layout_hint,
    rule_posteriors.live_confirmed_count AS live_confirmed_count,
    rule_posteriors.live_verified_count AS live_verified_count,
    visit_vote.has_existing_vote AS has_existing_vote,
    visit_vote.existing_plz AS existing_plz,
    visit_vote.existing_era_bucket AS existing_era_bucket,
    visit_vote.existing_confirmed AS existing_confirmed
FROM (SELECT toUInt8(1) AS _k) AS base
LEFT JOIN zensus_match USING (_k)
LEFT JOIN era_match USING (_k)
LEFT JOIN rule_posteriors USING (_k)
LEFT JOIN visit_vote USING (_k)
"""

_SQL_STATUTORY_RULES = """
SELECT
    toString(rule_code) AS rule_code,
    toString(rule_domain) AS rule_domain,
    title_en,
    norm_ref,
    toString(severity) AS severity,
    prior_activation_threshold,
    cost_delta_eur_min,
    cost_delta_eur_max,
    delay_weeks_max,
    decision_q_id,
    toString(decision_q_type) AS decision_q_type,
    decision_q_instructions,
    decision_q_criteria_json,
    target_canonical_keys,
    action_prompt_en
FROM ref_statutory_rules_de
ORDER BY rule_code ASC
"""

_SQL_HP_ARCHETYPES = """
SELECT
    toString(archetype_id) AS archetype_id,
    toString(manufacturer) AS manufacturer,
    model_name,
    lwa_day_db,
    lwa_night_db,
    toString(refrigerant) AS refrigerant,
    elec_max_kw,
    thermal_nominal_kw
FROM ref_hp_acoustic_archetypes
ORDER BY archetype_id ASC
"""

_SQL_EVAL_LEADERBOARD_ALL = """
SELECT
    suite_id,
    model_name,
    sum(run_count) AS runs,
    round(sum(sum_field_accuracy) / greatest(sum(run_count), 1), 4) AS avg_field_accuracy,
    round(sum(sum_flag_recall) / greatest(sum(run_count), 1), 4) AS avg_flag_recall,
    sum(total_false_positives) AS false_positives,
    sum(total_hallucinated_fields) AS hallucinated_fields,
    round(sum(sum_latency_ms) / greatest(sum(run_count), 1), 1) AS avg_latency_ms,
    round(sum(total_cost_usd), 6) AS total_cost_usd
FROM eval_leaderboard_state
GROUP BY suite_id, model_name
ORDER BY avg_field_accuracy DESC, avg_latency_ms ASC
"""

_SQL_EVAL_LEADERBOARD_SUITE = """
SELECT
    suite_id,
    model_name,
    sum(run_count) AS runs,
    round(sum(sum_field_accuracy) / greatest(sum(run_count), 1), 4) AS avg_field_accuracy,
    round(sum(sum_flag_recall) / greatest(sum(run_count), 1), 4) AS avg_flag_recall,
    sum(total_false_positives) AS false_positives,
    sum(total_hallucinated_fields) AS hallucinated_fields,
    round(sum(sum_latency_ms) / greatest(sum(run_count), 1), 1) AS avg_latency_ms,
    round(sum(total_cost_usd), 6) AS total_cost_usd
FROM eval_leaderboard_state
WHERE suite_id = {suite_id:String}
GROUP BY suite_id, model_name
ORDER BY avg_field_accuracy DESC, avg_latency_ms ASC
"""

_SQL_CALIBRATION_BINS = """
SELECT
    confidence_bin,
    sum(sample_count) AS sample_count,
    sum(correct_count) AS correct_count,
    sum(prob_sum) AS prob_sum,
    sum(call_count) AS call_count,
    sum(total_cost_usd) AS total_cost_usd,
    sum(total_baseline_cost_usd) AS total_baseline_cost_usd
FROM decision_calibration_bins
GROUP BY confidence_bin
ORDER BY confidence_bin ASC
"""

# Static parameterized GDPR lightweight DELETE statements (zero f-string SQL).
_SQL_DELETE_VISIT_EVENTS = "DELETE FROM visit_events WHERE visit_id = {visit_id:String}"
_SQL_DELETE_DECISION_EVENTS = "DELETE FROM decision_events WHERE visit_id = {visit_id:String}"
_SQL_DELETE_DECISION_OUTCOMES = "DELETE FROM decision_outcomes WHERE visit_id = {visit_id:String}"
_SQL_DELETE_VERIFIED_HOUSE_TWINS = (
    "DELETE FROM verified_house_twins WHERE visit_id = {visit_id:String}"
)
_SQL_DELETE_EVAL_RUNS = "DELETE FROM eval_runs WHERE visit_id = {visit_id:String}"

_DELETE_VISIT_SQL_STATEMENTS: tuple[tuple[str, str], ...] = (
    ("visit_events", _SQL_DELETE_VISIT_EVENTS),
    ("decision_events", _SQL_DELETE_DECISION_EVENTS),
    ("decision_outcomes", _SQL_DELETE_DECISION_OUTCOMES),
    ("verified_house_twins", _SQL_DELETE_VERIFIED_HOUSE_TWINS),
    ("eval_runs", _SQL_DELETE_EVAL_RUNS),
)
# One eval run = one row in the existing eval_runs table (no DDL change on Cloud):
# visit_id holds the comma-joined visit ids, prompt_version the run mode (fast/live),
# hallucinated_fields the invented answers, run_ts the creation time.
_SQL_LATEST_EVAL_RUN = """
SELECT
    run_id,
    suite_id,
    run_ts,
    visit_id,
    model_name,
    prompt_version,
    field_accuracy,
    flag_recall,
    false_positives,
    hallucinated_fields,
    latency_ms,
    details_json
FROM eval_runs
WHERE suite_id = {suite_id:String}
ORDER BY run_ts DESC
LIMIT 1
"""

EVAL_RUN_COLUMNS: tuple[str, ...] = (
    "run_id",
    "suite_id",
    "visit_id",
    "model_name",
    "prompt_version",
    "run_ts",
    "field_accuracy",
    "flag_recall",
    "false_positives",
    "hallucinated_fields",
    "latency_ms",
    "cost_usd",
    "details_json",
)
DEFAULT_EVAL_SUITE_ID = "eval-visits-v1"
DEFAULT_EVAL_RUNS_PATH = REPO_ROOT / "cache" / "eval_runs.json"
_EVAL_RUNS_KEEP = 50


def _eval_runs_path_from_env() -> Path:
    raw = os.environ.get("EVAL_RUNS_FALLBACK_PATH", "").strip()
    return Path(raw) if raw else DEFAULT_EVAL_RUNS_PATH


def eval_run_table_row(run: dict[str, Any]) -> list[Any]:
    """Map an API-shaped eval run onto the eval_runs column order (EVAL_RUN_COLUMNS)."""
    created = datetime.fromisoformat(str(run["created_at"]))
    return [
        str(run["run_id"]),
        str(run["suite_id"]),
        ",".join(str(v) for v in run["visits"]),
        str(run.get("model_name", "")),
        str(run["mode"]),
        created,
        float(run["field_accuracy"]),
        float(run["flag_recall"]),
        int(run["false_positives"]),
        int(run["invented_answers"]),
        int(run.get("latency_ms", 0)),
        0.0,
        json.dumps(run.get("details") or {}, ensure_ascii=False),
    ]


def eval_run_from_table_row(row: dict[str, Any]) -> dict[str, Any]:
    """Inverse of eval_run_table_row for a named-result row from _SQL_LATEST_EVAL_RUN."""
    created = row.get("run_ts")
    if isinstance(created, datetime):
        if created.tzinfo is None:
            created = created.replace(tzinfo=UTC)
        created_iso = created.isoformat()
    else:
        created_iso = str(created)
    try:
        details = json.loads(row.get("details_json") or "{}")
    except (TypeError, json.JSONDecodeError):
        details = {}
    visits_raw = str(row.get("visit_id") or "")
    return {
        "run_id": str(row.get("run_id", "")),
        "suite_id": str(row.get("suite_id", "")),
        "created_at": created_iso,
        "visits": [v for v in visits_raw.split(",") if v],
        "mode": str(row.get("prompt_version", "")),
        "model_name": str(row.get("model_name", "")),
        "field_accuracy": round(float(row.get("field_accuracy", 0.0)), 4),
        "flag_recall": round(float(row.get("flag_recall", 0.0)), 4),
        "false_positives": int(row.get("false_positives", 0)),
        "invented_answers": int(row.get("hallucinated_fields", 0)),
        "latency_ms": int(row.get("latency_ms", 0)),
        "details": details if isinstance(details, dict) else {},
    }


# ---------------------------------------------------------------------------
# Pure Math, Security & Domain Helpers
# ---------------------------------------------------------------------------


def _scrub_json_payload(raw_json: str) -> str:
    """Scrub PII keys and free-text contact data from JSON strings before persistence."""
    if not raw_json:
        return "{}"
    try:
        parsed = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        return redact_pii_text(str(raw_json))
    if isinstance(parsed, dict):
        return json.dumps(redact_pii_dict(parsed), ensure_ascii=False)
    # Reuse app.security's recursive dict/list/string redactor on non-dict JSON values.
    return json.dumps(redact_pii_dict({"_": parsed})["_"], ensure_ascii=False)


def _scrub_decision_label(question_id: str, label: str) -> str:
    """Scrub PII from decision labels, fully redacting PII-keyed questions."""
    if not label:
        return ""
    if is_pii_key(question_id):
        return "[REDACTED]"
    return redact_pii_text(label)


def _load_dotenv_into_env() -> None:
    if not ENV_PATH.is_file():
        return
    for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        # Only ClickHouse settings: re-importing every key would resurrect env vars tests or ops removed.
        if key.startswith("CLICKHOUSE_") and key not in os.environ:
            os.environ[key] = val


def compute_rule_prior(
    rule_code: str,
    era_prior: dict[str, Any],
    zensus_cell: dict[str, Any],
) -> float:
    """Compute transparent baseline prior probability p0 for a rule from TABULA/Zensus priors."""
    era_bucket = str(era_prior.get("era_bucket", "1958_1968"))
    p_meter = float(era_prior.get("p_prior_meter_swap", 0.50))
    p_asbestos = float(era_prior.get("p_prior_asbestos", 0.20))
    p_tnc = float(era_prior.get("p_prior_tnc", 0.15))
    share_sfh = float(zensus_cell.get("share_sfh", 0.45))
    share_fossil = min(
        0.95,
        float(zensus_cell.get("share_oil", 0.15)) + float(zensus_cell.get("share_gas", 0.45)),
    )

    if rule_code == "VDE4100-TNC":
        return round(p_tnc, 4)
    if rule_code == "VDE4100-OPENDOOR":
        return 0.35
    if rule_code.startswith("VDE4100-"):
        return round(p_meter, 4)
    if rule_code.startswith("TRGS519-"):
        return round(p_asbestos, 4)
    if rule_code == "HERITAGE-DENKMALSCHUTZ":
        if era_bucket == "pre_1919":
            return 0.45
        if era_bucket == "1919_1948":
            return 0.18
        return 0.05
    if rule_code == "ENWG14A-CONTROLLABLE":
        return 0.65
    if rule_code == "ENWG14A-MODUL2-METER":
        return 0.35
    if rule_code == "EEG9-SOLARSPITZEN":
        return 0.60
    if rule_code.startswith("TALAERM-"):
        return 0.42 if share_sfh < 0.50 else 0.28
    if rule_code == "DIN378-R290-SCHUTZBEREICH":
        return 0.35
    if rule_code == "HAK-35A-CAPACITY":
        return round(min(0.80, p_meter * 0.70), 4)
    if rule_code == "ROOF-BIBERSCHWANZ-SLATE":
        return 0.40 if era_bucket in {"pre_1919", "1919_1948"} else 0.20
    if rule_code == "SCAFFOLD-2M-DROP":
        return 0.30
    if rule_code == "HOTWATER-NO-TANK":
        return 0.35 if era_bucket in {"pre_1919", "1919_1948", "1949_1957", "1958_1968"} else 0.22
    if rule_code == "KFW458-UMFELD":
        return round(share_fossil, 4)
    if rule_code == "PASSAGE-CELLAR-STAIRS":
        return 0.45 if era_bucket in {"pre_1919", "1919_1948", "1949_1957"} else 0.25
    return 0.25


def empirical_bayes_posterior(
    prior_prob: float,
    live_confirmed_count: int,
    live_verified_count: int,
    alpha_prior: float = ALPHA_PRIOR,
) -> float:
    """Compute Beta-Binomial Empirical-Bayes posterior with transparent alpha0 pseudo-count."""
    denom = alpha_prior + float(live_verified_count)
    if denom <= 0.0:
        return round(prior_prob, 4)
    val = (alpha_prior * prior_prob + float(live_confirmed_count)) / denom
    return round(max(0.0, min(1.0, val)), 4)


def _summarize_calibration_bins(bin_rows: list[dict[str, Any]]) -> dict[str, Any]:
    total_samples = 0
    weighted_gap = 0.0
    total_cost = 0.0
    total_baseline = 0.0
    formatted_bins: list[dict[str, Any]] = []

    for row in bin_rows:
        n = int(row.get("sample_count", 0))
        correct = int(row.get("correct_count", 0))
        prob_sum = float(row.get("prob_sum", 0.0))
        cost = float(row.get("total_cost_usd", 0.0))
        baseline = float(row.get("total_baseline_cost_usd", 0.0))
        total_cost += cost
        total_baseline += baseline
        if n <= 0:
            continue
        acc = correct / n
        conf = prob_sum / n
        gap = abs(acc - conf)
        total_samples += n
        weighted_gap += n * gap
        formatted_bins.append(
            {
                "bin": int(row["confidence_bin"]),
                "sample_count": n,
                "accuracy": round(acc, 4),
                "avg_confidence": round(conf, 4),
                "abs_gap": round(gap, 4),
            }
        )

    ece = round(weighted_gap / total_samples, 4) if total_samples > 0 else 0.0
    cost_saved = round(max(0.0, total_baseline - total_cost), 6)
    cost_saved_pct = (
        round((cost_saved / total_baseline) * 100.0, 2) if total_baseline > 0.0 else 0.0
    )
    return {
        "ece_10bin": ece,
        "total_samples": total_samples,
        "bins": formatted_bins,
        "total_cost_usd": round(total_cost, 6),
        "total_baseline_cost_usd": round(total_baseline, 6),
        "cost_saved_usd": cost_saved,
        "cost_saved_pct": cost_saved_pct,
    }


def round_privacy_coord(val: float) -> float:
    """Round WGS84 coordinate to 3 decimal places (~100 m privacy grid, zero PII)."""
    return round(float(val), 3)


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute WGS84 great-circle distance in meters (matches ClickHouse geoDistance)."""
    earth_radius_m = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    )
    return 2.0 * earth_radius_m * math.asin(min(1.0, math.sqrt(a)))


def _build_street_twin_payload(
    *,
    resolved_era: str,
    neighbor_count: int,
    meter_swap_sum: int,
    asbestos_sum: int,
    tnc_sum: int,
    common_roof_tile: str | None,
    query_elapsed_ms: float,
) -> dict[str, Any]:
    if neighbor_count <= 0:
        confirmed_rates = {
            "VDE4100-APZ-RFZ": 0.0,
            "TRGS519-CORRUGATED": 0.0,
            "VDE4100-TNC": 0.0,
        }
        tile_val: str | None = None
    else:
        confirmed_rates = {
            "VDE4100-APZ-RFZ": round(meter_swap_sum / neighbor_count, 4),
            "TRGS519-CORRUGATED": round(asbestos_sum / neighbor_count, 4),
            "VDE4100-TNC": round(tnc_sum / neighbor_count, 4),
        }
        tile_val = common_roof_tile or None
    return {
        "radius_m": 500,
        "era_bucket": resolved_era,
        "neighbor_count": int(neighbor_count),
        "confirmed_rates": confirmed_rates,
        "common_roof_tile": tile_val,
        "query_elapsed_ms": round(float(query_elapsed_ms), 3),
        "provenance": "anonymized_street_twin_geodistance",
    }


def _aggregate_fallback_bins(decision_outcomes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    bins_agg: dict[int, dict[str, Any]] = {}
    for out in decision_outcomes:
        cbin = int(out["confidence_bin"])
        first_flag = int(out.get("is_first_in_call", 1))
        entry = bins_agg.setdefault(
            cbin,
            {
                "confidence_bin": cbin,
                "sample_count": 0,
                "correct_count": 0,
                "prob_sum": 0.0,
                "call_count": 0,
                "total_cost_usd": 0.0,
                "total_baseline_cost_usd": 0.0,
            },
        )
        entry["sample_count"] += 1
        entry["correct_count"] += int(out["is_correct"])
        entry["prob_sum"] += float(out["predicted_prob"])
        if first_flag == 1:
            entry["call_count"] += 1
            entry["total_cost_usd"] += float(out.get("cost_usd", 0.0))
            entry["total_baseline_cost_usd"] += float(
                out.get("baseline_all_llm_cost_usd", 0.0)
            )
    return [bins_agg[k] for k in sorted(bins_agg.keys())]


def _compute_calibrated_thresholds(
    bin_rows: list[dict[str, Any]],
    *,
    min_samples: int = 20,
    target_precision: float = 0.95,
    engine_mode: EngineMode = "fallback_json",
    elapsed_ms: float = 0.0,
) -> dict[str, Any]:
    """Compute conformal tau_fill thresholds per confidence decile [0..9]."""
    counts = {b: 0 for b in range(10)}
    corrects = {b: 0 for b in range(10)}
    for row in bin_rows:
        cbin = int(row.get("confidence_bin", 0))
        if 0 <= cbin <= 9:
            counts[cbin] += int(row.get("sample_count", 0))
            corrects[cbin] += int(row.get("correct_count", 0))

    total_samples = sum(counts.values())
    bin_precisions: list[dict[str, Any]] = []
    for b in range(10):
        n = counts[b]
        c = corrects[b]
        prec = round(c / n, 4) if n > 0 else None
        bin_precisions.append(
            {
                "bin": b,
                "lower_bound": round(b * 0.10, 2),
                "sample_count": n,
                "correct_count": c,
                "precision": prec,
            }
        )

    if total_samples < min_samples:
        return {
            "tau_fill_standard": 0.82,
            "tau_fill_grid": 0.90,
            "target_precision": float(target_precision),
            "min_samples": int(min_samples),
            "total_samples": total_samples,
            "calibrated": False,
            "selected_bin": None,
            "bin_precisions": bin_precisions,
            "engine_mode": engine_mode,
            "server_elapsed_ms": round(float(elapsed_ms), 3),
        }

    selected_bin: int | None = None
    for b in (8, 9):
        n_bin = counts[b]
        tail_samples = sum(counts[k] for k in range(b, 10))
        if n_bin > 0 and tail_samples >= 5:
            precision = corrects[b] / n_bin
            if precision >= target_precision:
                selected_bin = b
                break

    if selected_bin is not None:
        raw_tau = selected_bin * 0.10
        tau_std = round(max(0.80, min(0.94, raw_tau)), 4)
        tau_grid = round(max(0.88, min(0.95, raw_tau + (0.08 if selected_bin == 8 else 0.04))), 4)
    else:
        tau_std = 0.94
        tau_grid = 0.95

    return {
        "tau_fill_standard": tau_std,
        "tau_fill_grid": tau_grid,
        "target_precision": float(target_precision),
        "min_samples": int(min_samples),
        "total_samples": total_samples,
        "calibrated": True,
        "selected_bin": selected_bin,
        "bin_precisions": bin_precisions,
        "engine_mode": engine_mode,
        "server_elapsed_ms": round(float(elapsed_ms), 3),
    }


def _default_plz_info(plz: str) -> dict[str, Any]:
    lat, lon = 51.1657, 10.4515
    return {
        "plz": plz,
        "city": "Deutschland",
        "bundesland": "Deutschland",
        "lat": lat,
        "lon": lon,
        "gitter_id_1km": latlon_to_gitter_id_1km(lat, lon),
    }


def _default_zensus_cell(plz: str, gitter_id_1km: str) -> dict[str, Any]:
    return {
        "gitter_id_1km": gitter_id_1km,
        "plz": plz,
        "building_count": 850,
        "share_pre_1919": 0.14,
        "share_1919_1948": 0.10,
        "share_1949_1957": 0.12,
        "share_1958_1968": 0.19,
        "share_1969_1978": 0.16,
        "share_1979_1983": 0.07,
        "share_1984_1994": 0.08,
        "share_1995_2001": 0.05,
        "share_2002_2009": 0.04,
        "share_2010_plus": 0.05,
        "dominant_era_bucket": "1958_1968",
        "share_gas": 0.49,
        "share_oil": 0.24,
        "share_hp": 0.06,
        "share_district": 0.14,
        "share_sfh": 0.56,
    }


def _default_era_prior(era_bucket: str) -> dict[str, Any]:
    return {
        "era_bucket": era_bucket,
        "u_wall": 1.25,
        "baseline_kwh_m2a": 180.0,
        "p_prior_meter_swap": 0.75,
        "p_prior_asbestos": 0.58,
        "p_prior_tnc": 0.45,
        "layout_hint": "Default German residential stock prior.",
    }


def _default_vnb_profile() -> dict[str, Any]:
    return {
        "vnb_mastr_id": "UNMAPPED",
        "vnb_name": "Regional Default VNB",
        "tab_edition": "TAB-2023-DE",
        "preferred_control_box": "BOTH",
        "apz_strictness": "pragmatic",
        "sls_default_amps": 35,
        "modul1_discount_eur": 150.0,
        "known": False,
        "notes": "Unmapped German PLZ; confirm local distribution system operator (VNB) TAB profile.",
    }


def _default_mastr_context(plz: str) -> dict[str, Any]:
    default_vnb = _default_vnb_profile()
    return {
        "plz": plz,
        "vnb_mastr_id": default_vnb["vnb_mastr_id"],
        "vnb_name": default_vnb["vnb_name"],
        "pv_count": 0,
        "balcony_solar_count": 0,
        "battery_count": 0,
        "pv_total_kwp": 0.0,
        "sample_n": 0,
        "known": False,
        "match_level": "default",
    }


def _extract_zensus_from_cte_row(
    row: dict[str, Any],
    plz_clean: str,
    target_gitter: str,
) -> dict[str, Any]:
    if not row.get("zensus_found"):
        return _default_zensus_cell(plz_clean, target_gitter)
    return {
        "gitter_id_1km": str(row.get("z_gitter_id_1km") or target_gitter),
        "plz": str(row.get("z_plz") or plz_clean),
        "building_count": int(row.get("z_building_count") or 0),
        "share_pre_1919": float(row.get("z_share_pre_1919") or 0.0),
        "share_1919_1948": float(row.get("z_share_1919_1948") or 0.0),
        "share_1949_1957": float(row.get("z_share_1949_1957") or 0.0),
        "share_1958_1968": float(row.get("z_share_1958_1968") or 0.0),
        "share_1969_1978": float(row.get("z_share_1969_1978") or 0.0),
        "share_1979_1983": float(row.get("z_share_1979_1983") or 0.0),
        "share_1984_1994": float(row.get("z_share_1984_1994") or 0.0),
        "share_1995_2001": float(row.get("z_share_1995_2001") or 0.0),
        "share_2002_2009": float(row.get("z_share_2002_2009") or 0.0),
        "share_2010_plus": float(row.get("z_share_2010_plus") or 0.0),
        "dominant_era_bucket": str(row.get("z_dominant_era_bucket") or "1958_1968"),
        "share_gas": float(row.get("z_share_gas") or 0.0),
        "share_oil": float(row.get("z_share_oil") or 0.0),
        "share_hp": float(row.get("z_share_hp") or 0.0),
        "share_district": float(row.get("z_share_district") or 0.0),
        "share_sfh": float(row.get("z_share_sfh") or 0.0),
    }


def _extract_era_from_cte_row(
    row: dict[str, Any],
    fallback_era: str,
) -> tuple[str, dict[str, Any]]:
    if not row.get("era_found"):
        return fallback_era, _default_era_prior(fallback_era)
    resolved = str(row.get("era_bucket_str") or fallback_era)
    return resolved, {
        "era_bucket": resolved,
        "u_wall": float(row.get("era_u_wall") or 1.25),
        "baseline_kwh_m2a": float(row.get("era_baseline_kwh_m2a") or 180.0),
        "p_prior_meter_swap": float(row.get("era_p_prior_meter_swap") or 0.75),
        "p_prior_asbestos": float(row.get("era_p_prior_asbestos") or 0.58),
        "p_prior_tnc": float(row.get("era_p_prior_tnc") or 0.45),
        "layout_hint": str(row.get("era_layout_hint") or ""),
    }


def _copy_rules(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for rule in rules:
        copied = dict(rule)
        copied["target_canonical_keys"] = list(copied.get("target_canonical_keys", []))
        out.append(copied)
    return out


def _copy_archetypes(archetypes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [dict(a) for a in archetypes]


# ---------------------------------------------------------------------------
# Tier-3 Offline Parity Backend: InMemorySeedFallback
# ---------------------------------------------------------------------------


class InMemorySeedFallback:
    """Pure-Python offline mirror of ClickHouse D3 tables + live MVs over fallback JSON."""

    def __init__(
        self,
        fallback_path: str | Path | None = None,
        *,
        eval_runs_path: str | Path | None = None,
    ) -> None:
        self._path = Path(fallback_path) if fallback_path else DEFAULT_FALLBACK_PATH
        self._eval_runs_path = Path(eval_runs_path) if eval_runs_path else _eval_runs_path_from_env()
        self._lock = threading.RLock()
        raw = json.loads(self._path.read_text(encoding="utf-8"))

        self._alpha_prior = float(raw.get("alpha_prior", ALPHA_PRIOR))
        self._rules: list[dict[str, Any]] = list(raw.get("ref_statutory_rules_de", []))
        self._hp_archetypes: list[dict[str, Any]] = list(raw.get("ref_hp_acoustic_archetypes", []))
        self._era_by_bucket: dict[str, dict[str, Any]] = {
            r["era_bucket"]: dict(r) for r in raw.get("ref_era_building_priors", [])
        }
        self._vnb_by_id: dict[str, dict[str, Any]] = {
            r["vnb_mastr_id"]: dict(r) for r in raw.get("ref_vnb_tab_profiles", [])
        }
        self._plz_by_code: dict[str, dict[str, Any]] = {
            r["plz"]: dict(r) for r in raw.get("ref_plz_de", [])
        }
        self._zensus_by_plz: dict[str, dict[str, Any]] = {
            r["plz"]: dict(r) for r in raw.get("ref_zensus2022_1km", [])
        }
        self._zensus_by_gitter: dict[str, dict[str, Any]] = {
            r["gitter_id_1km"]: dict(r) for r in raw.get("ref_zensus2022_1km", [])
        }
        self._mastr_by_plz: dict[str, dict[str, Any]] = {
            r["plz"]: dict(r) for r in raw.get("ref_plz_mastr_context", [])
        }

        # Mutable in-memory flywheel & operational stores (mirroring SummingMergeTree MVs).
        # Key: (plz, era_bucket, rule_code) -> [live_confirmed_count, live_verified_count]
        self._posteriors: dict[tuple[str, str, str], list[int]] = {}
        # Idempotency ledger: (visit_id, rule_code) -> (plz, era_bucket, confirmed)
        self._flag_dispositions: dict[tuple[str, str], tuple[str, str, bool]] = {}
        self._visit_events: list[dict[str, Any]] = []
        self._decision_events: list[dict[str, Any]] = []
        self._decision_outcomes: list[dict[str, Any]] = list(raw.get("seed_decision_outcomes", []))
        self._eval_runs: list[dict[str, Any]] = list(raw.get("seed_eval_runs", []))
        self._street_twins: list[dict[str, Any]] = list(raw.get("seed_street_twins", []))

    @property
    def engine_mode(self) -> EngineMode:
        return "fallback_json"

    def warmup(self) -> dict[str, Any]:
        started = time.perf_counter()
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return {
            "ok": True,
            "engine_mode": "fallback_json",
            "elapsed_ms": elapsed_ms,
            "error": None,
        }

    async def warmup_async(self) -> dict[str, Any]:
        return await asyncio.to_thread(self.warmup)

    def sync_posteriors_snapshot(
        self,
        plz: str,
        era_bucket: str,
        live_by_rule: dict[str, tuple[int, int]],
    ) -> None:
        """Mirror a Cloud/Local live posteriors snapshot into fallback RAM."""
        plz_clean = plz.strip()
        with self._lock:
            for rule_code, (live_confirmed, live_verified) in live_by_rule.items():
                self._posteriors[(plz_clean, era_bucket, rule_code)] = [
                    max(0, int(live_confirmed)),
                    max(0, int(live_verified)),
                ]

    def sync_flag_vote(
        self,
        *,
        visit_id: str,
        plz: str,
        era_bucket: str,
        rule_code: str,
        confirmed: bool,
        live_confirmed_count: int,
        live_verified_count: int,
        event_id: str | None = None,
        record_event: bool = True,
    ) -> None:
        """Write-through a Cloud/Local flag disposition & exact posterior counts into fallback RAM."""
        plz_clean = plz.strip()
        with self._lock:
            prev = self._flag_dispositions.get((visit_id, rule_code))
            if prev is not None and (prev[0] != plz_clean or prev[1] != era_bucket):
                old_key = (prev[0], prev[1], rule_code)
                old_conf, old_ver = self._posteriors.get(old_key, [0, 0])
                if old_ver > 0:
                    self._posteriors[old_key] = [
                        max(0, old_conf - (1 if prev[2] else 0)),
                        max(0, old_ver - 1),
                    ]
            self._flag_dispositions[(visit_id, rule_code)] = (plz_clean, era_bucket, confirmed)
            self._posteriors[(plz_clean, era_bucket, rule_code)] = [
                max(0, int(live_confirmed_count)),
                max(0, int(live_verified_count)),
            ]
            if record_event:
                self._visit_events.append(
                    {
                        "event_id": event_id or str(uuid.uuid4()),
                        "visit_id": visit_id,
                        "event_type": "flag_confirmation",
                        "provenance_type": "live_verified_visit",
                        "plz": plz_clean,
                        "era_bucket": era_bucket,
                        "rule_code": rule_code,
                        "confirmed": 1 if confirmed else 0,
                    }
                )

    def _lookup_plz(self, plz: str) -> dict[str, Any]:
        if plz in self._plz_by_code:
            return dict(self._plz_by_code[plz])
        prefix3 = plz[:3]
        for code, row in sorted(self._plz_by_code.items()):
            if code.startswith(prefix3):
                out = dict(row)
                out["plz"] = plz
                return out
        return _default_plz_info(plz)

    def _lookup_zensus(self, plz: str, gitter_id_1km: str | None) -> dict[str, Any]:
        if gitter_id_1km and gitter_id_1km in self._zensus_by_gitter:
            return dict(self._zensus_by_gitter[gitter_id_1km])
        if plz in self._zensus_by_plz:
            return dict(self._zensus_by_plz[plz])
        prefix3 = plz[:3]
        for code, row in sorted(self._zensus_by_plz.items()):
            if code.startswith(prefix3):
                out = dict(row)
                out["plz"] = plz
                return out
        fallback_gid = gitter_id_1km or self._lookup_plz(plz)["gitter_id_1km"]
        return _default_zensus_cell(plz, fallback_gid)

    def _lookup_mastr(self, plz: str) -> dict[str, Any]:
        if plz in self._mastr_by_plz:
            out = dict(self._mastr_by_plz[plz])
            out["match_level"] = "exact_5digit"
            return out
        prefix3 = plz[:3]
        for code, row in sorted(self._mastr_by_plz.items()):
            if code.startswith(prefix3):
                out = dict(row)
                out["plz"] = plz
                out["match_level"] = "prefix_3digit"
                return out
        return _default_mastr_context(plz)

    def _lookup_street_twin(
        self,
        resolved_era: str,
        q_lat: float,
        q_lon: float,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        neighbor_count = 0
        meter_swap_sum = 0
        asbestos_sum = 0
        tnc_sum = 0
        tile_counts: dict[str, int] = {}
        for twin in self._street_twins:
            if str(twin.get("era_bucket", "")) != resolved_era:
                continue
            t_lat = float(twin.get("lat_approx", 0.0))
            t_lon = float(twin.get("lon_approx", 0.0))
            if haversine_distance_m(q_lat, q_lon, t_lat, t_lon) <= 500.0:
                neighbor_count += 1
                meter_swap_sum += int(twin.get("meter_swap_confirmed", 0))
                asbestos_sum += int(twin.get("asbestos_confirmed", 0))
                tnc_sum += int(twin.get("tnc_confirmed", 0))
                tile = str(twin.get("roof_tile_type") or "").strip()
                if tile:
                    tile_counts[tile] = tile_counts.get(tile, 0) + 1
        common_tile = (
            min(tile_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0]
            if tile_counts
            else None
        )
        twin_elapsed = (time.perf_counter() - started) * 1000.0
        return _build_street_twin_payload(
            resolved_era=resolved_era,
            neighbor_count=neighbor_count,
            meter_swap_sum=meter_swap_sum,
            asbestos_sum=asbestos_sum,
            tnc_sum=tnc_sum,
            common_roof_tile=common_tile,
            query_elapsed_ms=twin_elapsed,
        )

    def query_d3_context(
        self,
        plz: str,
        gitter_id_1km: str | None = None,
        era_bucket: str | None = None,
        *,
        lat: float | None = None,
        lon: float | None = None,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        plz_clean = plz.strip()
        with self._lock:
            plz_info = self._lookup_plz(plz_clean)
            zensus_cell = self._lookup_zensus(
                plz_clean, gitter_id_1km or plz_info.get("gitter_id_1km")
            )
            resolved_era = (
                era_bucket
                if era_bucket and era_bucket in self._era_by_bucket
                else str(zensus_cell.get("dominant_era_bucket", "1958_1968"))
            )
            era_prior = dict(
                self._era_by_bucket.get(resolved_era, _default_era_prior(resolved_era))
            )
            mastr_context = self._lookup_mastr(plz_clean)
            if mastr_context.get("match_level") == "default":
                vnb_tab_profile = _default_vnb_profile()
            else:
                vnb_tab_profile = dict(
                    self._vnb_by_id.get(mastr_context["vnb_mastr_id"], _default_vnb_profile())
                )
            q_lat = float(lat) if lat is not None else float(plz_info["lat"])
            q_lon = float(lon) if lon is not None else float(plz_info["lon"])
            street_twin = self._lookup_street_twin(resolved_era, q_lat, q_lon)

            rule_posteriors: dict[str, dict[str, Any]] = {}
            enriched_rules: list[dict[str, Any]] = []
            for base_rule in self._rules:
                rc = base_rule["rule_code"]
                prior_prob = compute_rule_prior(rc, era_prior, zensus_cell)
                live_confirmed, live_verified = self._posteriors.get(
                    (plz_clean, resolved_era, rc), [0, 0]
                )
                post_prob = empirical_bayes_posterior(
                    prior_prob, live_confirmed, live_verified, self._alpha_prior
                )
                provenance = (
                    "live_verified_visit" if live_verified > 0 else "zensus_prior_bootstrap"
                )
                post_entry = {
                    "prior_prob": prior_prob,
                    "posterior_prob": post_prob,
                    "alpha_prior": self._alpha_prior,
                    "live_verified_count": live_verified,
                    "live_confirmed_count": live_confirmed,
                    "provenance_label": provenance,
                }
                rule_posteriors[rc] = post_entry
                enriched = dict(base_rule)
                enriched["target_canonical_keys"] = list(enriched.get("target_canonical_keys", []))
                enriched.update(post_entry)
                enriched_rules.append(enriched)

            silent_by_default = float(zensus_cell.get("share_2010_plus", 0.0)) >= 0.70
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

            return {
                "plz_info": plz_info,
                "zensus_cell": zensus_cell,
                "resolved_era_bucket": resolved_era,
                "era_prior": era_prior,
                "mastr_context": mastr_context,
                "vnb_tab_profile": vnb_tab_profile,
                "statutory_rules": enriched_rules,
                "rule_posteriors": rule_posteriors,
                "hp_acoustic_archetypes": _copy_archetypes(self._hp_archetypes),
                "street_twin": street_twin,
                "silent_by_default": silent_by_default,
                "server_elapsed_ms": elapsed_ms,
                "engine_mode": "fallback_json",
            }

    async def query_d3_context_async(
        self,
        plz: str,
        gitter_id_1km: str | None = None,
        era_bucket: str | None = None,
        *,
        lat: float | None = None,
        lon: float | None = None,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self.query_d3_context,
            plz=plz,
            gitter_id_1km=gitter_id_1km,
            era_bucket=era_bucket,
            lat=lat,
            lon=lon,
        )

    def record_flag_confirmation(
        self,
        visit_id: str,
        plz: str,
        era_bucket: str,
        rule_code: str,
        confirmed: bool,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        plz_clean = plz.strip()
        with self._lock:
            zensus_cell = self._lookup_zensus(plz_clean, None)
            era_prior = dict(
                self._era_by_bucket.get(era_bucket, _default_era_prior(era_bucket))
            )
            prior_prob = compute_rule_prior(rule_code, era_prior, zensus_cell)
            key = (plz_clean, era_bucket, rule_code)
            prev_confirmed, prev_verified = self._posteriors.get(key, [0, 0])
            posterior_before = empirical_bayes_posterior(
                prior_prob, prev_confirmed, prev_verified, self._alpha_prior
            )

            disp_key = (visit_id, rule_code)
            existing = self._flag_dispositions.get(disp_key)
            idempotent_replay = False
            vote_flipped = False

            if existing is not None:
                prev_plz, prev_era, prev_vote = existing
                if prev_plz == plz_clean and prev_era == era_bucket and prev_vote == confirmed:
                    # Exact duplicate confirmation: safe no-op.
                    idempotent_replay = True
                    new_confirmed = prev_confirmed
                    new_verified = prev_verified
                elif prev_plz == plz_clean and prev_era == era_bucket:
                    # Vote flipped within the same (plz, era_bucket): keep verified count unchanged.
                    vote_flipped = True
                    delta_confirmed = 1 if confirmed else -1
                    new_verified = max(1, prev_verified)
                    new_confirmed = max(0, min(new_verified, prev_confirmed + delta_confirmed))
                    self._posteriors[key] = [new_confirmed, new_verified]
                    self._flag_dispositions[disp_key] = (plz_clean, era_bucket, confirmed)
                    self._visit_events.append(
                        {
                            "event_id": str(uuid.uuid4()),
                            "visit_id": visit_id,
                            "event_type": "flag_confirmation_override",
                            "provenance_type": "live_verified_visit",
                            "plz": plz_clean,
                            "era_bucket": era_bucket,
                            "rule_code": rule_code,
                            "confirmed": 1 if confirmed else 0,
                        }
                    )
                else:
                    # Move vote cleanly from previous (plz, era_bucket) to new bucket.
                    vote_flipped = prev_vote != confirmed
                    old_key = (prev_plz, prev_era, rule_code)
                    old_conf, old_ver = self._posteriors.get(old_key, [0, 0])
                    if old_ver > 0:
                        self._posteriors[old_key] = [
                            max(0, old_conf - (1 if prev_vote else 0)),
                            max(0, old_ver - 1),
                        ]
                    new_confirmed = prev_confirmed + (1 if confirmed else 0)
                    new_verified = prev_verified + 1
                    self._posteriors[key] = [new_confirmed, new_verified]
                    self._flag_dispositions[disp_key] = (plz_clean, era_bucket, confirmed)
                    self._visit_events.append(
                        {
                            "event_id": str(uuid.uuid4()),
                            "visit_id": visit_id,
                            "event_type": "flag_confirmation_override",
                            "provenance_type": "live_verified_visit",
                            "plz": plz_clean,
                            "era_bucket": era_bucket,
                            "rule_code": rule_code,
                            "confirmed": 1 if confirmed else 0,
                        }
                    )
            else:
                new_confirmed = prev_confirmed + (1 if confirmed else 0)
                new_verified = prev_verified + 1
                self._posteriors[key] = [new_confirmed, new_verified]
                self._flag_dispositions[disp_key] = (plz_clean, era_bucket, confirmed)
                self._visit_events.append(
                    {
                        "event_id": str(uuid.uuid4()),
                        "visit_id": visit_id,
                        "event_type": "flag_confirmation",
                        "provenance_type": "live_verified_visit",
                        "plz": plz_clean,
                        "era_bucket": era_bucket,
                        "rule_code": rule_code,
                        "confirmed": 1 if confirmed else 0,
                    }
                )

            posterior_after = empirical_bayes_posterior(
                prior_prob, new_confirmed, new_verified, self._alpha_prior
            )
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

            return {
                "visit_id": visit_id,
                "plz": plz_clean,
                "era_bucket": era_bucket,
                "rule_code": rule_code,
                "confirmed": confirmed,
                "alpha_prior": self._alpha_prior,
                "prior_prob": prior_prob,
                "live_verified_count": new_verified,
                "live_confirmed_count": new_confirmed,
                "posterior_before": posterior_before,
                "posterior_after": posterior_after,
                "provenance_label": "live_verified_visit",
                "engine_mode": "fallback_json",
                "server_elapsed_ms": elapsed_ms,
                "idempotent_replay": idempotent_replay,
                "vote_flipped": vote_flipped,
            }

    async def record_flag_confirmation_async(
        self,
        visit_id: str,
        plz: str,
        era_bucket: str,
        rule_code: str,
        confirmed: bool,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self.record_flag_confirmation,
            visit_id=visit_id,
            plz=plz,
            era_bucket=era_bucket,
            rule_code=rule_code,
            confirmed=confirmed,
        )

    def log_decision_event(
        self,
        call_id: str,
        visit_id: str,
        model_name: str,
        stage: str,
        question_id: str,
        question_type: str,
        predicted_label: str,
        predicted_prob: float,
        *,
        is_first_in_call: bool = True,
        call_latency_ms: int = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        baseline_all_llm_cost_usd: float = 0.0,
        is_correct: bool | None = None,
        ground_truth_label: str = "",
    ) -> dict[str, Any]:
        clamped_prob = max(0.0, min(0.9999, float(predicted_prob)))
        conf_bin = min(9, math.floor(clamped_prob * 10.0))
        first_flag = 1 if is_first_in_call else 0
        safe_pred_label = _scrub_decision_label(question_id, str(predicted_label))
        safe_gt_label = _scrub_decision_label(question_id, str(ground_truth_label))
        with self._lock:
            self._decision_events.append(
                {
                    "call_id": call_id,
                    "visit_id": visit_id,
                    "model_name": model_name,
                    "stage": stage,
                    "question_id": question_id,
                    "question_type": question_type,
                    "predicted_label": safe_pred_label,
                    "predicted_prob": float(predicted_prob),
                    "confidence_bin": conf_bin,
                    "is_first_in_call": first_flag,
                    "call_latency_ms": int(call_latency_ms),
                    "input_tokens": int(input_tokens),
                    "output_tokens": int(output_tokens),
                    "cost_usd": float(cost_usd),
                    "baseline_all_llm_cost_usd": float(baseline_all_llm_cost_usd),
                }
            )
            if is_correct is not None:
                self._decision_outcomes.append(
                    {
                        "call_id": call_id,
                        "visit_id": visit_id,
                        "question_id": question_id,
                        "predicted_prob": float(predicted_prob),
                        "confidence_bin": conf_bin,
                        "model_name": model_name,
                        "is_correct": 1 if is_correct else 0,
                        "ground_truth_label": safe_gt_label,
                        "is_first_in_call": first_flag,
                        "cost_usd": float(cost_usd),
                        "baseline_all_llm_cost_usd": float(baseline_all_llm_cost_usd),
                    }
                )
        return {
            "logged": True,
            "call_id": call_id,
            "question_id": question_id,
            "confidence_bin": conf_bin,
            "engine_mode": "fallback_json",
        }

    async def log_decision_event_async(
        self,
        call_id: str,
        visit_id: str,
        model_name: str,
        stage: str,
        question_id: str,
        question_type: str,
        predicted_label: str,
        predicted_prob: float,
        *,
        is_first_in_call: bool = True,
        call_latency_ms: int = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        baseline_all_llm_cost_usd: float = 0.0,
        is_correct: bool | None = None,
        ground_truth_label: str = "",
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self.log_decision_event,
            call_id=call_id,
            visit_id=visit_id,
            model_name=model_name,
            stage=stage,
            question_id=question_id,
            question_type=question_type,
            predicted_label=predicted_label,
            predicted_prob=predicted_prob,
            is_first_in_call=is_first_in_call,
            call_latency_ms=call_latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
            baseline_all_llm_cost_usd=baseline_all_llm_cost_usd,
            is_correct=is_correct,
            ground_truth_label=ground_truth_label,
        )

    def _append_eval_run(
        self,
        *,
        run_id: str,
        suite_id: str,
        visit_id: str,
        model_name: str,
        prompt_version: str,
        field_accuracy: float,
        flag_recall: float,
        false_positives: int,
        hallucinated_fields: int,
        latency_ms: int,
        cost_usd: float,
        details_json: str,
    ) -> dict[str, Any]:
        safe_details = _scrub_json_payload(details_json)
        with self._lock:
            self._eval_runs.append(
                {
                    "run_id": run_id,
                    "suite_id": suite_id,
                    "visit_id": visit_id,
                    "model_name": model_name,
                    "prompt_version": prompt_version,
                    "field_accuracy": float(field_accuracy),
                    "flag_recall": float(flag_recall),
                    "false_positives": int(false_positives),
                    "hallucinated_fields": int(hallucinated_fields),
                    "latency_ms": int(latency_ms),
                    "cost_usd": float(cost_usd),
                    "details_json": safe_details,
                }
            )
        return {
            "recorded": True,
            "run_id": run_id,
            "suite_id": suite_id,
            "visit_id": visit_id,
            "model_name": model_name,
            "engine_mode": "fallback_json",
        }

    def _record_eval_row(
        self,
        *,
        suite_id: str,
        visit_id: str,
        model_name: str,
        prompt_version: str = "d3-compiled-v1",
        field_accuracy: float = 0.0,
        flag_recall: float = 0.0,
        false_positives: int = 0,
        hallucinated_fields: int = 0,
        latency_ms: int = 0,
        cost_usd: float = 0.0,
        details_json: str = "{}",
    ) -> dict[str, Any]:
        return self._append_eval_run(
            run_id=str(uuid.uuid4()),
            suite_id=suite_id,
            visit_id=visit_id,
            model_name=model_name,
            prompt_version=prompt_version,
            field_accuracy=field_accuracy,
            flag_recall=flag_recall,
            false_positives=false_positives,
            hallucinated_fields=hallucinated_fields,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            details_json=details_json,
        )

    async def record_eval_run_async(
        self,
        *,
        suite_id: str,
        visit_id: str,
        model_name: str,
        prompt_version: str = "d3-compiled-v1",
        field_accuracy: float = 0.0,
        flag_recall: float = 0.0,
        false_positives: int = 0,
        hallucinated_fields: int = 0,
        latency_ms: int = 0,
        cost_usd: float = 0.0,
        details_json: str = "{}",
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self._record_eval_row,
            suite_id=suite_id,
            visit_id=visit_id,
            model_name=model_name,
            prompt_version=prompt_version,
            field_accuracy=field_accuracy,
            flag_recall=flag_recall,
            false_positives=false_positives,
            hallucinated_fields=hallucinated_fields,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            details_json=details_json,
        )

    def get_calibrated_thresholds(
        self,
        min_samples: int = 20,
        target_precision: float = 0.95,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        with self._lock:
            bin_rows = _aggregate_fallback_bins(self._decision_outcomes)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return _compute_calibrated_thresholds(
            bin_rows,
            min_samples=min_samples,
            target_precision=target_precision,
            engine_mode="fallback_json",
            elapsed_ms=elapsed_ms,
        )

    async def get_calibrated_thresholds_async(
        self,
        min_samples: int = 20,
        target_precision: float = 0.95,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self.get_calibrated_thresholds,
            min_samples=min_samples,
            target_precision=target_precision,
        )

    def get_eval_summary(self, suite_id: str | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        with self._lock:
            grouped: dict[tuple[str, str], dict[str, Any]] = {}
            for run in self._eval_runs:
                if suite_id and run["suite_id"] != suite_id:
                    continue
                key = (run["suite_id"], run["model_name"])
                bucket = grouped.setdefault(
                    key,
                    {
                        "suite_id": run["suite_id"],
                        "model_name": run["model_name"],
                        "runs": 0,
                        "sum_acc": 0.0,
                        "sum_recall": 0.0,
                        "false_positives": 0,
                        "hallucinated_fields": 0,
                        "sum_latency_ms": 0,
                        "total_cost_usd": 0.0,
                    },
                )
                bucket["runs"] += 1
                bucket["sum_acc"] += float(run["field_accuracy"])
                bucket["sum_recall"] += float(run["flag_recall"])
                bucket["false_positives"] += int(run["false_positives"])
                bucket["hallucinated_fields"] += int(run["hallucinated_fields"])
                bucket["sum_latency_ms"] += int(run["latency_ms"])
                bucket["total_cost_usd"] += float(run["cost_usd"])

            leaderboard = [
                {
                    "suite_id": b["suite_id"],
                    "model_name": b["model_name"],
                    "runs": b["runs"],
                    "avg_field_accuracy": round(b["sum_acc"] / b["runs"], 4),
                    "avg_flag_recall": round(b["sum_recall"] / b["runs"], 4),
                    "false_positives": b["false_positives"],
                    "hallucinated_fields": b["hallucinated_fields"],
                    "avg_latency_ms": round(b["sum_latency_ms"] / b["runs"], 1),
                    "total_cost_usd": round(b["total_cost_usd"], 6),
                }
                for b in grouped.values()
            ]
            leaderboard.sort(key=lambda r: (-r["avg_field_accuracy"], r["avg_latency_ms"]))

            bin_rows = _aggregate_fallback_bins(self._decision_outcomes)
            calibration = _summarize_calibration_bins(bin_rows)
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
            calibrated_thresholds = _compute_calibrated_thresholds(
                bin_rows,
                engine_mode="fallback_json",
                elapsed_ms=elapsed_ms,
            )

            return {
                "leaderboard": leaderboard,
                "calibration": calibration,
                "calibrated_thresholds": calibrated_thresholds,
                "engine_mode": "fallback_json",
                "server_elapsed_ms": elapsed_ms,
            }

    async def get_eval_summary_async(self, suite_id: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(self.get_eval_summary, suite_id=suite_id)

    def delete_visit_data(self, visit_id: str) -> dict[str, Any]:
        """GDPR right-to-erasure in fallback RAM while preserving anonymous regional posteriors."""
        started = time.perf_counter()
        with self._lock:
            ve_before = len(self._visit_events)
            self._visit_events = [
                ev for ev in self._visit_events if ev.get("visit_id") != visit_id
            ]
            de_before = len(self._decision_events)
            self._decision_events = [
                ev for ev in self._decision_events if ev.get("visit_id") != visit_id
            ]
            do_before = len(self._decision_outcomes)
            self._decision_outcomes = [
                ev for ev in self._decision_outcomes if ev.get("visit_id") != visit_id
            ]
            er_before = len(self._eval_runs)
            self._eval_runs = [
                ev for ev in self._eval_runs if ev.get("visit_id") != visit_id
            ]
            st_before = len(self._street_twins)
            self._street_twins = [
                ev for ev in self._street_twins if ev.get("visit_id") != visit_id
            ]
            disp_keys = [k for k in self._flag_dispositions if k[0] == visit_id]
            for k in disp_keys:
                del self._flag_dispositions[k]
            pruned = {
                "visit_events": ve_before - len(self._visit_events),
                "decision_events": de_before - len(self._decision_events),
                "decision_outcomes": do_before - len(self._decision_outcomes),
                "eval_runs": er_before - len(self._eval_runs),
                "verified_house_twins": st_before - len(self._street_twins),
                "flag_dispositions": len(disp_keys),
            }
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return {
            "deleted": True,
            "visit_id": visit_id,
            "tables_erased": [tbl for tbl, _ in _DELETE_VISIT_SQL_STATEMENTS],
            "fallback_pruned": pruned,
            "regional_risk_posterior_preserved": True,
            "engine_mode": "fallback_json",
            "server_elapsed_ms": elapsed_ms,
        }

    async def delete_visit_data_async(self, visit_id: str) -> dict[str, Any]:
        return await asyncio.to_thread(self.delete_visit_data, visit_id)
    def _read_eval_runs_file(self) -> list[dict[str, Any]]:
        try:
            raw = json.loads(self._eval_runs_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, json.JSONDecodeError) as exc:
            log.warning("eval runs fallback file unreadable: %s", type(exc).__name__)
            return []
        return [r for r in raw if isinstance(r, dict)] if isinstance(raw, list) else []

    def record_eval_run(self, run: dict[str, Any] | None = None, **fields: Any) -> dict[str, Any]:
        """Persist one eval run to the fallback JSON file (survives process restarts)."""
        if run is None:  # keyword form from app/pipeline/eval.py and eval/ab_fact_source.py
            return self._record_eval_row(**fields)
        with self._lock:
            self._eval_runs.append(
                {
                    "suite_id": str(run["suite_id"]),
                    "model_name": str(run.get("model_name", "")),
                    "field_accuracy": float(run["field_accuracy"]),
                    "flag_recall": float(run["flag_recall"]),
                    "false_positives": int(run["false_positives"]),
                    "hallucinated_fields": int(run["invented_answers"]),
                    "latency_ms": int(run.get("latency_ms", 0)),
                    "cost_usd": 0.0,
                }
            )
            runs = self._read_eval_runs_file()
            runs.append(dict(run))
            runs = runs[-_EVAL_RUNS_KEEP:]
            self._eval_runs_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._eval_runs_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(runs, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self._eval_runs_path)
        return {"written": True, "source": "fallback_json", "run_id": run["run_id"]}

    def latest_eval_run(self, suite_id: str = DEFAULT_EVAL_SUITE_ID) -> dict[str, Any] | None:
        with self._lock:
            runs = [r for r in self._read_eval_runs_file() if r.get("suite_id") == suite_id]
        if not runs:
            return None
        return max(runs, key=lambda r: str(r.get("created_at", "")))


# ---------------------------------------------------------------------------
# Primary 3-Tier Store: ClickHouseStore (Cloud -> Local -> Fallback JSON)
# ---------------------------------------------------------------------------


class ClickHouseStore:
    """ClickHouse D3 & Flywheel store with automatic 3-tier failover and self-healing circuit.

    Lock hierarchy (strictly enforced to prevent deadlocks):
        ``self._query_lock`` -> ``self._state_lock``
    Never acquire ``self._query_lock`` while holding ``self._state_lock``.
    """

    def __init__(
        self,
        fallback_path: str | Path | None = None,
        force_mode: str | None = None,
        *,
        circuit_cooldown_s: float = DEFAULT_CIRCUIT_COOLDOWN_S,
        ref_cache_ttl_s: float = DEFAULT_REF_CACHE_TTL_S,
        clock: Callable[[], float] | None = None,
        eval_runs_path: str | Path | None = None,
    ) -> None:
        _load_dotenv_into_env()
        self._fallback = InMemorySeedFallback(
            fallback_path=fallback_path, eval_runs_path=eval_runs_path
        )
        self._client: Any | None = None
        self._mode: EngineMode = "fallback_json"
        self._preferred_mode: EngineMode = "fallback_json"

        # Lock hierarchy: _query_lock (I/O serialization) -> _state_lock (fast state/cache).
        self._query_lock = threading.RLock()
        self._state_lock = threading.RLock()
        # Preserve _lock alias for any legacy callers inspecting internal lock.
        self._lock = self._state_lock

        self._clock: Callable[[], float] = clock or time.monotonic
        self._circuit_cooldown_s = max(0.0, float(circuit_cooldown_s))
        self._circuit_state: CircuitState = "closed"
        self._degraded_until: float = 0.0
        self._probe_in_flight: bool = False
        self._trip_count: int = 0
        self._recovery_count: int = 0

        # 300s RAM cache for immutable ref_statutory_rules_de (22 rows) & ref_hp_acoustic_archetypes (8 rows).
        self._ref_cache_ttl_s = max(0.0, float(ref_cache_ttl_s))
        self._cached_rules: list[dict[str, Any]] | None = None
        self._cached_archetypes: list[dict[str, Any]] | None = None
        self._ref_cache_loaded_at: float = -math.inf

        # Strictly monotonic nanosecond stamp for sortable sub-ms ClickHouse event_ids.
        self._last_event_ns: int = 0

        requested_mode = (force_mode or os.environ.get("CLICKHOUSE_MODE", "auto")).strip().lower()
        if requested_mode in {"fallback", "fallback_json"}:
            self._mode = "fallback_json"
            self._preferred_mode = "fallback_json"
            return

        cloud_configured = bool(os.environ.get("CLICKHOUSE_HOST", "").strip())

        if requested_mode in {"auto", "cloud"}:
            if self._try_connect_cloud():
                self._preferred_mode = "cloud"
                return
            if requested_mode == "cloud":
                self._preferred_mode = "cloud"
                self._trip_circuit_locked()
                return

        if requested_mode in {"auto", "local"}:
            if self._try_connect_local():
                self._preferred_mode = "local"
                return
            if requested_mode == "local":
                self._preferred_mode = "local"
                self._trip_circuit_locked()
                return

        # In auto mode: arm self-healing only if Cloud was configured (waking from idle);
        # otherwise stay clean offline fallback_json without periodic localhost stalls.
        if cloud_configured:
            self._preferred_mode = "cloud"
            self._trip_circuit_locked()
        else:
            self._mode = "fallback_json"
            self._preferred_mode = "fallback_json"

    def _next_event_id(self) -> str:
        """Generate a lexicographically sortable event_id for deterministic sub-ms argMax ties."""
        with self._state_lock:
            now_ns = time.time_ns()
            if now_ns <= self._last_event_ns:
                now_ns = self._last_event_ns + 1
            self._last_event_ns = now_ns
        return f"{now_ns:020d}-{uuid.uuid4().hex[:8]}"

    def _try_connect_cloud(self) -> bool:
        host = os.environ.get("CLICKHOUSE_HOST", "").strip()
        if not host:
            return False
        secure = os.environ.get("CLICKHOUSE_SECURE", "true").strip().lower() == "true"
        if not secure and host.lower() not in _LOOPBACK_HOSTS:
            log.warning(
                "Refusing insecure ClickHouse connection (CLICKHOUSE_SECURE=false) to non-loopback host %s; falling back.",
                host,
            )
            return False
        try:
            import clickhouse_connect

            client_kwargs: dict[str, Any] = {
                "host": host,
                "port": int(os.environ.get("CLICKHOUSE_HTTP_PORT", "8443")),
                "username": os.environ.get("CLICKHOUSE_USER", "default"),
                "password": os.environ.get("CLICKHOUSE_PASSWORD", ""),
                "secure": secure,
                "database": os.environ.get("CLICKHOUSE_DATABASE", "default"),
                "connect_timeout": 3,
                "send_receive_timeout": 12,
                "autogenerate_session_id": False,
            }
            if secure:
                client_kwargs["verify"] = True
            client = clickhouse_connect.get_client(**client_kwargs)
            client.command(_SQL_SELECT_ONE)
            with self._state_lock:
                self._client = client
                self._mode = "cloud"
                self._circuit_state = "closed"
                self._degraded_until = 0.0
                self._probe_in_flight = False
            return True
        except Exception:  # noqa: BLE001 - degrade gracefully to local/fallback on any connect error
            return False

    def _try_connect_local(self) -> bool:
        local_host = os.environ.get("CLICKHOUSE_LOCAL_HOST", "localhost").strip()
        if local_host.lower() not in _LOOPBACK_HOSTS:
            log.warning(
                "Refusing insecure local ClickHouse connection to non-loopback host %s; falling back.",
                local_host,
            )
            return False
        try:
            import clickhouse_connect

            client = clickhouse_connect.get_client(
                host=local_host,
                port=int(os.environ.get("CLICKHOUSE_LOCAL_PORT", "8123")),
                username=os.environ.get("CLICKHOUSE_LOCAL_USER", "default"),
                password=os.environ.get("CLICKHOUSE_LOCAL_PASSWORD", ""),
                secure=False,
                database=os.environ.get("CLICKHOUSE_DATABASE", "default"),
                connect_timeout=2,
                send_receive_timeout=10,
                autogenerate_session_id=False,
            )
            client.command(_SQL_SELECT_ONE)
            with self._state_lock:
                self._client = client
                self._mode = "local"
                self._circuit_state = "closed"
                self._degraded_until = 0.0
                self._probe_in_flight = False
            return True
        except Exception:  # noqa: BLE001 - degrade gracefully to fallback JSON if local Docker unavailable
            return False

    def _trip_circuit_locked(self, exc: BaseException | None = None) -> None:
        """Open the circuit breaker for circuit_cooldown_s (must hold or acquire _state_lock)."""
        # Open the circuit before logging: callers trip after releasing _query_lock, so any delay
        # here lets a queued thread pass the double-check and hit the dead connection.
        # ponytail: tiny window remains until callers trip inside _query_lock.
        with self._state_lock:
            self._circuit_state = "open"
            self._degraded_until = self._clock() + self._circuit_cooldown_s
            self._probe_in_flight = False
            self._mode = "fallback_json"
            self._trip_count += 1
        # Only the exception type is logged: driver messages can echo query parameters.
        log.warning(
            "ClickHouse unavailable, serving fallback for %.0fs: %s",
            self._circuit_cooldown_s,
            type(exc).__name__ if exc is not None else "connect failed",
        )

    def _degrade_to_fallback(self) -> None:
        """Trip the self-healing circuit breaker (backwards-compatible internal entry point)."""
        self._trip_circuit_locked()

    def _begin_live_attempt(self) -> tuple[bool, bool]:
        """Decide whether caller should run live ClickHouse or immediately serve fallback.

        Returns ``(should_try_live, is_half_open_probe)``.
        """
        with self._state_lock:
            if self._preferred_mode == "fallback_json":
                return False, False
            if self._circuit_state == "closed":
                if self._client is not None:
                    return True, False
                # No live client yet (e.g. manually cleared): check cooldown before probing.
                if self._clock() < self._degraded_until or self._probe_in_flight:
                    return False, False
                self._circuit_state = "half_open"
                self._probe_in_flight = True
                return True, True
            if self._circuit_state == "open":
                if self._clock() < self._degraded_until or self._probe_in_flight:
                    return False, False
                self._circuit_state = "half_open"
                self._probe_in_flight = True
                return True, True
            # Already half_open with another thread probing: serve fallback immediately.
            return False, False

    def _execute_half_open_probe_locked(self) -> bool:
        """Attempt to heal back to preferred ClickHouse tier (must hold _query_lock)."""
        with self._state_lock:
            existing_client = self._client
            preferred = self._preferred_mode

        healed = False
        try:
            if existing_client is not None:
                try:
                    existing_client.command(_SQL_SELECT_ONE)
                    healed = True
                except Exception:  # noqa: BLE001 - failed health probe falls through to reconnect attempt
                    healed = False

            if not healed:
                if preferred == "cloud":
                    healed = self._try_connect_cloud()
                elif preferred == "local":
                    healed = self._try_connect_local()

            if healed:
                with self._state_lock:
                    self._circuit_state = "closed"
                    self._degraded_until = 0.0
                    self._probe_in_flight = False
                    self._mode = preferred
                    self._recovery_count += 1
                return True

            self._trip_circuit_locked()
            return False
        except BaseException:
            # Ensure _probe_in_flight is never leaked on cancellation/unexpected error.
            with self._state_lock:
                if self._probe_in_flight:
                    self._probe_in_flight = False
                    if self._circuit_state == "half_open":
                        self._circuit_state = "open"
                        self._degraded_until = self._clock() + self._circuit_cooldown_s
                        self._mode = "fallback_json"
            raise

    def _is_live_ready_locked(self, is_probe: bool) -> bool:
        """Double-check circuit breaker and client readiness after acquiring _query_lock."""
        if is_probe:
            return self._execute_half_open_probe_locked()
        with self._state_lock:
            return self._circuit_state == "closed" and self._client is not None

    @property
    def engine_mode(self) -> EngineMode:
        with self._state_lock:
            return self._mode

    def circuit_status(self) -> dict[str, Any]:
        """Return diagnostic telemetry for the half-open ClickHouse circuit breaker."""
        with self._state_lock:
            now = self._clock()
            remaining = max(0.0, self._degraded_until - now) if self._circuit_state == "open" else 0.0
            return {
                "state": self._circuit_state,
                "engine_mode": self._mode,
                "preferred_mode": self._preferred_mode,
                "degraded_until": self._degraded_until,
                "cooldown_remaining_s": round(remaining, 3),
                "cooldown_s": self._circuit_cooldown_s,
                "probe_in_flight": self._probe_in_flight,
                "trip_count": self._trip_count,
                "recovery_count": self._recovery_count,
            }

    def invalidate_reference_cache(self) -> None:
        """Clear cached statutory rules and HP archetypes (forces refresh on next live query)."""
        with self._state_lock:
            self._cached_rules = None
            self._cached_archetypes = None
            self._ref_cache_loaded_at = -math.inf

    def _query_named_locked(
        self,
        sql: str,
        parameters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Execute a parameterized query (caller must hold _query_lock)."""
        client = self._client
        if client is None:
            msg = "ClickHouse client not initialized"
            raise RuntimeError(msg)
        result = client.query(sql, parameters=parameters or {})
        return list(result.named_results())

    def _query_named(
        self,
        sql: str,
        parameters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        with self._query_lock:
            return self._query_named_locked(sql, parameters=parameters)

    def _get_reference_tables_locked(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Return (statutory_rules, hp_archetypes) from 300 s RAM cache or ClickHouse.

        Caller must hold ``self._query_lock``. Strictly obeys ``_query_lock`` -> ``_state_lock``.
        """
        with self._state_lock:
            if (
                self._cached_rules is not None
                and self._cached_archetypes is not None
                and (self._clock() - self._ref_cache_loaded_at) < self._ref_cache_ttl_s
            ):
                return _copy_rules(self._cached_rules), _copy_archetypes(self._cached_archetypes)

        rules = self._query_named_locked(_SQL_STATUTORY_RULES)
        archetypes = self._query_named_locked(_SQL_HP_ARCHETYPES)
        normalized_rules = _copy_rules(rules)
        normalized_archetypes = _copy_archetypes(archetypes)

        with self._state_lock:
            self._cached_rules = normalized_rules
            self._cached_archetypes = normalized_archetypes
            self._ref_cache_loaded_at = self._clock()
        return _copy_rules(normalized_rules), _copy_archetypes(normalized_archetypes)

    def warmup(self) -> dict[str, Any]:
        started = time.perf_counter()
        with self._state_lock:
            if self._preferred_mode == "fallback_json":
                return self._fallback.warmup()

        should_try, is_probe = self._begin_live_attempt()
        if not should_try:
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
            return {
                "ok": False,
                "engine_mode": self.engine_mode,
                "elapsed_ms": elapsed_ms,
                "error": "CircuitOpen",
            }

        with self._query_lock:
            if not self._is_live_ready_locked(is_probe):
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
                return {
                    "ok": False,
                    "engine_mode": self.engine_mode,
                    "elapsed_ms": elapsed_ms,
                    "error": "ProbeFailed" if is_probe else "CircuitOpen",
                }
            try:
                client = self._client
                if client is None:
                    msg = "ClickHouse client not initialized"
                    raise RuntimeError(msg)
                if not is_probe:
                    client.command(_SQL_SELECT_ONE)
                # Eagerly warm 300s statutory rules + HP archetypes cache so first D3 call is 1 CTE.
                self._get_reference_tables_locked()
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
                return {
                    "ok": True,
                    "engine_mode": self.engine_mode,
                    "elapsed_ms": elapsed_ms,
                    "error": None,
                }
            except Exception as exc:  # noqa: BLE001
                self._trip_circuit_locked(exc)
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
                return {
                    "ok": False,
                    "engine_mode": self.engine_mode,
                    "elapsed_ms": elapsed_ms,
                    "error": type(exc).__name__,
                }

    async def warmup_async(self) -> dict[str, Any]:
        return await asyncio.to_thread(self.warmup)

    def query_d3_context(
        self,
        plz: str,
        gitter_id_1km: str | None = None,
        era_bucket: str | None = None,
        *,
        lat: float | None = None,
        lon: float | None = None,
    ) -> dict[str, Any]:
        should_try, is_probe = self._begin_live_attempt()
        if not should_try:
            return self._fallback.query_d3_context(
                plz=plz,
                gitter_id_1km=gitter_id_1km,
                era_bucket=era_bucket,
                lat=lat,
                lon=lon,
            )

        started = time.perf_counter()
        plz_clean = plz.strip()
        prefix3 = plz_clean[:3]
        has_prefix3 = 1 if len(prefix3) == 3 else 0
        has_req_lat = 1 if lat is not None else 0
        has_req_lon = 1 if lon is not None else 0
        q_lat_param = float(lat) if lat is not None else 0.0
        q_lon_param = float(lon) if lon is not None else 0.0

        try:
            with self._query_lock:
                if not self._is_live_ready_locked(is_probe):
                    return self._fallback.query_d3_context(
                        plz=plz,
                        gitter_id_1km=gitter_id_1km,
                        era_bucket=era_bucket,
                        lat=lat,
                        lon=lon,
                    )

                rules, hp_archetypes = self._get_reference_tables_locked()
                cte_started = time.perf_counter()
                cte_rows = self._query_named_locked(
                    _SQL_D3_CONTEXT_SINGLE_CTE,
                    {
                        "plz": plz_clean,
                        "prefix3": prefix3,
                        "has_prefix3": has_prefix3,
                        "req_gitter_id": gitter_id_1km or "",
                        "req_era_bucket": era_bucket or "",
                        "has_req_lat": has_req_lat,
                        "has_req_lon": has_req_lon,
                        "q_lat": q_lat_param,
                        "q_lon": q_lon_param,
                    },
                )
                cte_elapsed_ms = (time.perf_counter() - cte_started) * 1000.0
                active_mode = self.engine_mode

            row = cte_rows[0] if cte_rows else {}

            if row.get("plz_found"):
                plz_info = {
                    "plz": plz_clean,
                    "city": str(row.get("plz_city") or "Deutschland"),
                    "bundesland": str(row.get("plz_bundesland") or "Deutschland"),
                    "lat": float(row.get("plz_lat") or 51.1657),
                    "lon": float(row.get("plz_lon") or 10.4515),
                    "gitter_id_1km": str(row.get("plz_gitter_id_1km") or ""),
                }
            else:
                plz_info = _default_plz_info(plz_clean)

            target_gitter = gitter_id_1km or str(plz_info.get("gitter_id_1km", ""))
            zensus_cell = _extract_zensus_from_cte_row(row, plz_clean, target_gitter)

            dominant_era = str(zensus_cell.get("dominant_era_bucket", "1958_1968"))
            resolved_era, era_prior = _extract_era_from_cte_row(row, dominant_era)

            if row.get("mastr_found"):
                mastr_context = {
                    "plz": plz_clean,
                    "vnb_mastr_id": str(row.get("m_vnb_mastr_id") or ""),
                    "vnb_name": str(row.get("m_vnb_name") or ""),
                    "pv_count": int(row.get("m_pv_count") or 0),
                    "balcony_solar_count": int(row.get("m_balcony_solar_count") or 0),
                    "battery_count": int(row.get("m_battery_count") or 0),
                    "pv_total_kwp": float(row.get("m_pv_total_kwp") or 0.0),
                    "match_level": str(row.get("m_match_level") or "exact_5digit"),
                }
            else:
                mastr_context = _default_mastr_context(plz_clean)

            if row.get("vnb_found") and mastr_context.get("match_level") != "default":
                vnb_tab_profile = {
                    "vnb_mastr_id": str(row.get("v_vnb_mastr_id") or mastr_context["vnb_mastr_id"]),
                    "vnb_name": str(row.get("v_vnb_name") or mastr_context["vnb_name"]),
                    "tab_edition": str(row.get("v_tab_edition") or "TAB-2023-DE"),
                    "preferred_control_box": str(row.get("v_preferred_control_box") or "BOTH"),
                    "apz_strictness": str(row.get("v_apz_strictness") or "pragmatic"),
                    "sls_default_amps": int(row.get("v_sls_default_amps") or 35),
                    "modul1_discount_eur": float(row.get("v_modul1_discount_eur") or 150.0),
                    "notes": str(row.get("v_notes") or ""),
                }
            else:
                vnb_tab_profile = _default_vnb_profile()

            street_twin = _build_street_twin_payload(
                resolved_era=resolved_era,
                neighbor_count=int(row.get("twin_count") or 0),
                meter_swap_sum=int(row.get("twin_meter_swap_count") or 0),
                asbestos_sum=int(row.get("twin_asbestos_count") or 0),
                tnc_sum=int(row.get("twin_tnc_count") or 0),
                common_roof_tile=str(row.get("twin_common_roof_tile") or "").strip() or None,
                query_elapsed_ms=cte_elapsed_ms,
            )

            live_by_rule: dict[str, tuple[int, int]] = {}
            for entry in row.get("post_entries") or []:
                if isinstance(entry, (tuple, list)) and len(entry) >= 3:
                    live_by_rule[str(entry[0])] = (
                        max(0, int(entry[1])),
                        max(0, int(entry[2])),
                    )

            # Write-through sync of live posteriors so fallback RAM stays up to date.
            if live_by_rule:
                self._fallback.sync_posteriors_snapshot(plz_clean, resolved_era, live_by_rule)

            rule_posteriors: dict[str, dict[str, Any]] = {}
            enriched_rules: list[dict[str, Any]] = []
            for base_rule in rules:
                rc = str(base_rule["rule_code"])
                prior_prob = compute_rule_prior(rc, era_prior, zensus_cell)
                live_confirmed, live_verified = live_by_rule.get(rc, (0, 0))
                post_prob = empirical_bayes_posterior(
                    prior_prob, live_confirmed, live_verified, ALPHA_PRIOR
                )
                provenance = (
                    "live_verified_visit" if live_verified > 0 else "zensus_prior_bootstrap"
                )
                post_entry = {
                    "prior_prob": prior_prob,
                    "posterior_prob": post_prob,
                    "alpha_prior": ALPHA_PRIOR,
                    "live_verified_count": live_verified,
                    "live_confirmed_count": live_confirmed,
                    "provenance_label": provenance,
                }
                rule_posteriors[rc] = post_entry
                enriched = dict(base_rule)
                enriched["target_canonical_keys"] = list(enriched.get("target_canonical_keys", []))
                enriched.update(post_entry)
                enriched_rules.append(enriched)

            silent_by_default = float(zensus_cell.get("share_2010_plus", 0.0)) >= 0.70
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

            return {
                "plz_info": plz_info,
                "zensus_cell": zensus_cell,
                "resolved_era_bucket": resolved_era,
                "era_prior": era_prior,
                "mastr_context": mastr_context,
                "vnb_tab_profile": vnb_tab_profile,
                "statutory_rules": enriched_rules,
                "rule_posteriors": rule_posteriors,
                "hp_acoustic_archetypes": hp_archetypes,
                "street_twin": street_twin,
                "silent_by_default": silent_by_default,
                "server_elapsed_ms": elapsed_ms,
                "engine_mode": active_mode,
            }
        except Exception as exc:  # noqa: BLE001
            self._trip_circuit_locked(exc)
            return self._fallback.query_d3_context(
                plz=plz,
                gitter_id_1km=gitter_id_1km,
                era_bucket=era_bucket,
                lat=lat,
                lon=lon,
            )

    async def query_d3_context_async(
        self,
        plz: str,
        gitter_id_1km: str | None = None,
        era_bucket: str | None = None,
        *,
        lat: float | None = None,
        lon: float | None = None,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self.query_d3_context,
            plz=plz,
            gitter_id_1km=gitter_id_1km,
            era_bucket=era_bucket,
            lat=lat,
            lon=lon,
        )

    def record_flag_confirmation(
        self,
        visit_id: str,
        plz: str,
        era_bucket: str,
        rule_code: str,
        confirmed: bool,
    ) -> dict[str, Any]:
        should_try, is_probe = self._begin_live_attempt()
        if not should_try:
            return self._fallback.record_flag_confirmation(
                visit_id=visit_id,
                plz=plz,
                era_bucket=era_bucket,
                rule_code=rule_code,
                confirmed=confirmed,
            )

        started = time.perf_counter()
        plz_clean = plz.strip()
        prefix3 = plz_clean[:3]
        has_prefix3 = 1 if len(prefix3) == 3 else 0

        try:
            with self._query_lock:
                if not self._is_live_ready_locked(is_probe):
                    return self._fallback.record_flag_confirmation(
                        visit_id=visit_id,
                        plz=plz,
                        era_bucket=era_bucket,
                        rule_code=rule_code,
                        confirmed=confirmed,
                    )

                precheck_rows = self._query_named_locked(
                    _SQL_FLAG_CONFIRM_PRECHECK,
                    {
                        "visit_id": visit_id,
                        "plz": plz_clean,
                        "prefix3": prefix3,
                        "has_prefix3": has_prefix3,
                        "era_bucket": era_bucket,
                        "rule_code": rule_code,
                    },
                )
                row = precheck_rows[0] if precheck_rows else {}

                zensus_cell = _extract_zensus_from_cte_row(row, plz_clean, "")
                _, era_prior = _extract_era_from_cte_row(row, era_bucket)
                prior_prob = compute_rule_prior(rule_code, era_prior, zensus_cell)

                prev_confirmed = max(0, int(row.get("live_confirmed_count") or 0))
                prev_verified = max(0, int(row.get("live_verified_count") or 0))
                has_existing_vote = bool(int(row.get("has_existing_vote") or 0))
                existing_plz = str(row.get("existing_plz") or plz_clean)
                existing_era = str(row.get("existing_era_bucket") or era_bucket)
                existing_confirmed = bool(int(row.get("existing_confirmed") or 0))
                same_bucket = existing_plz == plz_clean and existing_era == era_bucket

                posterior_before = empirical_bayes_posterior(
                    prior_prob, prev_confirmed, prev_verified, ALPHA_PRIOR
                )

                idempotent_replay = False
                vote_flipped = False
                event_id: str | None = None

                if has_existing_vote and same_bucket and existing_confirmed == confirmed:
                    # Exact duplicate (visit_id, rule_code, confirmed) in same bucket: safe no-op.
                    idempotent_replay = True
                    new_confirmed = prev_confirmed
                    new_verified = prev_verified
                else:
                    client = self._client
                    if client is None:
                        msg = "ClickHouse client not initialized"
                        raise RuntimeError(msg)

                    cols = [
                        "event_id",
                        "visit_id",
                        "event_type",
                        "provenance_type",
                        "plz",
                        "era_bucket",
                        "rule_code",
                        "confirmed",
                        "signed_confirmed_delta",
                        "signed_verified_delta",
                        "slot_key",
                        "source_type",
                        "evidence_ref",
                        "status",
                        "severity",
                        "confidence",
                        "summary",
                        "payload_json",
                    ]
                    rows_to_insert: list[list[Any]] = []

                    if has_existing_vote and same_bucket:
                        vote_flipped = True
                        event_id = self._next_event_id()
                        delta_conf = 1 if confirmed else -1
                        delta_ver = 0
                        new_verified = max(1, prev_verified)
                        new_confirmed = max(0, min(new_verified, prev_confirmed + delta_conf))
                        rows_to_insert.append(
                            [
                                event_id,
                                visit_id,
                                "flag_confirmation_override",
                                "live_verified_visit",
                                plz_clean,
                                era_bucket,
                                rule_code,
                                1 if confirmed else 0,
                                delta_conf,
                                delta_ver,
                                "",
                                "user",
                                redact_pii_text(""),
                                "confirmed" if confirmed else "rejected",
                                "high" if confirmed else "low",
                                1.0,
                                redact_pii_text(
                                    f"Flag {rule_code} {'confirmed' if confirmed else 'rejected'}"
                                ),
                                _scrub_json_payload(
                                    json.dumps({"confirmed": confirmed, "vote_flipped": vote_flipped})
                                ),
                            ]
                        )
                    elif has_existing_vote:
                        # Cross-bucket move: retract from old bucket and add to new bucket.
                        vote_flipped = existing_confirmed != confirmed
                        old_event_id = self._next_event_id()
                        event_id = self._next_event_id()
                        old_delta_conf = -1 if existing_confirmed else 0
                        old_delta_ver = -1
                        new_delta_conf = 1 if confirmed else 0
                        new_delta_ver = 1
                        new_confirmed = prev_confirmed + new_delta_conf
                        new_verified = prev_verified + new_delta_ver
                        rows_to_insert.append(
                            [
                                old_event_id,
                                visit_id,
                                "flag_confirmation_override",
                                "live_verified_visit",
                                existing_plz,
                                existing_era,
                                rule_code,
                                0,
                                old_delta_conf,
                                old_delta_ver,
                                "",
                                "user",
                                redact_pii_text(""),
                                "retracted",
                                "low",
                                1.0,
                                redact_pii_text(f"Flag {rule_code} moved bucket"),
                                _scrub_json_payload(
                                    json.dumps({"moved_to": [plz_clean, era_bucket]})
                                ),
                            ]
                        )
                        rows_to_insert.append(
                            [
                                event_id,
                                visit_id,
                                "flag_confirmation_override",
                                "live_verified_visit",
                                plz_clean,
                                era_bucket,
                                rule_code,
                                1 if confirmed else 0,
                                new_delta_conf,
                                new_delta_ver,
                                "",
                                "user",
                                redact_pii_text(""),
                                "confirmed" if confirmed else "rejected",
                                "high" if confirmed else "low",
                                1.0,
                                redact_pii_text(
                                    f"Flag {rule_code} {'confirmed' if confirmed else 'rejected'}"
                                ),
                                _scrub_json_payload(
                                    json.dumps({"confirmed": confirmed, "vote_flipped": vote_flipped})
                                ),
                            ]
                        )
                    else:
                        event_id = self._next_event_id()
                        delta_conf = 1 if confirmed else 0
                        delta_ver = 1
                        new_confirmed = prev_confirmed + delta_conf
                        new_verified = prev_verified + delta_ver
                        rows_to_insert.append(
                            [
                                event_id,
                                visit_id,
                                "flag_confirmation",
                                "live_verified_visit",
                                plz_clean,
                                era_bucket,
                                rule_code,
                                1 if confirmed else 0,
                                delta_conf,
                                delta_ver,
                                "",
                                "user",
                                redact_pii_text(""),
                                "confirmed" if confirmed else "rejected",
                                "high" if confirmed else "low",
                                1.0,
                                redact_pii_text(
                                    f"Flag {rule_code} {'confirmed' if confirmed else 'rejected'}"
                                ),
                                _scrub_json_payload(
                                    json.dumps({"confirmed": confirmed, "vote_flipped": False})
                                ),
                            ]
                        )

                    client.insert(
                        table="visit_events",
                        data=rows_to_insert,
                        column_names=cols,
                    )

                active_mode = self.engine_mode

            # Write-through to InMemorySeedFallback so failover never jumps backwards
            # and replays after Wi-Fi loss remain strictly idempotent.
            self._fallback.sync_flag_vote(
                visit_id=visit_id,
                plz=plz_clean,
                era_bucket=era_bucket,
                rule_code=rule_code,
                confirmed=confirmed,
                live_confirmed_count=new_confirmed,
                live_verified_count=new_verified,
                event_id=event_id,
                record_event=not idempotent_replay,
            )

            posterior_after = empirical_bayes_posterior(
                prior_prob, new_confirmed, new_verified, ALPHA_PRIOR
            )
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

            return {
                "visit_id": visit_id,
                "plz": plz_clean,
                "era_bucket": era_bucket,
                "rule_code": rule_code,
                "confirmed": confirmed,
                "alpha_prior": ALPHA_PRIOR,
                "prior_prob": prior_prob,
                "live_verified_count": new_verified,
                "live_confirmed_count": new_confirmed,
                "posterior_before": posterior_before,
                "posterior_after": posterior_after,
                "provenance_label": "live_verified_visit",
                "engine_mode": active_mode,
                "server_elapsed_ms": elapsed_ms,
                "idempotent_replay": idempotent_replay,
                "vote_flipped": vote_flipped,
            }
        except Exception as exc:  # noqa: BLE001
            self._trip_circuit_locked(exc)
            return self._fallback.record_flag_confirmation(
                visit_id=visit_id,
                plz=plz,
                era_bucket=era_bucket,
                rule_code=rule_code,
                confirmed=confirmed,
            )

    async def record_flag_confirmation_async(
        self,
        visit_id: str,
        plz: str,
        era_bucket: str,
        rule_code: str,
        confirmed: bool,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self.record_flag_confirmation,
            visit_id=visit_id,
            plz=plz,
            era_bucket=era_bucket,
            rule_code=rule_code,
            confirmed=confirmed,
        )

    def log_decision_event(
        self,
        call_id: str,
        visit_id: str,
        model_name: str,
        stage: str,
        question_id: str,
        question_type: str,
        predicted_label: str,
        predicted_prob: float,
        *,
        is_first_in_call: bool = True,
        call_latency_ms: int = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        baseline_all_llm_cost_usd: float = 0.0,
        is_correct: bool | None = None,
        ground_truth_label: str = "",
    ) -> dict[str, Any]:
        safe_pred_label = _scrub_decision_label(question_id, str(predicted_label))
        safe_gt_label = _scrub_decision_label(question_id, str(ground_truth_label))
        should_try, is_probe = self._begin_live_attempt()
        if not should_try:
            return self._fallback.log_decision_event(
                call_id=call_id,
                visit_id=visit_id,
                model_name=model_name,
                stage=stage,
                question_id=question_id,
                question_type=question_type,
                predicted_label=safe_pred_label,
                predicted_prob=predicted_prob,
                is_first_in_call=is_first_in_call,
                call_latency_ms=call_latency_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=cost_usd,
                baseline_all_llm_cost_usd=baseline_all_llm_cost_usd,
                is_correct=is_correct,
                ground_truth_label=safe_gt_label,
            )

        clamped_prob = max(0.0, min(0.9999, float(predicted_prob)))
        conf_bin = min(9, math.floor(clamped_prob * 10.0))
        first_flag = 1 if is_first_in_call else 0
        try:
            with self._query_lock:
                if not self._is_live_ready_locked(is_probe):
                    return self._fallback.log_decision_event(
                        call_id=call_id,
                        visit_id=visit_id,
                        model_name=model_name,
                        stage=stage,
                        question_id=question_id,
                        question_type=question_type,
                        predicted_label=safe_pred_label,
                        predicted_prob=predicted_prob,
                        is_first_in_call=is_first_in_call,
                        call_latency_ms=call_latency_ms,
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                        cost_usd=cost_usd,
                        baseline_all_llm_cost_usd=baseline_all_llm_cost_usd,
                        is_correct=is_correct,
                        ground_truth_label=safe_gt_label,
                    )

                client = self._client
                if client is None:
                    msg = "ClickHouse client not initialized"
                    raise RuntimeError(msg)

                client.insert(
                    table="decision_events",
                    data=[
                        [
                            call_id,
                            visit_id,
                            model_name,
                            stage,
                            question_id,
                            question_type,
                            safe_pred_label,
                            float(predicted_prob),
                            conf_bin,
                            first_flag,
                            int(call_latency_ms),
                            int(input_tokens),
                            int(output_tokens),
                            float(cost_usd),
                            float(baseline_all_llm_cost_usd),
                        ]
                    ],
                    column_names=[
                        "call_id",
                        "visit_id",
                        "model_name",
                        "stage",
                        "question_id",
                        "question_type",
                        "predicted_label",
                        "predicted_prob",
                        "confidence_bin",
                        "is_first_in_call",
                        "call_latency_ms",
                        "input_tokens",
                        "output_tokens",
                        "cost_usd",
                        "baseline_all_llm_cost_usd",
                    ],
                )
                if is_correct is not None:
                    client.insert(
                        table="decision_outcomes",
                        data=[
                            [
                                call_id,
                                visit_id,
                                question_id,
                                float(predicted_prob),
                                conf_bin,
                                model_name,
                                1 if is_correct else 0,
                                safe_gt_label,
                                first_flag,
                                float(cost_usd),
                                float(baseline_all_llm_cost_usd),
                            ]
                        ],
                        column_names=[
                            "call_id",
                            "visit_id",
                            "question_id",
                            "predicted_prob",
                            "confidence_bin",
                            "model_name",
                            "is_correct",
                            "ground_truth_label",
                            "is_first_in_call",
                            "cost_usd",
                            "baseline_all_llm_cost_usd",
                        ],
                    )
                active_mode = self.engine_mode

            # Write-through to InMemorySeedFallback so live ECE & cost-saved metrics survive failover.
            self._fallback.log_decision_event(
                call_id=call_id,
                visit_id=visit_id,
                model_name=model_name,
                stage=stage,
                question_id=question_id,
                question_type=question_type,
                predicted_label=safe_pred_label,
                predicted_prob=predicted_prob,
                is_first_in_call=is_first_in_call,
                call_latency_ms=call_latency_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=cost_usd,
                baseline_all_llm_cost_usd=baseline_all_llm_cost_usd,
                is_correct=is_correct,
                ground_truth_label=safe_gt_label,
            )

            return {
                "logged": True,
                "call_id": call_id,
                "question_id": question_id,
                "confidence_bin": conf_bin,
                "engine_mode": active_mode,
            }
        except Exception as exc:  # noqa: BLE001
            self._trip_circuit_locked(exc)
            return self._fallback.log_decision_event(
                call_id=call_id,
                visit_id=visit_id,
                model_name=model_name,
                stage=stage,
                question_id=question_id,
                question_type=question_type,
                predicted_label=safe_pred_label,
                predicted_prob=predicted_prob,
                is_first_in_call=is_first_in_call,
                call_latency_ms=call_latency_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=cost_usd,
                baseline_all_llm_cost_usd=baseline_all_llm_cost_usd,
                is_correct=is_correct,
                ground_truth_label=safe_gt_label,
            )

    async def log_decision_event_async(
        self,
        call_id: str,
        visit_id: str,
        model_name: str,
        stage: str,
        question_id: str,
        question_type: str,
        predicted_label: str,
        predicted_prob: float,
        *,
        is_first_in_call: bool = True,
        call_latency_ms: int = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        baseline_all_llm_cost_usd: float = 0.0,
        is_correct: bool | None = None,
        ground_truth_label: str = "",
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self.log_decision_event,
            call_id=call_id,
            visit_id=visit_id,
            model_name=model_name,
            stage=stage,
            question_id=question_id,
            question_type=question_type,
            predicted_label=predicted_label,
            predicted_prob=predicted_prob,
            is_first_in_call=is_first_in_call,
            call_latency_ms=call_latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
            baseline_all_llm_cost_usd=baseline_all_llm_cost_usd,
            is_correct=is_correct,
            ground_truth_label=ground_truth_label,
        )

    def _record_eval_row(
        self,
        *,
        suite_id: str,
        visit_id: str,
        model_name: str,
        prompt_version: str = "d3-compiled-v1",
        field_accuracy: float = 0.0,
        flag_recall: float = 0.0,
        false_positives: int = 0,
        hallucinated_fields: int = 0,
        latency_ms: int = 0,
        cost_usd: float = 0.0,
        details_json: str = "{}",
    ) -> dict[str, Any]:
        safe_details = _scrub_json_payload(details_json)
        should_try, is_probe = self._begin_live_attempt()
        if not should_try:
            return self._fallback.record_eval_run(
                suite_id=suite_id,
                visit_id=visit_id,
                model_name=model_name,
                prompt_version=prompt_version,
                field_accuracy=field_accuracy,
                flag_recall=flag_recall,
                false_positives=false_positives,
                hallucinated_fields=hallucinated_fields,
                latency_ms=latency_ms,
                cost_usd=cost_usd,
                details_json=safe_details,
            )

        try:
            with self._query_lock:
                if not self._is_live_ready_locked(is_probe):
                    return self._fallback.record_eval_run(
                        suite_id=suite_id,
                        visit_id=visit_id,
                        model_name=model_name,
                        prompt_version=prompt_version,
                        field_accuracy=field_accuracy,
                        flag_recall=flag_recall,
                        false_positives=false_positives,
                        hallucinated_fields=hallucinated_fields,
                        latency_ms=latency_ms,
                        cost_usd=cost_usd,
                        details_json=safe_details,
                    )

                client = self._client
                if client is None:
                    msg = "ClickHouse client not initialized"
                    raise RuntimeError(msg)

                run_id = self._next_event_id()
                client.insert(
                    table="eval_runs",
                    data=[
                        [
                            run_id,
                            suite_id,
                            visit_id,
                            model_name,
                            prompt_version,
                            float(field_accuracy),
                            float(flag_recall),
                            int(false_positives),
                            int(hallucinated_fields),
                            int(latency_ms),
                            float(cost_usd),
                            safe_details,
                        ]
                    ],
                    column_names=[
                        "run_id",
                        "suite_id",
                        "visit_id",
                        "model_name",
                        "prompt_version",
                        "field_accuracy",
                        "flag_recall",
                        "false_positives",
                        "hallucinated_fields",
                        "latency_ms",
                        "cost_usd",
                        "details_json",
                    ],
                )
                active_mode = self.engine_mode

            self._fallback._append_eval_run(
                run_id=run_id,
                suite_id=suite_id,
                visit_id=visit_id,
                model_name=model_name,
                prompt_version=prompt_version,
                field_accuracy=field_accuracy,
                flag_recall=flag_recall,
                false_positives=false_positives,
                hallucinated_fields=hallucinated_fields,
                latency_ms=latency_ms,
                cost_usd=cost_usd,
                details_json=safe_details,
            )

            return {
                "recorded": True,
                "run_id": run_id,
                "suite_id": suite_id,
                "visit_id": visit_id,
                "model_name": model_name,
                "engine_mode": active_mode,
            }
        except Exception:  # noqa: BLE001 - trip circuit breaker and fall back on eval run write error
            self._trip_circuit_locked()
            return self._fallback.record_eval_run(
                suite_id=suite_id,
                visit_id=visit_id,
                model_name=model_name,
                prompt_version=prompt_version,
                field_accuracy=field_accuracy,
                flag_recall=flag_recall,
                false_positives=false_positives,
                hallucinated_fields=hallucinated_fields,
                latency_ms=latency_ms,
                cost_usd=cost_usd,
                details_json=safe_details,
            )

    async def record_eval_run_async(
        self,
        *,
        suite_id: str,
        visit_id: str,
        model_name: str,
        prompt_version: str = "d3-compiled-v1",
        field_accuracy: float = 0.0,
        flag_recall: float = 0.0,
        false_positives: int = 0,
        hallucinated_fields: int = 0,
        latency_ms: int = 0,
        cost_usd: float = 0.0,
        details_json: str = "{}",
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self._record_eval_row,
            suite_id=suite_id,
            visit_id=visit_id,
            model_name=model_name,
            prompt_version=prompt_version,
            field_accuracy=field_accuracy,
            flag_recall=flag_recall,
            false_positives=false_positives,
            hallucinated_fields=hallucinated_fields,
            latency_ms=latency_ms,
            cost_usd=cost_usd,
            details_json=details_json,
        )

    def get_calibrated_thresholds(
        self,
        min_samples: int = 20,
        target_precision: float = 0.95,
    ) -> dict[str, Any]:
        should_try, is_probe = self._begin_live_attempt()
        if not should_try:
            return self._fallback.get_calibrated_thresholds(
                min_samples=min_samples, target_precision=target_precision
            )

        started = time.perf_counter()
        try:
            with self._query_lock:
                if not self._is_live_ready_locked(is_probe):
                    return self._fallback.get_calibrated_thresholds(
                        min_samples=min_samples, target_precision=target_precision
                    )
                bin_rows = self._query_named_locked(_SQL_CALIBRATION_BINS)
                active_mode = self.engine_mode

            elapsed_ms = (time.perf_counter() - started) * 1000.0
            return _compute_calibrated_thresholds(
                bin_rows,
                min_samples=min_samples,
                target_precision=target_precision,
                engine_mode=active_mode,
                elapsed_ms=elapsed_ms,
            )
        except Exception:  # noqa: BLE001 - trip circuit breaker and fall back on calibration read error
            self._trip_circuit_locked()
            return self._fallback.get_calibrated_thresholds(
                min_samples=min_samples, target_precision=target_precision
            )

    async def get_calibrated_thresholds_async(
        self,
        min_samples: int = 20,
        target_precision: float = 0.95,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(
            self.get_calibrated_thresholds,
            min_samples=min_samples,
            target_precision=target_precision,
        )

    def get_eval_summary(self, suite_id: str | None = None) -> dict[str, Any]:
        should_try, is_probe = self._begin_live_attempt()
        if not should_try:
            return self._fallback.get_eval_summary(suite_id=suite_id)

        started = time.perf_counter()
        try:
            with self._query_lock:
                if not self._is_live_ready_locked(is_probe):
                    return self._fallback.get_eval_summary(suite_id=suite_id)

                if suite_id:
                    leaderboard = self._query_named_locked(
                        _SQL_EVAL_LEADERBOARD_SUITE, {"suite_id": suite_id}
                    )
                else:
                    leaderboard = self._query_named_locked(_SQL_EVAL_LEADERBOARD_ALL)
                bin_rows = self._query_named_locked(_SQL_CALIBRATION_BINS)
                active_mode = self.engine_mode

            calibration = _summarize_calibration_bins(bin_rows)
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
            calibrated_thresholds = _compute_calibrated_thresholds(
                bin_rows,
                engine_mode=active_mode,
                elapsed_ms=elapsed_ms,
            )
            return {
                "leaderboard": leaderboard,
                "calibration": calibration,
                "calibrated_thresholds": calibrated_thresholds,
                "engine_mode": active_mode,
                "server_elapsed_ms": elapsed_ms,
            }
        except Exception as exc:  # noqa: BLE001
            self._trip_circuit_locked(exc)
            return self._fallback.get_eval_summary(suite_id=suite_id)

    async def get_eval_summary_async(self, suite_id: str | None = None) -> dict[str, Any]:
        return await asyncio.to_thread(self.get_eval_summary, suite_id=suite_id)

    def delete_visit_data(self, visit_id: str) -> dict[str, Any]:
        """GDPR right-to-erasure: lightweight DELETE per-visit rows while preserving regional posteriors."""
        started = time.perf_counter()
        # Always prune in-memory fallback so failover cannot resurrect erased visit data.
        fb_res = self._fallback.delete_visit_data(visit_id)
        should_try, is_probe = self._begin_live_attempt()
        if not should_try:
            return fb_res

        try:
            with self._query_lock:
                if not self._is_live_ready_locked(is_probe):
                    return fb_res

                client = self._client
                if client is None:
                    msg = "ClickHouse client not initialized"
                    raise RuntimeError(msg)

                erased_tables: list[str] = []
                for table_name, delete_sql in _DELETE_VISIT_SQL_STATEMENTS:
                    client.command(delete_sql, parameters={"visit_id": visit_id})
                    erased_tables.append(table_name)
                active_mode = self.engine_mode

            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
            return {
                "deleted": True,
                "visit_id": visit_id,
                "tables_erased": erased_tables,
                "fallback_pruned": fb_res["fallback_pruned"],
                "regional_risk_posterior_preserved": True,
                "engine_mode": active_mode,
                "server_elapsed_ms": elapsed_ms,
            }
        except Exception as exc:  # noqa: BLE001 - trip circuit breaker after pruning fallback on GDPR delete error
            self._trip_circuit_locked(exc)
            return fb_res

    async def delete_visit_data_async(self, visit_id: str) -> dict[str, Any]:
        return await asyncio.to_thread(self.delete_visit_data, visit_id)
    def record_eval_run(self, run: dict[str, Any] | None = None, **fields: Any) -> dict[str, Any]:
        """Write one eval run row to ClickHouse ``eval_runs``; always write-through to fallback JSON.

        ``run`` uses the API shape (run_id, suite_id, created_at ISO, visits, mode, model_name,
        field_accuracy, flag_recall, false_positives, invented_answers, latency_ms, details).
        """
        if run is None:  # keyword form from app/pipeline/eval.py and eval/ab_fact_source.py
            return self._record_eval_row(**fields)
        fallback_result = self._fallback.record_eval_run(run)
        should_try, is_probe = self._begin_live_attempt()
        if not should_try:
            return fallback_result
        try:
            with self._query_lock:
                if is_probe and not self._execute_half_open_probe_locked():
                    return fallback_result
                client = self._client
                if client is None:
                    return fallback_result
                # clickhouse-connect insert sends typed values; no SQL text is built from data.
                client.insert(
                    table="eval_runs",
                    data=[eval_run_table_row(run)],
                    column_names=list(EVAL_RUN_COLUMNS),
                )
                active_mode = self.engine_mode
            return {
                "written": True,
                "source": "clickhouse",
                "engine_mode": active_mode,
                "run_id": run["run_id"],
            }
        except Exception as exc:  # noqa: BLE001 - any driver error degrades to the fallback file
            self._trip_circuit_locked(exc)
            return fallback_result

    def latest_eval_run(self, suite_id: str = DEFAULT_EVAL_SUITE_ID) -> dict[str, Any]:
        """Return ``{"run": dict | None, "source": "clickhouse" | "fallback_json"}``."""
        should_try, is_probe = self._begin_live_attempt()
        if should_try:
            try:
                with self._query_lock:
                    if not is_probe or self._execute_half_open_probe_locked():
                        rows = self._query_named_locked(
                            _SQL_LATEST_EVAL_RUN, {"suite_id": suite_id}
                        )
                        if rows:
                            return {"run": eval_run_from_table_row(rows[0]), "source": "clickhouse"}
            except Exception as exc:  # noqa: BLE001 - any driver error degrades to the fallback file
                self._trip_circuit_locked(exc)
        return {"run": self._fallback.latest_eval_run(suite_id), "source": "fallback_json"}

    async def latest_eval_run_async(
        self, suite_id: str = DEFAULT_EVAL_SUITE_ID
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self.latest_eval_run, suite_id)
