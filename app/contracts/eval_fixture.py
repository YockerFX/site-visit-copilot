"""Frozen v1.0 validators for the golden synthetic evaluation fixtures (`fixtures/visits/`)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.contracts.common import (
    D3InsightTier,
    FieldStatus,
    PostVisitAction,
    ReviewReason,
)
from app.contracts.d2_ingest import ChatMessagePayload
from app.contracts.ui_views import D1Intake


class EvalVisitManifest(BaseModel):
    """Validator for fixtures/visits/<case_id>/visit.json."""

    case_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,63}$")
    title: str = Field(min_length=1)
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    intake: D1Intake
    checklist_template_path: str | None = None
    transcript_files: list[str] = Field(default_factory=list)
    photo_files: list[str] = Field(default_factory=list)
    voice_note_files: list[str] = Field(default_factory=list)
    synthetic_chat_messages: list[ChatMessagePayload] = Field(default_factory=list)
    expected_silent_by_default: bool = False
    expected_vnb_name: str | None = None


class ExpectedItemAssertion(BaseModel):
    """Expected checklist item assertion inside expected_checklist.json."""

    item_id: str
    expected_status: FieldStatus
    expected_part_id: str | None = None
    expected_checked_part_ids: list[str] | None = None
    expected_text_contains: str | None = None
    expected_min_attachments: int | None = Field(default=None, ge=0)
    must_not_prefill: bool = False


class ExpectedChecklistFixture(BaseModel):
    """Validator for fixtures/visits/<case_id>/expected_checklist.json."""

    case_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,63}$")
    checklist_id: str = "reonic_h360_offer_en"
    items: list[ExpectedItemAssertion] = Field(min_length=1)
    expected_post_visit_action: PostVisitAction | None = None
    forbidden_export_keys: list[str] = Field(default_factory=list)


class ExpectedFlagAssertion(BaseModel):
    """Expected flag assertion inside expected_flags.json."""

    reason: ReviewReason
    rule_code: str | None = None
    item_id: str | None = None
    min_severity: Literal["info", "warning", "critical"] = "info"
    must_be_present: bool = True


class ExpectedFlagsFixture(BaseModel):
    """Validator for fixtures/visits/<case_id>/expected_flags.json."""

    case_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,63}$")
    flags: list[ExpectedFlagAssertion] = Field(default_factory=list)
    expected_d3_tiers: list[D3InsightTier] = Field(default_factory=list)


class GoldCalibrationFact(BaseModel):
    """Single gold-labeled decision fact for 10-bin ECE calibration evaluation."""

    fact_key: str = Field(min_length=1)
    case_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,63}$")
    item_id: str
    ground_truth_label: str
    ground_truth_bool: bool | None = None
    rule_code: str | None = None
    is_safety_critical: bool = False


class GoldCalibrationFixture(BaseModel):
    """Validator for fixtures/gold_calibration.json (30-50 fact ECE benchmark slice)."""

    version: str = "1.0.0"
    ece_bins: int = Field(default=10, ge=2, le=20)
    target_max_ece: float = Field(default=0.08, ge=0.0, le=1.0)
    facts: list[GoldCalibrationFact] = Field(min_length=1)
