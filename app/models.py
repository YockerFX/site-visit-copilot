"""Single source of truth for API shapes (docs/API.md mirrors this file)."""

from typing import Literal

from pydantic import BaseModel, Field

Scalar = str | int | float | bool | list[str] | None

# ---- Evidence and facts ----


class Evidence(BaseModel):
    type: Literal["photo", "transcript", "prior", "user"]
    file: str | None = None
    segment: int | None = None
    bbox: list[int] | None = None  # [ymin, xmin, ymax, xmax], 0-1000
    text: str | None = None
    quote: str | None = None
    # Set on item evidence: points at the Fact that grounds the answer.
    fact_id: str | None = None


class Fact(BaseModel):
    id: str
    key: str
    value: Scalar = None
    unit: str | None = None
    item_ids: list[str] = Field(default_factory=list)
    source: Literal["on_device", "cloud", "transcript", "prior", "user"]
    model: str | None = None
    validated: bool = False
    confidence: float = Field(ge=0, le=1)
    evidence: list[Evidence] = Field(default_factory=list)


# ---- Follow-ups and trigger rules ----

FollowUpKind = Literal["retake", "photo", "question", "confirm"]
AnswerType = Literal["photo", "voice", "choice", "number"]


class FollowUp(BaseModel):
    id: str
    item_id: str | None = None
    slot_id: str | None = None
    zone_id: str | None = None
    kind: FollowUpKind
    prompt_de: str
    reason: str
    why_de: str
    impact: str | None = None
    priority: int  # 1 = most important
    answer_type: AnswerType
    choices: list[str] = Field(default_factory=list)
    fact_ids: list[str] = Field(default_factory=list)
    origin: Literal["zone_check", "gap_engine"]


class Condition(BaseModel):
    fact_key: str
    op: Literal["lt", "lte", "gt", "gte", "eq", "neq", "in", "missing", "present"]
    value: Scalar = None


class FollowUpTemplate(BaseModel):
    kind: FollowUpKind
    prompt_de: str
    why_de: str
    impact: str | None = None
    answer_type: AnswerType
    slot_id: str | None = None
    item_id: str | None = None
    priority: int = 2


class RuleFlag(BaseModel):
    level: Literal["high", "medium", "info"]
    kind: Literal["overlooked"] = "overlooked"
    text: str


class TriggerRule(BaseModel):
    id: str
    description: str
    when: list[Condition]  # all must hold
    then: FollowUpTemplate
    flag: RuleFlag | None = None


# ---- Form v1 and visit packet ----


class Slot(BaseModel):
    id: str
    kind: Literal["photo", "choice", "number", "voice", "text"]
    required: bool = False
    prompt_de: str
    hint_de: str = ""
    fact_keys: list[str] = Field(min_length=1)
    expects_number: bool = False
    choices: list[str] = Field(default_factory=list)
    unit: str | None = None


class Zone(BaseModel):
    id: str
    title_de: str
    order: int
    slots: list[Slot]


class Form(BaseModel):
    version: str
    zones: list[Zone]


class VisitPacket(BaseModel):
    visit_id: str
    form: Form
    priors: list[Fact] = Field(default_factory=list)
    rules: list[TriggerRule] = Field(default_factory=list)


# ---- Sync ----


class SyncAnswer(BaseModel):
    client_id: str
    slot_id: str
    value: Scalar = None
    captured_at: str


class SyncPhoto(BaseModel):
    client_id: str
    slot_id: str | None = None
    filename: str
    captured_at: str
    sharpness: float | None = None
    quality_issues: list[str] = Field(default_factory=list)


class SyncAudio(BaseModel):
    client_id: str
    zone_id: str | None = None
    filename: str
    duration_s: float
    captured_at: str


class SyncBatch(BaseModel):
    client_batch_id: str
    answers: list[SyncAnswer] = Field(default_factory=list)
    photos: list[SyncPhoto] = Field(default_factory=list)
    audio: list[SyncAudio] = Field(default_factory=list)
    draft_facts: list[Fact] = Field(default_factory=list)


class SyncResponse(BaseModel):
    accepted: list[str]  # client ids of answers, photos and audio
    followups: list[FollowUp] = Field(default_factory=list)


# ---- Result (GET /api/visits/{id}) ----

Status = Literal["filled", "missing", "conflict", "needs_human"]
StepState = Literal["pending", "running", "done", "error"]


class Item(BaseModel):
    value: Scalar = None
    status: Status
    confidence: float = Field(default=0.0, ge=0, le=1)
    evidence: list[Evidence] = Field(default_factory=list)
    note: str | None = None
    source: Literal["pipeline", "user"] = "pipeline"


class PhotoQuality(BaseModel):
    ok: bool
    issues: list[str] = Field(default_factory=list)


class PhotoInfo(BaseModel):
    category: str
    quality: PhotoQuality
    slots: list[str] = Field(default_factory=list)


class Flag(BaseModel):
    level: Literal["high", "medium", "info"]
    kind: Literal["overlooked", "missing", "conflict", "quality"]
    text: str
    item_id: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class Progress(BaseModel):
    triage: StepState = "pending"
    facts: StepState = "pending"
    fill: StepState = "pending"
    crosscheck: StepState = "pending"


class Result(BaseModel):
    items: dict[str, Item] = Field(default_factory=dict)
    photos: dict[str, PhotoInfo] = Field(default_factory=dict)
    flags: list[Flag] = Field(default_factory=list)
    progress: Progress = Field(default_factory=Progress)
    facts: list[Fact] = Field(default_factory=list)
