"""Three-tier ClickHouse D3 & Flywheel store (Cloud -> Local Docker -> InMemorySeedFallback).

All SQL queries use strict ClickHouse named parameter binding (``{param:Type}``)
with zero f-string interpolation in SQL to keep Aikido/Bandit (``ruff S608``)
completely clean.
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Literal

ALPHA_PRIOR = 10.0

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FALLBACK_PATH = REPO_ROOT / "data_seed" / "fallback_demo_plzs.json"
ENV_PATH = REPO_ROOT / ".env"

EngineMode = Literal["cloud", "local", "fallback_json"]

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

_SQL_PLZ_EXACT = """
SELECT plz, city, bundesland, lat, lon, gitter_id_1km
FROM ref_plz_de
WHERE plz = {plz:String}
LIMIT 1
"""

_SQL_PLZ_PREFIX3 = """
SELECT plz, city, bundesland, lat, lon, gitter_id_1km
FROM ref_plz_de
WHERE startsWith(plz, {prefix3:String})
ORDER BY plz ASC
LIMIT 1
"""

_SQL_ZENSUS_BY_GITTER = """
SELECT
    gitter_id_1km, plz, building_count,
    share_pre_1919, share_1919_1948, share_1949_1957, share_1958_1968,
    share_1969_1978, share_1979_1983, share_1984_1994, share_1995_2001,
    share_2002_2009, share_2010_plus, dominant_era_bucket,
    share_gas, share_oil, share_hp, share_district, share_sfh
FROM ref_zensus2022_1km
WHERE gitter_id_1km = {gitter_id:String}
LIMIT 1
"""

_SQL_ZENSUS_BY_PLZ = """
SELECT
    gitter_id_1km, plz, building_count,
    share_pre_1919, share_1919_1948, share_1949_1957, share_1958_1968,
    share_1969_1978, share_1979_1983, share_1984_1994, share_1995_2001,
    share_2002_2009, share_2010_plus, dominant_era_bucket,
    share_gas, share_oil, share_hp, share_district, share_sfh
FROM ref_zensus2022_1km
WHERE plz = {plz:String}
LIMIT 1
"""

_SQL_ZENSUS_BY_PREFIX3 = """
SELECT
    gitter_id_1km, plz, building_count,
    share_pre_1919, share_1919_1948, share_1949_1957, share_1958_1968,
    share_1969_1978, share_1979_1983, share_1984_1994, share_1995_2001,
    share_2002_2009, share_2010_plus, dominant_era_bucket,
    share_gas, share_oil, share_hp, share_district, share_sfh
FROM ref_zensus2022_1km
WHERE startsWith(plz, {prefix3:String})
ORDER BY plz ASC
LIMIT 1
"""

_SQL_ERA_PRIOR = """
SELECT
    era_bucket, u_wall, baseline_kwh_m2a,
    p_prior_meter_swap, p_prior_asbestos, p_prior_tnc, layout_hint
FROM ref_era_building_priors
WHERE era_bucket = {era_bucket:String}
LIMIT 1
"""

_SQL_MASTR_EXACT = """
SELECT plz, vnb_mastr_id, vnb_name, pv_count, balcony_solar_count, battery_count, pv_total_kwp
FROM ref_plz_mastr_context
WHERE plz = {plz:String}
LIMIT 1
"""

_SQL_MASTR_PREFIX3 = """
SELECT plz, vnb_mastr_id, vnb_name, pv_count, balcony_solar_count, battery_count, pv_total_kwp
FROM ref_plz_mastr_context
WHERE startsWith(plz, {prefix3:String})
ORDER BY plz ASC
LIMIT 1
"""

_SQL_VNB_PROFILE = """
SELECT
    vnb_mastr_id, vnb_name, tab_edition, preferred_control_box,
    apz_strictness, sls_default_amps, modul1_discount_eur, notes
FROM ref_vnb_tab_profiles
WHERE vnb_mastr_id = {vnb_mastr_id:String}
LIMIT 1
"""

_SQL_STATUTORY_RULES = """
SELECT
    rule_code, rule_domain, title_en, norm_ref, severity,
    prior_activation_threshold, cost_delta_eur_min, cost_delta_eur_max,
    delay_weeks_max, decision_q_id, decision_q_type,
    decision_q_instructions, decision_q_criteria_json,
    target_canonical_keys, action_prompt_en
