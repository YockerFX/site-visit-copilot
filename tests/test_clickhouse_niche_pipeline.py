"""Targeted unit and integration tests for ClickHouse Niche 1, Niche 3, 2.3, and 2.5 pipeline features."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from app.adapters.clickhouse_store import ClickHouseStore, InMemorySeedFallback
from app.contracts.common import (
    D3InsightTier,
    EraBucket,
    FieldStatus,
    ProjectScope,
    ReviewReason,
)
from app.contracts.d2_ingest import (
    D2EventEnvelope,
    SyncBatchRequest,
    VisionObservationPayload,
)
from app.contracts.reonic_schema import Checklist
from app.contracts.ui_views import (
    CompiledDecisionBatch,
    D1Intake,
    FlagPatchRequest,
    ItemPatchRequest,
)
from app.pipeline.adjudicator import (
    TAU_FILL_GRID_COMPLIANCE,
    TAU_FILL_STANDARD,
    Decision1Adjudicator,
    threshold_for_canonical_key,
)
from app.pipeline.checklist_compiler import ChecklistCompiler
from app.pipeline.d3_engine import D3Engine
from app.pipeline.eval import _write_eval_run_to_clickhouse
from app.pipeline.facts import CanonicalFactStore, FactCandidate
from app.pipeline.orchestrator import VisitPipeline
from app.pipeline.rules_dag import DeterministicRulesEngine
from eval.ab_fact_source import _record_ab_eval_run


def _mini_checklist() -> Checklist:
    return Checklist.model_validate(
        {
            "name": "Niche Pipeline Test Checklist",
            "type": "h360Offer",
            "blocks": [
                {
                    "name": "Block 1 - Technical",
                    "textColor": "#111111",
                    "backgroundColor": "#ffffff",
                    "segments": [
                        {
                            "name": "Seg 1 - Main",
                            "textColor": "#111111",
                            "backgroundColor": "#f3f4f6",
                            "items": [
                                {
                                    "id": "item-roof-covering",
                                    "type": "Freetext",
                                    "title": "Roof covering type",
                                    "description": "",
                                    "required": True,
                                    "rows": 2,
                                    "isSingleLine": True,
                                },
                                {
                                    "id": "item-meter-num",
                                    "type": "Freetext",
                                    "title": "Meter number",
                                    "description": "",
                                    "required": True,
                                    "rows": 1,
                                    "isSingleLine": True,
                                },
                                {
                                    "id": "item-dob",
                                    "type": "Freetext",
                                    "title": "Customer date of birth",
                                    "description": "",
                                    "required": False,
                                    "rows": 1,
                                    "isSingleLine": True,
                                },
                                {
                                    "id": "item-cabinet-replace",
                                    "type": "Radio",
                                    "title": "Meter cabinet replacement required?",
                                    "description": "",
                                    "required": True,
                                    "isDropdown": False,
                                    "parts": [
                                        {"id": "part-yes", "text": "Yes"},
                                        {"id": "part-no", "text": "No"},
                                    ],
                                },
                                {
                                    "id": "item-customer-sig",
                                    "type": "Signature",
                                    "title": "Customer signature",
                                    "description": "",
                                    "required": True,
                                    "locksSegment": False,
                                    "signingPersonType": "Customer",
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    )


def _bind_canonical_keys(compiled: Any) -> Any:
    mapping = {
        "item-roof-covering": "pv.roof_covering",
        "item-meter-num": "grid.meter_number",
        "item-dob": "grid.customer_dob",
        "item-cabinet-replace": "electrical.meter_cabinet_replacement",
        "item-customer-sig": "grid.customer_signature",
    }
    compiled.canonical_to_items.clear()
    for iid, key in mapping.items():
        if iid in compiled.items_by_id:
            compiled.items_by_id[iid] = replace(compiled.items_by_id[iid], canonical_key=key)
        compiled.canonical_to_items.setdefault(key, []).append(iid)
    return compiled


# ---------------------------------------------------------------------------
# Niche 1: Street Twin (geoDistance) in ui_views.py + d3_engine.py
# ---------------------------------------------------------------------------


def test_niche1_street_twin_card_surfaced_and_lat_lon_passed_safely() -> None:
    """D3Engine passes lat/lon when supported, attaches street_twin, and surfaces RISK_PRIOR card."""
    base_store = ClickHouseStore(force_mode="fallback_json")
    captured_calls: list[dict[str, Any]] = []

    class _StreetTwinStore:
        engine_mode = "fallback_json"

        def query_d3_context(
            self,
            plz: str,
            gitter_id_1km: str | None = None,
            era_bucket: str | None = None,
            *,
            lat: float | None = None,
            lon: float | None = None,
        ) -> dict[str, Any]:
            captured_calls.append(
                {
                    "plz": plz,
                    "gitter_id_1km": gitter_id_1km,
                    "era_bucket": era_bucket,
                    "lat": lat,
                    "lon": lon,
                }
            )
            ctx = base_store.query_d3_context(plz, gitter_id_1km, era_bucket)
            ctx["street_twin"] = {
                "radius_m": 500,
                "era_bucket": era_bucket or "1958_1968",
                "neighbor_count": 7,
                "confirmed_rates": {
                    "meter_swap": 0.7143,
                    "asbestos_roof": 0.2857,
                },
                "common_roof_tile": "Frankfurter Pfanne",
                "query_elapsed_ms": 0.42,
                "provenance": "anonymized_street_twin_geodistance",
            }
            return ctx

        def record_flag_confirmation(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return base_store.record_flag_confirmation(*args, **kwargs)

    engine = D3Engine(store=_StreetTwinStore())
    d1 = D1Intake(
        postal_code="86150",
        construction_year=1968,
        project_scope=[ProjectScope.PV],
        lat=48.3705,
        lon=10.8978,
    )
    batch = engine.analyze_pre_visit("visit-st-1", d1)

    assert len(captured_calls) == 1
    assert captured_calls[0]["lat"] == pytest.approx(48.3705)
    assert captured_calls[0]["lon"] == pytest.approx(10.8978)
    assert isinstance(batch.street_twin, dict)
    assert batch.street_twin["neighbor_count"] == 7
    assert len(batch.insights) <= 4

    twin_card = next(
        (c for c in batch.insights if c.d3_fact_id == "d3:STREET-TWIN-500M"),
        None,
    )
    assert twin_card is not None
    assert twin_card.tier == D3InsightTier.RISK_PRIOR
    assert twin_card.prior_source == "anonymized_street_twin_geodistance"
    assert twin_card.sample_n == 7
    assert "Frankfurter Pfanne" in twin_card.action_prompt
    assert "71%" in twin_card.action_prompt


def test_niche1_street_twin_respects_silent_by_default_and_legacy_store_signature() -> None:
    """Silent-by-default suppresses street twin card; legacy stores without lat/lon kwargs still work."""
    base_store = ClickHouseStore(force_mode="fallback_json")

    class _LegacyStoreNoLatLon:
        engine_mode = "fallback_json"

        def query_d3_context(
            self,
            plz: str,
            gitter_id_1km: str | None = None,
            era_bucket: str | None = None,
        ) -> dict[str, Any]:
            ctx = base_store.query_d3_context(plz, gitter_id_1km, era_bucket)
            ctx["street_twin"] = {
                "radius_m": 500,
                "era_bucket": "2010_plus",
                "neighbor_count": 5,
                "confirmed_rates": {"meter_swap": 0.1},
                "common_roof_tile": "Braas Taunus",
                "query_elapsed_ms": 0.2,
                "provenance": "anonymized_street_twin_geodistance",
            }
            return ctx

        def record_flag_confirmation(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return base_store.record_flag_confirmation(*args, **kwargs)

    engine = D3Engine(store=_LegacyStoreNoLatLon())
    d1_modern = D1Intake(
        postal_code="86316",
        construction_year=2020,
        project_scope=[ProjectScope.PV],
        lat=48.3568,
        lon=10.9806,
    )
    batch = engine.analyze_pre_visit("visit-st-silent", d1_modern)
    assert batch.silent_by_default is True
    assert batch.insights == []
    assert batch.street_twin is not None
    assert batch.street_twin["neighbor_count"] == 5

    # Also ensure CompiledDecisionBatch defaults street_twin=None for backward compatibility
    compat = CompiledDecisionBatch(
        visit_id="v1",
        plz="86150",
        era_bucket=EraBucket.ERA_1958_1968,
        server_elapsed_ms=1.0,
    )
    assert compat.street_twin is None


# ---------------------------------------------------------------------------
# Niche 3: Dynamic Conformal tau_fill in adjudicator.py
# ---------------------------------------------------------------------------


def test_niche3_dynamic_thresholds_clamped_and_hard_invariants_preserved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Dynamic tau_fill clamps >=0.80 / >=0.88, drives fills, and never relaxes Signature/safety locks."""
    monkeypatch.setenv("MOCK_GEMINI", "1")

    class _ThresholdStore:
        engine_mode = "fallback_json"

        def __init__(self, std: float, grid: float) -> None:
            self.std = std
            self.grid = grid
            self.events: list[dict[str, Any]] = []

        def get_calibrated_thresholds(
            self, min_samples: int = 20, target_precision: float = 0.95
        ) -> dict[str, Any]:
            return {
                "tau_fill_standard": self.std,
                "tau_fill_grid": self.grid,
                "source": "conformal_outcomes",
                "total_samples": 40,
                "target_precision": target_precision,
            }

        def log_decision_event(self, **kwargs: Any) -> dict[str, Any]:
            self.events.append(kwargs)
            return {"logged": True}

    # Verify threshold_for_canonical_key remains pure/unchanged
    assert threshold_for_canonical_key("pv.roof_covering") == TAU_FILL_STANDARD
    assert threshold_for_canonical_key("grid.meter_number") == TAU_FILL_GRID_COMPLIANCE

    # Lower-bound clamp check: 0.50 -> 0.80 (standard), 0.70 -> 0.88 (grid)
    low_store = _ThresholdStore(std=0.50, grid=0.70)
    adj_low = Decision1Adjudicator(low_store)  # type: ignore[arg-type]
    assert adj_low._resolve_thresholds() == (0.80, 0.88)

    # Raised conformal thresholds check: 0.87 standard, 0.94 grid
    high_store = _ThresholdStore(std=0.87, grid=0.94)
    adj_high = Decision1Adjudicator(high_store)  # type: ignore[arg-type]
    assert adj_high._resolve_thresholds() == (0.87, 0.94)

    # Fallback when get_calibrated_thresholds is absent
    class _BareStore:
        engine_mode = "fallback_json"

        def log_decision_event(self, **kwargs: Any) -> dict[str, Any]:
            return {"logged": True}

    assert Decision1Adjudicator(_BareStore())._resolve_thresholds() == (  # type: ignore[arg-type]
        TAU_FILL_STANDARD,
        TAU_FILL_GRID_COMPLIANCE,
    )

    # Run full adjudication with (0.80, 0.88) vs (0.93, 0.96) on a candidate with fused conf ~0.83
    compiler = ChecklistCompiler()
    compiled = _bind_canonical_keys(compiler.compile(_mini_checklist()))
    fact_store = CanonicalFactStore(canonical_to_items=compiled.canonical_to_items)
    # transcript source_weight for pv.roof_covering = 0.90; conf = 0.92 => C_fused = 0.828
    fact_store.add_candidate(
        FactCandidate(
            fact_id="f-roof-1",
            canonical_key="pv.roof_covering",
            value="Clay tiles",
            source_type="transcript",
            source_id="t1",
            confidence=0.92,
            speaker_role="consultant",
        )
    )
    # Asbestos hazard to test safety_locked_item_ids on item-roof-covering? Keep item-cabinet-replace safety locked!
    fact_store.add_candidate(
        FactCandidate(
            fact_id="f-wood-1",
            canonical_key="electrical.meter_cabinet_replacement",
            value="Yes",
            source_type="photo",
            source_id="p1",
            confidence=0.98,
        )
    )

    rules_res = DeterministicRulesEngine().evaluate(
        visit_id="visit-tau",
        compiled=compiled,
        fact_store=fact_store,
        intake=D1Intake(
            postal_code="86150",
            construction_year=1968,
            project_scope=[ProjectScope.PV],
        ),
    )
    rules_res.safety_locked_item_ids.add("item-cabinet-replace")

    res_relaxed = adj_low.adjudicate(
        visit_id="visit-tau",
        compiled=compiled,
        fact_store=fact_store,
        rules_result=rules_res,
    )
    assert res_relaxed.item_decisions["item-roof-covering"].status == FieldStatus.FILLED
    # Hard invariants: Signature ALWAYS NEEDS_HUMAN; safety_locked ALWAYS NEEDS_HUMAN
    sig_dec = res_relaxed.item_decisions["item-customer-sig"]
    assert sig_dec.status == FieldStatus.NEEDS_HUMAN
    assert ReviewReason.SIGNATURE_REQUIRED in sig_dec.review_reasons
    assert res_relaxed.item_decisions["item-cabinet-replace"].status == FieldStatus.NEEDS_HUMAN

    fuse_trace = next(
        t for t in res_relaxed.decision_traces if t.stage == "evidence_fusion_and_invariants"
    )
    assert "tau_std=0.800" in (fuse_trace.detail or "")
    assert "tau_grid=0.880" in (fuse_trace.detail or "")

    # Now with stricter calibrated tau_std=0.90, C_fused=0.828 drops to NEEDS_HUMAN
    strict_store = _ThresholdStore(std=0.90, grid=0.95)
    adj_strict = Decision1Adjudicator(strict_store)  # type: ignore[arg-type]
    res_strict = adj_strict.adjudicate(
        visit_id="visit-tau",
        compiled=compiled,
        fact_store=fact_store,
        rules_result=rules_res,
    )
    assert res_strict.item_decisions["item-roof-covering"].status == FieldStatus.NEEDS_HUMAN
    assert ReviewReason.LOW_CONFIDENCE in res_strict.item_decisions["item-roof-covering"].review_reasons


