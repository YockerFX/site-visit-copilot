"""Idempotent local demo dataset seeder backed by data_seed/demo_visits.json.

Seeds realistic fictional visits spanning the current week (with real photos from
eval/visits/, transcripts, grounded evidence, and deterministic flags) into
VisitPipeline + SQLite without making paid LLM calls at server startup.
"""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.contracts.common import SyncState
from app.contracts.d2_ingest import (
    D2EventEnvelope,
    SyncBatchRequest,
    TranscriptChunkPayload,
    TranscriptSegmentIn,
    VisionObservationPayload,
)
from app.contracts.ui_views import D1Intake
from app.pipeline.orchestrator import REPO_ROOT, VisitPipeline

log = logging.getLogger("app.seed")

DEMO_VISIT_ID = "demo-lindenweg"
DEFAULT_SEED_MANIFEST = REPO_ROOT / "data_seed" / "demo_visits.json"


def _infer_speaker_role(speaker: str) -> str:
    low = speaker.strip().lower()
    if low in {"speaker 1", "consultant", "berater", "uwe"}:
        return "consultant"
    if low in {"speaker 2", "speaker 3", "homeowner", "kunde", "eigentuemer"}:
        return "homeowner"
    return "unknown"


def _build_transcript_envelope(visit_id: str, transcript_path: Path) -> D2EventEnvelope | None:
    if not transcript_path.is_file():
        return None
    raw = json.loads(transcript_path.read_text(encoding="utf-8"))
    raw_segments = raw.get("segments") or []
    segments: list[TranscriptSegmentIn] = []
    for idx, seg in enumerate(raw_segments):
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        speaker = str(seg.get("speaker") or "Speaker 1")
        t_sec = seg.get("timeSeconds", seg.get("time_seconds", 0.0))
        segments.append(
            TranscriptSegmentIn(
                segment_index=idx,
                time_seconds=float(t_sec) if isinstance(t_sec, (int, float)) else 0.0,
                speaker=speaker,
                speaker_role=_infer_speaker_role(speaker),  # type: ignore[arg-type]
                text=text,
            )
        )
    if not segments:
        return None
    return D2EventEnvelope(
        event_id=f"seed-transcript-{visit_id}",
        visit_id=visit_id,
        idempotency_key=f"seed:{visit_id}:transcript:v1",
        client_seq=1,
        sync_state=SyncState.SYNCED,
        event_kind="transcript_chunk",
        payload=TranscriptChunkPayload(
            meeting_name=str(raw.get("meetingName") or f"Site Visit {visit_id}"),
            source="reonic_transcript",
            is_final=True,
            segments=segments,
        ),
    )


def seed_demo_visits(
    pipeline: VisitPipeline,
    *,
    manifest_path: Path = DEFAULT_SEED_MANIFEST,
    anchor_date: date | None = None,
) -> list[str]:
    """Idempotently seed all demo visits from ``data_seed/demo_visits.json``.

    Returns the list of newly created visit IDs (empty if all already exist).
    """
    if not manifest_path.is_file():
        log.warning("Seed manifest not found at %s.", manifest_path)
        return []

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base_day = anchor_date or date.today()
    created_ids: list[str] = []

    for entry in manifest.get("visits") or []:
        visit_id = str(entry["visit_id"])
        if pipeline.has_visit(visit_id):
            continue

        offset = int(entry.get("today_offset_days", 0))
        scheduled_day = (base_day + timedelta(days=offset)).isoformat()
        intake_raw: dict[str, Any] = dict(entry["intake"])
        intake_raw.setdefault("scheduled_date", scheduled_day)
        intake = D1Intake.model_validate(intake_raw)

        pipeline.create_visit(intake, visit_id=visit_id)
        created_ids.append(visit_id)

        envelopes: list[D2EventEnvelope] = []
        seq = 0

        for photo_spec in entry.get("photos") or []:
            rel_path = str(photo_spec["path"])
            full_path = (REPO_ROOT / rel_path).resolve()
            if not full_path.is_file():
                continue
            hint_part_id = photo_spec.get("hint_part_id")
            stored, _ = pipeline.store_photo(
                visit_id,
                data=full_path.read_bytes(),
                filename=full_path.name,
                hint_part_id=hint_part_id,
                idempotency_key=f"seed:{visit_id}:photo:{full_path.name}",
                defer_recompute=True,
            )
            # Seed observations are grounded server-side fixtures so startup needs zero paid LLM calls.
            seq += 1
            envelopes.append(
                D2EventEnvelope(
                    event_id=f"seed-vis-{stored.photo_id}",
                    visit_id=visit_id,
                    idempotency_key=f"seed:{visit_id}:vision:{full_path.name}",
                    client_seq=seq,
                    sync_state=SyncState.SYNCED,
                    event_kind="vision_observation",
                    payload=VisionObservationPayload(
                        photo_id=stored.photo_id,
                        model_used="seed-grounded-v1",
                        detected_slot_part_ids=list(photo_spec.get("detected_slot_part_ids") or []),
                        extracted_facts=dict(photo_spec.get("extracted_facts") or {}),
                        quality_scores=dict(photo_spec.get("quality_scores") or {}),
                        hazards_detected=list(photo_spec.get("hazards_detected") or []),
                        door_closed_detected=bool(photo_spec.get("door_closed_detected", False)),
                        retake_recommended=bool(photo_spec.get("retake_recommended", False)),
                        confidence=float(photo_spec.get("confidence", 0.90)),
                    ),
                )
            )

        transcript_rel = entry.get("transcript_path")
        if transcript_rel:
            t_env = _build_transcript_envelope(visit_id, (REPO_ROOT / str(transcript_rel)).resolve())
            if t_env is not None:
                seq += 1
                envelopes.append(t_env.model_copy(update={"client_seq": seq}))

        if envelopes:
            # Clear deferred markers for seeded photos since their observations are synced immediately.
            with pipeline._lock:
                st = pipeline._get_state(visit_id)
                st.deferred_photo_ids.clear()
            # Run deterministic D2 regex + rules + projection cleanly without paid LLM calls.
            saved_ai = pipeline.ai_call
            try:
                pipeline.ai_call = None
                orig_source = None
                import os

                orig_mock = os.environ.get("MOCK_GEMINI")
                os.environ["MOCK_GEMINI"] = "1"
                try:
                    pipeline.sync_events(
                        visit_id,
                        SyncBatchRequest(events=envelopes, defer_recompute=False),
                    )
                finally:
                    if orig_mock is None:
                        os.environ.pop("MOCK_GEMINI", None)
                    else:
                        os.environ["MOCK_GEMINI"] = orig_mock
                    _ = orig_source
            finally:
                pipeline.ai_call = saved_ai

        if entry.get("mark_submitted"):
            pipeline.submit_visit(visit_id, submission_completeness="complete")

    return created_ids


def main() -> None:
    """CLI entrypoint: ``uv run python -m app.seed``."""
    pipeline = VisitPipeline()
    created = seed_demo_visits(pipeline)
    print(f"Seeded {len(created)} new demo visit(s): {created}")
    print(f"Total visits in local SQLite DB: {len(pipeline.list_visits())}")


if __name__ == "__main__":
    main()
