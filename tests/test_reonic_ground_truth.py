"""Ground-truth evaluation & Reonic transcript regression tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.adapters.clickhouse_store import ClickHouseStore
from app.contracts.common import FieldStatus, ItemOrigin, ProjectScope
from app.contracts.d2_ingest import (
    D2EventEnvelope,
    SyncBatchRequest,
    TranscriptChunkPayload,
)
from app.contracts.ui_views import (
    ChecklistYView,
    D1Intake,
    ItemView,
    ReonicStrictExport,
)
from app.pipeline.eval import main as eval_main
from app.pipeline.eval import run_eval_suite, run_reonic_drop_smoke
from app.pipeline.orchestrator import VisitPipeline

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = REPO_ROOT / "fixtures" / "visits"
GOLD_FILE = REPO_ROOT / "fixtures" / "gold_calibration.json"
REONIC_DROP_DIR = REPO_ROOT.parent / "data_reonic_big_hack"

HAS_REONIC_DROP = (
    REONIC_DROP_DIR.is_dir()
    and (REONIC_DROP_DIR / "transcript-1.json").is_file()
    and (REONIC_DROP_DIR / "transcript-2.json").is_file()
    and (REONIC_DROP_DIR / "transcript-3.json").is_file()
)


def _items_by_id(view: ChecklistYView) -> dict[str, ItemView]:
    return {
        item.item_id: item
        for block in view.blocks
        for segment in block.segments
        for item in segment.items
    }


def _selected_label(item: ItemView) -> str | None:
    if not item.selected_part_id:
        return None
    for part in item.parts:
        if part.part_id == item.selected_part_id:
            return part.label
    return None


def _assert_zero_leakage_export(export: ReonicStrictExport, view: ChecklistYView) -> None:
    validated = ReonicStrictExport.model_validate(export.model_dump(mode="python"))
    template_ids = {
        item.item_id
        for item in _items_by_id(view).values()
        if item.origin == ItemOrigin.REONIC_TEMPLATE
    }
    assert len(validated.answers) > 0
    for key in validated.answers:
        assert key in template_ids, f"Non-template key leaked into ReonicStrictExport: {key}"
        assert not key.lower().startswith(("d3:", "d3_", "d3-"))
    serialized = validated.model_dump_json()
    assert "d3:" not in serialized
    assert "d3_check_" not in serialized


def test_eval_suite_synthetic_fixtures_and_gold_calibration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Eval suite passes synthetic cases, zero hallucinations, and 10-bin ECE across 32 facts."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")

    store = ClickHouseStore(force_mode="fallback_json")
    result = run_eval_suite(
        fixtures_dir=FIXTURES_DIR,
        gold_file=GOLD_FILE,
        write_clickhouse=True,
        ch_store=store,
        suite_id="test-reonic-ground-truth",
    )

    assert result["engine_mode"] == "fallback_json"
    assert result["mock_gemini"] is True
    assert result["case_count"] == 3
    assert result["total_hallucinated_fields"] == 0
    assert result["all_strict_exports_valid"] is True
    assert result["all_silent_by_default_pass"] is True
    assert result["clickhouse_eval_runs_written"] == 3

    case_01 = result["cases_by_id"]["01_old_house_hazards"]
    assert case_01["hallucinated_fields"] == 0
    assert case_01["strict_export_valid"] is True
    assert case_01["silent_by_default_pass"] is True
    assert case_01["silent_by_default_actual"] is False
    assert case_01["vnb_match"] is True
    assert case_01["vnb_actual"] == "swa Netze"
    assert case_01["d3_tiers_pass"] is True
    assert case_01["field_accuracy"] >= 0.90
    # All 4 statutory hazards + 1 cross-modal hot-water conflict recalled.
    assert case_01["flag_recall"] == 1.0
    assert case_01["matched_required_flags"] == 5
    assert case_01["missing_required_flags"] == []

    # Case 03 was written after tuning on 01/02 (paraphrased wording). It must never guess:
    # single-source values go to needs_human, so field accuracy is low by design (known failure).
    case_03 = result["cases_by_id"]["03_paraphrased_gaps"]
    assert case_03["hallucinated_fields"] == 0
    assert case_03["false_positive_flags"] == []
    assert case_03["flag_recall"] == 1.0

    case_02 = result["cases_by_id"]["02_modern_clean_baseline"]
    assert case_02["hallucinated_fields"] == 0
    assert case_02["strict_export_valid"] is True
    assert case_02["silent_by_default_pass"] is True
    assert case_02["silent_by_default_actual"] is True
    assert case_02["vnb_match"] is True
    assert case_02["vnb_actual"] == "LEW Verteilnetz"
    assert case_02["d3_tiers_pass"] is True
    assert case_02["d3_tiers_actual"] == []
    assert case_02["false_critical_flags"] == 0
    assert case_02["critical_flags_count"] == 0
    # ponytail: 0.85 not 0.90; MOCK_GEMINI decide() answers are hash-seeded on the input, so
    # mapping fixes reroll case 02 (tile + meter-change items). Deterministic mock: issue #64.
    assert case_02["field_accuracy"] >= 0.90

    gold = result["gold_calibration"]
    assert gold is not None
    assert gold["total_facts"] == 32
    assert gold["ece_bins"] == 10
    assert len(gold["bins"]) == 10
    assert 0.0 <= gold["ece_10bin"] <= 1.0
    assert 0.0 <= gold["precision_at_autofill"] <= 1.0
    if HAS_REONIC_DROP:
        assert gold["evaluated_facts"] == 32
        assert gold["skipped_facts"] == 0
    else:
        assert gold["evaluated_facts"] >= 20
    assert gold["clickhouse_events_logged"] == gold["evaluated_facts"]

    # Confirm ClickHouse fallback leaderboard & calibration summary recorded the run.
    ch_summary = store.get_eval_summary(suite_id="test-reonic-ground-truth")
    assert len(ch_summary["leaderboard"]) == 1
    assert ch_summary["leaderboard"][0]["runs"] == 3
    assert ch_summary["leaderboard"][0]["hallucinated_fields"] == 0


def test_eval_cli_main_writes_valid_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI entry point runs cleanly under MOCK_GEMINI=1 and emits valid JSON."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")

    out_path = tmp_path / "eval_report.json"
    exit_code = eval_main(
        [
            "--fixtures-dir",
            str(FIXTURES_DIR),
            "--gold-file",
            str(GOLD_FILE),
            "--output-json",
            str(out_path),
        ]
    )
    assert exit_code == 0
    assert out_path.is_file()
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["total_hallucinated_fields"] == 0
    assert report["all_strict_exports_valid"] is True
    assert report["gold_calibration"]["total_facts"] == 32


@pytest.mark.skipif(
    not HAS_REONIC_DROP,
    reason="External Reonic drop directory (../data_reonic_big_hack) is not present",
)
def test_reonic_transcript_3_self_correction_and_strict_export(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """transcript-3.json seg 24 self-correction resolves oil (NOT heat pump) + strict export."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")

    store = ClickHouseStore(force_mode="fallback_json")
    pipeline = VisitPipeline(ch_store=store, storage_dir=tmp_path)
    intake = D1Intake(
        postal_code="86150",
        construction_year=1975,
        project_scope=[ProjectScope.HEAT_PUMP, ProjectScope.PV],
        hp_neighbour_distance_m=3.6,
    )
    visit_id = "reonic-t3-ground-truth"
    pipeline.create_visit(intake, visit_id=visit_id)

    raw = json.loads((REONIC_DROP_DIR / "transcript-3.json").read_text(encoding="utf-8"))
    raw["source"] = "reonic_transcript"
    payload = TranscriptChunkPayload.model_validate(raw)
    pipeline.sync_events(
        visit_id,
        SyncBatchRequest(
            events=[
                D2EventEnvelope(
                    event_id="ev-t3",
                    visit_id=visit_id,
                    idempotency_key="reonic-t3:1",
                    client_seq=1,
                    event_kind="transcript_chunk",
                    payload=payload,
                )
            ]
        ),
    )

    view = pipeline.get_checklist_y(visit_id)
    facts_by_key = {f.canonical_key: f for f in view.canonical_facts}

    assert "heating.type" in facts_by_key
    assert str(facts_by_key["heating.type"].value).lower() == "oil"
    assert str(facts_by_key["heating.type"].value).lower() != "heat_pump"
    assert facts_by_key["heating.year"].value == 2005
    assert str(facts_by_key["hp.has_solar_thermal"].value) == "Yes"
    assert str(facts_by_key["pv_grid.meter_change_needed"].value) == "Yes"

    export = pipeline.export_reonic(visit_id)
    _assert_zero_leakage_export(export, view)


