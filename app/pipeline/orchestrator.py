"""End-to-end VisitPipeline orchestrator with disk persistence, EXIF stripping, and SSE emission."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import re
import threading
import time
import uuid
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import pillow_heif
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import ValidationError

pillow_heif.register_heif_opener()
Image.MAX_IMAGE_PIXELS = 40_000_000

from app import config
from app.adapters.clickhouse_store import ClickHouseStore
from app.adapters.event_bus import InMemoryEventBus
from app.adapters.live_copilot_bridge import LiveCopilotBridge
from app.adapters.protocols import ClickHouseStoreProtocol
from app.adapters.sqlite_store import SQLiteVisitDB
from app.adapters.visit_store import (
    SAFE_VISIT_ID_RE as VISIT_STORE_SAFE_ID_RE,
)
from app.adapters.visit_store import (
    VisitEvent,
    VisitEventType,
    VisitStore,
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
    AudioAssetRecord,
    ChecklistYView,
    CompiledDecisionBatch,
    D1Intake,
    D3InsightCard,
    FlagPatchRequest,
    FlagView,
    FlywheelProvenance,
    ItemPatchRequest,
    ItemView,
    PhotoRequestCreate,
    PhotoRequestView,
    PipelineStageTrace,
    ProcessVisitResponse,
    ReonicStrictExport,
    SSEEventPayload,
    VisitReadinessReport,
    VisitSummaryView,
)
from app.pipeline import ai_layer_bridge
from app.pipeline.adjudicator import Decision1Adjudicator
from app.pipeline.checklist_compiler import (
    DEFAULT_STATIC_MAPPING_PATH,
    ChecklistCompiler,
    CompiledChecklist,
)
from app.pipeline.d2_ingest import D2Ingestor
from app.pipeline.d3_engine import D3Engine, wilson_ci_lower
from app.pipeline.facts import (
    CanonicalFactStore,
    FactCandidate,
    normalize_comparable_value,
)
from app.pipeline.projector import ChecklistProjector, VisitState
from app.pipeline.rules_dag import DeterministicRulesEngine
from app.security import (
    erase_visit_data,
    is_pii_key,
    max_upload_bytes,
    redact_pii_text,
    safe_upload_path,
    validate_upload_bytes,
)

log = logging.getLogger("orchestrator")

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STORAGE_DIR = REPO_ROOT / "data" / "visits"
DEFAULT_CHECKLIST_ID = "reonic_h360_offer_en"

_SAFE_VISIT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_MAX_LIVE_BUNDLE_BYTES = 30 * 1024 * 1024
_DEFAULT_CLIENT_CONFIDENCE_CAP = 0.6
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
    return config.is_mock_gemini()


def _validate_visit_id(visit_id: str) -> str:
    cleaned = visit_id.strip()
    if not cleaned or not _SAFE_VISIT_ID_RE.fullmatch(cleaned):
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


def _photo_request_status(item: ItemView | None) -> Literal["open", "fulfilled"]:
    """A request is fulfilled once any photo is attached to the item (or the item is gone)."""
    if item is None or any(part.attachment_ids for part in item.parts):
        return "fulfilled"
    return "open"


def _open_critical_flags(summary_y: ChecklistYView | None) -> int:
    if summary_y is None:
        return 0
    return sum(1 for f in summary_y.flags if f.status == "open" and f.severity == "critical")


def _find_flag_in_y(checklist_y: ChecklistYView, flag_id: str) -> FlagView | None:
    for flag in checklist_y.flags:
        if flag.flag_id == flag_id:
            return flag
    # Convenience fallback: match by d3_fact_id or rule_code if caller passed those.
    for flag in checklist_y.flags:
        if flag.d3_fact_id == flag_id or flag.rule_code == flag_id:
            return flag
    return None


def _is_pii_canonical_key(canonical_key: str | None) -> bool:
    """Return True if canonical_key may contain homeowner PII (DOB, customer.*, sig.*, or PII keys)."""
    if not canonical_key:
        return False
    low = canonical_key.strip().lower()
    return (
        low == "grid.customer_dob"
        or low.startswith(("customer.", "sig."))
        or is_pii_key(low)
    )


def _format_outcome_label(value: Any) -> str:
    """Format a candidate/ground-truth value into a compact PII-scrubbed string label."""
    if value is None:
        return "missing"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (list, tuple, set)):
        parts = [
            redact_pii_text(str(item).strip())
            for item in value
            if item is not None and str(item).strip()
        ]
        return ", ".join(parts) if parts else "missing"
    text = redact_pii_text(str(value).strip())
    return text if text else "missing"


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
        try:
            os.chmod(self.storage_dir, 0o700)
        except OSError:
            pass
        self.sqlite_db: SQLiteVisitDB = SQLiteVisitDB(self.storage_dir / "site_visit.db")
        self.visit_store: VisitStore = visit_store or VisitStore(
            base_dir=self.storage_dir,
            fsync=True,
            redact_event_pii=True,
            redact_snapshot_pii=False,
        )

        self.projector: ChecklistProjector = ChecklistProjector()
        self.rules_engine: DeterministicRulesEngine = DeterministicRulesEngine()
        self.adjudicator: Decision1Adjudicator = Decision1Adjudicator(self.ch_store)
        # Kept only for backwards compatibility; each VisitState owns an isolated D2Ingestor.
        self.ingestor: D2Ingestor = D2Ingestor()
        # Override point for tests; None means the real Gemini client of the AI layer.
        self.ai_call: Callable[..., dict] | None = None

        self._lock = threading.RLock()
        # NOTE: photo ids whose AI step failed, filled outside the lock (set ops are atomic under the GIL).
        self._analysis_failed: set[str] = set()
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
        candidates.append(REPO_ROOT.parent / "checklist.example.en.json")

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
        if target == root or target.parent != root or not target.is_relative_to(root):
            raise ValidationDomainError("Resolved visit directory escapes storage root.")
        return target

    def _media_dir(self, visit_id: str) -> Path:
        return self._visit_dir(visit_id) / "media"

    def _state_path(self, visit_id: str) -> Path:
        return self._visit_dir(visit_id) / "state.json"

    def _ingestor_for(self, state: VisitState) -> D2Ingestor:
        if state.ingestor is None:
            state.ingestor = D2Ingestor()
        return state.ingestor

    def _resolve_media_file(self, visit_id: str, storage_uri: str | None) -> Path | None:
        if not storage_uri:
            return None
        media_root = self._media_dir(visit_id).resolve()
        raw_path = Path(storage_uri)
        if raw_path.is_absolute():
            candidate = raw_path.resolve()
            if candidate.is_relative_to(media_root) and candidate.is_file():
                return candidate
            # Fallback if storage_dir moved: look up basename inside current visit media_root.
            rel_candidate = (media_root / raw_path.name).resolve()
            if rel_candidate.is_relative_to(media_root) and rel_candidate.is_file():
                return rel_candidate
            return None
        candidate = (media_root / raw_path).resolve()
        if candidate.is_relative_to(media_root) and candidate.is_file():
            return candidate
        return None

    def _persist_visit(self, state: VisitState) -> None:
        """Atomically persist VisitState JSON to SQLite and ``storage_dir/<visit_id>/state.json``."""
        visit_dir = self._visit_dir(state.visit_id)
        visit_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(visit_dir, 0o700)
        except OSError:
            pass
        ingestor = self._ingestor_for(state)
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
            "audio_assets": {k: v.model_dump(mode="json") for k, v in state.audio_assets.items()},
            "deferred_photo_ids": sorted(state.deferred_photo_ids),
            "analysis_failed_photos": sorted(state.analysis_failed_photos),
            "vision_observations": [
                obs.model_dump(mode="json") for obs in state.vision_observations
            ],
            "ingestor_state": ingestor.to_dict(),
            "seen_sync_keys": sorted(state.seen_sync_keys),
            "patch_idempotency": state.patch_idempotency,
            "item_revisions": state.item_revisions,
            "manual_overrides": state.manual_overrides,
            "submission_status": state.submission_status,
            "submitted_at": state.submitted_at.isoformat() if state.submitted_at else None,
            "exception_reason": state.exception_reason,
            "exception_note": state.exception_note,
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
            "photo_requests": state.photo_requests,
            "pipeline_traces": [t.model_dump(mode="json") for t in state.pipeline_traces[-50:]],
        }
        serialized = json.dumps(payload, indent=2, ensure_ascii=False)
        state_file = self._state_path(state.visit_id)
        tmp_file = state_file.with_name(f".state.{uuid.uuid4().hex[:8]}.tmp")
        fd = os.open(str(tmp_file), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(serialized)
                fh.flush()
                os.fsync(fh.fileno())
        except Exception:
            tmp_file.unlink(missing_ok=True)
            raise
        os.replace(tmp_file, state_file)
        try:
            os.chmod(state_file, 0o600)
        except OSError:
            pass

        title = state.intake.visit_label or state.intake.street_address or state.visit_id
        self.sqlite_db.upsert_visit(
            visit_id=state.visit_id,
            checklist_id=state.checklist_id,
            postal_code=state.intake.postal_code,
            title=title,
            street_address=state.intake.street_address,
            homeowner_name=state.intake.homeowner_name,
            scheduled_date=state.intake.scheduled_date,
            scheduled_window=state.intake.scheduled_window,
            submission_status=state.submission_status,
            visit_revision=state.visit_revision,
            created_at=state.created_at.isoformat(),
            updated_at=state.updated_at.isoformat(),
            state_json=serialized,
        )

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
        except Exception as exc:  # noqa: BLE001 - VisitStore mirroring must never break pipeline mutations
            log.warning(
                "VisitStore mirror skipped for %s (%s): %s",
                state.visit_id,
                event_type,
                type(exc).__name__,
            )

    def _load_state_from_dict(self, raw: dict[str, Any], label: str) -> VisitState | None:
        try:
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
            audio_assets = {
                k: AudioAssetRecord.model_validate(v)
                for k, v in (raw.get("audio_assets") or {}).items()
            }
            vision_obs = [
                VisionObservationPayload.model_validate(obs)
                for obs in (raw.get("vision_observations") or [])
            ]
            ingestor_raw = raw.get("ingestor_state")
            ingestor = D2Ingestor.from_dict(ingestor_raw) if isinstance(ingestor_raw, dict) else D2Ingestor()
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

            submitted_at_raw = raw.get("submitted_at")
            submitted_at = (
                datetime.fromisoformat(submitted_at_raw)
                if isinstance(submitted_at_raw, str)
                else None
            )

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
                audio_assets=audio_assets,
                deferred_photo_ids=set(raw.get("deferred_photo_ids") or []),
                analysis_failed_photos=set(raw.get("analysis_failed_photos") or []),
                vision_observations=vision_obs,
                ingestor=ingestor,
                seen_sync_keys=set(raw.get("seen_sync_keys") or []),
                patch_idempotency=dict(raw.get("patch_idempotency") or {}),
                item_revisions={
                    str(k): int(v) for k, v in (raw.get("item_revisions") or {}).items()
                },
                manual_overrides=dict(raw.get("manual_overrides") or {}),
                flag_dispositions=flag_disps,
                submission_status=str(raw.get("submission_status") or "not_started"),
                submitted_at=submitted_at,
                exception_reason=raw.get("exception_reason"),
                exception_note=raw.get("exception_note"),
                photo_requests={
                    str(k): dict(v)
                    for k, v in (raw.get("photo_requests") or {}).items()
                    if isinstance(v, dict)
                },
                pipeline_traces=traces,
            )
            for obs in state.vision_observations:
                state.ingestor._photo_observations[obs.photo_id] = obs
            # Rehydrate deterministic rules + projection cleanly without blocking startup on live LLM calls.
            self._recompute_state(
                state,
                run_adjudicator=False,
                bump_revision=False,
            )
            return state
        except (OSError, ValueError, KeyError, json.JSONDecodeError, ValidationError) as exc:
            log.warning(
                "Skipping corrupt visit state for visit %s (%s)",
                label,
                type(exc).__name__,
            )
            return None

    def _load_single_visit(self, state_file: Path) -> VisitState | None:
        try:
            raw = json.loads(state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.warning(
                "Skipping corrupt visit state file %s (%s)",
                state_file.parent.name,
                type(exc).__name__,
            )
            return None
        return self._load_state_from_dict(raw, state_file.parent.name)

    def _load_persisted_visits(self) -> None:
        for visit_id, raw in self.sqlite_db.load_all_state_payloads():
            loaded = self._load_state_from_dict(raw, visit_id)
            if loaded is not None:
                self._visits[loaded.visit_id] = loaded
        if not self.storage_dir.is_dir():
            return
        for entry in sorted(self.storage_dir.iterdir()):
            state_file = entry / "state.json"
            if entry.is_dir() and state_file.is_file() and entry.name not in self._visits:
                loaded = self._load_single_visit(state_file)
                if loaded is not None:
                    self._visits[loaded.visit_id] = loaded

    def _get_state(self, visit_id: str) -> VisitState:
        safe_id = _validate_visit_id(visit_id)
        state = self._visits.get(safe_id)
        if state is not None:
            return state
        raw_sql = self.sqlite_db.load_state_payload(safe_id)
        if raw_sql is not None:
            loaded = self._load_state_from_dict(raw_sql, safe_id)
            if loaded is not None:
                self._visits[safe_id] = loaded
                return loaded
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
            photo_blobs: list[tuple[bytes, str]] = []
            if not _is_mock_gemini() and self.ai_call is None and state.photos:
                for p in list(state.photos.values())[:6]:
                    if p.mime_type not in _PILLOW_PROCESSABLE_MIMES:
                        continue
                    fp = self._resolve_media_file(state.visit_id, p.storage_uri)
                    if fp is not None:
                        try:
                            raw_b = fp.read_bytes()
                            if len(raw_b) <= 4 * 1024 * 1024:
                                photo_blobs.append((raw_b, p.mime_type))
                        except OSError:
                            continue
            adj_res = self.adjudicator.adjudicate(
                visit_id=state.visit_id,
                compiled=state.compiled,
                fact_store=state.fact_store,
                rules_result=rules_res,
                d3_batch=state.compiled_batch,
                vision_observations=state.vision_observations,
                intake=state.intake,
                include_photo_bytes=photo_blobs or None,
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
            if self.sqlite_db.load_state_payload(safe_id) is not None:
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

    def server_stored_photo_ids(self, visit_id: str) -> set[str]:
        """Photo ids whose bytes this server stored under the visit's media dir (#46).

        Records registered over /sync without an upload have no server-side file and are
        excluded, so client observations cannot bind to them.
        """
        with self._lock:
            state = self._get_state(visit_id)
            media_root = self._media_dir(state.visit_id).resolve()
            stored: set[str] = set()
            for photo_id, photo in state.photos.items():
                if not photo.storage_uri:
                    continue
                resolved = self._resolve_media_file(state.visit_id, photo.storage_uri)
                if resolved is not None and resolved.is_relative_to(media_root) and resolved.is_file():
                    stored.add(photo_id)
            return stored

    def delete_visit(self, visit_id: str) -> dict[str, Any]:
        """Erase a visit (GDPR #47): state, SQLite, snapshot, event log, SSE replay, media, RAM indexes, ClickHouse.

        Raises VisitNotFoundError for unknown ids. Paths are derived from the validated id only.
        """
        safe_id = _validate_visit_id(visit_id)
        with self._lock:
            existed = (
                self.has_visit(safe_id)
                or self.sqlite_db.load_state_payload(safe_id) is not None
                or self._visit_dir(safe_id).exists()
            )
            if not existed:
                raise VisitNotFoundError(visit_id)
            state = self._visits.pop(safe_id, None)
            photo_ids: set[str] = set()
            if state is not None:
                photo_ids = set(state.photos) | {o.photo_id for o in state.vision_observations}
            for pid in photo_ids:
                self.ingestor._photo_observations.pop(pid, None)
                self._analysis_failed.discard(pid)
            create_idem = getattr(self, "_create_idempotency", None)
            if isinstance(create_idem, dict):
                for key in [k for k, v in create_idem.items() if v == safe_id]:
                    create_idem.pop(key, None)
            self.sqlite_db.delete_visit(safe_id)
            if VISIT_STORE_SAFE_ID_RE.fullmatch(safe_id):
                self.visit_store.delete_visit(safe_id)
            self.event_bus.clear(safe_id)
            erase_visit_data(safe_id, self.storage_dir)

            ch_result: dict[str, Any] = {"deleted": False, "skipped": True}
            delete_ch = getattr(self.ch_store, "delete_visit_data", None)
            if callable(delete_ch):
                try:
                    ch_result = delete_ch(safe_id)
                except Exception as exc:  # noqa: BLE001 - local GDPR erasure must succeed even if ClickHouse errors
                    log.warning(
                        "ClickHouse GDPR delete skipped for %s (%s)", safe_id, type(exc).__name__
                    )
                    ch_result = {"deleted": False, "error": type(exc).__name__}
        log.info("Visit %s erased.", safe_id)
        return {"deleted": True, "visit_id": safe_id, "clickhouse": ch_result}

    def erase_visits_older_than(self, days: int) -> list[str]:
        """Retention (#47): erase visits created more than ``days`` days ago; returns erased ids."""
        cutoff = utc_now() - timedelta(days=days)
        with self._lock:
            expired = [vid for vid, st in self._visits.items() if st.created_at < cutoff]
            for vid in expired:
                self.delete_visit(vid)
        return expired

    def photo_count(self, visit_id: str) -> int:
        """Return the number of stored photos for ``visit_id`` (0 if not found)."""
        try:
            with self._lock:
                state = self._get_state(visit_id)
                return len(state.photos)
        except (VisitNotFoundError, ValidationDomainError):
            return 0

    def has_photo(self, visit_id: str, photo_id: str) -> bool:
        """Return True if ``photo_id`` was issued and stored by the server for ``visit_id``."""
        if not photo_id or not photo_id.strip():
            return False
        try:
            with self._lock:
                state = self._get_state(visit_id)
                photo = state.photos.get(photo_id)
                return bool(photo is not None and photo.storage_uri)
        except (VisitNotFoundError, ValidationDomainError):
            return False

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
        """Return VisitSummaryView records: open critical (HIGH) flags first, then most recent."""
        with self._lock:
            ranked: list[tuple[int, VisitSummaryView]] = []
            for state in self._visits.values():
                y = state.last_checklist_y or self.projector.build_checklist_y(state)
                state.last_checklist_y = y
                ranked.append((_open_critical_flags(y), y.summary))
            ranked.sort(key=lambda r: r[1].updated_at, reverse=True)
            ranked.sort(key=lambda r: r[0], reverse=True)
            return [summary for _, summary in ranked]

    def _photo_request_view(
        self, state: VisitState, record: dict[str, Any], item: ItemView | None
    ) -> PhotoRequestView:
        return PhotoRequestView(
            request_id=str(record["request_id"]),
            visit_id=state.visit_id,
            item_id=str(record["item_id"]),
            item_title=item.title if item is not None else str(record.get("item_title") or ""),
            status=_photo_request_status(item),
            requested_by=str(record.get("requested_by") or "planner"),
            requested_at=datetime.fromisoformat(str(record["requested_at"])),
        )

    def request_photo(
        self, visit_id: str, payload: PhotoRequestCreate
    ) -> tuple[PhotoRequestView, bool]:
        """Ask the consultant for a missing photo; idempotent while the request is still open.

        Returns ``(request, created)``.
        """
        with self._lock:
            state = self._get_state(visit_id)
            current_y = self.get_checklist_y(visit_id)
            item = _find_item_in_y(current_y, payload.item_id)
            if item is None:
                raise ItemNotFoundError(visit_id, payload.item_id)
            if item.item_type != "Image":
                raise ValidationDomainError(
                    "Photo requests are only possible for photo items.",
                    error_code="NOT_A_PHOTO_ITEM",
                )

            existing = state.photo_requests.get(item.item_id)
            if existing is not None and _photo_request_status(item) == "open":
                return self._photo_request_view(state, existing, item), False

            record: dict[str, Any] = {
                "request_id": f"preq_{uuid.uuid4().hex[:12]}",
                "item_id": item.item_id,
                "item_title": item.title,
                "requested_by": payload.actor_user or payload.actor,
                "requested_at": utc_now().isoformat(),
            }
            state.photo_requests[item.item_id] = record
            self._persist_visit(state)
            self._mirror_to_visit_store(
                state,
                current_y,
                event_type="photo_requested",
                event_payload={
                    "request_id": record["request_id"],
                    "item_id": item.item_id,
                    "actor": payload.actor,
                    **({"actor_user": payload.actor_user} if payload.actor_user else {}),
                },
            )
            return self._photo_request_view(state, record, item), True

    def list_photo_requests(self, visit_id: str) -> list[PhotoRequestView]:
        """Return the visit's still-open photo requests, oldest first."""
        with self._lock:
            state = self._get_state(visit_id)
            current_y = self.get_checklist_y(visit_id)
            views = [
                self._photo_request_view(state, record, _find_item_in_y(current_y, item_id))
                for item_id, record in state.photo_requests.items()
            ]
            return sorted(
                (v for v in views if v.status == "open"), key=lambda v: v.requested_at
            )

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
        """Run AI-layer photo validation + slot routing outside any lock; never raises."""
        if (
            defer_recompute
            or not self._ai_enabled()
            or mime_type not in _PILLOW_PROCESSABLE_MIMES
        ):
            return [], None
        try:
            return ai_layer_bridge.analyze_photo(data, photo_id, hint, **self._ai_kwargs())
        except Exception as exc:  # noqa: BLE001 - model step must never break the request
            if self.ai_call is None and config.MODEL_VISION != config.MODEL_FAST:
                log.warning(
                    "ai_layer photo step falling back to %s after %s",
                    config.MODEL_FAST,
                    type(exc).__name__,
                )
                try:
                    return ai_layer_bridge.analyze_photo(
                        data, photo_id, hint, model=config.MODEL_FAST
                    )
                except Exception as fallback_exc:  # noqa: BLE001 - fallback must never break upload
                    log.warning(
                        "ai_layer photo fallback skipped (%s)",
                        type(fallback_exc).__name__,
                    )
                    self._analysis_failed.add(photo_id)
                    return [], None
            log.warning("ai_layer photo step skipped (%s)", type(exc).__name__)
            self._analysis_failed.add(photo_id)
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

    @classmethod
    def _validate_photo_upload(cls, data: bytes, filename: str) -> str:
        """Validate upload magic bytes and size; map errors onto domain HTTP exceptions."""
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
        return mime_type

    def _persist_uploaded_photo(
        self,
        state: VisitState,
        *,
        clean_bytes: bytes,
        filename: str,
        mime_type: str,
        stored_mime: str,
        hint_part_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> tuple[PhotoCapturePayload, bytes, bool, str | None]:
        """Dedupe, persist sanitized photo bytes under lock with a server-issued UUID, and add slot candidate."""
        effective_key = (
            idempotency_key.strip()
            if idempotency_key and idempotency_key.strip()
            else None
        )
        if effective_key and effective_key in state.photo_idempotency:
            existing_photo_id = state.photo_idempotency[effective_key]
            existing = state.photos.get(existing_photo_id)
            if existing is not None:
                return existing, b"", True, effective_key

        stored_filename = (
            Path(filename).with_suffix(".jpg").name
            if mime_type == "image/heic" and stored_mime == "image/jpeg"
            else Path(filename).name
        )

        media_dir = self._media_dir(state.visit_id)
        media_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(media_dir, 0o700)
        except OSError:
            pass
        try:
            saved_path = safe_upload_path(media_dir, stored_filename)
        except ValueError as exc:
            raise UnsupportedMediaTypeError(str(exc)) from exc

        saved_path.write_bytes(clean_bytes)
        try:
            os.chmod(saved_path, 0o600)
        except OSError:
            pass
        sha256_hex = hashlib.sha256(clean_bytes).hexdigest()
        photo_id = f"photo-{uuid.uuid4().hex[:12]}"

        payload = PhotoCapturePayload(
            photo_id=photo_id,
            filename=stored_filename,
            mime_type=stored_mime,  # type: ignore[arg-type]
            sha256=sha256_hex,
            byte_size=len(clean_bytes),
            hint_part_id=hint_part_id,
            storage_uri=saved_path.name,
        )
        state.photos[photo_id] = payload
        if effective_key:
            state.photo_idempotency[effective_key] = photo_id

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
        return payload, clean_bytes, False, effective_key

    def _attach_ai_photo_result(
        self,
        state: VisitState,
        photo_id: str,
        ai_candidates: list[FactCandidate],
        ai_vision_obs: VisionObservationPayload | None,
    ) -> None:
        """Attach AI-layer candidates, failed-analysis flag state, and slot/quality observation under lock."""
        if photo_id in self._analysis_failed:
            self._analysis_failed.discard(photo_id)
            state.analysis_failed_photos.add(photo_id)
        for cand in ai_candidates:
            state.fact_store.add_candidate(cand)
        if ai_vision_obs is None:
            return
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
        ingestor = self._ingestor_for(state)
        ingestor.ingest_vision_observation(slot_quality_obs, state.fact_store)
        ingestor._photo_observations[photo_id] = ai_vision_obs
        state.deferred_photo_ids.discard(photo_id)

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
        mime_type = self._validate_photo_upload(data, filename)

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

        with self._lock:
            state = self._get_state(visit_id)
            payload, persisted_bytes, deduped, effective_key = self._persist_uploaded_photo(
                state,
                clean_bytes=clean_bytes,
                filename=filename,
                mime_type=mime_type,
                stored_mime=stored_mime,
                hint_part_id=hint_part_id,
                idempotency_key=idempotency_key,
            )
            if deduped:
                return payload, True
            photo_id = payload.photo_id
            if defer_recompute and stored_mime in _PILLOW_PROCESSABLE_MIMES:
                state.deferred_photo_ids.add(photo_id)

            if not defer_recompute and self._ai_enabled():
                # Cheap projection (~5 ms, no adjudicator) so the backoffice fills the slot
                # before the multi-second vision call returns; the analysis emits a second event.
                _, _, early_items = self._recompute_state(
                    state, run_adjudicator=False, bump_revision=True
                )
                self.event_bus.publish_sync(
                    SSEEventPayload(
                        event_type="photo_processed",
                        visit_id=state.visit_id,
                        visit_revision=state.visit_revision,
                        changed_item_ids=early_items,
                        message=f"Received photo {photo_id}, analysing...",
                    )
                )

        # Model call runs without the pipeline lock so other requests are not blocked.
        ai_candidates, ai_vision_obs = self._ai_photo_analysis(
            persisted_bytes,
            stored_mime,
            photo_id,
            hint_part_id,
            defer_recompute=defer_recompute,
        )

        with self._lock:
            state = self._get_state(visit_id)
            self._attach_ai_photo_result(state, photo_id, ai_candidates, ai_vision_obs)

            changed_items: list[str] = []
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

    def store_photos_batch(
        self,
        visit_id: str,
        items: Sequence[tuple[bytes, str, str | None, str | None]],
        *,
        defer_recompute: bool = False,
        max_workers: int = 5,
    ) -> list[PhotoCapturePayload]:
        """Store multiple photos, run AI photo analysis concurrently, and recompute once."""
        if not items:
            return []

        validated: list[tuple[bytes, str, str, str, str | None, str | None]] = []
        for data, filename, hint, idem in items:
            mime_type = self._validate_photo_upload(data, filename)
            clean_bytes, stored_mime = _strip_exif_and_transpose(data, mime_type)
            validated.append((clean_bytes, filename, mime_type, stored_mime, hint, idem))

        stored_results: list[PhotoCapturePayload] = []
        pending_ai: list[tuple[str, bytes, str, str | None, str | None]] = []

        with self._lock:
            state = self._get_state(visit_id)
            for clean_bytes, filename, mime_type, stored_mime, hint, idem in validated:
                payload, persisted_bytes, deduped, effective_key = self._persist_uploaded_photo(
                    state,
                    clean_bytes=clean_bytes,
                    filename=filename,
                    mime_type=mime_type,
                    stored_mime=stored_mime,
                    hint_part_id=hint,
                    idempotency_key=idem,
                )
                stored_results.append(payload)
                if not deduped:
                    pending_ai.append(
                        (payload.photo_id, persisted_bytes, stored_mime, hint, effective_key)
                    )

        # Run AI vision triage/extraction concurrently across all new photos outside the lock.
        ai_outputs: list[tuple[str, list[FactCandidate], VisionObservationPayload | None]] = []
        if pending_ai:
            worker_count = max(1, min(max_workers, len(pending_ai)))
            if worker_count == 1:
                pid, cbytes, mtype, hint, _ = pending_ai[0]
                cands, obs = self._ai_photo_analysis(
                    cbytes, mtype, pid, hint, defer_recompute=False
                )
                ai_outputs.append((pid, cands, obs))
            else:
                with ThreadPoolExecutor(max_workers=worker_count) as pool:
                    futures = [
                        (
                            pid,
                            pool.submit(
                                self._ai_photo_analysis,
                                cbytes,
                                mtype,
                                pid,
                                hint,
                                defer_recompute=False,
                            ),
                        )
                        for pid, cbytes, mtype, hint, _ in pending_ai
                    ]
                    for pid, fut in futures:
                        cands, obs = fut.result()
                        ai_outputs.append((pid, cands, obs))

        with self._lock:
            state = self._get_state(visit_id)
            for pid, cands, obs in ai_outputs:
                self._attach_ai_photo_result(state, pid, cands, obs)

            changed_items: list[str] = []
            if not defer_recompute and pending_ai:
                _, _, changed_items = self._recompute_state(
                    state, run_adjudicator=True, bump_revision=True
                )
            elif pending_ai:
                state.updated_at = utc_now()

            self._persist_visit(state)
            if state.last_checklist_y is not None:
                for pid, _, _, hint, effective_key in pending_ai:
                    self._mirror_to_visit_store(
                        state,
                        state.last_checklist_y,
                        event_type="d2_event",
                        idempotency_key=effective_key,
                        event_payload={
                            "kind": "photo_stored",
                            "photo_id": pid,
                            "hint_part_id": hint,
                        },
                    )
            if pending_ai:
                self.event_bus.publish_sync(
                    SSEEventPayload(
                        event_type="photo_processed",
                        visit_id=state.visit_id,
                        visit_revision=state.visit_revision,
                        changed_item_ids=changed_items,
                        message=f"Stored batch of {len(pending_ai)} photo(s).",
                    )
                )
        return stored_results

    def ingest_live_bundle(
        self,
        visit_id: str,
        bundle: dict[str, Any],
        *,
        defer_recompute: bool = False,
        run_photo_ai: bool = False,
        max_workers: int = 5,
        client_confidence_cap: float | None = _DEFAULT_CLIENT_CONFIDENCE_CAP,
    ) -> SyncBatchResponse:
        """Ingest a Vision Duo (`live-copilot`) session bundle with strict upload and trust-boundary guards."""
        normalized_bundle: dict[str, Any] = dict(bundle)
        session_id = str((bundle.get("session") or {}).get("id", "0"))
        raw_photos = [dict(p) for p in (bundle.get("photos") or []) if isinstance(p, dict)]
        raw_observations = [
            dict(o) for o in (bundle.get("observations") or []) if isinstance(o, dict)
        ]
        raw_flags = [dict(f) for f in (bundle.get("flags") or []) if isinstance(f, dict)]

        single_max_bytes = max_upload_bytes()
        max_b64_len = ((single_max_bytes * 4) // 3) + 16
        total_decoded_bytes = 0
        decoded_photos: list[tuple[int, str, bytes, str, str, str | None]] = []

        for idx, photo in enumerate(raw_photos):
            # Trust boundary: strip client-supplied filesystem paths or storage URIs.
            photo.pop("path", None)
            photo.pop("storage_uri", None)

            raw_b64 = photo.pop("image_base64", None)
            if not isinstance(raw_b64, str) or not raw_b64.strip():
                continue
            b64_body = raw_b64.strip()
            if b64_body.startswith("data:") and "," in b64_body:
                b64_body = b64_body.split(",", 1)[1]
            if len(b64_body) > max_b64_len:
                raise ValidationDomainError(
                    f"Bundle photo index {idx} exceeds maximum allowed size.",
                    error_code="PAYLOAD_TOO_LARGE",
                )
            try:
                raw_bytes = base64.b64decode(b64_body, validate=True)
            except (ValueError, TypeError) as exc:
                raise ValidationDomainError(
                    f"Invalid image_base64 payload for bundle photo index {idx}.",
                    error_code="BAD_REQUEST",
                ) from exc

            total_decoded_bytes += len(raw_bytes)
            if total_decoded_bytes > _MAX_LIVE_BUNDLE_BYTES:
                raise ValidationDomainError(
                    "Cumulative live-bundle photo payload exceeds 30 MiB limit.",
                    error_code="PAYLOAD_TOO_LARGE",
                )

            filename = str(photo.get("filename") or f"live_photo_{idx}.jpg")
            mime_type = self._validate_photo_upload(raw_bytes, filename)
            clean_bytes, stored_mime = _strip_exif_and_transpose(raw_bytes, mime_type)
            client_photo_id = str(photo.get("photo_id") or f"lcb_photo_{idx}")
            hint = str(photo.get("slot_id") or photo.get("hint_part_id") or "").strip() or None
            decoded_photos.append((idx, client_photo_id, clean_bytes, mime_type, stored_mime, hint))

        pending_ai: list[tuple[str, bytes, str, str | None]] = []
        client_to_server_photo_id: dict[str, str] = {}
        server_persisted_ids: set[str] = set()

        if decoded_photos:
            with self._lock:
                state = self._get_state(visit_id)
                for idx, client_photo_id, clean_bytes, mime_type, stored_mime, hint in decoded_photos:
                    filename = str(raw_photos[idx].get("filename") or f"live_photo_{idx}.jpg")
                    payload, persisted_bytes, deduped, _ = self._persist_uploaded_photo(
                        state,
                        clean_bytes=clean_bytes,
                        filename=filename,
                        mime_type=mime_type,
                        stored_mime=stored_mime,
                        hint_part_id=None,  # slot routing comes via LiveCopilotBridge envelopes
                        idempotency_key=f"lcb_media:{visit_id}:{session_id}:{client_photo_id}",
                    )
                    server_pid = payload.photo_id
                    client_to_server_photo_id[client_photo_id] = server_pid
                    server_persisted_ids.add(server_pid)
                    raw_photos[idx]["photo_id"] = server_pid
                    raw_photos[idx]["filename"] = payload.filename
                    raw_photos[idx]["path"] = payload.storage_uri
                    if run_photo_ai and not deduped:
                        pending_ai.append((server_pid, persisted_bytes, stored_mime, hint))
                self._persist_visit(state)

        # Remap client photo references in observations and flags to server-issued UUIDs.
        if client_to_server_photo_id:
            for obs in raw_observations:
                ref_pid = obs.get("photo_id")
                if isinstance(ref_pid, str) and ref_pid in client_to_server_photo_id:
                    obs["photo_id"] = client_to_server_photo_id[ref_pid]
            for flg in raw_flags:
                ref_pid = flg.get("photo_id")
                if isinstance(ref_pid, str) and ref_pid in client_to_server_photo_id:
                    flg["photo_id"] = client_to_server_photo_id[ref_pid]

        if pending_ai:
            ai_outputs: list[tuple[str, list[FactCandidate], VisionObservationPayload | None]] = []
            with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(pending_ai)))) as pool:
                futures = [
                    (
                        pid,
                        pool.submit(
                            self._ai_photo_analysis,
                            cbytes,
                            mtype,
                            pid,
                            hint,
                            defer_recompute=False,
                        ),
                    )
                    for pid, cbytes, mtype, hint in pending_ai
                ]
                for pid, fut in futures:
                    cands, obs = fut.result()
                    ai_outputs.append((pid, cands, obs))
            with self._lock:
                state = self._get_state(visit_id)
                for pid, cands, obs in ai_outputs:
                    self._attach_ai_photo_result(state, pid, cands, obs)

        normalized_bundle["photos"] = raw_photos
        normalized_bundle["observations"] = raw_observations
        normalized_bundle["flags"] = raw_flags
        with self._lock:
            state = self._get_state(visit_id)
            ingestor = self._ingestor_for(state)
        bridge = LiveCopilotBridge(ingestor=ingestor)
        envelopes = bridge.translate_bundle(visit_id, normalized_bundle)

        hardened_envelopes: list[D2EventEnvelope] = []
        for env in envelopes:
            body = env.payload
            if isinstance(body, VisionObservationPayload) and client_confidence_cap is not None:
                body = body.model_copy(
                    update={"confidence": min(body.confidence, client_confidence_cap)}
                )
            elif isinstance(body, PhotoCapturePayload) and body.photo_id not in server_persisted_ids:
                body = body.model_copy(update={"storage_uri": None})
            hardened_envelopes.append(env.model_copy(update={"payload": body}))

        return self.sync_events(
            visit_id,
            SyncBatchRequest(
                client_id="live-copilot",
                defer_recompute=defer_recompute,
                events=hardened_envelopes,
            ),
        )

    def get_photo_bytes(self, visit_id: str, photo_id: str) -> tuple[bytes, str, str]:
        """Return ``(raw_bytes, mime_type, filename)`` for a stored visit photo/PDF."""
        with self._lock:
            state = self._get_state(visit_id)
            photo = state.photos.get(photo_id)
            if photo is None or not photo.storage_uri:
                raise PhotoNotFoundError(visit_id, photo_id)
            file_path = self._resolve_media_file(state.visit_id, photo.storage_uri)
            if file_path is None:
                raise PhotoNotFoundError(visit_id, photo_id)
            return file_path.read_bytes(), photo.mime_type, photo.filename

    def store_audio_asset(
        self,
        visit_id: str,
        *,
        audio_id: str,
        data: bytes,
        filename: str,
        mime_type: str = "audio/wav",
        duration_seconds: float | None = None,
        transcript_text: str | None = None,
        speaker: str = "consultant",
    ) -> AudioAssetRecord:
        """Persist an uploaded voice note/walkthrough audio file under visit media/."""
        with self._lock:
            state = self._get_state(visit_id)
            media_dir = self._media_dir(state.visit_id)
            media_dir.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(media_dir, 0o700)
            except OSError:
                pass
            ext_to_mime = {
                ".wav": "audio/wav",
                ".pcm": "application/octet-stream",
                ".m4a": "audio/mp4",
                ".ogg": "audio/ogg",
                ".webm": "audio/webm",
            }
            ext = Path(filename or "note.wav").suffix.lower()
            if ext not in ext_to_mime:
                ext = ".wav"
            canonical_mime = ext_to_mime[ext]
            safe_name = f"{audio_id}{ext}"
            saved_path = safe_upload_path(
                media_dir,
                safe_name,
                allowed_suffixes=frozenset(ext_to_mime.keys()),
            )
            saved_path.write_bytes(data)
            try:
                os.chmod(saved_path, 0o600)
            except OSError:
                pass
            record = AudioAssetRecord(
                audio_id=audio_id,
                filename=Path(filename or safe_name).name,
                mime_type=canonical_mime,
                byte_size=len(data),
                duration_seconds=duration_seconds,
                transcript_text=transcript_text,
                speaker=speaker,
                storage_uri=saved_path.name,
            )
            state.audio_assets[audio_id] = record
            state.updated_at = utc_now()
            self._persist_visit(state)
            return record

    def get_audio_bytes(self, visit_id: str, audio_id: str) -> tuple[bytes, str, str]:
        """Return ``(raw_bytes, mime_type, filename)`` for a stored visit audio recording."""
        allowed_mimes = frozenset(
            {"audio/wav", "audio/mp4", "audio/ogg", "audio/webm", "application/octet-stream"}
        )
        with self._lock:
            state = self._get_state(visit_id)
            audio = state.audio_assets.get(audio_id)
            if audio is None or not audio.storage_uri:
                raise PhotoNotFoundError(visit_id, audio_id)
            file_path = self._resolve_media_file(state.visit_id, audio.storage_uri)
            if file_path is None:
                raise PhotoNotFoundError(visit_id, audio_id)
            safe_mime = (
                audio.mime_type if audio.mime_type in allowed_mimes else "application/octet-stream"
            )
            return file_path.read_bytes(), safe_mime, audio.filename

    def process_visit(self, visit_id: str) -> ProcessVisitResponse:
        """Run parallel Gemini vision analysis on all deferred/unanalyzed photos + single recompute."""
        jobs: list[tuple[str, bytes, str, str | None]] = []
        with self._lock:
            state = self._get_state(visit_id)
            analyzed_ids = {obs.photo_id for obs in state.vision_observations}
            target_ids = sorted(
                state.deferred_photo_ids
                | {
                    pid
                    for pid, p in state.photos.items()
                    if p.mime_type in _PILLOW_PROCESSABLE_MIMES
                    and pid not in analyzed_ids
                    and pid not in state.analysis_failed_photos
                }
            )
            for pid in target_ids:
                photo = state.photos.get(pid)
                if photo is None or photo.mime_type not in _PILLOW_PROCESSABLE_MIMES:
                    state.deferred_photo_ids.discard(pid)
                    continue
                fp = self._resolve_media_file(state.visit_id, photo.storage_uri)
                if fp is None:
                    state.deferred_photo_ids.discard(pid)
                    continue
                jobs.append((pid, fp.read_bytes(), photo.mime_type, photo.hint_part_id))

        results: dict[str, tuple[list[FactCandidate], VisionObservationPayload | None]] = {}
        if jobs and self._ai_enabled():
            def _run_one(
                job: tuple[str, bytes, str, str | None],
            ) -> tuple[str, list[FactCandidate], VisionObservationPayload | None]:
                pid, raw_bytes, mime_type, hint = job
                cands, obs = self._ai_photo_analysis(
                    raw_bytes,
                    mime_type,
                    pid,
                    hint,
                    defer_recompute=False,
                )
                return pid, cands, obs

            max_workers = min(4, len(jobs))
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                for pid, cands, obs in pool.map(_run_one, jobs):
                    results[pid] = (cands, obs)

        processed_ids: list[str] = []
        failed_ids: list[str] = []
        with self._lock:
            state = self._get_state(visit_id)
            ingestor = self._ingestor_for(state)
            for pid, _raw, _mime, _hint in jobs:
                state.deferred_photo_ids.discard(pid)
                if pid in self._analysis_failed:
                    self._analysis_failed.discard(pid)
                    state.analysis_failed_photos.add(pid)
                    failed_ids.append(pid)
                    continue
                cands, obs = results.get(pid, ([], None))
                for cand in cands:
                    state.fact_store.add_candidate(cand)
                if obs is not None:
                    state.vision_observations.append(obs)
                    has_door_cand = any(
                        c.canonical_key == "electrical.meter_cabinet_door_closed"
                        for c in cands
                    )
                    slot_quality_obs = obs.model_copy(
                        update={
                            "extracted_facts": {},
                            "hazards_detected": [],
                            "door_closed_detected": (
                                False if has_door_cand else obs.door_closed_detected
                            ),
                        }
                    )
                    ingestor.ingest_vision_observation(slot_quality_obs, state.fact_store)
                    ingestor._photo_observations[pid] = obs
                    processed_ids.append(pid)
                elif not self._ai_enabled():
                    # Mock/offline mode still marks deferred photos resolved so readiness reflects facts.
                    processed_ids.append(pid)

            checklist_y, _, changed_items = self._recompute_state(
                state,
                run_adjudicator=True,
                bump_revision=True,
            )
            readiness = self.projector.build_readiness_report(state, checklist_y)
            self._persist_visit(state)
            self._mirror_to_visit_store(
                state,
                checklist_y,
                event_type="d2_event",
                event_payload={
                    "kind": "batch_process",
                    "processed_count": len(processed_ids),
                    "failed_count": len(failed_ids),
                },
            )
            self.event_bus.publish_sync(
                SSEEventPayload(
                    event_type="y_delta",
                    visit_id=state.visit_id,
                    visit_revision=state.visit_revision,
                    changed_item_ids=changed_items,
                    message=f"Processed {len(processed_ids)} photo(s) and recomputed Checklist Y.",
                )
            )
            return ProcessVisitResponse(
                visit_id=state.visit_id,
                visit_revision=state.visit_revision,
                processed_photo_ids=processed_ids,
                failed_photo_ids=failed_ids,
                checklist_y=checklist_y,
                readiness=readiness,
            )

    def get_readiness_report(self, visit_id: str) -> VisitReadinessReport:
        """Compute authoritative pre-departure readiness report for a visit."""
        with self._lock:
            state = self._get_state(visit_id)
            checklist_y = self.get_checklist_y(visit_id)
            return self.projector.build_readiness_report(state, checklist_y)

    def submit_visit(
        self,
        visit_id: str,
        *,
        submission_completeness: str = "complete",
        exception_reason: str | None = None,
        exception_note: str | None = None,
        overridden_issue_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """Persist visit submission or Force Pass field exception + recompute + SSE."""
        resolved_flags: list[str] = []
        with self._lock:
            state = self._get_state(visit_id)
            if submission_completeness == "exception":
                note = f"Field exception ({exception_reason or 'unspecified'}): {exception_note or ''}".strip()
                for issue_id in overridden_issue_ids or []:
                    flag_id = issue_id.removeprefix("flag:").removeprefix("flag-")
                    try:
                        self.patch_flag(
                            visit_id,
                            flag_id,
                            FlagPatchRequest(
                                status="resolved",
                                actor="consultant",
                                resolution_note=note,
                            ),
                        )
                        resolved_flags.append(flag_id)
                    except FlagNotFoundError:
                        continue
                state.submission_status = "exception"
                state.exception_reason = exception_reason
                state.exception_note = exception_note
            else:
                state.submission_status = "submitted"
            state.submitted_at = utc_now()
            checklist_y, _, changed_items = self._recompute_state(
                state,
                run_adjudicator=False,
                bump_revision=True,
            )
            readiness = self.projector.build_readiness_report(state, checklist_y)
            self._persist_visit(state)
            self._mirror_to_visit_store(
                state,
                checklist_y,
                event_type="d2_event",
                event_payload={
                    "kind": "visit_submitted",
                    "submission_completeness": submission_completeness,
                    "resolved_flags": resolved_flags,
                },
            )
            self.event_bus.publish_sync(
                SSEEventPayload(
                    event_type="y_delta",
                    visit_id=state.visit_id,
                    visit_revision=state.visit_revision,
                    changed_item_ids=changed_items,
                    message=f"Visit marked {state.submission_status}.",
                )
            )
            return {
                "ok": True,
                "visit_id": state.visit_id,
                "submission_completeness": submission_completeness,
                "submission_status": state.submission_status,
                "submitted_at": state.submitted_at.isoformat(),
                "resolved_flags": resolved_flags,
                "readiness": readiness.model_dump(mode="json"),
            }

    def apply_ios_answers(
        self,
        visit_id: str,
        answers: list[dict[str, Any]],
    ) -> list[str]:
        """Apply manual iOS checklist answers cleanly via validated human overrides."""
        applied_ids: list[str] = []
        with self._lock:
            state = self._get_state(visit_id)
            for ans in answers:
                raw_item_id = (ans.get("item_id") or "").strip()
                raw_slot_id = (ans.get("slot_id") or "").strip()
                value = ans.get("value")
                if value is None:
                    continue
                target_item_id: str | None = None
                if raw_item_id and raw_item_id in state.compiled.items_by_id:
                    target_item_id = raw_item_id
                elif raw_slot_id and raw_slot_id in state.compiled.items_by_id:
                    target_item_id = raw_slot_id
                elif raw_slot_id:
                    # Match by part_id or canonical_key when iOS passes slot_id.
                    for iid, meta in state.compiled.items_by_id.items():
                        if meta.canonical_key == raw_slot_id or any(
                            p.part_id == raw_slot_id for p in meta.parts
                        ):
                            target_item_id = iid
                            break
                if target_item_id is None:
                    continue
                try:
                    patch = self.build_backoffice_compat_patch(
                        visit_id,
                        target_item_id,
                        value=value if isinstance(value, (str, list)) else str(value),
                        resolved_by="consultant",
                    )
                    self.patch_item(visit_id, target_item_id, patch)
                    applied_ids.append(target_item_id)
                except (ItemNotFoundError, ValidationDomainError, RevisionConflictError):
                    continue
        return applied_ids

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
                ingestor = self._ingestor_for(state)
                ing_accepted, ing_deduped, _touched_keys = ingestor.ingest_envelopes(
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
                sib_ov["cleared"] = False
                sib_ov["signed"] = False
                sib_ov.pop("selected_part_id", None)
                sib_ov.pop("text_value", None)
                sib_ov.pop("checked_parts", None)
                sib_ov.pop("attachment_ids_by_part", None)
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

    def _capture_prior_item_prediction(
        self,
        state: VisitState,
        item_id: str,
        canonical_key: str | None,
        item_type: str,
        valid_parts: dict[str, Any],
        part_id: str | None = None,
    ) -> tuple[Any, float | None]:
        """Snapshot AI pipeline's prior prediction & confidence before a human override."""
        prior_dec = (
            state.adjudication_result.item_decisions.get(item_id)
            if state.adjudication_result is not None
            else None
        )
        prior_rec = state.fact_store.get_record(canonical_key) if canonical_key else None
        if prior_rec is None and item_type == "Image" and part_id:
            prior_rec = state.fact_store.get_record(f"photo_slot.{part_id}")

        prior_val: Any = None
        if prior_dec is not None:
            if item_type == "Radio" and prior_dec.selected_part_id in valid_parts:
                prior_val = valid_parts[prior_dec.selected_part_id].label
            elif item_type == "Checkbox" and prior_dec.checked_part_ids:
                prior_val = [
                    valid_parts[pid].label
                    for pid in prior_dec.checked_part_ids
                    if pid in valid_parts
                ]
            elif prior_dec.value is not None:
                prior_val = prior_dec.value

        if prior_val is None and prior_rec is not None and prior_rec.status != "missing":
            prior_val = prior_rec.resolved_value

        prior_prob: float | None = None
        if prior_dec is not None and prior_dec.confidence is not None:
            prior_prob = float(prior_dec.confidence)
        elif prior_rec is not None and prior_rec.status != "missing":
            prior_prob = float(prior_rec.confidence)

        return prior_val, prior_prob

    def _log_human_feedback_outcome(
        self,
        *,
        visit_id: str,
        question_id: str,
        question_type: str,
        canonical_key: str | None,
        prior_value: Any,
        prior_prob: float | None,
        ground_truth_value: Any,
        is_correct_override: bool | None = None,
    ) -> None:
        """Emit pseudonymous closed-loop human_feedback_outcome telemetry (zero PII, never raises)."""
        try:
            if is_correct_override is not None:
                is_correct = bool(is_correct_override)
            elif prior_value is None:
                is_correct = False
            else:
                is_correct = (
                    normalize_comparable_value(prior_value)
                    == normalize_comparable_value(ground_truth_value)
                )

            if _is_pii_canonical_key(canonical_key):
                predicted_label = "[REDACTED]"
                ground_truth_label = "[REDACTED]"
            else:
                predicted_label = _format_outcome_label(prior_value)[:128]
                ground_truth_label = _format_outcome_label(ground_truth_value)[:128]

            prob = round(
                max(0.0, min(0.9999, float(prior_prob if prior_prob is not None else 0.5))),
                4,
            )
            self.ch_store.log_decision_event(
                call_id=f"human-fb-{uuid.uuid4().hex[:12]}",
                visit_id=visit_id,
                model_name=config.MODEL_DECISION,
                stage="human_feedback_outcome",
                question_id=question_id[:64],
                question_type=question_type,
                predicted_label=predicted_label,
                predicted_prob=prob,
                is_first_in_call=True,
                call_latency_ms=0,
                input_tokens=0,
                output_tokens=0,
                cost_usd=0.0,
                baseline_all_llm_cost_usd=0.0,
                is_correct=is_correct,
                ground_truth_label=ground_truth_label,
            )
        except Exception as exc:  # noqa: BLE001 - telemetry must never break PATCH
            log.warning(
                "Closed-loop feedback outcome logging skipped for %s (%s): %s",
                visit_id,
                question_id,
                type(exc).__name__,
            )

    def _find_locking_signature_id(self, state: VisitState, item_id: str) -> str | None:
        """Return the ID of a signed locksSegment SignatureItem in the same segment, if any."""
        meta = state.compiled.items_by_id.get(item_id)
        if meta is None:
            return None
        blocks = state.compiled.checklist.blocks
        if not (0 <= meta.block_index < len(blocks)):
            return None
        segments = blocks[meta.block_index].segments
        if not (0 <= meta.segment_index < len(segments)):
            return None
        for seg_item in segments[meta.segment_index].items:
            if (
                isinstance(seg_item, SignatureItem)
                and seg_item.locksSegment
                and seg_item.id != item_id
                and state.manual_overrides.get(seg_item.id, {}).get("signed") is True
            ):
                return seg_item.id
        return None

    def patch_item(
        self,
        visit_id: str,
        item_id: str,
        patch: ItemPatchRequest,
        *,
        idempotency_key: str | None = None,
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

            # Enforce Reonic SignatureItem.locksSegment invariant.
            if patch.action in {"set_value", "clear", "mark_not_applicable"}:
                locking_sig_id = self._find_locking_signature_id(state, item_id)
                if locking_sig_id is not None:
                    raise ValidationDomainError(
                        f"Segment is locked by signed signature {locking_sig_id!r}; unlock or clear the signature first.",
                        error_code="SEGMENT_LOCKED",
                        detail={
                            "item_id": item_id,
                            "locking_signature_id": locking_sig_id,
                        },
                    )

            item_type = meta.item_type if meta is not None else existing_view.item_type  # type: ignore[union-attr]
            canonical_key = meta.canonical_key if meta is not None else None
            valid_parts = {p.part_id: p for p in meta.parts} if meta is not None else {}

            # Validate action & payload against item type.
            if item_type == "Signature":
                if patch.action not in {"sign", "clear", "unlock", "mark_not_applicable"}:
                    raise ValidationDomainError(
                        "Signature items only accept action='sign', 'clear', 'unlock', or 'mark_not_applicable'.",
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
                    unknown_atts = [aid for aid in patch.attachment_ids if aid not in state.photos]
                    if unknown_atts:
                        raise ValidationDomainError(
                            "One or more attachment_ids do not belong to uploaded photos of this visit.",
                            error_code="BAD_REQUEST",
                            detail={"unknown_attachment_ids": unknown_atts},
                        )
                elif item_type == "Freetext" and patch.text_value is None:
                    raise ValidationDomainError(
                        "text_value is required when patching a Freetext item.",
                        error_code="BAD_REQUEST",
                    )

            # Snapshot AI prediction before applying human edit for closed-loop telemetry.
            prior_val_for_fb: Any = None
            prior_prob_for_fb: float | None = None
            ground_truth_for_fb: Any = None
            if patch.action == "set_value":
                prior_val_for_fb, prior_prob_for_fb = self._capture_prior_item_prediction(
                    state,
                    item_id=item_id,
                    canonical_key=canonical_key,
                    item_type=item_type,
                    valid_parts=valid_parts,
                    part_id=patch.part_id,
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
                ov["signed"] = False
                ov.pop("selected_part_id", None)
                ov.pop("text_value", None)
                ov.pop("checked_parts", None)
                ov.pop("attachment_ids_by_part", None)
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
                    chosen_label = valid_parts[patch.selected_part_id].label
                    ground_truth_for_fb = chosen_label
                    if canonical_key:
                        state.fact_store.pin_human_value(
                            canonical_key=canonical_key,
                            value=chosen_label,
                            actor=patch.actor,
                            note=patch.note,
                        )
                elif item_type == "Freetext":
                    ov["text_value"] = patch.text_value
                    ground_truth_for_fb = patch.text_value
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
                    selected_labels = [
                        valid_parts[pid].label
                        for pid, is_on in checked_map.items()
                        if is_on and pid in valid_parts
                    ]
                    ground_truth_for_fb = selected_labels
                    if canonical_key:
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
                    ground_truth_for_fb = list(patch.attachment_ids)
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
                    "actor": patch.actor,
                    **({"actor_user": patch.actor_user} if patch.actor_user else {}),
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
            if patch.action == "set_value":
                self._log_human_feedback_outcome(
                    visit_id=state.visit_id,
                    question_id=canonical_key or item_id,
                    question_type="choice" if item_type in {"Radio", "Checkbox"} else "noul",
                    canonical_key=canonical_key,
                    prior_value=prior_val_for_fb,
                    prior_prob=prior_prob_for_fb,
                    ground_truth_value=ground_truth_for_fb,
                )
            return updated_item

    def patch_flag(
        self,
        visit_id: str,
        flag_id: str,
        patch: FlagPatchRequest,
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
                self.sqlite_db.record_flywheel_confirmation(
                    visit_id=state.visit_id,
                    plz=state.intake.postal_code,
                    era_bucket=state.intake.resolved_era_bucket.value,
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

            # Snapshot prior override item prediction before applying inline FlagPatchRequest override.
            ov_prior_key: str | None = None
            ov_prior_val: Any = None
            ov_prior_prob: float | None = None
            if patch.override_item_id and patch.override_value is not None:
                ov_meta = state.compiled.items_by_id.get(patch.override_item_id)
                if ov_meta is not None:
                    ov_prior_key = ov_meta.canonical_key
                    ov_valid_parts = {p.part_id: p for p in ov_meta.parts}
                    ov_prior_val, ov_prior_prob = self._capture_prior_item_prediction(
                        state,
                        item_id=patch.override_item_id,
                        canonical_key=ov_prior_key,
                        item_type=ov_meta.item_type,
                        valid_parts=ov_valid_parts,
                        part_id=patch.override_part_id,
                    )
                    if ov_meta.canonical_key:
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
                "resolved_by": patch.actor,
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
                    "actor": patch.actor,
                    **({"actor_user": patch.actor_user} if patch.actor_user else {}),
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

            if rule_code and patch.status in {"confirmed", "dismissed"}:
                badge_confs = [
                    float(b.confidence)
                    for b in target_flag.provenance
                    if b.confidence is not None
                ]
                flag_prior_prob = (
                    max(badge_confs)
                    if badge_confs
                    else (flywheel.posterior_before if flywheel is not None else 0.85)
                )
                self._log_human_feedback_outcome(
                    visit_id=state.visit_id,
                    question_id=f"flag:{rule_code}",
                    question_type="noul",
                    canonical_key=None,
                    prior_value="confirmed",
                    prior_prob=flag_prior_prob,
                    ground_truth_value=patch.status,
                    is_correct_override=(patch.status == "confirmed"),
                )
            if patch.override_item_id and patch.override_value is not None:
                self._log_human_feedback_outcome(
                    visit_id=state.visit_id,
                    question_id=ov_prior_key or patch.override_item_id,
                    question_type="choice",
                    canonical_key=ov_prior_key,
                    prior_value=ov_prior_val,
                    prior_prob=ov_prior_prob,
                    ground_truth_value=patch.override_value,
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
