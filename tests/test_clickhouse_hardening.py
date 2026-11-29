"""Hardening tests for A2 (Single-CTE, Concurrency/Async, 15s Circuit Breaker) and B5 (Idempotent Write-Through Flywheel)."""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from app.adapters import clickhouse_store as ch_mod
from app.adapters.clickhouse_store import (
    _SQL_CALIBRATION_BINS,
    _SQL_D3_CONTEXT_SINGLE_CTE,
    _SQL_FLAG_CONFIRM_PRECHECK,
    _SQL_HP_ARCHETYPES,
    _SQL_SELECT_ONE,
    _SQL_STATUTORY_RULES,
    ClickHouseStore,
    InMemorySeedFallback,
    haversine_distance_m,
    round_privacy_coord,
)
from app.adapters.protocols import ClickHouseStoreProtocol
from scripts import seed_d3_clickhouse as seed_mod


class _FakeResult:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = rows

    def named_results(self) -> list[dict[str, Any]]:
        return list(self._rows)


class _VirtualClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class _StatefulFakeClickHouseClient:
    """Offline ClickHouse simulator enforcing single-flight session safety and real vote state."""

    def __init__(self, seed_fallback: InMemorySeedFallback, *, io_delay_s: float = 0.0) -> None:
        self._seed = seed_fallback
        self._io_delay_s = io_delay_s
        self._guard = threading.Lock()
        self._in_flight = False
        self.fail_next: Exception | None = None
        self.always_fail: Exception | None = None
        self.fail_command: Exception | None = None
        self.probe_entered: threading.Event | None = None
        self.probe_release: threading.Event | None = None

        self.command_calls: list[str] = []
        self.command_params: list[tuple[str, dict[str, Any]]] = []
        self.query_calls: list[tuple[str, dict[str, Any]]] = []
        self.insert_calls: list[tuple[str, list[str], list[list[Any]]]] = []

        # Simulated operational tables + MVs for full ClickHouse parity.
        self._visit_events: list[dict[str, Any]] = []
        self._regional_risk_posterior: dict[tuple[str, str, str], list[int]] = {}
        self._verified_house_twins: list[dict[str, Any]] = [
            dict(t) for t in seed_fallback._street_twins
        ]
        self._decision_events: list[dict[str, Any]] = []
        self._decision_outcomes: list[dict[str, Any]] = []
        self._eval_runs: list[dict[str, Any]] = [dict(r) for r in seed_fallback._eval_runs]
        self.calibration_bins_override: list[dict[str, Any]] | None = None

    def _enter_io(self) -> None:
        with self._guard:
            if self._in_flight:
                raise RuntimeError("Session is locked by a concurrent client")
            self._in_flight = True

    def _exit_io(self) -> None:
        with self._guard:
            self._in_flight = False

    def _maybe_fail(self, *, is_command: bool = False) -> None:
        if is_command and self.fail_command is not None:
            raise self.fail_command
        if self.always_fail is not None:
            raise self.always_fail
        if self.fail_next is not None:
            err = self.fail_next
            self.fail_next = None
            raise err

    def command(self, sql: str, parameters: dict[str, Any] | None = None) -> int:
        self._enter_io()
        try:
            if self.probe_entered is not None and sql == _SQL_SELECT_ONE:
                self.probe_entered.set()
            if self.probe_release is not None and sql == _SQL_SELECT_ONE:
                self.probe_release.wait(timeout=5.0)
            if self._io_delay_s > 0.0:
                time.sleep(self._io_delay_s)
            self.command_calls.append(sql)
            self.command_params.append((sql, dict(parameters or {})))
            self._maybe_fail(is_command=True)
            if sql.startswith("DELETE FROM ") and parameters and "visit_id" in parameters:
                vid = str(parameters["visit_id"])
                if "visit_events" in sql:
                    self._visit_events = [r for r in self._visit_events if r.get("visit_id") != vid]
                elif "decision_events" in sql:
                    self._decision_events = [
                        r for r in self._decision_events if r.get("visit_id") != vid
                    ]
                elif "decision_outcomes" in sql:
                    self._decision_outcomes = [
                        r for r in self._decision_outcomes if r.get("visit_id") != vid
                    ]
                elif "verified_house_twins" in sql:
                    self._verified_house_twins = [
                        r for r in self._verified_house_twins if r.get("visit_id") != vid
                    ]
                elif "eval_runs" in sql:
                    self._eval_runs = [r for r in self._eval_runs if r.get("visit_id") != vid]
            return 1
        finally:
            self._exit_io()

    def _posterior_for(
        self, plz: str, era_bucket: str, rule_code: str | None = None
    ) -> dict[str, tuple[int, int]]:
        """Mirror SummingMergeTree reads from regional_risk_posterior."""
        out: dict[str, tuple[int, int]] = {}
        for (p, era, rc), (conf, ver) in self._regional_risk_posterior.items():
            if p != plz or era != era_bucket:
                continue
            if rule_code is not None and rc != rule_code:
                continue
            out[rc] = (max(0, conf), max(0, ver))
        return out

    def _latest_visit_vote(
        self, rule_code: str, visit_id: str
    ) -> tuple[int, str, str, int]:
        """Mirror visit_vote checking (visit_id, rule_code) across buckets."""
        latest: tuple[str, str, str, int] | None = None
        for ev in self._visit_events:
            if (
                ev["rule_code"] == rule_code
                and ev["visit_id"] == visit_id
                and ev["event_type"] in {"flag_confirmation", "flag_confirmation_override"}
                and ev["provenance_type"] == "live_verified_visit"
                and (latest is None or ev["event_id"] >= latest[0])
            ):
                latest = (
                    ev["event_id"],
                    str(ev["plz"]),
                    str(ev["era_bucket"]),
                    int(ev["confirmed"]),
                )
        if latest is None:
            return 0, "", "", 0
        return 1, latest[1], latest[2], latest[3]

    def _eval_leaderboard(self, suite_id: str | None = None) -> list[dict[str, Any]]:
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
        rows = [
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
        rows.sort(key=lambda r: (-r["avg_field_accuracy"], r["avg_latency_ms"]))
        return rows

    def query(self, sql: str, parameters: dict[str, Any] | None = None) -> _FakeResult:
        self._enter_io()
        try:
            if self._io_delay_s > 0.0:
                time.sleep(self._io_delay_s)
            params = dict(parameters or {})
            self.query_calls.append((sql, params))
            self._maybe_fail()

            if sql == _SQL_STATUTORY_RULES:
                return _FakeResult([dict(r) for r in self._seed._rules])
            if sql == _SQL_HP_ARCHETYPES:
                return _FakeResult([dict(a) for a in self._seed._hp_archetypes])
            if sql == _SQL_D3_CONTEXT_SINGLE_CTE:
                return _FakeResult([self._build_d3_cte_row(params)])
            if sql == _SQL_FLAG_CONFIRM_PRECHECK:
                return _FakeResult([self._build_precheck_row(params)])
            if "FROM eval_leaderboard_state" in sql:
                return _FakeResult(self._eval_leaderboard(params.get("suite_id")))
            if "FROM decision_calibration_bins" in sql:
                if self.calibration_bins_override is not None:
                    return _FakeResult(list(self.calibration_bins_override))
                return _FakeResult(
                    [
                        {
                            "confidence_bin": 9,
                            "sample_count": 2,
                            "correct_count": 2,
                            "prob_sum": 1.85,
                            "call_count": 2,
                            "total_cost_usd": 0.003,
                            "total_baseline_cost_usd": 0.048,
                        }
                    ]
                )
            raise AssertionError(f"Unexpected SQL in test fake: {sql[:80]}")
        finally:
            self._exit_io()

    def _build_d3_cte_row(self, params: dict[str, Any]) -> dict[str, Any]:
        plz = params["plz"]
        req_gitter = params.get("req_gitter_id") or None
        req_era = params.get("req_era_bucket") or None

        if plz == "00000":
            # Simulate zero-row match across all reference tables (also testing NULL/0 safety).
            return {
                "plz_found": 0,
                "zensus_found": None,
                "era_found": 0,
                "mastr_found": None,
                "vnb_found": 0,
                "post_entries": [],
                "twin_count": 0,
                "twin_meter_swap_count": 0,
                "twin_asbestos_count": 0,
                "twin_tnc_count": 0,
                "twin_common_roof_tile": "",
            }

        plz_info = self._seed._lookup_plz(plz)
        zensus = self._seed._lookup_zensus(plz, req_gitter or plz_info["gitter_id_1km"])
        resolved_era = (
            req_era
            if req_era and req_era in self._seed._era_by_bucket
            else zensus["dominant_era_bucket"]
        )
        era = self._seed._era_by_bucket[resolved_era]
        mastr = self._seed._lookup_mastr(plz)
        vnb = self._seed._vnb_by_id[mastr["vnb_mastr_id"]]
        post_map = self._posterior_for(plz, resolved_era)
        post_entries = [(rc, conf, ver) for rc, (conf, ver) in post_map.items()]

        q_lat = (
            float(params["q_lat"])
            if int(params.get("has_req_lat") or 0) == 1
            else float(plz_info["lat"])
        )
        q_lon = (
            float(params["q_lon"])
            if int(params.get("has_req_lon") or 0) == 1
            else float(plz_info["lon"])
        )
        twin_count = 0
        twin_meter = 0
        twin_asbestos = 0
        twin_tnc = 0
        tile_counts: dict[str, int] = {}
        for twin in self._verified_house_twins:
            if str(twin.get("era_bucket")) != resolved_era:
                continue
            dist = haversine_distance_m(
                q_lat, q_lon, float(twin["lat_approx"]), float(twin["lon_approx"])
            )
            if dist <= 500.0:
                twin_count += 1
                twin_meter += int(twin.get("meter_swap_confirmed", 0))
                twin_asbestos += int(twin.get("asbestos_confirmed", 0))
                twin_tnc += int(twin.get("tnc_confirmed", 0))
                tile = str(twin.get("roof_tile_type") or "").strip()
                if tile:
                    tile_counts[tile] = tile_counts.get(tile, 0) + 1
        common_tile = (
            min(tile_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0]
            if tile_counts
            else ""
        )

        return {
            "plz_found": 1,
            "plz_code": plz_info["plz"],
            "plz_city": plz_info["city"],
            "plz_bundesland": plz_info["bundesland"],
            "plz_lat": plz_info["lat"],
            "plz_lon": plz_info["lon"],
            "plz_gitter_id_1km": plz_info["gitter_id_1km"],
            "zensus_found": 1,
            "z_gitter_id_1km": zensus["gitter_id_1km"],
            "z_plz": zensus["plz"],
            "z_building_count": zensus["building_count"],
            "z_share_pre_1919": zensus["share_pre_1919"],
            "z_share_1919_1948": zensus["share_1919_1948"],
            "z_share_1949_1957": zensus["share_1949_1957"],
            "z_share_1958_1968": zensus["share_1958_1968"],
            "z_share_1969_1978": zensus["share_1969_1978"],
            "z_share_1979_1983": zensus["share_1979_1983"],
            "z_share_1984_1994": zensus["share_1984_1994"],
            "z_share_1995_2001": zensus["share_1995_2001"],
            "z_share_2002_2009": zensus["share_2002_2009"],
            "z_share_2010_plus": zensus["share_2010_plus"],
            "z_dominant_era_bucket": zensus["dominant_era_bucket"],
            "z_share_gas": zensus["share_gas"],
            "z_share_oil": zensus["share_oil"],
            "z_share_hp": zensus["share_hp"],
            "z_share_district": zensus["share_district"],
            "z_share_sfh": zensus["share_sfh"],
            "era_found": 1,
            "era_bucket_str": era["era_bucket"],
            "era_u_wall": era["u_wall"],
            "era_baseline_kwh_m2a": era["baseline_kwh_m2a"],
            "era_p_prior_meter_swap": era["p_prior_meter_swap"],
            "era_p_prior_asbestos": era["p_prior_asbestos"],
            "era_p_prior_tnc": era["p_prior_tnc"],
            "era_layout_hint": era["layout_hint"],
            "mastr_found": 1,
            "m_plz": mastr["plz"],
            "m_vnb_mastr_id": mastr["vnb_mastr_id"],
            "m_vnb_name": mastr["vnb_name"],
            "m_pv_count": mastr["pv_count"],
            "m_balcony_solar_count": mastr["balcony_solar_count"],
            "m_battery_count": mastr["battery_count"],
            "m_pv_total_kwp": mastr["pv_total_kwp"],
            "m_match_level": mastr["match_level"],
            "vnb_found": 1,
            "v_vnb_mastr_id": vnb["vnb_mastr_id"],
            "v_vnb_name": vnb["vnb_name"],
            "v_tab_edition": vnb["tab_edition"],
            "v_preferred_control_box": vnb["preferred_control_box"],
            "v_apz_strictness": vnb["apz_strictness"],
            "v_sls_default_amps": vnb["sls_default_amps"],
            "v_modul1_discount_eur": vnb["modul1_discount_eur"],
            "v_notes": vnb["notes"],
            "post_entries": post_entries,
            "twin_count": twin_count,
            "twin_meter_swap_count": twin_meter,
            "twin_asbestos_count": twin_asbestos,
            "twin_tnc_count": twin_tnc,
            "twin_common_roof_tile": common_tile,
        }

    def _build_precheck_row(self, params: dict[str, Any]) -> dict[str, Any]:
        plz = params["plz"]
        era_bucket = params["era_bucket"]
        rule_code = params["rule_code"]
        visit_id = params["visit_id"]

        zensus = self._seed._lookup_zensus(plz, None)
        era = self._seed._era_by_bucket.get(era_bucket)
        post_map = self._posterior_for(plz, era_bucket, rule_code)
        live_conf, live_ver = post_map.get(rule_code, (0, 0))
        has_vote, existing_plz, existing_era, existing_conf = self._latest_visit_vote(
            rule_code, visit_id
        )

        return {
            "zensus_found": 1,
            "z_gitter_id_1km": zensus["gitter_id_1km"],
            "z_plz": zensus["plz"],
            "z_building_count": zensus["building_count"],
            "z_share_pre_1919": zensus["share_pre_1919"],
            "z_share_1919_1948": zensus["share_1919_1948"],
            "z_share_1949_1957": zensus["share_1949_1957"],
            "z_share_1958_1968": zensus["share_1958_1968"],
            "z_share_1969_1978": zensus["share_1969_1978"],
            "z_share_1979_1983": zensus["share_1979_1983"],
            "z_share_1984_1994": zensus["share_1984_1994"],
            "z_share_1995_2001": zensus["share_1995_2001"],
            "z_share_2002_2009": zensus["share_2002_2009"],
            "z_share_2010_plus": zensus["share_2010_plus"],
            "z_dominant_era_bucket": zensus["dominant_era_bucket"],
            "z_share_gas": zensus["share_gas"],
            "z_share_oil": zensus["share_oil"],
            "z_share_hp": zensus["share_hp"],
            "z_share_district": zensus["share_district"],
            "z_share_sfh": zensus["share_sfh"],
            "era_found": 1 if era else 0,
            "era_bucket_str": era["era_bucket"] if era else era_bucket,
            "era_u_wall": era["u_wall"] if era else 1.25,
            "era_baseline_kwh_m2a": era["baseline_kwh_m2a"] if era else 180.0,
            "era_p_prior_meter_swap": era["p_prior_meter_swap"] if era else 0.75,
            "era_p_prior_asbestos": era["p_prior_asbestos"] if era else 0.58,
            "era_p_prior_tnc": era["p_prior_tnc"] if era else 0.45,
            "era_layout_hint": era["layout_hint"] if era else "",
            "live_confirmed_count": live_conf,
            "live_verified_count": live_ver,
            "has_existing_vote": has_vote,
            "existing_plz": existing_plz,
            "existing_era_bucket": existing_era,
            "existing_confirmed": existing_conf,
        }

    def insert(
        self,
        *,
        table: str,
        data: list[list[Any]],
        column_names: list[str],
    ) -> None:
        self._enter_io()
        try:
            if self._io_delay_s > 0.0:
                time.sleep(self._io_delay_s)
            self._maybe_fail()
            self.insert_calls.append((table, list(column_names), [list(r) for r in data]))
            for raw_row in data:
                record = dict(zip(column_names, raw_row, strict=True))
                if table == "visit_events":
                    self._visit_events.append(record)
                    # Simulate mv_regional_risk_posterior -> regional_risk_posterior (SummingMergeTree).
                    if (
                        record.get("event_type") in {"flag_confirmation", "flag_confirmation_override"}
                        and record.get("provenance_type") == "live_verified_visit"
                    ):
                        sc = int(record.get("signed_confirmed_delta", 0))
                        sv = int(record.get("signed_verified_delta", 0))
                        if sv != 0 or sc != 0:
                            d_conf, d_ver = sc, sv
                        elif record.get("event_type") == "flag_confirmation":
                            d_conf, d_ver = int(record.get("confirmed", 0)), 1
                        else:
                            d_conf, d_ver = 0, 0
                        key = (
                            str(record["plz"]),
                            str(record["era_bucket"]),
                            str(record["rule_code"]),
                        )
                        cur = self._regional_risk_posterior.setdefault(key, [0, 0])
                        cur[0] += d_conf
                        cur[1] += d_ver
                elif table == "decision_events":
                    self._decision_events.append(record)
                elif table == "decision_outcomes":
                    self._decision_outcomes.append(record)
                elif table == "eval_runs":
                    self._eval_runs.append(record)
        finally:
            self._exit_io()


def _make_mock_cloud_store(
    *,
    clock: _VirtualClock | None = None,
    cooldown_s: float = 15.0,
    ref_cache_ttl_s: float = 300.0,
    io_delay_s: float = 0.0,
) -> tuple[ClickHouseStore, _StatefulFakeClickHouseClient, _VirtualClock]:
    vclock = clock or _VirtualClock()
    store = ClickHouseStore(
        force_mode="fallback_json",
        circuit_cooldown_s=cooldown_s,
        ref_cache_ttl_s=ref_cache_ttl_s,
        clock=vclock,
    )
    fake = _StatefulFakeClickHouseClient(store._fallback, io_delay_s=io_delay_s)
    store._client = fake
    store._mode = "cloud"
    store._preferred_mode = "cloud"
    store._circuit_state = "closed"
    store._degraded_until = 0.0
    return store, fake, vclock


# ---------------------------------------------------------------------------
# A2.1: Single-CTE Query + 300s Reference Cache + Protocol Parity
# ---------------------------------------------------------------------------


def test_protocol_conformance_and_sql_parameterization_safety() -> None:
    """Both ClickHouseStore and InMemorySeedFallback conform to ClickHouseStoreProtocol and safe SQL."""
    fallback = InMemorySeedFallback()
    store = ClickHouseStore(force_mode="fallback_json")
    assert isinstance(fallback, ClickHouseStoreProtocol)
    assert isinstance(store, ClickHouseStoreProtocol)

    # Verify strict ClickHouse named parameter syntax and LowCardinality/Nullable coalesce guards.
    for sql in (_SQL_D3_CONTEXT_SINGLE_CTE, _SQL_FLAG_CONFIRM_PRECHECK):
        assert "{plz:String}" in sql
        assert "{prefix3:String}" in sql
        assert "{has_prefix3:UInt8}" in sql
        assert "%s" not in sql
    assert "coalesce(nullIf(toString(" in _SQL_D3_CONTEXT_SINGLE_CTE
    assert "groupArray(" in _SQL_D3_CONTEXT_SINGLE_CTE


def test_single_cte_query_and_300s_reference_cache_lifecycle() -> None:
    """After warmup(), query_d3_context() issues EXACTLY 1 CTE query until the 300s ref cache expires."""
    store, fake, vclock = _make_mock_cloud_store(ref_cache_ttl_s=300.0)

    warm = store.warmup()
    assert warm["ok"] is True
    assert warm["engine_mode"] == "cloud"
    # Warmup ran SELECT 1 + 2 immutable ref table queries (rules + archetypes).
    assert len(fake.command_calls) == 1
    assert len(fake.query_calls) == 2

    fake.query_calls.clear()

    # First D3 lookup: EXACTLY 1 ClickHouse CTE round-trip!
    ctx_1 = store.query_d3_context("86150", era_bucket="1958_1968")
    assert ctx_1["engine_mode"] == "cloud"
    assert ctx_1["plz_info"]["city"] == "Augsburg"
    assert ctx_1["vnb_tab_profile"]["vnb_name"] == "swa Netze"
    assert len(ctx_1["statutory_rules"]) == 22
    assert len(ctx_1["hp_acoustic_archetypes"]) == 8
    assert len(fake.query_calls) == 1
    assert fake.query_calls[0][0] == _SQL_D3_CONTEXT_SINGLE_CTE

    # Mutate returned dicts/lists to verify defensive copy isolation of RAM cache.
    ctx_1["statutory_rules"][0]["title_en"] = "MUTATED"
    ctx_1["statutory_rules"][0]["target_canonical_keys"].append("corrupted.key")
    ctx_1["hp_acoustic_archetypes"][0]["lwa_night_db"] = 999.0

    # At t + 299s: still within 300s TTL -> STILL exactly 1 CTE query, unmutated cache.
    vclock.advance(299.0)
    fake.query_calls.clear()
    ctx_2 = store.query_d3_context("86316", era_bucket="2010_plus")
    assert len(fake.query_calls) == 1
    assert ctx_2["vnb_tab_profile"]["vnb_name"] == "LEW Verteilnetz"
    assert ctx_2["statutory_rules"][0]["title_en"] != "MUTATED"
    assert "corrupted.key" not in ctx_2["statutory_rules"][0]["target_canonical_keys"]
    assert ctx_2["hp_acoustic_archetypes"][0]["lwa_night_db"] != 999.0

    # At t + 301s: TTL expired -> refreshes 2 ref tables + 1 CTE query = 3 queries.
    vclock.advance(2.0)
    fake.query_calls.clear()
    ctx_3 = store.query_d3_context("10115", era_bucket="1969_1978")
    assert ctx_3["vnb_tab_profile"]["vnb_name"] == "Stromnetz Berlin"
    assert len(fake.query_calls) == 3

    # Next call right after refresh -> back to 1 CTE query.
    fake.query_calls.clear()
    store.query_d3_context("10115", era_bucket="1969_1978")
    assert len(fake.query_calls) == 1


def test_single_cte_zero_row_unknown_plz_falls_back_to_defaults_cleanly() -> None:
    """Zero-row CTE results (both 0 and None found flags) cleanly synthesize German defaults."""
    store, fake, _ = _make_mock_cloud_store()
    store.warmup()
    fake.query_calls.clear()

    ctx = store.query_d3_context("00000")
    assert ctx["engine_mode"] == "cloud"
    assert len(fake.query_calls) == 1
    assert ctx["plz_info"]["plz"] == "00000"
    assert ctx["plz_info"]["city"] == "Deutschland"
    assert ctx["vnb_tab_profile"]["vnb_name"] == "Regional Default VNB"
    assert ctx["vnb_tab_profile"]["known"] is False
    assert ctx["mastr_context"]["pv_count"] == 0
    assert ctx["mastr_context"]["sample_n"] == 0
    assert ctx["mastr_context"]["known"] is False
    assert ctx["resolved_era_bucket"] == "1958_1968"
    assert len(ctx["statutory_rules"]) == 22


# ---------------------------------------------------------------------------
# A2.2: Concurrency Safety + autogenerate_session_id=False + Async Methods
# ---------------------------------------------------------------------------


def test_connectors_disable_sticky_session_id() -> None:
    """Both Cloud and Local clickhouse_connect.get_client calls pass autogenerate_session_id=False."""
    captured_kwargs: list[dict[str, Any]] = []

    class _DummyClient:
        def command(self, sql: str) -> int:
            return 1

    def _fake_get_client(**kwargs: Any) -> _DummyClient:
        captured_kwargs.append(kwargs)
        return _DummyClient()

    with (
        patch.dict(
            "os.environ",
            {
                "CLICKHOUSE_HOST": "example.clickhouse.cloud",
                "CLICKHOUSE_HTTP_PORT": "8443",
                "CLICKHOUSE_USER": "default",
                "CLICKHOUSE_PASSWORD": "test-only-not-real",
                "CLICKHOUSE_SECURE": "true",
            },
            clear=False,
        ),
        patch("clickhouse_connect.get_client", side_effect=_fake_get_client),
    ):
        cloud_store = ClickHouseStore(force_mode="cloud")
        assert cloud_store.engine_mode == "cloud"
        local_store = ClickHouseStore(force_mode="local")
        assert local_store.engine_mode == "local"

    assert len(captured_kwargs) == 2
    assert captured_kwargs[0]["autogenerate_session_id"] is False
    assert captured_kwargs[1]["autogenerate_session_id"] is False


def _drive_coroutine(coro: Any) -> Any:
    """Drive a coroutine to completion without opening a Windows loopback self-pipe socket."""
    try:
        coro.send(None)
    except StopIteration as stop:
        return stop.value
    raise AssertionError("Coroutine yielded unexpectedly instead of completing")


def test_concurrent_threads_and_async_methods_never_hit_session_locked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """16 concurrent threads + all 5 *_async coroutines serialize cleanly with zero session lock errors."""
    store, _fake, _ = _make_mock_cloud_store(io_delay_s=0.002)
    store.warmup()

    def _thread_worker(idx: int) -> dict[str, Any]:
        if idx % 3 == 0:
            return store.record_flag_confirmation(
                visit_id=f"thread-visit-{idx}",
                plz="86150",
                era_bucket="1958_1968",
                rule_code="VDE4100-APZ-RFZ",
                confirmed=True,
            )
        return store.query_d3_context("86150", era_bucket="1958_1968")

    with ThreadPoolExecutor(max_workers=8) as pool:
        thread_results = list(pool.map(_thread_worker, range(16)))

    assert len(thread_results) == 16
    assert all(r["engine_mode"] == "cloud" for r in thread_results)
    assert store.circuit_status()["trip_count"] == 0

    # Verify all 5 *_async methods offload via asyncio.to_thread and remain thread-safe under concurrency.
    offloaded_names: list[str] = []
    offload_lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=7) as async_pool:

        async def _concurrent_to_thread(fn: Any, *args: Any, **kwargs: Any) -> Any:
            with offload_lock:
                offloaded_names.append(getattr(fn, "__name__", str(fn)))
            fut: Future[Any] = async_pool.submit(fn, *args, **kwargs)
            return fut.result(timeout=5.0)

        monkeypatch.setattr(ch_mod.asyncio, "to_thread", _concurrent_to_thread)

        coros = [
            store.query_d3_context_async("86150", era_bucket="1958_1968"),
            store.query_d3_context_async("86316", era_bucket="2010_plus"),
            store.query_d3_context_async("10115", era_bucket="1969_1978"),
            store.record_flag_confirmation_async(
                "async-v1", "86150", "1958_1968", "TRGS519-CORRUGATED", True
            ),
            store.log_decision_event_async(
                call_id="async-call-1",
                visit_id="async-v1",
                model_name="gemini-decision-1",
                stage="gate",
                question_id="trgs519_corrugated_check",
                question_type="noul",
                predicted_label="yes",
                predicted_prob=0.91,
                is_correct=True,
            ),
            store.get_eval_summary_async(),
            store.warmup_async(),
        ]
        # Drive all 7 coroutines concurrently across real threads.
        with ThreadPoolExecutor(max_workers=7) as driver_pool:
            async_results = list(driver_pool.map(_drive_coroutine, coros))

    assert len(async_results) == 7
    assert all(r["engine_mode"] == "cloud" for r in async_results)
    assert set(offloaded_names) == {
        "query_d3_context",
        "record_flag_confirmation",
        "log_decision_event",
        "get_eval_summary",
        "warmup",
    }
    assert store.circuit_status()["trip_count"] == 0


