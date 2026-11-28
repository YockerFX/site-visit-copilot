"""Wire contract of the native iOS capture app (ios/SiteVisit/Services/DTO/*.swift).

Field names match the Swift Codable structs exactly. Every string and list has a bound, because
the body is untrusted input from a phone.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StrictBool

from app.contracts.d2_ingest import SyncBatchResponse

SAFE_ID = r"^[A-Za-z0-9._:-]{1,100}$"

ClientId = Annotated[str, Field(pattern=SAFE_ID)]
SlotId = Annotated[str, Field(pattern=SAFE_ID)]


class SyncAnswerIn(BaseModel):
    client_id: ClientId
    slot_id: SlotId
    # StrictBool first: a JSON true must stay a bool, not become 1.0
    value: StrictBool | float | Annotated[str, Field(max_length=2000)]
    captured_at: datetime


class SyncPhotoIn(BaseModel):
    client_id: ClientId
    slot_id: SlotId | None = None
    filename: str = Field(max_length=256)
    captured_at: datetime
    sharpness: float | None = None
    quality_issues: list[Annotated[str, Field(max_length=64)]] = Field(default_factory=list, max_length=20)


class SyncAudioIn(BaseModel):
    client_id: ClientId
    zone_id: str | None = Field(default=None, max_length=100)
    filename: str = Field(max_length=256)
    duration_s: float = Field(ge=0.0, le=36000.0)
    captured_at: datetime
    transcript: str | None = Field(default=None, max_length=8000)


class SyncDraftFactIn(BaseModel):
    key: str = Field(max_length=128)
    value: str = Field(max_length=2000)
    confidence: float = Field(ge=0.0, le=1.0)
    source: str = Field(default="on_device", max_length=64)
    validated: bool = False
    source_photo_id: str | None = Field(default=None, max_length=128)


class AppSyncBatch(BaseModel):
    """SyncBatchDTO of the iOS app (SyncBatchEncoder.buildBatch)."""

    client_batch_id: ClientId
    answers: list[SyncAnswerIn] = Field(default_factory=list, max_length=300)
    photos: list[SyncPhotoIn] = Field(default_factory=list, max_length=300)
    audio: list[SyncAudioIn] = Field(default_factory=list, max_length=100)
    draft_facts: list[SyncDraftFactIn] = Field(default_factory=list, max_length=500)


class FollowUpOut(BaseModel):
    """FollowUpDTO of the iOS app. `prompt` is a short English sentence that can be spoken aloud."""

    id: str = Field(max_length=128)
    item_id: str | None = None
    slot_id: str | None = None
    zone_id: str | None = None
    kind: Literal["retake", "photo", "confirm", "question"]
    prompt_de: str | None = None
    prompt: str
    reason: str | None = None
    why_de: str | None = None
    priority: int = Field(ge=1, le=5)
    answer_type: Literal["photo", "voice", "choice", "number"] | None = None
    choices: list[str] = Field(default_factory=list)


class PhotoRequestIn(BaseModel):
    """Planner asks the consultant for a missing photo (POST /visits/{id}/requests)."""

    # a form slot id; a Reonic image part id is also accepted and resolved to its form slot
    slot_id: SlotId
    note: str = Field(default="", max_length=300)


class PhotoRequestOut(BaseModel):
    request_id: str
    slot_id: str
    # the Reonic image part the planner clicked on, when the request was made by part id
    part_id: str | None = None
    note: str
    status: Literal["requested", "received"]
    created_at: datetime
    received_at: datetime | None = None
    received_photo_id: str | None = None


class AppSyncResponse(SyncBatchResponse):
    """SyncResponseDTO of the app (`accepted`, `followups`) on top of the legacy event ack."""

    accepted: bool = True
    followups: list[FollowUpOut] = Field(default_factory=list)
    ingested_answers: int = 0
    ingested_draft_facts: int = 0
    ingested_transcripts: int = 0
    ignored_answer_client_ids: list[str] = Field(default_factory=list)
    dropped_draft_facts: int = 0
    duplicate_batch: bool = False


class PacketSlotOut(BaseModel):
    id: str
    title: str
    prompt: str | None = None
    hint: str | None = None
    kind: Literal["photo", "choice", "number"]
    required: bool = True
    target_category: str | None = None
    fact_keys: list[str] = Field(default_factory=list)
    choices: list[str] = Field(default_factory=list)
    unit: str | None = None


class PacketZoneOut(BaseModel):
    id: str
    title: str
    order: int
    slots: list[PacketSlotOut]


class PacketFormOut(BaseModel):
    zones: list[PacketZoneOut]


class VisitPacketOut(BaseModel):
    """VisitPacketDTO of the app."""

    visit_id: str
    checklist_id: str | None = None
    template_name: str | None = None
    job_types: list[str] = Field(default_factory=list)
    form: PacketFormOut


class SubmitVisitRequest(BaseModel):
    """SubmitVisitRequestDTO of the app."""

    submission_completeness: Literal["complete", "exception"]
    exception_reason: (
        Literal[
            "ai_false_positive",
            "area_inaccessible",
            "homeowner_followup",
            "consultant_verified",
            "other",
        ]
        | None
    ) = None
    exception_note: str | None = Field(default=None, max_length=2000)
    overridden_issue_ids: list[Annotated[str, Field(min_length=1, max_length=160)]] = Field(
        default_factory=list, max_length=100
    )


class SubmitVisitResponse(BaseModel):
    visit_id: str
    status: Literal["submitted"] = "submitted"
    submission_completeness: Literal["complete", "exception"]
    overridden_flag_ids: list[str] = Field(default_factory=list)
    overridden_other_ids: list[str] = Field(default_factory=list)
    visit_revision: int = Field(default=1, ge=1)