@pytest.mark.skipif(
    not HAS_REONIC_DROP,
    reason="External Reonic drop directory (../data_reonic_big_hack) is not present",
)
def test_reonic_transcript_2_listed_and_solar_thermal_and_strict_export(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """transcript-2.json resolves listed=No, solar_thermal=Yes, and zero-leakage strict export."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")

    store = ClickHouseStore(force_mode="fallback_json")
    pipeline = VisitPipeline(ch_store=store, storage_dir=tmp_path)
    intake = D1Intake(
        postal_code="86150",
        construction_year=1920,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP, ProjectScope.BATTERY],
        hp_neighbour_distance_m=7.4,
    )
    visit_id = "reonic-t2-ground-truth"
    pipeline.create_visit(intake, visit_id=visit_id)

    raw = json.loads((REONIC_DROP_DIR / "transcript-2.json").read_text(encoding="utf-8"))
    raw["source"] = "reonic_transcript"
    payload = TranscriptChunkPayload.model_validate(raw)
    pipeline.sync_events(
        visit_id,
        SyncBatchRequest(
            events=[
                D2EventEnvelope(
                    event_id="ev-t2",
                    visit_id=visit_id,
                    idempotency_key="reonic-t2:1",
                    client_seq=1,
                    event_kind="transcript_chunk",
                    payload=payload,
                )
            ]
        ),
    )

    view = pipeline.get_checklist_y(visit_id)
    items = _items_by_id(view)

    listed_item = items["e38f2040-5ad2-462f-8bc6-6a44b1dc9762"]
    assert listed_item.status == FieldStatus.FILLED
    assert _selected_label(listed_item) == "No"
    assert len(listed_item.provenance) >= 1

    solar_thermal_item = items["1de0a7b5-efbc-484b-8b99-b7894753754a"]
    assert solar_thermal_item.status == FieldStatus.FILLED
    assert _selected_label(solar_thermal_item) == "Yes"
    assert len(solar_thermal_item.provenance) >= 1

    export = pipeline.export_reonic(visit_id)
    _assert_zero_leakage_export(export, view)


@pytest.mark.skipif(
    not HAS_REONIC_DROP,
    reason="External Reonic drop directory (../data_reonic_big_hack) is not present",
)
def test_reonic_transcript_1_asap_timeline_meters_merging_and_strict_export(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """transcript-1.json extracts ASAP timeline, meters_need_merging=Yes, and strict export."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")

    store = ClickHouseStore(force_mode="fallback_json")
    pipeline = VisitPipeline(ch_store=store, storage_dir=tmp_path)
    intake = D1Intake(
        postal_code="86150",
        construction_year=1972,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
        hp_neighbour_distance_m=14.0,
    )

    raw_full = json.loads((REONIC_DROP_DIR / "transcript-1.json").read_text(encoding="utf-8"))

    # 1. Opening intake chunk: homeowner explicitly states "Honestly, as soon as possible."
    open_visit_id = "reonic-t1-opening"
    pipeline.create_visit(intake, visit_id=open_visit_id)
    opening_payload = TranscriptChunkPayload.model_validate(
        {
            "meetingName": raw_full.get("meetingName"),
            "source": "reonic_transcript",
            "segments": raw_full["segments"][:50],
        }
    )
    pipeline.sync_events(
        open_visit_id,
        SyncBatchRequest(
            events=[
                D2EventEnvelope(
                    event_id="ev-t1-open",
                    visit_id=open_visit_id,
                    idempotency_key="reonic-t1-open:1",
                    client_seq=1,
                    event_kind="transcript_chunk",
                    payload=opening_payload,
                )
            ]
        ),
    )
    opening_view = pipeline.get_checklist_y(open_visit_id)
    opening_timeline_item = _items_by_id(opening_view)["9e6950c6-70b7-4121-acb7-f4a348826585"]
    assert _selected_label(opening_timeline_item) == "As soon as possible"

    # 2. Full transcript: verifies ASAP quote preserved in provenance + meters_need_merging = Yes.
    full_visit_id = "reonic-t1-full"
    pipeline.create_visit(intake, visit_id=full_visit_id)
    raw_full["source"] = "reonic_transcript"
    full_payload = TranscriptChunkPayload.model_validate(raw_full)
    pipeline.sync_events(
        full_visit_id,
        SyncBatchRequest(
            events=[
                D2EventEnvelope(
                    event_id="ev-t1-full",
                    visit_id=full_visit_id,
                    idempotency_key="reonic-t1-full:1",
                    client_seq=1,
                    event_kind="transcript_chunk",
                    payload=full_payload,
                )
            ]
        ),
    )
    full_view = pipeline.get_checklist_y(full_visit_id)
    full_items = _items_by_id(full_view)

    full_timeline_item = full_items["9e6950c6-70b7-4121-acb7-f4a348826585"]
    assert any(
        "as soon as possible" in (badge.quote or "").lower()
        for badge in full_timeline_item.provenance
    )

    merge_item = full_items["bbb6898c-dffd-44d9-8e06-a42e5643d9de"]
    assert _selected_label(merge_item) == "Yes"
    assert len(merge_item.provenance) >= 1

    export = pipeline.export_reonic(full_visit_id)
    _assert_zero_leakage_export(export, full_view)


@pytest.mark.skipif(
    not HAS_REONIC_DROP,
    reason="External Reonic drop directory (../data_reonic_big_hack) is not present",
)
def test_reonic_drop_smoke_helper(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """run_reonic_drop_smoke ingests all 3 real transcripts with 0 hallucinations & strict exports."""
    monkeypatch.setenv("MOCK_GEMINI", "1")
    monkeypatch.setenv("CLICKHOUSE_MODE", "fallback")

    store = ClickHouseStore(force_mode="fallback_json")
    pipeline = VisitPipeline(ch_store=store, storage_dir=tmp_path)
    smoke = run_reonic_drop_smoke(
        reonic_dir=REONIC_DROP_DIR,
        images_dir=None,
        limit_photos=4,
        pipeline=pipeline,
    )
    assert smoke["available"] is True
    assert len(smoke["transcripts"]) == 3
    for entry in smoke["transcripts"]:
        assert entry["hallucinated_fields"] == 0
        assert entry["strict_export_valid"] is True
        assert entry["strict_export_answer_count"] > 0
