"""Hardening tests for A2 (Single-CTE, Concurrency/Async, 15s Circuit Breaker) and B5 (Idempotent Write-Through Flywheel)."""

from __future__ import annotations

import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any
from unittest.mock import patch

import pytest

from app.adapters import clickhouse_store as ch_mod
from app.adapters.clickhouse_store import (
    _SQL_D3_CONTEXT_SINGLE_CTE,
    _SQL_FLAG_CONFIRM_PRECHECK,
    _SQL_HP_ARCHETYPES,
    _SQL_SELECT_ONE,
    _SQL_STATUTORY_RULES,
    ClickHouseStore,
    InMemorySeedFallback,
)
from app.adapters.protocols import ClickHouseStoreProtocol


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
        self.query_calls: list[tuple[str, dict[str, Any]]] = []
        self.insert_calls: list[tuple[str, list[str], list[list[Any]]]] = []

        # Simulated visit_events rows for dedup/argMax parity.
        self._visit_events: list[dict[str, Any]] = []
        self._decision_events: list[dict[str, Any]] = []
        self._decision_outcomes: list[dict[str, Any]] = []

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

    def command(self, sql: str) -> int:
        self._enter_io()
        try:
            if self.probe_entered is not None and sql == _SQL_SELECT_ONE:
                self.probe_entered.set()
            if self.probe_release is not None and sql == _SQL_SELECT_ONE:
                self.probe_release.wait(timeout=5.0)
            if self._io_delay_s > 0.0:
                time.sleep(self._io_delay_s)
            self.command_calls.append(sql)
            self._maybe_fail(is_command=True)
            return 1
        finally:
            self._exit_io()

    def _dedup_votes_for(
        self, plz: str, era_bucket: str, rule_code: str | None = None
    ) -> dict[str, tuple[int, int]]:
        """Mirror argMax(confirmed, (event_ts, event_id)) over simulated visit_events."""
        latest_by_key: dict[tuple[str, str], tuple[str, int]] = {}
        for ev in self._visit_events:
            if ev["plz"] != plz or ev["era_bucket"] != era_bucket:
                continue
            if rule_code is not None and ev["rule_code"] != rule_code:
                continue
            if ev["event_type"] not in {"flag_confirmation", "flag_confirmation_override"}:
                continue
            if ev["provenance_type"] != "live_verified_visit":
                continue
            k = (ev["rule_code"], ev["visit_id"] or ev["event_id"])
            prev = latest_by_key.get(k)
            if prev is None or ev["event_id"] >= prev[0]:
                latest_by_key[k] = (ev["event_id"], int(ev["confirmed"]))

        agg: dict[str, list[int]] = {}
        for (rc, _vid), (_eid, conf) in latest_by_key.items():
            entry = agg.setdefault(rc, [0, 0])
            entry[0] += conf
            entry[1] += 1
        return {rc: (vals[0], vals[1]) for rc, vals in agg.items()}

    def _latest_visit_vote(
        self, plz: str, era_bucket: str, rule_code: str, visit_id: str
    ) -> tuple[int, int]:
        latest: tuple[str, int] | None = None
        for ev in self._visit_events:
            if (
                ev["plz"] == plz
                and ev["era_bucket"] == era_bucket
                and ev["rule_code"] == rule_code
                and ev["visit_id"] == visit_id
                and ev["event_type"] in {"flag_confirmation", "flag_confirmation_override"}
                and ev["provenance_type"] == "live_verified_visit"
                and (latest is None or ev["event_id"] >= latest[0])
            ):
                latest = (ev["event_id"], int(ev["confirmed"]))
        if latest is None:
            return 0, 0
        return 1, latest[1]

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
                return _FakeResult(self._seed.get_eval_summary(params.get("suite_id"))["leaderboard"])
            if "FROM decision_calibration_bins" in sql:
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
        post_map = self._dedup_votes_for(plz, resolved_era)
        post_entries = [(rc, conf, ver) for rc, (conf, ver) in post_map.items()]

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
        }

    def _build_precheck_row(self, params: dict[str, Any]) -> dict[str, Any]:
        plz = params["plz"]
        era_bucket = params["era_bucket"]
        rule_code = params["rule_code"]
        visit_id = params["visit_id"]

        zensus = self._seed._lookup_zensus(plz, None)
        era = self._seed._era_by_bucket.get(era_bucket)
        post_map = self._dedup_votes_for(plz, era_bucket, rule_code)
        live_conf, live_ver = post_map.get(rule_code, (0, 0))
        has_vote, existing_conf = self._latest_visit_vote(plz, era_bucket, rule_code, visit_id)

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
                elif table == "decision_events":
                    self._decision_events.append(record)
                elif table == "decision_outcomes":
                    self._decision_outcomes.append(record)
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
    assert ctx["vnb_tab_profile"]["vnb_name"] == "ENERGIE Region"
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
