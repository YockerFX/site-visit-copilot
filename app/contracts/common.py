"""Frozen v1.0 common enums and helpers for Reonic Site Visit Copilot."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

CONTRACT_VERSION = "1.0.0"


class FieldStatus(StrEnum):
    """Status of a checklist item or part. D3 priors may never set FILLED."""

    FILLED = "filled"
    NEEDS_HUMAN = "needs_human"
    MISSING = "missing"
    NOT_APPLICABLE = "not_applicable"
    HIDDEN = "hidden"


class ReviewReason(StrEnum):
    """Structured reason why an item or flag requires human review."""

    CONFLICT = "conflict"
    POST_EDIT_EVIDENCE_CONFLICT = "post_edit_evidence_conflict"
    HAZARD = "hazard"
    LOW_CONFIDENCE = "low_confidence"
    SIGNATURE_REQUIRED = "signature_required"
    DOOR_CLOSED = "door_closed"
    D3_SUPPOSITION = "d3_supposition"
    RETAKE_RECOMMENDED = "retake_recommended"
    MISSING_PHOTO = "missing_photo"


class SyncState(StrEnum):
    """Offline-first synchronization lifecycle for field captures and items."""

    CAPTURED_OFFLINE = "captured_offline"
    SYNCING = "syncing"
    SYNCED = "synced"


class ItemOrigin(StrEnum):
    """Origin of a checklist item (strict Reonic template vs D3-injected)."""

    REONIC_TEMPLATE = "reonic_template"
    D3_INJECTED = "d3_injected"


class EraBucket(StrEnum):
    """Exact 10 canonical German building construction era buckets (Zensus 2022 / TABULA)."""

    PRE_1919 = "pre_1919"
    ERA_1919_1948 = "1919_1948"
    ERA_1949_1957 = "1949_1957"
    ERA_1958_1968 = "1958_1968"
    ERA_1969_1978 = "1969_1978"
    ERA_1979_1983 = "1979_1983"
    ERA_1984_1994 = "1984_1994"
    ERA_1995_2001 = "1995_2001"
    ERA_2002_2009 = "2002_2009"
    ERA_2010_PLUS = "2010_plus"


class ProjectScope(StrEnum):
    """Energy system technologies included in a site visit."""

    PV = "pv"
    HEAT_PUMP = "heat_pump"
    BATTERY = "battery"
    WALLBOX = "wallbox"


class BuildingType(StrEnum):
    """Normalized building archetype for D1 intake and D3 lookup."""

    SFH = "sfh"
    MFH = "mfh"
    SEMI_DETACHED = "semi_detached"
    TERRACED = "terraced"
    COMMERCIAL = "commercial"


class AudioOwner(StrEnum):
    """Active audio channel owner to prevent overlapping speech streams."""

    GEMINI_LIVE = "gemini_live"
    GRADIUM_PTT = "gradium_ptt"
    SILENT_CARDS = "silent_cards"
    OFFLINE_LOCAL_TTS = "offline_local_tts"


class D3InsightTier(StrEnum):
    """Category of a D3 regional/regulatory prior card."""

    RISK_PRIOR = "RISK_PRIOR"
    SUPPOSITION_CHECK = "SUPPOSITION_CHECK"
    VNB_TAB_PROFILE = "VNB_TAB_PROFILE"
    ACOUSTIC_CHECK = "ACOUSTIC_CHECK"


class PostVisitAction(StrEnum):
    """Recommended post-visit routing decision computed from checklist completeness & flags."""

    AUTO_APPROVE = "auto_approve"
    PLANNER_REVIEW = "planner_review"
    HOMEOWNER_MAGIC_LINK = "homeowner_magic_link"
    REVISIT = "revisit"


def year_to_era_bucket(year: int) -> EraBucket:
    """Map a construction year to one of the 10 canonical German era buckets."""
    if year < 1 or year > 2100:
        raise ValueError(f"construction year out of supported range: {year}")
    if year < 1919:
        return EraBucket.PRE_1919
    if year <= 1948:
        return EraBucket.ERA_1919_1948
    if year <= 1957:
        return EraBucket.ERA_1949_1957
    if year <= 1968:
        return EraBucket.ERA_1958_1968
    if year <= 1978:
        return EraBucket.ERA_1969_1978
    if year <= 1983:
        return EraBucket.ERA_1979_1983
    if year <= 1994:
        return EraBucket.ERA_1984_1994
    if year <= 2001:
        return EraBucket.ERA_1995_2001
    if year <= 2009:
        return EraBucket.ERA_2002_2009
    return EraBucket.ERA_2010_PLUS


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(UTC)
