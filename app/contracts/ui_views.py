"""Frozen v1.0 UI view, D1 intake, D3 insight, PATCH, SSE, and strict Reonic export contracts."""

from __future__ import annotations

import unicodedata
from datetime import datetime
from typing import Any, Literal

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.contracts.common import (
    CONTRACT_VERSION,
    BuildingType,
    D3InsightTier,
    EraBucket,
    FieldStatus,
    ItemOrigin,
    PostVisitAction,
    ProjectScope,
    ReviewReason,
    SyncState,
    utc_now,
    year_to_era_bucket,
)
from app.contracts.reonic_schema import ChecklistItemType, ChecklistParentType


class D1Intake(BaseModel):
    """Strict D1 pre-visit intake validated on POST /api/visits and POST /api/d3/preview."""

    model_config = ConfigDict(populate_by_name=True)

    postal_code: str = Field(
        pattern=r"^\d{5}$",
        validation_alias=AliasChoices("postal_code", "plz"),
        description="Strict 5-digit German postal code (PLZ).",
    )
    construction_year: int | None = Field(default=None, ge=1850, le=2026)
    era_bucket: EraBucket | None = None
    project_scope: list[ProjectScope] = Field(min_length=1)
    building_type: BuildingType = BuildingType.SFH
    street_address: str | None = Field(default=None, max_length=256)
    city: str | None = Field(default=None, max_length=256)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    hp_neighbour_distance_m: float | None = Field(default=None, gt=0.0, le=500.0)
    hp_placement: Literal["free_field", "single_wall", "corner"] = "single_wall"
    hp_archetype_id: str | None = Field(default=None, max_length=128)
    checklist_id: str = Field(default="reonic_h360_offer_en", max_length=128)
    visit_label: str | None = Field(default=None, max_length=256)
    homeowner_name: str | None = Field(default=None, max_length=256)
    scheduled_date: str | None = Field(default=None, max_length=32)
    scheduled_window: str | None = Field(default=None, max_length=64)
    job_description: str | None = Field(default=None, max_length=512)
    is_current_visit: bool = False

    @field_validator("project_scope")
    @classmethod
    def _dedupe_scope(cls, value: list[ProjectScope]) -> list[ProjectScope]:
        seen: set[ProjectScope] = set()
        deduped: list[ProjectScope] = []
        for entry in value:
            if entry not in seen:
                seen.add(entry)
                deduped.append(entry)
        if not deduped:
            raise ValueError("project_scope must contain at least one technology")
        return deduped

    @model_validator(mode="after")
    def _resolve_era_bucket(self) -> D1Intake:
        if self.construction_year is None and self.era_bucket is None:
            raise ValueError("Either construction_year or era_bucket must be provided")
        if self.construction_year is not None:
            derived = year_to_era_bucket(self.construction_year)
            if self.era_bucket is None:
                self.era_bucket = derived
            elif self.era_bucket != derived:
                raise ValueError(
                    f"era_bucket={self.era_bucket.value!r} conflicts with "
                    f"construction_year={self.construction_year} (expected {derived.value!r})"
                )
        return self

    @property
    def resolved_era_bucket(self) -> EraBucket:
        """Return the guaranteed-resolved EraBucket."""
        if self.era_bucket is None:
            raise ValueError("era_bucket was not resolved")
        return self.era_bucket


class ProvenanceBadge(BaseModel):
    """Evidence attribution badge rendered in UI drawers and conflict cards."""

    source_type: Literal[
        "photo",
        "transcript",
        "voice_note",
        "chat",
        "d1_intake",
        "d3_prior",
        "human_edit",
        "rule_engine",
    ]
    source_id: str
    label: str
    quote: str | None = None
    time_seconds: float | None = Field(default=None, ge=0.0)
    speaker: str | None = None
    photo_id: str | None = None
    bbox: list[int] | None = Field(default=None, min_length=4, max_length=4)  # [ymin, xmin, ymax, xmax], 0-1000
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    captured_at: datetime | None = None
    # Candidate value this source asserted; lets the planner pick a side in a conflict.
    candidate_value: str | None = Field(default=None, max_length=2000)


class FlywheelProvenance(BaseModel):
    """Empirical-Bayes posterior update record for live ClickHouse flywheel visibility."""

    alpha_prior: float = Field(ge=0.0)
    live_verified_count: int = Field(ge=0)
    posterior_before: float = Field(ge=0.0, le=1.0)
    posterior_after: float = Field(ge=0.0, le=1.0)