# ---------------------------------------------------------------------------
# A2.3: 15s Half-Open Self-Healing Circuit Breaker
# ---------------------------------------------------------------------------


def test_circuit_breaker_degrades_for_15s_and_self_heals_automatically() -> None:
    """Transient Cloud failure opens circuit for 15s, serves fallback, then half-open probes and heals."""
    store, fake, vclock = _make_mock_cloud_store(cooldown_s=15.0)
    store.warmup()
    fake.query_calls.clear()
    fake.command_calls.clear()

    # 1. Transient WAN failure trips circuit breaker and serves THIS call from fallback.
    fake.fail_next = ConnectionError("ClickHouse Cloud WAN timeout")
    degraded_ctx = store.query_d3_context("86150", era_bucket="1958_1968")
    assert degraded_ctx["engine_mode"] == "fallback_json"
    assert store.engine_mode == "fallback_json"

    status_open = store.circuit_status()
    assert status_open["state"] == "open"
    assert status_open["trip_count"] == 1
    assert status_open["cooldown_remaining_s"] == pytest.approx(15.0, abs=0.01)

    # 2. During 15s cooldown, NO network queries hit ClickHouse at all.
    calls_before_cooldown = len(fake.query_calls)
    vclock.advance(14.5)
    mid_ctx = store.query_d3_context("86150", era_bucket="1958_1968")
    assert mid_ctx["engine_mode"] == "fallback_json"
    assert len(fake.query_calls) == calls_before_cooldown
    assert len(fake.command_calls) == 0

    # Warmup during open cooldown returns CircuitOpen without hitting network.
    warm_open = store.warmup()
    assert warm_open["ok"] is False
    assert warm_open["error"] == "CircuitOpen"
    assert len(fake.command_calls) == 0

    # 3. At t + 15.0s, half-open probe fails while Cloud is still down -> re-opens for another 15s.
    vclock.advance(0.6)
    fake.fail_command = OSError("Still unreachable")
    with patch.object(store, "_try_connect_cloud", return_value=False):
        still_down_ctx = store.query_d3_context("86150", era_bucket="1958_1968")
    assert still_down_ctx["engine_mode"] == "fallback_json"
    assert store.circuit_status()["state"] == "open"
    assert store.circuit_status()["trip_count"] == 2

    # 4. Advance another 15s and restore Cloud -> half-open probe succeeds and heals back to "cloud"!
    fake.fail_command = None
    vclock.advance(15.1)
    healed_ctx = store.query_d3_context("86150", era_bucket="1958_1968")
    assert healed_ctx["engine_mode"] == "cloud"
    assert store.engine_mode == "cloud"
    status_healed = store.circuit_status()
    assert status_healed["state"] == "closed"
    assert status_healed["recovery_count"] == 1
    assert status_healed["cooldown_remaining_s"] == 0.0


