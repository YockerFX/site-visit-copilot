"""Unified evaluation runner for Reonic Site Visit Copilot.

Supports two execution modes:
  --fast : Deterministic offline suite (MOCK_GEMINI=1, CLICKHOUSE_MODE=fallback)
           combining:
             (a) app.pipeline.eval across fixtures/visits/* + gold_calibration.json
             (b) Seeded real-photo visits from data_seed/demo_visits.json
                 (demo-lindenweg and demo-sonnenallee)
  --live : Live Gemini Vision + transcript suite (MOCK_GEMINI=0, loads .env)
           running eval/visits/demo-lindenweg and eval/visits/new-build-clean
           end-to-end through VisitPipeline.

Usage:
    uv run python eval/eval.py --fast
    uv run python eval/eval.py --live --json-out eval_live_report.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

HAK_PART_ID = "d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0"
NOT_SCORED_LIVE_KEYS = frozenset({"building.year"})

LIVE_FLAG_PATTERNS: dict[str, str] = {
    "asbestos": r"TRGS519|asbest",
    "Meter cabinet on wooden": r"VDE4100-WOOD-BAKELITE|wood|bakelite",
    "hot_water.tank_present": r"HOT-WATER|hot_water|hot.?water|warmwasser",
    "Screw-in fuses": r"VDE4100-SCREW-FUSE|screw",
    "Missing required photo: hak_photo": r"MISSING-PHOTO|HAK|service connection|hausanschluss",
    "Photo unusable": r"PHOTO-RETAKE|retake|blur|unusable",
}

_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _load_dotenv_if_present(env_path: Path) -> int:
    """Load key=value entries from a local .env file without overwriting existing env vars."""
    if not env_path.is_file():
        return 0
    loaded = 0
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        sep_idx = line.find("=")
        if sep_idx <= 0:
            continue
        key = line[:sep_idx].strip()
        if not _ENV_KEY_RE.match(key):
            continue
        val = line[sep_idx + 1 :].strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        if key not in os.environ:
            os.environ[key] = val
            loaded += 1
    return loaded


def _norm_value(val: Any) -> Any:
    if isinstance(val, list):
        return sorted(str(x).strip().lower() for x in val)
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return float(val)
    return str(val).strip().lower()


def _values_match(actual: Any, expected: Any) -> bool:
    a, e = _norm_value(actual), _norm_value(expected)
    if isinstance(a, list) and not isinstance(e, list):
        return e in a
    return a == e


def _fact_id_references_canonical(
    fact_id: str | None,
    canonical_fact_ids: set[str],
    canonical_keys: set[str],
) -> bool:
    """Return True if a fact_id matches a canonical fact directly or via its canonical key."""
    if not fact_id or not fact_id.strip():
        return False
    fid = fact_id.strip()
    if fid in canonical_fact_ids:
        return True
    # Multi-photo aggregates (e.g. photo_quality.*) keep the earliest versioned fact_id on
    # Checkbox items while canonical_facts holds the latest version for the same canonical_key.
    for token in fid.split(":"):
        if token in canonical_keys:
            return True
    return False


def _evaluate_grounding_and_bboxes(checklist_y: Any) -> dict[str, Any]:
    """Compute evidence grounding rate across filled items and bbox coverage across photo facts."""
    from app.contracts.common import FieldStatus
    from app.pipeline.eval import _has_valid_provenance

    canonical_fact_ids = {f.fact_id for f in checklist_y.canonical_facts if f.fact_id}
    canonical_keys = {f.canonical_key for f in checklist_y.canonical_facts if f.canonical_key}

    total_items = 0
    filled_items = 0
    grounded_items = 0
    exact_fact_id_matches = 0
    ungrounded_item_ids: list[str] = []

    for block in checklist_y.blocks:
        for seg in block.segments:
            for item in seg.items:
                total_items += 1
                if item.status != FieldStatus.FILLED:
                    continue
                filled_items += 1
                has_prov = _has_valid_provenance(item)
                candidate_fids = [
                    fid
                    for fid in [item.fact_id, *(p.fact_id for p in item.parts)]
                    if fid and fid.strip()
                ]
                has_exact = any(fid in canonical_fact_ids for fid in candidate_fids)
                has_fact_ref = has_exact or any(
                    _fact_id_references_canonical(fid, canonical_fact_ids, canonical_keys)
                    for fid in candidate_fids
                )
                if item.item_type == "Image" and any(
                    bool(p.attachment_ids) and f"photo_slot.{p.part_id}" in canonical_keys
                    for p in item.parts
                ):
                    has_fact_ref = True
                if item.locked_by_user and any(
                    b.source_type == "human_edit" and b.source_id for b in item.provenance
                ):
                    has_fact_ref = True

                if has_exact:
                    exact_fact_id_matches += 1
                if has_prov and has_fact_ref:
                    grounded_items += 1
                else:
                    ungrounded_item_ids.append(item.item_id)

    photo_badges = 0
    bbox_badges = 0
    for fact in checklist_y.canonical_facts:
        if fact.canonical_key.startswith("photo_slot."):
            continue
        for badge in fact.provenance:
            if badge.source_type == "photo":
                photo_badges += 1
                if badge.bbox and len(badge.bbox) == 4:
                    bbox_badges += 1

    evidence_rate = round(grounded_items / filled_items, 4) if filled_items > 0 else 1.0
    bbox_coverage = round(bbox_badges / photo_badges, 4) if photo_badges > 0 else 0.0
    return {
        "total_items": total_items,
        "filled_items": filled_items,
        "grounded_items": grounded_items,
        "exact_fact_id_matches": exact_fact_id_matches,
        "ungrounded_item_ids": ungrounded_item_ids,
        "hallucinated_fields": len(ungrounded_item_ids),
        "evidence_rate": evidence_rate,
        "photo_badges": photo_badges,
        "bbox_badges": bbox_badges,
        "bbox_coverage": bbox_coverage,
    }


def _find_image_part(checklist_y: Any, part_id: str) -> Any | None:
    for block in checklist_y.blocks:
        for seg in block.segments:
            for item in seg.items:
                if item.item_type != "Image":
                    continue
                for part in item.parts:
                    if part.part_id == part_id:
                        return part
    return None


def _load_known_failures(expected_path: Path) -> list[str]:
    if not expected_path.is_file():
        return []
    raw = json.loads(expected_path.read_text(encoding="utf-8"))
    failures = raw.get("known_failures") or []
    return [str(entry) for entry in failures if str(entry).strip()]


def _evaluate_seeded_demo_visits() -> dict[str, Any]:
    """Evaluate seeded real-photo visits demo-lindenweg and demo-sonnenallee offline."""
    from app.adapters.clickhouse_store import ClickHouseStore
    from app.contracts.common import FieldStatus, ReviewReason
    from app.pipeline.eval import _validate_strict_export
    from app.pipeline.orchestrator import VisitPipeline
    from app.seed import seed_demo_visits

    started = time.perf_counter()
    results: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="eval_seeded_demo_") as tmp_dir:
        store = ClickHouseStore(force_mode="fallback_json")
        pipeline = VisitPipeline(ch_store=store, storage_dir=tmp_dir)
        seeded_ids = seed_demo_visits(pipeline)

        for visit_id, expected_rel in (
            ("demo-lindenweg", "eval/visits/demo-lindenweg/expected.json"),
            ("demo-sonnenallee", "eval/visits/new-build-clean/expected.json"),
        ):
            case_t0 = time.perf_counter()
            checklist_y = pipeline.get_checklist_y(visit_id)
            readiness = pipeline.get_readiness_report(visit_id)
            strict_export = pipeline.export_reonic(visit_id)

            grounding = _evaluate_grounding_and_bboxes(checklist_y)
            strict_valid, strict_errors = _validate_strict_export(strict_export, checklist_y)

            rule_codes = {(f.rule_code or "").upper() for f in checklist_y.flags if f.rule_code}
            hak_part = _find_image_part(checklist_y, HAK_PART_ID)
            hak_attachments = len(hak_part.attachment_ids) if hak_part is not None else 0
            hak_status = hak_part.status.value if hak_part is not None else "not_found"

            flag_checks: dict[str, bool] = {}
            readiness_checks: dict[str, bool] = {}
            false_critical_flags = 0

            if visit_id == "demo-lindenweg":
                has_hot_water_conflict = any(
                    f.reason == ReviewReason.CONFLICT
                    and (
                        "HOT-WATER" in (f.rule_code or "").upper()
                        or "hot_water" in f.title.lower()
                        or "hot water" in f.title.lower()
                    )
                    for f in checklist_y.flags
                )
                hak_missing_detected = (
                    hak_part is not None
                    and hak_part.status == FieldStatus.MISSING
                    and hak_attachments == 0
                )
                flag_checks = {
                    "asbestos_TRGS519": "TRGS519-CORRUGATED" in rule_codes,
                    "old_meter_wood_bakelite": "VDE4100-WOOD-BAKELITE" in rule_codes,
                    "old_meter_screw_fuses": "VDE4100-SCREW-FUSE" in rule_codes,
                    "hot_water_conflict": has_hot_water_conflict,
                    "blurry_photo_retake": "PHOTO-RETAKE" in rule_codes,
                    "missing_photo_and_hak_slot_missing": (
                        "MISSING-PHOTO" in rule_codes and hak_missing_detected
                    ),
                }
                readiness_checks = {
                    "not_ready_to_leave": readiness.is_ready_to_leave is False,
                    "critical_flags_present": readiness.open_critical_flags >= 3,
                    "conflict_present": readiness.open_conflicts >= 1,
                    "missing_photo_counted": readiness.missing_required_photos >= 1,
                    "no_pending_photo_analysis": readiness.pending_photo_analysis == 0,
                }
                matched_flags = sum(1 for ok in flag_checks.values() if ok)
                total_flags = len(flag_checks)
                flag_recall = round(matched_flags / total_flags, 4) if total_flags else 1.0
            else:
                critical_flags = [f for f in checklist_y.flags if f.severity == "critical"]
                false_critical_flags = len(critical_flags)
                hazard_codes = rule_codes & {
                    "TRGS519-CORRUGATED",
                    "VDE4100-WOOD-BAKELITE",
                    "VDE4100-SCREW-FUSE",
                }
                flag_checks = {
                    "zero_critical_flags": false_critical_flags == 0,
                    "zero_hazard_false_positives": len(hazard_codes) == 0,
                    "zero_conflicts": readiness.open_conflicts == 0,
                    "hak_slot_populated": (
                        hak_part is not None
                        and hak_part.status == FieldStatus.FILLED
                        and hak_attachments >= 1
                    ),
                }
                readiness_checks = {
                    "zero_critical_flags": readiness.open_critical_flags == 0,
                    "zero_open_conflicts": readiness.open_conflicts == 0,
                    "zero_missing_required_photos": readiness.missing_required_photos == 0,
                    "no_pending_photo_analysis": readiness.pending_photo_analysis == 0,
                }
                matched_flags = sum(1 for ok in flag_checks.values() if ok)
                total_flags = len(flag_checks)
                flag_recall = round(matched_flags / total_flags, 4) if total_flags else 1.0

            known_failures = _load_known_failures(REPO_ROOT / expected_rel)
            elapsed_ms = round((time.perf_counter() - case_t0) * 1000.0, 2)

            results.append(
                {
                    "visit_id": visit_id,
                    "filled_items": grounding["filled_items"],
                    "grounded_items": grounding["grounded_items"],
                    "exact_fact_id_matches": grounding["exact_fact_id_matches"],
                    "evidence_rate": grounding["evidence_rate"],
                    "hallucinated_fields": grounding["hallucinated_fields"],
                    "ungrounded_item_ids": grounding["ungrounded_item_ids"],
                    "flag_recall": flag_recall,
                    "matched_flag_checks": matched_flags,
                    "total_flag_checks": total_flags,
                    "flag_checks": flag_checks,
                    "flags_raised": sorted(rule_codes),
                    "false_critical_flags": false_critical_flags,
                    "hak_slot_status": hak_status,
                    "hak_slot_attachments": hak_attachments,
                    "readiness": {
                        "is_ready_to_leave": readiness.is_ready_to_leave,
                        "recommended_action": readiness.recommended_action,
                        "open_critical_flags": readiness.open_critical_flags,
                        "open_conflicts": readiness.open_conflicts,
                        "missing_required_photos": readiness.missing_required_photos,
                        "missing_required_items": readiness.missing_required_items,
                        "checks": readiness_checks,
                        "all_pass": all(readiness_checks.values()),
                    },
                    "strict_export_valid": strict_valid,
                    "strict_export_errors": strict_errors,
                    "strict_export_answer_count": len(strict_export.answers),
                    "known_failures": known_failures,
                    "latency_ms": elapsed_ms,
                }
            )

    total_elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
    return {
        "seeded_visit_ids": seeded_ids,
        "visits": results,
        "avg_evidence_rate": (
            round(sum(v["evidence_rate"] for v in results) / len(results), 4)
            if results
            else 1.0
        ),
        "avg_flag_recall": (
            round(sum(v["flag_recall"] for v in results) / len(results), 4)
            if results
            else 1.0
        ),
        "total_hallucinated_fields": sum(int(v["hallucinated_fields"]) for v in results),
        "all_strict_exports_valid": all(bool(v["strict_export_valid"]) for v in results),
        "all_readiness_checks_pass": all(bool(v["readiness"]["all_pass"]) for v in results),
        "total_elapsed_ms": total_elapsed_ms,
    }


def _score_live_visit_expected(
    expected: dict[str, Any],
    checklist_y: Any,
) -> dict[str, Any]:
    """Score extracted canonical facts and flags from a live Gemini visit against expected.json."""
    from app.pipeline import ai_layer_bridge as bridge

    view_dict = checklist_y.model_dump(mode="json")
    facts = {f["canonical_key"]: f for f in view_dict.get("canonical_facts", [])}

    item_rows: list[dict[str, Any]] = []
    for key, exp in (expected.get("items") or {}).items():
        if key not in bridge.KEY_MAP or key in NOT_SCORED_LIVE_KEYS:
            continue
        exp_status = exp.get("status")
        targets = [ck for ck, _ in bridge.KEY_MAP[key]]
        row: dict[str, Any] = {"key": key, "expected_status": exp_status, "targets": targets}

        if exp_status == "filled" and "value" in exp:
            pairs = bridge.translate(key, exp["value"])
            if not pairs:
                row["result"] = "unscorable"
            else:
                got = {ck: facts.get(ck, {}).get("value") for ck, _ in pairs}
                ok = all(
                    ck in facts and _values_match(facts[ck].get("value"), cv)
                    for ck, cv in pairs
                )
                row.update(result="ok" if ok else "wrong", want=dict(pairs), got=got)
        elif exp_status == "filled":
            ok = any(facts.get(ck, {}).get("value") is not None for ck in targets)
            row["result"] = "ok" if ok else "wrong"
        elif exp_status == "missing":
            non_prior_filled = [
                ck
                for ck in targets
                if ck in facts
                and facts[ck].get("value") is not None
                and any(
                    p.get("source_type") != "d3_prior"
                    for p in (facts[ck].get("provenance") or [])
                )
            ]
            row.update(
                result="hallucinated" if non_prior_filled else "ok",
                got={ck: facts[ck]["value"] for ck in non_prior_filled},
            )
        elif exp_status == "conflict":
            ok = any(facts.get(ck, {}).get("conflict_fact_ids") for ck in targets)
            row["result"] = "ok" if ok else "wrong"
        else:
            row["result"] = "unscorable"

        item_rows.append(row)

    scored_rows = [r for r in item_rows if r["result"] != "unscorable"]
    correct = sum(1 for r in scored_rows if r["result"] == "ok")
    hallucinated_missing = sum(1 for r in scored_rows if r["result"] == "hallucinated")
    field_accuracy = round(correct / len(scored_rows), 4) if scored_rows else 1.0

    flags = view_dict.get("flags", [])
    flag_blobs = [
        f"{f.get('rule_code', '')} {f.get('title', '')} {f.get('detail', '')}"
        for f in flags
    ]
    expected_flags = expected.get("flags") or []
    flag_rows: list[dict[str, Any]] = []
    for ef in expected_flags:
        needle = str(ef["contains"])
        pat = LIVE_FLAG_PATTERNS.get(needle, re.escape(needle))
        found = any(re.search(pat, blob, re.IGNORECASE) for blob in flag_blobs)
        flag_rows.append({"expected": needle, "found": found})

    matched_flags = sum(1 for r in flag_rows if r["found"])
    flag_recall = round(matched_flags / len(flag_rows), 4) if flag_rows else 1.0
    critical_flags = [f for f in flags if f.get("severity") == "critical"]
    false_critical = len(critical_flags) if not expected_flags else 0

    return {
        "scored_items": len(scored_rows),
        "correct_items": correct,
        "field_accuracy": field_accuracy,
        "hallucinated_missing_items": hallucinated_missing,
        "matched_flags": matched_flags,
        "total_expected_flags": len(flag_rows),
        "flag_recall": flag_recall,
        "flag_rows": flag_rows,
        "flags_raised": sorted({str(f.get("rule_code") or "") for f in flags if f.get("rule_code")}),
        "false_critical_flags": false_critical,
        "item_rows": item_rows,
    }


def _run_live_eval() -> dict[str, Any]:
    """Run real Gemini Vision + transcript evaluation over eval/visits/*."""
    from app.adapters.clickhouse_store import ClickHouseStore
    from app.contracts.d2_ingest import (
        D2EventEnvelope,
        SyncBatchRequest,
        TranscriptChunkPayload,
    )
    from app.contracts.ui_views import D1Intake
    from app.pipeline.eval import _validate_strict_export
    from app.pipeline.orchestrator import VisitPipeline

    if not os.environ.get("GEMINI_API_KEY", "").strip():
        raise RuntimeError(
            "GEMINI_API_KEY is required for --live mode (set in environment or .env)."
        )

    visit_specs = (
        ("demo-lindenweg", "86150", ["pv", "battery", "heat_pump"], 4.2),
        ("new-build-clean", "86316", ["pv", "battery", "heat_pump"], 20.0),
    )

    started = time.perf_counter()
    live_visits: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="eval_live_visits_") as tmp_dir:
        store = ClickHouseStore(force_mode="fallback_json")
        pipeline = VisitPipeline(ch_store=store, storage_dir=tmp_dir)

        for visit_name, plz, scope, hp_dist in visit_specs:
            vdir = REPO_ROOT / "eval" / "visits" / visit_name
            expected = json.loads((vdir / "expected.json").read_text(encoding="utf-8"))
            transcript = json.loads((vdir / "transcript.json").read_text(encoding="utf-8"))
            year = expected["items"]["building.year"]["value"]

            t0 = time.perf_counter()
            created = pipeline.create_visit(
                D1Intake(
                    postal_code=plz,
                    construction_year=year,
                    project_scope=scope,
                    hp_neighbour_distance_m=hp_dist,
                    visit_label=visit_name,
                )
            )
            vid = created.visit_id

            photos_map: dict[str, str] = expected.get("photos") or {}
            for filename, slot in photos_map.items():
                photo_path = vdir / "photos" / filename
                pipeline.store_photo(
                    vid,
                    data=photo_path.read_bytes(),
                    filename=filename,
                    hint_part_id=slot,
                    defer_recompute=True,
                )

            proc = pipeline.process_visit(vid)

            transcript_payload = dict(transcript)
            transcript_payload.setdefault("source", "external_stt")
            env = D2EventEnvelope(
                event_id=f"eval-live-{vid}-t1",
                visit_id=vid,
                idempotency_key=f"{vid}:transcript:1",
                client_seq=1,
                event_kind="transcript_chunk",
                payload=TranscriptChunkPayload.model_validate(transcript_payload),
            )
            pipeline.sync_events(
                vid,
                SyncBatchRequest(client_id="eval-live", events=[env], defer_recompute=False),
            )

            checklist_y = pipeline.get_checklist_y(vid)
            readiness = pipeline.get_readiness_report(vid)
            strict_export = pipeline.export_reonic(vid)
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            grounding = _evaluate_grounding_and_bboxes(checklist_y)
            scored = _score_live_visit_expected(expected, checklist_y)
            strict_valid, strict_errors = _validate_strict_export(strict_export, checklist_y)

            live_visits.append(
                {
                    "visit_name": visit_name,
                    "visit_id": vid,
                    "photos_uploaded": len(photos_map),
                    "photos_processed": len(proc.processed_photo_ids),
                    "photos_failed": len(proc.failed_photo_ids),
                    "field_accuracy": scored["field_accuracy"],
                    "correct_items": scored["correct_items"],
                    "scored_items": scored["scored_items"],
                    "evidence_rate": grounding["evidence_rate"],
                    "filled_items": grounding["filled_items"],
                    "grounded_items": grounding["grounded_items"],
                    "hallucinated_fields": grounding["hallucinated_fields"],
                    "hallucinated_missing_items": scored["hallucinated_missing_items"],
                    "photo_badges": grounding["photo_badges"],
                    "bbox_badges": grounding["bbox_badges"],
                    "bbox_coverage": grounding["bbox_coverage"],
                    "flag_recall": scored["flag_recall"],
                    "matched_flags": scored["matched_flags"],
                    "total_expected_flags": scored["total_expected_flags"],
                    "flag_rows": scored["flag_rows"],
                    "flags_raised": scored["flags_raised"],
                    "false_critical_flags": scored["false_critical_flags"],
                    "strict_export_valid": strict_valid,
                    "strict_export_errors": strict_errors,
                    "strict_export_answer_count": len(strict_export.answers),
                    "is_ready_to_leave": readiness.is_ready_to_leave,
                    "recommended_action": readiness.recommended_action,
                    "known_failures": [str(x) for x in (expected.get("known_failures") or [])],
                    "latency_ms": elapsed_ms,
                }
            )

    total_elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
    expected_flag_total = sum(int(v["total_expected_flags"]) for v in live_visits)
    matched_flag_total = sum(int(v["matched_flags"]) for v in live_visits)
    overall_flag_recall = (
        round(matched_flag_total / expected_flag_total, 4) if expected_flag_total > 0 else 1.0
    )
    avg_field_accuracy = (
        round(sum(v["field_accuracy"] for v in live_visits) / len(live_visits), 4)
        if live_visits
        else 0.0
    )
    avg_evidence_rate = (
        round(sum(v["evidence_rate"] for v in live_visits) / len(live_visits), 4)
        if live_visits
        else 1.0
    )
    total_photo_badges = sum(int(v["photo_badges"]) for v in live_visits)
    total_bbox_badges = sum(int(v["bbox_badges"]) for v in live_visits)
    overall_bbox_coverage = (
        round(total_bbox_badges / total_photo_badges, 4) if total_photo_badges > 0 else 0.0
    )

    return {
        "visits": live_visits,
        "avg_field_accuracy": avg_field_accuracy,
        "avg_evidence_rate": avg_evidence_rate,
        "overall_bbox_coverage": overall_bbox_coverage,
        "overall_flag_recall": overall_flag_recall,
        "total_hallucinated_fields": sum(int(v["hallucinated_fields"]) for v in live_visits),
        "all_strict_exports_valid": all(bool(v["strict_export_valid"]) for v in live_visits),
        "total_elapsed_ms": total_elapsed_ms,
    }


def _format_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    widths = [len(h) for h in headers]
    for row in rows:
        for idx, cell in enumerate(row):
            widths[idx] = max(widths[idx], len(cell))

    def _sep(ch: str = "-") -> str:
        return "+" + "+".join(ch * (w + 2) for w in widths) + "+"

    def _row(cells: Sequence[str]) -> str:
        return "| " + " | ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells)) + " |"

    lines = [_sep("-"), _row(headers), _sep("=")]
    for row in rows:
        lines.append(_row(row))
    lines.append(_sep("-"))
    return "\n".join(lines)


def _print_fast_report(report: dict[str, Any]) -> None:
    fixtures = report["fixtures"]
    seeded = report["seeded_demo_visits"]
    gate = report["gate"]

    print("\n=== Reonic Site Visit Copilot Evaluation (--fast offline) ===")
    print(
        f"Mode: MOCK_GEMINI=1 | ClickHouse: {fixtures['engine_mode']} | "
        f"Total elapsed: {report['total_elapsed_ms']:.1f} ms"
    )

    print("\n1. Deterministic Fixture Suite (fixtures/visits)")
    fix_headers = [
        "Case",
        "Accuracy",
        "Flag Recall",
        "Halluc.",
        "Silent-Def",
        "Export",
        "Latency",
    ]
    fix_rows: list[list[str]] = []
    for c in fixtures["cases"]:
        fix_rows.append(
            [
                str(c["case_id"]),
                f"{c['field_accuracy']:.1%} ({c['matched_items']}/{c['total_expected_items']})",
                f"{c['flag_recall']:.1%} ({c['matched_required_flags']}/{c['total_required_flags']})",
                str(c["hallucinated_fields"]),
                "PASS" if c["silent_by_default_pass"] else "FAIL",
                "VALID" if c["strict_export_valid"] else "INVALID",
                f"{c['latency_ms']:.1f} ms",
            ]
        )
    print(_format_table(fix_headers, fix_rows))

    gold = fixtures.get("gold_calibration")
    if gold:
        print(
            f"   Gold calibration: evaluated={gold['evaluated_facts']}/{gold['total_facts']} | "
            f"accuracy={gold['overall_accuracy']:.1%} | "
            f"Precision@AutoFill={gold['precision_at_autofill']:.1%} | "
            f"10-bin ECE={gold['ece_10bin']:.4f} (target <= {gold['target_max_ece']})"
        )

    print("\n2. Seeded Real-Photo Visits (data_seed/demo_visits.json)")
    seed_headers = [
        "Visit",
        "Evidence Rate",
        "Flag Checks",
        "Halluc.",
        "Readiness",
        "HAK Slot",
        "Export",
    ]
    seed_rows: list[list[str]] = []
    for v in seeded["visits"]:
        seed_rows.append(
            [
                str(v["visit_id"]),
                f"{v['evidence_rate']:.1%} ({v['grounded_items']}/{v['filled_items']})",
                f"{v['flag_recall']:.1%} ({v['matched_flag_checks']}/{v['total_flag_checks']})",
                str(v["hallucinated_fields"]),
                "PASS" if v["readiness"]["all_pass"] else "FAIL",
                f"{v['hak_slot_status']} ({v['hak_slot_attachments']})",
                "VALID" if v["strict_export_valid"] else "INVALID",
            ]
        )
    print(_format_table(seed_headers, seed_rows))

    for v in seeded["visits"]:
        failed_checks = [k for k, ok in v["flag_checks"].items() if not ok]
        failed_readiness = [k for k, ok in v["readiness"]["checks"].items() if not ok]
        print(
            f"   {v['visit_id']}: flags={v['flags_raised']} | "
            f"ready={v['readiness']['is_ready_to_leave']} "
            f"({v['readiness']['recommended_action']})"
        )
        if failed_checks:
            print(f"     FAILED flag checks: {failed_checks}")
        if failed_readiness:
            print(f"     FAILED readiness checks: {failed_readiness}")

    print("\n3. Known Limitations and Failure Transparency")
    for note in report["known_limitations"]:
        print(f"   - {note}")

    print("\n4. Gate Summary")
    print(
        f"   Avg fixture accuracy: {fixtures['avg_field_accuracy']:.1%} | "
        f"Seeded evidence rate: {seeded['avg_evidence_rate']:.1%} | "
        f"Flag recall: {gate['flag_recall']:.1%} (min 90.0%)"
    )
    print(
        f"   Hallucinated fields: {gate['hallucinated_fields']} (max 0) | "
        f"Strict exports valid: {gate['all_strict_exports_valid']} | "
        f"Silent-by-default: {gate['all_silent_by_default_pass']} | "
        f"Readiness: {gate['all_readiness_checks_pass']}"
    )
    if gate["passed"]:
        print("   RESULT: PASS")
    else:
        print(f"   RESULT: FAIL ({'; '.join(gate['failures'])})")


def _print_live_report(report: dict[str, Any]) -> None:
    live = report["live_visits"]
    gate = report["gate"]

    print("\n=== Reonic Site Visit Copilot Evaluation (--live Gemini) ===")
    print(f"Mode: MOCK_GEMINI=0 | Total elapsed: {live['total_elapsed_ms'] / 1000.0:.1f} s")

    headers = [
        "Visit",
        "Accuracy",
        "Evidence Rate",
        "BBox Cov.",
        "Flag Recall",
        "Halluc.",
        "Export",
        "Latency",
    ]
    rows: list[list[str]] = []
    for v in live["visits"]:
        rows.append(
            [
                str(v["visit_name"]),
                f"{v['field_accuracy']:.1%} ({v['correct_items']}/{v['scored_items']})",
                f"{v['evidence_rate']:.1%} ({v['grounded_items']}/{v['filled_items']})",
                f"{v['bbox_coverage']:.1%} ({v['bbox_badges']}/{v['photo_badges']})",
                f"{v['flag_recall']:.1%} ({v['matched_flags']}/{v['total_expected_flags']})",
                str(v["hallucinated_fields"]),
                "VALID" if v["strict_export_valid"] else "INVALID",
                f"{v['latency_ms'] / 1000.0:.1f} s",
            ]
        )
    print(_format_table(headers, rows))

    print("\nKnown Limitations (from eval/visits/*/expected.json)")
    for note in report["known_limitations"]:
        print(f"   - {note}")

    print("\nGate Summary")
    print(
        f"   Hallucinated fields: {gate['hallucinated_fields']} (max 0) | "
        f"Strict exports valid: {gate['all_strict_exports_valid']} | "
        f"Flag recall: {gate['flag_recall']:.1%} (min 90.0%)"
    )
    if gate["passed"]:
        print("   RESULT: PASS")
    else:
        print(f"   RESULT: FAIL ({'; '.join(gate['failures'])})")


