"""End-to-end VisitPipeline orchestrator with disk persistence, EXIF stripping, and SSE emission."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import threading
import time
import uuid
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pillow_heif
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import ValidationError

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = 40_000_000

from app import config
from app.adapters.clickhouse_store import ClickHouseStore
from app.adapters.protocols import ClickHouseStoreProtocol
from app.adapters.stub_ui_sse import InMemoryEventBus
from app.adapters.visit_store import (
    SAFE_VISIT_ID_RE as VISIT_STORE_SAFE_ID_RE,
)
from app.adapters.visit_store import (
    VisitEvent,
    VisitEventType,
    VisitStore,
)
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
from app.contracts.common import utc_now
from app.contracts.d2_ingest import (
    CopilotFeedView,
    D2EventEnvelope,
    PhotoCapturePayload,
    SyncBatchRequest,
    SyncBatchResponse,
    SyncPackResponse,
    TranscriptChunkPayload,
    VisionObservationPayload,
    VoiceNotePayload,
)
from app.contracts.reonic_schema import (
    CheckboxItem,
    CheckboxPart,
    Checklist,
    ChecklistBlock,
    ChecklistSegment,
    FreetextItem,
    ImageItem,
    ImagePart,
    RadioItem,
    RadioPart,
    SignatureItem,
    TitleItem,
)
from app.contracts.ui_views import (
    ChecklistYView,
    CompiledDecisionBatch,
    D1Intake,
    D3InsightCard,
    FlagPatchRequest,
    FlagView,
    FlywheelProvenance,
    ItemPatchRequest,
    ItemView,
    PipelineStageTrace,
    ReonicStrictExport,
    SSEEventPayload,
    VisitSummaryView,
)
from app.pipeline import ai_layer_bridge, app_contract
from app.pipeline.adjudicator import Decision1Adjudicator
from app.pipeline.checklist_compiler import (
    DEFAULT_STATIC_MAPPING_PATH,
    ChecklistCompiler,
    CompiledChecklist,
)
from app.pipeline.d2_ingest import D2Ingestor
from app.pipeline.d3_engine import D3Engine, wilson_ci_lower
from app.pipeline.facts import CanonicalFactStore, FactCandidate
from app.pipeline.projector import ChecklistProjector, VisitState
from app.pipeline.rules_dag import DeterministicRulesEngine
from app.security import safe_upload_path, validate_upload_bytes

log = logging.getLogger("orchestrator")

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STORAGE_DIR = REPO_ROOT / "data" / "visits"
DEFAULT_CHECKLIST_ID = "reonic_h360_offer_en"

_SAFE_VISIT_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_ALLOWED_PHOTO_MIMES: frozenset[str] = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/heic",
        "application/pdf",
    }
)
_PILLOW_PROCESSABLE_MIMES: dict[str, tuple[str, str]] = {
    "image/jpeg": ("JPEG", "image/jpeg"),
    "image/png": ("PNG", "image/png"),
    "image/webp": ("WEBP", "image/webp"),
    "image/heic": ("JPEG", "image/jpeg"),
}


# ---------------------------------------------------------------------------
# Domain Exceptions (mapped to 400 / 404 / 409 / 413 / 415 in FastAPI routes)
# ---------------------------------------------------------------------------


class VisitNotFoundError(Exception):
    """Raised when a requested visit_id does not exist."""

    def __init__(self, visit_id: str) -> None:
        self.visit_id = visit_id
        super().__init__(f"Visit {visit_id!r} not found.")


class ItemNotFoundError(Exception):
    """Raised when a requested item_id does not exist in a visit."""

    def __init__(self, visit_id: str, item_id: str) -> None:
        self.visit_id = visit_id
        self.item_id = item_id
        super().__init__(f"Item {item_id!r} not found in visit {visit_id!r}.")


class FlagNotFoundError(Exception):
    """Raised when a requested flag_id does not exist in a visit."""

    def __init__(self, visit_id: str, flag_id: str) -> None:
        self.visit_id = visit_id
        self.flag_id = flag_id
        super().__init__(f"Flag {flag_id!r} not found in visit {visit_id!r}.")


class PhotoNotFoundError(Exception):
    """Raised when a requested photo_id does not exist in a visit."""

    def __init__(self, visit_id: str, photo_id: str) -> None:
        self.visit_id = visit_id
        self.photo_id = photo_id
        super().__init__(f"Photo {photo_id!r} not found in visit {visit_id!r}.")


class RevisionConflictError(Exception):
    """Raised on optimistic-concurrency mismatch during PATCH /items/{item_id}."""

    def __init__(self, item_id: str, expected: int, actual: int) -> None:
        self.item_id = item_id
        self.expected = expected
        self.actual = actual
        super().__init__(
            f"Revision conflict on item {item_id!r}: expected {expected}, actual {actual}."
        )


class ValidationDomainError(Exception):
    """Domain-level validation or business-rule error mapped to HTTP 400 / 413 / 422."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "BAD_REQUEST",
        detail: dict[str, Any] | None = None,
    ) -> None:
        self.message = message
        self.error_code = error_code
        self.detail = detail
        super().__init__(message)


class UnsupportedMediaTypeError(ValidationDomainError):
    """Raised when an upload fails extension or magic-byte verification (HTTP 415)."""

    def __init__(
        self,
        message: str,
        *,
        detail: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            error_code="UNSUPPORTED_MEDIA_TYPE",
            detail=detail,
        )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _is_mock_gemini() -> bool:
    raw = os.environ.get("MOCK_GEMINI")
    if raw is not None:
        return raw.strip() == "1"
    return config.MOCK_GEMINI


def _validate_visit_id(visit_id: str) -> str:
    cleaned = visit_id.strip()
    if not cleaned or not _SAFE_VISIT_ID_RE.match(cleaned) or ".." in cleaned:
        raise ValidationDomainError(
            f"Invalid visit_id {visit_id!r}.",
            error_code="BAD_REQUEST",
        )
    return cleaned


def _strip_exif_and_transpose(data: bytes, mime_type: str) -> tuple[bytes, str]:
    """Strip EXIF/GPS metadata and re-encode images (fail closed); pass PDFs through."""
    if mime_type == "application/pdf":
        return data, "application/pdf"

    target = _PILLOW_PROCESSABLE_MIMES.get(mime_type)
    if target is None:
        raise UnsupportedMediaTypeError(f"Unsupported image MIME type: {mime_type!r}")
    fmt, out_mime = target
    max_pixels = Image.MAX_IMAGE_PIXELS or 40_000_000

    try:
        with Image.open(io.BytesIO(data)) as raw_img:
            width, height = raw_img.size
            if width * height > max_pixels:
                raise ValidationDomainError(
                    f"Image dimensions {width}x{height} exceed maximum allowed pixels ({max_pixels}).",
                    error_code="PAYLOAD_TOO_LARGE",
                )
            raw_img.load()
            transposed = ImageOps.exif_transpose(raw_img)
            transposed.info.clear()
            out = io.BytesIO()
            if fmt == "JPEG":
                if transposed.mode in ("RGBA", "LA", "PA"):
                    rgba = transposed.convert("RGBA")
                    bg = Image.new("RGB", rgba.size, (255, 255, 255))
                    bg.paste(rgba, mask=rgba.getchannel("A"))
                    rgb_img = bg
                elif transposed.mode not in ("RGB", "L"):
                    rgb_img = transposed.convert("RGB")
                else:
                    rgb_img = transposed
                rgb_img.save(out, format="JPEG", quality=92)
            elif fmt == "PNG":
                transposed.save(out, format="PNG")
            else:
                transposed.save(out, format="WEBP", quality=90)
            cleaned = out.getvalue()
            if not cleaned:
                raise UnsupportedMediaTypeError("Image re-encoding produced empty output.")
            return cleaned, out_mime
    except Image.DecompressionBombError as exc:
        raise ValidationDomainError(
            "Image exceeds maximum allowed pixel count.",
            error_code="PAYLOAD_TOO_LARGE",
        ) from exc
    except (OSError, ValueError, UnidentifiedImageError, SyntaxError) as exc:
        raise UnsupportedMediaTypeError("Unable to decode or re-encode uploaded image.") from exc


def _build_checklist_from_static_mapping(mapping_path: Path) -> Checklist:
    """Fallback Reonic Checklist builder from app/mappings/reonic_h360_offer_en.json."""
    raw = json.loads(mapping_path.read_text(encoding="utf-8"))
    blocks_map: dict[tuple[int, str], dict[tuple[int, str], list[Any]]] = {}

    for entry in raw.get("items", []):
        b_key = (int(entry["block_index"]), str(entry["block_name"]))
        s_key = (int(entry["segment_index"]), str(entry["segment_name"]))
        item_type = str(entry["item_type"])
        item_id = str(entry["item_id"])
        title = str(entry["title"])
        required = bool(entry.get("required", False))
        parts_raw = entry.get("parts", [])

        item_obj: Any
        if item_type == "Radio":
            item_obj = RadioItem(
                id=item_id,
                title=title,
                required=required,
                parts=[RadioPart(id=str(p["part_id"]), text=str(p["label"])) for p in parts_raw],
            )
        elif item_type == "Checkbox":
            item_obj = CheckboxItem(
                id=item_id,
                title=title,
                parts=[
                    CheckboxPart(
                        id=str(p["part_id"]),
                        text=str(p["label"]),
                        required=bool(p.get("required", False)),
                    )
                    for p in parts_raw
                ],
            )
        elif item_type == "Image":
            item_obj = ImageItem(
                id=item_id,
                title=title,
                parts=[
                    ImagePart(
                        id=str(p["part_id"]),
                        title=str(p["label"]),
                        required=bool(p.get("required", False)),
                        maxAttachments=int(p.get("max_attachments") or 10),
                        allowedAttachmentType=p.get("allowed_attachment_type") or "Image",
                    )
                    for p in parts_raw
                ],
            )
        elif item_type == "Freetext":
            item_obj = FreetextItem(id=item_id, title=title, required=required)
        elif item_type == "Signature":
            item_obj = SignatureItem(
                id=item_id,
                title=title,
                required=required,
                locksSegment=bool(entry.get("locks_segment", False)),
                signingPersonType=entry.get("signing_person_type") or "User",
            )
        else:
            item_obj = TitleItem(id=item_id, title=title)

        blocks_map.setdefault(b_key, {}).setdefault(s_key, []).append(item_obj)

    blocks: list[ChecklistBlock] = []
    for (_, b_name), segs in sorted(blocks_map.items(), key=lambda kv: kv[0][0]):
        segments: list[ChecklistSegment] = []
        for (_, s_name), items in sorted(segs.items(), key=lambda kv: kv[0][0]):
            segments.append(
                ChecklistSegment(
                    name=s_name,
                    textColor="#111827",
                    backgroundColor="#F3F4F6",
                    items=items,
                )
            )
        blocks.append(
            ChecklistBlock(
                name=b_name,
                textColor="#111827",
                backgroundColor="#E5E7EB",
                segments=segments,
            )
        )

    return Checklist(
        name=str(raw.get("checklist_id") or DEFAULT_CHECKLIST_ID),
        type=raw.get("checklist_type") or "h360Offer",
        blocks=blocks,
    )


