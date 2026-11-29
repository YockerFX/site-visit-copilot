"""Frozen v1.0 D2 multimodal ingest, offline sync, and CopilotFeedView contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator

from app.contracts.common import (
    CONTRACT_VERSION,
    AudioOwner,
    EraBucket,
    FieldStatus,
    ReviewReason,
    SyncState,
    utc_now,
)
from app.contracts.ui_views import (
    CompiledDecisionBatch,
    D3InsightCard,
    ProvenanceBadge,
)


class PhotoCapturePayload(BaseModel):
    """Metadata payload for a captured site photo or PDF document."""

    photo_id: str = Field(max_length=128)
    filename: str = Field(max_length=256)
    mime_type: Literal[
        "image/jpeg", "image/png", "image/webp", "image/heic", "application/pdf"
    ] = "image/jpeg"
    sha256: str | None = Field(default=None, max_length=128)
    byte_size: int | None = Field(default=None, ge=0)
    hint_part_id: str | None = Field(default=None, max_length=128)
    captured_at: datetime = Field(default_factory=utc_now)
    storage_uri: str | None = None


class VisionObservationPayload(BaseModel):
    """Structured multimodal observation emitted by Pass A / Pass 1 vision extractors."""

    photo_id: str = Field(max_length=128)
    model_used: str = Field(max_length=128)
    detected_slot_part_ids: list[str] = Field(default_factory=list, max_length=50)
    extracted_facts: dict[str, Any] = Field(default_factory=dict, max_length=50)
    quality_scores: dict[str, float] = Field(default_factory=dict, max_length=50)
    hazards_detected: list[str] = Field(default_factory=list, max_length=50)
    door_closed_detected: bool = False
    retake_recommended: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class TranscriptSegmentIn(BaseModel):
    """Single diarized transcript segment accepting both timeSeconds and time_seconds."""

    model_config = ConfigDict(populate_by_name=True)

    segment_index: int | None = Field(default=None, ge=0)
    time_seconds: float = Field(
        ge=0.0,
        validation_alias=AliasChoices("time_seconds", "timeSeconds"),
    )
    speaker: str = Field(max_length=128)
    text: str = Field(max_length=2000)
    speaker_role: Literal["consultant", "homeowner", "other", "unknown"] = "unknown"


class TranscriptChunkPayload(BaseModel):
    """Batch of already-transcribed segments ingested from teammates or Reonic transcripts."""

    model_config = ConfigDict(populate_by_name=True)

    meeting_name: str | None = Field(
        default=None,
        max_length=256,
        validation_alias=AliasChoices("meeting_name", "meetingName"),
    )
    source: Literal[
        "external_stt", "gradium_stt", "reonic_transcript", "gemini_live", "manual"
    ] = "external_stt"
    segments: list[TranscriptSegmentIn] = Field(min_length=1, max_length=2000)
    is_final: bool = True


class VoiceNotePayload(BaseModel):
    """Pre-transcribed voice note text and optional segments ingested from teammates."""

    voice_note_id: str = Field(max_length=128)
    transcript_text: str = Field(min_length=1, max_length=8000)
    segments: list[TranscriptSegmentIn] = Field(default_factory=list, max_length=2000)
    speaker: str | None = Field(default=None, max_length=128)
    duration_seconds: float | None = Field(default=None, ge=0.0)
    captured_at: datetime = Field(default_factory=utc_now)


class ChatMessagePayload(BaseModel):
    """Field consultant or copilot text message."""

    message_id: str = Field(max_length=128)
    sender: Literal["consultant", "copilot", "homeowner", "planner"] = "consultant"
    text: str = Field(min_length=1, max_length=8000)
    linked_item_id: str | None = Field(default=None, max_length=128)
    sent_at: datetime = Field(default_factory=utc_now)


_EVENT_KIND_PAYLOAD_TYPES: dict[str, type[BaseModel]] = {
    "photo_capture": PhotoCapturePayload,
    "vision_observation": VisionObservationPayload,
    "transcript_chunk": TranscriptChunkPayload,
    "voice_note": VoiceNotePayload,
    "chat_message": ChatMessagePayload,
}


class D2EventEnvelope(BaseModel):
    """Idempotent offline-first D2 capture envelope ingested by POST /api/visits/{id}/sync."""

    event_id: str = Field(max_length=128)
    visit_id: str = Field(max_length=128)
    idempotency_key: str = Field(max_length=128)
    client_seq: int = Field(default=0, ge=0)
    sync_state: SyncState = SyncState.CAPTURED_OFFLINE
    captured_at: datetime = Field(default_factory=utc_now)
    event_kind: Literal[
        "photo_capture",
        "vision_observation",
        "transcript_chunk",
        "voice_note",
        "chat_message",
    ]
    payload: (
        PhotoCapturePayload
        | VisionObservationPayload
        | TranscriptChunkPayload
        | VoiceNotePayload
        | ChatMessagePayload
    )

    @model_validator(mode="after")
    def _validate_payload_matches_event_kind(self) -> D2EventEnvelope:
        expected_cls = _EVENT_KIND_PAYLOAD_TYPES.get(self.event_kind)
        if expected_cls is None or not isinstance(self.payload, expected_cls):
            expected_name = expected_cls.__name__ if expected_cls is not None else "unknown"
            raise ValueError(
                f"event_kind={self.event_kind!r} requires payload of type {expected_name}, "
                f"got {type(self.payload).__name__}"
            )
        return self


class CopilotNextAction(BaseModel):
    """Prioritized live field prompt surfaced in CopilotFeedView."""

    action_id: str
    priority: int = Field(ge=1, le=5)
    kind: Literal[
        "capture_photo",
        "ask_question",
        "inspect_hazard",
        "resolve_conflict",
        "collect_signature",
        "retake_photo",
    ]
    prompt: str
    target_item_id: str | None = None
    target_part_id: str | None = None
    rule_code: str | None = None
    speak_aloud: bool = False


class ConflictCard(BaseModel):
    """Live evidence contradiction card surfaced for immediate consultant resolution."""

    conflict_id: str
    canonical_key: str
    item_id: str
    title: str
    existing_value: Any
    incoming_value: Any
    reason: ReviewReason
    provenance: list[ProvenanceBadge] = Field(default_factory=list)


class PhotoSlotCoverage(BaseModel):
    """Per-ImagePart capture coverage tracker (tracks all 18 Reonic ImagePart slots)."""

    item_id: str
    part_id: str
    slot_title: str
    required: bool
    captured_count: int = Field(default=0, ge=0)
    max_attachments: int = Field(default=10, ge=1, le=50)
    status: FieldStatus
    retake_recommended: bool = False


class CopilotFeedView(BaseModel):
    """Real-time co-pilot guidance view consumed by Sami's live co-pilot & Vlad's field HUD."""

    visit_id: str
    visit_revision: int = Field(default=1, ge=1)
    audio_owner: AudioOwner = AudioOwner.SILENT_CARDS
    next_actions: list[CopilotNextAction] = Field(default_factory=list)
    conflicts: list[ConflictCard] = Field(default_factory=list)
    photo_coverage: list[PhotoSlotCoverage] = Field(default_factory=list)
    active_d3_insights: list[D3InsightCard] = Field(default_factory=list)
    completion_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    generated_at: datetime = Field(default_factory=utc_now)


class SyncBatchRequest(BaseModel):
    """Batched offline flush payload sent to POST /api/visits/{id}/sync."""

    client_id: str = Field(default="field-pwa", max_length=128)
    events: list[D2EventEnvelope] = Field(default_factory=list, max_length=100)
    defer_recompute: bool = False


class SyncBatchResponse(BaseModel):
    """Acknowledgement returned by POST /api/visits/{id}/sync."""

    visit_id: str
    accepted_event_ids: list[str] = Field(default_factory=list)
    deduped_event_ids: list[str] = Field(default_factory=list)
    rejected_event_ids: list[str] = Field(default_factory=list)
    visit_revision: int = Field(default=1, ge=1)
    recomputed: bool = False
    copilot_feed: CopilotFeedView | None = None


class SyncPackResponse(BaseModel):
    """Compact (<150 KB) offline basement sync pack served by GET /api/visits/{id}/sync-pack."""

    visit_id: str
    plz: str = Field(pattern=r"^\d{5}$")
    era_bucket: EraBucket
    vnb_name: str | None = None
    compiled_batch: CompiledDecisionBatch
    photo_slots: list[PhotoSlotCoverage] = Field(default_factory=list)
    offline_checklist_version: str = CONTRACT_VERSION
    estimated_bytes: int = Field(default=0, ge=0)
    generated_at: datetime = Field(default_factory=utc_now)