class D3InsightCard(BaseModel):
    """Regional, statutory, VNB TAB, or TA Laerm insight card compiled from ClickHouse D3."""

    d3_fact_id: str
    tier: D3InsightTier
    title: str
    gitter_id_1km: str | None = None
    vnb_mastr_id: str | None = None
    vnb_name: str | None = None
    posterior: float = Field(ge=0.0, le=1.0)
    ci_lower_95: float = Field(ge=0.0, le=1.0)
    sample_n: int = Field(ge=0)
    prior_source: str
    compiled_decision_q_ids: list[str] = Field(default_factory=list)
    cost_delta_eur_min: int = Field(default=0, ge=0)
    cost_delta_eur_max: int = Field(default=0, ge=0)
    delay_weeks_max: int = Field(default=0, ge=0)
    norm_ref: str | None = None
    action_prompt: str
    linked_item_ids: list[str] = Field(default_factory=list)
    flywheel_provenance: FlywheelProvenance | None = None
    status: Literal["active", "confirmed", "dismissed", "suppressed_silent_default"] = (
        "active"
    )
    acoustic_db_a_margin: float | None = None
    wa_margin_db: float | None = None
    wr_margin_db: float | None = None

    @model_validator(mode="after")
    def _validate_bounds(self) -> D3InsightCard:
        if self.cost_delta_eur_max < self.cost_delta_eur_min:
            raise ValueError("cost_delta_eur_max must be >= cost_delta_eur_min")
        return self


def _sanitize_choice_option_id(raw: str) -> str:
    """Sanitize a choice option ID for v1beta decisions.create (1..128 chars, <=512 UTF-8 bytes)."""
    chars: list[str] = []
    for ch in raw:
        cat = unicodedata.category(ch)
        if cat in ("Cc", "Cf"):
            continue
        if ch.isspace():
            chars.append(" ")
        else:
            chars.append(ch)
    cleaned = " ".join("".join(chars).split()).strip()
    if len(cleaned) > 128:
        cleaned = cleaned[:128].strip()
    while len(cleaned.encode("utf-8")) > 512:
        cleaned = cleaned[:-1].strip()
    return cleaned


