"""FastAPI `/api` router for the visit pipeline (backoffice + iOS audit flow) and SSE streaming."""

from __future__ import annotations

import asyncio
import contextlib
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
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app import config, security
from app.accounts import Principal, server_actor
from app.adapters.visit_store import SAFE_VISIT_ID_RE as VISIT_STORE_SAFE_ID_RE
from app.adapters.visit_store import VisitEvent
from app.auth import get_principal
from app.contracts.d2_ingest import (
    CopilotFeedView,
    PhotoCapturePayload,
    SyncBatchRequest,
    SyncBatchResponse,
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
    PhotoRequestCreate,
    PhotoRequestView,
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
_DEFAULT_MAX_PHOTOS_PER_VISIT = 60
_MAX_BATCH_UPLOAD_BYTES = 60 * 1024 * 1024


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
    return config.is_mock_gemini()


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
    """Batch visit intake payload (up to 50 visits per batch)."""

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
    overridden_issue_ids: list[Annotated[str, Field(max_length=128)]] = Field(
        default_factory=list, max_length=100
    )


class LiveBundleRequest(BaseModel):
    """Vision Duo (`live-copilot`) session bundle payload with strict schema bounds."""

    model_config = ConfigDict(extra="forbid")

    session: dict[str, Any] = Field(default_factory=dict)
    photos: list[dict[str, Any]] = Field(default_factory=list, max_length=30)
    observations: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    transcript: list[dict[str, Any]] = Field(default_factory=list, max_length=2000)
    flags: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    defer_recompute: bool = False
    run_photo_ai: bool = False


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
# Identity comes from the session; sessions override any client-supplied actor.
PrincipalDep = Annotated[Principal, Depends(get_principal)]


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
        elif upper in {"CHECKLIST_EXISTS", "SEGMENT_LOCKED"}:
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
# Visit lifecycle: create, photos, sync, review, export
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
    raw_bytes = await _read_upload_bounded(file, security.max_upload_bytes())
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
    # Lock covers only the cap check: store_photo dedupes the idempotency key under the
    # pipeline lock, and holding the visit lock across the vision call serialized uploads.
    # ponytail: cap can overshoot by in-flight uploads; reserve a slot under the lock if exactness matters.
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


@router.post(
    "/visits/{visit_id}/photos/batch",
    status_code=202,
    response_model=list[PhotoCapturePayload],
    response_model_exclude={"__all__": {"storage_uri"}},
)
async def upload_photos_batch(
    visit_id: str,
    pipeline: PipelineDep,
    files: Annotated[list[UploadFile], File(...)],
    hint_part_ids: Annotated[list[str] | None, Form()] = None,
    defer_recompute: Annotated[bool, Query()] = False,
) -> list[PhotoCapturePayload]:
    """Upload multiple site photos with cumulative byte cap, parallel AI analysis, and one recompute."""
    if len(files) > 30:
        raise HTTPException(
            status_code=400,
            detail={"error_code": "BAD_REQUEST", "message": "At most 30 photos per batch."},
        )
    max_photos = _max_photos_per_visit()
    if pipeline.photo_count(visit_id) + len(files) > max_photos:
        raise HTTPException(
            status_code=429,
            detail={
                "error_code": "TOO_MANY_PHOTOS",
                "message": "Maximum number of photos per visit reached.",
            },
        )
    max_bytes = security.max_upload_bytes()
    hints = hint_part_ids or []
    items: list[tuple[bytes, str, str | None, str | None]] = []
    cumulative_bytes = 0
    for idx, upload in enumerate(files):
        remaining_batch_bytes = _MAX_BATCH_UPLOAD_BYTES - cumulative_bytes
        per_file_cap = min(max_bytes, remaining_batch_bytes)
        if per_file_cap <= 0:
            raise HTTPException(
                status_code=413,
                detail={
                    "error_code": "PAYLOAD_TOO_LARGE",
                    "message": "Cumulative batch upload exceeds maximum allowed size.",
                },
            )
        raw_bytes = await _read_upload_bounded(upload, per_file_cap)
        cumulative_bytes += len(raw_bytes)
        if cumulative_bytes > _MAX_BATCH_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail={
                    "error_code": "PAYLOAD_TOO_LARGE",
                    "message": "Cumulative batch upload exceeds maximum allowed size.",
                },
            )
        raw_hint = hints[idx].strip() if idx < len(hints) and hints[idx].strip() else None
        if raw_hint is not None and len(raw_hint) > 128:
            raise HTTPException(
                status_code=422,
                detail={"error_code": "VALIDATION_ERROR", "message": "hint_part_id too long."},
            )
        items.append((raw_bytes, upload.filename or "", raw_hint, None))

    async with _per_visit_lock(pipeline, visit_id):
        if pipeline.photo_count(visit_id) + len(items) > max_photos:
            raise HTTPException(
                status_code=429,
                detail={
                    "error_code": "TOO_MANY_PHOTOS",
                    "message": "Maximum number of photos per visit reached.",
                },
            )
        return await anyio.to_thread.run_sync(
            functools.partial(
                pipeline.store_photos_batch,
                visit_id,
                items,
                defer_recompute=defer_recompute,
            )
        )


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


