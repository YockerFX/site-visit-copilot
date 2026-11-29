"""Eval over our fictional test visits (eval/visits/<id>/: photos/, transcript.json, expected.json).

Each visit runs through VisitPipeline exactly like the phone would feed it (photos with their
capture slot, then the transcript as one chunk) and is scored against expected.json:

- field accuracy: scorable items whose status/value matches (canonical keys via ai_layer_bridge,
  photo slots via the photo_slot.* facts),
- flag recall: expected flags found among the raised flags,
- false positives: critical flags that match no expected high flag,
- invented answers: items expected missing/needs_human that got a non-prior value anyway.

Every run is written as one row to ClickHouse ``eval_runs`` (fallback JSON file when ClickHouse
is unavailable); GET /api/eval returns the latest one. Prints labels and counts, never transcripts.

Usage:
    uv run python eval/eval.py --fast          # MOCK_GEMINI=1, deterministic, offline
    uv run --env-file .env python eval/eval.py # live Gemini
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent
VISITS_DIR = ROOT / "visits"
NOT_SCORED = {"building.year"}  # comes from the intake, not from extraction
DEFAULT_SCOPE = ["pv", "battery", "heat_pump"]

# expected flag text -> regex over "rule_code title detail" of a raised flag
FLAG_PATTERNS: dict[str, str] = {
    "asbestos": r"asbest|TRGS519",
    "Meter cabinet on wooden": r"WOOD-BAKELITE|wood",
    "hot_water.tank_present": r"hot.?water|warmwasser",
    "Screw-in fuses": r"SCREW-FUSE|screw",
    "Photo unusable": r"PHOTO-RETAKE|blur|unusable|retake",
    "listed building": r"HERITAGE|DENKMAL|listed|heritage",
    "noise": r"TALAERM|TA.?L(ae|ä)rm|noise",
}
# "Missing required photo: <slot>" only matches MISSING-PHOTO flags whose text names the slot
MISSING_PHOTO_PATTERNS: dict[str, str] = {
    "hak_photo": r"house connection|hausanschluss|\bHAK\b",
    "meter_cabinet_open": r"meter cabinet",
    "heater_photo": r"current heating system",
    "heater_nameplate": r"nameplate",
    "hp_spot_photo": r"heat pump location outdoors|showing some of the surroundings",
    "house_front": r"house front|whole house|front of the house",
}
_MISSING_PREFIX = "Missing required photo: "


def _norm(v: Any) -> Any:
    if isinstance(v, list):
        return sorted(str(x).strip().lower() for x in v)
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return float(v)
    return str(v).strip().lower()


def _matches(actual: Any, expected: Any) -> bool:
    a, e = _norm(actual), _norm(expected)
    if isinstance(a, list) and not isinstance(e, list):
        return e in a
    return a == e


def _non_prior(fact: dict) -> bool:
    prov = fact.get("provenance") or []
    return bool(prov) and any(p.get("source_type") != "d3_prior" for p in prov)


def _flag_text(flag: dict) -> str:
    return f"{flag.get('rule_code') or ''} {flag.get('title') or ''} {flag.get('detail') or ''}"


def flag_found(expected_flag: dict, flags: list[dict]) -> bool:
    contains = str(expected_flag["contains"])
    if contains.startswith(_MISSING_PREFIX):
        slot = contains[len(_MISSING_PREFIX):].strip()
        pat = MISSING_PHOTO_PATTERNS.get(slot, re.escape(slot))
        return any(
            f.get("rule_code") == "MISSING-PHOTO" and re.search(pat, _flag_text(f), re.IGNORECASE)
            for f in flags
        )
    pat = FLAG_PATTERNS.get(contains, re.escape(contains))
    return any(re.search(pat, _flag_text(f), re.IGNORECASE) for f in flags)


def score_view(expected: dict, view: dict) -> dict[str, Any]:
    """Score one projected ChecklistYView (as JSON) against a visit's expected.json."""
    from app.pipeline import ai_layer_bridge as bridge

    facts = {f["canonical_key"]: f for f in view.get("canonical_facts", [])}
    flags = view.get("flags", [])
    retake_flagged = any(
        f.get("rule_code") == "PHOTO-RETAKE" or f.get("reason") == "retake_recommended" for f in flags
    )
    rows: list[dict[str, Any]] = []
    for key, exp in expected["items"].items():
        if key in NOT_SCORED:
            continue
        status = exp.get("status")
        row: dict[str, Any] = {"key": key, "expected": status}
        if key.startswith("photo."):
            slot = key.split(".", 1)[1]
            has_photo = bool((facts.get(f"photo_slot.{slot}") or {}).get("value"))
            if status == "filled":
                ok = has_photo
            elif status == "missing":
                ok = not has_photo
            elif status == "needs_human":
                ok = has_photo and retake_flagged
            else:
                ok = None
            row["result"] = "unscorable" if ok is None else ("ok" if ok else "wrong")
            row["got"] = "photo" if has_photo else "no photo"
            rows.append(row)
            continue
        if key not in bridge.KEY_MAP:
            row["result"] = "unscorable"
            rows.append(row)
            continue
        targets = [ck for ck, _ in bridge.KEY_MAP[key]]
        filled = {
            ck: facts[ck].get("value")
            for ck in targets
            if ck in facts and facts[ck].get("value") is not None and _non_prior(facts[ck])
        }
        if status == "filled" and "value" in exp:
            pairs = bridge.translate(key, exp["value"])
            if not pairs:
                row["result"] = "unscorable"
            else:
                ok = all(ck in facts and _matches(facts[ck].get("value"), cv) for ck, cv in pairs)
                row.update(
                    result="ok" if ok else "wrong",
                    want={ck: cv for ck, cv in pairs},
                    got={ck: facts.get(ck, {}).get("value") for ck, _ in pairs},
                )
        elif status == "filled":
            ok = any(facts.get(ck, {}).get("value") is not None for ck in targets)
            row["result"] = "ok" if ok else "wrong"
        elif status in ("missing", "needs_human"):
            row.update(result="invented" if filled else "ok", got=filled)
        elif status == "conflict":
            ok = any(facts.get(ck, {}).get("conflict_fact_ids") for ck in targets)
            row["result"] = "ok" if ok else "wrong"
        else:
            row["result"] = "unscorable"
        rows.append(row)

    flag_rows = [
        {"expected": ef["contains"], "level": ef.get("level"), "found": flag_found(ef, flags)}
        for ef in expected.get("flags", [])
    ]
    high_expected = [ef for ef in expected.get("flags", []) if ef.get("level") == "high"]
    false_positive_codes = sorted(
        {
            str(f.get("rule_code") or "")
            for f in flags
            if f.get("severity") == "critical" and not any(flag_found(ef, [f]) for ef in high_expected)
        }
    )
    false_positives = sum(
        1
        for f in flags
        if f.get("severity") == "critical" and not any(flag_found(ef, [f]) for ef in high_expected)
    )
    scored = [r for r in rows if r["result"] != "unscorable"]
    return {
        "scored": len(scored),
        "correct": sum(r["result"] == "ok" for r in scored),
        "invented": sum(r["result"] == "invented" for r in scored),
        "unscorable": len(rows) - len(scored),
        "filled_scored": sum(r["expected"] in ("filled", "conflict") for r in scored),
        "filled_correct": sum(r["expected"] in ("filled", "conflict") and r["result"] == "ok" for r in scored),
        "flags_expected": len(flag_rows),
        "flags_found": sum(f["found"] for f in flag_rows),
        "false_positives": false_positives,
        "false_positive_codes": false_positive_codes,
        "flags_raised": sorted({str(f.get("rule_code") or "") for f in flags}),
        "rows": rows,
        "flag_rows": flag_rows,
    }


