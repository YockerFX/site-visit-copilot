"""Canonical Fact Layer with Source Priority Rules, conflict detection, and human-pin lock."""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.contracts.common import utc_now
from app.contracts.ui_views import CanonicalFactView, ProvenanceBadge

SourceType = Literal[
    "photo",
    "vision_observation",
    "transcript",
    "voice_note",
    "chat",
    "human_edit",
]
SpeakerRole = Literal["consultant", "homeowner", "other", "unknown"]
FactStatus = Literal["resolved", "conflict", "uncertain", "missing"]
FactCategory = Literal["physical_visible", "physical_hidden", "intent_context"]

NOT_APPLICABLE_SENTINEL = "__NOT_APPLICABLE__"

_UNCERTAIN_QUALITY_FLAGS = frozenset(
    {
        "door_closed",
        "blurry",
        "glare",
        "reflection",
        "low_brightness",
        "occluded",
        "retake_recommended",
        "unreadable",
        "asbestos_suspect",
    }
)

_PHYSICAL_VISIBLE_PREFIXES = (
    "pv.roof_",
    "pv.scaffolding_",
    "electrical.meter_cabinet_open",
    "electrical.meter_cabinet_replacement",
    "electrical.meter_cabinet_door_closed",
    "electrical.fuse_",
    "electrical.board_",
    "electrical.meter_type",
    "electrical.free_meter_places",
    "electrical.has_comm_space",
    "hp.hot_water_supply",
    "hp.has_solar_thermal",
    "hp.solar_thermal_photo",
    "hp.current_heating",
    "hp.indoor_unit_location",
    "hp.outdoor_unit_location",
    "hp.wall_penetration_",
    "hp.neighbour_distance",
    "heating.type",
    "hot_water.",
    "roof.",
    "meter_cabinet.",
    "photo_quality.",
    "photo_slot.",
    "slot.",
    "hazard.",
)

_PHYSICAL_HIDDEN_PREFIXES = (
    "grid.meter_number",
    "grid.meter_location",
    "grid.meter_180_photo",
    "grid.power_of_attorney_photo",
    "electrical.meter_cabinet_number",
    "electrical.main_fuse",
    "grid_connection.",
    "hp.narrowest_passage_dimensions",
    "heating.year",
    "heating.age",
    "building.construction_year",
    "building.year",
    "roof.year",
    "pv_grid.",
    "hp_grid.",
    "access.",
)

_INTENT_CONTEXT_PREFIXES = (
    "pv.desired_size_kwp",
    "pv.smart_energy_management",
    "pv.target_timeline",
    "pv.competing_offer_received",
    "pv.other_customer_wishes",
    "building.is_listed_heritage",
    "building.listed",
    "building.ownership_status",
    "building.property_type",
    "building.more_info",
    "grid.customer_dob",
    "grid.enwg_14a_module",
    "grid.control_box_connection",
    "hp.hot_water_more_info",
    "hp.boiler_room_notes",
    "hp.outdoor_area_notes",
    "customer.",
)

_WS_RE = re.compile(r"\s+")


def classify_fact_category(canonical_key: str) -> FactCategory:
    """Classify a canonical key into physical_visible, physical_hidden, or intent_context."""
    key = canonical_key.strip().lower()
    for prefix in _INTENT_CONTEXT_PREFIXES:
        if key == prefix or key.startswith(prefix):
            return "intent_context"
    for prefix in _PHYSICAL_HIDDEN_PREFIXES:
        if key == prefix or key.startswith(prefix):
            return "physical_hidden"
    for prefix in _PHYSICAL_VISIBLE_PREFIXES:
        if key == prefix or key.startswith(prefix):
            return "physical_visible"
    if key.endswith(("_year", ".year", "_age", ".age", "_amps", "_number", "_dimensions")):
        return "physical_hidden"
    if key.endswith(("_photo", "_photos", "_type", "_present")):
        return "physical_visible"
    return "intent_context"