# ---------------------------------------------------------------------------
# 2.3: Closed-Loop decision_outcomes on Live Human Edits & Flag Dispositions
# ---------------------------------------------------------------------------


def test_closed_loop_human_feedback_outcomes_and_pii_redaction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """patch_item and patch_flag emit human_feedback_outcome events with zero PII and safe error handling."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    logged_events: list[dict[str, Any]] = []
    base_store = ClickHouseStore(force_mode="fallback_json")

    class _SpyStore:
        engine_mode = "fallback_json"

        def query_d3_context(
            self,
            plz: str,
            gitter_id_1km: str | None = None,
            era_bucket: str | None = None,
        ) -> dict[str, Any]:
            return base_store.query_d3_context(plz, gitter_id_1km, era_bucket)

        def record_flag_confirmation(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
            return base_store.record_flag_confirmation(*args, **kwargs)

        def log_decision_event(self, **kwargs: Any) -> dict[str, Any]:
            logged_events.append(kwargs)
            return base_store.log_decision_event(**kwargs)

        def get_eval_summary(self, suite_id: str | None = None) -> dict[str, Any]:
            return base_store.get_eval_summary(suite_id=suite_id)

    pipeline = VisitPipeline(ch_store=_SpyStore(), storage_dir=tmp_path / "visits")  # type: ignore[arg-type]
    compiled_override = _mini_checklist()
    pipeline.create_visit(
        D1Intake(
            postal_code="86150",
            construction_year=1968,
            project_scope=[ProjectScope.PV],
        ),
        visit_id="visit-fb-1",
        checklist_override=compiled_override,
    )
    state = pipeline._get_state("visit-fb-1")
    _bind_canonical_keys(state.compiled)
    state.fact_store.bind_canonical_to_items(state.compiled.canonical_to_items)

    # Ingest AI/transcript facts for roof_covering (wrong), meter_number (right), and customer_dob (PII)
    env = D2EventEnvelope(
        event_id="evt-fb-1",
        visit_id="visit-fb-1",
        idempotency_key="visit-fb-1:obs:1",
        client_seq=1,
        event_kind="vision_observation",
        payload=VisionObservationPayload(
            photo_id="photo-1",
            model_used="gemini-4-neon",
            detected_slot_part_ids=[],
            extracted_facts={
                "pv.roof_covering": "Slate",
                "grid.meter_number": "1ESY1161204937",
                "grid.customer_dob": "1970-01-01",
            },
            quality_scores={},
            hazards_detected=["meter_cabinet_wooden_bakelite"],
            confidence=0.88,
        ),
    )
    pipeline.sync_events(
        "visit-fb-1",
        SyncBatchRequest(client_id="test", events=[env], defer_recompute=False),
    )
    logged_events.clear()

    # 1. Consultant corrects wrong roof_covering -> is_correct=False
    y_now = pipeline.get_checklist_y("visit-fb-1")
    roof_item = next(
        it for b in y_now.blocks for s in b.segments for it in s.items if it.item_id == "item-roof-covering"
    )
    pipeline.patch_item(
        "visit-fb-1",
        "item-roof-covering",
        ItemPatchRequest(
            expected_item_revision=roof_item.item_revision,
            actor="consultant",
            action="set_value",
            text_value="Concrete tiles",
        ),
    )
    fb_roof = [e for e in logged_events if e["stage"] == "human_feedback_outcome"]
    assert len(fb_roof) == 1
    assert fb_roof[0]["question_id"] == "pv.roof_covering"
    assert fb_roof[0]["predicted_label"] == "Slate"
    assert fb_roof[0]["ground_truth_label"] == "Concrete tiles"
    assert fb_roof[0]["is_correct"] is False

    # 2. Consultant confirms matching meter_number -> is_correct=True
    logged_events.clear()
    y_now = pipeline.get_checklist_y("visit-fb-1")
    meter_item = next(
        it for b in y_now.blocks for s in b.segments for it in s.items if it.item_id == "item-meter-num"
    )
    pipeline.patch_item(
        "visit-fb-1",
        "item-meter-num",
        ItemPatchRequest(
            expected_item_revision=meter_item.item_revision,
            actor="planner",
            action="set_value",
            text_value="1ESY1161204937",
        ),
    )
    fb_meter = [e for e in logged_events if e["stage"] == "human_feedback_outcome"]
    assert len(fb_meter) == 1
    assert fb_meter[0]["is_correct"] is True
    assert fb_meter[0]["ground_truth_label"] == "1ESY1161204937"

    # 3. PII redaction on grid.customer_dob
    logged_events.clear()
    y_now = pipeline.get_checklist_y("visit-fb-1")
    dob_item = next(
        it for b in y_now.blocks for s in b.segments for it in s.items if it.item_id == "item-dob"
    )
    pipeline.patch_item(
        "visit-fb-1",
        "item-dob",
        ItemPatchRequest(
            expected_item_revision=dob_item.item_revision,
            actor="planner",
            action="set_value",
            text_value="1971-05-12",
        ),
    )
    fb_dob = [e for e in logged_events if e["stage"] == "human_feedback_outcome"]
    assert len(fb_dob) == 1
    assert fb_dob[0]["predicted_label"] == "[REDACTED]"
    assert fb_dob[0]["ground_truth_label"] == "[REDACTED]"
    assert fb_dob[0]["is_correct"] is False

    # 4. Flag disposition (dismissed) + inline override logs both rule and override outcomes
    logged_events.clear()
    y_now = pipeline.get_checklist_y("visit-fb-1")
    vde_flag = next(f for f in y_now.flags if f.rule_code and f.rule_code.startswith("VDE4100"))
    pipeline.patch_flag(
        "visit-fb-1",
        vde_flag.flag_id,
        FlagPatchRequest(
            status="dismissed",
            actor="planner",
            resolution_note="Verified modern cabinet",
            override_item_id="item-cabinet-replace",
            override_part_id="part-no",
            override_value="No",
        ),
    )
    fb_flag = [e for e in logged_events if e["stage"] == "human_feedback_outcome"]
    assert len(fb_flag) == 2
    rule_fb = next(e for e in fb_flag if e["question_id"].startswith("flag:"))
    assert rule_fb["is_correct"] is False
    assert rule_fb["ground_truth_label"] == "dismissed"
    ov_fb = next(e for e in fb_flag if e["question_id"] == "electrical.meter_cabinet_replacement")
    assert ov_fb["ground_truth_label"] == "No"

    # 5. Feedback logging failure MUST NEVER break PATCH
    def _boom(**kwargs: Any) -> dict[str, Any]:
        if kwargs.get("stage") == "human_feedback_outcome":
            raise RuntimeError("ClickHouse unavailable")
        return base_store.log_decision_event(**kwargs)

    pipeline.ch_store.log_decision_event = _boom  # type: ignore[method-assign]
    y_now = pipeline.get_checklist_y("visit-fb-1")
    roof_item = next(
        it for b in y_now.blocks for s in b.segments for it in s.items if it.item_id == "item-roof-covering"
    )
    patched = pipeline.patch_item(
        "visit-fb-1",
        "item-roof-covering",
        ItemPatchRequest(
            expected_item_revision=roof_item.item_revision,
            actor="consultant",
            action="set_value",
            text_value="Metal standing seam",
        ),
    )
    assert patched.text_value == "Metal standing seam"


# ---------------------------------------------------------------------------
# 2.5: Clean Eval & A/B Integration
# ---------------------------------------------------------------------------


def test_eval_and_ab_fact_source_use_record_eval_run_cleanly() -> None:
    """_write_eval_run_to_clickhouse and ab_fact_source call record_eval_run() without _client."""
    recorded: list[dict[str, Any]] = []

    class _EvalStore:
        engine_mode = "fallback_json"

        def record_eval_run(self, **kwargs: Any) -> dict[str, Any]:
            recorded.append(kwargs)
            return {"recorded": True}

    case_result = {
        "case_id": "case-01",
        "visit_id": "visit-eval-01",
        "field_accuracy": 0.95,
        "flag_recall": 1.0,
        "false_positives": 0,
        "hallucinated_fields": 0,
        "latency_ms": 123.4,
        "silent_by_default_pass": True,
        "strict_export_valid": True,
        "vnb_match": True,
    }
    assert _write_eval_run_to_clickhouse(
        _EvalStore(),  # type: ignore[arg-type]
        suite_id="suite-niche",
        case_result=case_result,
        model_name="gemini-decision-1",
    )
    assert len(recorded) == 1
    assert recorded[0]["suite_id"] == "suite-niche"
    assert recorded[0]["visit_id"] == "visit-eval-01"
    assert recorded[0]["field_accuracy"] == pytest.approx(0.95)
    assert json.loads(recorded[0]["details_json"])["case_id"] == "case-01"

    # Fallback double without record_eval_run still works for InMemorySeedFallback
    fallback = InMemorySeedFallback()
    before_runs = len(fallback._eval_runs)
    assert _write_eval_run_to_clickhouse(
        fallback,  # type: ignore[arg-type]
        suite_id="suite-fallback",
        case_result=case_result,
        model_name="gemini-decision-1",
    )
    assert len(fallback._eval_runs) == before_runs + 1
    assert fallback._eval_runs[-1]["suite_id"] == "suite-fallback"

    # A/B fact_source helper records ai_layer vs native runs via record_eval_run
    recorded.clear()
    ab_res = {
        "elapsed_s": 0.5,
        "scored": 10,
        "correct": 9,
        "hallucinated": 0,
        "unscorable": 1,
        "flags_raised": ["TRGS519-CORRUGATED"],
        "flag_rows": [{"expected": "asbestos", "found": True}],
    }
    assert _record_ab_eval_run(
        _EvalStore(),  # type: ignore[arg-type]
        suite_id="ab-suite",
        visit="demo-lindenweg",
        visit_id="visit-ab-1",
        mode="ai_layer",
        result=ab_res,
    )
    assert len(recorded) == 1
    assert recorded[0]["prompt_version"] == "fact_source:ai_layer"
    assert recorded[0]["field_accuracy"] == pytest.approx(0.9)
    assert recorded[0]["flag_recall"] == pytest.approx(1.0)
