"""A/B: run our eval visits (real photos + full transcript) through VisitPipeline once per
FACT_SOURCE mode and score the canonical facts against our expected.json.

Both modes get identical input: a minimal intake (postal code, scope, build year as the planner
enters it; building.year is therefore not scored), every photo with the slot the phone would send, and the whole transcript as one
transcript_chunk event. decision-1 adjudicates in both modes.

Expected values are translated to canonical keys/labels with the bridge's own mapping; items
whose value has no canonical counterpart are reported as unscorable, not counted.

Usage:  uv run python eval/ab_fact_source.py [--modes native,ai_layer] [--out ab_result.json]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

from app import config
from app.adapters.clickhouse_store import ClickHouseStore
from app.adapters.protocols import ClickHouseStoreProtocol
from app.contracts.d2_ingest import (
    D2EventEnvelope,
    SyncBatchRequest,
    TranscriptChunkPayload,
)
from app.contracts.ui_views import D1Intake
from app.pipeline import ai_layer_bridge as bridge
from app.pipeline.orchestrator import VisitPipeline

ROOT = Path(__file__).resolve().parent
VISITS = ("demo-lindenweg", "new-build-clean")
NOT_SCORED = {"building.year"}  # comes from the intake, not from extraction

# our expected flag text -> pattern over the pipeline's rule_code + title + detail
FLAG_PATTERNS = {
    "asbestos": r"asbest|TRGS519",
    "Meter cabinet on wooden": r"WOOD-BAKELITE|wood",
    "hot_water.tank_present": r"hot.?water|warmwasser",
    "Screw-in fuses": r"SCREW-FUSE|screw",
    "Missing required photo: hak_photo": r"HAK|house connection|hausanschluss",
    "Photo unusable": r"PHOTO-RETAKE|blur|unusable",
}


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


def _short_id(fact_id: str | None, limit: int = 16) -> str | None:
    if not fact_id:
        return None
    s = str(fact_id)
    return s if len(s) <= limit else s[:limit]


def _clip_quote(quote: str | None, limit: int = 60) -> str | None:
    if not quote:
        return None
    text = " ".join(str(quote).split())
    if not text:
        return None
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _extract_trace(targets: list[str], records: dict[str, Any]) -> dict[str, dict[str, Any]]:
    trace: dict[str, dict[str, Any]] = {}
    for ck in targets:
        rec = records.get(ck)
        if rec is None:
            trace[ck] = {
                "resolved_value": None,
                "status": "missing",
                "resolved_fact_id": None,
                "candidates": [],
            }
            continue
        resolved_fid = getattr(rec, "resolved_fact_id", None)
        cands = []
        for cand in getattr(rec, "candidates", []) or []:
            entry: dict[str, Any] = {
                "fact_id": _short_id(getattr(cand, "fact_id", None)) or "",
                "source_type": str(getattr(cand, "source_type", "")),
                "value": getattr(cand, "value", None),
                "confidence": round(float(getattr(cand, "confidence", 0.0)), 3),
                "won": resolved_fid is not None and getattr(cand, "fact_id", None) == resolved_fid,
            }
            clipped = _clip_quote(getattr(cand, "quote", None))
            if clipped:
                entry["quote"] = clipped
            cands.append(entry)
        trace[ck] = {
            "resolved_value": getattr(rec, "resolved_value", None),
            "status": str(getattr(rec, "status", "missing")),
            "resolved_fact_id": _short_id(resolved_fid),
            "candidates": cands,
        }
    return trace


def format_trace_lines(row: dict[str, Any], mode: str | None = None, indent: str = "      ") -> list[str]:
    trace = row.get("trace") or {}
    if not trace:
        return []
    prefix = f"[{mode}] " if mode else ""
    lines: list[str] = []
    for ck, info in trace.items():
        lines.append(
            f"{indent}{prefix}{ck}: resolved={info.get('resolved_value')!r} status={info.get('status', 'missing')}"
        )
        cands = info.get("candidates") or []
        if not cands:
            lines.append(f"{indent}  (no candidates)")
            continue
        for cand in cands:
            mark = "*" if cand.get("won") else " "
            conf = float(cand.get("confidence", 0.0))
            fid = _short_id(cand.get("fact_id")) or ""
            clipped = _clip_quote(cand.get("quote"))
            q_part = f' quote="{clipped}"' if clipped else ""
            lines.append(
                f"{indent}  {mark} {cand.get('source_type', '')} value={cand.get('value')!r} "
                f"conf={conf:.2f} id={fid}{q_part}"
            )
    return lines


def format_report(results: dict[str, dict[str, Any]], modes: list[str], visits: tuple[str, ...] = VISITS) -> str:
    out_lines: list[str] = []
    for v in visits:
        out_lines.append(f"\n== {v}")
        for m in modes:
            r = results[m][v]
            out_lines.append(
                f"  {m:9s} correct {r['correct']}/{r['scored']}  hallucinated {r['hallucinated']}  "
                f"flags {r['flag_recall']}  {r['elapsed_s']}s  raised {r['flags_raised']}"
            )
        if len(modes) == 2:
            a, b = (results[m][v]["rows"] for m in modes)
            for ra, rb in zip(a, b, strict=True):
                if ra["result"] != rb["result"]:
                    out_lines.append(
                        f"    differs {ra['key']}: {modes[0]}={ra['result']} {modes[1]}={rb['result']}"
                    )
                    for m, row in ((modes[0], ra), (modes[1], rb)):
                        if row["result"] not in ("ok", "unscorable"):
                            out_lines.extend(format_trace_lines(row, mode=m))
                elif ra["result"] not in ("ok", "unscorable"):
                    out_lines.append(
                        f"    {ra['result']} {ra['key']}: {modes[0]}={ra['result']} {modes[1]}={rb['result']}"
                    )
                    for m, row in ((modes[0], ra), (modes[1], rb)):
                        out_lines.extend(format_trace_lines(row, mode=m))
            fa, fb = (results[m][v]["flag_rows"] for m in modes)
            for x, y in zip(fa, fb, strict=True):
                if x["found"] != y["found"]:
                    out_lines.append(
                        f"    flag {x['expected']!r}: {modes[0]}={x['found']} {modes[1]}={y['found']}"
                    )
        else:
            for m in modes:
                for row in results[m][v]["rows"]:
                    if row["result"] not in ("ok", "unscorable"):
                        out_lines.append(f"    {row['result']} {row['key']} ({m})")
                        out_lines.extend(format_trace_lines(row, mode=m))
    return "\n".join(out_lines)


def _record_ab_eval_run(
    ch_store: ClickHouseStoreProtocol,
    *,
    suite_id: str,
    visit: str,
    visit_id: str,
    mode: str,
    result: dict[str, Any],
) -> bool:
    """Persist one A/B visit run to ClickHouse eval_runs via record_eval_run."""
    recorder = getattr(ch_store, "record_eval_run", None)
    if not callable(recorder):
        return False
    scored = int(result.get("scored") or 0)
    correct = int(result.get("correct") or 0)
    field_accuracy = round(correct / scored, 4) if scored > 0 else 1.0
    flag_rows = result.get("flag_rows") or []
    flag_recall = (
        round(sum(1 for f in flag_rows if f.get("found")) / len(flag_rows), 4)
        if flag_rows
        else 1.0
    )
    recorder(
        suite_id=suite_id,
        visit_id=visit_id,
        model_name=config.MODEL_DECISION,
        prompt_version=f"fact_source:{mode}",
        field_accuracy=field_accuracy,
        flag_recall=flag_recall,
        false_positives=0,
        hallucinated_fields=int(result.get("hallucinated") or 0),
        latency_ms=round(float(result.get("elapsed_s") or 0.0) * 1000.0),
        cost_usd=0.0,
        details_json=json.dumps(
            {
                "visit": visit,
                "fact_source": mode,
                "scored": scored,
                "correct": correct,
                "unscorable": int(result.get("unscorable") or 0),
                "flags_raised": list(result.get("flags_raised") or []),
            },
            ensure_ascii=False,
        ),
    )
    return True


def run_visit(
    visit: str,
    mode: str,
    visits_dir: Path = ROOT / "visits",
    *,
    ch_store: ClickHouseStoreProtocol | None = None,
    clickhouse_mode: str = "fallback_json",
    write_clickhouse: bool = False,
    suite_id: str = "ab-fact-source-v1",
) -> dict:
    vdir = visits_dir / visit
    expected = json.loads((vdir / "expected.json").read_text(encoding="utf-8"))
    transcript = json.loads((vdir / "transcript.json").read_text(encoding="utf-8"))
    os.environ["FACT_SOURCE"] = mode
    active_store = (
        ch_store
        if ch_store is not None
        else ClickHouseStore(force_mode=clickhouse_mode)  # type: ignore[arg-type]
    )
    with tempfile.TemporaryDirectory() as tmp:
        pipeline = VisitPipeline(
            ch_store=active_store, storage_dir=Path(tmp) / "visits"
        )
        started = time.perf_counter()
        view = pipeline.create_visit(
            D1Intake(
                postal_code="68159",
                construction_year=expected["items"]["building.year"]["value"],
                project_scope=["pv", "battery", "heat_pump"],
            )
        )
        vid = view.visit_id
        photo_items = [
            ((vdir / "photos" / name).read_bytes(), name, slot, f"{vid}:photo:{name}")
            for name, slot in expected["photos"].items()
        ]
        if hasattr(pipeline, "store_photos_batch"):
            pipeline.store_photos_batch(vid, photo_items)
        else:
            for data, name, slot, _idem in photo_items:
                # no defer: the pipeline skips photo analysis on deferred uploads (orchestrator._ai_photo_analysis)
                pipeline.store_photo(vid, data, name, hint_part_id=slot)
        transcript.setdefault("source", "external_stt")
        env = D2EventEnvelope(
            event_id=f"ab-{vid}-t1",
            visit_id=vid,
            idempotency_key=f"{vid}:transcript:1",
            client_seq=1,
            event_kind="transcript_chunk",
            payload=TranscriptChunkPayload.model_validate(transcript),
        )
        pipeline.sync_events(vid, SyncBatchRequest(visit_id=vid, events=[env]))
        out = pipeline.get_checklist_y(vid).model_dump(mode="json")
        records = pipeline._get_state(vid).fact_store.all_records()
        elapsed = time.perf_counter() - started
    scored = score(expected, out, elapsed, records=records)
    if write_clickhouse:
        _record_ab_eval_run(
            active_store,
            suite_id=suite_id,
            visit=visit,
            visit_id=vid,
            mode=mode,
            result=scored,
        )
    return scored


def score(expected: dict, view: dict, elapsed: float, records: dict[str, Any] | None = None) -> dict:
    facts = {f["canonical_key"]: f for f in view.get("canonical_facts", [])}
    rows: list[dict] = []
    for key, exp in expected["items"].items():
        if key not in bridge.KEY_MAP or key in NOT_SCORED:
            continue
        status = exp.get("status")
        targets = [ck for ck, _ in bridge.KEY_MAP[key]]
        row: dict[str, Any] = {"key": key, "expected": status, "targets": targets}
        if status == "filled" and "value" in exp:
            pairs = bridge.translate(key, exp["value"])
            if not pairs:
                row["result"] = "unscorable"
            else:
                got = {ck: facts.get(ck, {}).get("value") for ck, _ in pairs}
                ok = all(ck in facts and _matches(facts[ck].get("value"), cv) for ck, cv in pairs)
                row.update(result="ok" if ok else "wrong", want=dict(pairs), got=got)
        elif status == "filled":
            ok = any(facts.get(ck, {}).get("value") is not None for ck in targets)
            row["result"] = "ok" if ok else "wrong"
        elif status == "missing":
            filled = [ck for ck in targets if ck in facts and facts[ck].get("value") is not None and _non_prior(facts[ck])]
            row.update(result="hallucinated" if filled else "ok", got={ck: facts[ck]["value"] for ck in filled})
        elif status == "conflict":
            ok = any(facts.get(ck, {}).get("conflict_fact_ids") for ck in targets)
            row["result"] = "ok" if ok else "wrong"
        else:
            row["result"] = "unscorable"
        if records is not None and row["result"] not in ("ok", "unscorable"):
            row["trace"] = _extract_trace(targets, records)
        rows.append(row)

    flags = view.get("flags", [])
    text = [f"{f.get('rule_code', '')} {f.get('title', '')} {f.get('detail', '')}" for f in flags]
    flag_rows = []
    for ef in expected.get("flags", []):
        pat = FLAG_PATTERNS.get(ef["contains"], re.escape(ef["contains"]))
        flag_rows.append({"expected": ef["contains"], "found": any(re.search(pat, t, re.IGNORECASE) for t in text)})

    scored = [r for r in rows if r["result"] != "unscorable"]
    return {
        "elapsed_s": round(elapsed, 1),
        "scored": len(scored),
        "correct": sum(r["result"] == "ok" for r in scored),
        "hallucinated": sum(r["result"] == "hallucinated" for r in scored),
        "unscorable": len(rows) - len(scored),
        "flag_recall": f"{sum(f['found'] for f in flag_rows)}/{len(flag_rows)}",
        "flags_raised": sorted({f.get("rule_code", "") for f in flags}),
        "rows": rows,
        "flag_rows": flag_rows,
    }


def _build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    ap.add_argument("--modes", default="native,ai_layer")
    ap.add_argument("--out", default="ab_result.json")
    ap.add_argument("--visits-dir", type=Path, default=ROOT / "visits")
    ap.add_argument(
        "--write-clickhouse",
        action="store_true",
        help="Record A/B eval runs into ClickHouse eval_runs via record_eval_run().",
    )
    ap.add_argument(
        "--clickhouse-mode",
        default="fallback_json",
        choices=["cloud", "local", "fallback_json"],
        help="ClickHouse store backend tier (default: fallback_json).",
    )
    ap.add_argument(
        "--suite-id",
        default="ab-fact-source-v1",
        help="Suite identifier logged to ClickHouse eval_runs.",
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = _build_arg_parser()
    args = ap.parse_args(argv)
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    ch_store = (
        ClickHouseStore(force_mode=args.clickhouse_mode)
        if args.write_clickhouse
        else None
    )
    results = {
        m: {
            v: run_visit(
                v,
                m,
                args.visits_dir,
                ch_store=ch_store,
                clickhouse_mode=args.clickhouse_mode,
                write_clickhouse=args.write_clickhouse,
                suite_id=args.suite_id,
            )
            for v in VISITS
        }
        for m in modes
    }
    Path(args.out).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(format_report(results, modes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