def normalize_comparable_value(value: Any) -> str:
    """Normalize a fact value into a deterministic lowercase comparable string."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(round(value, 4) if isinstance(value, float) else value)
    if isinstance(value, (list, tuple, set)):
        parts = sorted({normalize_comparable_value(item) for item in value if item is not None})
        return "|".join(p for p in parts if p)
    text = _WS_RE.sub(" ", str(value).strip().lower())
    if text in {"true", "yes", "ja", "present"}:
        return "yes"
    if text in {"false", "no", "nein", "absent", "none"}:
        return "no"
    return text


def _values_conflict(val_a: Any, val_b: Any, canonical_key: str) -> bool:
    """Return True when two candidate values materially disagree for a canonical key."""
    if val_a is None or val_b is None:
        return False

    # Checkbox / multi-select facts (e.g. hp.hot_water_supply):
    # If one is a list containing the other (e.g. both tank & heater vs tank), no conflict.
    # If they are disjoint (e.g. tank vs instantaneous heater), that IS a material conflict.
    if canonical_key == "hp.hot_water_supply" or isinstance(val_a, list) or isinstance(val_b, list):
        set_a = (
            {normalize_comparable_value(x) for x in val_a if x is not None}
            if isinstance(val_a, (list, tuple, set))
            else {normalize_comparable_value(val_a)}
        )
        set_b = (
            {normalize_comparable_value(x) for x in val_b if x is not None}
            if isinstance(val_b, (list, tuple, set))
            else {normalize_comparable_value(val_b)}
        )
        set_a.discard("")
        set_b.discard("")
        if not set_a or not set_b:
            return False
        if set_a == set_b:
            return False
        # Subset when one side explicitly includes both options (e.g. main tank + guest attic heater)
        # is compatible if one is strictly a superset from multi-item observation, EXCEPT when
        # both are single distinct values (e.g. {"hot water storage tank"} vs {"instantaneous water heater"}).
        if len(set_a) == 1 and len(set_b) == 1:
            return set_a != set_b
        return not (set_a.issubset(set_b) or set_b.issubset(set_a))

    # Photo slots accumulate photo IDs rather than conflicting.
    if canonical_key.startswith(("photo_slot.", "slot.")) or canonical_key.endswith(
        ("_photo", "_photos")
    ):
        return False

    norm_a = normalize_comparable_value(val_a)
    norm_b = normalize_comparable_value(val_b)
    if not norm_a or not norm_b:
        return False
    return norm_a != norm_b


def source_priority_rank(category: FactCategory, candidate: FactCandidate) -> int:
    """Return 1..5 trust rank according to Source Priority Rules.md (5 = highest)."""
    if candidate.source_type == "human_edit":
        return 5

    if category in ("physical_visible", "physical_hidden"):
        if candidate.source_type in ("vision_observation", "photo"):
            flags = {f.lower() for f in candidate.quality_flags}
            if flags.intersection({"blurry", "door_closed"}):
                return 2
            return 4
        if candidate.speaker_role == "consultant":
            return 3
        if candidate.speaker_role == "homeowner":
            return 2
        return 1

    # intent_context: human_edit > homeowner > consultant > other/chat > vision_observation
    if candidate.speaker_role == "homeowner":
        return 4
    if candidate.speaker_role == "consultant":
        return 3
    if candidate.source_type in ("vision_observation", "photo"):
        return 1
    return 2


def compute_effective_confidence(candidate: FactCandidate) -> float:
    """Derive calibrated confidence incorporating hedging and image/audio quality flags."""
    conf = float(candidate.confidence)
    if candidate.source_type == "human_edit":
        return 1.0
    if candidate.hedged:
        conf = min(conf * 0.78, 0.65)
    flags = {f.lower() for f in candidate.quality_flags}
    if "door_closed" in flags or "unreadable" in flags:
        conf = min(conf, 0.35)
    elif flags.intersection({"blurry", "glare", "reflection", "occluded", "retake_recommended"}):
        conf = min(conf * 0.72, 0.58)
    elif "low_brightness" in flags:
        conf = min(conf * 0.85, 0.68)
    return round(max(0.0, min(1.0, conf)), 4)


def _candidate_value_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple, set)):
        text = ", ".join(str(v) for v in value)
    else:
        text = str(value)
    return text[:2000] or None


def _source_label(candidate: FactCandidate) -> str:
    if candidate.source_type == "human_edit":
        return "human_edit"
    if candidate.source_type in ("vision_observation", "photo"):
        return candidate.source_type
    if candidate.speaker_role != "unknown":
        return f"{candidate.source_type}:{candidate.speaker_role}"
    return candidate.source_type


def _provenance_source_type(
    source_type: SourceType,
) -> Literal[
    "photo",
    "transcript",
    "voice_note",
    "chat",
    "d1_intake",
    "d3_prior",
    "human_edit",
    "rule_engine",
]:
    if source_type == "vision_observation":
        return "photo"
    return source_type


class FactCandidate(BaseModel):
    """Single grounded piece of evidence for a canonical house/visit fact."""

    fact_id: str
    canonical_key: str
    value: Any
    normalized_value: str | None = None
    source_type: SourceType
    source_id: str
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    speaker: str | None = None
    speaker_role: SpeakerRole = "unknown"
    quote: str | None = None
    time_seconds: float | None = Field(default=None, ge=0.0)
    photo_id: str | None = None
    # where in the photo the evidence is: [ymin, xmin, ymax, xmax], 0-1000 (Gemini convention)
    bbox: list[int] | None = Field(default=None, min_length=4, max_length=4)
    hedged: bool = False
    supersedes_fact_id: str | None = None
    quality_flags: list[str] = Field(default_factory=list)
    segment_index: int | None = Field(default=None, ge=0)
    captured_at: datetime = Field(default_factory=utc_now)

    def model_post_init(self, context: Any, /) -> None:
        if self.normalized_value is None and self.value is not None:
            self.normalized_value = normalize_comparable_value(self.value)

    def to_provenance_badge(self) -> ProvenanceBadge:
        """Convert candidate into a frozen UI ProvenanceBadge."""
        if self.source_type in ("photo", "vision_observation"):
            label = f"Photo {self.photo_id or self.source_id}"
        elif self.source_type == "human_edit":
            label = f"Human edit ({self.speaker or self.source_id})"
        else:
            role_tag = self.speaker_role if self.speaker_role != "unknown" else (self.speaker or "")
            time_tag = f" @{int(self.time_seconds)}s" if self.time_seconds is not None else ""
            label = f"{self.source_type.replace('_', ' ').title()}"
            if role_tag:
                label = f"{label} ({role_tag}){time_tag}"
            elif time_tag:
                label = f"{label}{time_tag}"
        return ProvenanceBadge(
            source_type=_provenance_source_type(self.source_type),
            source_id=self.source_id,
            label=label,
            quote=self.quote,
            time_seconds=self.time_seconds,
            speaker=self.speaker,
            photo_id=self.photo_id,
            bbox=self.bbox,
            confidence=compute_effective_confidence(self),
            captured_at=self.captured_at,
            candidate_value=_candidate_value_text(self.value),
        )


class CanonicalFactRecord(BaseModel):
    """Aggregated canonical fact record holding all candidate evidences and resolution state."""

    canonical_key: str
    candidates: list[FactCandidate] = Field(default_factory=list)
    resolved_value: Any = None
    resolved_fact_id: str | None = None
    normalized_value: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    source_priority: int = Field(default=1, ge=1, le=5)
    status: FactStatus = "missing"
    winning_rule: str = ""
    locked_by_user: bool = False
    human_pinned_value: Any = None
    not_applicable: bool = False
    post_edit_conflict: bool = False
    linked_item_ids: list[str] = Field(default_factory=list)
    conflict_fact_ids: list[str] = Field(default_factory=list)
    unlocked_fact_ids: list[str] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=utc_now)

    @property
    def resolved_candidate(self) -> FactCandidate | None:
        """Return the winning FactCandidate if resolved_fact_id is set."""
        if self.resolved_fact_id is None:
            return None
        for cand in self.candidates:
            if cand.fact_id == self.resolved_fact_id:
                return cand
        return None

    @property
    def source_type(self) -> SourceType | None:
        """Convenience accessor for winning candidate source_type."""
        cand = self.resolved_candidate
        return cand.source_type if cand is not None else None

    @property
    def evidence_quality(self) -> list[str]:
        """Return deduplicated quality flags from active candidates."""
        flags: list[str] = []
        seen: set[str] = set()
        for cand in self.active_candidates():
            for flag in cand.quality_flags:
                if flag not in seen:
                    seen.add(flag)
                    flags.append(flag)
        return flags

    @property
    def provenance(self) -> list[ProvenanceBadge]:
        """Return provenance badges for active (and conflicting) candidates."""
        badges: list[ProvenanceBadge] = []
        seen_ids: set[str] = set()
        ordered: list[FactCandidate] = []
        winner = self.resolved_candidate
        if winner is not None:
            ordered.append(winner)
            seen_ids.add(winner.fact_id)
        for cand in self.active_candidates():
            if cand.fact_id not in seen_ids:
                ordered.append(cand)
                seen_ids.add(cand.fact_id)
        for cand in ordered:
            badges.append(cand.to_provenance_badge())
        return badges

    def active_candidates(self, excluded_ids: Iterable[str] = ()) -> list[FactCandidate]:
        """Return candidates not superseded by a later candidate or unlocked/cleared."""
        superseded = {c.supersedes_fact_id for c in self.candidates if c.supersedes_fact_id}
        superseded.update(self.unlocked_fact_ids)
        superseded.update(excluded_ids)
        return [c for c in self.candidates if c.fact_id not in superseded]

    def to_view(self) -> CanonicalFactView:
        """Project this record into a frozen CanonicalFactView contract."""
        fact_id = self.resolved_fact_id or (
            self.candidates[-1].fact_id if self.candidates else f"missing:{self.canonical_key}"
        )
        return CanonicalFactView(
            fact_id=fact_id,
            canonical_key=self.canonical_key,
            value=self.resolved_value,
            normalized_value=self.normalized_value,
            confidence=self.confidence,
            source_priority=self.source_priority,
            locked_by_user=self.locked_by_user,
            provenance=self.provenance,
            linked_item_ids=list(self.linked_item_ids),
            conflict_fact_ids=list(self.conflict_fact_ids),
            updated_at=self.updated_at,
        )


class CanonicalFactStore:
    """In-memory canonical fact store implementing Source Priority Rules & human pin protection."""

    def __init__(
        self,
        canonical_to_items: dict[str, list[str]] | None = None,
    ) -> None:
        self._records: dict[str, CanonicalFactRecord] = {}
        self._candidates_by_id: dict[str, FactCandidate] = {}
        self._canonical_to_items: dict[str, list[str]] = {
            k: list(v) for k, v in (canonical_to_items or {}).items()
        }
        self._unlocked_pin_ids: set[str] = set()

    @property
    def records(self) -> dict[str, CanonicalFactRecord]:
        """Direct read view of all canonical fact records keyed by canonical_key."""
        return self._records

    @property
    def facts_by_key(self) -> dict[str, CanonicalFactRecord]:
        """Alias for records keyed by canonical_key."""
        return self._records

    def bind_canonical_to_items(self, canonical_to_items: dict[str, list[str]]) -> None:
        """Bind compiled checklist canonical_key -> item_ids mapping onto all stored records."""
        self._canonical_to_items = {k: list(v) for k, v in canonical_to_items.items()}
        for key, record in self._records.items():
            if key in self._canonical_to_items:
                record.linked_item_ids = list(self._canonical_to_items[key])

    def _ensure_record(self, canonical_key: str) -> CanonicalFactRecord:
        record = self._records.get(canonical_key)
        if record is None:
            record = CanonicalFactRecord(
                canonical_key=canonical_key,
                linked_item_ids=list(self._canonical_to_items.get(canonical_key, [])),
            )
            self._records[canonical_key] = record
        return record

    def has_fact_id(self, fact_id: str) -> bool:
        """Hard grounding invariant: return True iff fact_id exists in this store."""
        return fact_id in self._candidates_by_id

    def get_candidate(self, fact_id: str) -> FactCandidate | None:
        """Lookup a FactCandidate by its exact fact_id."""
        return self._candidates_by_id.get(fact_id)

    def get_by_id(self, fact_id: str) -> FactCandidate | None:
        """Alias for get_candidate(fact_id)."""
        return self._candidates_by_id.get(fact_id)

    def get_record(self, canonical_key: str) -> CanonicalFactRecord | None:
        """Return the CanonicalFactRecord for canonical_key, or None if unseen."""
        return self._records.get(canonical_key)

    def get_active(self, canonical_key: str) -> CanonicalFactRecord | None:
        """Return the record if it has a non-missing status, else None."""
        record = self._records.get(canonical_key)
        if record is None or record.status == "missing":
            return None
        return record

    def get_value(self, canonical_key: str, default: Any = None) -> Any:
        """Return resolved_value for canonical_key when present, else default."""
        record = self._records.get(canonical_key)
        if record is None or record.status == "missing" or record.not_applicable:
            return default
        return record.resolved_value if record.resolved_value is not None else default

    def all_records(self) -> dict[str, CanonicalFactRecord]:
        """Return shallow copy of all CanonicalFactRecords."""
        return dict(self._records)

    def get_conflicts(self) -> list[CanonicalFactRecord]:
        """Return all records with active conflicts or post-edit evidence conflicts."""
        return [
            rec
            for rec in self._records.values()
            if rec.status == "conflict" or rec.post_edit_conflict
        ]

    def add_candidate(self, candidate: FactCandidate) -> CanonicalFactRecord:
        """Add a grounded FactCandidate while respecting human-pin lock protection."""
        record = self._ensure_record(candidate.canonical_key)

        # Idempotent re-ingestion of the exact same fact_id updates in place without duplicating.
        existing = self._candidates_by_id.get(candidate.fact_id)
        if existing is not None:
            for idx, item in enumerate(record.candidates):
                if item.fact_id == candidate.fact_id:
                    record.candidates[idx] = candidate
                    break
            self._candidates_by_id[candidate.fact_id] = candidate
            return self.reconcile_key(candidate.canonical_key)

        record.candidates.append(candidate)
        self._candidates_by_id[candidate.fact_id] = candidate
        record.updated_at = utc_now()

        # Hard pin protection: never overwrite locked_by_user value with automated evidence.
        if record.locked_by_user and candidate.source_type != "human_edit":
            if _values_conflict(record.human_pinned_value, candidate.value, record.canonical_key):
                record.post_edit_conflict = True
                if record.resolved_fact_id and record.resolved_fact_id not in record.conflict_fact_ids:
                    record.conflict_fact_ids.append(record.resolved_fact_id)
                if candidate.fact_id not in record.conflict_fact_ids:
                    record.conflict_fact_ids.append(candidate.fact_id)
            return record

        if candidate.source_type == "human_edit":
            record.locked_by_user = True
            record.human_pinned_value = candidate.value
            record.not_applicable = candidate.value == NOT_APPLICABLE_SENTINEL
            record.resolved_value = None if record.not_applicable else candidate.value
            record.resolved_fact_id = candidate.fact_id
            record.normalized_value = (
                None if record.not_applicable else normalize_comparable_value(candidate.value)
            )
            record.confidence = 1.0
            record.source_priority = 5
            record.status = "resolved"
            record.winning_rule = f"human_edit_pin:{candidate.speaker or candidate.source_id}"
            record.post_edit_conflict = False
            record.conflict_fact_ids = []
            return record

        return self.reconcile_key(candidate.canonical_key)

    def add_candidates(self, candidates: Iterable[FactCandidate]) -> list[str]:
        """Add multiple candidates and return deduplicated touched canonical keys."""
        touched: list[str] = []
        seen: set[str] = set()
        for cand in candidates:
            self.add_candidate(cand)
            if cand.canonical_key not in seen:
                seen.add(cand.canonical_key)
                touched.append(cand.canonical_key)
        return touched

    def pin_human_value(
        self,
        canonical_key: str,
        value: Any,
        actor: str,
        note: str | None = None,
        *,
        linked_item_ids: list[str] | None = None,
    ) -> CanonicalFactRecord:
        """Lock a canonical fact with a human-verified value, clearing post_edit_conflict."""
        record = self._ensure_record(canonical_key)
        if linked_item_ids is not None:
            record.linked_item_ids = list(linked_item_ids)

        pin_seq = sum(1 for c in record.candidates if c.source_type == "human_edit") + 1
        fact_id = f"human:{canonical_key}:{pin_seq}"
        speaker_role: SpeakerRole = (
            actor if actor in ("consultant", "homeowner") else "other"  # type: ignore[assignment]
        )
        candidate = FactCandidate(
            fact_id=fact_id,
            canonical_key=canonical_key,
            value=value,
            normalized_value=(
                None if value == NOT_APPLICABLE_SENTINEL else normalize_comparable_value(value)
            ),
            source_type="human_edit",
            source_id=f"human:{actor}",
            confidence=1.0,
            speaker=actor,
            speaker_role=speaker_role,
            quote=note,
            hedged=False,
        )
        return self.add_candidate(candidate)

    def mark_not_applicable(
        self,
        canonical_key: str,
        actor: str,
        note: str | None = None,
    ) -> CanonicalFactRecord:
        """Pin a canonical key as explicitly not applicable."""
        return self.pin_human_value(
            canonical_key=canonical_key,
            value=NOT_APPLICABLE_SENTINEL,
            actor=actor,
            note=note or "Marked not applicable",
        )

    def active_candidates(self, canonical_key: str) -> list[FactCandidate]:
        """Return active candidates for canonical_key excluding superseded and unlocked pins."""
        record = self._records.get(canonical_key)
        if record is None:
            return []
        return record.active_candidates(self._unlocked_pin_ids)

    def unlock_fact(self, canonical_key: str) -> CanonicalFactRecord | None:
        """Remove human pin lock and re-resolve canonical_key from underlying evidence."""
        record = self._records.get(canonical_key)
        if record is None:
            return None
        for cand in record.candidates:
            if cand.source_type == "human_edit":
                self._unlocked_pin_ids.add(cand.fact_id)
                if cand.fact_id not in record.unlocked_fact_ids:
                    record.unlocked_fact_ids.append(cand.fact_id)
        record.locked_by_user = False
        record.human_pinned_value = None
        record.not_applicable = False
        record.post_edit_conflict = False
        record.conflict_fact_ids = []
        return self.reconcile_key(canonical_key)

    def clear_fact(self, canonical_key: str) -> CanonicalFactRecord | None:
        """Clear resolved value and human lock, marking all existing candidates superseded."""
        record = self._records.get(canonical_key)
        if record is None:
            return None
        for cand in record.candidates:
            self._unlocked_pin_ids.add(cand.fact_id)
            if cand.fact_id not in record.unlocked_fact_ids:
                record.unlocked_fact_ids.append(cand.fact_id)
        record.locked_by_user = False
        record.human_pinned_value = None
        record.not_applicable = False
        record.post_edit_conflict = False
        record.resolved_value = None
        record.resolved_fact_id = None
        record.normalized_value = None
        record.confidence = 0.0
        record.source_priority = 1
        record.status = "missing"
        record.winning_rule = "cleared_by_user"
        record.conflict_fact_ids = []
        record.updated_at = utc_now()
        return record

    @staticmethod
    def _should_replace_same_source(
        prev_cand: FactCandidate,
        cand: FactCandidate,
        prev_idx: int,
        idx: int,
    ) -> bool:
        """Decide whether a later remark from the same speaker/source replaces an earlier one."""
        prev_t = prev_cand.time_seconds if prev_cand.time_seconds is not None else -1.0
        curr_t = cand.time_seconds if cand.time_seconds is not None else -1.0
        if not (curr_t >= prev_t and (curr_t > prev_t or idx > prev_idx)):
            return False
        if cand.supersedes_fact_id == prev_cand.fact_id:
            return True
        if not prev_cand.hedged and cand.hedged:
            return False
        prev_conf = compute_effective_confidence(prev_cand)
        curr_conf = compute_effective_confidence(cand)
        return (prev_conf - curr_conf) < 0.15

    def _collapse_same_source_updates(
        self,
        candidates: list[FactCandidate],
        category: FactCategory,
    ) -> list[FactCandidate]:
        """Keep the latest non-retracted statement per speaker/source where self-updates apply."""
        if len(candidates) <= 1:
            return candidates

        # Order chronologically by time_seconds (when available) while preserving insertion order.
        indexed = list(enumerate(candidates))
        if category == "intent_context":
            # Latest non-retracted statement per (source_type, speaker_role) wins cleanly,
            # unless a later hedged or significantly lower-confidence remark would erase a firm one.
            latest_by_bucket: dict[tuple[str, str], tuple[int, FactCandidate]] = {}
            for idx, cand in indexed:
                bucket = (cand.source_type, cand.speaker_role)
                prev = latest_by_bucket.get(bucket)
                if prev is None:
                    latest_by_bucket[bucket] = (idx, cand)
                else:
                    prev_idx, prev_cand = prev
                    if self._should_replace_same_source(prev_cand, cand, prev_idx, idx):
                        latest_by_bucket[bucket] = (idx, cand)
            return [cand for _, cand in sorted(latest_by_bucket.values(), key=lambda x: x[0])]

        # For physical facts: same speaker in same modality revising their own statement
        # (e.g. consultant measuring 80 then 76 clear, or homeowner checking invoice 40 -> 35).
        # Different sources (e.g. photo vs transcript, or homeowner vs consultant) are preserved!
        latest_by_speaker: dict[tuple[str, str, str], tuple[int, FactCandidate]] = {}
        passthru: list[tuple[int, FactCandidate]] = []
        for idx, cand in indexed:
            if cand.source_type in ("photo", "vision_observation"):
                passthru.append((idx, cand))
                continue
            speaker_key = (
                cand.source_type,
                cand.speaker or cand.source_id,
                cand.speaker_role,
            )
            prev = latest_by_speaker.get(speaker_key)
            if prev is None:
                latest_by_speaker[speaker_key] = (idx, cand)
            else:
                prev_idx, prev_cand = prev
                if self._should_replace_same_source(prev_cand, cand, prev_idx, idx):
                    latest_by_speaker[speaker_key] = (idx, cand)

        combined = passthru + list(latest_by_speaker.values())
        return [cand for _, cand in sorted(combined, key=lambda x: x[0])]

    def reconcile_key(self, canonical_key: str) -> CanonicalFactRecord:
        """Apply Source Priority Rules and conflict detection for canonical_key."""
        record = self._ensure_record(canonical_key)
        record.updated_at = utc_now()

        if record.locked_by_user:
            record.status = "resolved"
            record.confidence = 1.0
            record.source_priority = 5
            if record.not_applicable:
                record.resolved_value = None
                record.normalized_value = None
            else:
                record.resolved_value = record.human_pinned_value
                record.normalized_value = normalize_comparable_value(record.human_pinned_value)
            return record

        for cand in record.candidates:
            if cand.fact_id in self._unlocked_pin_ids and cand.fact_id not in record.unlocked_fact_ids:
                record.unlocked_fact_ids.append(cand.fact_id)
        active = record.active_candidates(self._unlocked_pin_ids)

        if not active:
            record.resolved_value = None
            record.resolved_fact_id = None
            record.normalized_value = None
            record.confidence = 0.0
            record.source_priority = 1
            record.status = "missing"
            record.winning_rule = "no_evidence"
            record.conflict_fact_ids = []
            return record

        # Photo slot keys aggregate all captured photo IDs cleanly without conflict.
        if canonical_key.startswith(("photo_slot.", "slot.")) or canonical_key.endswith(
            ("_photo", "_photos")
        ):
            photo_ids: list[str] = []
            seen_photos: set[str] = set()
            for cand in active:
                vals = cand.value if isinstance(cand.value, list) else [cand.value]
                for item in vals:
                    pid = str(item)
                    if pid and pid not in seen_photos:
                        seen_photos.add(pid)
                        photo_ids.append(pid)
            latest = active[-1]
            record.resolved_value = photo_ids
            record.resolved_fact_id = latest.fact_id
            record.normalized_value = normalize_comparable_value(photo_ids)
            record.confidence = max(compute_effective_confidence(c) for c in active)
            record.source_priority = 4
            record.status = "resolved" if photo_ids else "missing"
            record.winning_rule = "photo_slot_aggregation"
            record.conflict_fact_ids = []
            return record

        category = classify_fact_category(canonical_key)
        competing = self._collapse_same_source_updates(active, category)

        # Rank competing candidates according to Source Priority Rules.
        ranked = sorted(
            enumerate(competing),
            key=lambda pair: (
                source_priority_rank(category, pair[1]),
                compute_effective_confidence(pair[1]),
                pair[1].time_seconds if pair[1].time_seconds is not None else -1.0,
                pair[0],
            ),
            reverse=True,
        )
        winner = ranked[0][1]
        winner_rank = source_priority_rank(category, winner)
        winner_conf = compute_effective_confidence(winner)

        # Detect material disagreements among competing active candidates.
        challengers = [
            cand
            for _, cand in ranked[1:]
            if _values_conflict(winner.value, cand.value, canonical_key)
        ]

        if challengers:
            conflict_ids = [winner.fact_id]
            for ch in challengers:
                if ch.fact_id not in conflict_ids:
                    conflict_ids.append(ch.fact_id)
            record.resolved_value = winner.value
            record.resolved_fact_id = winner.fact_id
            record.normalized_value = normalize_comparable_value(winner.value)
            record.confidence = round(min(winner_conf, 0.55), 4)
            record.source_priority = winner_rank
            record.status = "conflict"
            record.conflict_fact_ids = conflict_ids
            record.winning_rule = (
                f"conflict:{category}:{_source_label(winner)}_vs_{_source_label(challengers[0])}"
            )
            return record

        # No conflict: corroborate confidence across agreeing distinct sources.
        agreeing_sources = {
            (c.source_type, c.speaker_role)
            for _, c in ranked
            if not _values_conflict(winner.value, c.value, canonical_key)
        }
        boosted_conf = winner_conf
        if len(agreeing_sources) > 1 and not any(
            f.lower() in _UNCERTAIN_QUALITY_FLAGS for f in winner.quality_flags
        ):
            boosted_conf = round(min(0.99, winner_conf + 0.05 * (len(agreeing_sources) - 1)), 4)

        all_flags = {f.lower() for f in winner.quality_flags}
        is_hazard = canonical_key.startswith("hazard.") or "asbestos_suspect" in all_flags
        has_quality_issue = bool(all_flags.intersection(_UNCERTAIN_QUALITY_FLAGS))
        all_hedged = all(c.hedged for _, c in ranked)

        record.resolved_value = winner.value
        record.resolved_fact_id = winner.fact_id
        record.normalized_value = normalize_comparable_value(winner.value)
        record.confidence = boosted_conf
        record.source_priority = winner_rank
        record.conflict_fact_ids = []

        if has_quality_issue or is_hazard or boosted_conf < 0.60 or (all_hedged and boosted_conf < 0.70):
            record.status = "uncertain"
            record.winning_rule = f"uncertain:{category}:{_source_label(winner)}"
        else:
            record.status = "resolved"
            record.winning_rule = f"{category}:{_source_label(winner)}"
        return record

    def reconcile_all(self) -> dict[str, CanonicalFactRecord]:
        """Re-reconcile every canonical key in the store."""
        for key in list(self._records.keys()):
            self.reconcile_key(key)
        return self.all_records()

    def to_canonical_fact_views(self) -> list[CanonicalFactView]:
        """Serialize all non-missing (or locked) records to frozen CanonicalFactView objects."""
        views: list[CanonicalFactView] = []
        for key in sorted(self._records.keys()):
            record = self._records[key]
            if record.status == "missing" and not record.locked_by_user:
                continue
            views.append(record.to_view())
        return views

    def to_dict(self) -> dict[str, Any]:
        """Serialize full store state for visit persistence."""
        return {
            "records": {
                key: rec.model_dump(mode="json") for key, rec in self._records.items()
            },
            "canonical_to_items": self._canonical_to_items,
            "unlocked_pin_ids": sorted(self._unlocked_pin_ids),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CanonicalFactStore:
        """Restore a CanonicalFactStore from serialized dict state."""
        store = cls(canonical_to_items=data.get("canonical_to_items") or {})
        store._unlocked_pin_ids = set(data.get("unlocked_pin_ids") or [])
        for key, raw_rec in (data.get("records") or {}).items():
            rec = CanonicalFactRecord.model_validate(raw_rec)
            store._records[key] = rec
            for cand in rec.candidates:
                store._candidates_by_id[cand.fact_id] = cand
                if cand.fact_id in store._unlocked_pin_ids and cand.fact_id not in rec.unlocked_fact_ids:
                    rec.unlocked_fact_ids.append(cand.fact_id)
        return store