def _compiled_stats_dict(compiled: CompiledChecklist) -> dict[str, Any]:
    return {
        "checklist_id": compiled.checklist_id,
        "checklist_type": compiled.checklist.type,
        "template_sha256": compiled.template_sha256,
        "used_static_mapping": compiled.used_static_mapping,
        "stats": {
            "blocks": len(compiled.checklist.blocks),
            "segments": sum(len(b.segments) for b in compiled.checklist.blocks),
            "total_items": compiled.total_items,
            "fillable_items": compiled.fillable_item_count,
            "signature_items": compiled.signature_item_count,
            "display_only_items": compiled.display_only_item_count,
            "image_slots": compiled.image_slot_count,
            "duplicate_groups": len(compiled.duplicate_groups),
        },
    }


def _item_fingerprint(item: ItemView) -> tuple[Any, ...]:
    """Stable comparable signature of an ItemView to detect value/status changes."""
    return (
        item.status.value,
        item.visible,
        item.selected_part_id,
        item.text_value,
        item.locked_by_user,
        tuple(
            (p.part_id, p.checked, tuple(p.attachment_ids), p.status.value)
            for p in item.parts
        ),
        tuple(r.value for r in item.review_reasons),
    )


def _collect_item_fingerprints(checklist_y: ChecklistYView | None) -> dict[str, tuple[Any, ...]]:
    if checklist_y is None:
        return {}
    result: dict[str, tuple[Any, ...]] = {}
    for block in checklist_y.blocks:
        for segment in block.segments:
            for item in segment.items:
                result[item.item_id] = _item_fingerprint(item)
    return result


def _find_item_in_y(checklist_y: ChecklistYView, item_id: str) -> ItemView | None:
    for block in checklist_y.blocks:
        for segment in block.segments:
            for item in segment.items:
                if item.item_id == item_id:
                    return item
    return None


def _find_flag_in_y(checklist_y: ChecklistYView, flag_id: str) -> FlagView | None:
    for flag in checklist_y.flags:
        if flag.flag_id == flag_id:
            return flag
    # Convenience fallback: match by d3_fact_id or rule_code if caller passed those.
    for flag in checklist_y.flags:
        if flag.d3_fact_id == flag_id or flag.rule_code == flag_id:
            return flag
    return None


# ---------------------------------------------------------------------------
# VisitPipeline Orchestrator
# ---------------------------------------------------------------------------