def test_circuit_breaker_half_open_probe_is_single_flight() -> None:
    """While Thread 1 runs a half-open probe, concurrent Thread 2 immediately serves fallback."""
    store, fake, vclock = _make_mock_cloud_store(cooldown_s=15.0)
    store.warmup()

    # Open the circuit.
    fake.fail_next = TimeoutError("Transient timeout")
    store.query_d3_context("86150", era_bucket="1958_1968")
    assert store.circuit_status()["state"] == "open"

    # Advance past cooldown and pause the probe inside SELECT 1.
    vclock.advance(16.0)
    fake.probe_entered = threading.Event()
    fake.probe_release = threading.Event()
    fake.command_calls.clear()

    t1_result: dict[str, Any] = {}

    def _run_prober() -> None:
        t1_result["ctx"] = store.query_d3_context("86150", era_bucket="1958_1968")

    t1 = threading.Thread(target=_run_prober)
    t1.start()
    assert fake.probe_entered.wait(timeout=3.0)

    # Thread 2 arrives while Thread 1 is probing -> instant fallback, no second probe!
    t2_ctx = store.query_d3_context("86150", era_bucket="1958_1968")
    assert t2_ctx["engine_mode"] == "fallback_json"
    assert len(fake.command_calls) == 0  # Only Thread 1's probe is in-flight (not yet appended)

    fake.probe_release.set()
    t1.join(timeout=5.0)
    assert t1_result["ctx"]["engine_mode"] == "cloud"
    assert len(fake.command_calls) == 1
    assert store.circuit_status()["state"] == "closed"


