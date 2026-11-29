"""Thin FastAPI router (11 MVP Core + 4 Bonus routes) and SSE streaming for Reonic Site Visit Copilot."""

from __future__ import annotations

import asyncio
import functools
import logging
import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

import anyio
from fastapi import (
    APIRouter,
    Body,
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from app import config, security
from app.adapters.visit_store import SAFE_VISIT_ID_RE as VISIT_STORE_SAFE_ID_RE
from app.adapters.visit_store import VisitEvent
from app.contracts.d2_ingest import (
    CopilotFeedView,
    PhotoCapturePayload,
    SyncBatchRequest,
    SyncPackResponse,
)
from app.contracts.reonic_schema import Checklist
from app.contracts.ui_views import (
    ApiErrorResponse,
    ChecklistYView,
    CompiledDecisionBatch,
    D1Intake,
    FlagPatchRequest,
    FlagView,
    ItemPatchRequest,
    ItemView,
    ProcessVisitResponse,
    ReonicStrictExport,
    SSEEventPayload,
    VisitReadinessReport,
    VisitSummaryView,
)
from app.pipeline.orchestrator import (
    FlagNotFoundError,
    ItemNotFoundError,
    PhotoNotFoundError,
    RevisionConflictError,
    UnsupportedMediaTypeError,
    ValidationDomainError,
    VisitNotFoundError,
    VisitPipeline,
)
from app.security import require_api_token

router = APIRouter(prefix="/api", tags=["site-visit-copilot"])

logger = logging.getLogger(__name__)

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_RESERVED_CHECKLIST_IDS = frozenset({"reonic_h360_offer_en"})
_MAX_CHECKLIST_BLOCKS = 100
_MAX_CHECKLIST_ITEMS = 1000
_MAX_CHECKLIST_PARTS = 5000
_SAFE_CHECKLIST_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
_UPLOAD_CHUNK_BYTES = 64 * 1024
_DEFAULT_MAX_UPLOAD_MB = 15.0
_DEFAULT_MAX_PHOTOS_PER_VISIT = 60


def _max_upload_bytes() -> int:
    return security.max_upload_bytes()

def _max_photos_per_visit() -> int:
    raw = os.environ.get("MAX_PHOTOS_PER_VISIT", "").strip()
    if raw:
        try:
            limit = int(raw)
            if limit > 0:
                return limit
        except ValueError:
            pass
    return _DEFAULT_MAX_PHOTOS_PER_VISIT


async def _read_upload_bounded(file: UploadFile, max_bytes: int) -> bytes:
    """Read an uploaded file in chunks and abort with 413 as soon as max_bytes is exceeded."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail={
                    "error_code": "PAYLOAD_TOO_LARGE",
                    "message": "Uploaded file exceeds maximum allowed size.",
                },
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _request_id(request: Request) -> str | None:
    return request.headers.get("X-Request-Id") or getattr(request.state, "request_id", None)


def _error_json(
    status_code: int,
    error_code: str,
    message: str,
    *,
    detail: dict[str, Any] | None = None,
    request_id: str | None = None,
) -> JSONResponse:
    body = ApiErrorResponse(
        error_code=error_code,
        message=message,
        detail=detail,
        request_id=request_id,
    )
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))


def _is_mock_gemini() -> bool:
    raw = os.environ.get("MOCK_GEMINI")
    if raw is not None:
        return raw.strip() == "1"
    return config.MOCK_GEMINI


def _sanitize_disposition_filename(filename: str) -> str:
    basename = Path(filename or "attachment").name
    cleaned = _SAFE_FILENAME_RE.sub("_", basename).strip("._")
    return cleaned or "attachment"


def _format_sse_frame(event_id: str, payload: SSEEventPayload) -> str:
    data = payload.model_dump_json()
    return f"event: {payload.event_type}\nid: {event_id}\ndata: {data}\n\n"


class BackofficeItemPatchCompat(BaseModel):
    """Lightweight compatibility payload emitted by backoffice/src/lib/api.ts."""

    value: str | list[str] | None = None
    resolved_by: str = Field(default="user", max_length=128)


class BatchCreateVisitsRequest(BaseModel):
    """Wave 3 batch visit intake payload (up to 50 visits per batch)."""

    visits: list[D1Intake] = Field(min_length=1, max_length=50)


class IOSSyncAnswerIn(BaseModel):
    client_id: str | None = Field(default=None, max_length=128)
    slot_id: str | None = Field(default=None, max_length=128)
    item_id: str | None = Field(default=None, max_length=128)
    value: Any = None
    captured_at: str | None = Field(default=None, max_length=64)


class IOSSyncPhotoIn(BaseModel):
    client_id: str = Field(min_length=1, max_length=128)
    slot_id: str | None = Field(default=None, max_length=128)
    quality_ok: bool = True
    local_ocr_text: str | None = Field(default=None, max_length=4000)


class IOSSyncAudioIn(BaseModel):
    client_id: str = Field(min_length=1, max_length=128)
    transcript: str | None = Field(default=None, max_length=12_000)
    duration_s: float | None = Field(default=None, ge=0.0, le=3600.0)


class IOSSyncDraftFactIn(BaseModel):
    key: str = Field(min_length=1, max_length=128)
    value: Any = None
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    source_photo_id: str | None = Field(default=None, max_length=128)


class IOSSyncBatchIn(BaseModel):
    """Native iOS SyncBatchDTO compatibility payload."""

    client_batch_id: str = Field(min_length=1, max_length=128)
    # Bounded: every audio note and draft fact can trigger a paid model call downstream.
    answers: list[IOSSyncAnswerIn] = Field(default_factory=list, max_length=500)
    photos: list[IOSSyncPhotoIn] = Field(default_factory=list, max_length=100)
    audio: list[IOSSyncAudioIn] = Field(default_factory=list, max_length=50)
    draft_facts: list[IOSSyncDraftFactIn] = Field(default_factory=list, max_length=500)


class IOSSubmitVisitIn(BaseModel):
    """Native iOS visit completion / Force Pass field exception payload."""

    submission_completeness: str = Field(default="complete", pattern=r"^(complete|exception)$")
    exception_reason: str | None = Field(default=None, max_length=120)
    exception_note: str | None = Field(default=None, max_length=2000)
    overridden_issue_ids: list[str] = Field(default_factory=list, max_length=200)


@asynccontextmanager
async def _per_visit_lock(pipeline: VisitPipeline, visit_id: str) -> AsyncIterator[None]:
    """Serialize concurrent async mutations for a visit_id via VisitStore's loop-scoped lock."""
    if VISIT_STORE_SAFE_ID_RE.fullmatch(visit_id):
        async with pipeline.visit_store.visit_lock(visit_id):
            yield
    else:
        yield


def get_pipeline(request: Request) -> VisitPipeline:
    """Resolve the active VisitPipeline instance stored on app.state."""
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        pipeline = VisitPipeline()
        request.app.state.pipeline = pipeline
    return pipeline


PipelineDep = Annotated[VisitPipeline, Depends(get_pipeline)]


def register_exception_handlers(app: FastAPI) -> None:
    """Attach uniform ApiErrorResponse handlers for all pipeline and validation errors."""

    @app.exception_handler(VisitNotFoundError)
    async def handle_visit_not_found(request: Request, exc: VisitNotFoundError) -> JSONResponse:
        return _error_json(
            404,
            "VISIT_NOT_FOUND",
            str(exc) or f"Visit {exc.visit_id!r} was not found.",
            detail={"visit_id": exc.visit_id},
            request_id=_request_id(request),
        )

    @app.exception_handler(ItemNotFoundError)
    async def handle_item_not_found(request: Request, exc: ItemNotFoundError) -> JSONResponse:
        return _error_json(
            404,
            "ITEM_NOT_FOUND",
            str(exc) or f"Item {exc.item_id!r} was not found in visit {exc.visit_id!r}.",
            detail={"visit_id": exc.visit_id, "item_id": exc.item_id},
            request_id=_request_id(request),
        )

    @app.exception_handler(FlagNotFoundError)
    async def handle_flag_not_found(request: Request, exc: FlagNotFoundError) -> JSONResponse:
        return _error_json(
            404,
            "FLAG_NOT_FOUND",
            str(exc) or f"Flag {exc.flag_id!r} was not found in visit {exc.visit_id!r}.",
            detail={"visit_id": exc.visit_id, "flag_id": exc.flag_id},
            request_id=_request_id(request),
        )

    @app.exception_handler(PhotoNotFoundError)
    async def handle_photo_not_found(request: Request, exc: PhotoNotFoundError) -> JSONResponse:
        return _error_json(
            404,
            "PHOTO_NOT_FOUND",
            str(exc) or f"Photo {exc.photo_id!r} was not found in visit {exc.visit_id!r}.",
            detail={"visit_id": exc.visit_id, "photo_id": exc.photo_id},
            request_id=_request_id(request),
        )

    @app.exception_handler(RevisionConflictError)
    async def handle_revision_conflict(
        request: Request,
        exc: RevisionConflictError,
    ) -> JSONResponse:
        return _error_json(
            409,
            "REVISION_CONFLICT",
            str(exc)
            or (
                f"Revision conflict on item {exc.item_id!r}: "
                f"expected {exc.expected}, actual {exc.actual}."
            ),
            detail={
                "item_id": exc.item_id,
                "expected_item_revision": exc.expected,
                "actual_item_revision": exc.actual,
            },
            request_id=_request_id(request),
        )

    @app.exception_handler(UnsupportedMediaTypeError)
    async def handle_unsupported_media(
        request: Request,
        exc: UnsupportedMediaTypeError,
    ) -> JSONResponse:
        return _error_json(
            415,
            getattr(exc, "error_code", "UNSUPPORTED_MEDIA_TYPE"),
            str(exc),
            detail=getattr(exc, "detail", None),
            request_id=_request_id(request),
        )

    @app.exception_handler(ValidationDomainError)
    async def handle_validation_domain(
        request: Request,
        exc: ValidationDomainError,
    ) -> JSONResponse:
        code = str(getattr(exc, "error_code", "BAD_REQUEST"))
        upper = code.upper()
        if isinstance(exc, UnsupportedMediaTypeError) or upper in {
            "UNSUPPORTED_MEDIA_TYPE",
            "SPOOFED_MEDIA",
        }:
            status_code = 415
        elif upper == "PAYLOAD_TOO_LARGE":
            status_code = 413
        elif upper == "CHECKLIST_EXISTS":
            status_code = 409
        elif upper == "VALIDATION_ERROR":
            status_code = 422
        else:
            status_code = 400
        return _error_json(
            status_code,
            code,
            str(exc),
            detail=getattr(exc, "detail", None),
            request_id=_request_id(request),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        sanitized_errors = [
            {
                "loc": err.get("loc", ()),
                "msg": err.get("msg", "Invalid value."),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return _error_json(
            422,
            "VALIDATION_ERROR",
            "Request validation failed.",
            detail={"errors": jsonable_encoder(sanitized_errors)},
            request_id=_request_id(request),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc.detail, dict) and "error_code" in exc.detail:
            return _error_json(
                exc.status_code,
                str(exc.detail["error_code"]),
                str(exc.detail.get("message", "Request failed.")),
                detail=exc.detail.get("detail"),
                request_id=_request_id(request),
            )
        return _error_json(
            exc.status_code,
            f"HTTP_{exc.status_code}",
            str(exc.detail),
            request_id=_request_id(request),
        )

    @app.exception_handler(ValueError)
    async def handle_value_error(request: Request, exc: ValueError) -> JSONResponse:
        logger.warning("Unhandled ValueError (%s)", type(exc).__name__)
        lowered = str(exc).lower()
        if "exceeds maximum allowed size" in lowered:
            return _error_json(
                413,
                "PAYLOAD_TOO_LARGE",
                "Uploaded file exceeds maximum allowed size.",
                request_id=_request_id(request),
            )
        is_media_error = any(
            token in lowered
            for token in ("unsupported upload", "spoofed", "magic bytes", "mime", "appledouble")
        )
        return _error_json(
            415 if is_media_error else 400,
            "UNSUPPORTED_MEDIA_TYPE" if is_media_error else "BAD_REQUEST",
            "Unsupported or invalid media upload." if is_media_error else "Invalid request.",
            request_id=_request_id(request),
        )


# ---------------------------------------------------------------------------
# Wave 1-2 MVP Core Routes (11 Routes — zero STT/TTS routes)
# ---------------------------------------------------------------------------


@router.get("/health")
def get_health() -> dict[str, bool]:
    """Unauthenticated liveness check; no runtime internals (models, modes, counts)."""
    return {"ok": True}


@router.get("/visits", response_model=list[VisitSummaryView])
def list_visits(pipeline: PipelineDep) -> list[VisitSummaryView]:
    """List VisitSummaryView records for backoffice inbox rendering."""
    return pipeline.list_visits()


@router.post("/visits", status_code=201, response_model=ChecklistYView)
async def create_visit(
    intake: D1Intake,
    pipeline: PipelineDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
) -> ChecklistYView:
    """Validate D1Intake, compile <5 ms ClickHouse D3 batch, and initialize Checklist Y."""
    return await anyio.to_thread.run_sync(
        functools.partial(pipeline.create_visit, intake, idempotency_key=idempotency_key)
    )


@router.post("/visits/batch", status_code=201, response_model=list[ChecklistYView])
async def create_visits_batch(
    payload: BatchCreateVisitsRequest,
    pipeline: PipelineDep,
) -> list[ChecklistYView]:
    """Batch-create up to 50 visits with <5 ms ClickHouse D3 pre-visit compilation."""
    return await anyio.to_thread.run_sync(
        functools.partial(pipeline.create_visits_batch, payload.visits)
    )


@router.post(
    "/visits/{visit_id}/photos",
    status_code=202,
    response_model=PhotoCapturePayload,
    response_model_exclude={"storage_uri"},
)
async def upload_photo(
    visit_id: str,
    pipeline: PipelineDep,
    file: Annotated[UploadFile, File(...)],
    hint_part_id: Annotated[str | None, Form(max_length=128)] = None,
    part_id: Annotated[str | None, Form(max_length=128)] = None,
    defer_recompute: Annotated[bool, Query()] = False,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
) -> PhotoCapturePayload:
    """Validate and store a site photo or PDF attachment with magic-byte and idempotency guards."""
    effective_hint = hint_part_id or part_id
    max_photos = _max_photos_per_visit()
    is_retry = pipeline.has_photo_idempotency_key(visit_id, idempotency_key)
    if not is_retry and pipeline.photo_count(visit_id) >= max_photos:
        raise HTTPException(
            status_code=429,
            detail={
                "error_code": "TOO_MANY_PHOTOS",
                "message": "Maximum number of photos per visit reached.",
            },
        )
    raw_bytes = await _read_upload_bounded(file, _max_upload_bytes())
    filename = file.filename or ""
    async with _per_visit_lock(pipeline, visit_id):
        if not is_retry and pipeline.photo_count(visit_id) >= max_photos:
            raise HTTPException(
                status_code=429,
                detail={
                    "error_code": "TOO_MANY_PHOTOS",
                    "message": "Maximum number of photos per visit reached.",
                },
            )
        payload, _deduped = await anyio.to_thread.run_sync(
            functools.partial(
                pipeline.store_photo,
                visit_id,
                data=raw_bytes,
                filename=filename,
                hint_part_id=effective_hint,
                idempotency_key=idempotency_key,
                defer_recompute=defer_recompute,
            )
        )
    return payload


@router.get("/visits/{visit_id}/photos/{photo_id}")
def get_photo(visit_id: str, photo_id: str, pipeline: PipelineDep) -> Response:
    """Serve stored photo or PDF evidence bytes for click-to-evidence lightbox rendering."""
    raw_bytes, mime_type, filename = pipeline.get_photo_bytes(visit_id, photo_id)
    safe_name = _sanitize_disposition_filename(filename)
    return Response(
        content=raw_bytes,
        media_type=mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{safe_name}"',
            "Cache-Control": "private, max-age=3600",
        },
    )


_ALLOWED_SERVED_AUDIO_MIMES = frozenset(
    {"audio/wav", "audio/mp4", "audio/ogg", "audio/webm", "application/octet-stream"}
)


@router.get("/visits/{visit_id}/audio/{audio_id}")
def get_audio(visit_id: str, audio_id: str, pipeline: PipelineDep) -> Response:
    """Serve stored visit voice note / walkthrough audio recording."""
    raw_bytes, mime_type, filename = pipeline.get_audio_bytes(visit_id, audio_id)
    safe_mime = mime_type if mime_type in _ALLOWED_SERVED_AUDIO_MIMES else "application/octet-stream"
    disposition = "attachment" if safe_mime == "application/octet-stream" else "inline"
    safe_name = _sanitize_disposition_filename(filename)
    return Response(
        content=raw_bytes,
        media_type=safe_mime,
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.post("/visits/{visit_id}/process", response_model=ProcessVisitResponse)
async def process_visit(visit_id: str, pipeline: PipelineDep) -> ProcessVisitResponse:
    """Run batch Gemini vision analysis on deferred/unanalyzed photos + single recompute."""
    async with _per_visit_lock(pipeline, visit_id):
        return await anyio.to_thread.run_sync(
            functools.partial(pipeline.process_visit, visit_id)
        )


@router.get("/visits/{visit_id}/readiness", response_model=VisitReadinessReport)
def get_visit_readiness(visit_id: str, pipeline: PipelineDep) -> VisitReadinessReport:
    """Return authoritative pre-departure checklist readiness report."""
    return pipeline.get_readiness_report(visit_id)


@router.get("/visits/{visit_id}/followups")
def get_visit_followups(visit_id: str, pipeline: PipelineDep) -> list[dict[str, Any]]:
    """Return actionable pre-departure follow-ups (compatible with native iOS clients)."""
    report = pipeline.get_readiness_report(visit_id)
    out: list[dict[str, Any]] = []
    for issue in [*report.blocking_issues, *report.warnings]:
        out.append(
            {
                "id": issue.issue_id,
                "followup_id": issue.issue_id,
                "severity": issue.severity,
                "category": issue.category,
                "title": issue.title,
                "question": issue.title,
                "detail": issue.detail,
                "reason": issue.detail,
                "item_id": issue.item_id,
                "part_id": issue.part_id,
                "flag_id": issue.flag_id,
                "blocking": issue.blocking,
                "status": "open",
            }
        )
    return out


@router.get("/visits/{visit_id}/copilot-feed", response_model=CopilotFeedView)
def get_copilot_feed(visit_id: str, pipeline: PipelineDep) -> CopilotFeedView:
    """Return ranked co-pilot actions, conflicts, and 18-slot photo coverage."""
    return pipeline.get_copilot_feed(visit_id)


@router.delete("/visits/{visit_id}")
async def delete_visit(visit_id: str, pipeline: PipelineDep) -> dict[str, Any]:
    """Erase all visit data (state, SQLite row, media files, VisitStore logs) (#47)."""
    async with _per_visit_lock(pipeline, visit_id):
        await anyio.to_thread.run_sync(functools.partial(pipeline.delete_visit, visit_id))
    return {"ok": True, "visit_id": visit_id}


# Vision observations over HTTP come from the phone's on-device model or any token holder, not
# from our server-side Gemini step: below the autofill bar, so they never fill an item alone.
CLIENT_VISION_MAX_CONFIDENCE = 0.6
UNBOUND_CLIENT_VISION_MAX_CONFIDENCE = 0.5

_UNBOUND_BLOCKED_FACT_PREFIXES = (
    "photo_slot.",
    "hazard.",
    "roof.",
    "meter_cabinet.",
    "electrical.",
)
_UNBOUND_HAZARD_VALUE_RE = re.compile(
    r"(asbest|eternit|wellzement|faserzement|corrugated|bakelit|holztafel|wooden|"
    r"diazed|neozed|screw|schraub|ferraris|tn-c|open\s+busbar|door\s+closed|closed\s+door|"
    r"r290|propan|lichtschacht|light[- ]?well|kellerschacht|"
    r"cellar\s+(?:shaft|window|opening)|gully|bodenablauf|abfluss|"
    r"ignition\s+source|din\s*378|din378)",
    re.IGNORECASE,
)


def _is_image_slot_fact_key(key_l: str) -> bool:
    """Return True if a fact key targets a Reonic Image slot."""
    return key_l.startswith("photo_slot.") or key_l.endswith(("_photo", "_photos"))


def _sanitize_unbound_extracted_facts(facts: dict[str, Any]) -> dict[str, Any]:
    """Strip safety, hazard, door-closed, R290, and image-slot keys from unissued-photo payloads (#46)."""
    clean: dict[str, Any] = {}
    for key, val in facts.items():
        key_l = str(key).strip().lower()
        if (
            key_l.startswith(_UNBOUND_BLOCKED_FACT_PREFIXES)
            or _is_image_slot_fact_key(key_l)
            or "asbest" in key_l
            or "door_closed" in key_l
            or "photo_open" in key_l
            or "r290" in key_l
            or "safety_zone" in key_l
        ):
            continue
        if _UNBOUND_HAZARD_VALUE_RE.search(str(val)):
            continue
        clean[key] = val
    return clean


def _harden_client_events(
    payload: SyncBatchRequest,
    known_photo_ids: set[str] | None = None,
) -> SyncBatchRequest:
    """Cap client vision confidence, strip unissued photo authority, and drop storage paths (#46)."""
    from app.contracts.d2_ingest import VisionObservationPayload

    issued = known_photo_ids if known_photo_ids is not None else set()
    events = []
    for env in payload.events:
        body = env.payload
        if isinstance(body, VisionObservationPayload):
            if body.photo_id in issued:
                safe_facts = {
                    k: v
                    for k, v in body.extracted_facts.items()
                    if not _is_image_slot_fact_key(str(k).strip().lower())
                }
                body = body.model_copy(
                    update={
                        "confidence": min(body.confidence, CLIENT_VISION_MAX_CONFIDENCE),
                        "extracted_facts": safe_facts,
                    }
                )
            else:
                # Unbound client photo_id cannot forge hazards, closed-door flags, quality scores,
                # safety/hazard extracted facts, or photo slots (#46).
                body = body.model_copy(
                    update={
                        "confidence": min(body.confidence, UNBOUND_CLIENT_VISION_MAX_CONFIDENCE),
                        "hazards_detected": [],
                        "door_closed_detected": False,
                        "retake_recommended": False,
                        "detected_slot_part_ids": [],
                        "extracted_facts": _sanitize_unbound_extracted_facts(body.extracted_facts),
                        "quality_scores": {},
                    }
                )
        elif isinstance(body, PhotoCapturePayload):
            # Client cannot inject arbitrary storage URIs over HTTP.
            body = body.model_copy(update={"storage_uri": None})
            if body.photo_id not in issued:
                continue
        events.append(env.model_copy(update={"payload": body}))
    return payload.model_copy(update={"events": events})


@router.post("/visits/{visit_id}/sync")
async def sync_visit_events(
    visit_id: str,
    raw_body: Annotated[dict[str, Any], Body(...)],
    pipeline: PipelineDep,
) -> dict[str, Any]:
    """Ingest canonical D2EventEnvelope batches OR native iOS SyncBatchDTO payloads."""
    if "events" in raw_body:
        try:
            parsed = SyncBatchRequest.model_validate(raw_body)
        except ValidationError as exc:
            raise RequestValidationError(exc.errors()) from exc
        async with _per_visit_lock(pipeline, visit_id):
            known_photos = (
                set(pipeline._get_state(visit_id).photos.keys())
                if pipeline.has_visit(visit_id)
                else set()
            )
            payload = _harden_client_events(parsed, known_photo_ids=known_photos)
            result = await anyio.to_thread.run_sync(
                functools.partial(pipeline.sync_events, visit_id, payload)
            )
        return result.model_dump(mode="json")

    try:
        ios_batch = IOSSyncBatchIn.model_validate(raw_body)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc

    from app.contracts.common import SyncState
    from app.contracts.d2_ingest import (
        D2EventEnvelope,
        TranscriptSegmentIn,
        VisionObservationPayload,
        VoiceNotePayload,
    )

    if not pipeline.has_visit(visit_id):
        raise VisitNotFoundError(visit_id)

    envelopes: list[D2EventEnvelope] = []
    seq = 0
    for note in ios_batch.audio:
        text = (note.transcript or "").strip()
        if not text:
            continue
        seq += 1
        envelopes.append(
            D2EventEnvelope(
                event_id=f"ios-aud-{note.client_id}",
                visit_id=visit_id,
                idempotency_key=f"ios:{ios_batch.client_batch_id}:audio:{note.client_id}",
                client_seq=seq,
                sync_state=SyncState.SYNCED,
                event_kind="voice_note",
                payload=VoiceNotePayload(
                    voice_note_id=note.client_id,
                    transcript_text=text,
                    speaker="consultant",
                    duration_seconds=note.duration_s,
                    segments=[
                        TranscriptSegmentIn(
                            segment_index=0,
                            time_seconds=0.0,
                            speaker="consultant",
                            speaker_role="consultant",
                            text=text,
                        )
                    ],
                ),
            )
        )

    async with _per_visit_lock(pipeline, visit_id):
        known_photos = set(pipeline._get_state(visit_id).photos.keys())
        if ios_batch.draft_facts:
            facts_by_photo: dict[str, dict[str, Any]] = {}
            conf_by_photo: dict[str, float] = {}
            for fact in ios_batch.draft_facts:
                raw_pid = (fact.source_photo_id or "").strip()
                # Security #46: only accept photo-derived draft facts bound to a server-issued photo_id
                # and never allow client drafts to inject image-slot attachments.
                if raw_pid not in known_photos or _is_image_slot_fact_key(fact.key.strip().lower()):
                    continue
                facts_by_photo.setdefault(raw_pid, {})[fact.key] = fact.value
                conf_by_photo[raw_pid] = min(
                    max(conf_by_photo.get(raw_pid, 0.0), fact.confidence),
                    CLIENT_VISION_MAX_CONFIDENCE,
                )
            for pid, extracted_facts in facts_by_photo.items():
                seq += 1
                envelopes.append(
                    D2EventEnvelope(
                        event_id=f"ios-vis-{pid}",
                        visit_id=visit_id,
                        idempotency_key=f"ios:{ios_batch.client_batch_id}:vision:{pid}",
                        client_seq=seq,
                        sync_state=SyncState.SYNCED,
                        event_kind="vision_observation",
                        payload=VisionObservationPayload(
                            photo_id=pid,
                            model_used="on-device-draft",
                            extracted_facts=extracted_facts,
                            confidence=min(
                                conf_by_photo.get(pid, UNBOUND_CLIENT_VISION_MAX_CONFIDENCE),
                                CLIENT_VISION_MAX_CONFIDENCE,
                            ),
                        ),
                    )
                )

        applied_answer_ids: list[str] = []
        if ios_batch.answers:
            applied_answer_ids = await anyio.to_thread.run_sync(
                functools.partial(
                    pipeline.apply_ios_answers,
                    visit_id,
                    [a.model_dump() for a in ios_batch.answers],
                )
            )

        sync_dump: dict[str, Any]
        if envelopes:
            sync_res = await anyio.to_thread.run_sync(
                functools.partial(pipeline.sync_events, visit_id, SyncBatchRequest(events=envelopes))
            )
            sync_dump = sync_res.model_dump(mode="json")
        else:
            checklist = await anyio.to_thread.run_sync(pipeline.get_checklist_y, visit_id)
            sync_dump = {
                "visit_id": visit_id,
                "visit_revision": checklist.visit_revision,
                "accepted_event_ids": [],
                "deduped_event_ids": [],
            }

        readiness = await anyio.to_thread.run_sync(pipeline.get_readiness_report, visit_id)

    followups = [
        {
            "id": issue.issue_id,
            "severity": issue.severity,
            "category": issue.category,
            "title": issue.title,
            "detail": issue.detail,
            "item_id": issue.item_id,
            "part_id": issue.part_id,
            "flag_id": issue.flag_id,
            "blocking": issue.blocking,
            "status": "open",
        }
        for issue in [*readiness.blocking_issues, *readiness.warnings]
    ]
    return {
        "accepted": True,
        "applied_answer_ids": applied_answer_ids,
        "followups": followups,
        "readiness": readiness.model_dump(mode="json"),
        **sync_dump,
    }


@router.post("/visits/{visit_id}/submit")
async def submit_visit(
    visit_id: str,
    body: IOSSubmitVisitIn,
    pipeline: PipelineDep,
) -> dict[str, Any]:
    """Complete a visit (or apply Force Pass field exception overrides) from the native iOS app."""
    if not pipeline.has_visit(visit_id):
        raise VisitNotFoundError(visit_id)

    async with _per_visit_lock(pipeline, visit_id):
        return await anyio.to_thread.run_sync(
            functools.partial(
                pipeline.submit_visit,
                visit_id,
                submission_completeness=body.submission_completeness,
                exception_reason=body.exception_reason,
                exception_note=body.exception_note,
                overridden_issue_ids=body.overridden_issue_ids,
            )
        )


@router.get("/visits/{visit_id}/checklist-y", response_model=ChecklistYView)
def get_checklist_y(visit_id: str, pipeline: PipelineDep) -> ChecklistYView:
    """Return the complete projected ChecklistYView read model for a visit."""
    return pipeline.get_checklist_y(visit_id)


@router.patch("/visits/{visit_id}/items/{item_id}", response_model=ItemView)
async def patch_item(
    visit_id: str,
    item_id: str,
    raw_payload: Annotated[dict[str, Any], Body(...)],
    pipeline: PipelineDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
) -> ItemView:
    """Apply optimistic-locked human edit on a Checklist Y item and lock against pipeline clobber.

    Accepts both the canonical ``ItemPatchRequest`` contract and the lightweight
    ``backoffice/src/lib/api.ts`` shorthand ``{value, resolved_by}``.
    """
    is_backoffice_shorthand = (
        "action" not in raw_payload
        and "expected_item_revision" not in raw_payload
        and "value" in raw_payload
    )

    async with _per_visit_lock(pipeline, visit_id):
        if is_backoffice_shorthand:
            try:
                compat = BackofficeItemPatchCompat.model_validate(raw_payload)
            except Exception as exc:
                raise RequestValidationError(
                    [{"loc": ("body",), "msg": "Invalid request payload.", "type": "value_error"}]
                ) from exc
            parsed_patch = await anyio.to_thread.run_sync(
                functools.partial(
                    pipeline.build_backoffice_compat_patch,
                    visit_id,
                    item_id,
                    value=compat.value,
                    resolved_by=compat.resolved_by,
                )
            )
        else:
            from pydantic import ValidationError as PydanticValidationError

            try:
                parsed_patch = ItemPatchRequest.model_validate(raw_payload)
            except PydanticValidationError as exc:
                raise RequestValidationError(exc.errors()) from exc

        return await anyio.to_thread.run_sync(
            functools.partial(
                pipeline.patch_item,
                visit_id,
                item_id,
                parsed_patch,
                idempotency_key=idempotency_key,
            )
        )


@router.patch("/visits/{visit_id}/flags/{flag_id}", response_model=FlagView)
async def patch_flag(
    visit_id: str,
    flag_id: str,
    payload: FlagPatchRequest,
    pipeline: PipelineDep,
) -> FlagView:
    """Resolve/confirm/dismiss a review flag, triggering ClickHouse flywheel and SSE d3_update."""
    async with _per_visit_lock(pipeline, visit_id):
        return await anyio.to_thread.run_sync(
            functools.partial(pipeline.patch_flag, visit_id, flag_id, payload)
        )


@router.get("/visits/{visit_id}/events")
async def stream_visit_events(
    visit_id: str,
    request: Request,
    pipeline: PipelineDep,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID", max_length=128)] = None,
    heartbeat_seconds: Annotated[float, Query(ge=5.0, le=120.0)] = 15.0,
    max_events: Annotated[int | None, Query(ge=1, le=1000)] = None,
) -> StreamingResponse:
    """Stream per-visit SSE updates with Last-Event-ID replay and periodic heartbeats."""
    if not pipeline.has_visit(visit_id):
        raise VisitNotFoundError(visit_id)

    async def _event_generator() -> AsyncIterator[str]:
        subscription = pipeline.event_bus.subscribe_with_ids(
            visit_id,
            last_event_id=last_event_id,
        )
        emitted = 0
        heartbeat_seq = 0
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event_id, event_payload = await asyncio.wait_for(
                        subscription.__anext__(),
                        timeout=heartbeat_seconds,
                    )
                except TimeoutError:
                    if await request.is_disconnected():
                        break
                    heartbeat_seq += 1
                    hb_payload = SSEEventPayload(
                        event_type="heartbeat",
                        visit_id=visit_id,
                        visit_revision=0,
                        message="keepalive",
                    )
                    yield _format_sse_frame(f"hb-{heartbeat_seq}", hb_payload)
                    emitted += 1
                except (StopAsyncIteration, asyncio.CancelledError):
                    break
                else:
                    yield _format_sse_frame(event_id, event_payload)
                    emitted += 1

                if max_events is not None and emitted >= max_events:
                    break
        finally:
            await subscription.aclose()

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/visits/{visit_id}/export/reonic", response_model=ReonicStrictExport)
def export_reonic(visit_id: str, pipeline: PipelineDep) -> ReonicStrictExport:
    """Return zero-leakage ReonicStrictExport containing verbatim Checklist X UUIDs only."""
    return pipeline.export_reonic(visit_id)


# ---------------------------------------------------------------------------
# Wave 3 Thin Bonus Routes (4 Routes)
# ---------------------------------------------------------------------------


@router.post("/d3/preview", response_model=CompiledDecisionBatch)
async def preview_d3(intake: D1Intake, pipeline: PipelineDep) -> CompiledDecisionBatch:
    """Run instant <5 ms ClickHouse D3 pre-visit preview without persisting a visit."""
    return await anyio.to_thread.run_sync(functools.partial(pipeline.preview_d3, intake))


@router.get("/visits/{visit_id}/sync-pack", response_model=SyncPackResponse)
def get_sync_pack(visit_id: str, pipeline: PipelineDep) -> SyncPackResponse:
    """Serve compact (<150 KB) offline basement sync pack for field co-pilot."""
    return pipeline.get_sync_pack(visit_id)


@router.get("/visits/{visit_id}/audit-events", response_model=list[VisitEvent])
def get_audit_events(
    visit_id: str,
    pipeline: PipelineDep,
    since_seq: Annotated[int, Query(ge=0)] = 0,
) -> list[VisitEvent]:
    """Return PII-redacted write-ahead VisitEvent audit log from VisitStore."""
    return pipeline.get_audit_events(visit_id, since_seq=since_seq)


@router.post("/checklists")
def register_checklist(
    checklist: Checklist,
    pipeline: PipelineDep,
    checklist_id: Annotated[str | None, Query(max_length=128)] = None,
) -> dict[str, Any]:
    """Compile and register a Reonic Checklist JSON template dynamically."""
    resolved_id = (checklist_id or checklist.name or "custom_checklist").strip() or "custom_checklist"
    if resolved_id in _RESERVED_CHECKLIST_IDS:
        raise HTTPException(
            status_code=409,
            detail={
                "error_code": "CHECKLIST_EXISTS",
                "message": "Checklist ID is reserved and cannot be overwritten.",
            },
        )
    if not _SAFE_CHECKLIST_ID_RE.fullmatch(resolved_id):
        raise HTTPException(
            status_code=422,
            detail={
                "error_code": "VALIDATION_ERROR",
                "message": "Checklist ID may only contain letters, digits, '_' and '-' (max 64).",
            },
        )

    block_count = len(checklist.blocks)
    segment_count = sum(len(block.segments) for block in checklist.blocks)
    item_count = sum(
        len(segment.items)
        for block in checklist.blocks
        for segment in block.segments
    )
    part_count = sum(
        len(getattr(item, "parts", None) or [])
        for block in checklist.blocks
        for segment in block.segments
        for item in segment.items
    )
    if (
        block_count > _MAX_CHECKLIST_BLOCKS
        or segment_count > _MAX_CHECKLIST_ITEMS
        or item_count > _MAX_CHECKLIST_ITEMS
        or part_count > _MAX_CHECKLIST_PARTS
    ):
        raise HTTPException(
            status_code=413,
            detail={
                "error_code": "PAYLOAD_TOO_LARGE",
                "message": (
                    f"Checklist exceeds maximum allowed size "
                    f"(max {_MAX_CHECKLIST_BLOCKS} blocks, {_MAX_CHECKLIST_ITEMS} items)."
                ),
            },
        )

    result = pipeline.register_checklist(resolved_id, checklist)
    if "checklist_id" not in result or "stats" not in result:
        return {"checklist_id": resolved_id, "stats": result}
    return result


@router.get("/eval")
async def get_eval_summary(
    pipeline: PipelineDep,
    suite_id: Annotated[str | None, Query(max_length=128)] = None,
) -> dict[str, Any]:
    """Return live ClickHouse 10-bin ECE calibration, leaderboard, and cost-saved metrics."""
    async_getter = getattr(pipeline.ch_store, "get_eval_summary_async", None)
    if callable(async_getter):
        return await async_getter(suite_id=suite_id)
    return await anyio.to_thread.run_sync(
        functools.partial(pipeline.ch_store.get_eval_summary, suite_id=suite_id)
    )


@router.post("/visits/{visit_id}/voice-note", dependencies=[Depends(require_api_token)])
async def upload_visit_voice_note(
    visit_id: str,
    pipeline: PipelineDep,
    audio: Annotated[UploadFile, File(...)],
    language: Annotated[str, Form()] = "de",
    speaker: Annotated[str, Form()] = "consultant",
    sample_rate: Annotated[int, Form()] = 24_000,
) -> dict[str, Any]:
    """Upload a WAV/PCM voice note -> Gradium STT -> AI Layer VisitPipeline + live SSE."""
    import uuid

    from app.clients.gradium import build_copilot_reply, transcribe_audio
    from app.contracts.common import SyncState
    from app.contracts.d2_ingest import (
        D2EventEnvelope,
        TranscriptSegmentIn,
        VoiceNotePayload,
    )
    from app.voice import read_validated_audio_upload

    if not pipeline.has_visit(visit_id):
        raise VisitNotFoundError(visit_id)

    payload_bytes = await read_validated_audio_upload(audio)
    try:
        stt = await transcribe_audio(
            payload_bytes,
            language=language,
            speaker=speaker,
            sample_rate=sample_rate,
            trim_silence=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail="Voice transcription service unavailable.") from exc

    role = speaker if speaker in ("consultant", "homeowner", "other") else "unknown"
    note_id = f"vn-{uuid.uuid4().hex[:10]}"
    clean_text = (stt.text or "").strip()

    async with _per_visit_lock(pipeline, visit_id):
        await anyio.to_thread.run_sync(
            functools.partial(
                pipeline.store_audio_asset,
                visit_id,
                audio_id=note_id,
                data=payload_bytes,
                filename=audio.filename or f"{note_id}.wav",
                mime_type="audio/wav",  # canonical server-derived MIME enforced inside store_audio_asset
                duration_seconds=round(stt.duration_ms / 1000.0, 2),
                transcript_text=clean_text,
                speaker=speaker,
            )
        )
        accepted_event_ids: list[str] = []
        if clean_text:
            segs = [
                TranscriptSegmentIn(
                    segment_index=s.segment,
                    time_seconds=s.start_s,
                    speaker=s.speaker,
                    speaker_role=role,
                    text=s.text,
                )
                for s in stt.segments
                if (s.text or "").strip()
            ] or [
                TranscriptSegmentIn(
                    segment_index=0,
                    time_seconds=0.0,
                    speaker=speaker,
                    speaker_role=role,
                    text=clean_text,
                )
            ]
            envelope = D2EventEnvelope(
                event_id=f"evt-{note_id}",
                visit_id=visit_id,
                idempotency_key=f"voice-note:{visit_id}:{note_id}",
                sync_state=SyncState.SYNCED,
                event_kind="voice_note",
                payload=VoiceNotePayload(
                    voice_note_id=note_id,
                    transcript_text=clean_text,
                    speaker=speaker,
                    duration_seconds=round(stt.duration_ms / 1000.0, 2),
                    segments=segs,
                ),
            )
            sync_res = await anyio.to_thread.run_sync(
                functools.partial(pipeline.sync_events, visit_id, SyncBatchRequest(events=[envelope]))
            )
            accepted_event_ids = list(sync_res.accepted_event_ids)
            visit_revision = sync_res.visit_revision
        else:
            visit_revision = (await anyio.to_thread.run_sync(pipeline.get_checklist_y, visit_id)).visit_revision

        checklist_y = await anyio.to_thread.run_sync(pipeline.get_checklist_y, visit_id)
        readiness = await anyio.to_thread.run_sync(pipeline.get_readiness_report, visit_id)
    missing_slots = [
        item.title
        for block in checklist_y.blocks
        for seg in block.segments
        for item in seg.items
        if item.required and item.status.value in ("missing", "conflict")
    ][:3]
    reply = (
        build_copilot_reply(clean_text, missing_slots, language=language)
        if clean_text
        else (
            "Aufnahme gespeichert (keine Sprache erkannt)."
            if language == "de"
            else "Recording saved (no speech detected)."
        )
    )
    return {
        "visit_id": visit_id,
        "audio_id": note_id,
        "transcript_text": clean_text,
        "voice_engine": stt.engine,
        "residency": stt.residency,
        "visit_revision": visit_revision,
        "accepted_event_ids": accepted_event_ids,
        "copilot_reply": reply,
        "readiness": readiness.model_dump(mode="json"),
    }