class VisitPipeline:
    """Thread-safe orchestrator coordinating D3, D2 ingest, rules, adjudication, projection, and SSE."""

    def __init__(
        self,
        ch_store: ClickHouseStoreProtocol | None = None,
        compiler: ChecklistCompiler | None = None,
        event_bus: InMemoryEventBus | None = None,
        storage_dir: str | Path | None = None,
        visit_store: VisitStore | None = None,
    ) -> None:
        self.ch_store: ClickHouseStoreProtocol = ch_store or ClickHouseStore()
        self.compiler: ChecklistCompiler = compiler or ChecklistCompiler()
        self.event_bus: InMemoryEventBus = event_bus or InMemoryEventBus()
        self.storage_dir: Path = (
            Path(storage_dir) if storage_dir is not None else DEFAULT_STORAGE_DIR
        )
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.visit_store: VisitStore = visit_store or VisitStore(
            base_dir=self.storage_dir,
            fsync=True,
            redact_event_pii=True,
            redact_snapshot_pii=False,
        )

        self.projector: ChecklistProjector = ChecklistProjector()
        self.rules_engine: DeterministicRulesEngine = DeterministicRulesEngine()
        self.adjudicator: Decision1Adjudicator = Decision1Adjudicator(self.ch_store)
        self.ingestor: D2Ingestor = D2Ingestor()
        # Override point for tests; None means the real Gemini client of the AI layer.
        self.ai_call: Callable[..., dict] | None = None

        self._lock = threading.RLock()
        self._checklists: dict[str, CompiledChecklist] = {}
        self._visits: dict[str, VisitState] = {}

        default_compiled = self._load_default_checklist()
        self._checklists[DEFAULT_CHECKLIST_ID] = default_compiled
        self.d3_engine: D3Engine = D3Engine(
            store=self.ch_store,
            compiler=self.compiler,
            compiled_checklist=default_compiled,
        )
        self._load_persisted_visits()

    def _load_default_checklist(self) -> CompiledChecklist:
        """Load and compile Reonic's default h360Offer checklist (read-only external path or fallback)."""
        candidates: list[Path] = []
        env_path = os.environ.get("REONIC_CHECKLIST_PATH", "").strip()
        if env_path:
            candidates.append(Path(env_path))
        candidates.append(REPO_ROOT.parent / "data_reonic_big_hack" / "checklist.example.en.json")

        for path in candidates:
            if path.is_file():
                try:
                    return self.compiler.compile_file(path, checklist_id=DEFAULT_CHECKLIST_ID)
                except (OSError, ValueError, KeyError, json.JSONDecodeError, ValidationError) as exc:
                    log.warning(
                        "Failed to compile checklist %s (%s)",
                        DEFAULT_CHECKLIST_ID,
                        type(exc).__name__,
                    )

        fallback_checklist = _build_checklist_from_static_mapping(DEFAULT_STATIC_MAPPING_PATH)
        return self.compiler.compile(fallback_checklist, checklist_id=DEFAULT_CHECKLIST_ID)

    def _resolve_compiled_checklist(
        self,
        checklist_id: str,
        checklist_override: Checklist | None = None,
    ) -> CompiledChecklist:
        if checklist_override is not None:
            compiled = self.compiler.compile(checklist_override, checklist_id=checklist_id)
            return compiled
        cached = self._checklists.get(checklist_id)
        if cached is not None:
            return cached
        return self._checklists[DEFAULT_CHECKLIST_ID]

    def _visit_dir(self, visit_id: str) -> Path:
        safe_id = _validate_visit_id(visit_id)
        root = self.storage_dir.resolve()
        target = (root / safe_id).resolve()
        if not target.is_relative_to(root):
            raise ValidationDomainError("Resolved visit directory escapes storage root.")
        return target

    def _media_dir(self, visit_id: str) -> Path:
        return self._visit_dir(visit_id) / "media"

    def _state_path(self, visit_id: str) -> Path:
        return self._visit_dir(visit_id) / "state.json"

    def _persist_visit(self, state: VisitState) -> None:
        """Atomically persist VisitState JSON to ``storage_dir/<visit_id>/state.json``."""
        visit_dir = self._visit_dir(state.visit_id)
        visit_dir.mkdir(parents=True, exist_ok=True)
        payload: dict[str, Any] = {
            "visit_id": state.visit_id,
            "checklist_id": state.checklist_id,
            "visit_revision": state.visit_revision,
            "created_at": state.created_at.isoformat(),
            "updated_at": state.updated_at.isoformat(),
            "intake": state.intake.model_dump(mode="json"),
            "checklist": state.compiled.checklist.model_dump(mode="json"),
            "fact_store": state.fact_store.to_dict(),
            "compiled_batch": (
                state.compiled_batch.model_dump(mode="json")
                if state.compiled_batch is not None
                else None
            ),
            "d3_insights": [c.model_dump(mode="json") for c in state.d3_insights],
            "photos": {k: v.model_dump(mode="json") for k, v in state.photos.items()},
            "photo_idempotency": dict(state.photo_idempotency),
            "vision_observations": [
                obs.model_dump(mode="json") for obs in state.vision_observations
            ],
            "seen_sync_keys": sorted(state.seen_sync_keys),
            "patch_idempotency": state.patch_idempotency,
            "item_revisions": state.item_revisions,
            "manual_overrides": state.manual_overrides,
            "flag_dispositions": {
                fid: {
                    "status": d["status"],
                    "resolved_by": d.get("resolved_by"),
                    "resolved_at": (
                        d["resolved_at"].isoformat()
                        if isinstance(d.get("resolved_at"), datetime)
                        else d.get("resolved_at")
                    ),
                    "resolution_note": d.get("resolution_note"),
                    "flywheel_provenance": (
                        d["flywheel_provenance"].model_dump(mode="json")
                        if isinstance(d.get("flywheel_provenance"), FlywheelProvenance)
                        else d.get("flywheel_provenance")
                    ),
                }
                for fid, d in state.flag_dispositions.items()
            },
            "submission": state.submission,
            "photo_requests": state.photo_requests,
            "pipeline_traces": [t.model_dump(mode="json") for t in state.pipeline_traces[-50:]],
        }
        state_file = self._state_path(state.visit_id)
        tmp_file = state_file.with_suffix(".json.tmp")
        tmp_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp_file, state_file)

    def _mirror_to_visit_store(
        self,
        state: VisitState,
        checklist_y: ChecklistYView,
        *,
        event_type: VisitEventType,
        idempotency_key: str | None = None,
        event_payload: dict[str, Any] | None = None,
        is_create: bool = False,
    ) -> None:
        """Mirror canonical ChecklistYView snapshot + PII-redacted audit event into VisitStore."""
        if not VISIT_STORE_SAFE_ID_RE.fullmatch(state.visit_id):
            return
        try:
            if is_create and not self.visit_store.has_visit(state.visit_id):
                self.visit_store.create_visit(checklist_y, idempotency_key=idempotency_key)
            else:
                self.visit_store.save_snapshot(
                    checklist_y,
                    event_type=event_type,
                    event_payload=event_payload,
                    idempotency_key=idempotency_key,
                    bump_revision=False,
                )
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "VisitStore mirror skipped for %s (%s): %s",
                state.visit_id,
                event_type,
                type(exc).__name__,
            )

    def _load_single_visit(self, state_file: Path) -> VisitState | None:
        try:
            raw = json.loads(state_file.read_text(encoding="utf-8"))
            intake = D1Intake.model_validate(raw["intake"])
            checklist_id = str(raw.get("checklist_id") or intake.checklist_id)
            raw_checklist = raw.get("checklist")
            if raw_checklist is not None:
                compiled = self.compiler.compile(raw_checklist, checklist_id=checklist_id)
            else:
                compiled = self._resolve_compiled_checklist(checklist_id)

            fact_store = CanonicalFactStore.from_dict(raw.get("fact_store") or {})
            fact_store.bind_canonical_to_items(compiled.canonical_to_items)

            compiled_batch = (
                CompiledDecisionBatch.model_validate(raw["compiled_batch"])
                if raw.get("compiled_batch")
                else None
            )
            d3_insights = [
                D3InsightCard.model_validate(card) for card in (raw.get("d3_insights") or [])
            ]
            photos = {
                k: PhotoCapturePayload.model_validate(v)
                for k, v in (raw.get("photos") or {}).items()
            }
            vision_obs = [
                VisionObservationPayload.model_validate(obs)
                for obs in (raw.get("vision_observations") or [])
            ]
            traces = [
                PipelineStageTrace.model_validate(tr)
                for tr in (raw.get("pipeline_traces") or [])
            ]

            flag_disps: dict[str, dict[str, Any]] = {}
            for fid, d in (raw.get("flag_dispositions") or {}).items():
                fp = (
                    FlywheelProvenance.model_validate(d["flywheel_provenance"])
                    if d.get("flywheel_provenance")
                    else None
                )
                resolved_at = (
                    datetime.fromisoformat(d["resolved_at"])
                    if isinstance(d.get("resolved_at"), str)
                    else d.get("resolved_at")
                )
                flag_disps[fid] = {
                    "status": d["status"],
                    "resolved_by": d.get("resolved_by"),
                    "resolved_at": resolved_at,
                    "resolution_note": d.get("resolution_note"),
                    "flywheel_provenance": fp,
                }

            state = VisitState(
                visit_id=str(raw["visit_id"]),
                checklist_id=checklist_id,
                intake=intake,
                compiled=compiled,
                fact_store=fact_store,
                visit_revision=int(raw.get("visit_revision", 1)),
                created_at=datetime.fromisoformat(raw["created_at"]),
                updated_at=datetime.fromisoformat(raw["updated_at"]),
                compiled_batch=compiled_batch,
                d3_insights=d3_insights,
                photos=photos,
                photo_idempotency=dict(raw.get("photo_idempotency") or {}),
                vision_observations=vision_obs,
                seen_sync_keys=set(raw.get("seen_sync_keys") or []),
                patch_idempotency=dict(raw.get("patch_idempotency") or {}),
                item_revisions={
                    str(k): int(v) for k, v in (raw.get("item_revisions") or {}).items()
                },
                manual_overrides=dict(raw.get("manual_overrides") or {}),
                flag_dispositions=flag_disps,
                submission=raw.get("submission") if isinstance(raw.get("submission"), dict) else None,
                photo_requests=[r for r in (raw.get("photo_requests") or []) if isinstance(r, dict)],
                pipeline_traces=traces,
            )
            # Rehydrate deterministic rules + projection cleanly without bumping visit_revision.
            self._recompute_state(
                state,
                run_adjudicator=bool(state.vision_observations or state.fact_store.all_records()),
                bump_revision=False,
            )
            return state
        except (OSError, ValueError, KeyError, json.JSONDecodeError, ValidationError) as exc:
            log.warning(
                "Skipping corrupt visit state for visit %s (%s)",
                state_file.parent.name,
                type(exc).__name__,
            )
            return None

    def _load_persisted_visits(self) -> None:
        if not self.storage_dir.is_dir():
            return
        for entry in sorted(self.storage_dir.iterdir()):
            state_file = entry / "state.json"
            if entry.is_dir() and state_file.is_file():
                loaded = self._load_single_visit(state_file)
                if loaded is not None:
                    self._visits[loaded.visit_id] = loaded

    def _get_state(self, visit_id: str) -> VisitState:
        safe_id = _validate_visit_id(visit_id)
        state = self._visits.get(safe_id)
        if state is not None:
            return state
        state_file = self._state_path(safe_id)
        if state_file.is_file():
            loaded = self._load_single_visit(state_file)
            if loaded is not None:
                self._visits[safe_id] = loaded
                return loaded
        raise VisitNotFoundError(visit_id)

    def _human_signed_item_ids(self, state: VisitState) -> set[str]:
        return {
            item_id
            for item_id, ov in state.manual_overrides.items()
            if ov.get("signed") is True
        }

    def _recompute_state(
        self,
        state: VisitState,
        *,
        run_adjudicator: bool = True,
        bump_revision: bool = True,
        skip_item_rev_bump: set[str] | None = None,
    ) -> tuple[ChecklistYView, CopilotFeedView, list[str]]:
        """Run single coalesced recompute: rules_dag -> adjudicator -> projector."""
        before_fp = _collect_item_fingerprints(state.last_checklist_y)

        attachments_by_part = self.projector._collect_photo_attachments(state)
        filled_parts = self.projector._collect_filled_parts(state, attachments_by_part)

        t_rules = time.perf_counter()
        rules_res = self.rules_engine.evaluate(
            visit_id=state.visit_id,
            compiled=state.compiled,
            fact_store=state.fact_store,
            intake=state.intake,
            vision_observations=state.vision_observations,
            filled_parts=filled_parts,
            d3_batch=state.compiled_batch,
        )
        rules_ms = round((time.perf_counter() - t_rules) * 1000.0, 3)
        state.rules_result = rules_res
        state.pipeline_traces.append(
            PipelineStageTrace(
                stage="rules_dag",
                status="ok",
                elapsed_ms=rules_ms,
                detail=f"{len(rules_res.flags)} deterministic flags evaluated",
            )
        )

        if run_adjudicator:
            t_adj = time.perf_counter()
            adj_res = self.adjudicator.adjudicate(
                visit_id=state.visit_id,
                compiled=state.compiled,
                fact_store=state.fact_store,
                rules_result=rules_res,
                d3_batch=state.compiled_batch,
                vision_observations=state.vision_observations,
                intake=state.intake,
                human_signed_item_ids=self._human_signed_item_ids(state),
            )
            adj_ms = round((time.perf_counter() - t_adj) * 1000.0, 3)
            state.adjudication_result = adj_res
            if adj_res.decision_traces:
                state.pipeline_traces.extend(adj_res.decision_traces)
            else:
                state.pipeline_traces.append(
                    PipelineStageTrace(
                        stage="adjudicator",
                        status="ok",
                        elapsed_ms=adj_ms,
                        model_used=config.MODEL_DECISION,
                        detail=f"{len(adj_res.item_decisions)} item decisions",
                    )
                )

        if bump_revision:
            state.visit_revision += 1
            state.updated_at = utc_now()

        t_proj = time.perf_counter()
        checklist_y = self.projector.build_checklist_y(state)
        after_fp = _collect_item_fingerprints(checklist_y)

        changed_item_ids: list[str] = []
        skip = skip_item_rev_bump or set()
        if before_fp:
            for item_id, fp in after_fp.items():
                if before_fp.get(item_id) != fp:
                    changed_item_ids.append(item_id)
                    if bump_revision and item_id not in skip:
                        state.item_revisions[item_id] = state.item_revisions.get(item_id, 1) + 1
            if bump_revision and changed_item_ids:
                # Re-project once so returned ItemViews reflect bumped item_revisions.
                checklist_y = self.projector.build_checklist_y(state)

        copilot_feed = self.projector.build_copilot_feed(state, checklist_y)
        proj_ms = round((time.perf_counter() - t_proj) * 1000.0, 3)
        state.pipeline_traces.append(
            PipelineStageTrace(
                stage="projector",
                status="ok",
                elapsed_ms=proj_ms,
                detail=f"rev={state.visit_revision}, changed={len(changed_item_ids)}",
            )
        )
        # Keep trace list bounded so state.json stays compact.
        if len(state.pipeline_traces) > 50:
            state.pipeline_traces = state.pipeline_traces[-50:]
        checklist_y.pipeline_traces = list(state.pipeline_traces)

        state.last_checklist_y = checklist_y
        state.last_copilot_feed = copilot_feed
        return checklist_y, copilot_feed, changed_item_ids

    # -----------------------------------------------------------------------
    # Public API Methods (aligned 1-to-1 with FastAPI routes & eval runner)
    # -----------------------------------------------------------------------

    def has_visit(self, visit_id: str) -> bool:
        """Return True if ``visit_id`` exists in memory or persisted storage."""
        try:
            safe_id = _validate_visit_id(visit_id)
        except ValidationDomainError:
            return False
        with self._lock:
            if safe_id in self._visits:
                return True
            return self._state_path(safe_id).is_file()

    def has_photo_idempotency_key(self, visit_id: str, key: str | None) -> bool:
        """True when ``key`` already belongs to an accepted photo of ``visit_id``."""
        cleaned = key.strip() if key else ""
        if not cleaned:
            return False
        try:
            with self._lock:
                return cleaned in self._get_state(visit_id).photo_idempotency
        except (VisitNotFoundError, ValidationDomainError):
            return False

    def photo_count(self, visit_id: str) -> int:
        """Return the number of stored photos for ``visit_id`` (0 if not found)."""
        try:
            with self._lock:
                state = self._get_state(visit_id)
                return len(state.photos)
        except (VisitNotFoundError, ValidationDomainError):
            return 0

    def create_visit(
        self,
        d1: D1Intake,
        visit_id: str | None = None,
        checklist_override: Checklist | None = None,
        idempotency_key: str | None = None,
    ) -> ChecklistYView:
        """Create a visit, execute <5 ms ClickHouse D3 analysis, project Checklist Y, and persist."""
        cleaned_idem = (
            idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
        )
        with self._lock:
            if cleaned_idem is not None:
                # Persistent create-visit idempotency across retries and restarts via VisitStore.
                existing_id = self.visit_store._create_idempotency_index.get(cleaned_idem)
                if existing_id is not None and self.has_visit(existing_id):
                    return self.get_checklist_y(existing_id)

            resolved_id = (
                _validate_visit_id(visit_id)
                if visit_id is not None
                else f"visit-{uuid.uuid4().hex[:12]}"
            )
            compiled = self._resolve_compiled_checklist(
                d1.checklist_id, checklist_override=checklist_override
            )
            d3_engine = D3Engine(
                store=self.ch_store,
                compiler=self.compiler,
                compiled_checklist=compiled,
            )
            compiled_batch = d3_engine.analyze_pre_visit(visit_id=resolved_id, d1=d1)

            fact_store = CanonicalFactStore(canonical_to_items=compiled.canonical_to_items)
            now = utc_now()
            state = VisitState(
                visit_id=resolved_id,
                checklist_id=compiled.checklist_id,
                intake=d1,
                compiled=compiled,
                fact_store=fact_store,
                visit_revision=1,
                created_at=now,
                updated_at=now,
                compiled_batch=compiled_batch,
                d3_insights=[c.model_copy(deep=True) for c in compiled_batch.insights],
                pipeline_traces=[
                    PipelineStageTrace(
                        stage="d3_engine",
                        status="ok",
                        elapsed_ms=compiled_batch.server_elapsed_ms,
                        detail=(
                            f"mode={compiled_batch.engine_mode}, "
                            f"questions={len(compiled_batch.questions)}, "
                            f"insights={len(compiled_batch.insights)}"
                        ),
                    )
                ],
            )
            checklist_y, _, _ = self._recompute_state(
                state, run_adjudicator=False, bump_revision=False
            )
            self._visits[resolved_id] = state
            self._persist_visit(state)
            self._mirror_to_visit_store(
                state,
                checklist_y,
                event_type="visit_created",
                idempotency_key=cleaned_idem,
                is_create=True,
            )

            if state.d3_insights:
                self.event_bus.publish_sync(
                    SSEEventPayload(
                        event_type="d3_update",
                        visit_id=resolved_id,
                        visit_revision=state.visit_revision,
                        d3_insights=list(state.d3_insights),
                        message="Pre-visit D3 analysis compiled.",
                    )
                )
            return checklist_y

    def create_visits_batch(self, intakes: list[D1Intake]) -> list[ChecklistYView]:
        """Batch-create up to 50 visits with pre-visit ClickHouse D3 compilation."""
        if len(intakes) > 50:
            raise ValidationDomainError(
                f"Batch size {len(intakes)} exceeds maximum allowed (50).",
                error_code="VALIDATION_ERROR",
            )
        return [self.create_visit(intake) for intake in intakes]

    def get_audit_events(self, visit_id: str, *, since_seq: int = 0) -> list[VisitEvent]:
        """Return PII-redacted write-ahead VisitEvent audit records from VisitStore."""
        with self._lock:
            state = self._get_state(visit_id)
            if not VISIT_STORE_SAFE_ID_RE.fullmatch(state.visit_id):
                return []
            return self.visit_store.get_events(state.visit_id, since_seq=since_seq)

    def build_backoffice_compat_patch(
        self,
        visit_id: str,
        item_id: str,
        *,
        value: str | list[str] | None,
        resolved_by: str = "user",
    ) -> ItemPatchRequest:
        """Translate backoffice shorthand ``{value, resolved_by}`` into a strict ItemPatchRequest."""
        with self._lock:
            state = self._get_state(visit_id)
            current_y = self.get_checklist_y(visit_id)
            meta = state.compiled.items_by_id.get(item_id)
            existing_view = _find_item_in_y(current_y, item_id)
            if meta is None and existing_view is None:
                raise ItemNotFoundError(visit_id, item_id)

            actual_rev = state.item_revisions.get(item_id, 1)
            actor: Any = "planner" if resolved_by in {"user", "planner"} else "consultant"
            if resolved_by == "homeowner":
                actor = "homeowner"

            if value is None:
                return ItemPatchRequest(
                    expected_item_revision=actual_rev,
                    actor=actor,
                    action="clear",
                )

            item_type = meta.item_type if meta is not None else existing_view.item_type  # type: ignore[union-attr]
            parts = meta.parts if meta is not None else []

            if item_type == "Radio":
                raw_val = value[0] if isinstance(value, list) and value else str(value)
                cleaned = raw_val.strip().lower()
                matched_part_id: str | None = None
                for p in parts:
                    if p.part_id == raw_val or p.label.strip().lower() == cleaned:
                        matched_part_id = p.part_id
                        break
                return ItemPatchRequest(
                    expected_item_revision=actual_rev,
                    actor=actor,
                    action="set_value",
                    selected_part_id=matched_part_id or raw_val,
                )

            if item_type == "Checkbox":
                selected_list = value if isinstance(value, list) else [str(value)]
                first_raw = selected_list[0] if selected_list else ""
                cleaned = first_raw.strip().lower()
                matched_part_id = None
                for p in parts:
                    if p.part_id == first_raw or p.label.strip().lower() == cleaned:
                        matched_part_id = p.part_id
                        break
                return ItemPatchRequest(
                    expected_item_revision=actual_rev,
                    actor=actor,
                    action="set_value",
                    part_id=matched_part_id or (parts[0].part_id if parts else first_raw),
                    checked=bool(selected_list),
                )

            if item_type == "Image":
                att_ids = value if isinstance(value, list) else [str(value)]
                return ItemPatchRequest(
                    expected_item_revision=actual_rev,
                    actor=actor,
                    action="set_value",
                    part_id=parts[0].part_id if parts else None,
                    attachment_ids=att_ids,
                )

            if item_type == "Signature":
                signer = value[0] if isinstance(value, list) and value else str(value)
                return ItemPatchRequest(
                    expected_item_revision=actual_rev,
                    actor=actor,
                    action="sign",
                    signer_name=signer,
                )

            text_val = ", ".join(value) if isinstance(value, list) else str(value)
            return ItemPatchRequest(
                expected_item_revision=actual_rev,
                actor=actor,
                action="set_value",
                text_value=text_val,
            )

    def list_visits(self) -> list[VisitSummaryView]:
        """Return VisitSummaryView records ordered most-recently-updated first."""
        with self._lock:
            summaries: list[VisitSummaryView] = []
            for state in self._visits.values():
                y = state.last_checklist_y or self.projector.build_checklist_y(state)
                state.last_checklist_y = y
                summaries.append(y.summary)
            summaries.sort(key=lambda s: s.updated_at, reverse=True)
            return summaries

    def _ai_kwargs(self) -> dict[str, Any]:
        return {"call": self.ai_call} if self.ai_call is not None else {}

    def _ai_enabled(self) -> bool:
        if config.get_fact_source() != "ai_layer":
            return False
        # Skip live Gemini calls cleanly when MOCK_GEMINI=1 unless a test injected `self.ai_call`.
        return not (_is_mock_gemini() and self.ai_call is None)

    def _ai_photo_analysis(
        self,
        data: bytes,
        mime_type: str,
        photo_id: str,
        hint: str | None,
        *,
        defer_recompute: bool = False,
    ) -> tuple[list[FactCandidate], VisionObservationPayload | None]:
        """Run AI-layer photo validation + slot routing outside any lock; never raises.

        ``defer_recompute`` only postpones the recompute; the analysis must still run, otherwise
        burst uploads would silently lose every fact.
        """
        if not self._ai_enabled() or mime_type not in _PILLOW_PROCESSABLE_MIMES:
            return [], None
        try:
            return ai_layer_bridge.analyze_photo(data, photo_id, hint, **self._ai_kwargs())
        except Exception as exc:  # noqa: BLE001 - model step must never break the request
            log.warning("ai_layer photo step skipped (%s)", type(exc).__name__)
            return [], None

    def _ai_transcript_candidates(
        self,
        envelopes: list[D2EventEnvelope],
        *,
        visit_date: date | None = None,
    ) -> dict[str, list[FactCandidate]]:
        """Run the AI layer transcript extraction per event outside any lock; never raises."""
        out: dict[str, list[FactCandidate]] = {}
        if not self._ai_enabled():
            return out
        for env in envelopes:
            payload = env.payload
            if isinstance(payload, TranscriptChunkPayload):
                raw_segments = [
                    {
                        "segment_index": seg.segment_index if seg.segment_index is not None else i,
                        "time_seconds": seg.time_seconds,
                        "speaker": seg.speaker,
                        "speaker_role": seg.speaker_role,
                        "text": seg.text,
                    }
                    for i, seg in enumerate(payload.segments)
                ]
                prefix, stype = env.event_id, "transcript"
            elif isinstance(payload, VoiceNotePayload):
                if payload.segments:
                    raw_segments = [
                        {
                            "segment_index": seg.segment_index if seg.segment_index is not None else i,
                            "time_seconds": seg.time_seconds,
                            "speaker": seg.speaker,
                            "speaker_role": seg.speaker_role,
                            "text": seg.text,
                        }
                        for i, seg in enumerate(payload.segments)
                    ]
                else:
                    raw_segments = [
                        {
                            "segment_index": 0,
                            "time_seconds": 0.0,
                            "speaker": payload.speaker or "Consultant",
                            "speaker_role": "consultant",
                            "text": payload.transcript_text,
                        }
                    ]
                prefix, stype = payload.voice_note_id, "voice_note"
            else:
                continue
            transcript = {"segments": raw_segments}
            try:
                out[env.event_id] = ai_layer_bridge.facts_from_transcript(
                    transcript,
                    source_id=prefix,
                    source_type=stype,
                    visit_date=visit_date,
                    **self._ai_kwargs(),
                )
            except Exception as exc:  # noqa: BLE001 - model step must never break the request
                log.warning("ai_layer transcript step skipped (%s)", type(exc).__name__)
        return out

    def store_photo(
        self,
        visit_id: str,
        data: bytes,
        filename: str,
        hint_part_id: str | None = None,
        idempotency_key: str | None = None,
        defer_recompute: bool = False,
    ) -> tuple[PhotoCapturePayload, bool]:
        """Validate, strip EXIF GPS, store photo/PDF media, dedupe by key, and emit SSE."""
        try:
            mime_type = validate_upload_bytes(data, filename)
        except ValueError as exc:
            msg = str(exc)
            lowered = msg.lower()
            if "exceeds maximum allowed size" in lowered:
                raise ValidationDomainError(msg, error_code="PAYLOAD_TOO_LARGE") from exc
            if any(
                token in lowered
                for token in (
                    "unsupported upload",
                    "unrecognized",
                    "spoofed",
                    "mismatched",
                    "magic bytes",
                    "appledouble",
                )
            ):
                raise UnsupportedMediaTypeError(msg) from exc
            raise ValidationDomainError(msg, error_code="BAD_REQUEST") from exc

        if mime_type not in _ALLOWED_PHOTO_MIMES:
            raise UnsupportedMediaTypeError(
                f"MIME type {mime_type!r} is not allowed on the photo endpoint."
            )

        effective_key = (
            idempotency_key.strip()
            if idempotency_key and idempotency_key.strip()
            else None
        )
        with self._lock:
            state = self._get_state(visit_id)
            if effective_key and effective_key in state.photo_idempotency:
                existing_photo_id = state.photo_idempotency[effective_key]
                existing = state.photos.get(existing_photo_id)
                if existing is not None:
                    return existing, True

        # Decode and strip EXIF/GPS outside the global lock so large images do not stall other requests.
        clean_bytes, stored_mime = _strip_exif_and_transpose(data, mime_type)
        stored_filename = (
            Path(filename).with_suffix(".jpg").name
            if mime_type == "image/heic" and stored_mime == "image/jpeg"
            else Path(filename).name
        )

        with self._lock:
            state = self._get_state(visit_id)
            if effective_key and effective_key in state.photo_idempotency:
                existing_photo_id = state.photo_idempotency[effective_key]
                existing = state.photos.get(existing_photo_id)
                if existing is not None:
                    return existing, True

            media_dir = self._media_dir(state.visit_id)
            media_dir.mkdir(parents=True, exist_ok=True)
            try:
                saved_path = safe_upload_path(media_dir, stored_filename)
            except ValueError as exc:
                raise UnsupportedMediaTypeError(str(exc)) from exc

            saved_path.write_bytes(clean_bytes)
            sha256_hex = hashlib.sha256(clean_bytes).hexdigest()
            photo_id = f"photo-{uuid.uuid4().hex[:12]}"

            payload = PhotoCapturePayload(
                photo_id=photo_id,
                filename=stored_filename,
                mime_type=stored_mime,  # type: ignore[arg-type]
                sha256=sha256_hex,
                byte_size=len(clean_bytes),
                hint_part_id=hint_part_id,
                storage_uri=str(saved_path),
            )
            state.photos[photo_id] = payload
            if effective_key:
                state.photo_idempotency[effective_key] = photo_id

            changed_items: list[str] = []
            if hint_part_id:
                state.fact_store.add_candidate(
                    FactCandidate(
                        fact_id=f"photo_slot:{photo_id}:{hint_part_id}",
                        canonical_key=f"photo_slot.{hint_part_id}",
                        value=[photo_id],
                        source_type="photo",
                        source_id=photo_id,
                        confidence=0.95,
                        photo_id=photo_id,
                    )
                )

        # Model call runs without the pipeline lock so other requests are not blocked.
        ai_candidates, ai_vision_obs = self._ai_photo_analysis(
            clean_bytes,
            stored_mime,
            photo_id,
            hint_part_id,
            defer_recompute=defer_recompute,
        )

        with self._lock:
            state = self._get_state(visit_id)
            for cand in ai_candidates:
                state.fact_store.add_candidate(cand)
            if ai_vision_obs is not None:
                state.vision_observations.append(ai_vision_obs)
                # Route detected Reonic ImagePart slots and compute 4-part photo_quality.*
                # checkboxes without duplicating FactCandidates already added with `ai:` IDs + bbox.
                has_door_cand = any(
                    c.canonical_key == "electrical.meter_cabinet_door_closed"
                    for c in ai_candidates
                )
                slot_quality_obs = ai_vision_obs.model_copy(
                    update={
                        "extracted_facts": {},
                        "hazards_detected": [],
                        "door_closed_detected": (
                            False if has_door_cand else ai_vision_obs.door_closed_detected
                        ),
                    }
                )
                self.ingestor.ingest_vision_observation(slot_quality_obs, state.fact_store)
                self.ingestor._photo_observations[photo_id] = ai_vision_obs

            self._close_photo_requests(
                state,
                photo_id,
                hint_part_id,
                list(ai_vision_obs.detected_slot_part_ids) if ai_vision_obs is not None else [],
            )

            if not defer_recompute:
                _, _, changed_items = self._recompute_state(
                    state, run_adjudicator=True, bump_revision=True
                )
            else:
                state.updated_at = utc_now()

            self._persist_visit(state)
            if state.last_checklist_y is not None:
                self._mirror_to_visit_store(
                    state,
                    state.last_checklist_y,
                    event_type="d2_event",
                    idempotency_key=effective_key,
                    event_payload={
                        "kind": "photo_stored",
                        "photo_id": photo_id,
                        "hint_part_id": hint_part_id,
                    },
                )
            self.event_bus.publish_sync(
                SSEEventPayload(
                    event_type="photo_processed",
                    visit_id=state.visit_id,
                    visit_revision=state.visit_revision,
                    changed_item_ids=changed_items,
                    message=f"Stored photo {photo_id} ({payload.filename}).",
                )
            )
            return payload, False

    def get_photo_bytes(self, visit_id: str, photo_id: str) -> tuple[bytes, str, str]:
        """Return ``(raw_bytes, mime_type, filename)`` for a stored visit photo/PDF."""
        with self._lock:
            state = self._get_state(visit_id)
            photo = state.photos.get(photo_id)
            if photo is None or not photo.storage_uri:
                raise PhotoNotFoundError(visit_id, photo_id)
            media_root = self._media_dir(state.visit_id).resolve()
            file_path = Path(photo.storage_uri).resolve()
            if not file_path.is_relative_to(media_root) or not file_path.is_file():
                raise PhotoNotFoundError(visit_id, photo_id)
            return file_path.read_bytes(), photo.mime_type, photo.filename

    def sync_events(
        self,
        visit_id: str,
        req: SyncBatchRequest,
    ) -> SyncBatchResponse:
        """Idempotently ingest D2EventEnvelopes and optionally run a single coalesced recompute."""
        # Model calls run before the lock is taken: peek at the seen keys, extract only for
        # events that are not duplicates, then attach the candidates under the lock.
        with self._lock:
            peek_state = self._get_state(visit_id)
            peek_seen = set(peek_state.seen_sync_keys)
            visit_date = peek_state.created_at.date()
        ai_by_event = self._ai_transcript_candidates(
            [
                env
                for env in req.events
                if env.visit_id == visit_id and env.idempotency_key not in peek_seen
            ],
            visit_date=visit_date,
        )

        with self._lock:
            state = self._get_state(visit_id)
            accepted_ids: list[str] = []
            deduped_ids: list[str] = []
            rejected_ids: list[str] = []
            fresh_envelopes: list[D2EventEnvelope] = []

            for env in req.events:
                if env.visit_id != state.visit_id:
                    rejected_ids.append(env.event_id)
                    continue
                if env.idempotency_key in state.seen_sync_keys:
                    deduped_ids.append(env.event_id)
                    continue
                fresh_envelopes.append(env)

            if fresh_envelopes:
                t_ing = time.perf_counter()
                ing_accepted, ing_deduped, _touched_keys = self.ingestor.ingest_envelopes(
                    fresh_envelopes,
                    state.fact_store,
                    # the AI layer extraction replaces the D2 LLM augmentation (would duplicate it)
                    use_llm=not _is_mock_gemini() and config.get_fact_source() == "native",
                )
                for env_id in ing_accepted:
                    for cand in ai_by_event.get(env_id, []):
                        state.fact_store.add_candidate(cand)
                ing_ms = round((time.perf_counter() - t_ing) * 1000.0, 3)

                accepted_set = set(ing_accepted)
                accepted_ids.extend(ing_accepted)
                for did in ing_deduped:
                    if did not in deduped_ids:
                        deduped_ids.append(did)

                for env in fresh_envelopes:
                    if env.event_id not in accepted_set:
                        continue
                    state.seen_sync_keys.add(env.idempotency_key)
                    if isinstance(env.payload, PhotoCapturePayload):
                        state.photos.setdefault(env.payload.photo_id, env.payload)
                    elif isinstance(env.payload, VisionObservationPayload):
                        state.vision_observations.append(env.payload)

                state.pipeline_traces.append(
                    PipelineStageTrace(
                        stage="d2_ingest",
                        status="ok",
                        elapsed_ms=ing_ms,
                        detail=(
                            f"accepted={len(accepted_ids)}, "
                            f"deduped={len(deduped_ids)}, "
                            f"rejected={len(rejected_ids)}"
                        ),
                    )
                )

            recomputed = False
            changed_items: list[str] = []
            copilot_feed = state.last_copilot_feed

            if not req.defer_recompute:
                _, copilot_feed, changed_items = self._recompute_state(
                    state,
                    run_adjudicator=True,
                    bump_revision=bool(accepted_ids or state.last_checklist_y is None),
                )
                recomputed = True
            else:
                state.updated_at = utc_now()

            self._persist_visit(state)
            if state.last_checklist_y is not None:
                self._mirror_to_visit_store(
                    state,
                    state.last_checklist_y,
                    event_type="d2_event",
                    event_payload={
                        "kind": "sync_batch",
                        "accepted_count": len(accepted_ids),
                        "deduped_count": len(deduped_ids),
                        "rejected_count": len(rejected_ids),
                    },
                )

            if recomputed:
                self.event_bus.publish_sync(
                    SSEEventPayload(
                        event_type="y_delta",
                        visit_id=state.visit_id,
                        visit_revision=state.visit_revision,
                        changed_item_ids=changed_items,
                        message=f"Synced {len(accepted_ids)} event(s) and updated Checklist Y.",
                    )
                )

            self.event_bus.publish_sync(
                SSEEventPayload(
                    event_type="sync_ack",
                    visit_id=state.visit_id,
                    visit_revision=state.visit_revision,
                    changed_item_ids=changed_items,
                    message=(
                        f"accepted={len(accepted_ids)} deduped={len(deduped_ids)} "
                        f"rejected={len(rejected_ids)}"
                    ),
                )
            )

            return SyncBatchResponse(
                visit_id=state.visit_id,
                accepted_event_ids=accepted_ids,
                deduped_event_ids=deduped_ids,
                rejected_event_ids=rejected_ids,
                visit_revision=state.visit_revision,
                recomputed=recomputed,
                copilot_feed=copilot_feed,
            )

    # ------------------------------------------------------------------
    # iOS app contract (app/contracts/app_ios.py)
    # ------------------------------------------------------------------

    def get_packet(self, visit_id: str, job_types: list[str] | None = None) -> VisitPacketOut:
        """Capture form for the phone; job types default to the visit's project scope."""
        with self._lock:
            state = self._get_state(visit_id)
            scope = job_types or [str(getattr(s, "value", s)) for s in state.intake.project_scope]
            return app_contract.build_packet(
                visit_id=state.visit_id,
                checklist_id=state.checklist_id,
                template_name=getattr(state.compiled.checklist, "name", None),
                job_types=scope,
            )

    def get_followups(self, visit_id: str) -> list[FollowUpOut]:
        """Ranked list (max 5) of what is still missing before the consultant leaves."""
        with self._lock:
            checklist_y = self.get_checklist_y(visit_id)
            feed = self.get_copilot_feed(visit_id)
            state = self._get_state(visit_id)
            return app_contract.build_followups(checklist_y, feed, state.photo_requests)

    @staticmethod
    def _request_view(req: dict[str, Any]) -> PhotoRequestOut:
        return PhotoRequestOut(
            request_id=req["request_id"],
            slot_id=req["slot_id"],
            part_id=req.get("part_id"),
            note=req.get("note", ""),
            status=req["status"],
            created_at=req["created_at"],
            received_at=req.get("received_at"),
            received_photo_id=req.get("received_photo_id"),
        )

    def create_photo_request(
        self, visit_id: str, body: PhotoRequestIn, *, actor_name: str | None = None
    ) -> PhotoRequestOut:
        """Store an open planner request for a missing photo; one open request per slot."""
        slot_id, part_id = body.slot_id, None
        if not app_contract.is_photo_slot(slot_id):
            mapped = app_contract.slot_for_part(slot_id)
            if mapped is None:
                raise ValidationDomainError(
                    f"Unknown photo slot {slot_id!r}.", error_code="VALIDATION_ERROR"
                )
            slot_id, part_id = mapped, body.slot_id
        with self._lock:
            state = self._get_state(visit_id)
            for existing in state.photo_requests:
                if existing["slot_id"] == slot_id and existing["status"] == "requested":
                    return self._request_view(existing)
            req: dict[str, Any] = {
                "request_id": f"req-{uuid.uuid4().hex[:12]}",
                "slot_id": slot_id,
                "part_id": part_id,
                "note": body.note.strip(),
                "status": "requested",
                "created_at": utc_now().isoformat(),
                "received_at": None,
                "received_photo_id": None,
            }
            state.photo_requests.append(req)
            state.updated_at = utc_now()
            self._persist_visit(state)
            self._append_audit(
                state,
                "photo_requested",
                {
                    "request_id": req["request_id"],
                    "slot_id": slot_id,
                    "note": req["note"],
                    "actor": actor_name or "planner",
                },
            )
            return self._request_view(req)

    def list_photo_requests(self, visit_id: str) -> list[PhotoRequestOut]:
        with self._lock:
            state = self._get_state(visit_id)
            return [self._request_view(r) for r in state.photo_requests]

    def _append_audit(self, state: VisitState, event_type: Any, payload: dict[str, Any]) -> None:
        if not VISIT_STORE_SAFE_ID_RE.fullmatch(state.visit_id):
            return
        try:
            self.visit_store.append_event(
                state.visit_id,
                event_type,
                payload,
                visit_revision=state.visit_revision,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("Audit event %s skipped for %s: %s", event_type, state.visit_id, type(exc).__name__)

    def _close_photo_requests(
        self, state: VisitState, photo_id: str, hint_part_id: str | None, detected_part_ids: list[str]
    ) -> None:
        """Mark open requests received when a photo for their slot arrives (caller holds the lock)."""
        slots: set[str] = set()
        if hint_part_id:
            slots.add(hint_part_id)
            mapped = ai_layer_bridge.REONIC_PART_ID_TO_AI_SLOT.get(hint_part_id)
            if mapped:
                slots.add(mapped)
        for part_id in detected_part_ids:
            mapped = ai_layer_bridge.REONIC_PART_ID_TO_AI_SLOT.get(part_id)
            if mapped:
                slots.add(mapped)
        for req in state.photo_requests:
            if req["status"] != "requested" or req["slot_id"] not in slots:
                continue
            req["status"] = "received"
            req["received_at"] = utc_now().isoformat()
            req["received_photo_id"] = photo_id
            self._append_audit(
                state,
                "photo_request_received",
                {"request_id": req["request_id"], "slot_id": req["slot_id"], "photo_id": photo_id},
            )

    def sync_app_batch(self, visit_id: str, batch: AppSyncBatch) -> AppSyncResponse:
        """Ingest the phone's batch: answers, on-device drafts and transcribed notes."""
        with self._lock:
            state = self._get_state(visit_id)  # 404 before any work
            batch_key = f"app-batch:{batch.client_batch_id}"
            duplicate = batch_key in state.seen_sync_keys

        if duplicate:
            return AppSyncResponse(
                visit_id=visit_id,
                visit_revision=state.visit_revision,
                duplicate_batch=True,
                followups=self.get_followups(visit_id),
            )

        answers = app_contract.answer_candidates(batch.answers)
        drafts = app_contract.draft_candidates(batch.draft_facts)
        events = app_contract.transcript_events(visit_id, batch)

        legacy: SyncBatchResponse | None = None
        if events:
            # transcripts take the existing D2 path (extraction, dedupe by idempotency key)
            legacy = self.sync_events(
                visit_id, SyncBatchRequest(client_id="ios-app", events=events, defer_recompute=True)
            )

        with self._lock:
            state = self._get_state(visit_id)
            for cand in [*answers.candidates, *drafts.candidates]:
                state.fact_store.add_candidate(cand)
            state.seen_sync_keys.add(batch_key)
            _, feed, changed_items = self._recompute_state(
                state, run_adjudicator=True, bump_revision=True
            )
            self._persist_visit(state)
            if state.last_checklist_y is not None:
                self._mirror_to_visit_store(
                    state,
                    state.last_checklist_y,
                    event_type="d2_event",
                    idempotency_key=f"app-batch-{batch.client_batch_id}"[:128],
                    event_payload={
                        "kind": "app_sync_batch",
                        "answers": len(answers.candidates),
                        "draft_facts": len(drafts.candidates),
                        "transcripts": len(events),
                        "photos_meta": len(batch.photos),
                    },
                )
            self.event_bus.publish_sync(
                SSEEventPayload(
                    event_type="y_delta",
                    visit_id=state.visit_id,
                    visit_revision=state.visit_revision,
                    changed_item_ids=changed_items,
                    message="Synced capture batch from the field app.",
                )
            )
            followups = app_contract.build_followups(state.last_checklist_y, feed, state.photo_requests)
            log.info(
                "app_sync visit=%s answers=%d ignored=%d drafts=%d dropped=%d transcripts=%d",
                state.visit_id,
                len(answers.candidates),
                len(answers.ignored_client_ids),
                len(drafts.candidates),
                drafts.dropped,
                len(events),
            )
            return AppSyncResponse(
                visit_id=state.visit_id,
                accepted_event_ids=legacy.accepted_event_ids if legacy else [],
                deduped_event_ids=legacy.deduped_event_ids if legacy else [],
                rejected_event_ids=legacy.rejected_event_ids if legacy else [],
                visit_revision=state.visit_revision,
                recomputed=True,
                copilot_feed=feed,
                accepted=not (legacy and legacy.rejected_event_ids),
                followups=followups,
                ingested_answers=len(answers.candidates),
                ingested_draft_facts=len(drafts.candidates),
                ingested_transcripts=len(events),
                ignored_answer_client_ids=answers.ignored_client_ids,
                dropped_draft_facts=drafts.dropped,
            )

    def submit_visit(
        self, visit_id: str, req: SubmitVisitRequest, *, actor_name: str | None = None
    ) -> SubmitVisitResponse:
        """Record that the consultant is leaving; overridden flags stay open but are marked."""
        if req.submission_completeness == "exception" and req.exception_reason is None:
            raise ValidationDomainError(
                "exception_reason is required for an exception submission.",
                error_code="VALIDATION_ERROR",
            )
        if req.submission_completeness == "complete" and req.overridden_issue_ids:
            raise ValidationDomainError(
                "overridden_issue_ids is only allowed for an exception submission.",
                error_code="VALIDATION_ERROR",
            )
        with self._lock:
            state = self._get_state(visit_id)
            current = self.get_checklist_y(visit_id)
            known_flags = {f.flag_id for f in current.flags}
            flag_ids: list[str] = []
            other_ids: list[str] = []
            for issue_id in dict.fromkeys(req.overridden_issue_ids):
                flag_id = issue_id.removeprefix("flag-") if issue_id.startswith("flag-") else None
                if flag_id is not None and flag_id in known_flags:
                    flag_ids.append(flag_id)
                else:
                    other_ids.append(issue_id)
            state.submission = {
                "completeness": req.submission_completeness,
                "reason": req.exception_reason,
                "note": req.exception_note,
                "overridden_flag_ids": flag_ids,
                "overridden_other_ids": other_ids,
                "at": utc_now().isoformat(),
            }
            checklist_y, _, _ = self._recompute_state(
                state,
                run_adjudicator=bool(state.vision_observations or state.fact_store.all_records()),
                bump_revision=True,
            )
            self._persist_visit(state)
            self._mirror_to_visit_store(
                state,
                checklist_y,
                event_type="visit_submitted",
                event_payload={
                    "actor": actor_name or "consultant",
                    "completeness": req.submission_completeness,
                    "reason": req.exception_reason,
                    "overridden_flag_count": len(flag_ids),
                    "overridden_other_count": len(other_ids),
                },
            )
            self.event_bus.publish_sync(
                SSEEventPayload(
                    event_type="y_delta",
                    visit_id=state.visit_id,
                    visit_revision=state.visit_revision,
                    changed_flag_ids=flag_ids,
                    message=f"Visit submitted by the consultant ({req.submission_completeness}).",
                )
            )
            log.info(
                "visit_submitted visit=%s completeness=%s flags=%d other=%d",
                state.visit_id,
                req.submission_completeness,
                len(flag_ids),
                len(other_ids),
            )
            return SubmitVisitResponse(
                visit_id=state.visit_id,
                submission_completeness=req.submission_completeness,
                overridden_flag_ids=flag_ids,
                overridden_other_ids=other_ids,
                visit_revision=state.visit_revision,
            )

    def get_checklist_y(self, visit_id: str) -> ChecklistYView:
        """Return the projected ChecklistYView for ``visit_id``."""
        with self._lock:
            state = self._get_state(visit_id)
            if state.last_checklist_y is None:
                checklist_y = self.projector.build_checklist_y(state)
                state.last_checklist_y = checklist_y
                state.last_copilot_feed = self.projector.build_copilot_feed(state, checklist_y)
            return state.last_checklist_y

    def get_copilot_feed(self, visit_id: str) -> CopilotFeedView:
        """Return the ranked CopilotFeedView for ``visit_id``."""
        with self._lock:
            state = self._get_state(visit_id)
            checklist_y = self.get_checklist_y(visit_id)
            if state.last_copilot_feed is None:
                state.last_copilot_feed = self.projector.build_copilot_feed(state, checklist_y)
            return state.last_copilot_feed

    def get_sync_pack(self, visit_id: str) -> SyncPackResponse:
        """Build a compact (<150 KB) offline basement sync pack for ``visit_id``."""
        with self._lock:
            state = self._get_state(visit_id)
            checklist_y = self.get_checklist_y(visit_id)
            feed = self.projector.build_copilot_feed(state, checklist_y)
            batch = state.compiled_batch
            if batch is None:
                d3_engine = D3Engine(
                    store=self.ch_store,
                    compiler=self.compiler,
                    compiled_checklist=state.compiled,
                )
                batch = d3_engine.analyze_pre_visit(visit_id=state.visit_id, d1=state.intake)
                state.compiled_batch = batch

            pack = SyncPackResponse(
                visit_id=state.visit_id,
                plz=state.intake.postal_code,
                era_bucket=state.intake.resolved_era_bucket,
                vnb_name=batch.vnb_name,
                compiled_batch=batch,
                photo_slots=feed.photo_coverage,
                estimated_bytes=0,
            )
            encoded_len = len(pack.model_dump_json().encode("utf-8"))
            pack.estimated_bytes = encoded_len
            return pack

    def _mirror_manual_override_to_duplicates(
        self,
        state: VisitState,
        source_item_id: str,
        canonical_key: str,
        patch: ItemPatchRequest,
    ) -> list[str]:
        """Mirror a manual edit across cross-block duplicate items sharing ``canonical_key``."""
        siblings = state.compiled.canonical_to_items.get(canonical_key, [])
        if len(siblings) <= 1:
            return []

        source_meta = state.compiled.items_by_id[source_item_id]
        source_part_labels = {p.part_id: p.label.strip().lower() for p in source_meta.parts}
        updated_siblings: list[str] = []

        for sib_id in siblings:
            if sib_id == source_item_id:
                continue
            sib_meta = state.compiled.items_by_id.get(sib_id)
            if sib_meta is None:
                continue
            sib_ov = dict(state.manual_overrides.get(sib_id) or {})

            if patch.action == "mark_not_applicable":
                sib_ov.update({"not_applicable": True, "locked_by_user": True, "cleared": False, "actor": patch.actor, "note": patch.note})
            elif patch.action == "clear":
                sib_ov = {"cleared": True, "locked_by_user": False, "actor": patch.actor, "note": patch.note}
            elif patch.action == "unlock":
                sib_ov["locked_by_user"] = False
                sib_ov["not_applicable"] = False
            elif patch.action == "set_value":
                sib_ov["locked_by_user"] = True
                sib_ov["not_applicable"] = False
                sib_ov["cleared"] = False
                sib_ov["actor"] = patch.actor
                sib_ov["note"] = patch.note

                if sib_meta.item_type == "Freetext":
                    sib_ov["text_value"] = patch.text_value
                elif sib_meta.item_type == "Radio" and patch.selected_part_id:
                    target_label = source_part_labels.get(patch.selected_part_id)
                    for sp in sib_meta.parts:
                        if sp.label.strip().lower() == target_label:
                            sib_ov["selected_part_id"] = sp.part_id
                            break
                elif sib_meta.item_type == "Checkbox" and patch.part_id:
                    target_label = source_part_labels.get(patch.part_id)
                    checked_map = dict(sib_ov.get("checked_parts") or {})
                    for sp in sib_meta.parts:
                        if sp.label.strip().lower() == target_label:
                            checked_map[sp.part_id] = bool(patch.checked)
                            break
                    sib_ov["checked_parts"] = checked_map
                elif sib_meta.item_type == "Image" and patch.part_id and patch.attachment_ids is not None:
                    target_label = source_part_labels.get(patch.part_id)
                    att_map = dict(sib_ov.get("attachment_ids_by_part") or {})
                    for sp in sib_meta.parts:
                        if sp.label.strip().lower() == target_label:
                            att_map[sp.part_id] = list(patch.attachment_ids)
                            break
                    sib_ov["attachment_ids_by_part"] = att_map

            state.manual_overrides[sib_id] = sib_ov
            state.item_revisions[sib_id] = state.item_revisions.get(sib_id, 1) + 1
            updated_siblings.append(sib_id)

        return updated_siblings

    def patch_item(
        self,
        visit_id: str,
        item_id: str,
        patch: ItemPatchRequest,
        *,
        idempotency_key: str | None = None,
        actor_name: str | None = None,
    ) -> ItemView:
        """Apply optimistic-locked human edit on a Checklist Y item and emit y_delta SSE."""
        if str(patch.actor).lower() == "ai":
            raise ValidationDomainError(
                "AI actor is not permitted to perform manual item PATCH operations.",
                error_code="FORBIDDEN_AI_ACTOR",
            )

        with self._lock:
            state = self._get_state(visit_id)
            effective_key = (
                idempotency_key.strip()
                if idempotency_key and idempotency_key.strip()
                else None
            )
            if effective_key and effective_key in state.patch_idempotency:
                return ItemView.model_validate(state.patch_idempotency[effective_key])

            current_y = self.get_checklist_y(visit_id)
            meta = state.compiled.items_by_id.get(item_id)
            existing_view = _find_item_in_y(current_y, item_id)
            if meta is None and existing_view is None:
                raise ItemNotFoundError(visit_id, item_id)

            actual_rev = state.item_revisions.get(item_id, 1)
            if patch.expected_item_revision != actual_rev:
                raise RevisionConflictError(
                    item_id=item_id,
                    expected=patch.expected_item_revision,
                    actual=actual_rev,
                )

            item_type = meta.item_type if meta is not None else existing_view.item_type  # type: ignore[union-attr]
            canonical_key = meta.canonical_key if meta is not None else None
            valid_parts = {p.part_id: p for p in meta.parts} if meta is not None else {}

            # Validate action & payload against item type.
            if item_type == "Signature":
                if patch.action not in {"sign", "clear", "mark_not_applicable"}:
                    raise ValidationDomainError(
                        "Signature items only accept action='sign', 'clear', or 'mark_not_applicable'.",
                        error_code="BAD_REQUEST",
                    )
                if patch.action == "sign" and not (patch.signer_name and patch.signer_name.strip()):
                    raise ValidationDomainError(
                        "signer_name is required when signing a Signature item.",
                        error_code="BAD_REQUEST",
                    )

            elif patch.action == "sign":
                raise ValidationDomainError(
                    f"action='sign' is only valid for Signature items, not {item_type!r}.",
                    error_code="BAD_REQUEST",
                )

            elif patch.action == "set_value":
                if item_type == "Radio":
                    if not patch.selected_part_id or patch.selected_part_id not in valid_parts:
                        raise ValidationDomainError(
                            f"Invalid selected_part_id {patch.selected_part_id!r} for Radio item {item_id!r}.",
                            error_code="BAD_REQUEST",
                            detail={"allowed_part_ids": sorted(valid_parts)},
                        )
                elif item_type == "Checkbox":
                    if not patch.part_id or patch.part_id not in valid_parts:
                        raise ValidationDomainError(
                            f"Invalid part_id {patch.part_id!r} for Checkbox item {item_id!r}.",
                            error_code="BAD_REQUEST",
                            detail={"allowed_part_ids": sorted(valid_parts)},
                        )
                    if patch.checked is None:
                        raise ValidationDomainError(
                            "checked (bool) is required when patching a Checkbox part.",
                            error_code="BAD_REQUEST",
                        )
                elif item_type == "Image":
                    if not patch.part_id or patch.part_id not in valid_parts:
                        raise ValidationDomainError(
                            f"Invalid part_id {patch.part_id!r} for Image item {item_id!r}.",
                            error_code="BAD_REQUEST",
                            detail={"allowed_part_ids": sorted(valid_parts)},
                        )
                    if patch.attachment_ids is None:
                        raise ValidationDomainError(
                            "attachment_ids is required when patching an Image part.",
                            error_code="BAD_REQUEST",
                        )
                    max_att = valid_parts[patch.part_id].max_attachments or 50
                    if len(patch.attachment_ids) > max_att:
                        raise ValidationDomainError(
                            f"attachment_ids count ({len(patch.attachment_ids)}) exceeds maxAttachments ({max_att}).",
                            error_code="BAD_REQUEST",
                        )
                elif item_type == "Freetext" and patch.text_value is None:
                    raise ValidationDomainError(
                        "text_value is required when patching a Freetext item.",
                        error_code="BAD_REQUEST",
                    )

            # Mutate manual_overrides and CanonicalFactStore.
            ov = dict(state.manual_overrides.get(item_id) or {})
            if patch.action == "sign":
                ov.update(
                    {
                        "signed": True,
                        "signer_name": patch.signer_name.strip() if patch.signer_name else patch.actor,
                        "locked_by_user": True,
                        "not_applicable": False,
                        "cleared": False,
                        "actor": patch.actor,
                        "note": patch.note,
                    }
                )
            elif patch.action == "mark_not_applicable":
                ov.update(
                    {
                        "not_applicable": True,
                        "locked_by_user": True,
                        "cleared": False,
                        "signed": False,
                        "actor": patch.actor,
                        "note": patch.note,
                    }
                )
                if canonical_key:
                    state.fact_store.mark_not_applicable(
                        canonical_key=canonical_key, actor=patch.actor, note=patch.note
                    )
            elif patch.action == "clear":
                ov = {
                    "cleared": True,
                    "locked_by_user": False,
                    "not_applicable": False,
                    "signed": False,
                    "actor": patch.actor,
                    "note": patch.note,
                }
                if canonical_key:
                    state.fact_store.unlock_fact(canonical_key)
            elif patch.action == "unlock":
                ov["locked_by_user"] = False
                ov["not_applicable"] = False
                ov["cleared"] = False
                if canonical_key:
                    state.fact_store.unlock_fact(canonical_key)
            elif patch.action == "set_value":
                ov["locked_by_user"] = True
                ov["not_applicable"] = False
                ov["cleared"] = False
                ov["actor"] = patch.actor
                ov["note"] = patch.note

                if item_type == "Radio" and patch.selected_part_id:
                    ov["selected_part_id"] = patch.selected_part_id
                    if canonical_key:
                        chosen_label = valid_parts[patch.selected_part_id].label
                        state.fact_store.pin_human_value(
                            canonical_key=canonical_key,
                            value=chosen_label,
                            actor=patch.actor,
                            note=patch.note,
                        )
                elif item_type == "Freetext":
                    ov["text_value"] = patch.text_value
                    if canonical_key:
                        state.fact_store.pin_human_value(
                            canonical_key=canonical_key,
                            value=patch.text_value,
                            actor=patch.actor,
                            note=patch.note,
                        )
                elif item_type == "Checkbox" and patch.part_id:
                    checked_map = dict(ov.get("checked_parts") or {})
                    checked_map[patch.part_id] = bool(patch.checked)
                    ov["checked_parts"] = checked_map
                    if canonical_key:
                        selected_labels = [
                            valid_parts[pid].label
                            for pid, is_on in checked_map.items()
                            if is_on and pid in valid_parts
                        ]
                        state.fact_store.pin_human_value(
                            canonical_key=canonical_key,
                            value=selected_labels,
                            actor=patch.actor,
                            note=patch.note,
                        )
                elif item_type == "Image" and patch.part_id and patch.attachment_ids is not None:
                    att_map = dict(ov.get("attachment_ids_by_part") or {})
                    att_map[patch.part_id] = list(patch.attachment_ids)
                    ov["attachment_ids_by_part"] = att_map
                    state.fact_store.pin_human_value(
                        canonical_key=f"photo_slot.{patch.part_id}",
                        value=list(patch.attachment_ids),
                        actor=patch.actor,
                        note=patch.note,
                    )

            state.manual_overrides[item_id] = ov
            state.item_revisions[item_id] = actual_rev + 1

            bumped_ids = {item_id}
            if canonical_key:
                sibs = self._mirror_manual_override_to_duplicates(
                    state, item_id, canonical_key, patch
                )
                bumped_ids.update(sibs)

            checklist_y, _, changed_ids = self._recompute_state(
                state,
                run_adjudicator=bool(state.vision_observations or state.fact_store.all_records()),
                bump_revision=True,
                skip_item_rev_bump=bumped_ids,
            )
            all_changed = sorted(set(changed_ids) | bumped_ids)
            updated_item = _find_item_in_y(checklist_y, item_id)
            if updated_item is None:
                raise ItemNotFoundError(visit_id, item_id)

            if effective_key:
                state.patch_idempotency[effective_key] = updated_item.model_dump(mode="json")

            self._persist_visit(state)
            self._mirror_to_visit_store(
                state,
                checklist_y,
                event_type="item_patched",
                idempotency_key=effective_key,
                event_payload={
                    "item_id": item_id,
                    "action": patch.action,
                    "actor": actor_name or patch.actor,
                    "note": patch.note,
                    "changed_item_ids": all_changed,
                },
            )
            self.event_bus.publish_sync(
                SSEEventPayload(
                    event_type="y_delta",
                    visit_id=state.visit_id,
                    visit_revision=state.visit_revision,
                    changed_item_ids=all_changed,
                    message=f"Item {item_id} updated by {patch.actor} ({patch.action}).",
                )
            )
            return updated_item

    def patch_flag(
        self,
        visit_id: str,
        flag_id: str,
        patch: FlagPatchRequest,
        *,
        actor_name: str | None = None,
    ) -> FlagView:
        """Resolve/confirm/dismiss a flag, drive ClickHouse Empirical-Bayes flywheel, and emit SSE."""
        if str(patch.actor).lower() == "ai":
            raise ValidationDomainError(
                "AI actor cannot confirm or dismiss statutory flags.",
                error_code="FORBIDDEN_AI_ACTOR",
            )

        with self._lock:
            state = self._get_state(visit_id)
            current_y = self.get_checklist_y(visit_id)
            target_flag = _find_flag_in_y(current_y, flag_id)
            if target_flag is None:
                raise FlagNotFoundError(visit_id, flag_id)

            rule_code = target_flag.rule_code
            if not rule_code and target_flag.d3_fact_id and target_flag.d3_fact_id.startswith("d3:"):
                rule_code = target_flag.d3_fact_id.removeprefix("d3:")

            flywheel: FlywheelProvenance | None = None
            updated_cards: list[D3InsightCard] = []

            if rule_code and patch.status in {"confirmed", "dismissed"}:
                flywheel = self.d3_engine.confirm_flag_and_update_flywheel(
                    visit_id=state.visit_id,
                    plz=state.intake.postal_code,
                    era_bucket=state.intake.resolved_era_bucket,
                    rule_code=rule_code,
                    confirmed=(patch.status == "confirmed"),
                )
                for card in state.d3_insights:
                    card_code = card.d3_fact_id.removeprefix("d3:")
                    if (
                        (target_flag.d3_fact_id and card.d3_fact_id == target_flag.d3_fact_id)
                        or card_code.upper() == rule_code.upper()
                        or card_code.upper().startswith(rule_code.upper())
                    ):
                        card.flywheel_provenance = flywheel
                        card.posterior = flywheel.posterior_after
                        card.sample_n = max(
                            1, round(flywheel.alpha_prior) + flywheel.live_verified_count
                        )
                        card.ci_lower_95 = wilson_ci_lower(card.posterior, card.sample_n)
                        card.status = "confirmed" if patch.status == "confirmed" else "dismissed"
                        updated_cards.append(card.model_copy(deep=True))

            # Optional inline item override carried on FlagPatchRequest.
            if patch.override_item_id and patch.override_value is not None:
                ov_meta = state.compiled.items_by_id.get(patch.override_item_id)
                if ov_meta is not None:
                    state.fact_store.pin_human_value(
                        canonical_key=ov_meta.canonical_key,
                        value=patch.override_value,
                        actor=patch.actor,
                        note=patch.resolution_note,
                    )
                    ov_entry = dict(state.manual_overrides.get(patch.override_item_id) or {})
                    ov_entry["locked_by_user"] = True
                    ov_entry["actor"] = patch.actor
                    ov_entry["note"] = patch.resolution_note
                    if ov_meta.item_type == "Freetext":
                        ov_entry["text_value"] = patch.override_value
                    elif ov_meta.item_type == "Radio" and patch.override_part_id:
                        ov_entry["selected_part_id"] = patch.override_part_id
                    state.manual_overrides[patch.override_item_id] = ov_entry

            now = utc_now()
            state.flag_dispositions[target_flag.flag_id] = {
                "status": patch.status,
                "resolved_by": actor_name or patch.actor,
                "resolved_at": now,
                "resolution_note": patch.resolution_note,
                "flywheel_provenance": flywheel,
            }

            checklist_y, _, changed_items = self._recompute_state(
                state,
                run_adjudicator=bool(state.vision_observations or state.fact_store.all_records()),
                bump_revision=True,
            )
            updated_flag = _find_flag_in_y(checklist_y, target_flag.flag_id)
            if updated_flag is None:
                raise FlagNotFoundError(visit_id, flag_id)

            self._persist_visit(state)
            self._mirror_to_visit_store(
                state,
                checklist_y,
                event_type="flag_patched",
                event_payload={
                    "flag_id": updated_flag.flag_id,
                    "rule_code": rule_code,
                    "status": patch.status,
                    "actor": actor_name or patch.actor,
                    "note": patch.resolution_note,
                },
            )

            self.event_bus.publish_sync(
                SSEEventPayload(
                    event_type="flag_update",
                    visit_id=state.visit_id,
                    visit_revision=state.visit_revision,
                    changed_item_ids=changed_items,
                    changed_flag_ids=[updated_flag.flag_id],
                    flywheel_provenance=flywheel,
                    message=f"Flag {updated_flag.flag_id} marked {patch.status} by {patch.actor}.",
                )
            )
            if flywheel is not None or updated_cards:
                self.event_bus.publish_sync(
                    SSEEventPayload(
                        event_type="d3_update",
                        visit_id=state.visit_id,
                        visit_revision=state.visit_revision,
                        changed_flag_ids=[updated_flag.flag_id],
                        d3_insights=updated_cards or [c.model_copy(deep=True) for c in state.d3_insights],
                        flywheel_provenance=flywheel,
                        message=(
                            f"ClickHouse Empirical-Bayes flywheel updated for {rule_code}: "
                            f"{flywheel.posterior_before:.1%} -> {flywheel.posterior_after:.1%}."
                            if flywheel is not None
                            else "D3 insights updated."
                        ),
                    )
                )

            return updated_flag

    def export_reonic(self, visit_id: str) -> ReonicStrictExport:
        """Emit a zero-leakage ReonicStrictExport containing verbatim Checklist X UUIDs only."""
        with self._lock:
            state = self._get_state(visit_id)
            checklist_y = self.get_checklist_y(visit_id)
            return self.projector.build_reonic_strict_export(state, checklist_y)

    def preview_d3(self, d1: D1Intake) -> CompiledDecisionBatch:
        """Run instant <5 ms ClickHouse D3 pre-visit preview without persisting a visit."""
        compiled = self._resolve_compiled_checklist(d1.checklist_id)
        engine = D3Engine(
            store=self.ch_store,
            compiler=self.compiler,
            compiled_checklist=compiled,
        )
        return engine.analyze_pre_visit(visit_id="preview", d1=d1)

    def register_checklist(
        self,
        checklist_id: str,
        checklist: Checklist | dict[str, Any],
    ) -> dict[str, Any]:
        """Compile and register a dynamic Reonic Checklist template by ID."""
        cleaned_id = checklist_id.strip()
        if not cleaned_id:
            raise ValidationDomainError("checklist_id must be non-empty.")
        compiled = self.compiler.compile(checklist, checklist_id=cleaned_id)
        with self._lock:
            # check and insert under one lock so two requests cannot both pass the check
            if cleaned_id == DEFAULT_CHECKLIST_ID or cleaned_id in self._checklists:
                raise ValidationDomainError(
                    "Checklist ID already exists.", error_code="CHECKLIST_EXISTS"
                )
            self._checklists[cleaned_id] = compiled
        return _compiled_stats_dict(compiled)