# ---------------------------------------------------------------------------
# B5: Idempotent (visit_id, rule_code) Flywheel + Vote Flip + Write-Through
# ---------------------------------------------------------------------------


def test_b5_idempotent_confirmation_and_vote_flip_in_fallback() -> None:
    """InMemorySeedFallback enforces (visit_id, rule_code) idempotency and clean vote flipping."""
    fb = InMemorySeedFallback()

    # 1. First confirmation: 75.0% -> 77.3% (1/1)
    r1 = fb.record_flag_confirmation("v-1", "86150", "1958_1968", "VDE4100-APZ-RFZ", True)
    assert r1["idempotent_replay"] is False
    assert r1["vote_flipped"] is False
    assert r1["live_verified_count"] == 1
    assert r1["live_confirmed_count"] == 1
    assert r1["posterior_before"] == pytest.approx(0.7500, abs=1e-4)
    assert r1["posterior_after"] == pytest.approx(0.7727, abs=1e-4)

    # 2. Double-click replay: safe no-op, stays 77.3%, does NOT jump to 79.2%!
    r2 = fb.record_flag_confirmation("v-1", "86150", "1958_1968", "VDE4100-APZ-RFZ", True)
    assert r2["idempotent_replay"] is True
    assert r2["vote_flipped"] is False
    assert r2["live_verified_count"] == 1
    assert r2["live_confirmed_count"] == 1
    assert r2["posterior_before"] == pytest.approx(0.7727, abs=1e-4)
    assert r2["posterior_after"] == pytest.approx(0.7727, abs=1e-4)

    # 3. Flip vote to False: verified stays 1, confirmed -> 0, posterior -> (7.5+0)/11 = 0.6818
    r3 = fb.record_flag_confirmation("v-1", "86150", "1958_1968", "VDE4100-APZ-RFZ", False)
    assert r3["idempotent_replay"] is False
    assert r3["vote_flipped"] is True
    assert r3["live_verified_count"] == 1
    assert r3["live_confirmed_count"] == 0
    assert r3["posterior_before"] == pytest.approx(0.7727, abs=1e-4)
    assert r3["posterior_after"] == pytest.approx(0.6818, abs=1e-4)

    # 4. Replay False -> safe no-op.
    r4 = fb.record_flag_confirmation("v-1", "86150", "1958_1968", "VDE4100-APZ-RFZ", False)
    assert r4["idempotent_replay"] is True
    assert r4["live_verified_count"] == 1
    assert r4["live_confirmed_count"] == 0
    assert r4["posterior_after"] == pytest.approx(0.6818, abs=1e-4)

    # 5. Flip back to True + second distinct visit -> 2/2 => (7.5+2)/12 = 0.7917
    r5 = fb.record_flag_confirmation("v-1", "86150", "1958_1968", "VDE4100-APZ-RFZ", True)
    assert r5["vote_flipped"] is True
    assert r5["live_verified_count"] == 1
    assert r5["live_confirmed_count"] == 1
    assert r5["posterior_after"] == pytest.approx(0.7727, abs=1e-4)

    r6 = fb.record_flag_confirmation("v-2", "86150", "1958_1968", "VDE4100-APZ-RFZ", True)
    assert r6["idempotent_replay"] is False
    assert r6["vote_flipped"] is False
    assert r6["live_verified_count"] == 2
    assert r6["live_confirmed_count"] == 2
    assert r6["posterior_after"] == pytest.approx(0.7917, abs=1e-4)