class CompiledDecisionQuestion(BaseModel):
    """Single compiled gemini-decision-1 question (q_id <= 64 chars, zero output tokens)."""

    q_id: str = Field(min_length=1, max_length=64)
    q_type: Literal["noul", "choice", "score"]
    instructions: str = Field(min_length=1)
    criteria: str | list[str] | dict[str, str]
    rule_code: str = Field(min_length=1)
    always_on_safety: bool = False
    target_item_ids: list[str] = Field(default_factory=list)
    target_part_ids: list[str] = Field(default_factory=list)
    canonical_key: str | None = None

    def to_gemini_question_dict(self) -> dict[str, Any]:
        """Serialize into an exact v1beta `decisions.create` QuestionParam dict."""
        instructions = self.instructions.strip()

        if self.q_type == "choice":
            raw_map: dict[str, str] = {}
            if isinstance(self.criteria, dict):
                for raw_key, raw_desc in self.criteria.items():
                    opt_id = _sanitize_choice_option_id(str(raw_key))
                    if opt_id:
                        raw_map[opt_id] = str(raw_desc).strip()
            elif isinstance(self.criteria, list):
                for entry in self.criteria:
                    text = str(entry).strip()
                    if not text:
                        continue
                    if ":" in text:
                        key_part, desc_part = text.split(":", 1)
                        opt_id = _sanitize_choice_option_id(key_part)
                        desc = desc_part.strip()
                    else:
                        opt_id = _sanitize_choice_option_id(text)
                        desc = text
                    if opt_id:
                        raw_map[opt_id] = desc
            elif isinstance(self.criteria, str):
                opt_id = _sanitize_choice_option_id(self.criteria)
                if opt_id:
                    raw_map[opt_id] = self.criteria.strip()

            if len(raw_map) < 2:
                if not raw_map:
                    raw_map["confirmed"] = "Positive evidence observed."
                if "other" not in raw_map:
                    raw_map["other"] = "None of the above or cannot be determined."
                elif len(raw_map) < 2:
                    raw_map["confirmed"] = "Positive evidence observed."

            sorted_keys = sorted(raw_map.keys(), key=lambda k: k.encode("utf-8"))
            if len(sorted_keys) > 255:
                if "other" in raw_map:
                    others = [k for k in sorted_keys if k != "other"][:254]
                    sorted_keys = sorted([*others, "other"], key=lambda k: k.encode("utf-8"))
                else:
                    sorted_keys = sorted_keys[:255]

            return {
                "type": "choice",
                "instructions": instructions,
                "criteria": {k: raw_map[k] for k in sorted_keys},
            }

        if self.q_type == "score":
            levels: list[str] = []
            if isinstance(self.criteria, list):
                levels = [str(item).strip() for item in self.criteria if str(item).strip()]
            elif isinstance(self.criteria, dict):
                levels = [
                    str(val).strip()
                    for _, val in sorted(self.criteria.items(), key=lambda kv: str(kv[0]))
                    if str(val).strip()
                ]
            elif isinstance(self.criteria, str) and self.criteria.strip():
                levels = ["Not observed / does not meet criterion", self.criteria.strip()]

            if len(levels) == 1:
                levels = ["Not observed / does not meet criterion", levels[0]]
            elif not levels:
                levels = ["Not observed", "Observed"]

            return {
                "type": "score",
                "instructions": instructions,
                "criteria": levels[:255],
            }

        # Default: binary calibrated `noul` question with optional NoulCriteria.
        noul_criteria: dict[str, str] = {}
        if isinstance(self.criteria, dict):
            true_desc = str(
                self.criteria.get("true_description") or self.criteria.get("criterion") or ""
            ).strip()
            false_desc = str(self.criteria.get("false_description") or "").strip()
            if true_desc:
                noul_criteria["true_description"] = true_desc
            if false_desc:
                noul_criteria["false_description"] = false_desc
        elif isinstance(self.criteria, list):
            joined = "; ".join(str(item).strip() for item in self.criteria if str(item).strip())
            if joined:
                noul_criteria["true_description"] = joined
        elif isinstance(self.criteria, str) and self.criteria.strip():
            noul_criteria["true_description"] = self.criteria.strip()

        payload: dict[str, Any] = {
            "type": "noul",
            "instructions": instructions,
        }
        if noul_criteria:
            payload["criteria"] = noul_criteria
        return payload


class CompiledDecisionBatch(BaseModel):
    """Complete <5 ms ClickHouse D3 output compiling photo checks and UI insight cards."""

    visit_id: str
    plz: str = Field(pattern=r"^\d{5}$")
    gitter_id_1km: str | None = None
    era_bucket: EraBucket
    vnb_mastr_id: str | None = None
    vnb_name: str | None = None
    silent_by_default: bool = False
    questions: list[CompiledDecisionQuestion] = Field(default_factory=list)
    insights: list[D3InsightCard] = Field(default_factory=list)
    street_twin: dict[str, Any] | None = None
    server_elapsed_ms: float = Field(ge=0.0)
    engine_mode: Literal["cloud", "local", "fallback_json"] | str = "fallback_json"


class PipelineStageTrace(BaseModel):
    """Latency and execution trace for one pipeline stage."""

    stage: str
    status: Literal["ok", "skipped", "fallback", "error"] = "ok"
    elapsed_ms: float = Field(ge=0.0)
    model_used: str | None = None
    detail: str | None = None
    timestamp: datetime = Field(default_factory=utc_now)


class CanonicalFactView(BaseModel):
    """Deduplicated canonical fact projected across one or more Reonic item UUIDs."""

    fact_id: str
    canonical_key: str
    value: Any
    normalized_value: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    source_priority: int = Field(default=3, ge=1, le=5)
    locked_by_user: bool = False
    provenance: list[ProvenanceBadge] = Field(default_factory=list)
    linked_item_ids: list[str] = Field(default_factory=list)
    conflict_fact_ids: list[str] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=utc_now)


class PartStateView(BaseModel):
    """Resolved state for an individual CheckboxPart, RadioPart, or ImagePart."""

    part_id: str
    label: str
    required: bool = False
    status: FieldStatus = FieldStatus.MISSING
    checked: bool | None = None
    attachment_ids: list[str] = Field(default_factory=list)
    max_attachments: int | None = Field(default=None, ge=1, le=50)
    allowed_attachment_type: str | None = None
    fact_id: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    provenance: list[ProvenanceBadge] = Field(default_factory=list)
    review_reasons: list[ReviewReason] = Field(default_factory=list)