def run_visit(vdir: Path) -> dict[str, Any]:
    from app.adapters.clickhouse_store import ClickHouseStore
    from app.contracts.d2_ingest import (
        D2EventEnvelope,
        SyncBatchRequest,
        TranscriptChunkPayload,
    )
    from app.contracts.ui_views import D1Intake
    from app.pipeline.orchestrator import VisitPipeline

    expected = json.loads((vdir / "expected.json").read_text(encoding="utf-8"))
    transcript = json.loads((vdir / "transcript.json").read_text(encoding="utf-8"))
    intake = expected.get("intake") or {}
    with tempfile.TemporaryDirectory(prefix="eval_visit_") as tmp:
        # the pipeline gets its own offline store: eval visits must not feed the live flywheel
        pipeline = VisitPipeline(
            ch_store=ClickHouseStore(force_mode="fallback_json"), storage_dir=Path(tmp) / "visits"
        )
        started = time.perf_counter()
        view = pipeline.create_visit(
            D1Intake(
                postal_code=str(intake.get("postal_code", "68159")),
                construction_year=expected["items"]["building.year"]["value"],
                project_scope=intake.get("project_scope", DEFAULT_SCOPE),
            )
        )
        vid = view.visit_id
        for name, slot in expected.get("photos", {}).items():
            data = (vdir / "photos" / name).read_bytes()
            pipeline.store_photo(vid, data, name, hint_part_id=slot)
        transcript.setdefault("source", "external_stt")
        env = D2EventEnvelope(
            event_id=f"eval-{vid}-t1",
            visit_id=vid,
            idempotency_key=f"{vid}:transcript:1",
            client_seq=1,
            event_kind="transcript_chunk",
            payload=TranscriptChunkPayload.model_validate(transcript),
        )
        pipeline.sync_events(vid, SyncBatchRequest(visit_id=vid, events=[env]))
        out = pipeline.get_checklist_y(vid).model_dump(mode="json")
        elapsed = time.perf_counter() - started
    result = score_view(expected, out)
    result.update(
        visit=vdir.name,
        elapsed_s=round(elapsed, 2),
        known_failures=list(expected.get("known_failures", [])),
    )
    return result