@router.delete("/visits/{visit_id}", status_code=204)
async def delete_visit(visit_id: str, pipeline: PipelineDep) -> Response:
    """Erase a visit and all its stored data (GDPR right to erasure, #47)."""
    from app.checklists import get_registry

    async with _per_visit_lock(pipeline, visit_id):
        result = await anyio.to_thread.run_sync(pipeline.delete_visit, visit_id)
        try:
            await anyio.to_thread.run_sync(get_registry().delete_visit, result["visit_id"])
        except (ValueError, KeyError, OSError) as exc:
            logger.warning(
                "ChecklistRegistry delete skipped for %s (%s)", result["visit_id"], type(exc).__name__
            )
    return Response(status_code=204)


# Vision observations over HTTP come from the phone's on-device model or any token holder, not
# from our server-side Gemini step: below the autofill bar, so they never fill an item alone.
CLIENT_VISION_MAX_CONFIDENCE = 0.6


def _is_image_slot_fact_key(key_l: str) -> bool:
    """Return True if a fact key targets a Reonic Image slot."""
    return key_l.startswith("photo_slot.") or key_l.endswith(("_photo", "_photos"))


def _harden_client_events(
    payload: SyncBatchRequest,
    stored_photo_ids: set[str],
) -> tuple[SyncBatchRequest, list[str]]:
    """Trust boundary for client sync events; returns the kept batch and the dropped event ids.

    Caps client vision confidence, drops client photo records (photos enter only via upload),
    drops vision observations whose photo_id was not stored by the server for this visit (#46),
    and strips image-slot fact keys from extracted_facts.
    """
    from app.contracts.d2_ingest import VisionObservationPayload

    events = []
    dropped: list[str] = []
    for env in payload.events:
        body = env.payload
        if isinstance(body, PhotoCapturePayload):
            dropped.append(env.event_id)
            continue
        if isinstance(body, VisionObservationPayload):
            if body.photo_id not in stored_photo_ids:
                dropped.append(env.event_id)
                continue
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
        events.append(env.model_copy(update={"payload": body}))
    return payload.model_copy(update={"events": events}), dropped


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
            stored_ids = await anyio.to_thread.run_sync(pipeline.server_stored_photo_ids, visit_id)
            payload, dropped = _harden_client_events(parsed, stored_ids)
            result = await anyio.to_thread.run_sync(
                functools.partial(pipeline.sync_events, visit_id, payload)
            )
        body = result.model_dump(mode="json")
        body["rejected_event_ids"] = [*body.get("rejected_event_ids", []), *dropped]
        return body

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
        stored_ids = await anyio.to_thread.run_sync(pipeline.server_stored_photo_ids, visit_id)
        if ios_batch.draft_facts:
            facts_by_photo: dict[str, dict[str, Any]] = {}
            conf_by_photo: dict[str, float] = {}
            for fact in ios_batch.draft_facts:
                raw_pid = (fact.source_photo_id or "").strip() or f"draft-{ios_batch.client_batch_id}"
                if _is_image_slot_fact_key(fact.key.strip().lower()):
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
                                conf_by_photo.get(pid, CLIENT_VISION_MAX_CONFIDENCE),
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

        # On-device draft facts count only when they reference a server-stored photo (#46).
        hardened, dropped = _harden_client_events(SyncBatchRequest(events=envelopes), stored_ids)
        if hardened.events:
            sync_res = await anyio.to_thread.run_sync(
                functools.partial(pipeline.sync_events, visit_id, hardened)
            )
            sync_dump = sync_res.model_dump(mode="json")
        else:
            checklist = await anyio.to_thread.run_sync(pipeline.get_checklist_y, visit_id)
            sync_dump = {
                "visit_id": visit_id,
                "visit_revision": checklist.visit_revision,
                "accepted_event_ids": [],
                "deduped_event_ids": [],
                "rejected_event_ids": [],
            }
        sync_dump["rejected_event_ids"] = [*sync_dump.get("rejected_event_ids", []), *dropped]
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


