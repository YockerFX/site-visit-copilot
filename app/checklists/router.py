"""FastAPI router for modular checklists: template delivery, extension & transcript auto-fill.

Designed for two consumers:
- iOS app / backoffice: fetch templates (full or per-block), extend blocks/items, create visits,
  read live state, manually override items, and export strict Reonic UUID payloads.
- Voice / Transcript pipeline: push transcript text, Gradium segments, or raw audio voice notes
  to automatically fill grounded checklist answers.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile

from app.accounts import Principal, server_actor
from app.auth import get_principal
from app.checklists.autofill import autofill_checklist_from_transcript
from app.checklists.models import (
    AddBlockRequest,
    AddItemRequest,
    AddSegmentRequest,
    AutofillResponse,
    AutofillTranscriptRequest,
    ChecklistTemplate,
    ChecklistVisit,
    CreateTemplateRequest,
    CreateVisitRequest,
    ItemUpdateRequest,
    ReonicStrictExport,
    TemplateSummary,
    TranscriptSegmentIn,
    VisitListEntry,
    VoiceNoteAutofillResponse,
)
from app.checklists.registry import ChecklistRegistry
from app.clients.gradium import build_copilot_reply, transcribe_audio
from app.security import require_api_token
from app.voice import read_validated_audio_upload

log = logging.getLogger("checklists.router")

router = APIRouter(
    prefix="/api/checklists",
    tags=["checklists"],
    dependencies=[Depends(require_api_token)],
)

_registry: ChecklistRegistry | None = None


def get_registry() -> ChecklistRegistry:
    global _registry
    if _registry is None:
        _registry = ChecklistRegistry()
    return _registry


def set_registry(registry: ChecklistRegistry | None) -> None:
    """Override registry singleton (used in tests or custom startup)."""
    global _registry
    _registry = registry


# ---- Template Delivery & Modular Extension ----


@router.get("/templates", response_model=list[TemplateSummary])
def list_templates() -> list[TemplateSummary]:
    """List all available modular checklist templates."""
    return get_registry().list_templates()


@router.get("/templates/{template_id}", response_model=ChecklistTemplate)
def get_template(
    template_id: str,
    blocks: Annotated[
        str | None,
        Query(description="Optional comma-separated block names to include (e.g. 'PV,Heat pump')"),
    ] = None,
) -> ChecklistTemplate:
    """Fetch a checklist template in full or filtered to specific blocks.

    Use `template_id="default"` to always get the primary Reonic offer checklist.
    """
    block_list = [b.strip() for b in blocks.split(",") if b.strip()] if blocks else None
    try:
        return get_registry().get_template(template_id, blocks=block_list)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/templates", response_model=ChecklistTemplate, status_code=201)
def create_template(body: CreateTemplateRequest) -> ChecklistTemplate:
    """Register a new modular checklist template JSON."""
    try:
        return get_registry().create_template(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/templates/{template_id}/blocks", response_model=ChecklistTemplate, status_code=201)
def add_template_block(template_id: str, body: AddBlockRequest) -> ChecklistTemplate:
    """Extend a checklist template by appending a new block (e.g. Wallbox / Battery)."""
    try:
        return get_registry().add_block(template_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/templates/{template_id}/blocks/{block_index}/segments",
    response_model=ChecklistTemplate,
    status_code=201,
)
def add_template_segment(
    template_id: str,
    block_index: int,
    body: AddSegmentRequest,
) -> ChecklistTemplate:
    """Append a new segment to an existing block in a template."""
    try:
        return get_registry().add_segment(template_id, block_index, body)
    except (ValueError, IndexError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/templates/{template_id}/blocks/{block_index}/segments/{segment_index}/items",
    response_model=ChecklistTemplate,
    status_code=201,
)
def add_template_item(
    template_id: str,
    block_index: int,
    segment_index: int,
    body: AddItemRequest,
) -> ChecklistTemplate:
    """Append a new question/slot item to an existing segment (immediately auto-fillable)."""
    try:
        return get_registry().add_item(template_id, block_index, segment_index, body)
    except (ValueError, IndexError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ---- Visit Instances & Automatic Transcript Filling ----


@router.post("/visits", response_model=ChecklistVisit, status_code=201)
def create_visit(body: CreateVisitRequest) -> ChecklistVisit:
    """Create a live visit checklist instance from a template (optional block subset)."""
    try:
        return get_registry().create_visit(
            visit_id=body.visit_id,
            template_id=body.template_id,
            blocks=body.blocks,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/visits", response_model=list[VisitListEntry])
def list_visits() -> list[VisitListEntry]:
    """List all persisted visit checklists with completion stats."""
    return get_registry().list_visits()


@router.get("/visits/{visit_id}", response_model=ChecklistVisit)
def get_visit(visit_id: str) -> ChecklistVisit:
    """Fetch the full checklist state, answers, evidence, and flags for a visit."""
    try:
        return get_registry().get_visit(visit_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/visits/{visit_id}/autofill-transcript", response_model=AutofillResponse)
def autofill_from_transcript(visit_id: str, body: AutofillTranscriptRequest) -> AutofillResponse:
    """Automatically fill checklist items from transcript text or Gradium segments."""
    try:
        return autofill_checklist_from_transcript(
            get_registry(),
            visit_id,
            transcript_text=body.transcript_text,
            segments=body.segments,
            speaker=body.speaker,
            block_names=body.block_names,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/visits/{visit_id}/voice-note", response_model=VoiceNoteAutofillResponse)
async def voice_note_to_checklist(
    visit_id: str,
    audio: Annotated[UploadFile, File(...)],
    language: Annotated[str, Form()] = "de",
    speaker: Annotated[str, Form()] = "consultant",
    sample_rate: Annotated[int, Form()] = 24_000,
) -> VoiceNoteAutofillResponse:
    """Upload a voice note (.wav/.pcm) -> Gradium STT -> automatic grounded checklist fill."""
    try:
        # Fail fast if visit does not exist before calling external STT.
        get_registry().get_visit(visit_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    payload = await read_validated_audio_upload(audio)

    try:
        stt = await transcribe_audio(
            payload,
            language=language,
            speaker=speaker,
            sample_rate=sample_rate,
            trim_silence=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        log.error("voice-note stt failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail="Voice transcription service unavailable.") from exc

    # Collapse Gradium word-level timestamps into one clean utterance segment so
    # quote grounding and Gemini prompts stay fast and accurate.
    if stt.text.strip():
        start_s = stt.segments[0].start_s if stt.segments else 0.0
        stop_s = stt.segments[-1].stop_s if stt.segments else None
        segs = [
            TranscriptSegmentIn(
                segment=0,
                speaker=speaker,
                start_s=start_s,
                stop_s=stop_s,
                text=stt.text.strip(),
            )
        ]
    else:
        segs = []

    autofill = await asyncio.to_thread(
        autofill_checklist_from_transcript,
        get_registry(),
        visit_id,
        transcript_text=stt.text if not segs else None,
        segments=segs,
        speaker=speaker,
    )
    missing_photos = [
        st.title
        for st in autofill.visit.items.values()
        if st.item_type == "Image" and st.required and st.status == "missing"
    ][:2]
    reply = build_copilot_reply(
        stt.text,
        autofill.missing_required_titles[:3],
        updated_count=len(autofill.updated_item_ids),
        missing_photo_slots=missing_photos,
        language=language,
    )
    return VoiceNoteAutofillResponse(
        transcript_text=stt.text,
        segments=segs,
        voice_engine=stt.engine,
        residency=stt.residency,
        autofill=autofill,
        copilot_reply=reply,
    )


@router.patch("/visits/{visit_id}/items/{item_id}", response_model=ChecklistVisit)
def patch_visit_item(
    visit_id: str,
    item_id: str,
    body: ItemUpdateRequest,
    principal: Annotated[Principal, Depends(get_principal)],
) -> ChecklistVisit:
    """Manual edit/override from the iOS app or backoffice (locks item against AI overwrites)."""
    actor, actor_user = server_actor(principal, body.actor)
    body = body.model_copy(update={"actor": actor, "actor_user": actor_user})
    try:
        return get_registry().update_item(visit_id, item_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/visits/{visit_id}/export/reonic", response_model=ReonicStrictExport)
def export_visit_reonic(visit_id: str) -> ReonicStrictExport:
    """Export strict zero-leakage Reonic UUID answers for a visit."""
    try:
        return get_registry().export_reonic_strict(visit_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