def totals(results: list[dict[str, Any]]) -> dict[str, Any]:
    scored = sum(r["scored"] for r in results)
    correct = sum(r["correct"] for r in results)
    fl_exp = sum(r["flags_expected"] for r in results)
    fl_found = sum(r["flags_found"] for r in results)
    return {
        "visits": len(results),
        "scored": scored,
        "correct": correct,
        "field_accuracy": round(correct / scored, 4) if scored else 0.0,
        "flags_expected": fl_exp,
        "flags_found": fl_found,
        "flag_recall": round(fl_found / fl_exp, 4) if fl_exp else 1.0,
        "false_positives": sum(r["false_positives"] for r in results),
        "invented_answers": sum(r["invented"] for r in results),
        "unscorable": sum(r["unscorable"] for r in results),
        "filled_scored": sum(r["filled_scored"] for r in results),
        "filled_correct": sum(r["filled_correct"] for r in results),
        "elapsed_s": round(sum(r["elapsed_s"] for r in results), 2),
    }


def _short(v: Any) -> str:
    s = json.dumps(v, ensure_ascii=False, default=str)
    return s if len(s) <= 70 else s[:67] + "..."


def format_report(results: list[dict[str, Any]], tot: dict[str, Any], mode: str) -> str:
    lines = [f"eval mode={mode}  visits={tot['visits']}", ""]
    head = f"{'visit':18s} {'fields':>7s} {'acc':>6s} {'flags':>6s} {'FP':>3s} {'invented':>8s} {'unscored':>8s} {'s':>6s}"
    lines += [head, "-" * len(head)]
    for r in results:
        acc = r["correct"] / r["scored"] if r["scored"] else 0.0
        lines.append(
            f"{r['visit']:18s} {r['correct']:>3d}/{r['scored']:<3d} {acc:>6.0%} "
            f"{r['flags_found']:>2d}/{r['flags_expected']:<3d} {r['false_positives']:>3d} "
            f"{r['invented']:>8d} {r['unscorable']:>8d} {r['elapsed_s']:>6.1f}"
        )
    lines.append("-" * len(head))
    lines.append(
        f"{'TOTAL':18s} {tot['correct']:>3d}/{tot['scored']:<3d} {tot['field_accuracy']:>6.0%} "
        f"{tot['flags_found']:>2d}/{tot['flags_expected']:<3d} {tot['false_positives']:>3d} "
        f"{tot['invented_answers']:>8d} {tot['unscorable']:>8d} {tot['elapsed_s']:>6.1f}"
    )
    lines.append(
        f"field_accuracy={tot['field_accuracy']:.4f} flag_recall={tot['flag_recall']:.4f} "
        f"false_positives={tot['false_positives']} invented_answers={tot['invented_answers']}"
    )
    lines.append(
        f"of which expected filled/conflict: {tot['filled_correct']}/{tot['filled_scored']} correct; "
        f"expected empty (missing/needs_human): {tot['correct'] - tot['filled_correct']}/"
        f"{tot['scored'] - tot['filled_scored']} correct"
    )
    if mode != "live":
        lines.append(
            "note: no Gemini in this mode (no photo triage, no LLM extraction); only the offline "
            "transcript parser, rules and D3 priors run, so empty items score well and filled items poorly"
        )
    lines += ["", "Misses this run (expected vs got):"]
    for r in results:
        misses = [row for row in r["rows"] if row["result"] not in ("ok", "unscorable")]
        flag_misses = [f for f in r["flag_rows"] if not f["found"]]
        if not misses and not flag_misses and not r["false_positive_codes"]:
            continue
        lines.append(f"  {r['visit']}")
        for row in misses:
            want = row.get("want", row["expected"])
            lines.append(f"    {row['result']:8s} {row['key']}: want {_short(want)} got {_short(row.get('got'))}")
        for f in flag_misses:
            lines.append(f"    no flag  [{f['level']}] {f['expected']}")
        if r["false_positive_codes"]:
            lines.append(f"    false positive critical flags: {', '.join(r['false_positive_codes'])}")
    lines += ["", "Known failures (documented in each expected.json):"]
    for r in results:
        for kf in r["known_failures"]:
            lines.append(f"  {r['visit']}: {kf}")
    return "\n".join(lines)