@router.post("/visits/{visit_id}/live-bundle", response_model=SyncBatchResponse)
async def ingest_live_copilot_bundle(
    visit_id: str,
    payload: LiveBundleRequest,
    pipeline: PipelineDep,
) -> SyncBatchResponse:
    """Ingest a Vision Duo (`live-copilot`) session bundle into VisitPipeline with trust-boundary guards."""
    max_photos = _max_photos_per_visit()
    bundle_dict = payload.model_dump(exclude={"defer_recompute", "run_photo_ai"})
    sanitized_photos: list[dict[str, Any]] = []
    for photo in bundle_dict.get("photos") or []:
        if isinstance(photo, dict):
            cleaned = dict(photo)
            cleaned.pop("path", None)
            cleaned.pop("storage_uri", None)
            sanitized_photos.append(cleaned)
    bundle_dict["photos"] = sanitized_photos

    async with _per_visit_lock(pipeline, visit_id):
        if len(sanitized_photos) and pipeline.photo_count(visit_id) + len(sanitized_photos) > max_photos:
            raise HTTPException(
                status_code=429,
                detail={
                    "error_code": "TOO_MANY_PHOTOS",
                    "message": "Maximum number of photos per visit reached.",
                },
            )
        return await anyio.to_thread.run_sync(
            functools.partial(
                pipeline.ingest_live_bundle,
                visit_id,
                bundle_dict,
                defer_recompute=payload.defer_recompute,
                run_photo_ai=payload.run_photo_ai,
                client_confidence_cap=CLIENT_VISION_MAX_CONFIDENCE,
            )
        )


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
    principal: PrincipalDep,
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
                    resolved_by=compat.resolved_by
                    if principal.is_service
                    else server_actor(principal, "planner")[0],
                )
            )
        else:
            from pydantic import ValidationError as PydanticValidationError

            try:
                parsed_patch = ItemPatchRequest.model_validate(raw_payload)
            except PydanticValidationError as exc:
                raise RequestValidationError(exc.errors()) from exc

        actor, actor_user = server_actor(principal, parsed_patch.actor)
        parsed_patch = parsed_patch.model_copy(update={"actor": actor, "actor_user": actor_user})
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
    principal: PrincipalDep,
) -> FlagView:
    """Resolve/confirm/dismiss a review flag, triggering ClickHouse flywheel and SSE d3_update."""
    actor, actor_user = server_actor(principal, payload.actor)
    payload = payload.model_copy(update={"actor": actor, "actor_user": actor_user})
    async with _per_visit_lock(pipeline, visit_id):
        return await anyio.to_thread.run_sync(
            functools.partial(pipeline.patch_flag, visit_id, flag_id, payload)
        )