class ItemView(BaseModel):
    """Resolved UI projection of a single ChecklistItem in Checklist Y."""

    item_id: str
    item_type: ChecklistItemType
    title: str
    description: str = ""
    origin: ItemOrigin = ItemOrigin.REONIC_TEMPLATE
    canonical_key: str | None = None
    required: bool = False
    visible: bool = True
    status: FieldStatus = FieldStatus.MISSING
    item_revision: int = Field(default=1, ge=1)
    locked_by_user: bool = False
    selected_part_id: str | None = None
    text_value: str | None = None
    parts: list[PartStateView] = Field(default_factory=list)
    fact_id: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    review_reasons: list[ReviewReason] = Field(default_factory=list)
    provenance: list[ProvenanceBadge] = Field(default_factory=list)
    d3_insight_ids: list[str] = Field(default_factory=list)
    locks_segment: bool = False
    signing_person_type: Literal["User", "Customer", "Other"] | None = None
    sync_state: SyncState = SyncState.SYNCED


class SegmentView(BaseModel):
    """Resolved UI projection of a ChecklistSegment with completion counters."""

    segment_index: int = Field(ge=0)
    name: str
    text_color: str = "#000000"
    background_color: str = "#FFFFFF"
    visible: bool = True
    completed: bool = False
    locked: bool = False
    filled_count: int = Field(default=0, ge=0)
    required_count: int = Field(default=0, ge=0)
    needs_human_count: int = Field(default=0, ge=0)
    missing_required_count: int = Field(default=0, ge=0)
    items: list[ItemView] = Field(default_factory=list)


class BlockView(BaseModel):
    """Resolved UI projection of a ChecklistBlock with rolled-up counters."""

    block_index: int = Field(ge=0)
    name: str
    text_color: str = "#000000"
    background_color: str = "#FFFFFF"
    visible: bool = True
    filled_count: int = Field(default=0, ge=0)
    required_count: int = Field(default=0, ge=0)
    needs_human_count: int = Field(default=0, ge=0)
    missing_required_count: int = Field(default=0, ge=0)
    segments: list[SegmentView] = Field(default_factory=list)


class FlagView(BaseModel):
    """Actionable review flag surfaced in UI inbox and resolved via PATCH /flags/{id}."""

    flag_id: str
    visit_id: str
    reason: ReviewReason
    severity: Literal["info", "warning", "critical"] = "warning"
    title: str
    detail: str
    item_id: str | None = None
    part_id: str | None = None
    d3_fact_id: str | None = None
    rule_code: str | None = None
    status: Literal["open", "confirmed", "dismissed", "resolved"] = "open"
    resolved_by: str | None = None
    resolved_at: datetime | None = None
    resolution_note: str | None = None
    provenance: list[ProvenanceBadge] = Field(default_factory=list)
    flywheel_provenance: FlywheelProvenance | None = None


class AudioAssetRecord(BaseModel):
    """Persisted audio recording attached to a visit (raw bytes stored under media/)."""

    audio_id: str
    filename: str
    mime_type: str = "audio/wav"
    byte_size: int = Field(default=0, ge=0)
    duration_seconds: float | None = Field(default=None, ge=0.0)
    transcript_text: str | None = None
    speaker: str = "consultant"
    captured_at: datetime = Field(default_factory=utc_now)
    storage_uri: str | None = None


class ReadinessIssue(BaseModel):
    """Single actionable blocker or warning on a pre-departure visit readiness check."""

    issue_id: str
    severity: Literal["critical", "warning", "info"] = "warning"
    category: Literal[
        "hazard",
        "conflict",
        "missing_photo",
        "photo_quality",
        "missing_field",
        "needs_review",
    ]
    title: str
    detail: str
    item_id: str | None = None
    part_id: str | None = None
    flag_id: str | None = None
    blocking: bool = True