def test_b5_cloud_idempotency_vote_flip_and_monotonic_event_ids() -> None:
    """ClickHouse Cloud mode enforces (visit_id, rule_code) idempotency, override flip, and sortable event_ids."""
    store, fake, _ = _make_mock_cloud_store()
    store.warmup()

    # 1. First confirmation on Cloud -> 1 precheck query + 1 insert into visit_events.
    fake.query_calls.clear()
    fake.insert_calls.clear()
    r1 = store.record_flag_confirmation("cloud-v1", "86150", "1958_1968", "VDE4100-APZ-RFZ", True)
    assert r1["engine_mode"] == "cloud"
    assert r1["idempotent_replay"] is False
    assert r1["vote_flipped"] is False
    assert r1["posterior_before"] == pytest.approx(0.7500, abs=1e-4)
    assert r1["posterior_after"] == pytest.approx(0.7727, abs=1e-4)
    assert len(fake.query_calls) == 1
    assert len(fake.insert_calls) == 1
    first_event_id = fake.insert_calls[0][2][0][0]
    first_event_type = fake.insert_calls[0][2][0][2]
    assert first_event_type == "flag_confirmation"

    # 2. Double-click replay -> 1 precheck query + ZERO inserts!
    fake.query_calls.clear()
    fake.insert_calls.clear()
    r2 = store.record_flag_confirmation("cloud-v1", "86150", "1958_1968", "VDE4100-APZ-RFZ", True)
    assert r2["engine_mode"] == "cloud"
    assert r2["idempotent_replay"] is True
    assert r2["vote_flipped"] is False
    assert r2["live_verified_count"] == 1
    assert r2["live_confirmed_count"] == 1
    assert r2["posterior_before"] == pytest.approx(0.7727, abs=1e-4)
    assert r2["posterior_after"] == pytest.approx(0.7727, abs=1e-4)
    assert len(fake.query_calls) == 1
    assert len(fake.insert_calls) == 0

    # 3. Flip vote to False -> inserts flag_confirmation_override with strictly greater event_id!
    fake.insert_calls.clear()
    r3 = store.record_flag_confirmation("cloud-v1", "86150", "1958_1968", "VDE4100-APZ-RFZ", False)
    assert r3["engine_mode"] == "cloud"
    assert r3["idempotent_replay"] is False
    assert r3["vote_flipped"] is True
    assert r3["live_verified_count"] == 1
    assert r3["live_confirmed_count"] == 0
    assert r3["posterior_before"] == pytest.approx(0.7727, abs=1e-4)
    assert r3["posterior_after"] == pytest.approx(0.6818, abs=1e-4)
    assert len(fake.insert_calls) == 1
    second_event_id = fake.insert_calls[0][2][0][0]
    second_event_type = fake.insert_calls[0][2][0][2]
    assert second_event_type == "flag_confirmation_override"
    assert second_event_id > first_event_id

    # Verify subsequent D3 context on Cloud sees flipped 68.2% posterior.
    ctx = store.query_d3_context("86150", era_bucket="1958_1968")
    assert ctx["rule_posteriors"]["VDE4100-APZ-RFZ"]["posterior_prob"] == pytest.approx(
        0.6818, abs=1e-4
    )
    assert ctx["rule_posteriors"]["VDE4100-APZ-RFZ"]["live_verified_count"] == 1
    assert ctx["rule_posteriors"]["VDE4100-APZ-RFZ"]["live_confirmed_count"] == 0


def test_b5_write_through_survives_mid_demo_wifi_drop_without_regression() -> None:
    """Cloud flag confirmations & decision events write through to fallback so Wi-Fi loss never regresses."""
    store, fake, _ = _make_mock_cloud_store(cooldown_s=15.0)
    store.warmup()

    baseline_samples = store._fallback.get_eval_summary()["calibration"]["total_samples"]

    # 1. Confirm flag + log decision outcome while Cloud is live.
    conf_res = store.record_flag_confirmation(
        "demo-visit-1", "86150", "1958_1968", "VDE4100-APZ-RFZ", True
    )
    assert conf_res["engine_mode"] == "cloud"
    assert conf_res["posterior_after"] == pytest.approx(0.7727, abs=1e-4)

    dec_res = store.log_decision_event(
        call_id="demo-call-99",
        visit_id="demo-visit-1",
        model_name="gemini-decision-1",
        stage="gate",
        question_id="vde4100_apz_rfz_space",
        question_type="choice",
        predicted_label="replacement_required",
        predicted_prob=0.92,
        is_first_in_call=True,
        cost_usd=0.0015,
        baseline_all_llm_cost_usd=0.0240,
        is_correct=True,
        ground_truth_label="replacement_required",
    )
    assert dec_res["engine_mode"] == "cloud"

    # 2. Mid-demo Wi-Fi drop! All subsequent calls degrade to InMemorySeedFallback.
    fake.always_fail = OSError("Wi-Fi disconnected")

    # D3 context served from fallback MUST keep 77.3% (NEVER jump back to 75.0%!).
    fallback_ctx = store.query_d3_context("86150", era_bucket="1958_1968")
    assert fallback_ctx["engine_mode"] == "fallback_json"
    vde_post = fallback_ctx["rule_posteriors"]["VDE4100-APZ-RFZ"]
    assert vde_post["posterior_prob"] == pytest.approx(0.7727, abs=1e-4)
    assert vde_post["live_verified_count"] == 1
    assert vde_post["live_confirmed_count"] == 1

    # Replaying the same (visit_id, rule_code, True) offline MUST stay idempotent (no double-count!).
    replay_offline = store.record_flag_confirmation(
        "demo-visit-1", "86150", "1958_1968", "VDE4100-APZ-RFZ", True
    )
    assert replay_offline["engine_mode"] == "fallback_json"
    assert replay_offline["idempotent_replay"] is True
    assert replay_offline["live_verified_count"] == 1
    assert replay_offline["posterior_after"] == pytest.approx(0.7727, abs=1e-4)

    # Eval summary served from fallback MUST preserve the live decision outcome logged before Wi-Fi loss!
    fallback_eval = store.get_eval_summary()
    assert fallback_eval["engine_mode"] == "fallback_json"
    assert fallback_eval["calibration"]["total_samples"] == baseline_samples + 1


# ---------------------------------------------------------------------------
# Niche 1-4 & MV Hardening: Signed Deltas, GDPR TTL, Street Twins, tau_fill, Eval Runs
# ---------------------------------------------------------------------------


def test_ddl_gdpr_ttl_mv_signed_deltas_and_street_twin_schema() -> None:
    """Verify DDL includes GDPR column TTL, ZSTD(3), Int64 signed-delta MV, and verified_house_twins."""
    ddl_joined = "\n".join(seed_mod.DDL_STATEMENTS)

    # 2.2 MV & signed delta columns
    assert "signed_confirmed_delta Int8 DEFAULT 0" in ddl_joined
    assert "signed_verified_delta  Int8 DEFAULT 0" in ddl_joined
    assert "lat_approx             Float64 DEFAULT 0.0" in ddl_joined
    assert "lon_approx             Float64 DEFAULT 0.0" in ddl_joined
    assert "roof_tile_type         LowCardinality(String) DEFAULT ''" in ddl_joined
    assert "live_confirmed_count Int64" in ddl_joined
    assert "live_verified_count  Int64" in ddl_joined
    assert "event_type IN ('flag_confirmation', 'flag_confirmation_override')" in ddl_joined

    # Niche 4: GDPR column TTL + ZSTD(3)
    for col in ("evidence_ref", "summary", "payload_json"):
        assert f"{col}" in ddl_joined
    assert "CODEC(ZSTD(3)) TTL toDateTime(event_ts) + INTERVAL 30 DAY" in ddl_joined

    # Niche 1: verified_house_twins DDL
    assert "CREATE TABLE IF NOT EXISTS verified_house_twins" in ddl_joined
    assert "ORDER BY (era_bucket, plz, visit_id)" in ddl_joined

    # Verify CTE SQL reads directly from regional_risk_posterior & uses geoDistance
    assert "FROM regional_risk_posterior" in _SQL_D3_CONTEXT_SINGLE_CTE
    assert "greatest(0, toInt64(sum(live_confirmed_count)))" in _SQL_D3_CONTEXT_SINGLE_CTE
    assert "greatest(0, toInt64(sum(live_verified_count)))" in _SQL_D3_CONTEXT_SINGLE_CTE
    assert "FROM verified_house_twins" in _SQL_D3_CONTEXT_SINGLE_CTE
    assert "geoDistance(" in _SQL_D3_CONTEXT_SINGLE_CTE
    assert "FROM regional_risk_posterior" in _SQL_FLAG_CONFIRM_PRECHECK
    assert "greatest(0, toInt64(sum(live_confirmed_count)))" in _SQL_FLAG_CONFIRM_PRECHECK
    assert "FROM visit_events" in _SQL_FLAG_CONFIRM_PRECHECK  # visit_vote idempotency check


