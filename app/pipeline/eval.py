"""Evaluation harness, 10-bin ECE calibration scorer, and optional Reonic drop smoke runner.

Usage:
    uv run python -m app.pipeline.eval \
        --fixtures-dir fixtures/visits \
        [--gold-file fixtures/gold_calibration.json] \
        [--write-clickhouse] \
        [--reonic-drop ../data_reonic_big_hack] \
        [--images-dir "../Hackathon Images"] \
        [--limit-photos 4]
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import sys
import tempfile
import time
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app import config
from app.adapters.clickhouse_store import ClickHouseStore, InMemorySeedFallback
from app.adapters.protocols import ClickHouseStoreProtocol
from app.clients.gemini import build_decision_media_block, decide
from app.contracts.common import (
    BuildingType,
    FieldStatus,
    ItemOrigin,
    ProjectScope,
    ReviewReason,
)
from app.contracts.d2_ingest import (
    D2EventEnvelope,
    SyncBatchRequest,
    TranscriptChunkPayload,
    VisionObservationPayload,
    VoiceNotePayload,
)
from app.contracts.eval_fixture import (
    EvalVisitManifest,
    ExpectedChecklistFixture,
    ExpectedFlagAssertion,
    ExpectedFlagsFixture,
    ExpectedItemAssertion,
    GoldCalibrationFact,
    GoldCalibrationFixture,
)
from app.contracts.reonic_schema import Checklist
from app.contracts.ui_views import (
    CanonicalFactView,
    ChecklistYView,
    D1Intake,
    FlagView,
    ItemView,
    ReonicStrictExport,
)
from app.pipeline.orchestrator import VisitPipeline

log = logging.getLogger("eval")

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REONIC_DROP_DIR = REPO_ROOT.parent / "data_reonic_big_hack"

_SEVERITY_RANK: dict[str, int] = {
    "info": 0,
    "warning": 1,
    "critical": 2,
}

_RULE_CHECK_KEY_TOKENS: tuple[str, ...] = (
    "asbestos",
    "apz_missing",
    "screw_fuse",
    "hazard",
    "conflict",
)

# Estimated cost telemetry for ClickHouse mv_decision_calibration & eval_runs.
ESTIMATED_DECISION1_INPUT_TOKENS: int = 3300
ESTIMATED_DECISION1_CALL_COST_USD: float = 0.00033
BASELINE_ALL_LLM_COST_PER_CALL_USD: float = 0.045

_REONIC_TRANSCRIPT_DEFAULTS: dict[str, tuple[str, D1Intake]] = {
    "reonic_transcript_1": (
        "transcript-1.json",
        D1Intake(
            postal_code="86150",
            construction_year=1972,
            project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
            building_type=BuildingType.SFH,
            city="Augsburg",
            hp_neighbour_distance_m=14.0,
            hp_placement="single_wall",
        ),
    ),
    "reonic_transcript_2": (
        "transcript-2.json",
        D1Intake(
            postal_code="86150",
            construction_year=1920,
            project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP, ProjectScope.BATTERY],
            building_type=BuildingType.SFH,
            city="Augsburg",
            hp_neighbour_distance_m=7.4,
            hp_placement="single_wall",
        ),
    ),
    "reonic_transcript_3": (
        "transcript-3.json",
        D1Intake(
            postal_code="86150",
            construction_year=1975,
            project_scope=[ProjectScope.HEAT_PUMP, ProjectScope.PV],
            building_type=BuildingType.SFH,
            city="Augsburg",
            hp_neighbour_distance_m=3.6,
            hp_placement="single_wall",
        ),
    ),
}


def _is_mock_gemini() -> bool:
    return config.is_mock_gemini()


def _normalize_label(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def _collect_items_by_id(checklist_y: ChecklistYView) -> dict[str, ItemView]:
    items: dict[str, ItemView] = {}
    for block in checklist_y.blocks:
        for segment in block.segments:
            for item in segment.items:
                items[item.item_id] = item
    return items


def _has_valid_provenance(item: ItemView) -> bool:
    """Return True if a filled ItemView has >=1 non-D3 provenance reference."""
    for badge in item.provenance:
        if badge.source_type != "d3_prior" and bool(badge.source_id.strip()):
            return True
    for part in item.parts:
        for badge in part.provenance:
            if badge.source_type != "d3_prior" and bool(badge.source_id.strip()):
                return True
    return False


def _extract_item_display_value(item: ItemView) -> str | None:
    """Return a human-readable value string for a Radio/Checkbox/Freetext ItemView."""
    if item.selected_part_id:
        for part in item.parts:
            if part.part_id == item.selected_part_id:
                return part.label
        return item.selected_part_id
    checked_labels = [part.label for part in item.parts if part.checked]
    if checked_labels:
        return ", ".join(checked_labels)
    if item.text_value is not None and item.text_value.strip():
        return item.text_value.strip()
    return None


def _flag_matches(flag: FlagView, expected: ExpectedFlagAssertion) -> bool:
    if flag.reason != expected.reason:
        return False
    if (
        expected.rule_code is not None
        and (flag.rule_code or "").strip().upper() != expected.rule_code.strip().upper()
    ):
        return False
    if expected.item_id is not None and flag.item_id != expected.item_id:
        return False
    return _SEVERITY_RANK.get(flag.severity, 0) >= _SEVERITY_RANK.get(expected.min_severity, 0)


def _check_item_assertion(
    item: ItemView | None,
    assertion: ExpectedItemAssertion,
) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    if item is None:
        return False, [f"Item {assertion.item_id} not found in ChecklistYView"]

    if item.status != assertion.expected_status:
        reasons.append(
            f"status={item.status.value!r} != expected {assertion.expected_status.value!r}"
        )

    if assertion.expected_part_id is not None and item.selected_part_id != assertion.expected_part_id:
        reasons.append(
            f"selected_part_id={item.selected_part_id!r} != expected {assertion.expected_part_id!r}"
        )

    if assertion.expected_checked_part_ids is not None:
        actual_checked = {p.part_id for p in item.parts if p.checked}
        expected_checked = set(assertion.expected_checked_part_ids)
        if actual_checked != expected_checked:
            reasons.append(
                f"checked_part_ids={sorted(actual_checked)} != expected {sorted(expected_checked)}"
            )

    if assertion.expected_text_contains is not None:
        actual_text = item.text_value or ""
        if assertion.expected_text_contains.lower() not in actual_text.lower():
            reasons.append(
                f"text_value={actual_text!r} does not contain {assertion.expected_text_contains!r}"
            )

    if assertion.expected_min_attachments is not None:
        att_count = sum(len(p.attachment_ids) for p in item.parts)
        if att_count < assertion.expected_min_attachments:
            reasons.append(
                f"attachments={att_count} < expected_min_attachments={assertion.expected_min_attachments}"
            )

    if assertion.must_not_prefill:
        if item.status == FieldStatus.FILLED:
            reasons.append("must_not_prefill violated: item status is 'filled'")
        if item.selected_part_id is not None:
            reasons.append("must_not_prefill violated: selected_part_id is set")
        if any(p.checked for p in item.parts):
            reasons.append("must_not_prefill violated: checkbox part is checked")
        if item.text_value is not None and item.text_value.strip():
            reasons.append("must_not_prefill violated: text_value is set")

    return len(reasons) == 0, reasons


def _validate_strict_export(
    strict_export: ReonicStrictExport,
    checklist_y: ChecklistYView,
    forbidden_keys: Sequence[str] = (),
) -> tuple[bool, list[str]]:
    """Verify zero-leakage ReonicStrictExport contains only verbatim Checklist X UUIDs."""
    errors: list[str] = []
    try:
        ReonicStrictExport.model_validate(strict_export.model_dump(mode="python"))
    except Exception as exc:  # noqa: BLE001 - capture any strict export schema error into eval report
        errors.append(f"ReonicStrictExport validation failed: {type(exc).__name__}")

    template_item_ids: set[str] = set()
    for block in checklist_y.blocks:
        for segment in block.segments:
            for item in segment.items:
                if item.origin == ItemOrigin.REONIC_TEMPLATE:
                    template_item_ids.add(item.item_id)

    for key in strict_export.answers:
        if key not in template_item_ids:
            errors.append(f"Export key {key!r} is not a verbatim Reonic template item UUID")
        low = key.lower()
        if low.startswith(("d3:", "d3_", "d3-")):
            errors.append(f"D3 key leaked into ReonicStrictExport: {key!r}")

    serialized = strict_export.model_dump_json()
    for forbidden in forbidden_keys:
        if forbidden in strict_export.answers or forbidden in serialized:
            errors.append(f"Forbidden export key {forbidden!r} appeared in ReonicStrictExport")

    return len(errors) == 0, errors


def _load_vision_observations(path: Path) -> list[VisionObservationPayload]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        entries = raw
    elif isinstance(raw, dict) and isinstance(raw.get("observations"), list):
        entries = raw["observations"]
    elif isinstance(raw, dict):
        entries = [raw]
    else:
        return []
    return [VisionObservationPayload.model_validate(entry) for entry in entries]


def _build_transcript_envelope(
    transcript_path: Path,
    visit_id: str,
    seq: int,
    *,
    source: str = "external_stt",
) -> D2EventEnvelope:
    raw = json.loads(transcript_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "source" not in raw:
        raw["source"] = source
    payload = TranscriptChunkPayload.model_validate(raw)
    return D2EventEnvelope(
        event_id=f"eval-transcript-{visit_id}-{seq}",
        visit_id=visit_id,
        idempotency_key=f"{visit_id}:transcript:{transcript_path.name}:{seq}",
        client_seq=seq,
        event_kind="transcript_chunk",
        payload=payload,
    )


def run_fixture_case(case_dir: Path, pipeline: VisitPipeline) -> dict[str, Any]:
    """Run one synthetic golden fixture case through VisitPipeline and score all metrics."""
    case_path = Path(case_dir)
    manifest = EvalVisitManifest.model_validate_json(
        (case_path / "visit.json").read_text(encoding="utf-8")
    )
    expected_checklist = ExpectedChecklistFixture.model_validate_json(
        (case_path / "expected_checklist.json").read_text(encoding="utf-8")
    )
    expected_flags = ExpectedFlagsFixture.model_validate_json(
        (case_path / "expected_flags.json").read_text(encoding="utf-8")
    )

    checklist_override: Checklist | None = None
    if manifest.checklist_template_path:
        tpl_path = Path(manifest.checklist_template_path)
        if not tpl_path.is_absolute():
            tpl_path = (case_path / tpl_path).resolve()
        if tpl_path.is_file():
            checklist_override = Checklist.model_validate_json(
                tpl_path.read_text(encoding="utf-8")
            )

    visit_id = f"eval-{manifest.case_id}-{uuid.uuid4().hex[:6]}"
    started = time.perf_counter()

    pipeline.create_visit(
        manifest.intake,
        visit_id=visit_id,
        checklist_override=checklist_override,
    )

    envelopes: list[D2EventEnvelope] = []
    seq = 1

    transcript_files = list(manifest.transcript_files)
    if not transcript_files and (case_path / "transcript.json").is_file():
        transcript_files = ["transcript.json"]
    for rel_name in transcript_files:
        t_path = case_path / rel_name
        if t_path.is_file():
            envelopes.append(_build_transcript_envelope(t_path, visit_id, seq))
            seq += 1

    vision_path = case_path / "vision_observations.json"
    if vision_path.is_file():
        for obs in _load_vision_observations(vision_path):
            envelopes.append(
                D2EventEnvelope(
                    event_id=f"eval-vision-{visit_id}-{seq}",
                    visit_id=visit_id,
                    idempotency_key=f"{visit_id}:vision:{obs.photo_id}:{seq}",
                    client_seq=seq,
                    event_kind="vision_observation",
                    payload=obs,
                )
            )
            seq += 1

    for rel_voice in manifest.voice_note_files:
        v_path = case_path / rel_voice
        if v_path.is_file():
            voice_payload = VoiceNotePayload.model_validate_json(
                v_path.read_text(encoding="utf-8")
            )
            envelopes.append(
                D2EventEnvelope(
                    event_id=f"eval-voice-{visit_id}-{seq}",
                    visit_id=visit_id,
                    idempotency_key=f"{visit_id}:voice:{voice_payload.voice_note_id}:{seq}",
                    client_seq=seq,
                    event_kind="voice_note",
                    payload=voice_payload,
                )
            )
            seq += 1

    for chat_msg in manifest.synthetic_chat_messages:
        envelopes.append(
            D2EventEnvelope(
                event_id=f"eval-chat-{visit_id}-{seq}",
                visit_id=visit_id,
                idempotency_key=f"{visit_id}:chat:{chat_msg.message_id}:{seq}",
                client_seq=seq,
                event_kind="chat_message",
                payload=chat_msg,
            )
        )
        seq += 1

    if envelopes:
        pipeline.sync_events(
            visit_id,
            SyncBatchRequest(
                client_id="eval-harness",
                events=envelopes,
                defer_recompute=False,
            ),
        )

    checklist_y = pipeline.get_checklist_y(visit_id)
    strict_export = pipeline.export_reonic(visit_id)
    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)

    items_by_id = _collect_items_by_id(checklist_y)

    # 1. Score expected checklist item assertions.
    matched_items = 0
    item_failures: list[dict[str, Any]] = []
    must_not_prefill_ids: set[str] = set()
    for assertion in expected_checklist.items:
        if assertion.must_not_prefill:
            must_not_prefill_ids.add(assertion.item_id)
        item = items_by_id.get(assertion.item_id)
        ok, reasons = _check_item_assertion(item, assertion)
        if ok:
            matched_items += 1
        else:
            item_failures.append(
                {
                    "item_id": assertion.item_id,
                    "reasons": reasons,
                }
            )

    total_expected_items = len(expected_checklist.items)
    field_accuracy = (
        round(matched_items / total_expected_items, 4) if total_expected_items > 0 else 1.0
    )

    # 2. Check EVERY filled item for grounded provenance (zero hallucination invariant).
    hallucinated_item_ids: list[str] = []
    for item in items_by_id.values():
        if item.status == FieldStatus.FILLED and (
            not _has_valid_provenance(item) or item.item_id in must_not_prefill_ids
        ):
            hallucinated_item_ids.append(item.item_id)
    hallucinated_fields = len(hallucinated_item_ids)

    # 3. Score required and forbidden flags.
    required_flag_assertions = [f for f in expected_flags.flags if f.must_be_present]
    forbidden_flag_assertions = [f for f in expected_flags.flags if not f.must_be_present]

    matched_required_flags = 0
    missing_required_flags: list[dict[str, Any]] = []
    for req_flag in required_flag_assertions:
        if any(_flag_matches(actual, req_flag) for actual in checklist_y.flags):
            matched_required_flags += 1
        else:
            missing_required_flags.append(req_flag.model_dump(mode="json"))

    total_required_flags = len(required_flag_assertions)
    flag_recall = (
        round(matched_required_flags / total_required_flags, 4)
        if total_required_flags > 0
        else 1.0
    )

    fp_flag_ids: set[str] = set()
    false_positive_flags: list[dict[str, Any]] = []
    false_critical_flags = 0
    for actual in checklist_y.flags:
        if (
            any(_flag_matches(actual, forb) for forb in forbidden_flag_assertions)
            and actual.flag_id not in fp_flag_ids
        ):
            fp_flag_ids.add(actual.flag_id)
            false_positive_flags.append(
                {
                    "flag_id": actual.flag_id,
                    "reason": actual.reason.value,
                    "rule_code": actual.rule_code,
                    "severity": actual.severity,
                    "item_id": actual.item_id,
                }
            )
            if actual.severity == "critical":
                false_critical_flags += 1

    critical_flags_count = sum(1 for f in checklist_y.flags if f.severity == "critical")
    if total_required_flags == 0 and critical_flags_count > false_critical_flags:
        # On a clean baseline with zero expected flags, any critical flag is a false critical.
        false_critical_flags = critical_flags_count

    # 4. Score Silent-by-Default & D3 tiers & VNB.
    actual_silent = bool(
        checklist_y.compiled_batch.silent_by_default
        if checklist_y.compiled_batch is not None
        else False
    )
    active_d3_cards = [
        card for card in checklist_y.d3_insights if card.status != "suppressed_silent_default"
    ]
    if manifest.expected_silent_by_default:
        silent_by_default_pass = actual_silent and len(active_d3_cards) == 0
    else:
        silent_by_default_pass = actual_silent is False

    actual_d3_tiers = sorted({card.tier.value for card in active_d3_cards})
    expected_d3_tiers = sorted({tier.value for tier in expected_flags.expected_d3_tiers})
    if not expected_d3_tiers:
        d3_tiers_pass = len(actual_d3_tiers) == 0
    else:
        d3_tiers_pass = set(expected_d3_tiers).issubset(set(actual_d3_tiers))

    actual_vnb = checklist_y.summary.vnb_name or (
        checklist_y.compiled_batch.vnb_name if checklist_y.compiled_batch is not None else None
    )
    vnb_match = (
        True
        if manifest.expected_vnb_name is None
        else _normalize_label(actual_vnb) == _normalize_label(manifest.expected_vnb_name)
    )

    # 5. Validate zero-leakage ReonicStrictExport.
    strict_export_valid, strict_export_errors = _validate_strict_export(
        strict_export,
        checklist_y,
        forbidden_keys=expected_checklist.forbidden_export_keys,
    )

    return {
        "case_id": manifest.case_id,
        "visit_id": visit_id,
        "title": manifest.title,
        "field_accuracy": field_accuracy,
        "matched_items": matched_items,
        "total_expected_items": total_expected_items,
        "item_failures": item_failures,
        "flag_recall": flag_recall,
        "matched_required_flags": matched_required_flags,
        "total_required_flags": total_required_flags,
        "missing_required_flags": missing_required_flags,
        "false_positives": len(false_positive_flags),
        "false_positive_flags": false_positive_flags,
        "false_critical_flags": false_critical_flags,
        "critical_flags_count": critical_flags_count,
        "hallucinated_fields": hallucinated_fields,
        "hallucinated_item_ids": hallucinated_item_ids,
        "silent_by_default_actual": actual_silent,
        "silent_by_default_expected": manifest.expected_silent_by_default,
        "silent_by_default_pass": silent_by_default_pass,
        "vnb_actual": actual_vnb,
        "vnb_expected": manifest.expected_vnb_name,
        "vnb_match": vnb_match,
        "d3_tiers_actual": actual_d3_tiers,
        "d3_tiers_expected": expected_d3_tiers,
        "d3_tiers_pass": d3_tiers_pass,
        "post_visit_action": checklist_y.post_visit_action.value,
        "strict_export_valid": strict_export_valid,
        "strict_export_errors": strict_export_errors,
        "strict_export_answer_count": len(strict_export.answers),
        "latency_ms": latency_ms,
    }


def _score_gold_fact_against_view(
    fact: GoldCalibrationFact,
    view: ChecklistYView,
) -> dict[str, Any]:
    """Evaluate one GoldCalibrationFact against a projected ChecklistYView."""
    items_by_id = _collect_items_by_id(view)
    facts_by_key: dict[str, CanonicalFactView] = {f.canonical_key: f for f in view.canonical_facts}

    item = items_by_id.get(fact.item_id)
    direct_fact = facts_by_key.get(fact.fact_key)
    matching_flags = [
        fl
        for fl in view.flags
        if fact.rule_code and (fl.rule_code or "").upper() == fact.rule_code.upper()
    ]
    hazard_flags = [fl for fl in matching_flags if fl.reason == ReviewReason.HAZARD]
    conflict_flags = [fl for fl in matching_flags if fl.reason == ReviewReason.CONFLICT]

    truth_norm = _normalize_label(fact.ground_truth_label)
    auto_filled = bool(item is not None and item.status == FieldStatus.FILLED)

    predicted_label = "missing"
    predicted_prob = 0.50

    # Case A: Conflict detection fact
    if truth_norm == "conflict" or "conflict" in fact.fact_key.lower():
        has_conflict = bool(conflict_flags) or (
            item is not None and ReviewReason.CONFLICT in item.review_reasons
        )
        predicted_label = "conflict" if has_conflict else "no_conflict"
        predicted_prob = 0.90 if has_conflict else 0.85

    # Case B: Composite heating fact (e.g. hp.current_heating_is_oil_2005 on transcript-3)
    elif fact.fact_key == "hp.current_heating_is_oil_2005":
        h_type = facts_by_key.get("heating.type")
        h_year = facts_by_key.get("heating.year")
        if h_type is not None:
            t_val = str(h_type.value).strip().lower()
            y_val = str(h_year.value).strip() if h_year is not None else ""
            predicted_label = f"{t_val} heating {y_val}".strip()
            confs = [h_type.confidence]
            if h_year is not None:
                confs.append(h_year.confidence)
            predicted_prob = sum(confs) / len(confs)
            auto_filled = False
        else:
            predicted_label = "missing"
            predicted_prob = 0.50

    # Case C: Statutory hazard / rule-level binary check (asbestos, APZ missing, screw fuses)
    elif (
        any(tok in fact.fact_key.lower() for tok in _RULE_CHECK_KEY_TOKENS)
        and truth_norm in {"yes", "no"}
    ):
        if direct_fact is not None and isinstance(direct_fact.value, bool):
            predicted_label = "Yes" if direct_fact.value else "No"
            predicted_prob = float(direct_fact.confidence)
        elif hazard_flags:
            predicted_label = "Yes"
            # Derive confidence from provenance or canonical evidence when present.
            badge_confs = [
                b.confidence
                for fl in hazard_flags
                for b in fl.provenance
                if b.confidence is not None
            ]
            predicted_prob = max(badge_confs) if badge_confs else 0.92
        else:
            predicted_label = "No"
            # If the linked item has confident clean evidence, reflect that confidence.
            if item is not None and item.confidence is not None:
                predicted_prob = float(item.confidence)
            else:
                predicted_prob = 0.90

    # Case D: Standard checklist item / canonical fact evaluation
    else:
        item_val = _extract_item_display_value(item) if item is not None else None
        if item_val is not None:
            predicted_label = item_val
            if item is not None and item.confidence is not None:
                predicted_prob = float(item.confidence)
            elif direct_fact is not None:
                predicted_prob = float(direct_fact.confidence)
            else:
                predicted_prob = 0.85
        elif direct_fact is not None and direct_fact.value is not None:
            if isinstance(direct_fact.value, bool):
                predicted_label = "Yes" if direct_fact.value else "No"
            elif isinstance(direct_fact.value, list):
                predicted_label = ", ".join(str(v) for v in direct_fact.value)
            else:
                predicted_label = str(direct_fact.value)
            predicted_prob = float(direct_fact.confidence)
        else:
            predicted_label = "missing"
            predicted_prob = 0.50

    predicted_prob = round(max(0.0, min(0.9999, float(predicted_prob))), 4)
    pred_norm = _normalize_label(predicted_label)

    # Match exact label or checkbox multi-label containment (e.g. "Hot water storage tank").
    is_correct = pred_norm == truth_norm or (
        bool(truth_norm)
        and "," in pred_norm
        and truth_norm in [part.strip() for part in pred_norm.split(",")]
    )

    return {
        "fact_key": fact.fact_key,
        "case_id": fact.case_id,
        "item_id": fact.item_id,
        "rule_code": fact.rule_code,
        "is_safety_critical": fact.is_safety_critical,
        "ground_truth_label": fact.ground_truth_label,
        "predicted_label": predicted_label,
        "predicted_prob": predicted_prob,
        "is_correct": is_correct,
        "auto_filled": auto_filled,
        "evaluated": True,
    }


def evaluate_gold_calibration(
    gold_path: Path,
    case_views: dict[str, ChecklistYView],
    ch_store: ClickHouseStoreProtocol | None = None,
    write_clickhouse: bool = False,
) -> dict[str, Any]:
    """Compute real 10-bin ECE, Precision@AutoFill, and bin breakdown over gold_calibration.json."""
    fixture = GoldCalibrationFixture.model_validate_json(
        Path(gold_path).read_text(encoding="utf-8")
    )
    num_bins = fixture.ece_bins

    bin_buckets: dict[int, dict[str, Any]] = {
        idx: {
            "bin": idx,
            "range": f"[{idx / num_bins:.1f}, {(idx + 1) / num_bins:.1f})",
            "sample_count": 0,
            "correct_count": 0,
            "prob_sum": 0.0,
        }
        for idx in range(num_bins)
    }

    fact_results: list[dict[str, Any]] = []
    evaluated_count = 0
    skipped_count = 0
    correct_count = 0
    autofill_count = 0
    autofill_correct_count = 0
    ch_events_logged = 0
    call_id = f"gold-cal-{uuid.uuid4().hex[:12]}"

    for fact in fixture.facts:
        view = case_views.get(fact.case_id)
        if view is None:
            skipped_count += 1
            fact_results.append(
                {
                    "fact_key": fact.fact_key,
                    "case_id": fact.case_id,
                    "item_id": fact.item_id,
                    "ground_truth_label": fact.ground_truth_label,
                    "predicted_label": None,
                    "predicted_prob": None,
                    "is_correct": None,
                    "auto_filled": False,
                    "evaluated": False,
                }
            )
            continue

        scored = _score_gold_fact_against_view(fact, view)
        fact_results.append(scored)

        evaluated_count += 1
        p_val = float(scored["predicted_prob"])
        is_ok = bool(scored["is_correct"])
        if is_ok:
            correct_count += 1
        if scored["auto_filled"]:
            autofill_count += 1
            if is_ok:
                autofill_correct_count += 1

        bin_idx = min(num_bins - 1, math.floor(min(p_val, 0.9999) * num_bins))
        bucket = bin_buckets[bin_idx]
        bucket["sample_count"] += 1
        bucket["correct_count"] += 1 if is_ok else 0
        bucket["prob_sum"] += p_val

        if write_clickhouse and ch_store is not None:
            is_first = ch_events_logged == 0
            ch_store.log_decision_event(
                call_id=call_id,
                visit_id=view.visit_id,
                model_name=config.MODEL_DECISION,
                stage="gold_calibration",
                question_id=f"{fact.case_id}:{fact.fact_key}"[:64],
                question_type="noul" if fact.ground_truth_bool is not None else "choice",
                predicted_label=str(scored["predicted_label"]),
                predicted_prob=p_val,
                is_first_in_call=is_first,
                call_latency_ms=1,
                input_tokens=ESTIMATED_DECISION1_INPUT_TOKENS if is_first else 0,
                output_tokens=0,
                cost_usd=ESTIMATED_DECISION1_CALL_COST_USD if is_first else 0.0,
                baseline_all_llm_cost_usd=(
                    BASELINE_ALL_LLM_COST_PER_CALL_USD if is_first else 0.0
                ),
                is_correct=is_ok,
                ground_truth_label=fact.ground_truth_label,
            )
            ch_events_logged += 1

    weighted_gap = 0.0
    formatted_bins: list[dict[str, Any]] = []
    for idx in range(num_bins):
        bucket = bin_buckets[idx]
        n_b = int(bucket["sample_count"])
        if n_b <= 0:
            formatted_bins.append(
                {
                    "bin": idx,
                    "range": bucket["range"],
                    "sample_count": 0,
                    "correct_count": 0,
                    "accuracy": None,
                    "avg_confidence": None,
                    "abs_gap": None,
                }
            )
            continue
        acc_b = bucket["correct_count"] / n_b
        conf_b = bucket["prob_sum"] / n_b
        gap_b = abs(acc_b - conf_b)
        weighted_gap += n_b * gap_b
        formatted_bins.append(
            {
                "bin": idx,
                "range": bucket["range"],
                "sample_count": n_b,
                "correct_count": int(bucket["correct_count"]),
                "accuracy": round(acc_b, 4),
                "avg_confidence": round(conf_b, 4),
                "abs_gap": round(gap_b, 4),
            }
        )

    ece_10bin = round(weighted_gap / evaluated_count, 4) if evaluated_count > 0 else 0.0
    overall_accuracy = round(correct_count / evaluated_count, 4) if evaluated_count > 0 else 0.0
    precision_at_autofill = (
        round(autofill_correct_count / autofill_count, 4) if autofill_count > 0 else 1.0
    )

    return {
        "version": fixture.version,
        "ece_bins": num_bins,
        "target_max_ece": fixture.target_max_ece,
        "total_facts": len(fixture.facts),
        "evaluated_facts": evaluated_count,
        "skipped_facts": skipped_count,
        "overall_accuracy": overall_accuracy,
        "ece_10bin": ece_10bin,
        "meets_ece_target": ece_10bin <= fixture.target_max_ece,
        "precision_at_autofill": precision_at_autofill,
        "autofill_count": autofill_count,
        "autofill_correct_count": autofill_correct_count,
        "bins": formatted_bins,
        "fact_results": fact_results,
        "clickhouse_events_logged": ch_events_logged,
    }


def _ingest_reonic_transcript_case(
    case_id: str,
    transcript_path: Path,
    intake: D1Intake,
    pipeline: VisitPipeline,
) -> tuple[dict[str, Any], ChecklistYView]:
    """Ingest a real Reonic transcript-{1,2,3}.json file through VisitPipeline."""
    visit_id = f"eval-{case_id}-{uuid.uuid4().hex[:6]}"
    started = time.perf_counter()
    pipeline.create_visit(intake, visit_id=visit_id)
    envelope = _build_transcript_envelope(
        transcript_path,
        visit_id,
        seq=1,
        source="reonic_transcript",
    )
    pipeline.sync_events(
        visit_id,
        SyncBatchRequest(
            client_id="eval-reonic-drop",
            events=[envelope],
            defer_recompute=False,
        ),
    )
    checklist_y = pipeline.get_checklist_y(visit_id)
    strict_export = pipeline.export_reonic(visit_id)
    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)

    strict_valid, strict_errors = _validate_strict_export(strict_export, checklist_y)
    items_by_id = _collect_items_by_id(checklist_y)
    hallucinated = [
        item.item_id
        for item in items_by_id.values()
        if item.status == FieldStatus.FILLED and not _has_valid_provenance(item)
    ]

    summary = {
        "case_id": case_id,
        "transcript_file": transcript_path.name,
        "visit_id": visit_id,
        "filled_items": checklist_y.summary.filled_items,
        "needs_human_items": checklist_y.summary.needs_human_items,
        "open_flags_count": checklist_y.summary.open_flags_count,
        "hallucinated_fields": len(hallucinated),
        "strict_export_valid": strict_valid,
        "strict_export_errors": strict_errors,
        "strict_export_answer_count": len(strict_export.answers),
        "latency_ms": latency_ms,
    }
    return summary, checklist_y


def _discover_jpegs(images_dir: Path, limit: int) -> list[Path]:
    """Discover up to ``limit`` real JPEG files, ignoring macOS AppleDouble ``._*`` artifacts."""
    found: list[Path] = []
    for path in sorted(images_dir.rglob("*")):
        if not path.is_file():
            continue
        if path.name.startswith("._") or "__MACOSX" in path.parts:
            continue
        if path.suffix.lower() in {".jpg", ".jpeg"}:
            found.append(path)
            if len(found) >= limit:
                break
    return found


def run_reonic_drop_smoke(
    reonic_dir: Path,
    images_dir: Path | None = None,
    limit_photos: int = 4,
    pipeline: VisitPipeline | None = None,
) -> dict[str, Any]:
    """Eval-only smoke runner over real Reonic transcript-{1,2,3}.json and optional raw JPEGs.

    When ``images_dir`` is provided and ``MOCK_GEMINI`` is disabled, scores up to
    ``limit_photos`` JPEGs directly with ``gemini-decision-1`` ``decide()`` using a
    ``CompiledDecisionBatch`` (0 output tokens) without duplicating Sami's runtime OCR stack.
    """
    drop_path = Path(reonic_dir)
    if not drop_path.is_dir():
        return {
            "available": False,
            "reonic_dir": str(drop_path),
            "transcripts": [],
            "photo_smoke": {"ran": False, "reason": "reonic_dir_not_found", "photos": []},
        }

    temp_ctx: tempfile.TemporaryDirectory[str] | None = None
    active_pipeline = pipeline
    if active_pipeline is None:
        temp_ctx = tempfile.TemporaryDirectory(prefix="eval_reonic_smoke_")
        active_pipeline = VisitPipeline(storage_dir=temp_ctx.name)

    try:
        transcript_results: list[dict[str, Any]] = []
        for case_id, (filename, intake) in _REONIC_TRANSCRIPT_DEFAULTS.items():
            t_path = drop_path / filename
            if not t_path.is_file():
                continue
            summary, _ = _ingest_reonic_transcript_case(case_id, t_path, intake, active_pipeline)
            transcript_results.append(summary)

        photo_smoke: dict[str, Any] = {
            "ran": False,
            "reason": "no_images_dir",
            "photos": [],
        }

        if images_dir is not None:
            img_root = Path(images_dir)
            if not img_root.is_dir():
                photo_smoke = {
                    "ran": False,
                    "reason": "images_dir_not_found",
                    "photos": [],
                }
            elif _is_mock_gemini():
                photo_smoke = {
                    "ran": False,
                    "reason": "mock_gemini_enabled",
                    "photos": [],
                }
            else:
                jpegs = _discover_jpegs(img_root, max(0, int(limit_photos)))
                batch = active_pipeline.preview_d3(
                    D1Intake(
                        postal_code="86150",
                        construction_year=1968,
                        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
                        building_type=BuildingType.SFH,
                        hp_neighbour_distance_m=4.5,
                    )
                )
                scored_photos: list[dict[str, Any]] = []
                for img_path in jpegs:
                    img_bytes = img_path.read_bytes()
                    blocks = [
                        {
                            "type": "text",
                            "text": (
                                "Evaluate this German residential PV/heat-pump site photo "
                                "against the compiled statutory & QA decision questions."
                            ),
                        },
                        build_decision_media_block(img_bytes, "image/jpeg"),
                    ]
                    resp = decide(blocks, batch, model=config.MODEL_DECISION)
                    usage = resp.get("usage") or {}
                    scored_photos.append(
                        {
                            "filename": img_path.name,
                            "model": resp.get("model"),
                            "question_count": len(resp.get("answers") or {}),
                            "input_tokens": int(usage.get("input_tokens") or 0),
                            "output_tokens": int(usage.get("output_tokens") or 0),
                            "latency_ms": int(resp.get("latency_ms") or 0),
                            "cached": bool(resp.get("cached", False)),
                        }
                    )
                photo_smoke = {
                    "ran": True,
                    "reason": "ok",
                    "photo_count": len(scored_photos),
                    "zero_output_tokens_all": all(
                        p["output_tokens"] == 0 for p in scored_photos
                    ),
                    "photos": scored_photos,
                }

        return {
            "available": True,
            "reonic_dir": str(drop_path),
            "transcripts": transcript_results,
            "photo_smoke": photo_smoke,
        }
    finally:
        if temp_ctx is not None:
            temp_ctx.cleanup()


def _write_eval_run_to_clickhouse(
    ch_store: ClickHouseStoreProtocol,
    *,
    suite_id: str,
    case_result: dict[str, Any],
    model_name: str,
    prompt_version: str = "d3-compiled-v1",
) -> bool:
    """Persist one eval case row into ClickHouse ``eval_runs`` via ``record_eval_run``."""
    details_json = json.dumps(
        {
            "case_id": case_result["case_id"],
            "silent_by_default_pass": case_result["silent_by_default_pass"],
            "strict_export_valid": case_result["strict_export_valid"],
            "vnb_match": case_result["vnb_match"],
        },
        ensure_ascii=False,
    )
    visit_id = str(case_result["visit_id"])
    field_accuracy = float(case_result["field_accuracy"])
    flag_recall = float(case_result["flag_recall"])
    false_positives = int(case_result["false_positives"])
    hallucinated_fields = int(case_result["hallucinated_fields"])
    latency_ms = round(float(case_result["latency_ms"]))
    raw_cost = case_result.get("cost_usd")
    cost_usd = (
        round(float(raw_cost), 8)
        if raw_cost is not None and float(raw_cost) > 0.0
        else ESTIMATED_DECISION1_CALL_COST_USD
    )

    recorder = getattr(ch_store, "record_eval_run", None)
    if callable(recorder):
        try:
            recorder(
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
            return True
        except Exception as exc:  # noqa: BLE001 - ClickHouse telemetry errors must fall back cleanly without failing eval
            log.warning(
                "ClickHouse record_eval_run failed; checking fallback double: %s",
                type(exc).__name__,
            )

    # Fallback only for custom test doubles lacking record_eval_run().
    row = {
        "run_id": f"eval-{uuid.uuid4().hex[:12]}",
        "suite_id": suite_id,
        "visit_id": visit_id,
        "model_name": model_name,
        "prompt_version": prompt_version,
        "field_accuracy": field_accuracy,
        "flag_recall": flag_recall,
        "false_positives": false_positives,
        "hallucinated_fields": hallucinated_fields,
        "latency_ms": latency_ms,
        "cost_usd": cost_usd,
        "details_json": details_json,
    }
    if isinstance(ch_store, InMemorySeedFallback):
        ch_store._eval_runs.append(row)
        return True
    fallback = getattr(ch_store, "_fallback", None)
    if isinstance(fallback, InMemorySeedFallback):
        fallback._eval_runs.append(row)
        return True
    return False


def run_eval_suite(
    fixtures_dir: Path,
    gold_file: Path | None = None,
    write_clickhouse: bool = False,
    ch_store: ClickHouseStoreProtocol | None = None,
    *,
    reonic_dir: Path | None = None,
    images_dir: Path | None = None,
    limit_photos: int = 4,
    suite_id: str = "reonic-eval-v1",
) -> dict[str, Any]:
    """Execute all fixture cases + optional gold calibration + optional ClickHouse logging."""
    fixtures_root = Path(fixtures_dir)
    store = ch_store if ch_store is not None else ClickHouseStore()
    suite_started = time.perf_counter()

    with tempfile.TemporaryDirectory(prefix="eval_suite_") as tmp_storage:
        pipeline = VisitPipeline(ch_store=store, storage_dir=tmp_storage)

        case_dirs = sorted(
            entry
            for entry in fixtures_root.iterdir()
            if entry.is_dir() and (entry / "visit.json").is_file()
        )

        cases: list[dict[str, Any]] = []
        case_views: dict[str, ChecklistYView] = {}
        eval_runs_written = 0

        for case_dir in case_dirs:
            result = run_fixture_case(case_dir, pipeline)
            cases.append(result)
            case_views[result["case_id"]] = pipeline.get_checklist_y(result["visit_id"])
            if write_clickhouse and _write_eval_run_to_clickhouse(
                store,
                suite_id=suite_id,
                case_result=result,
                model_name=config.MODEL_DECISION,
            ):
                eval_runs_written += 1

        # If gold_file references real Reonic transcripts and they exist locally, evaluate them live.
        reonic_drop_results: dict[str, Any] | None = None
        resolved_reonic_dir = (
            Path(reonic_dir)
            if reonic_dir is not None
            else (DEFAULT_REONIC_DROP_DIR if DEFAULT_REONIC_DROP_DIR.is_dir() else None)
        )

        if (
            gold_file is not None
            and Path(gold_file).is_file()
            and resolved_reonic_dir is not None
            and resolved_reonic_dir.is_dir()
        ):
            for case_id, (filename, intake) in _REONIC_TRANSCRIPT_DEFAULTS.items():
                t_path = resolved_reonic_dir / filename
                if t_path.is_file() and case_id not in case_views:
                    _, view = _ingest_reonic_transcript_case(case_id, t_path, intake, pipeline)
                    case_views[case_id] = view

        gold_calibration: dict[str, Any] | None = None
        if gold_file is not None and Path(gold_file).is_file():
            gold_calibration = evaluate_gold_calibration(
                Path(gold_file),
                case_views,
                ch_store=store,
                write_clickhouse=write_clickhouse,
            )

        if reonic_dir is not None or images_dir is not None:
            smoke_root = resolved_reonic_dir or DEFAULT_REONIC_DROP_DIR
            reonic_drop_results = run_reonic_drop_smoke(
                smoke_root,
                images_dir=Path(images_dir) if images_dir is not None else None,
                limit_photos=limit_photos,
                pipeline=pipeline,
            )

    case_count = len(cases)
    avg_field_accuracy = (
        round(sum(c["field_accuracy"] for c in cases) / case_count, 4) if case_count else 0.0
    )
    avg_flag_recall = (
        round(sum(c["flag_recall"] for c in cases) / case_count, 4) if case_count else 0.0
    )
    total_false_positives = sum(int(c["false_positives"]) for c in cases)
    total_false_critical_flags = sum(int(c["false_critical_flags"]) for c in cases)
    total_hallucinated_fields = sum(int(c["hallucinated_fields"]) for c in cases)
    all_strict_exports_valid = all(bool(c["strict_export_valid"]) for c in cases)
    all_silent_by_default_pass = all(bool(c["silent_by_default_pass"]) for c in cases)
    avg_latency_ms = (
        round(sum(float(c["latency_ms"]) for c in cases) / case_count, 2) if case_count else 0.0
    )
    total_elapsed_ms = round((time.perf_counter() - suite_started) * 1000.0, 2)

    return {
        "suite_id": suite_id,
        "engine_mode": store.engine_mode,
        "mock_gemini": _is_mock_gemini(),
        "model_decision": config.MODEL_DECISION,
        "case_count": case_count,
        "avg_field_accuracy": avg_field_accuracy,
        "avg_flag_recall": avg_flag_recall,
        "total_false_positives": total_false_positives,
        "total_false_critical_flags": total_false_critical_flags,
        "total_hallucinated_fields": total_hallucinated_fields,
        "all_strict_exports_valid": all_strict_exports_valid,
        "all_silent_by_default_pass": all_silent_by_default_pass,
        "avg_latency_ms": avg_latency_ms,
        "total_elapsed_ms": total_elapsed_ms,
        "clickhouse_eval_runs_written": eval_runs_written,
        "cases": cases,
        "cases_by_id": {c["case_id"]: c for c in cases},
        "gold_calibration": gold_calibration,
        "reonic_drop_smoke": reonic_drop_results,
    }


def _check_strict_thresholds(
    summary: dict[str, Any],
    *,
    min_accuracy: float = 0.90,
) -> list[str]:
    """Return a list of threshold violations across all evaluated fixture cases."""
    failures: list[str] = []
    for case in summary.get("cases") or []:
        cid = str(case.get("case_id") or "unknown")
        if float(case.get("field_accuracy", 0.0)) < min_accuracy:
            failures.append(
                f"{cid}: field_accuracy={case.get('field_accuracy')} < {min_accuracy}"
            )
        if float(case.get("flag_recall", 0.0)) < 1.0:
            failures.append(f"{cid}: flag_recall={case.get('flag_recall')} < 1.0")
        if int(case.get("hallucinated_fields", 0)) > 0:
            failures.append(
                f"{cid}: hallucinated_fields={case.get('hallucinated_fields')} > 0"
            )
        if int(case.get("false_critical_flags", 0)) > 0:
            failures.append(
                f"{cid}: false_critical_flags={case.get('false_critical_flags')} > 0"
            )
        if not bool(case.get("strict_export_valid", False)):
            failures.append(f"{cid}: strict_export_valid=False")
        if not bool(case.get("silent_by_default_pass", False)):
            failures.append(f"{cid}: silent_by_default_pass=False")
    return failures


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run Reonic Site Visit Copilot evaluation suite and 10-bin ECE calibration."
    )
    parser.add_argument(
        "--fixtures-dir",
        type=Path,
        default=REPO_ROOT / "fixtures" / "visits",
        help="Directory containing synthetic golden visit fixture subdirectories.",
    )
    parser.add_argument(
        "--gold-file",
        type=Path,
        default=None,
        help="Optional path to gold_calibration.json for 10-bin ECE & Precision@AutoFill.",
    )
    parser.add_argument(
        "--write-clickhouse",
        action="store_true",
        help="Write eval_runs and gold calibration decision_events to ClickHouse.",
    )
    parser.add_argument(
        "--reonic-drop",
        type=Path,
        default=None,
        help="Optional path to external data_reonic_big_hack folder for transcript smoke tests.",
    )
    parser.add_argument(
        "--images-dir",
        type=Path,
        default=None,
        help="Optional path to external Hackathon Images folder for eval-only decision-1 smoke.",
    )
    parser.add_argument(
        "--limit-photos",
        type=int,
        default=4,
        help="Maximum number of JPEGs to score in eval-only decision-1 photo smoke.",
    )
    parser.add_argument(
        "--suite-id",
        type=str,
        default="reonic-eval-v1",
        help="Suite identifier logged to ClickHouse eval_runs.",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Optional path to write full JSON summary output.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Force deterministic offline MOCK_GEMINI=1 mode before executing the suite.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Return exit code 1 if any fixture case fails accuracy, recall, hallucination, or export thresholds.",
    )
    parser.add_argument(
        "--min-accuracy",
        type=float,
        default=0.90,
        help="Minimum per-case field_accuracy required when --strict is enabled (default: 0.90).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for ``python -m app.pipeline.eval``."""
    parser = _build_arg_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.mock:
        os.environ["MOCK_GEMINI"] = "1"

    summary = run_eval_suite(
        fixtures_dir=args.fixtures_dir,
        gold_file=args.gold_file,
        write_clickhouse=args.write_clickhouse,
        reonic_dir=args.reonic_drop,
        images_dir=args.images_dir,
        limit_photos=args.limit_photos,
        suite_id=args.suite_id,
    )

    strict_failures = _check_strict_thresholds(summary, min_accuracy=args.min_accuracy)
    summary["strict_failures"] = strict_failures
    summary["strict_passed"] = len(strict_failures) == 0

    if args.output_json is not None:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if args.strict and strict_failures:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