class VisitReadinessReport(BaseModel):
    """Authoritative pre-departure readiness summary before the consultant leaves the site."""

    visit_id: str
    visit_revision: int = Field(default=1, ge=1)
    is_ready_to_leave: bool
    recommended_action: Literal[
        "ready_to_submit",
        "capture_missing_photos",
        "resolve_conflicts",
        "review_hazards",
        "complete_required_fields",
    ]
    summary_message: str
    completion_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    total_items: int = Field(default=0, ge=0)
    filled_items: int = Field(default=0, ge=0)
    missing_required_items: int = Field(default=0, ge=0)
    missing_required_photos: int = Field(default=0, ge=0)
    open_conflicts: int = Field(default=0, ge=0)
    open_critical_flags: int = Field(default=0, ge=0)
    pending_photo_analysis: int = Field(default=0, ge=0)
    blocking_issues: list[ReadinessIssue] = Field(default_factory=list)
    warnings: list[ReadinessIssue] = Field(default_factory=list)
    submission_status: Literal["not_started", "in_progress", "submitted", "exception"] = (
        "not_started"
    )


class VisitSummaryView(BaseModel):
    """Compact visit summary returned by GET /api/visits and embedded in ChecklistYView."""

    visit_id: str
    checklist_id: str
    postal_code: str = Field(pattern=r"^\d{5}$")
    city: str | None = None
    title: str | None = None
    street_address: str | None = None
    homeowner_name: str | None = None
    scheduled_date: str | None = None
    scheduled_window: str | None = None
    job_description: str | None = None
    is_current_visit: bool = False
    era_bucket: EraBucket
    project_scope: list[ProjectScope]
    building_type: BuildingType
    vnb_name: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    total_items: int = Field(default=0, ge=0)
    filled_items: int = Field(default=0, ge=0)
    needs_human_items: int = Field(default=0, ge=0)
    missing_required_items: int = Field(default=0, ge=0)
    open_flags_count: int = Field(default=0, ge=0)
    photo_count: int = Field(default=0, ge=0)
    audio_count: int = Field(default=0, ge=0)
    submission_status: Literal["not_started", "in_progress", "submitted", "exception"] = (
        "not_started"
    )
    submitted_at: datetime | None = None
    post_visit_action: PostVisitAction = PostVisitAction.PLANNER_REVIEW
    sync_state: SyncState = SyncState.SYNCED


class ChecklistYView(BaseModel):
    """Primary read model returned by GET /api/visits/{id}/checklist-y."""

    contract_version: str = CONTRACT_VERSION
    visit_id: str
    checklist_id: str
    checklist_type: ChecklistParentType = "h360Offer"
    visit_revision: int = Field(default=1, ge=1)
    intake: D1Intake
    blocks: list[BlockView] = Field(default_factory=list)
    canonical_facts: list[CanonicalFactView] = Field(default_factory=list)
    flags: list[FlagView] = Field(default_factory=list)
    d3_insights: list[D3InsightCard] = Field(default_factory=list)
    compiled_batch: CompiledDecisionBatch | None = None
    pipeline_traces: list[PipelineStageTrace] = Field(default_factory=list)
    post_visit_action: PostVisitAction = PostVisitAction.PLANNER_REVIEW
    homeowner_followup_draft: str | None = None
    summary: VisitSummaryView
    generated_at: datetime = Field(default_factory=utc_now)


class ProcessVisitResponse(BaseModel):
    """Response from POST /api/visits/{id}/process after batch vision + recompute."""

    visit_id: str
    visit_revision: int = Field(ge=1)
    processed_photo_ids: list[str] = Field(default_factory=list)
    failed_photo_ids: list[str] = Field(default_factory=list)
    checklist_y: ChecklistYView
    readiness: VisitReadinessReport


class ItemPatchRequest(BaseModel):
    """Optimistic-concurrency human edit on PATCH /api/visits/{id}/items/{item_id}."""

    expected_item_revision: int = Field(ge=1)
    actor: Literal["consultant", "planner", "homeowner"] = "consultant"
    actor_user: str | None = Field(default=None, max_length=64)  # set by the server from the session, never trusted from clients
    action: Literal["set_value", "mark_not_applicable", "clear", "unlock", "sign"]
    part_id: str | None = Field(default=None, max_length=128)
    text_value: str | None = Field(default=None, max_length=8000)
    selected_part_id: str | None = Field(default=None, max_length=128)
    checked: bool | None = None
    attachment_ids: list[str] | None = Field(default=None, max_length=50)
    signer_name: str | None = Field(default=None, max_length=256)
    note: str | None = Field(default=None, max_length=2000)