def test_signed_delta_vote_flip_and_cross_bucket_move_via_mv() -> None:
    """record_flag_confirmation writes exact signed deltas for first vote, same-bucket flip, and bucket move."""
    store, fake, _ = _make_mock_cloud_store()
    store.warmup()
    fake.insert_calls.clear()

    # 1. First vote in (86150, 1958_1968, True) -> signed_confirmed_delta=+1, signed_verified_delta=+1
    r1 = store.record_flag_confirmation("move-v1", "86150", "1958_1968", "VDE4100-APZ-RFZ", True)
    assert r1["live_confirmed_count"] == 1
    assert r1["live_verified_count"] == 1
    cols1, rows1 = fake.insert_calls[-1][1], fake.insert_calls[-1][2]
    rec1 = dict(zip(cols1, rows1[0], strict=True))
    assert rec1["signed_confirmed_delta"] == 1
    assert rec1["signed_verified_delta"] == 1

    # 2. Same-bucket flip -> False: signed_confirmed_delta=-1, signed_verified_delta=0
    r2 = store.record_flag_confirmation("move-v1", "86150", "1958_1968", "VDE4100-APZ-RFZ", False)
    assert r2["vote_flipped"] is True
    assert r2["live_confirmed_count"] == 0
    assert r2["live_verified_count"] == 1
    cols2, rows2 = fake.insert_calls[-1][1], fake.insert_calls[-1][2]
    rec2 = dict(zip(cols2, rows2[0], strict=True))
    assert rec2["signed_confirmed_delta"] == -1
    assert rec2["signed_verified_delta"] == 0

    # 3. Same-bucket flip back -> True: signed_confirmed_delta=+1, signed_verified_delta=0
    r3 = store.record_flag_confirmation("move-v1", "86150", "1958_1968", "VDE4100-APZ-RFZ", True)
    assert r3["vote_flipped"] is True
    assert r3["live_confirmed_count"] == 1
    assert r3["live_verified_count"] == 1
    cols3, rows3 = fake.insert_calls[-1][1], fake.insert_calls[-1][2]
    rec3 = dict(zip(cols3, rows3[0], strict=True))
    assert rec3["signed_confirmed_delta"] == 1
    assert rec3["signed_verified_delta"] == 0

    # 4. Cross-bucket move to (10115, pre_1919, False):
    #    old bucket gets (-1, -1); new bucket gets (0, +1).
    r4 = store.record_flag_confirmation("move-v1", "10115", "pre_1919", "VDE4100-APZ-RFZ", False)
    assert r4["vote_flipped"] is True
    assert r4["live_confirmed_count"] == 0
    assert r4["live_verified_count"] == 1
    cols4, rows4 = fake.insert_calls[-1][1], fake.insert_calls[-1][2]
    assert len(rows4) == 2
    old_rec = dict(zip(cols4, rows4[0], strict=True))
    new_rec = dict(zip(cols4, rows4[1], strict=True))
    assert (old_rec["plz"], old_rec["era_bucket"]) == ("86150", "1958_1968")
    assert old_rec["signed_confirmed_delta"] == -1
    assert old_rec["signed_verified_delta"] == -1
    assert (new_rec["plz"], new_rec["era_bucket"]) == ("10115", "pre_1919")
    assert new_rec["signed_confirmed_delta"] == 0
    assert new_rec["signed_verified_delta"] == 1
    assert new_rec["event_id"] > old_rec["event_id"]

    # Old bucket must now read 0/0 in both Cloud and write-through Fallback!
    ctx_old = store.query_d3_context("86150", era_bucket="1958_1968")
    assert ctx_old["rule_posteriors"]["VDE4100-APZ-RFZ"]["live_verified_count"] == 0
    assert ctx_old["rule_posteriors"]["VDE4100-APZ-RFZ"]["live_confirmed_count"] == 0
    fb_old = store._fallback.query_d3_context("86150", era_bucket="1958_1968")
    assert fb_old["rule_posteriors"]["VDE4100-APZ-RFZ"]["live_verified_count"] == 0
    assert fb_old["rule_posteriors"]["VDE4100-APZ-RFZ"]["live_confirmed_count"] == 0

    ctx_new = store.query_d3_context("10115", era_bucket="pre_1919")
    assert ctx_new["rule_posteriors"]["VDE4100-APZ-RFZ"]["live_verified_count"] == 1
    assert ctx_new["rule_posteriors"]["VDE4100-APZ-RFZ"]["live_confirmed_count"] == 0


def test_street_twin_geodistance_and_haversine_parity() -> None:
    """Niche 1: query_d3_context returns matching 500m street_twin priors in Cloud & Fallback."""
    store, _fake, _ = _make_mock_cloud_store()
    store.warmup()

    # Omitted lat/lon resolves from PLZ centroid (86150 -> 4 neighbors within 500m).
    cloud_ctx = store.query_d3_context("86150", era_bucket="1958_1968")
    fb_ctx = store._fallback.query_d3_context("86150", era_bucket="1958_1968")

    for ctx in (cloud_ctx, fb_ctx):
        st = ctx["street_twin"]
        assert st["radius_m"] == 500
        assert st["era_bucket"] == "1958_1968"
        assert st["neighbor_count"] == 4
        assert st["provenance"] == "anonymized_street_twin_geodistance"
        assert st["common_roof_tile"] == "concrete_tile"
        assert st["confirmed_rates"]["VDE4100-APZ-RFZ"] == pytest.approx(0.75, abs=1e-4)
        assert st["confirmed_rates"]["TRGS519-CORRUGATED"] == pytest.approx(0.50, abs=1e-4)
        assert st["confirmed_rates"]["VDE4100-TNC"] == pytest.approx(0.50, abs=1e-4)

    # Explicit coordinates > 5 km away yield 0 neighbors and None common_roof_tile.
    far_cloud = store.query_d3_context("86150", era_bucket="1958_1968", lat=48.450, lon=10.990)
    far_fb = store._fallback.query_d3_context(
        "86150", era_bucket="1958_1968", lat=48.450, lon=10.990
    )
    assert far_cloud["street_twin"]["neighbor_count"] == 0
    assert far_cloud["street_twin"]["common_roof_tile"] is None
    assert far_fb["street_twin"]["neighbor_count"] == 0

    # Verify privacy coordinate rounding helper keeps 3 decimals (~100m grid).
    assert round_privacy_coord(48.370512) == 48.371


def test_conformal_tau_fill_auto_tuner_and_eval_summary_reuse() -> None:
    """Niche 3: get_calibrated_thresholds tunes tau_fill from bins and reuses bin_rows in get_eval_summary."""
    store, fake, _ = _make_mock_cloud_store()
    store.warmup()

    # 1. Fewer than min_samples -> returns safe defaults (0.82 / 0.90), calibrated=False.
    default_t = store.get_calibrated_thresholds(min_samples=20)
    assert default_t["calibrated"] is False
    assert default_t["tau_fill_standard"] == 0.82
    assert default_t["tau_fill_grid"] == 0.90

    # 2. Bin 8 achieves >= 95% precision with >= 5 tail samples -> tunes down to [0.80, 0.88].
    fake.calibration_bins_override = [
        {"confidence_bin": 7, "sample_count": 10, "correct_count": 7, "prob_sum": 7.5},
        {"confidence_bin": 8, "sample_count": 20, "correct_count": 19, "prob_sum": 17.0},
        {"confidence_bin": 9, "sample_count": 10, "correct_count": 10, "prob_sum": 9.5},
    ]
    bin8_t = store.get_calibrated_thresholds(min_samples=20, target_precision=0.95)
    assert bin8_t["calibrated"] is True
    assert bin8_t["selected_bin"] == 8
    assert bin8_t["tau_fill_standard"] == 0.80
    assert bin8_t["tau_fill_grid"] == 0.88

    # 3. Bin 8 below 95%, bin 9 >= 95% -> tunes to [0.90, 0.94].
    fake.calibration_bins_override = [
        {"confidence_bin": 8, "sample_count": 20, "correct_count": 17, "prob_sum": 16.8},
        {"confidence_bin": 9, "sample_count": 20, "correct_count": 19, "prob_sum": 18.8},
    ]
    bin9_t = store.get_calibrated_thresholds(min_samples=20, target_precision=0.95)
    assert bin9_t["calibrated"] is True
    assert bin9_t["selected_bin"] == 9
    assert bin9_t["tau_fill_standard"] == 0.90
    assert bin9_t["tau_fill_grid"] == 0.94

    # 4. Neither bin >= 95% -> tightens to max safety clamp [0.94, 0.95].
    fake.calibration_bins_override = [
        {"confidence_bin": 8, "sample_count": 15, "correct_count": 12, "prob_sum": 12.6},
        {"confidence_bin": 9, "sample_count": 15, "correct_count": 13, "prob_sum": 14.0},
    ]
    tight_t = store.get_calibrated_thresholds(min_samples=20, target_precision=0.95)
    assert tight_t["calibrated"] is True
    assert tight_t["selected_bin"] is None
    assert tight_t["tau_fill_standard"] == 0.94
    assert tight_t["tau_fill_grid"] == 0.95

    # 5. get_eval_summary includes calibrated_thresholds with ZERO extra ClickHouse round-trip (only 2 queries).
    fake.query_calls.clear()
    summary = store.get_eval_summary()
    assert len(fake.query_calls) == 2
    assert fake.query_calls[1][0] == _SQL_CALIBRATION_BINS
    assert summary["calibrated_thresholds"]["tau_fill_standard"] == 0.94
    assert summary["calibrated_thresholds"]["tau_fill_grid"] == 0.95

    # 6. Fallback InMemorySeedFallback parity check with >=20 synthetic outcomes.
    fb = InMemorySeedFallback()
    for idx in range(25):
        fb.log_decision_event(
            call_id=f"c-{idx}",
            visit_id=f"v-{idx}",
            model_name="gemini-decision-1",
            stage="adjudicate",
            question_id=f"q-{idx}",
            question_type="choice",
            predicted_label="yes",
            predicted_prob=0.85,
            is_correct=True,
        )
    fb_t = fb.get_calibrated_thresholds(min_samples=20, target_precision=0.95)
    assert fb_t["calibrated"] is True
    assert fb_t["tau_fill_standard"] == 0.80
    assert fb.get_eval_summary()["calibrated_thresholds"]["tau_fill_standard"] == 0.80