FROM ref_statutory_rules_de
ORDER BY rule_code ASC
"""

_SQL_HP_ARCHETYPES = """
SELECT
    archetype_id, manufacturer, model_name,
    lwa_day_db, lwa_night_db, refrigerant, elec_max_kw, thermal_nominal_kw
FROM ref_hp_acoustic_archetypes
ORDER BY archetype_id ASC
"""

_SQL_POSTERIORS_FOR_PLZ_ERA = """
SELECT
    rule_code,
    sum(live_confirmed_count) AS live_confirmed_count,
    sum(live_verified_count) AS live_verified_count
FROM regional_risk_posterior
WHERE plz = {plz:String} AND era_bucket = {era_bucket:String}
GROUP BY rule_code
"""

_SQL_POSTERIOR_SINGLE = """
SELECT
    sum(live_confirmed_count) AS live_confirmed_count,
    sum(live_verified_count) AS live_verified_count
FROM regional_risk_posterior
WHERE plz = {plz:String} AND era_bucket = {era_bucket:String} AND rule_code = {rule_code:String}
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


# ---------------------------------------------------------------------------
# Pure Math & Domain Helpers
# ---------------------------------------------------------------------------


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
        if key and key not in os.environ:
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
        "vnb_mastr_id": "SNB931245678901",
        "vnb_name": "ENERGIE Region",
        "tab_edition": "TAB-2023-DE",
        "preferred_control_box": "BOTH",
        "apz_strictness": "pragmatic",
        "sls_default_amps": 35,
        "modul1_discount_eur": 150.0,
        "notes": "Default fallback regional VNB profile for unmapped German PLZs.",
    }


# ---------------------------------------------------------------------------
# Tier-3 Offline Parity Backend: InMemorySeedFallback
# ---------------------------------------------------------------------------