class FlagPatchRequest(BaseModel):
    """Human disposition on PATCH /api/visits/{id}/flags/{flag_id}; drives ClickHouse flywheel."""

    status: Literal["confirmed", "dismissed", "resolved"]
    actor: Literal["consultant", "planner"] = "consultant"
    actor_user: str | None = Field(default=None, max_length=64)  # set by the server from the session, never trusted from clients
    resolution_note: str | None = Field(default=None, max_length=2000)
    override_item_id: str | None = Field(default=None, max_length=128)
    override_part_id: str | None = Field(default=None, max_length=128)
    override_value: str | None = Field(default=None, max_length=2000)


class PhotoRequestCreate(BaseModel):
    """Planner asks the consultant for a missing photo via POST /api/visits/{id}/photo-requests."""

    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9:_-]+$")
    actor: Literal["planner", "consultant"] = "planner"
    actor_user: str | None = Field(default=None, max_length=64)  # set by the server from the session, never trusted from clients


class PhotoRequestView(BaseModel):
    """Open (or fulfilled) request for a consultant to capture a missing checklist photo."""

    request_id: str
    visit_id: str
    item_id: str
    item_title: str
    status: Literal["open", "fulfilled"] = "open"
    requested_by: str = "planner"
    requested_at: datetime = Field(default_factory=utc_now)


class SSEEventPayload(BaseModel):
    """Envelope emitted on GET /api/visits/{id}/events SSE stream."""

    event_type: Literal[
        "y_delta",
        "d3_update",
        "flag_update",
        "photo_processed",
        "sync_ack",
        "heartbeat",
    ]
    visit_id: str
    visit_revision: int = Field(ge=0)
    changed_item_ids: list[str] = Field(default_factory=list)
    changed_flag_ids: list[str] = Field(default_factory=list)
    d3_insights: list[D3InsightCard] = Field(default_factory=list)
    flywheel_provenance: FlywheelProvenance | None = None
    message: str | None = None
    emitted_at: datetime = Field(default_factory=utc_now)


class ApiErrorResponse(BaseModel):
    """Uniform JSON error contract across all FastAPI endpoints."""

    error_code: str
    message: str
    detail: dict[str, Any] | None = None
    request_id: str | None = None


class ReonicRadioAnswer(BaseModel):
    """Strict export answer for a Reonic RadioItem."""

    type: Literal["Radio"] = "Radio"
    selectedPartId: str | None = None
    notApplicable: bool = False


class ReonicFreetextAnswer(BaseModel):
    """Strict export answer for a Reonic FreetextItem."""

    type: Literal["Freetext"] = "Freetext"
    text: str | None = None
    notApplicable: bool = False


class ReonicCheckboxPartAnswer(BaseModel):
    """Strict export state for one CheckboxPart UUID."""

    checked: bool = False
    notApplicable: bool = False


class ReonicCheckboxAnswer(BaseModel):
    """Strict export answer for a Reonic CheckboxItem keyed by part UUID."""

    type: Literal["Checkbox"] = "Checkbox"
    parts: dict[str, ReonicCheckboxPartAnswer] = Field(default_factory=dict)


class ReonicImagePartAnswer(BaseModel):
    """Strict export state for one ImagePart UUID."""

    attachmentIds: list[str] = Field(default_factory=list)
    notApplicable: bool = False


class ReonicImageAnswer(BaseModel):
    """Strict export answer for a Reonic ImageItem keyed by part UUID."""

    type: Literal["Image"] = "Image"
    parts: dict[str, ReonicImagePartAnswer] = Field(default_factory=dict)


class ReonicSignatureAnswer(BaseModel):
    """Strict export answer for a Reonic SignatureItem."""

    type: Literal["Signature"] = "Signature"
    signed: bool = False
    signerName: str | None = None


ReonicExportAnswer = (
    ReonicRadioAnswer
    | ReonicFreetextAnswer
    | ReonicCheckboxAnswer
    | ReonicImageAnswer
    | ReonicSignatureAnswer
)


class ReonicStrictExport(BaseModel):
    """Zero-leakage export containing verbatim Reonic Checklist X UUIDs only."""

    model_config = ConfigDict(extra="forbid")

    checklistType: ChecklistParentType = "h360Offer"
    templateName: str | None = None
    answers: dict[str, ReonicExportAnswer] = Field(default_factory=dict)