def test_record_eval_run_and_benchmark_dataset_hygiene() -> None:
    """2.4 & 2.5: record_eval_run writes through cleanly, and benchmark seeding is zero-PII & <150 KB."""
    store, fake, _ = _make_mock_cloud_store()
    store.warmup()
    fake.insert_calls.clear()

    rec = store.record_eval_run(
        suite_id="hardening-suite-v1",
        visit_id="golden-86150-1968",
        model_name="gemini-decision-1",
        prompt_version="d3-compiled-v2",
        field_accuracy=0.97,
        flag_recall=1.0,
        false_positives=0,
        hallucinated_fields=0,
        latency_ms=420,
        cost_usd=0.0012,
        details_json=json.dumps({"questions": 22}),
    )
    assert rec["recorded"] is True
    assert rec["engine_mode"] == "cloud"
    assert len(fake.insert_calls) == 1
    assert fake.insert_calls[0][0] == "eval_runs"

    cloud_summary = store.get_eval_summary(suite_id="hardening-suite-v1")
    assert len(cloud_summary["leaderboard"]) == 1
    assert cloud_summary["leaderboard"][0]["avg_field_accuracy"] == pytest.approx(0.97, abs=1e-4)

    # Failover preserves the eval run via write-through!
    fake.always_fail = OSError("network loss")
    fb_summary = store.get_eval_summary(suite_id="hardening-suite-v1")
    assert fb_summary["engine_mode"] == "fallback_json"
    assert len(fb_summary["leaderboard"]) == 1
    assert fb_summary["leaderboard"][0]["avg_field_accuracy"] == pytest.approx(0.97, abs=1e-4)

    # Benchmark generator & fallback JSON size/privacy audit
    plz_rows, zensus_rows, _ = seed_mod.build_builtin_geo_records()
    rules = seed_mod.build_statutory_rules()
    bench_events, bench_twins, bench_outcomes = seed_mod.build_benchmark_dataset(
        100, plz_rows, zensus_rows, rules
    )
    assert len(bench_events) == 100
    assert len(bench_twins) == 200
    assert len(bench_outcomes) == 100
    assert all(ev["provenance_type"] == "synthetic_benchmark" for ev in bench_events)
    assert all(ev["signed_confirmed_delta"] == 0 and ev["signed_verified_delta"] == 0 for ev in bench_events)
    assert all(round(t["lat_approx"], 3) == t["lat_approx"] for t in bench_twins)

    args = seed_mod.parse_args(["--emit-fallback-only", "--benchmark-events", "10000"])
    assert args.benchmark_events == 10000

    fallback_file = Path(ch_mod.DEFAULT_FALLBACK_PATH)
    assert fallback_file.is_file()
    assert fallback_file.stat().st_size < 150 * 1024
    raw_fallback = json.loads(fallback_file.read_text(encoding="utf-8"))
    assert len(raw_fallback.get("seed_street_twins", [])) >= 16


# ---------------------------------------------------------------------------
# Overnight Hardening: Zero f-string SQL, TLS, Zero-PII, GDPR Erasure, PLZ 68159
# ---------------------------------------------------------------------------


def test_zero_fstring_sql_in_seed_script_and_gdpr_ttls() -> None:
    """AST check: seed_d3_clickhouse.py has zero f-string SQL and enforces 90d GDPR TTL + Float64 bin."""
    import ast

    seed_path = Path(seed_mod.__file__).resolve()
    tree = ast.parse(seed_path.read_text(encoding="utf-8"))
    sql_verbs = ("TRUNCATE ", "SELECT ", "DELETE ", "INSERT ", "CREATE ", "ALTER ", "DROP ")
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            literal_text = "".join(
                part.value for part in node.values if isinstance(part, ast.Constant) and isinstance(part.value, str)
            ).upper()
            assert not any(verb in literal_text for verb in sql_verbs), (
                f"Found forbidden f-string SQL fragment: {literal_text!r}"
            )
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in {"command", "query"}
            and node.args
        ):
            assert not isinstance(node.args[0], ast.JoinedStr)

    ddl_joined = "\n".join(seed_mod.DDL_STATEMENTS)
    assert "TTL toDateTime(event_ts) + INTERVAL 90 DAY" in ddl_joined
    assert "TTL toDateTime(outcome_ts) + INTERVAL 90 DAY" in ddl_joined
    assert "TTL toDateTime(run_ts) + INTERVAL 90 DAY" in ddl_joined
    assert "toUInt8(least(9, greatest(0, floor(toFloat64(predicted_prob) * 10))))" in ddl_joined


def test_tls_enforced_and_insecure_cloud_rejected(caplog: pytest.LogCaptureFixture) -> None:
    """Reject secure=False on non-loopback cloud hosts; enforce verify=True and fast-fail timeouts."""
    captured: list[dict[str, Any]] = []

    class _DummyClient:
        def command(self, sql: str) -> int:
            return 1

    def _fake_get_client(**kwargs: Any) -> _DummyClient:
        captured.append(kwargs)
        return _DummyClient()

    # 1. secure=False on cloud host -> refused, never calls get_client, degrades cleanly.
    with (
        patch.dict(
            "os.environ",
            {
                "CLICKHOUSE_HOST": "prod.clickhouse.cloud",
                "CLICKHOUSE_HTTP_PORT": "8443",
                "CLICKHOUSE_USER": "default",
                "CLICKHOUSE_PASSWORD": "test-only-not-real",
                "CLICKHOUSE_SECURE": "false",
            },
            clear=False,
        ),
        patch("clickhouse_connect.get_client", side_effect=_fake_get_client),
    ):
        store = ClickHouseStore(force_mode="cloud")
        assert store.engine_mode == "fallback_json"
        assert captured == []

        with pytest.raises(ValueError, match="Refusing insecure ClickHouse connection"):
            seed_mod._connect_clickhouse("cloud")

    # 2. secure=True on cloud host -> verify=True, connect_timeout=3, send_receive_timeout=12.
    with (
        patch.dict(
            "os.environ",
            {
                "CLICKHOUSE_HOST": "prod.clickhouse.cloud",
                "CLICKHOUSE_HTTP_PORT": "8443",
                "CLICKHOUSE_USER": "default",
                "CLICKHOUSE_PASSWORD": "test-only-not-real",
                "CLICKHOUSE_SECURE": "true",
            },
            clear=False,
        ),
        patch("clickhouse_connect.get_client", side_effect=_fake_get_client),
    ):
        store_tls = ClickHouseStore(force_mode="cloud")
        assert store_tls.engine_mode == "cloud"
        assert len(captured) == 1
        assert captured[0]["verify"] is True
        assert captured[0]["connect_timeout"] == 3
        assert captured[0]["send_receive_timeout"] == 12


def test_zero_pii_clickhouse_telemetry_gate() -> None:
    """Emails, phone numbers, and DOBs are scrubbed before writing to ClickHouse or fallback."""
    store, fake, _ = _make_mock_cloud_store()
    store.warmup()
    fake.insert_calls.clear()

    # 1. Free-text email/phone in decision labels -> scrubbed.
    store.log_decision_event(
        call_id="pii-call-1",
        visit_id="pii-visit-1",
        model_name="gemini-decision-1",
        stage="adjudicate",
        question_id="contact_note_check",
        question_type="choice",
        predicted_label="Reach max.mustermann@example.de or +49 171 9876543",
        predicted_prob=0.91,
        is_correct=True,
        ground_truth_label="owner@example.org / 0821-5551234",
    )
    # 2. PII-keyed question_id (customer_dob) -> label fully replaced with [REDACTED].
    store.log_decision_event(
        call_id="pii-call-2",
        visit_id="pii-visit-1",
        model_name="gemini-decision-1",
        stage="adjudicate",
        question_id="grid.customer_dob",
        question_type="choice",
        predicted_label="1974-03-21",
        predicted_prob=0.95,
        is_correct=True,
        ground_truth_label="1974-03-21",
    )
    # 3. Eval run details_json with PII keys & contact text -> scrubbed.
    store.record_eval_run(
        suite_id="pii-suite",
        visit_id="pii-visit-1",
        model_name="gemini-decision-1",
        details_json=json.dumps(
            {
                "customer_dob": "1974-03-21",
                "customer_name": "Erika Mustermann",
                "note": "Email erika@example.de or call +49 30 12345678",
            }
        ),
    )

    all_inserted_text = json.dumps(fake.insert_calls)
    for forbidden in (
        "max.mustermann@example.de",
        "owner@example.org",
        "erika@example.de",
        "9876543",
        "5551234",
        "12345678",
        "1974-03-21",
        "Erika Mustermann",
    ):
        assert forbidden not in all_inserted_text

    # Verify fallback write-through is also scrubbed.
    fb_dump = json.dumps(
        {
            "de": store._fallback._decision_events,
            "do": store._fallback._decision_outcomes,
            "er": store._fallback._eval_runs,
        }
    )
    for forbidden in ("max.mustermann@example.de", "1974-03-21", "Erika Mustermann", "9876543"):
        assert forbidden not in fb_dump