def _evaluate_gate(
    *,
    hallucinated_fields: int,
    all_strict_exports_valid: bool,
    flag_recall: float,
    all_silent_by_default_pass: bool = True,
    all_readiness_checks_pass: bool = True,
) -> dict[str, Any]:
    failures: list[str] = []
    if hallucinated_fields > 0:
        failures.append(f"hallucinated_fields={hallucinated_fields} > 0")
    if not all_strict_exports_valid:
        failures.append("all_strict_exports_valid is False")
    if flag_recall < 0.9:
        failures.append(f"flag_recall={flag_recall:.4f} < 0.9")
    if not all_silent_by_default_pass:
        failures.append("silent_by_default regression detected")
    if not all_readiness_checks_pass:
        failures.append("seeded readiness checks failed")

    return {
        "passed": len(failures) == 0,
        "hallucinated_fields": hallucinated_fields,
        "all_strict_exports_valid": all_strict_exports_valid,
        "flag_recall": round(flag_recall, 4),
        "all_silent_by_default_pass": all_silent_by_default_pass,
        "all_readiness_checks_pass": all_readiness_checks_pass,
        "failures": failures,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Evaluate Reonic Site Visit Copilot offline (--fast) or live (--live)."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--fast",
        action="store_true",
        help="Deterministic offline run (MOCK_GEMINI=1 CLICKHOUSE_MODE=fallback).",
    )
    mode_group.add_argument(
        "--live",
        action="store_true",
        help="Live Gemini Vision + transcript run over eval/visits/* (MOCK_GEMINI=0).",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to export the full structured JSON evaluation report.",
    )
    parser.add_argument(
        "--fixtures-dir",
        type=Path,
        default=REPO_ROOT / "fixtures" / "visits",
        help="Fixture visits directory for --fast mode.",
    )
    parser.add_argument(
        "--gold-file",
        type=Path,
        default=REPO_ROOT / "fixtures" / "gold_calibration.json",
        help="Gold calibration JSON file for --fast mode.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    use_live = bool(args.live)

    if use_live:
        _load_dotenv_if_present(REPO_ROOT / ".env")
        os.environ["MOCK_GEMINI"] = "0"
        os.environ.setdefault("CLICKHOUSE_MODE", "fallback")
    else:
        os.environ["MOCK_GEMINI"] = "1"
        os.environ["CLICKHOUSE_MODE"] = "fallback"

    t_start = time.perf_counter()

    if use_live:
        try:
            live_result = _run_live_eval()
        except RuntimeError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

        known_limitations: list[str] = []
        for visit in live_result["visits"]:
            for note in visit["known_failures"]:
                known_limitations.append(f"[{visit['visit_name']}] {note}")

        gate = _evaluate_gate(
            hallucinated_fields=int(live_result["total_hallucinated_fields"]),
            all_strict_exports_valid=bool(live_result["all_strict_exports_valid"]),
            flag_recall=float(live_result["overall_flag_recall"]),
        )
        report: dict[str, Any] = {
            "mode": "live",
            "live_visits": live_result,
            "known_limitations": known_limitations,
            "gate": gate,
            "total_elapsed_ms": round((time.perf_counter() - t_start) * 1000.0, 2),
        }
        _print_live_report(report)
    else:
        from app.adapters.clickhouse_store import ClickHouseStore
        from app.pipeline.eval import run_eval_suite

        gold_path = args.gold_file if args.gold_file and args.gold_file.is_file() else None
        fixture_result = run_eval_suite(
            fixtures_dir=args.fixtures_dir,
            gold_file=gold_path,
            write_clickhouse=False,
            ch_store=ClickHouseStore(force_mode="fallback_json"),
        )
        seeded_result = _evaluate_seeded_demo_visits()

        known_limitations = [
            (
                "[03_paraphrased_gaps] Offline regex extraction scores lower on paraphrased "
                "German wording (leaves uncertain items needs_human with 0 hallucinations); "
                "live Gemini semantic extraction covers paraphrased answers."
            ),
            (
                "[reonic_h360_offer_en] Service connection box (HAK, part "
                f"{HAK_PART_ID}) has required=False in the Reonic template, so it surfaces as "
                "a missing photo slot while required photo slots raise MISSING-PHOTO flags."
            ),
        ]
        for visit in seeded_result["visits"]:
            for note in visit["known_failures"][:4]:
                known_limitations.append(f"[{visit['visit_id']}] {note}")

        total_hallucinated = int(fixture_result["total_hallucinated_fields"]) + int(
            seeded_result["total_hallucinated_fields"]
        )
        all_strict_valid = bool(fixture_result["all_strict_exports_valid"]) and bool(
            seeded_result["all_strict_exports_valid"]
        )
        combined_flag_recall = min(
            float(fixture_result["avg_flag_recall"]),
            float(seeded_result["avg_flag_recall"]),
        )

        gate = _evaluate_gate(
            hallucinated_fields=total_hallucinated,
            all_strict_exports_valid=all_strict_valid,
            flag_recall=combined_flag_recall,
            all_silent_by_default_pass=bool(fixture_result["all_silent_by_default_pass"]),
            all_readiness_checks_pass=bool(seeded_result["all_readiness_checks_pass"]),
        )
        report = {
            "mode": "fast",
            "fixtures": fixture_result,
            "seeded_demo_visits": seeded_result,
            "known_limitations": known_limitations,
            "gate": gate,
            "total_elapsed_ms": round((time.perf_counter() - t_start) * 1000.0, 2),
        }
        _print_fast_report(report)

    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(report, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"\nJSON report written to {args.json_out}")

    return 0 if report["gate"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
