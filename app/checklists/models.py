"""Modular Reonic checklist & auto-fill data models (Pydantic v2).

Preserves verbatim Reonic JSON fields (camelCase + UUIDs) while adding clean metadata
for frontend consumers (iOS / Backoffice) and transcript/photo auto-fill grounding.
"""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ChecklistItemType = Literal[
    "Title",
    "Description",
    "Radio",
    "Checkbox",
    "Freetext",
    "Image",
    "Signature",
]

SourceHint = Literal["transcript", "photo", "both", "human", "layout"]
ItemStatus = Literal["filled", "missing", "conflict", "needs_human", "not_applicable"]
EvidenceType = Literal["transcript", "photo", "user"]
FlagLevel = Literal["high", "medium", "info"]
FlagKind = Literal["conflict", "missing", "overlooked", "quality"]


def _new_uuid() -> str:
    return str(uuid.uuid4())


# ---- Modular Template Schema (verbatim Reonic-compatible) ----


class PartDef(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(default_factory=_new_uuid)
    text: str | None = None
    title: str | None = None
    description: str | None = None
    required: bool | None = None
    allowedAttachmentType: str | None = None
    maxAttachments: int | None = None

    @property
    def display_label(self) -> str:
        return (self.text or self.title or self.id).strip()


class ItemDef(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(default_factory=_new_uuid)
    type: ChecklistItemType
    title: str
    description: str = ""
    required: bool = False
    isDropdown: bool | None = None
    rows: int | None = None
    isSingleLine: bool | None = None
    locksSegment: bool | None = None
    signingPersonType: str | None = None
    parts: list[PartDef] = Field(default_factory=list)

    # Modular enrichment fields (computed automatically if omitted in raw Reonic JSON)
    source_hint: SourceHint | None = None
    fillable_by_ai: bool | None = None
    canonical_key: str | None = None
    tags: list[str] = Field(default_factory=list)


class SegmentDef(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    textColor: str = "#ffffff"
    backgroundColor: str = "#334155"
    items: list[ItemDef] = Field(default_factory=list)


class BlockDef(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    textColor: str = "#ffffff"
    backgroundColor: str = "#334155"
    segments: list[SegmentDef] = Field(default_factory=list)


class ChecklistTemplate(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    type: str = "h360Offer"
    version: str = "1.0"
    source: str = "custom"
    blocks: list[BlockDef] = Field(default_factory=list)


class TemplateSummary(BaseModel):
    id: str
    name: str
    type: str
    version: str
    source: str
    block_count: int
    segment_count: int
    item_count: int
    fillable_item_count: int
    photo_slot_count: int
    signature_count: int
    block_names: list[str]


# ---- Modular Extension Requests ----


class CreateTemplateRequest(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
    name: str = Field(min_length=1, max_length=120)
    type: str = Field(default="h360Offer", min_length=1, max_length=64)
    version: str = Field(default="1.0", max_length=32)
    blocks: list[BlockDef] = Field(default_factory=list)


class AddBlockRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    textColor: str = "#ffffff"
    backgroundColor: str = "#334155"
    segments: list[SegmentDef] = Field(default_factory=list)


class AddSegmentRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    textColor: str | None = None
    backgroundColor: str | None = None
    items: list[ItemDef] = Field(default_factory=list)


class AddItemRequest(BaseModel):
    id: str = Field(default_factory=_new_uuid)
    type: ChecklistItemType
    title: str = Field(min_length=1, max_length=300)
    description: str = ""
    required: bool = False
    isDropdown: bool | None = None
    rows: int | None = None
    isSingleLine: bool | None = None
    locksSegment: bool | None = None
    signingPersonType: str | None = None
    parts: list[PartDef] = Field(default_factory=list)
    source_hint: SourceHint | None = None
    canonical_key: str | None = None
    tags: list[str] = Field(default_factory=list)


# ---- Runtime Visit State & Grounded Auto-Fill ----


class EvidenceEntry(BaseModel):
    type: EvidenceType
    fact_id: str
    segment: int | None = None
    speaker: str | None = None
    start_s: float | None = None
    stop_s: float | None = None
    quote: str | None = None
    file: str | None = None
    text: str | None = None


class ItemState(BaseModel):
    item_id: str
    item_type: ChecklistItemType
    block_name: str
    segment_name: str
    title: str
    required: bool = False
    source_hint: SourceHint = "both"
    fillable_by_ai: bool = False
    status: ItemStatus = "missing"
    value: str | list[str] | None = None
    selected_part_id: str | None = None
    selected_part_ids: list[str] = Field(default_factory=list)
    text_value: str | None = None
    attachment_ids: list[str] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    evidence: list[EvidenceEntry] = Field(default_factory=list)
    note: str | None = None
    source: Literal["pipeline", "user"] = "pipeline"
    locked_by_user: bool = False
    updated_at: str


class ChecklistFlag(BaseModel):
    id: str
    level: FlagLevel
    kind: FlagKind
    item_id: str | None = None
    text: str
    evidence: list[EvidenceEntry] = Field(default_factory=list)


class TranscriptSegmentIn(BaseModel):
    segment: int = Field(ge=0)
    speaker: str = Field(default="consultant", max_length=40)
    start_s: float = Field(default=0.0, ge=0.0)
    stop_s: float | None = Field(default=None, ge=0.0)
    text: str = Field(min_length=1, max_length=4000)


class VisitChecklistSummary(BaseModel):
    total_active_items: int
    filled_items: int
    missing_items: int
    conflict_items: int
    needs_human_items: int
    required_missing_items: int
    completion_pct: float
    open_flags_count: int


class ChecklistVisit(BaseModel):
    visit_id: str
    template_id: str
    checklist_type: str
    revision: int = 1
    created_at: str
    updated_at: str
    template: ChecklistTemplate
    items: dict[str, ItemState]
    flags: list[ChecklistFlag] = Field(default_factory=list)
    transcript_segments: list[TranscriptSegmentIn] = Field(default_factory=list)
    summary: VisitChecklistSummary


class VisitListEntry(BaseModel):
    visit_id: str
    template_id: str
    checklist_type: str
    revision: int
    created_at: str
    updated_at: str
    summary: VisitChecklistSummary


class CreateVisitRequest(BaseModel):
    visit_id: str | None = Field(
        default=None, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"
    )
    template_id: str = Field(
        default="reonic_h360_offer_en",
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$",
    )
    blocks: list[str] | None = None


class AutofillTranscriptRequest(BaseModel):
    transcript_text: str | None = Field(default=None, max_length=50_000)
    segments: list[TranscriptSegmentIn] = Field(default_factory=list)
    speaker: str = Field(default="consultant", max_length=40)
    block_names: list[str] | None = None


class AutofillResponse(BaseModel):
    visit: ChecklistVisit
    updated_item_ids: list[str]
    conflict_item_ids: list[str]
    skipped_locked_item_ids: list[str]
    rejected_ungrounded_count: int
    engine: str
    missing_required_titles: list[str]


class VoiceNoteAutofillResponse(BaseModel):
    transcript_text: str
    segments: list[TranscriptSegmentIn]
    voice_engine: str
    residency: str
    autofill: AutofillResponse
    copilot_reply: str


class ItemUpdateRequest(BaseModel):
    selected_part_id: str | None = None
    selected_part_ids: list[str] | None = None
    text_value: str | None = None
    attachment_ids: list[str] | None = None
    status: ItemStatus | None = None
    note: str | None = None
    actor: Literal["consultant", "planner", "homeowner"] = "consultant"
    actor_user: str | None = Field(default=None, max_length=64)  # set by the server from the session, never trusted from clients
    unlock: bool = False


class ReonicStrictExport(BaseModel):
    checklistType: str
    templateName: str
    answers: dict[str, dict[str, Any]]