def test_gdpr_delete_visit_data_erases_per_visit_rows_and_preserves_posteriors() -> None:
    """delete_visit_data() runs parameterized DELETEs, prunes fallback, and keeps regional posteriors."""
    store, fake, _ = _make_mock_cloud_store()
    store.warmup()

    target_vid = "gdpr-erase-visit-42"
    store.record_flag_confirmation(target_vid, "86150", "1958_1968", "VDE4100-APZ-RFZ", True)
    store.log_decision_event(
        call_id="gdpr-call-1",
        visit_id=target_vid,
        model_name="gemini-decision-1",
        stage="gate",
        question_id="vde4100_apz_rfz_space",
        question_type="choice",
        predicted_label="replacement_required",
        predicted_prob=0.92,
        is_correct=True,
    )
    store.record_eval_run(
        suite_id="gdpr-suite",
        visit_id=target_vid,
        model_name="gemini-decision-1",
    )
    fake._verified_house_twins.append(
        {
            "visit_id": target_vid,
            "plz": "86150",
            "era_bucket": "1958_1968",
            "lat_approx": 48.371,
            "lon_approx": 10.898,
            "roof_tile_type": "concrete_tile",
            "meter_swap_confirmed": 1,
            "asbestos_confirmed": 0,
            "tnc_confirmed": 0,
        }
    )
    store._fallback._street_twins.append(dict(fake._verified_house_twins[-1]))
    fake.command_params.clear()

    res = store.delete_visit_data(target_vid)
    assert res["deleted"] is True
    assert res["engine_mode"] == "cloud"
    assert res["regional_risk_posterior_preserved"] is True
    assert set(res["tables_erased"]) == {
        "visit_events",
        "decision_events",
        "decision_outcomes",
        "verified_house_twins",
        "eval_runs",
    }
    assert len(fake.command_params) == 5
    for sql, params in fake.command_params:
        assert "{visit_id:String}" in sql
        assert params == {"visit_id": target_vid}

    # Per-visit rows gone in both fake Cloud and in-memory fallback.
    assert not any(r.get("visit_id") == target_vid for r in fake._visit_events)
    assert not any(r.get("visit_id") == target_vid for r in fake._decision_events)
    assert not any(r.get("visit_id") == target_vid for r in fake._decision_outcomes)
    assert not any(r.get("visit_id") == target_vid for r in fake._verified_house_twins)
    assert not any(r.get("visit_id") == target_vid for r in fake._eval_runs)
    assert not any(r.get("visit_id") == target_vid for r in store._fallback._visit_events)
    assert not any(r.get("visit_id") == target_vid for r in store._fallback._decision_events)
    assert not any(r.get("visit_id") == target_vid for r in store._fallback._decision_outcomes)
    assert not any(r.get("visit_id") == target_vid for r in store._fallback._street_twins)
    assert not any(r.get("visit_id") == target_vid for r in store._fallback._eval_runs)
    assert (target_vid, "VDE4100-APZ-RFZ") not in store._fallback._flag_dispositions

    # Anonymous aggregated regional_risk_posterior MUST be preserved!
    ctx = store.query_d3_context("86150", era_bucket="1958_1968")
    assert ctx["rule_posteriors"]["VDE4100-APZ-RFZ"]["live_verified_count"] == 1
    assert ctx["rule_posteriors"]["VDE4100-APZ-RFZ"]["live_confirmed_count"] == 1


def test_double_checked_locking_prevents_queued_thread_stall_after_circuit_trip() -> None:
    """A thread queued behind _query_lock immediately serves fallback once the circuit trips."""
    store, fake, _ = _make_mock_cloud_store(cooldown_s=15.0)
    store.warmup()
    fake.query_calls.clear()

    # Hold _query_lock while tripping the circuit so a second thread queues after _begin_live_attempt.
    entered = threading.Event()
    release = threading.Event()
    orig_query = fake.query

    def _blocking_fail(sql: str, parameters: dict[str, Any] | None = None) -> Any:
        entered.set()
        release.wait(timeout=3.0)
        raise ConnectionError("Simulated WAN stall")

    fake.query = _blocking_fail  # type: ignore[method-assign]
    results: dict[str, Any] = {}

    def _t1() -> None:
        results["t1"] = store.query_d3_context("86150", era_bucket="1958_1968")

    def _t2() -> None:
        results["t2"] = store.query_d3_context("86150", era_bucket="1958_1968")

    t1 = threading.Thread(target=_t1)
    t1.start()
    assert entered.wait(timeout=3.0)

    # Start t2 while circuit is still closed so t2 passes _begin_live_attempt and blocks on _query_lock.
    t2 = threading.Thread(target=_t2)
    t2.start()
    time.sleep(0.05)

    # Release t1 -> t1 fails and trips circuit; t2 acquires _query_lock and must NOT call fake.query!
    call_count_after_t1 = 0

    def _unexpected_second_call(sql: str, parameters: dict[str, Any] | None = None) -> Any:
        nonlocal call_count_after_t1
        call_count_after_t1 += 1
        return orig_query(sql, parameters)

    fake.query = _unexpected_second_call  # type: ignore[method-assign]
    release.set()
    t1.join(timeout=3.0)
    t2.join(timeout=3.0)

    assert results["t1"]["engine_mode"] == "fallback_json"
    assert results["t2"]["engine_mode"] == "fallback_json"
    assert call_count_after_t1 == 0
    assert store.circuit_status()["trip_count"] == 1


def test_domain_seed_fixes_68159_vnbs_and_unknown_plz_99999() -> None:
    """Verify PLZ 68159 Mannheim, corrected German city VNBs, statutory rule text, and honest 99999 fallback."""
    fb = InMemorySeedFallback()

    # 68159 Mannheim -> MVV Netze + 4 street twins
    ctx_ma = fb.query_d3_context("68159", era_bucket="1958_1968")
    assert ctx_ma["plz_info"]["city"] == "Mannheim"
    assert ctx_ma["vnb_tab_profile"]["vnb_name"] == "MVV Netze"
    assert ctx_ma["street_twin"]["neighbor_count"] == 4

    # Major German city VNB mappings
    for plz, expected_vnb in [
        ("30159", "enercity Netz"),
        ("44135", "DONETZ"),
        ("01067", "SachsenNetze"),
        ("04109", "Netz Leipzig"),
    ]:
        ctx_city = fb.query_d3_context(plz)
        assert ctx_city["vnb_tab_profile"]["vnb_name"] == expected_vnb

    # Unknown PLZ 99999 -> honest Regional Default VNB with zero fabricated sample counts
    ctx_unknown = fb.query_d3_context("99999")
    assert ctx_unknown["vnb_tab_profile"]["vnb_name"] == "Regional Default VNB"
    assert ctx_unknown["vnb_tab_profile"]["known"] is False
    assert ctx_unknown["mastr_context"]["pv_count"] == 0
    assert ctx_unknown["mastr_context"]["sample_n"] == 0
    assert ctx_unknown["mastr_context"]["known"] is False

    # Statutory rule fixes
    rules_by_code = {r["rule_code"]: r for r in seed_mod.build_statutory_rules()}
    assert ">2 kWp" in rules_by_code["EEG9-SOLARSPITZEN"]["decision_q_instructions"]
    assert ">=7 kWp" not in rules_by_code["EEG9-SOLARSPITZEN"]["decision_q_instructions"]
    assert "Berliner Welle" not in rules_by_code["TRGS519-SLATE"]["decision_q_instructions"]
    open_door_rule = rules_by_code["VDE4100-OPENDOOR"]
    assert "closed" in open_door_rule["decision_q_instructions"].lower()
    open_door_crit = json.loads(open_door_rule["decision_q_criteria_json"])
    assert "closed" in open_door_crit["true_description"].lower()

    # ch_bootstrap.py must never copy Control Plane admin keys into runtime .env
    bootstrap_src = (Path(seed_mod.__file__).resolve().parent / "ch_bootstrap.py").read_text(
        encoding="utf-8"
    )
    assert 'env_updates["CLICKHOUSE_API_KEY_ID"]' not in bootstrap_src
    assert 'env_updates["CLICKHOUSE_API_KEY_SECRET"]' not in bootstrap_src
