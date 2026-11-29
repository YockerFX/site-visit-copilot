"""Shared helpers for the eval scripts (eval.py, ab_fact_source.py): value matching and one
pipeline run per test visit, fed the way the phone feeds it."""

from __future__ import annotations

import json
import tempfile
import time
from pathlib import Path
from typing import Any

NOT_SCORED = {"building.year"}  # comes from the intake, not from extraction
DEFAULT_POSTAL_CODE = "68159"
DEFAULT_SCOPE = ["pv", "battery", "heat_pump"]


def norm(v: Any) -> Any:
    if isinstance(v, list):
        return sorted(str(x).strip().lower() for x in v)
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return float(v)
    return str(v).strip().lower()


def matches(actual: Any, expected: Any) -> bool:
    a, e = norm(actual), norm(expected)
    if isinstance(a, list) and not isinstance(e, list):
        return e in a
    return a == e


def non_prior(fact: dict) -> bool:
    """True when at least one provenance entry is real evidence, not only a D3 prior."""
    prov = fact.get("provenance") or []
    return bool(prov) and any(p.get("source_type") != "d3_prior" for p in prov)


def load_visit(vdir: Path) -> tuple[dict, dict]:
    """Return (expected.json, transcript.json) of one test visit."""
    expected = json.loads((vdir / "expected.json").read_text(encoding="utf-8"))
    transcript = json.loads((vdir / "transcript.json").read_text(encoding="utf-8"))
    return expected, transcript


def run_through_pipeline(
    vdir: Path,
    expected: dict,
    transcript: dict,
    *,
    postal_code: str,
    project_scope: list[str],
    event_prefix: str,
) -> tuple[dict, dict[str, Any], float]:
    """Run one visit through VisitPipeline: every photo with its capture slot, then the whole
    transcript as one transcript_chunk event.

    Returns (projected ChecklistYView as JSON, canonical fact records, elapsed seconds).
    """
    from app.adapters.clickhouse_store import ClickHouseStore
    from app.contracts.d2_ingest import (
        D2EventEnvelope,
        SyncBatchRequest,
        TranscriptChunkPayload,
    )
    from app.contracts.ui_views import D1Intake
    from app.pipeline.orchestrator import VisitPipeline

    with tempfile.TemporaryDirectory(prefix="eval_visit_") as tmp:
        # the pipeline gets its own offline store: eval visits must not feed the live flywheel
        pipeline = VisitPipeline(
            ch_store=ClickHouseStore(force_mode="fallback_json"), storage_dir=Path(tmp) / "visits"
        )
        started = time.perf_counter()
        view = pipeline.create_visit(
            D1Intake(
                postal_code=postal_code,
                construction_year=expected["items"]["building.year"]["value"],
                project_scope=project_scope,
            )
        )
        vid = view.visit_id
        for name, slot in expected.get("photos", {}).items():
            data = (vdir / "photos" / name).read_bytes()
            # no defer: the pipeline skips photo analysis on deferred uploads (orchestrator._ai_photo_analysis)
            pipeline.store_photo(vid, data, name, hint_part_id=slot)
        transcript.setdefault("source", "external_stt")
        env = D2EventEnvelope(
            event_id=f"{event_prefix}-{vid}-t1",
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
    return out, records, elapsed