@router.post("/visits/{visit_id}/photo-requests", response_model=PhotoRequestView)
async def create_photo_request(
    visit_id: str,
    payload: PhotoRequestCreate,
    pipeline: PipelineDep,
    response: Response,
    principal: PrincipalDep,
) -> PhotoRequestView:
    """Ask the consultant for a missing photo; 201 on create, 200 with the open request on retry."""
    actor, actor_user = server_actor(principal, payload.actor)
    payload = payload.model_copy(update={"actor": actor, "actor_user": actor_user})
    async with _per_visit_lock(pipeline, visit_id):
        request_view, created = await anyio.to_thread.run_sync(
            functools.partial(pipeline.request_photo, visit_id, payload)
        )
    response.status_code = 201 if created else 200
    return request_view


@router.get("/visits/{visit_id}/photo-requests", response_model=list[PhotoRequestView])
def list_photo_requests(visit_id: str, pipeline: PipelineDep) -> list[PhotoRequestView]:
    """List the visit's open photo requests (fulfilled ones drop out once a photo is attached)."""
    return pipeline.list_photo_requests(visit_id)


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
        next_task: asyncio.Task[tuple[str, SSEEventPayload]] | None = None
        try:
            while True:
                if await request.is_disconnected():
                    break
                if next_task is None:
                    next_task = asyncio.create_task(subscription.__anext__())
                done, _ = await asyncio.wait({next_task}, timeout=heartbeat_seconds)
                if not done:
                    if await request.is_disconnected():
                        break
                    # SSE comment keepalive preserves the browser's Last-Event-ID cursor.
                    yield ": keepalive\n\n"
                    continue
                completed = next_task
                next_task = None
                try:
                    event_id, event_payload = completed.result()
                except (StopAsyncIteration, asyncio.CancelledError):
                    break
                yield _format_sse_frame(event_id, event_payload)
                emitted += 1
                if max_events is not None and emitted >= max_events:
                    break
        finally:
            if next_task is not None and not next_task.done():
                next_task.cancel()
                with contextlib.suppress(asyncio.CancelledError, StopAsyncIteration):
                    await next_task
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
# Pre-visit preview, sync pack, audit log, checklists, eval, voice note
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
    """Return ClickHouse calibration + leaderboard, plus the latest eval visits run.

    ``latest_run_source`` says where ``latest_run`` came from: ``clickhouse`` or
    ``fallback_json`` (ClickHouse unavailable or empty).
    """
    async_getter = getattr(pipeline.ch_store, "get_eval_summary_async", None)
    if callable(async_getter):
        summary = await async_getter(suite_id=suite_id)
    else:
        summary = await anyio.to_thread.run_sync(
            functools.partial(pipeline.ch_store.get_eval_summary, suite_id=suite_id)
        )
    # local import keeps this handler's change self-contained (routes.py is edited in parallel)
    from app.adapters.clickhouse_store import DEFAULT_EVAL_SUITE_ID

    latest_getter = getattr(pipeline.ch_store, "latest_eval_run", None)
    if callable(latest_getter):
        latest = await anyio.to_thread.run_sync(
            latest_getter, suite_id or DEFAULT_EVAL_SUITE_ID
        )
        summary = {
            **summary,
            "latest_run": latest.get("run"),
            "latest_run_source": latest.get("source"),
        }
    return summary


@router.post("/visits/{visit_id}/voice-note", dependencies=[Depends(require_api_token)])
async def upload_visit_voice_note(
    visit_id: str,
    pipeline: PipelineDep,
    audio: Annotated[UploadFile, File(...)],
    language: Annotated[str, Form()] = "de",
    speaker: Annotated[str, Form()] = "consultant",
    sample_rate: Annotated[int, Form()] = 24_000,
    defer_recompute: Annotated[bool, Query()] = False,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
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
            effective_key = idempotency_key or f"voice-note:{visit_id}:{note_id}"
            envelope = D2EventEnvelope(
                event_id=f"evt-{note_id}",
                visit_id=visit_id,
                idempotency_key=effective_key,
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
                functools.partial(
                    pipeline.sync_events,
                    visit_id,
                    SyncBatchRequest(events=[envelope], defer_recompute=defer_recompute),
                )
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