def build_run_record(results: list[dict[str, Any]], tot: dict[str, Any], mode: str, model_name: str) -> dict[str, Any]:
    from app.adapters.clickhouse_store import DEFAULT_EVAL_SUITE_ID

    return {
        "run_id": f"evrun-{uuid.uuid4().hex[:12]}",
        "suite_id": DEFAULT_EVAL_SUITE_ID,
        "created_at": datetime.now(UTC).isoformat(),
        "visits": [r["visit"] for r in results],
        "mode": mode,
        "model_name": model_name,
        "field_accuracy": tot["field_accuracy"],
        "flag_recall": tot["flag_recall"],
        "false_positives": tot["false_positives"],
        "invented_answers": tot["invented_answers"],
        "latency_ms": round(tot["elapsed_s"] * 1000),
        "details": {
            "totals": tot,
            "per_visit": [
                {
                    "visit": r["visit"],
                    "correct": r["correct"],
                    "scored": r["scored"],
                    "flags_found": r["flags_found"],
                    "flags_expected": r["flags_expected"],
                    "false_positives": r["false_positives"],
                    "invented": r["invented"],
                    "misses": [row["key"] for row in r["rows"] if row["result"] not in ("ok", "unscorable")],
                    "known_failures": len(r["known_failures"]),
                }
                for r in results
            ],
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--fast", action="store_true", help="MOCK_GEMINI=1: deterministic, no network to Gemini")
    ap.add_argument("--visits-dir", type=Path, default=VISITS_DIR)
    ap.add_argument("--no-store", action="store_true", help="do not write the run to ClickHouse/fallback")
    ap.add_argument("--json-out", type=Path, default=None)
    args = ap.parse_args(argv)

    if args.fast:
        os.environ["MOCK_GEMINI"] = "1"
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from app import config
    from app.adapters.clickhouse_store import ClickHouseStore

    mock = os.environ.get("MOCK_GEMINI", "1" if config.MOCK_GEMINI else "0").strip() == "1"
    mode = "fast" if args.fast else ("mock" if mock else "live")
    model_name = "mock" if mock else config.MODEL_FAST

    visit_dirs = sorted(d for d in args.visits_dir.iterdir() if (d / "expected.json").is_file())
    results = [run_visit(d) for d in visit_dirs]
    tot = totals(results)
    print(format_report(results, tot, mode))

    record = build_run_record(results, tot, mode, model_name)
    if args.json_out is not None:
        args.json_out.write_text(json.dumps({"run": record, "visits": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    if not args.no_store:
        stored = ClickHouseStore().record_eval_run(record)
        print(f"\nrun {record['run_id']} stored: source={stored['source']}")
    return 0 if results else 1


if __name__ == "__main__":
    raise SystemExit(main())