class InMemorySeedFallback:
    """Pure-Python offline mirror of ClickHouse D3 tables + live MVs over fallback JSON."""

    def __init__(self, fallback_path: str | Path | None = None) -> None:
        self._path = Path(fallback_path) if fallback_path else DEFAULT_FALLBACK_PATH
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
        self._visit_events: list[dict[str, Any]] = []
        self._decision_events: list[dict[str, Any]] = []
        self._decision_outcomes: list[dict[str, Any]] = list(raw.get("seed_decision_outcomes", []))
        self._eval_runs: list[dict[str, Any]] = list(raw.get("seed_eval_runs", []))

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
        default_vnb = _default_vnb_profile()
        return {
            "plz": plz,
            "vnb_mastr_id": default_vnb["vnb_mastr_id"],
            "vnb_name": default_vnb["vnb_name"],
            "pv_count": 250,
            "balcony_solar_count": 180,
            "battery_count": 120,
            "pv_total_kwp": 2900.0,
            "match_level": "default",
        }

    def query_d3_context(
        self,
        plz: str,
        gitter_id_1km: str | None = None,
        era_bucket: str | None = None,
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
            vnb_tab_profile = dict(
                self._vnb_by_id.get(mastr_context["vnb_mastr_id"], _default_vnb_profile())
            )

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
                "hp_acoustic_archetypes": [dict(a) for a in self._hp_archetypes],
                "silent_by_default": silent_by_default,
                "server_elapsed_ms": elapsed_ms,
                "engine_mode": "fallback_json",
            }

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

            new_confirmed = prev_confirmed + (1 if confirmed else 0)
            new_verified = prev_verified + 1
            self._posteriors[key] = [new_confirmed, new_verified]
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
            }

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
        with self._lock:
            self._decision_events.append(
                {
                    "call_id": call_id,
                    "visit_id": visit_id,
                    "model_name": model_name,
                    "stage": stage,
                    "question_id": question_id,
                    "question_type": question_type,
                    "predicted_label": predicted_label,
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
                        "ground_truth_label": ground_truth_label,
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

            bins_agg: dict[int, dict[str, Any]] = {}
            for out in self._decision_outcomes:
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

            calibration = _summarize_calibration_bins(
                [bins_agg[k] for k in sorted(bins_agg.keys())]
            )
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

            return {
                "leaderboard": leaderboard,
                "calibration": calibration,
                "engine_mode": "fallback_json",
                "server_elapsed_ms": elapsed_ms,
            }


# ---------------------------------------------------------------------------
# Primary 3-Tier Store: ClickHouseStore (Cloud -> Local -> Fallback JSON)
# ---------------------------------------------------------------------------


class ClickHouseStore:
    """ClickHouse D3 & Flywheel store with automatic 3-tier failover."""

    def __init__(
        self,
        fallback_path: str | Path | None = None,
        force_mode: str | None = None,
    ) -> None:
        _load_dotenv_into_env()
        self._fallback = InMemorySeedFallback(fallback_path=fallback_path)
        self._client: Any | None = None
        self._mode: EngineMode = "fallback_json"
        self._lock = threading.RLock()

        requested_mode = (force_mode or os.environ.get("CLICKHOUSE_MODE", "auto")).strip().lower()
        if requested_mode in {"fallback", "fallback_json"}:
            self._mode = "fallback_json"
            return

        if requested_mode in {"auto", "cloud"}:
            if self._try_connect_cloud():
                return
            if requested_mode == "cloud":
                # Keep graceful offline fallback if cloud is unreachable.
                self._mode = "fallback_json"
                return

        if requested_mode in {"auto", "local"} and self._try_connect_local():
            return

        self._mode = "fallback_json"

    def _try_connect_cloud(self) -> bool:
        host = os.environ.get("CLICKHOUSE_HOST", "").strip()
        if not host:
            return False
        try:
            import clickhouse_connect

            client = clickhouse_connect.get_client(
                host=host,
                port=int(os.environ.get("CLICKHOUSE_HTTP_PORT", "8443")),
                username=os.environ.get("CLICKHOUSE_USER", "default"),
                password=os.environ.get("CLICKHOUSE_PASSWORD", ""),
                secure=os.environ.get("CLICKHOUSE_SECURE", "true").lower() == "true",
                database=os.environ.get("CLICKHOUSE_DATABASE", "default"),
                connect_timeout=5,
                send_receive_timeout=20,
            )
            client.command(_SQL_SELECT_ONE)
            self._client = client
            self._mode = "cloud"
            return True
        except Exception:  # noqa: BLE001
            self._client = None
            return False

    def _try_connect_local(self) -> bool:
        try:
            import clickhouse_connect

            client = clickhouse_connect.get_client(
                host=os.environ.get("CLICKHOUSE_LOCAL_HOST", "localhost"),
                port=int(os.environ.get("CLICKHOUSE_LOCAL_PORT", "8123")),
                username=os.environ.get("CLICKHOUSE_LOCAL_USER", "default"),
                password=os.environ.get("CLICKHOUSE_LOCAL_PASSWORD", ""),
                secure=False,
                database=os.environ.get("CLICKHOUSE_DATABASE", "default"),
                connect_timeout=2,
                send_receive_timeout=10,
            )
            client.command(_SQL_SELECT_ONE)
            self._client = client
            self._mode = "local"
            return True
        except Exception:  # noqa: BLE001
            self._client = None
            return False

    def _degrade_to_fallback(self) -> None:
        with self._lock:
            self._client = None
            self._mode = "fallback_json"

    @property
    def engine_mode(self) -> EngineMode:
        return self._mode

    def _query_named(
        self,
        sql: str,
        parameters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        if self._client is None:
            msg = "ClickHouse client not initialized"
            raise RuntimeError(msg)
        result = self._client.query(sql, parameters=parameters or {})
        return list(result.named_results())

    def warmup(self) -> dict[str, Any]:
        started = time.perf_counter()
        if self._client is None:
            return self._fallback.warmup()
        try:
            self._client.command(_SQL_SELECT_ONE)
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
            return {
                "ok": True,
                "engine_mode": self._mode,
                "elapsed_ms": elapsed_ms,
                "error": None,
            }
        except Exception as exc:  # noqa: BLE001
            self._degrade_to_fallback()
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
            return {
                "ok": False,
                "engine_mode": self._mode,
                "elapsed_ms": elapsed_ms,
                "error": type(exc).__name__,
            }

    def query_d3_context(
        self,
        plz: str,
        gitter_id_1km: str | None = None,
        era_bucket: str | None = None,
    ) -> dict[str, Any]:
        if self._client is None:
            return self._fallback.query_d3_context(
                plz=plz, gitter_id_1km=gitter_id_1km, era_bucket=era_bucket
            )

        started = time.perf_counter()
        plz_clean = plz.strip()
        prefix3 = plz_clean[:3]
        try:
            plz_rows = self._query_named(_SQL_PLZ_EXACT, {"plz": plz_clean})
            if not plz_rows and len(prefix3) == 3:
                plz_rows = self._query_named(_SQL_PLZ_PREFIX3, {"prefix3": prefix3})
            plz_info = dict(plz_rows[0]) if plz_rows else _default_plz_info(plz_clean)
            plz_info["plz"] = plz_clean

            target_gitter = gitter_id_1km or str(plz_info.get("gitter_id_1km", ""))
            zensus_rows: list[dict[str, Any]] = []
            if target_gitter:
                zensus_rows = self._query_named(
                    _SQL_ZENSUS_BY_GITTER, {"gitter_id": target_gitter}
                )
            if not zensus_rows:
                zensus_rows = self._query_named(_SQL_ZENSUS_BY_PLZ, {"plz": plz_clean})
            if not zensus_rows and len(prefix3) == 3:
                zensus_rows = self._query_named(_SQL_ZENSUS_BY_PREFIX3, {"prefix3": prefix3})
            zensus_cell = (
                dict(zensus_rows[0])
                if zensus_rows
                else _default_zensus_cell(plz_clean, target_gitter)
            )

            resolved_era = era_bucket or str(zensus_cell.get("dominant_era_bucket", "1958_1968"))
            era_rows = self._query_named(_SQL_ERA_PRIOR, {"era_bucket": resolved_era})
            if not era_rows:
                resolved_era = str(zensus_cell.get("dominant_era_bucket", "1958_1968"))
                era_rows = self._query_named(_SQL_ERA_PRIOR, {"era_bucket": resolved_era})
            era_prior = (
                dict(era_rows[0]) if era_rows else _default_era_prior(resolved_era)
            )

            mastr_rows = self._query_named(_SQL_MASTR_EXACT, {"plz": plz_clean})
            match_level = "exact_5digit"
            if not mastr_rows and len(prefix3) == 3:
                mastr_rows = self._query_named(_SQL_MASTR_PREFIX3, {"prefix3": prefix3})
                match_level = "prefix_3digit"
            if mastr_rows:
                mastr_context = dict(mastr_rows[0])
                mastr_context["plz"] = plz_clean
                mastr_context["match_level"] = match_level
            else:
                default_vnb = _default_vnb_profile()
                mastr_context = {
                    "plz": plz_clean,
                    "vnb_mastr_id": default_vnb["vnb_mastr_id"],
                    "vnb_name": default_vnb["vnb_name"],
                    "pv_count": 250,
                    "balcony_solar_count": 180,
                    "battery_count": 120,
                    "pv_total_kwp": 2900.0,
                    "match_level": "default",
                }

            vnb_rows = self._query_named(
                _SQL_VNB_PROFILE, {"vnb_mastr_id": str(mastr_context["vnb_mastr_id"])}
            )
            vnb_tab_profile = dict(vnb_rows[0]) if vnb_rows else _default_vnb_profile()

            rules = self._query_named(_SQL_STATUTORY_RULES)
            hp_archetypes = self._query_named(_SQL_HP_ARCHETYPES)
            posterior_rows = self._query_named(
                _SQL_POSTERIORS_FOR_PLZ_ERA,
                {"plz": plz_clean, "era_bucket": resolved_era},
            )
            live_by_rule: dict[str, tuple[int, int]] = {
                str(r["rule_code"]): (
                    int(r["live_confirmed_count"]),
                    int(r["live_verified_count"]),
                )
                for r in posterior_rows
            }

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
                "silent_by_default": silent_by_default,
                "server_elapsed_ms": elapsed_ms,
                "engine_mode": self._mode,
            }
        except Exception:  # noqa: BLE001
            self._degrade_to_fallback()
            return self._fallback.query_d3_context(
                plz=plz, gitter_id_1km=gitter_id_1km, era_bucket=era_bucket
            )

    def record_flag_confirmation(
        self,
        visit_id: str,
        plz: str,
        era_bucket: str,
        rule_code: str,
        confirmed: bool,
    ) -> dict[str, Any]:
        if self._client is None:
            return self._fallback.record_flag_confirmation(
                visit_id=visit_id,
                plz=plz,
                era_bucket=era_bucket,
                rule_code=rule_code,
                confirmed=confirmed,
            )

        started = time.perf_counter()
        plz_clean = plz.strip()
        try:
            zensus_rows = self._query_named(_SQL_ZENSUS_BY_PLZ, {"plz": plz_clean})
            zensus_cell = (
                dict(zensus_rows[0])
                if zensus_rows
                else _default_zensus_cell(plz_clean, "")
            )
            era_rows = self._query_named(_SQL_ERA_PRIOR, {"era_bucket": era_bucket})
            era_prior = dict(era_rows[0]) if era_rows else _default_era_prior(era_bucket)
            prior_prob = compute_rule_prior(rule_code, era_prior, zensus_cell)

            before_rows = self._query_named(
                _SQL_POSTERIOR_SINGLE,
                {"plz": plz_clean, "era_bucket": era_bucket, "rule_code": rule_code},
            )
            prev_confirmed = int(before_rows[0]["live_confirmed_count"]) if before_rows else 0
            prev_verified = int(before_rows[0]["live_verified_count"]) if before_rows else 0
            posterior_before = empirical_bayes_posterior(
                prior_prob, prev_confirmed, prev_verified, ALPHA_PRIOR
            )

            self._client.insert(
                table="visit_events",
                data=[
                    [
                        str(uuid.uuid4()),
                        visit_id,
                        "flag_confirmation",
                        "live_verified_visit",
                        plz_clean,
                        era_bucket,
                        rule_code,
                        1 if confirmed else 0,
                        "",
                        "user",
                        "",
                        "confirmed" if confirmed else "rejected",
                        "high" if confirmed else "low",
                        1.0,
                        f"Flag {rule_code} {'confirmed' if confirmed else 'rejected'}",
                        json.dumps({"confirmed": confirmed}),
                    ]
                ],
                column_names=[
                    "event_id",
                    "visit_id",
                    "event_type",
                    "provenance_type",
                    "plz",
                    "era_bucket",
                    "rule_code",
                    "confirmed",
                    "slot_key",
                    "source_type",
                    "evidence_ref",
                    "status",
                    "severity",
                    "confidence",
                    "summary",
                    "payload_json",
                ],
            )

            after_rows = self._query_named(
                _SQL_POSTERIOR_SINGLE,
                {"plz": plz_clean, "era_bucket": era_bucket, "rule_code": rule_code},
            )
            new_confirmed = int(after_rows[0]["live_confirmed_count"]) if after_rows else (
                prev_confirmed + (1 if confirmed else 0)
            )
            new_verified = int(after_rows[0]["live_verified_count"]) if after_rows else (
                prev_verified + 1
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
                "engine_mode": self._mode,
                "server_elapsed_ms": elapsed_ms,
            }
        except Exception:  # noqa: BLE001
            self._degrade_to_fallback()
            return self._fallback.record_flag_confirmation(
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
        if self._client is None:
            return self._fallback.log_decision_event(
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

        clamped_prob = max(0.0, min(0.9999, float(predicted_prob)))
        conf_bin = min(9, math.floor(clamped_prob * 10.0))
        first_flag = 1 if is_first_in_call else 0
        try:
            self._client.insert(
                table="decision_events",
                data=[
                    [
                        call_id,
                        visit_id,
                        model_name,
                        stage,
                        question_id,
                        question_type,
                        predicted_label,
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
                self._client.insert(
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
                            ground_truth_label,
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
            return {
                "logged": True,
                "call_id": call_id,
                "question_id": question_id,
                "confidence_bin": conf_bin,
                "engine_mode": self._mode,
            }
        except Exception:  # noqa: BLE001
            self._degrade_to_fallback()
            return self._fallback.log_decision_event(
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

    def get_eval_summary(self, suite_id: str | None = None) -> dict[str, Any]:
        if self._client is None:
            return self._fallback.get_eval_summary(suite_id=suite_id)

        started = time.perf_counter()
        try:
            if suite_id:
                leaderboard = self._query_named(
                    _SQL_EVAL_LEADERBOARD_SUITE, {"suite_id": suite_id}
                )
            else:
                leaderboard = self._query_named(_SQL_EVAL_LEADERBOARD_ALL)
            bin_rows = self._query_named(_SQL_CALIBRATION_BINS)
            calibration = _summarize_calibration_bins(bin_rows)
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)
            return {
                "leaderboard": leaderboard,
                "calibration": calibration,
                "engine_mode": self._mode,
                "server_elapsed_ms": elapsed_ms,
            }
        except Exception:  # noqa: BLE001
            self._degrade_to_fallback()
            return self._fallback.get_eval_summary(suite_id=suite_id)
