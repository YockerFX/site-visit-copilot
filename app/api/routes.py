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
from pydantic import BaseModel, Field

from app import config, security
from app.accounts import Principal
from app.adapters.visit_store import SAFE_VISIT_ID_RE as VISIT_STORE_SAFE_ID_RE
from app.adapters.visit_store import VisitEvent
from app.auth import get_principal
from app.contracts.app_ios import (
    AppSyncBatch,
    AppSyncResponse,
    FollowUpOut,
    PhotoRequestIn,
    PhotoRequestOut,
    SubmitVisitRequest,
    SubmitVisitResponse,
    VisitPacketOut,
)
from app.contracts.d2_ingest import (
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
    ReonicStrictExport,
    SSEEventPayload,
    VisitSummaryView,
)
from app.pipeline import app_contract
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
    # why the planner overrode the pipeline value; lands in the audit trail
    note: str | None = Field(default=None, max_length=300)


class BatchCreateVisitsRequest(BaseModel):
    """Wave 3 batch visit intake payload (up to 50 visits per batch)."""

    visits: list[D1Intake] = Field(min_length=1, max_length=50)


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
# Identity always comes from the session, never from the request body.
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
    defer_recompute: Annotated[bool, Query()] = False,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", max_length=128)] = None,
) -> PhotoCapturePayload:
    """Validate and store a site photo or PDF attachment with magic-byte and idempotency guards."""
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
                hint_part_id=hint_part_id,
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


@router.post("/visits/{visit_id}/sync", response_model=AppSyncResponse)
async def sync_visit_events(
    visit_id: str,
    raw_payload: Annotated[dict[str, Any], Body(...)],
    pipeline: PipelineDep,
) -> AppSyncResponse:
    """Ingest a capture batch in either shape.

    ``{events: [...]}`` is the D2 envelope batch; ``{client_batch_id, answers, photos, audio,
    draft_facts}`` is the iOS app batch. A body that matches neither (or both) is rejected.
    """
    from pydantic import ValidationError as PydanticValidationError

    has_events = "events" in raw_payload
    has_app_shape = "client_batch_id" in raw_payload
    if has_events == has_app_shape:
        raise RequestValidationError(
            [
                {
                    "loc": ("body",),
                    "msg": "Send either `events` (D2 batch) or `client_batch_id` (app batch), not both or neither.",
                    "type": "value_error",
                }
            ]
        )
    try:
        if has_events:
            legacy = SyncBatchRequest.model_validate(raw_payload)
        else:
            app_batch = AppSyncBatch.model_validate(raw_payload)
    except PydanticValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc

    async with _per_visit_lock(pipeline, visit_id):
        if has_events:
            ack = await anyio.to_thread.run_sync(
                functools.partial(pipeline.sync_events, visit_id, legacy)
            )
            followups = await anyio.to_thread.run_sync(
                functools.partial(pipeline.get_followups, visit_id)
            )
            return AppSyncResponse(
                **ack.model_dump(),
                accepted=not ack.rejected_event_ids,
                followups=followups,
            )
        return await anyio.to_thread.run_sync(
            functools.partial(pipeline.sync_app_batch, visit_id, app_batch)
        )


@router.get("/visits/{visit_id}/packet", response_model=VisitPacketOut)
def get_packet(
    visit_id: str,
    pipeline: PipelineDep,
    job_types: Annotated[str | None, Query(max_length=128)] = None,
) -> VisitPacketOut:
    """Capture form for the iOS app, built from the standard form (comma-separated job types)."""
    parsed: list[str] = []
    if job_types:
        parsed = list(dict.fromkeys(p.strip() for p in job_types.split(",") if p.strip()))
        bad = [p for p in parsed if p not in app_contract.VALID_JOB_TYPES]
        if bad:
            raise HTTPException(
                status_code=422,
                detail={
                    "error_code": "VALIDATION_ERROR",
                    "message": f"Unknown job type; allowed: {', '.join(app_contract.VALID_JOB_TYPES)}.",
                },
            )
    return pipeline.get_packet(visit_id, parsed)


@router.get("/visits/{visit_id}/followups", response_model=list[FollowUpOut])
def get_followups(visit_id: str, pipeline: PipelineDep) -> list[FollowUpOut]:
    """Ranked list of what is still missing before the consultant leaves (max 5)."""
    return pipeline.get_followups(visit_id)


@router.post("/visits/{visit_id}/requests", status_code=201, response_model=PhotoRequestOut)
async def create_photo_request(
    visit_id: str, payload: PhotoRequestIn, pipeline: PipelineDep, principal: PrincipalDep
) -> PhotoRequestOut:
    """Planner asks Uwe for a missing photo; shows up as a priority-1 follow-up in the app."""
    async with _per_visit_lock(pipeline, visit_id):
        return await anyio.to_thread.run_sync(
            functools.partial(
                pipeline.create_photo_request, visit_id, payload, actor_name=principal.username
            )
        )


@router.get("/visits/{visit_id}/requests", response_model=list[PhotoRequestOut])
def list_photo_requests(visit_id: str, pipeline: PipelineDep) -> list[PhotoRequestOut]:
    """Planner requests of this visit with status requested|received."""
    return pipeline.list_photo_requests(visit_id)


@router.post("/visits/{visit_id}/submit", response_model=SubmitVisitResponse)
async def submit_visit(
    visit_id: str,
    payload: SubmitVisitRequest,
    pipeline: PipelineDep,
    principal: PrincipalDep,
) -> SubmitVisitResponse:
    """Record the consultant's submission; overridden flags stay open and are marked for the planner."""
    async with _per_visit_lock(pipeline, visit_id):
        return await anyio.to_thread.run_sync(
            functools.partial(
                pipeline.submit_visit, visit_id, payload, actor_name=principal.username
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
    # client-sent actor / resolved_by are ignored: the session decides who edits
    raw_payload = {**raw_payload, "actor": principal.actor_role, "resolved_by": principal.actor_role}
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
            if compat.note and compat.note.strip():
                parsed_patch = parsed_patch.model_copy(update={"note": compat.note.strip()})
        else:
            from pydantic import ValidationError as PydanticValidationError

            try:
                parsed_patch = ItemPatchRequest.model_validate(
                    {k: v for k, v in raw_payload.items() if k != "resolved_by"}
                )
            except PydanticValidationError as exc:
                raise RequestValidationError(exc.errors()) from exc

        return await anyio.to_thread.run_sync(
            functools.partial(
                pipeline.patch_item,
                visit_id,
                item_id,
                parsed_patch,
                idempotency_key=idempotency_key,
                actor_name=principal.username,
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
    async with _per_visit_lock(pipeline, visit_id):
        return await anyio.to_thread.run_sync(
            functools.partial(
                pipeline.patch_flag,
                visit_id,
                flag_id,
                payload.model_copy(update={"actor": principal.actor_role}),
                actor_name=principal.username,
            )
        )


@router.get("/visits/{visit_id}/events")
async def stream_visit_events(
    visit_id: str,
    request: Request,
    pipeline: PipelineDep,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID", max_length=128)] = None,
    heartbeat_seconds: Annotated[float, Query(ge=0.5, le=120.0)] = 15.0,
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
