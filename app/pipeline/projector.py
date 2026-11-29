"""Checklist Y read-model projector, CopilotFeedView ranker, and zero-leakage Reonic export."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.contracts.common import (
    AudioOwner,
    D3InsightTier,
    FieldStatus,
    ItemOrigin,
    PostVisitAction,
    ReviewReason,
    SyncState,
    utc_now,
)
from app.contracts.d2_ingest import (
    ConflictCard,
    CopilotFeedView,
    CopilotNextAction,
    PhotoCapturePayload,
    PhotoSlotCoverage,
    VisionObservationPayload,
)
from app.contracts.reonic_schema import (
    CheckboxItem,
    Checklist,
    ChecklistItem,
    ConditionalAction,
    FreetextItem,
    ImageItem,
    RadioItem,
    SignatureItem,
)
from app.contracts.ui_views import (
    AudioAssetRecord,
    BlockView,
    CanonicalFactView,
    ChecklistYView,
    CompiledDecisionBatch,
    D3InsightCard,
    FlagView,
    ItemView,
    PartStateView,
    PipelineStageTrace,
    ProvenanceBadge,
    ReadinessIssue,
    ReonicCheckboxAnswer,
    ReonicCheckboxPartAnswer,
    ReonicExportAnswer,
    ReonicFreetextAnswer,
    ReonicImageAnswer,
    ReonicImagePartAnswer,
    ReonicRadioAnswer,
    ReonicSignatureAnswer,
    ReonicStrictExport,
    SegmentView,
    VisitReadinessReport,
    VisitSummaryView,
)
from app.pipeline.checklist_compiler import (
    DISPLAY_ONLY_TYPES,
    CompiledChecklist,
    CompiledItemMeta,
)
from app.pipeline.facts import (
    CanonicalFactRecord,
    CanonicalFactStore,
    normalize_comparable_value,
)

_BLOCKING_REASONS: frozenset[ReviewReason] = frozenset(
    {
        ReviewReason.CONFLICT,
        ReviewReason.POST_EDIT_EVIDENCE_CONFLICT,
        ReviewReason.HAZARD,
        ReviewReason.LOW_CONFIDENCE,
        ReviewReason.SIGNATURE_REQUIRED,
        ReviewReason.DOOR_CLOSED,
        ReviewReason.D3_SUPPOSITION,
        ReviewReason.RETAKE_RECOMMENDED,
    }
)

_EXPORT_FORBIDDEN_REASONS: frozenset[ReviewReason] = frozenset(
    {
        ReviewReason.CONFLICT,
        ReviewReason.POST_EDIT_EVIDENCE_CONFLICT,
        ReviewReason.HAZARD,
        ReviewReason.SIGNATURE_REQUIRED,
        ReviewReason.DOOR_CLOSED,
        ReviewReason.D3_SUPPOSITION,
        ReviewReason.RETAKE_RECOMMENDED,
    }
)

_PHOTO_QUALITY_PART_MATCHERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("photo_quality.no_reflections", ("reflection", "glare", "spiegel")),
    ("photo_quality.good_brightness", ("brightness", "helligkeit")),
    ("photo_quality.no_fingers_shadows", ("finger", "shadow", "schatten", "obstruction")),
    ("photo_quality.multiple_angles", ("angle", "perspektiv", "different angles")),
)

_GENERIC_NOTE_FREETEXT_TOKENS: tuple[str, ...] = (
    "more info",
    "noticeable",
    "other",
    "notes",
    "wishes",
    "hinweis",
    "anmerkung",
    "sonstig",
    "bemerkung",
)


def _is_generic_note_freetext(item: ItemView) -> bool:
    """Return True only for generic note/comment Freetext items (never structured fields)."""
    title_l = item.title.strip().lower()
    return any(tok in title_l for tok in _GENERIC_NOTE_FREETEXT_TOKENS)


def _is_door_closed_hazard_label(label: str) -> bool:
    norm = label.strip().lower().replace("_", " ").replace("-", " ")
    return any(
        tok in norm
        for tok in ("door closed", "closed door", "opendoor", "tür geschlossen", "geschlossene tür")
    )


@dataclass(slots=True)
class VisitState:
    """Mutable per-visit runtime state projected into ChecklistYView and persisted to JSON."""

    visit_id: str
    checklist_id: str
    intake: Any  # D1Intake
    compiled: CompiledChecklist
    fact_store: CanonicalFactStore
    visit_revision: int = 1
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
    compiled_batch: CompiledDecisionBatch | None = None
    d3_insights: list[D3InsightCard] = field(default_factory=list)
    photos: dict[str, PhotoCapturePayload] = field(default_factory=dict)
    photo_idempotency: dict[str, str] = field(default_factory=dict)
    audio_assets: dict[str, AudioAssetRecord] = field(default_factory=dict)
    deferred_photo_ids: set[str] = field(default_factory=set)
    vision_observations: list[VisionObservationPayload] = field(default_factory=list)
    ingestor: Any = None  # Per-visit D2Ingestor to prevent cross-visit contamination
    seen_sync_keys: set[str] = field(default_factory=set)
    # Photos whose AI analysis failed; shown as a flag so 'not analysed' never looks like 'nothing found'.
    analysis_failed_photos: set[str] = field(default_factory=set)
    patch_idempotency: dict[str, dict[str, Any]] = field(default_factory=dict)
    item_revisions: dict[str, int] = field(default_factory=dict)
    manual_overrides: dict[str, dict[str, Any]] = field(default_factory=dict)
    flag_dispositions: dict[str, dict[str, Any]] = field(default_factory=dict)
    submission_status: str = "not_started"
    submitted_at: datetime | None = None
    exception_reason: str | None = None
    exception_note: str | None = None
    # item_id -> planner request for the consultant to capture a missing photo.
    photo_requests: dict[str, dict[str, Any]] = field(default_factory=dict)
    rules_result: Any = None  # RuleEvaluationResult | None
    adjudication_result: Any = None  # AdjudicationResult | None
    pipeline_traces: list[PipelineStageTrace] = field(default_factory=list)
    last_checklist_y: ChecklistYView | None = None
    last_copilot_feed: CopilotFeedView | None = None


def _concise_prompt(text: str, max_words: int = 18) -> str:
    """Trim a live co-pilot prompt to at most ``max_words`` words for crisp TTS playback."""
    words = [w for w in str(text).strip().split() if w]
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]).rstrip(",;:") + "."


def _eval_condition(
    action: ConditionalAction | None,
    item_visibility: dict[str, bool],
    filled_parts: set[tuple[str, str]],
) -> bool:
    if action is None:
        return True
    cond = action.condition
    target_visible = item_visibility.get(cond.itemId, False)
    effective_filled = target_visible and ((cond.itemId, cond.partId) in filled_parts)
    holds = effective_filled == cond.filled
    return holds if action.action == "show" else not holds


def _evaluate_full_visibility(
    checklist: Checklist,
    filled_parts: set[tuple[str, str]],
) -> tuple[dict[int, bool], dict[tuple[int, int], bool], dict[str, bool]]:
    """Evaluate Block, Segment, and Item visibility in exact Reonic display order."""
    block_vis: dict[int, bool] = {}
    segment_vis: dict[tuple[int, int], bool] = {}
    item_vis: dict[str, bool] = {}
    for b_idx, block in enumerate(checklist.blocks):
        b_visible = _eval_condition(block.conditionalAction, item_vis, filled_parts)
        block_vis[b_idx] = b_visible
        for s_idx, segment in enumerate(block.segments):
            s_visible = b_visible and _eval_condition(
                segment.conditionalAction, item_vis, filled_parts
            )
            segment_vis[(b_idx, s_idx)] = s_visible
            for item in segment.items:
                i_visible = s_visible and _eval_condition(
                    item.conditionalAction, item_vis, filled_parts
                )
                item_vis[item.id] = i_visible
    return block_vis, segment_vis, item_vis


def _dedupe_badges(badges: list[ProvenanceBadge]) -> list[ProvenanceBadge]:
    seen: set[tuple[str, str, str | None]] = set()
    result: list[ProvenanceBadge] = []
    for badge in badges:
        key = (badge.source_type, badge.source_id, badge.photo_id)
        if key not in seen:
            seen.add(key)
            result.append(badge)
    return result


def _dedupe_reasons(reasons: list[ReviewReason]) -> list[ReviewReason]:
    seen: set[ReviewReason] = set()
    result: list[ReviewReason] = []
    for reason in reasons:
        if reason not in seen:
            seen.add(reason)
            result.append(reason)
    return result


def _has_non_d3_evidence(badges: list[ProvenanceBadge]) -> bool:
    """Return True if at least one badge originates from field/human/rule evidence (not D3 prior)."""
    return any(b.source_type != "d3_prior" for b in badges)


def _match_radio_part_id(item: RadioItem, raw_value: Any) -> str | None:
    """Resolve a raw fact/decision value onto a valid RadioPart UUID of ``item``."""
    if raw_value is None:
        return None
    text = str(raw_value).strip()
    if not text:
        return None
    for part in item.parts:
        if part.id == text:
            return part.id
    norm = normalize_comparable_value(text)
    for part in item.parts:
        if normalize_comparable_value(part.text) == norm:
            return part.id
    # Handle boolean/yes-no radio choices cleanly.
    if norm in {"yes", "no"}:
        for part in item.parts:
            part_norm = normalize_comparable_value(part.text)
            if part_norm == norm or (
                norm == "yes" and part_norm.startswith(("yes", "ja"))
            ) or (
                norm == "no" and part_norm.startswith(("no", "nein"))
            ):
                return part.id
    # Substring fallback when unambiguous.
    matches = [
        part.id
        for part in item.parts
        if norm and (norm in normalize_comparable_value(part.text) or normalize_comparable_value(part.text) in norm)
    ]
    if len(matches) == 1:
        return matches[0]
    return None


def _match_checkbox_part_ids(item: CheckboxItem, raw_value: Any) -> list[str]:
    """Resolve a raw fact/decision value (list/str/dict) onto valid CheckboxPart UUIDs."""
    if raw_value is None:
        return []
    matched: list[str] = []
    if isinstance(raw_value, dict):
        for key, flag in raw_value.items():
            if not flag:
                continue
            for part in item.parts:
                if (
                    part.id == str(key)
                    or normalize_comparable_value(part.text) == normalize_comparable_value(key)
                ) and part.id not in matched:
                    matched.append(part.id)
        return matched

    values = raw_value if isinstance(raw_value, (list, tuple, set)) else [raw_value]
    for entry in values:
        text = str(entry).strip()
        if not text:
            continue
        norm = normalize_comparable_value(text)
        for part in item.parts:
            part_norm = normalize_comparable_value(part.text)
            if (
                part.id == text
                or part_norm == norm
                or (norm and len(norm) >= 4 and (norm in part_norm or part_norm in norm))
            ) and part.id not in matched:
                matched.append(part.id)
    return matched


class ChecklistProjector:
    """Projects VisitState into ChecklistYView, CopilotFeedView, and ReonicStrictExport."""

    def _collect_photo_attachments(
        self,
        visit_state: VisitState,
    ) -> dict[str, list[str]]:
        """Collect deduplicated attachment photo_ids per Reonic ImagePart UUID.

        Automatically mirrors attachments across duplicate ImagePart groups
        (e.g., Block 2 <-> Block 3 Meter 1.8.0 and Power of Attorney).
        """
        compiled = visit_state.compiled
        by_part: dict[str, list[str]] = {}
        valid_part_ids: set[str] = {slot.part_id for slot in compiled.image_slots}

        def _add(part_id: str, photo_id: str) -> None:
            if not part_id or not photo_id:
                return
            if part_id not in valid_part_ids:
                return
            bucket = by_part.setdefault(part_id, [])
            if photo_id not in bucket:
                bucket.append(photo_id)

        # 1. Stored PhotoCapturePayloads with explicit hint_part_id.
        for photo in visit_state.photos.values():
            if photo.hint_part_id:
                _add(photo.hint_part_id, photo.photo_id)

        # 2. VisionObservationPayloads with detected_slot_part_ids.
        for obs in visit_state.vision_observations:
            for pid in obs.detected_slot_part_ids:
                _add(pid, obs.photo_id)

        # 3. CanonicalFactStore photo_slot.<part_id> and single-slot image canonical keys.
        # Multi-part Image items with distinct sub-slots (e.g., "Roof surfaces to cover" vs
        # "Roof surfaces not to cover") must NOT fan out item-level canonical keys across sibling parts.
        titles_per_canon: dict[str, set[str]] = {}
        for slot in compiled.image_slots:
            titles_per_canon.setdefault(slot.canonical_key, set()).add(
                slot.part_title.strip().lower()
            )

        if visit_state.fact_store is not None:
            for slot in compiled.image_slots:
                raw_slot = visit_state.fact_store.get_value(f"photo_slot.{slot.part_id}")
                if isinstance(raw_slot, list):
                    for photo_id in raw_slot:
                        _add(slot.part_id, str(photo_id))
                elif isinstance(raw_slot, str) and raw_slot:
                    _add(slot.part_id, raw_slot)

                if len(titles_per_canon.get(slot.canonical_key, set())) <= 1:
                    raw_canon = visit_state.fact_store.get_value(slot.canonical_key)
                    if isinstance(raw_canon, list):
                        for photo_id in raw_canon:
                            _add(slot.part_id, str(photo_id))
                    elif isinstance(raw_canon, str) and raw_canon:
                        _add(slot.part_id, raw_canon)

        # 4. AdjudicationResult attachment_ids_by_part.
        adj = visit_state.adjudication_result
        if adj is not None:
            for decision in adj.item_decisions.values():
                for part_id, photo_ids in decision.attachment_ids_by_part.items():
                    for photo_id in photo_ids:
                        _add(part_id, str(photo_id))

        # 5. Manual overrides (if a human explicitly set attachment_ids for a part, respect it).
        for manual in visit_state.manual_overrides.values():
            if manual.get("cleared"):
                continue
            override_parts = manual.get("attachment_ids_by_part") or {}
            for part_id, photo_ids in override_parts.items():
                if part_id in valid_part_ids:
                    by_part[part_id] = [str(pid) for pid in photo_ids if str(pid)]

        # 6. Mirror across duplicate image canonical groups (matching part title).
        slots_by_group: dict[tuple[str, str], list[str]] = {}
        for slot in compiled.image_slots:
            group_key = (slot.canonical_key, slot.part_title.strip().lower())
            slots_by_group.setdefault(group_key, []).append(slot.part_id)

        for part_ids in slots_by_group.values():
            if len(part_ids) <= 1:
                continue
            merged: list[str] = []
            for pid in part_ids:
                for photo_id in by_part.get(pid, []):
                    if photo_id not in merged:
                        merged.append(photo_id)
            if merged:
                for pid in part_ids:
                    by_part[pid] = list(merged)

        # Cap each part to its Reonic maxAttachments limit.
        max_by_part = {slot.part_id: slot.max_attachments for slot in compiled.image_slots}
        for pid, photo_ids in list(by_part.items()):
            cap = max_by_part.get(pid, 10)
            by_part[pid] = photo_ids[:cap]

        return by_part

    def _collect_filled_parts(
        self,
        visit_state: VisitState,
        attachments_by_part: dict[str, list[str]],
    ) -> set[tuple[str, str]]:
        """Gather all currently filled ``(item_id, part_id)`` tuples for ConditionalAction DAG."""
        compiled = visit_state.compiled
        adj = visit_state.adjudication_result
        filled: set[tuple[str, str]] = set()

        for block in compiled.checklist.blocks:
            for segment in block.segments:
                for item in segment.items:
                    manual = visit_state.manual_overrides.get(item.id)
                    if manual and (manual.get("cleared") or manual.get("not_applicable")):
                        continue

                    decision = adj.item_decisions.get(item.id) if adj is not None else None
                    meta = compiled.items_by_id[item.id]
                    record = (
                        visit_state.fact_store.get_record(meta.canonical_key)
                        if visit_state.fact_store is not None
                        else None
                    )

                    if isinstance(item, RadioItem):
                        selected: str | None = None
                        if manual and manual.get("locked_by_user") and manual.get("selected_part_id"):
                            selected = str(manual["selected_part_id"])
                        elif decision is not None and decision.selected_part_id:
                            selected = decision.selected_part_id
                        elif record is not None and record.status != "missing" and not record.not_applicable:
                            selected = _match_radio_part_id(item, record.resolved_value)
                        if selected and any(p.id == selected for p in item.parts):
                            filled.add((item.id, selected))

                    elif isinstance(item, CheckboxItem):
                        checked_ids: set[str] = set()
                        if decision is not None:
                            checked_ids.update(decision.checked_part_ids)
                        if record is not None and record.status != "missing" and not record.not_applicable:
                            checked_ids.update(_match_checkbox_part_ids(item, record.resolved_value))
                        if manual and manual.get("checked_parts"):
                            for pid, is_checked in manual["checked_parts"].items():
                                if is_checked:
                                    checked_ids.add(pid)
                                else:
                                    checked_ids.discard(pid)
                        valid = {p.id for p in item.parts}
                        for pid in checked_ids:
                            if pid in valid:
                                filled.add((item.id, pid))

                    elif isinstance(item, ImageItem):
                        for part in item.parts:
                            if attachments_by_part.get(part.id):
                                filled.add((item.id, part.id))

        return filled

    def _collect_item_provenance(
        self,
        visit_state: VisitState,
        item_id: str,
        canonical_key: str | None,
        decision: Any,
        record: CanonicalFactRecord | None,
        manual: dict[str, Any] | None,
        attached_photo_ids: list[str] | None = None,
    ) -> list[ProvenanceBadge]:
        badges: list[ProvenanceBadge] = []
        fact_store = visit_state.fact_store

        if decision is not None and fact_store is not None:
            for fid in getattr(decision, "evidence_fact_ids", []) or []:
                cand = fact_store.get_candidate(str(fid))
                if cand is not None:
                    badges.append(cand.to_provenance_badge())

        if record is not None:
            badges.extend(record.provenance)

        if manual and (
            manual.get("locked_by_user")
            or manual.get("signed")
            or manual.get("not_applicable")
        ):
            actor = str(manual.get("actor") or "consultant")
            rev = visit_state.item_revisions.get(item_id, 1)
            badges.append(
                ProvenanceBadge(
                    source_type="human_edit",
                    source_id=f"patch:{item_id}:rev{rev}",
                    label=f"Human edit ({actor})",
                    quote=manual.get("note") or manual.get("signer_name"),
                    speaker=actor,
                    confidence=1.0,
                )
            )

        if attached_photo_ids:
            for pid in attached_photo_ids:
                photo = visit_state.photos.get(pid)
                badges.append(
                    ProvenanceBadge(
                        source_type="photo",
                        source_id=pid,
                        label=photo.filename if photo is not None else f"Photo {pid}",
                        photo_id=pid,
                        captured_at=photo.captured_at if photo is not None else None,
                    )
                )

        # Link active D3 prior badge for context (never counts as grounding evidence for FILLED).
        for card in visit_state.d3_insights:
            if (
                card.status != "suppressed_silent_default"
                and item_id in card.linked_item_ids
                and not badges
            ):
                badges.append(
                    ProvenanceBadge(
                        source_type="d3_prior",
                        source_id=card.d3_fact_id,
                        label=f"D3 prior ({card.prior_source}, p={card.posterior:.0%})",
                        confidence=card.posterior,
                    )
                )

        return _dedupe_badges(badges)

    def _obs_by_photo(
        self,
        visit_state: VisitState,
    ) -> dict[str, list[VisionObservationPayload]]:
        mapping: dict[str, list[VisionObservationPayload]] = {}
        for obs in visit_state.vision_observations:
            mapping.setdefault(obs.photo_id, []).append(obs)
        return mapping

    def _latest_obs_by_slot(
        self,
        visit_state: VisitState,
    ) -> dict[str, VisionObservationPayload]:
        """Track the latest VisionObservationPayload per ImagePart UUID for retake supersession."""
        latest: dict[str, VisionObservationPayload] = {}
        for obs in visit_state.vision_observations:
            for part_id in obs.detected_slot_part_ids:
                latest[part_id] = obs
        return latest

    def _project_native_item(
        self,
        visit_state: VisitState,
        item: ChecklistItem,
        meta: CompiledItemMeta,
        *,
        is_visible: bool,
        attachments_by_part: dict[str, list[str]],
        obs_by_photo: dict[str, list[VisionObservationPayload]],
        latest_obs_by_slot: dict[str, VisionObservationPayload] | None = None,
    ) -> ItemView:
        rules = visit_state.rules_result
        adj = visit_state.adjudication_result
        decision = adj.item_decisions.get(item.id) if adj is not None else None
        manual = visit_state.manual_overrides.get(item.id)
        record = (
            visit_state.fact_store.get_record(meta.canonical_key)
            if visit_state.fact_store is not None
            else None
        )
        item_rev = visit_state.item_revisions.get(item.id, 1)
        na_from_rules = bool(rules is not None and item.id in rules.na_item_ids)
        na_parts_from_rules: set[str] = (
            set(rules.na_part_ids) if rules is not None else set()
        )
        safety_locked = bool(rules is not None and item.id in rules.safety_locked_item_ids)
        linked_d3_ids = [
            card.d3_fact_id
            for card in visit_state.d3_insights
            if card.status != "suppressed_silent_default" and item.id in card.linked_item_ids
        ]

        # 1. Display-only items.
        if item.type in DISPLAY_ONLY_TYPES:
            return ItemView(
                item_id=item.id,
                item_type=item.type,
                title=item.title,
                description=meta.description,
                origin=ItemOrigin.REONIC_TEMPLATE,
                canonical_key=meta.canonical_key,
                required=False,
                visible=is_visible,
                status=FieldStatus.HIDDEN if not is_visible else FieldStatus.NOT_APPLICABLE,
                item_revision=item_rev,
                locked_by_user=False,
                d3_insight_ids=linked_d3_ids,
                sync_state=SyncState.SYNCED,
            )

        # 2. Signature items (NEVER auto-filled by AI or D3 priors).
        if isinstance(item, SignatureItem):
            signed = bool(manual and manual.get("signed"))
            signer_name = str(manual["signer_name"]) if (signed and manual and manual.get("signer_name")) else None
            manual_na = bool(manual and manual.get("not_applicable"))
            not_app = manual_na or na_from_rules
            provenance = self._collect_item_provenance(
                visit_state, item.id, meta.canonical_key, None, None, manual
            )
            reasons: list[ReviewReason] = []
            if not is_visible:
                status = FieldStatus.HIDDEN
            elif not_app:
                status = FieldStatus.NOT_APPLICABLE
            elif signed and _has_non_d3_evidence(provenance):
                status = FieldStatus.FILLED
            else:
                status = FieldStatus.NEEDS_HUMAN
                reasons = [ReviewReason.SIGNATURE_REQUIRED]
            return ItemView(
                item_id=item.id,
                item_type=item.type,
                title=item.title,
                description=item.description,
                origin=ItemOrigin.REONIC_TEMPLATE,
                canonical_key=meta.canonical_key,
                required=item.required,
                visible=is_visible,
                status=status,
                item_revision=item_rev,
                locked_by_user=signed or manual_na,
                text_value=signer_name,
                confidence=1.0 if signed else None,
                review_reasons=reasons,
                provenance=provenance,
                d3_insight_ids=linked_d3_ids,
                locks_segment=item.locksSegment,
                signing_person_type=item.signingPersonType,
                sync_state=SyncState.SYNCED,
            )

        # Common conflict / post-edit reasons from record + decision.
        reasons: list[ReviewReason] = []
        if decision is not None:
            reasons.extend(decision.review_reasons)
        if record is not None:
            if record.post_edit_conflict:
                reasons.append(ReviewReason.POST_EDIT_EVIDENCE_CONFLICT)
            elif record.status == "conflict":
                reasons.append(ReviewReason.CONFLICT)
        reasons = _dedupe_reasons(reasons)

        locked_by_user = bool(
            (manual and manual.get("locked_by_user"))
            or (record is not None and record.locked_by_user)
        )
        fact_id = record.resolved_fact_id if record is not None else None
        if fact_id is None and decision is not None and decision.evidence_fact_ids:
            fact_id = decision.evidence_fact_ids[0]

        # 3. Radio items.
        if isinstance(item, RadioItem):
            selected_part_id: str | None = None
            confidence: float | None = None

            if manual and manual.get("cleared"):
                selected_part_id = None
                locked_by_user = False
            elif manual and manual.get("locked_by_user") and manual.get("selected_part_id"):
                selected_part_id = str(manual["selected_part_id"])
                confidence = 1.0
            elif decision is not None and decision.selected_part_id:
                selected_part_id = decision.selected_part_id
                confidence = decision.confidence
            elif record is not None and record.status != "missing" and not record.not_applicable:
                selected_part_id = _match_radio_part_id(item, record.resolved_value)
                confidence = record.confidence

            valid_part_ids = {p.id for p in item.parts}
            if selected_part_id is not None and selected_part_id not in valid_part_ids:
                selected_part_id = None

            provenance = self._collect_item_provenance(
                visit_state, item.id, meta.canonical_key, decision, record, manual
            )

            if not is_visible:
                status = FieldStatus.HIDDEN
            elif (manual and manual.get("not_applicable")) or (
                record is not None and record.not_applicable
            ) or na_from_rules:
                status = FieldStatus.NOT_APPLICABLE
            elif manual and manual.get("cleared"):
                status = FieldStatus.MISSING
                reasons = []
            elif locked_by_user and selected_part_id is not None:
                if ReviewReason.POST_EDIT_EVIDENCE_CONFLICT in reasons:
                    status = FieldStatus.NEEDS_HUMAN
                else:
                    status = FieldStatus.FILLED
            elif any(r in _BLOCKING_REASONS for r in reasons) or safety_locked:
                status = FieldStatus.NEEDS_HUMAN
            elif (
                selected_part_id is not None
                and _has_non_d3_evidence(provenance)
                and (decision is None or decision.status != FieldStatus.NEEDS_HUMAN)
            ):
                status = FieldStatus.FILLED
            elif (
                (decision is not None and decision.status == FieldStatus.NEEDS_HUMAN)
                or selected_part_id is not None
            ):
                status = FieldStatus.NEEDS_HUMAN
            else:
                status = FieldStatus.MISSING

            parts = [
                PartStateView(
                    part_id=p.id,
                    label=p.text,
                    required=item.required,
                    status=status if p.id == selected_part_id else (
                        FieldStatus.HIDDEN if not is_visible else FieldStatus.MISSING
                    ),
                    checked=(p.id == selected_part_id) if selected_part_id is not None else False,
                    fact_id=fact_id if p.id == selected_part_id else None,
                    confidence=confidence if p.id == selected_part_id else None,
                    provenance=provenance if p.id == selected_part_id else [],
                    review_reasons=reasons if p.id == selected_part_id else [],
                )
                for p in item.parts
            ]
            return ItemView(
                item_id=item.id,
                item_type=item.type,
                title=item.title,
                description=item.description,
                origin=ItemOrigin.REONIC_TEMPLATE,
                canonical_key=meta.canonical_key,
                required=item.required,
                visible=is_visible,
                status=status,
                item_revision=item_rev,
                locked_by_user=locked_by_user,
                selected_part_id=selected_part_id,
                parts=parts,
                fact_id=fact_id,
                confidence=confidence,
                review_reasons=reasons,
                provenance=provenance,
                d3_insight_ids=linked_d3_ids,
                sync_state=SyncState.SYNCED,
            )

        # 4. Freetext items.
        if isinstance(item, FreetextItem):
            text_value: str | None = None
            confidence = None

            if manual and manual.get("cleared"):
                text_value = None
                locked_by_user = False
            elif manual and manual.get("locked_by_user") and manual.get("text_value") is not None:
                text_value = str(manual["text_value"])
                confidence = 1.0
            elif decision is not None and decision.value not in (None, ""):
                text_value = str(decision.value)
                confidence = decision.confidence
            elif (
                record is not None
                and record.status != "missing"
                and not record.not_applicable
                and record.resolved_value not in (None, "")
            ):
                text_value = str(record.resolved_value)
                confidence = record.confidence

            provenance = self._collect_item_provenance(
                visit_state, item.id, meta.canonical_key, decision, record, manual
            )

            if not is_visible:
                status = FieldStatus.HIDDEN
            elif (manual and manual.get("not_applicable")) or (
                record is not None and record.not_applicable
            ) or na_from_rules:
                status = FieldStatus.NOT_APPLICABLE
            elif manual and manual.get("cleared"):
                status = FieldStatus.MISSING
                reasons = []
            elif locked_by_user and text_value not in (None, ""):
                if ReviewReason.POST_EDIT_EVIDENCE_CONFLICT in reasons:
                    status = FieldStatus.NEEDS_HUMAN
                else:
                    status = FieldStatus.FILLED
            elif any(r in _BLOCKING_REASONS for r in reasons) or safety_locked:
                status = FieldStatus.NEEDS_HUMAN
            elif (
                text_value not in (None, "")
                and _has_non_d3_evidence(provenance)
                and (decision is None or decision.status != FieldStatus.NEEDS_HUMAN)
            ):
                status = FieldStatus.FILLED
            elif (
                (decision is not None and decision.status == FieldStatus.NEEDS_HUMAN)
                or text_value not in (None, "")
            ):
                status = FieldStatus.NEEDS_HUMAN
            else:
                status = FieldStatus.MISSING

            return ItemView(
                item_id=item.id,
                item_type=item.type,
                title=item.title,
                description=item.description,
                origin=ItemOrigin.REONIC_TEMPLATE,
                canonical_key=meta.canonical_key,
                required=item.required,
                visible=is_visible,
                status=status,
                item_revision=item_rev,
                locked_by_user=locked_by_user,
                text_value=text_value,
                fact_id=fact_id,
                confidence=confidence,
                review_reasons=reasons,
                provenance=provenance,
                d3_insight_ids=linked_d3_ids,
                sync_state=SyncState.SYNCED,
            )

        # 5. Checkbox items.
        if isinstance(item, CheckboxItem):
            checked_map: dict[str, bool] = {}
            part_badges_extra: dict[str, list[ProvenanceBadge]] = {}

            if not (manual and manual.get("cleared")):
                if decision is not None:
                    for pid in decision.checked_part_ids:
                        checked_map[pid] = True
                if record is not None and record.status != "missing" and not record.not_applicable:
                    for pid in _match_checkbox_part_ids(item, record.resolved_value):
                        checked_map.setdefault(pid, True)

                # Special mapping for Reonic's 4-part Photo Quality Check Checkbox.
                if meta.canonical_key == "grid.photo_quality_check" and visit_state.fact_store is not None:
                    for part in item.parts:
                        lower_text = part.text.lower()
                        for pq_key, needles in _PHOTO_QUALITY_PART_MATCHERS:
                            if any(n in lower_text for n in needles):
                                pq_rec = visit_state.fact_store.get_record(pq_key)
                                if pq_rec is not None and pq_rec.status != "missing":
                                    val_norm = normalize_comparable_value(pq_rec.resolved_value)
                                    if val_norm == "yes":
                                        checked_map[part.id] = True
                                        part_badges_extra[part.id] = pq_rec.provenance
                                    elif val_norm == "no":
                                        checked_map[part.id] = False
                                        part_badges_extra[part.id] = pq_rec.provenance
                                break

                if manual and manual.get("checked_parts"):
                    for pid, is_checked in manual["checked_parts"].items():
                        checked_map[pid] = bool(is_checked)

            provenance = self._collect_item_provenance(
                visit_state, item.id, meta.canonical_key, decision, record, manual
            )
            for extra_list in part_badges_extra.values():
                provenance = _dedupe_badges([*provenance, *extra_list])

            confidence = (
                1.0
                if locked_by_user
                else (
                    decision.confidence
                    if decision is not None and decision.confidence is not None
                    else (record.confidence if record is not None and record.status != "missing" else None)
                )
            )

            parts: list[PartStateView] = []
            for p in item.parts:
                is_checked = checked_map.get(p.id)
                p_na = p.id in na_parts_from_rules or (manual and manual.get("not_applicable")) or na_from_rules
                p_prov = _dedupe_badges([*provenance, *part_badges_extra.get(p.id, [])])
                if not is_visible:
                    p_status = FieldStatus.HIDDEN
                elif p_na:
                    p_status = FieldStatus.NOT_APPLICABLE
                elif is_checked is True and _has_non_d3_evidence(p_prov) and not any(
                    r in _BLOCKING_REASONS for r in reasons
                ) and not safety_locked:
                    p_status = FieldStatus.FILLED
                elif (
                    is_checked is True
                    and (any(r in _BLOCKING_REASONS for r in reasons) or safety_locked)
                ) or (is_checked is False and meta.canonical_key == "grid.photo_quality_check"):
                    p_status = FieldStatus.NEEDS_HUMAN
                else:
                    p_status = FieldStatus.MISSING

                parts.append(
                    PartStateView(
                        part_id=p.id,
                        label=p.text,
                        required=p.required,
                        status=p_status,
                        checked=is_checked,
                        fact_id=fact_id if is_checked else None,
                        confidence=confidence if is_checked is not None else None,
                        provenance=p_prov if is_checked is not None else [],
                        review_reasons=reasons if p_status == FieldStatus.NEEDS_HUMAN else [],
                    )
                )

            if not is_visible:
                status = FieldStatus.HIDDEN
            elif (manual and manual.get("not_applicable")) or (
                record is not None and record.not_applicable
            ) or na_from_rules:
                status = FieldStatus.NOT_APPLICABLE
            elif manual and manual.get("cleared"):
                status = FieldStatus.MISSING
                reasons = []
            elif (
                any(r in _BLOCKING_REASONS for r in reasons)
                or safety_locked
                or any(p.status == FieldStatus.NEEDS_HUMAN for p in parts)
            ):
                status = FieldStatus.NEEDS_HUMAN
            else:
                req_parts = [p for p in parts if p.required and p.status != FieldStatus.NOT_APPLICABLE]
                if req_parts:
                    status = (
                        FieldStatus.FILLED
                        if all(p.status == FieldStatus.FILLED for p in req_parts)
                        else FieldStatus.MISSING
                    )
                else:
                    status = (
                        FieldStatus.FILLED
                        if any(p.status == FieldStatus.FILLED for p in parts)
                        else FieldStatus.MISSING
                    )

            return ItemView(
                item_id=item.id,
                item_type=item.type,
                title=item.title,
                description=item.description,
                origin=ItemOrigin.REONIC_TEMPLATE,
                canonical_key=meta.canonical_key,
                required=meta.required,
                visible=is_visible,
                status=status,
                item_revision=item_rev,
                locked_by_user=locked_by_user,
                parts=parts,
                fact_id=fact_id,
                confidence=confidence,
                review_reasons=reasons,
                provenance=provenance,
                d3_insight_ids=linked_d3_ids,
                sync_state=SyncState.SYNCED,
            )

        # 6. Image items.
        if isinstance(item, ImageItem):
            all_attached: list[str] = []
            parts = []
            item_reasons = list(reasons)
            for p in item.parts:
                p_attachments = (
                    []
                    if (manual and manual.get("cleared"))
                    else list(attachments_by_part.get(p.id, []))
                )
                for pid in p_attachments:
                    if pid not in all_attached:
                        all_attached.append(pid)

                p_reasons: list[ReviewReason] = []
                p_confs: list[float] = []
                part_observations: list[VisionObservationPayload] = []
                for pid in p_attachments:
                    for obs in obs_by_photo.get(pid, []):
                        part_observations.append(obs)
                        if obs.confidence > 0:
                            p_confs.append(obs.confidence)

                # Retake supersession: evaluate door_closed and retake_recommended from the slot's latest observation.
                slot_latest = (latest_obs_by_slot or {}).get(p.id)
                if slot_latest is None and part_observations:
                    slot_latest = part_observations[-1]
                if slot_latest is not None:
                    if slot_latest.door_closed_detected:
                        p_reasons.append(ReviewReason.DOOR_CLOSED)
                    if slot_latest.retake_recommended:
                        p_reasons.append(ReviewReason.RETAKE_RECOMMENDED)

                clean_retake_done = bool(
                    slot_latest is not None
                    and not slot_latest.door_closed_detected
                    and not slot_latest.retake_recommended
                )
                for obs in part_observations:
                    if obs.hazards_detected:
                        non_door_hazards = [
                            hz for hz in obs.hazards_detected if not _is_door_closed_hazard_label(hz)
                        ]
                        if non_door_hazards or not clean_retake_done:
                            p_reasons.append(ReviewReason.HAZARD)
                p_reasons = _dedupe_reasons(p_reasons)
                item_reasons.extend(p_reasons)

                p_prov = self._collect_item_provenance(
                    visit_state, item.id, meta.canonical_key, None, None, manual, p_attachments
                )
                p_na = p.id in na_parts_from_rules or (manual and manual.get("not_applicable")) or na_from_rules
                if not is_visible:
                    p_status = FieldStatus.HIDDEN
                elif p_na:
                    p_status = FieldStatus.NOT_APPLICABLE
                elif p_attachments and any(r in _BLOCKING_REASONS for r in p_reasons):
                    p_status = FieldStatus.NEEDS_HUMAN
                elif p_attachments and not safety_locked:
                    p_status = FieldStatus.FILLED
                elif p_attachments and safety_locked:
                    p_status = FieldStatus.NEEDS_HUMAN
                else:
                    p_status = FieldStatus.MISSING

                parts.append(
                    PartStateView(
                        part_id=p.id,
                        label=p.title,
                        required=p.required,
                        status=p_status,
                        attachment_ids=p_attachments,
                        max_attachments=p.maxAttachments,
                        allowed_attachment_type=p.allowedAttachmentType,
                        fact_id=fact_id if p_attachments else None,
                        confidence=max(p_confs) if p_confs else (1.0 if p_attachments else None),
                        provenance=p_prov,
                        review_reasons=p_reasons,
                    )
                )

            item_reasons = _dedupe_reasons(item_reasons)
            provenance = self._collect_item_provenance(
                visit_state, item.id, meta.canonical_key, decision, record, manual, all_attached
            )

            if not is_visible:
                status = FieldStatus.HIDDEN
            elif (manual and manual.get("not_applicable")) or na_from_rules or all(
                p.status == FieldStatus.NOT_APPLICABLE for p in parts
            ):
                status = FieldStatus.NOT_APPLICABLE
            elif manual and manual.get("cleared"):
                status = FieldStatus.MISSING
                item_reasons = []
            elif any(p.status == FieldStatus.NEEDS_HUMAN for p in parts) or any(
                r in _BLOCKING_REASONS for r in item_reasons
            ) or safety_locked:
                status = FieldStatus.NEEDS_HUMAN
            else:
                req_parts = [p for p in parts if p.required and p.status != FieldStatus.NOT_APPLICABLE]
                if req_parts:
                    status = (
                        FieldStatus.FILLED
                        if all(p.status == FieldStatus.FILLED for p in req_parts)
                        else FieldStatus.MISSING
                    )
                else:
                    status = (
                        FieldStatus.FILLED
                        if any(p.status == FieldStatus.FILLED for p in parts)
                        else FieldStatus.MISSING
                    )

            part_confs = [p.confidence for p in parts if p.confidence is not None]
            return ItemView(
                item_id=item.id,
                item_type=item.type,
                title=item.title,
                description=item.description,
                origin=ItemOrigin.REONIC_TEMPLATE,
                canonical_key=meta.canonical_key,
                required=meta.required,
                visible=is_visible,
                status=status,
                item_revision=item_rev,
                locked_by_user=locked_by_user,
                parts=parts,
                fact_id=fact_id,
                confidence=max(part_confs) if part_confs else None,
                review_reasons=item_reasons,
                provenance=provenance,
                d3_insight_ids=linked_d3_ids,
                sync_state=SyncState.SYNCED,
            )

        # Fallback for any unexpected item variant.
        return ItemView(
            item_id=item.id,
            item_type=item.type,
            title=getattr(item, "title", item.id),
            description=meta.description,
            origin=ItemOrigin.REONIC_TEMPLATE,
            canonical_key=meta.canonical_key,
            required=meta.required,
            visible=is_visible,
            status=FieldStatus.HIDDEN if not is_visible else FieldStatus.MISSING,
            item_revision=item_rev,
            sync_state=SyncState.SYNCED,
        )

    def _build_d3_injected_items(
        self,
        visit_state: VisitState,
    ) -> dict[tuple[int, int], list[ItemView]]:
        """Build inline ``origin=ItemOrigin.D3_INJECTED`` check items for high-risk D3 cards."""
        compiled = visit_state.compiled
        by_segment: dict[tuple[int, int], list[ItemView]] = {}
        fallback_seg: tuple[int, int] = (0, 0)
        if compiled.checklist.blocks:
            last_b = len(compiled.checklist.blocks) - 1
            last_s = max(0, len(compiled.checklist.blocks[last_b].segments) - 1)
            fallback_seg = (last_b, last_s)

        for card in visit_state.d3_insights:
            if card.tier not in {D3InsightTier.SUPPOSITION_CHECK, D3InsightTier.ACOUSTIC_CHECK}:
                continue
            if card.status in {"dismissed", "suppressed_silent_default"}:
                continue

            d3_item_id = card.d3_fact_id
            manual = visit_state.manual_overrides.get(d3_item_id)
            has_verified_note = bool(
                manual and manual.get("locked_by_user") and str(manual.get("text_value") or "").strip()
            )
            # Inject when unresolved (active) OR when consultant saved a verified note to roll up.
            if card.status != "active" and not has_verified_note:
                continue

            target_seg = fallback_seg
            for linked_id in card.linked_item_ids:
                meta = compiled.items_by_id.get(linked_id)
                if meta is not None:
                    target_seg = (meta.block_index, meta.segment_index)
                    break

            item_rev = visit_state.item_revisions.get(d3_item_id, 1)
            provenance: list[ProvenanceBadge] = [
                ProvenanceBadge(
                    source_type="d3_prior",
                    source_id=card.d3_fact_id,
                    label=f"D3 prior ({card.prior_source}, p={card.posterior:.0%})",
                    confidence=card.posterior,
                )
            ]
            if has_verified_note and manual is not None:
                actor = str(manual.get("actor") or "consultant")
                provenance.append(
                    ProvenanceBadge(
                        source_type="human_edit",
                        source_id=f"patch:{d3_item_id}:rev{item_rev}",
                        label=f"Verified note ({actor})",
                        quote=str(manual.get("text_value")),
                        speaker=actor,
                        confidence=1.0,
                    )
                )
                status = FieldStatus.FILLED
                reasons: list[ReviewReason] = []
                text_value: str | None = str(manual.get("text_value"))
                locked = True
            else:
                status = FieldStatus.NEEDS_HUMAN
                reasons = [ReviewReason.D3_SUPPOSITION]
                text_value = None
                locked = False

            injected = ItemView(
                item_id=d3_item_id,
                item_type="Freetext",
                title=f"[D3 Check] {card.title}",
                description=card.action_prompt,
                origin=ItemOrigin.D3_INJECTED,
                canonical_key=None,
                required=False,
                visible=True,
                status=status,
                item_revision=item_rev,
                locked_by_user=locked,
                text_value=text_value,
                confidence=1.0 if has_verified_note else card.posterior,
                review_reasons=reasons,
                provenance=provenance,
                d3_insight_ids=[card.d3_fact_id],
                sync_state=SyncState.SYNCED,
            )
            by_segment.setdefault(target_seg, []).append(injected)

        return by_segment

    def _collect_flags(
        self, visit_state: VisitState, blocks: list[BlockView] | None = None
    ) -> list[FlagView]:
        """Merge rules, adjudication, and active D3 flags with persisted human dispositions."""
        merged: list[FlagView] = []
        seen_ids: set[str] = set()
        seen_d3_facts: set[str] = set()
        seen_rule_codes: set[str] = set()

        def _append_flag(flag: FlagView) -> None:
            if flag.flag_id in seen_ids:
                return
            seen_ids.add(flag.flag_id)
            if flag.d3_fact_id:
                seen_d3_facts.add(flag.d3_fact_id)
            if flag.rule_code:
                seen_rule_codes.add(flag.rule_code.upper())
            merged.append(flag.model_copy(deep=True))

        if visit_state.rules_result is not None:
            for flag in visit_state.rules_result.flags:
                _append_flag(flag)

        if visit_state.adjudication_result is not None:
            for flag in visit_state.adjudication_result.flags:
                _append_flag(flag)

        # Ensure every high-risk D3 card (SUPPOSITION_CHECK, RISK_PRIOR, ACOUSTIC_CHECK) has a
        # directly patchable FlagView even before the first photo/transcript sync!
        for card in visit_state.d3_insights:
            if card.status == "suppressed_silent_default":
                continue
            if card.tier not in {
                D3InsightTier.SUPPOSITION_CHECK,
                D3InsightTier.RISK_PRIOR,
                D3InsightTier.ACOUSTIC_CHECK,
            }:
                continue
            if card.d3_fact_id in seen_d3_facts:
                continue
            rule_code = card.d3_fact_id.removeprefix("d3:")
            flag_id = f"flag:d3:{rule_code}"
            # A rule flag with the same code already carries observed evidence; the prior card would duplicate it.
            if flag_id in seen_ids or rule_code.upper() in seen_rule_codes:
                continue
            severity: str = "critical" if card.tier == D3InsightTier.RISK_PRIOR and card.posterior >= 0.45 else "warning"
            if card.tier == D3InsightTier.ACOUSTIC_CHECK and (card.acoustic_db_a_margin or 0.0) < 0.0:
                severity = "critical"
            _append_flag(
                FlagView(
                    flag_id=flag_id,
                    visit_id=visit_state.visit_id,
                    reason=ReviewReason.D3_SUPPOSITION,
                    severity=severity,  # type: ignore[arg-type]
                    title=card.title,
                    detail=card.action_prompt,
                    item_id=card.linked_item_ids[0] if card.linked_item_ids else None,
                    d3_fact_id=card.d3_fact_id,
                    rule_code=rule_code,
                    status="open" if card.status == "active" else card.status,  # type: ignore[arg-type]
                    provenance=[
                        ProvenanceBadge(
                            source_type="d3_prior",
                            source_id=card.d3_fact_id,
                            label=f"D3 prior ({card.prior_source}, p={card.posterior:.0%})",
                            confidence=card.posterior,
                        )
                    ],
                    flywheel_provenance=card.flywheel_provenance,
                )
            )

        for photo_id in sorted(visit_state.analysis_failed_photos):
            _append_flag(
                FlagView(
                    flag_id=f"flag:analysis_failed:{photo_id}",
                    visit_id=visit_state.visit_id,
                    reason=ReviewReason.LOW_CONFIDENCE,
                    severity="warning",
                    title=f"Photo not analysed ({photo_id})",
                    detail="The AI photo step failed for this photo, so 'no finding' is not evidence. Check it by eye or upload it again.",
                    rule_code="PHOTO-NOT-ANALYSED",
                )
            )

        # Required photo slots still empty once capture has started (e.g. the HAK box).
        if blocks is not None and visit_state.photos:
            for block in blocks:
                if not block.visible:
                    continue
                for segment in block.segments:
                    if not segment.visible:
                        continue
                    for item in segment.items:
                        if item.item_type != "Image" or not item.visible:
                            continue
                        # Reonic marks the HAK photo optional, but grid registration needs it.
                        must_have = item.canonical_key == "pv_grid.service_connection_box_photo"
                        for part in item.parts:
                            if not ((part.required or must_have) and part.status == FieldStatus.MISSING):
                                continue
                            _append_flag(
                                FlagView(
                                    flag_id=f"flag:missing_photo:{item.item_id}:{part.part_id}",
                                    visit_id=visit_state.visit_id,
                                    reason=ReviewReason.MISSING_PHOTO,
                                    severity="warning",
                                    title=f"Missing photo: {item.title}",
                                    detail=f"Required photo '{part.label}' not captured yet. Ask the consultant or homeowner for it.",
                                    item_id=item.item_id,
                                    rule_code="MISSING-PHOTO",
                                )
                            )

        # Overlay persisted human dispositions.
        cards_by_id = {c.d3_fact_id: c for c in visit_state.d3_insights}
        for flag in merged:
            disp = visit_state.flag_dispositions.get(flag.flag_id)
            if disp is not None:
                flag.status = disp["status"]
                flag.resolved_by = disp.get("resolved_by")
                flag.resolved_at = disp.get("resolved_at")
                flag.resolution_note = disp.get("resolution_note")
                if disp.get("flywheel_provenance") is not None:
                    flag.flywheel_provenance = disp["flywheel_provenance"]
            elif flag.d3_fact_id and flag.d3_fact_id in cards_by_id:
                card = cards_by_id[flag.d3_fact_id]
                if card.flywheel_provenance is not None and flag.flywheel_provenance is None:
                    flag.flywheel_provenance = card.flywheel_provenance

        return merged

    def _compute_post_visit_action(
        self,
        flags: list[FlagView],
        blocks: list[BlockView],
    ) -> PostVisitAction:
        open_flags = [f for f in flags if f.status == "open"]
        if any(
            f.severity == "critical"
            and f.reason in {ReviewReason.HAZARD, ReviewReason.DOOR_CLOSED}
            for f in open_flags
        ):
            return PostVisitAction.REVISIT

        needs_human_total = sum(b.needs_human_count for b in blocks)
        missing_req_total = sum(b.missing_required_count for b in blocks)

        if open_flags or needs_human_total > 0:
            return PostVisitAction.PLANNER_REVIEW

        if missing_req_total > 0:
            # Check if missing required items are homeowner-collectable photos/fields.
            missing_items = [
                item
                for b in blocks
                for s in b.segments
                for item in s.items
                if item.origin == ItemOrigin.REONIC_TEMPLATE
                and item.visible
                and item.required
                and item.status == FieldStatus.MISSING
            ]
            if missing_items and all(
                i.item_type in {"Image", "Freetext", "Radio", "Checkbox"} for i in missing_items
            ):
                return PostVisitAction.HOMEOWNER_MAGIC_LINK
            return PostVisitAction.PLANNER_REVIEW

        return PostVisitAction.AUTO_APPROVE

    def _build_homeowner_followup_draft(
        self,
        visit_state: VisitState,
        blocks: list[BlockView],
    ) -> str | None:
        """Build a plain-text homeowner follow-up message listing missing slots/fields (zero Vonage)."""
        missing_photos: list[str] = []
        retake_photos: list[str] = []
        missing_fields: list[str] = []

        for block in blocks:
            if not block.visible:
                continue
            for segment in block.segments:
                if not segment.visible:
                    continue
                for item in segment.items:
                    if item.origin != ItemOrigin.REONIC_TEMPLATE or not item.visible:
                        continue
                    if item.item_type == "Image":
                        for part in item.parts:
                            if part.required and part.status == FieldStatus.MISSING:
                                missing_photos.append(f"{item.title} - {part.label}")
                            elif any(
                                r in {ReviewReason.DOOR_CLOSED, ReviewReason.RETAKE_RECOMMENDED}
                                for r in part.review_reasons
                            ):
                                retake_photos.append(f"{item.title} - {part.label}")
                    elif item.required and item.status == FieldStatus.MISSING and item.item_type != "Signature":
                        missing_fields.append(item.title)

        if not missing_photos and not retake_photos and not missing_fields:
            return None

        city_part = f" ({visit_state.intake.city})" if visit_state.intake.city else ""
        lines: list[str] = [
            f"Subject: Quick follow-up items for your site visit ({visit_state.intake.postal_code}{city_part})",
            "",
            "Hello,",
            "Thank you for taking the time for our site visit today. To finalize your technical offer without delay, could you please share the following missing details:",
            "",
        ]
        if retake_photos:
            lines.append("Photos needing a clearer retake (e.g., cabinet door open / glare-free):")
            for entry in retake_photos[:8]:
                lines.append(f"- {entry}")
            lines.append("")
        if missing_photos:
            lines.append("Missing required photos:")
            for entry in missing_photos[:10]:
                lines.append(f"- {entry}")
            lines.append("")
        if missing_fields:
            lines.append("Missing required information:")
            for entry in missing_fields[:10]:
                lines.append(f"- {entry}")
            lines.append("")
        lines.append("Thank you very much!")
        return "\n".join(lines)

    def build_checklist_y(self, visit_state: VisitState) -> ChecklistYView:
        """Project VisitState into a complete frozen ChecklistYView in exact Reonic display order."""
        compiled = visit_state.compiled
        attachments_by_part = self._collect_photo_attachments(visit_state)
        filled_parts = self._collect_filled_parts(visit_state, attachments_by_part)
        block_vis, segment_vis, item_vis = _evaluate_full_visibility(
            compiled.checklist, filled_parts
        )
        obs_by_photo = self._obs_by_photo(visit_state)
        latest_obs_by_slot = self._latest_obs_by_slot(visit_state)
        d3_injected_by_seg = self._build_d3_injected_items(visit_state)

        blocks: list[BlockView] = []
        total_fillable_and_sig = 0
        filled_total = 0
        needs_human_total = 0
        missing_required_total = 0

        for b_idx, block in enumerate(compiled.checklist.blocks):
            b_visible = block_vis.get(b_idx, True)
            segment_views: list[SegmentView] = []
            b_filled = 0
            b_required = 0
            b_needs_human = 0
            b_missing_req = 0

            for s_idx, segment in enumerate(block.segments):
                s_visible = segment_vis.get((b_idx, s_idx), b_visible)
                item_views: list[ItemView] = []
                s_filled = 0
                s_required = 0
                s_needs_human = 0
                s_missing_req = 0
                s_locked = False

                for item in segment.items:
                    meta = compiled.items_by_id[item.id]
                    i_visible = item_vis.get(item.id, s_visible)
                    iv = self._project_native_item(
                        visit_state,
                        item,
                        meta,
                        is_visible=i_visible,
                        attachments_by_part=attachments_by_part,
                        obs_by_photo=obs_by_photo,
                        latest_obs_by_slot=latest_obs_by_slot,
                    )
                    item_views.append(iv)

                    if iv.locks_segment and iv.status == FieldStatus.FILLED:
                        s_locked = True

                    if iv.visible and item.type not in DISPLAY_ONLY_TYPES:
                        total_fillable_and_sig += 1
                        if iv.required and iv.status != FieldStatus.NOT_APPLICABLE:
                            s_required += 1
                        if iv.status == FieldStatus.FILLED:
                            s_filled += 1
                        elif iv.status == FieldStatus.NEEDS_HUMAN:
                            s_needs_human += 1
                        elif iv.status == FieldStatus.MISSING and iv.required:
                            s_missing_req += 1

                # Inject unresolved / human-noted D3 inline checks in their matching segment.
                if s_visible:
                    for injected in d3_injected_by_seg.get((b_idx, s_idx), []):
                        item_views.append(injected)
                        if injected.status == FieldStatus.NEEDS_HUMAN:
                            s_needs_human += 1

                s_completed = (
                    s_visible
                    and s_missing_req == 0
                    and s_needs_human == 0
                    and (s_required > 0 or s_filled > 0)
                )
                segment_views.append(
                    SegmentView(
                        segment_index=s_idx,
                        name=segment.name,
                        text_color=segment.textColor,
                        background_color=segment.backgroundColor,
                        visible=s_visible,
                        completed=s_completed,
                        locked=s_locked,
                        filled_count=s_filled,
                        required_count=s_required,
                        needs_human_count=s_needs_human,
                        missing_required_count=s_missing_req,
                        items=item_views,
                    )
                )
                b_filled += s_filled
                b_required += s_required
                b_needs_human += s_needs_human
                b_missing_req += s_missing_req

            blocks.append(
                BlockView(
                    block_index=b_idx,
                    name=block.name,
                    text_color=block.textColor,
                    background_color=block.backgroundColor,
                    visible=b_visible,
                    filled_count=b_filled,
                    required_count=b_required,
                    needs_human_count=b_needs_human,
                    missing_required_count=b_missing_req,
                    segments=segment_views,
                )
            )
            filled_total += b_filled
            needs_human_total += b_needs_human
            missing_required_total += b_missing_req

        flags = self._collect_flags(visit_state, blocks)
        open_flags_count = sum(1 for f in flags if f.status == "open")
        post_visit_action = self._compute_post_visit_action(flags, blocks)
        followup_draft = self._build_homeowner_followup_draft(visit_state, blocks)
        canonical_facts: list[CanonicalFactView] = (
            visit_state.fact_store.to_canonical_fact_views()
            if visit_state.fact_store is not None
            else []
        )
        vnb_name = (
            visit_state.compiled_batch.vnb_name
            if visit_state.compiled_batch is not None
            else None
        )

        effective_submission_status: Any = visit_state.submission_status
        if effective_submission_status not in ("submitted", "exception"):
            has_activity = bool(
                visit_state.photos
                or visit_state.audio_assets
                or visit_state.manual_overrides
                or filled_total > 0
            )
            effective_submission_status = "in_progress" if has_activity else "not_started"

        display_title = (
            visit_state.intake.visit_label
            or visit_state.intake.street_address
            or f"Site Visit {visit_state.visit_id}"
        )

        summary = VisitSummaryView(
            visit_id=visit_state.visit_id,
            checklist_id=visit_state.checklist_id,
            postal_code=visit_state.intake.postal_code,
            city=visit_state.intake.city,
            title=display_title,
            street_address=visit_state.intake.street_address,
            homeowner_name=visit_state.intake.homeowner_name,
            scheduled_date=visit_state.intake.scheduled_date,
            scheduled_window=visit_state.intake.scheduled_window,
            job_description=visit_state.intake.job_description,
            is_current_visit=bool(getattr(visit_state.intake, "is_current_visit", False)),
            era_bucket=visit_state.intake.resolved_era_bucket,
            project_scope=list(visit_state.intake.project_scope),
            building_type=visit_state.intake.building_type,
            vnb_name=vnb_name,
            created_at=visit_state.created_at,
            updated_at=visit_state.updated_at,
            total_items=total_fillable_and_sig,
            filled_items=filled_total,
            needs_human_items=needs_human_total,
            missing_required_items=missing_required_total,
            open_flags_count=open_flags_count,
            photo_count=len(visit_state.photos),
            audio_count=len(visit_state.audio_assets),
            submission_status=effective_submission_status,
            submitted_at=visit_state.submitted_at,
            post_visit_action=post_visit_action,
            sync_state=SyncState.SYNCED,
        )

        return ChecklistYView(
            visit_id=visit_state.visit_id,
            checklist_id=visit_state.checklist_id,
            checklist_type=compiled.checklist.type,
            visit_revision=visit_state.visit_revision,
            intake=visit_state.intake,
            blocks=blocks,
            canonical_facts=canonical_facts,
            flags=flags,
            d3_insights=[c.model_copy(deep=True) for c in visit_state.d3_insights],
            compiled_batch=visit_state.compiled_batch,
            pipeline_traces=list(visit_state.pipeline_traces),
            post_visit_action=post_visit_action,
            homeowner_followup_draft=followup_draft,
            summary=summary,
        )

    def build_copilot_feed(
        self,
        visit_state: VisitState,
        checklist_y: ChecklistYView,
    ) -> CopilotFeedView:
        """Build ranked CopilotFeedView with <= 18 word TTS prompts and full 18-slot coverage."""
        compiled = visit_state.compiled

        # Index projected items and parts for O(1) lookup.
        items_by_id: dict[str, ItemView] = {}
        parts_by_pair: dict[tuple[str, str], PartStateView] = {}
        for block in checklist_y.blocks:
            for segment in block.segments:
                for item in segment.items:
                    items_by_id[item.item_id] = item
                    for part in item.parts:
                        parts_by_pair[(item.item_id, part.part_id)] = part

        # 1. Conflicts from CanonicalFactStore.
        conflicts: list[ConflictCard] = []
        if visit_state.fact_store is not None:
            for rec in visit_state.fact_store.get_conflicts():
                linked_id = rec.linked_item_ids[0] if rec.linked_item_ids else rec.canonical_key
                meta = compiled.items_by_id.get(linked_id)
                title = meta.title if meta is not None else rec.canonical_key
                if rec.post_edit_conflict:
                    existing_val = rec.human_pinned_value
                    incoming_cand = next(
                        (
                            c
                            for c in reversed(rec.candidates)
                            if c.source_type != "human_edit" and c.fact_id in rec.conflict_fact_ids
                        ),
                        rec.candidates[-1] if rec.candidates else None,
                    )
                    incoming_val = incoming_cand.value if incoming_cand is not None else None
                    reason = ReviewReason.POST_EDIT_EVIDENCE_CONFLICT
                else:
                    active = rec.active_candidates()
                    existing_val = rec.resolved_value
                    challenger = next(
                        (
                            c
                            for c in active
                            if c.fact_id != rec.resolved_fact_id
                            and c.fact_id in rec.conflict_fact_ids
                        ),
                        None,
                    )
                    incoming_val = challenger.value if challenger is not None else None
                    reason = ReviewReason.CONFLICT

                conflicts.append(
                    ConflictCard(
                        conflict_id=f"conflict:{rec.canonical_key}",
                        canonical_key=rec.canonical_key,
                        item_id=linked_id,
                        title=title,
                        existing_value=existing_val,
                        incoming_value=incoming_val,
                        reason=reason,
                        provenance=rec.provenance,
                    )
                )

        # 2. Full photo coverage across all compiled ImagePart slots (18 in Reonic h360Offer).
        photo_coverage: list[PhotoSlotCoverage] = []
        for slot in compiled.image_slots:
            pv = parts_by_pair.get((slot.item_id, slot.part_id))
            captured_count = len(pv.attachment_ids) if pv is not None else 0
            slot_status = pv.status if pv is not None else FieldStatus.MISSING
            retake = bool(
                pv is not None
                and any(
                    r in {ReviewReason.RETAKE_RECOMMENDED, ReviewReason.DOOR_CLOSED}
                    for r in pv.review_reasons
                )
            )
            photo_coverage.append(
                PhotoSlotCoverage(
                    item_id=slot.item_id,
                    part_id=slot.part_id,
                    slot_title=slot.part_title or slot.item_title,
                    required=slot.required,
                    captured_count=captured_count,
                    max_attachments=slot.max_attachments,
                    status=slot_status,
                    retake_recommended=retake,
                )
            )

        # 3. Ranked next_actions (priority 1..5, concise <= 18 words, speak_aloud=True for top field actions).
        actions: list[CopilotNextAction] = []
        seen_action_ids: set[str] = set()

        def _add_action(action: CopilotNextAction) -> None:
            if action.action_id in seen_action_ids:
                return
            seen_action_ids.add(action.action_id)
            actions.append(action)

        # Priority 1: Hazards & conflicts.
        for flag in checklist_y.flags:
            if flag.status != "open":
                continue
            if flag.reason == ReviewReason.HAZARD:
                _add_action(
                    CopilotNextAction(
                        action_id=f"p1:hazard:{flag.flag_id}",
                        priority=1,
                        kind="inspect_hazard",
                        prompt=_concise_prompt(
                            f"Safety check: {flag.title}. Verify on site immediately."
                        ),
                        target_item_id=flag.item_id,
                        target_part_id=flag.part_id,
                        rule_code=flag.rule_code,
                        speak_aloud=True,
                    )
                )
            elif flag.reason in {ReviewReason.CONFLICT, ReviewReason.POST_EDIT_EVIDENCE_CONFLICT}:
                _add_action(
                    CopilotNextAction(
                        action_id=f"p1:conflict:{flag.flag_id}",
                        priority=1,
                        kind="resolve_conflict",
                        prompt=_concise_prompt(
                            f"Resolve conflict on {flag.title} with homeowner."
                        ),
                        target_item_id=flag.item_id,
                        target_part_id=flag.part_id,
                        rule_code=flag.rule_code,
                        speak_aloud=True,
                    )
                )

        for conflict in conflicts:
            _add_action(
                CopilotNextAction(
                    action_id=f"p1:{conflict.conflict_id}",
                    priority=1,
                    kind="resolve_conflict",
                    prompt=_concise_prompt(
                        f"Confirm {conflict.title}: {conflict.existing_value} vs {conflict.incoming_value}."
                    ),
                    target_item_id=conflict.item_id,
                    speak_aloud=True,
                )
            )

        # Priority 2: Door-closed / retake photo.
        for flag in checklist_y.flags:
            if flag.status != "open":
                continue
            if flag.reason == ReviewReason.DOOR_CLOSED:
                _add_action(
                    CopilotNextAction(
                        action_id=f"p2:door:{flag.flag_id}",
                        priority=2,
                        kind="retake_photo",
                        prompt=_concise_prompt(
                            "Cabinet door is closed. Open it and retake a clear photo."
                        ),
                        target_item_id=flag.item_id,
                        target_part_id=flag.part_id,
                        rule_code=flag.rule_code,
                        speak_aloud=True,
                    )
                )
            elif flag.reason == ReviewReason.RETAKE_RECOMMENDED:
                _add_action(
                    CopilotNextAction(
                        action_id=f"p2:retake:{flag.flag_id}",
                        priority=2,
                        kind="retake_photo",
                        prompt=_concise_prompt(
                            f"Retake clearer photo for {flag.title}."
                        ),
                        target_item_id=flag.item_id,
                        target_part_id=flag.part_id,
                        rule_code=flag.rule_code,
                        speak_aloud=True,
                    )
                )

        for cov in photo_coverage:
            if cov.retake_recommended:
                _add_action(
                    CopilotNextAction(
                        action_id=f"p2:slot_retake:{cov.part_id}",
                        priority=2,
                        kind="retake_photo",
                        prompt=_concise_prompt(
                            f"Retake photo for {cov.slot_title} without glare or obstructions."
                        ),
                        target_item_id=cov.item_id,
                        target_part_id=cov.part_id,
                        speak_aloud=True,
                    )
                )

        # Priority 3: Missing required photo slots.
        for cov in photo_coverage:
            if cov.required and cov.status == FieldStatus.MISSING:
                _add_action(
                    CopilotNextAction(
                        action_id=f"p3:photo:{cov.part_id}",
                        priority=3,
                        kind="capture_photo",
                        prompt=_concise_prompt(f"Take required photo: {cov.slot_title}."),
                        target_item_id=cov.item_id,
                        target_part_id=cov.part_id,
                        speak_aloud=True,
                    )
                )

        # Priority 4: Missing required fields & active D3 checks.
        for card in checklist_y.d3_insights:
            if card.status != "active":
                continue
            if card.tier in {D3InsightTier.SUPPOSITION_CHECK, D3InsightTier.ACOUSTIC_CHECK}:
                _add_action(
                    CopilotNextAction(
                        action_id=f"p4:d3:{card.d3_fact_id}",
                        priority=4,
                        kind="ask_question",
                        prompt=_concise_prompt(f"Verify regional risk: {card.title}."),
                        target_item_id=card.linked_item_ids[0] if card.linked_item_ids else None,
                        rule_code=card.d3_fact_id.removeprefix("d3:"),
                        speak_aloud=True,
                    )
                )

        for block in checklist_y.blocks:
            if not block.visible:
                continue
            for segment in block.segments:
                if not segment.visible:
                    continue
                for item in segment.items:
                    if item.origin != ItemOrigin.REONIC_TEMPLATE or not item.visible:
                        continue
                    if item.item_type in {"Radio", "Checkbox", "Freetext"} and item.required and item.status == FieldStatus.MISSING:
                        _add_action(
                            CopilotNextAction(
                                action_id=f"p4:field:{item.item_id}",
                                priority=4,
                                kind="ask_question",
                                prompt=_concise_prompt(f"Ask homeowner: {item.title}?"),
                                target_item_id=item.item_id,
                                speak_aloud=True,
                            )
                        )

        # Priority 5: Unsigned required signatures.
        for block in checklist_y.blocks:
            if not block.visible:
                continue
            for segment in block.segments:
                if not segment.visible:
                    continue
                for item in segment.items:
                    if item.item_type == "Signature" and item.visible and item.status != FieldStatus.FILLED and item.status != FieldStatus.NOT_APPLICABLE:
                        _add_action(
                            CopilotNextAction(
                                action_id=f"p5:sig:{item.item_id}",
                                priority=5,
                                kind="collect_signature",
                                prompt=_concise_prompt(
                                    f"Collect {item.signing_person_type or 'required'} signature for {segment.name}."
                                ),
                                target_item_id=item.item_id,
                                speak_aloud=False,
                            )
                        )

        actions.sort(key=lambda a: (a.priority, a.action_id))
        actions = actions[:15]

        # Completion ratio based on visible required native items (or fillable if 0 required).
        required_total = sum(b.required_count for b in checklist_y.blocks)
        if required_total > 0:
            filled_required = sum(
                1
                for b in checklist_y.blocks
                for s in b.segments
                for i in s.items
                if i.origin == ItemOrigin.REONIC_TEMPLATE
                and i.visible
                and i.required
                and i.status == FieldStatus.FILLED
            )
            completion_ratio = round(min(1.0, filled_required / required_total), 4)
        else:
            total_vis = checklist_y.summary.total_items
            completion_ratio = (
                round(min(1.0, checklist_y.summary.filled_items / total_vis), 4)
                if total_vis > 0
                else 0.0
            )

        active_d3 = [c for c in checklist_y.d3_insights if c.status == "active"]
        return CopilotFeedView(
            visit_id=visit_state.visit_id,
            visit_revision=checklist_y.visit_revision,
            audio_owner=AudioOwner.SILENT_CARDS,
            next_actions=actions,
            conflicts=conflicts,
            photo_coverage=photo_coverage,
            active_d3_insights=active_d3,
            completion_ratio=completion_ratio,
        )

    def build_reonic_strict_export(
        self,
        visit_state: VisitState,
        checklist_y: ChecklistYView,
    ) -> ReonicStrictExport:
        """Emit a zero-leakage ReonicStrictExport containing verbatim Checklist X UUIDs only.

        Invariants enforced:
        - Every key in ``answers`` is a verbatim UUID in ``visit_state.compiled.items_by_id``.
        - ZERO ``d3:*`` keys or unverified D3 priors ever leak into the export.
        - Verified human notes on ``d3_injected`` items (or confirmed D3 flags with notes)
          are rolled cleanly into the nearest native Reonic ``Freetext`` item.
        - ``Signature`` items are only marked ``signed=True`` after explicit human sign-off.
        """
        compiled = visit_state.compiled
        native_items_by_id: dict[str, ItemView] = {}
        segment_freetext_ids: dict[tuple[int, int], list[str]] = {}
        block_freetext_ids: dict[int, list[str]] = {}
        all_freetext_ids: list[str] = []

        # Collect verified D3 notes per segment to roll up into nearest native Freetext item.
        verified_d3_notes_by_seg: dict[tuple[int, int], list[str]] = {}

        for b_idx, block in enumerate(checklist_y.blocks):
            for s_idx, segment in enumerate(block.segments):
                for item in segment.items:
                    if item.origin == ItemOrigin.D3_INJECTED:
                        # ONLY roll up when explicitly verified by a human!
                        if item.locked_by_user and item.text_value and item.text_value.strip():
                            clean_title = item.title.removeprefix("[D3 Check]").strip()
                            verified_d3_notes_by_seg.setdefault((b_idx, s_idx), []).append(
                                f"[Verified {clean_title}] {item.text_value.strip()}"
                            )
                        continue

                    if item.item_id not in compiled.items_by_id:
                        continue
                    native_items_by_id[item.item_id] = item
                    if (
                        item.item_type == "Freetext"
                        and item.visible
                        and item.status != FieldStatus.HIDDEN
                        and _is_generic_note_freetext(item)
                    ):
                        segment_freetext_ids.setdefault((b_idx, s_idx), []).append(item.item_id)
                        block_freetext_ids.setdefault(b_idx, []).append(item.item_id)
                        all_freetext_ids.append(item.item_id)

        # Also roll up confirmed D3 flags that carry an explicit human resolution_note.
        for flag in checklist_y.flags:
            if (
                flag.d3_fact_id
                and flag.status == "confirmed"
                and flag.resolved_by
                and flag.resolution_note
                and flag.resolution_note.strip()
            ):
                target_seg = (0, 0)
                if flag.item_id and flag.item_id in compiled.items_by_id:
                    meta = compiled.items_by_id[flag.item_id]
                    target_seg = (meta.block_index, meta.segment_index)
                note_entry = f"[Verified {flag.rule_code or flag.title}] {flag.resolution_note.strip()}"
                bucket = verified_d3_notes_by_seg.setdefault(target_seg, [])
                if note_entry not in bucket:
                    bucket.append(note_entry)

        # Map rolled-up verified notes onto the nearest native FreetextItem UUID.
        extra_text_by_freetext_id: dict[str, list[str]] = {}
        for (b_idx, s_idx), notes in verified_d3_notes_by_seg.items():
            target_ft_id: str | None = None
            seg_fts = segment_freetext_ids.get((b_idx, s_idx))
            if seg_fts:
                target_ft_id = seg_fts[-1]
            elif block_freetext_ids.get(b_idx):
                target_ft_id = block_freetext_ids[b_idx][-1]
            elif all_freetext_ids:
                target_ft_id = all_freetext_ids[-1]
            if target_ft_id is not None:
                extra_text_by_freetext_id.setdefault(target_ft_id, []).extend(notes)

        answers: dict[str, ReonicExportAnswer] = {}
        for block in compiled.checklist.blocks:
            for segment in block.segments:
                for raw_item in segment.items:
                    if raw_item.type in DISPLAY_ONLY_TYPES:
                        continue
                    iv = native_items_by_id.get(raw_item.id)
                    if iv is None:
                        continue
                    meta = compiled.items_by_id[raw_item.id]
                    valid_part_ids = {p.part_id for p in meta.parts}
                    grounded = _has_non_d3_evidence(iv.provenance) or iv.locked_by_user
                    is_visible = iv.visible and iv.status != FieldStatus.HIDDEN
                    is_na = is_visible and iv.status == FieldStatus.NOT_APPLICABLE
                    safety_locked = bool(
                        visit_state.rules_result is not None
                        and raw_item.id in visit_state.rules_result.safety_locked_item_ids
                    )
                    has_forbidden_reason = any(
                        r in _EXPORT_FORBIDDEN_REASONS for r in iv.review_reasons
                    )
                    rec = (
                        visit_state.fact_store.get_record(meta.canonical_key)
                        if visit_state.fact_store is not None
                        else None
                    )
                    # Allow export for FILLED items, or for grounded resolved records that only
                    # triggered LOW_CONFIDENCE (e.g. client vision confidence capped at 0.60)
                    # with zero conflicts, hazards, door-closed, retake, or safety locks.
                    is_exportable = is_visible and not safety_locked and not has_forbidden_reason and (
                        iv.status == FieldStatus.FILLED
                        or (
                            iv.status == FieldStatus.NEEDS_HUMAN
                            and iv.review_reasons == [ReviewReason.LOW_CONFIDENCE]
                            and rec is not None
                            and rec.status == "resolved"
                            and not rec.post_edit_conflict
                            and not rec.not_applicable
                        )
                    )
                    is_filled = is_visible and iv.status == FieldStatus.FILLED

                    if isinstance(raw_item, RadioItem):
                        sel = (
                            iv.selected_part_id
                            if (
                                is_exportable
                                and grounded
                                and not is_na
                                and iv.selected_part_id in valid_part_ids
                            )
                            else None
                        )
                        answers[raw_item.id] = ReonicRadioAnswer(
                            selectedPartId=sel,
                            notApplicable=is_na,
                        )

                    elif isinstance(raw_item, FreetextItem):
                        base_text = (
                            iv.text_value
                            if (is_exportable and grounded and not is_na and iv.text_value not in (None, ""))
                            else None
                        )
                        extra_notes = (
                            extra_text_by_freetext_id.get(raw_item.id, [])
                            if is_visible
                            else []
                        )
                        if extra_notes:
                            combined = "\n".join(
                                [base_text, *extra_notes] if base_text else extra_notes
                            )
                        else:
                            combined = base_text
                        answers[raw_item.id] = ReonicFreetextAnswer(
                            text=combined,
                            notApplicable=is_na and not extra_notes,
                        )

                    elif isinstance(raw_item, CheckboxItem):
                        part_answers: dict[str, ReonicCheckboxPartAnswer] = {}
                        iv_parts = {p.part_id: p for p in iv.parts}
                        item_blocked = any(r in _BLOCKING_REASONS for r in iv.review_reasons)
                        for part in raw_item.parts:
                            pv = iv_parts.get(part.id)
                            p_na = is_visible and (
                                is_na or (pv is not None and pv.status == FieldStatus.NOT_APPLICABLE)
                            )
                            p_grounded = pv is not None and (
                                _has_non_d3_evidence(pv.provenance) or iv.locked_by_user
                            )
                            checked = bool(
                                is_visible
                                and not item_blocked
                                and pv is not None
                                and pv.status == FieldStatus.FILLED
                                and pv.checked is True
                                and p_grounded
                                and not p_na
                            )
                            part_answers[part.id] = ReonicCheckboxPartAnswer(
                                checked=checked,
                                notApplicable=p_na,
                            )
                        answers[raw_item.id] = ReonicCheckboxAnswer(parts=part_answers)

                    elif isinstance(raw_item, ImageItem):
                        img_parts: dict[str, ReonicImagePartAnswer] = {}
                        iv_parts = {p.part_id: p for p in iv.parts}
                        for part in raw_item.parts:
                            pv = iv_parts.get(part.id)
                            p_na = is_visible and (
                                is_na or (pv is not None and pv.status == FieldStatus.NOT_APPLICABLE)
                            )
                            att_ids = (
                                list(pv.attachment_ids[: part.maxAttachments])
                                if (
                                    is_visible
                                    and pv is not None
                                    and pv.status == FieldStatus.FILLED
                                    and not p_na
                                )
                                else []
                            )
                            img_parts[part.id] = ReonicImagePartAnswer(
                                attachmentIds=att_ids,
                                notApplicable=p_na,
                            )
                        answers[raw_item.id] = ReonicImageAnswer(parts=img_parts)

                    elif isinstance(raw_item, SignatureItem):
                        is_signed = bool(
                            is_filled and iv.locked_by_user
                        )
                        answers[raw_item.id] = ReonicSignatureAnswer(
                            signed=is_signed,
                            signerName=iv.text_value if is_signed else None,
                        )

        return ReonicStrictExport(
            checklistType=compiled.checklist.type,
            templateName=compiled.checklist.name,
            answers=answers,
        )

    def build_readiness_report(
        self,
        visit_state: VisitState,
        checklist_y: ChecklistYView,
    ) -> VisitReadinessReport:
        """Compute authoritative pre-departure readiness check for iOS and Backoffice."""
        blocking: list[ReadinessIssue] = []
        warnings: list[ReadinessIssue] = []
        seen_ids: set[str] = set()
        flagged_missing_parts: set[str] = set()

        def _add(issue: ReadinessIssue) -> None:
            if issue.issue_id in seen_ids:
                return
            seen_ids.add(issue.issue_id)
            if issue.blocking:
                blocking.append(issue)
            else:
                warnings.append(issue)

        pending_photos = len(visit_state.deferred_photo_ids)
        if pending_photos > 0:
            _add(
                ReadinessIssue(
                    issue_id="pending:photo-analysis",
                    severity="warning",
                    category="photo_quality",
                    title=f"{pending_photos} photo(s) pending vision analysis",
                    detail="Run backend processing before leaving so Gemini vision can verify all uploaded photos.",
                    blocking=True,
                )
            )

        open_conflicts = 0
        open_critical_flags = 0

        for flag in checklist_y.flags:
            if flag.status != "open":
                continue
            if flag.severity == "critical":
                open_critical_flags += 1
            if flag.reason in {ReviewReason.CONFLICT, ReviewReason.POST_EDIT_EVIDENCE_CONFLICT}:
                open_conflicts += 1
                _add(
                    ReadinessIssue(
                        issue_id=f"flag:{flag.flag_id}",
                        severity="critical",
                        category="conflict",
                        title=flag.title,
                        detail=flag.detail,
                        item_id=flag.item_id,
                        part_id=flag.part_id,
                        flag_id=flag.flag_id,
                        blocking=True,
                    )
                )
            elif flag.reason == ReviewReason.HAZARD:
                _add(
                    ReadinessIssue(
                        issue_id=f"flag:{flag.flag_id}",
                        severity=flag.severity,
                        category="hazard",
                        title=flag.title,
                        detail=flag.detail,
                        item_id=flag.item_id,
                        part_id=flag.part_id,
                        flag_id=flag.flag_id,
                        blocking=(flag.severity == "critical"),
                    )
                )
            elif flag.reason in {ReviewReason.DOOR_CLOSED, ReviewReason.RETAKE_RECOMMENDED}:
                _add(
                    ReadinessIssue(
                        issue_id=f"flag:{flag.flag_id}",
                        severity=flag.severity,
                        category="photo_quality",
                        title=flag.title,
                        detail=flag.detail,
                        item_id=flag.item_id,
                        part_id=flag.part_id,
                        flag_id=flag.flag_id,
                        blocking=True,
                    )
                )
            elif flag.reason == ReviewReason.MISSING_PHOTO or (
                flag.rule_code and "MISSING-PHOTO" in flag.rule_code
            ):
                if flag.part_id:
                    flagged_missing_parts.add(flag.part_id)
                _add(
                    ReadinessIssue(
                        issue_id=f"flag:{flag.flag_id}",
                        severity=flag.severity,
                        category="missing_photo",
                        title=flag.title,
                        detail=flag.detail,
                        item_id=flag.item_id,
                        part_id=flag.part_id,
                        flag_id=flag.flag_id,
                        blocking=True,
                    )
                )
            else:
                _add(
                    ReadinessIssue(
                        issue_id=f"flag:{flag.flag_id}",
                        severity=flag.severity,
                        category="needs_review",
                        title=flag.title,
                        detail=flag.detail,
                        item_id=flag.item_id,
                        part_id=flag.part_id,
                        flag_id=flag.flag_id,
                        blocking=False,
                    )
                )

        missing_required_photos = 0
        missing_required_non_sig = 0
        for block in checklist_y.blocks:
            if not block.visible:
                continue
            for seg in block.segments:
                if not seg.visible:
                    continue
                for item in seg.items:
                    if not item.visible or item.item_type in DISPLAY_ONLY_TYPES:
                        continue
                    if item.item_type == "Image":
                        for part in item.parts:
                            if (
                                part.required
                                and part.status == FieldStatus.MISSING
                                and not part.attachment_ids
                            ):
                                missing_required_photos += 1
                                if part.part_id not in flagged_missing_parts:
                                    _add(
                                        ReadinessIssue(
                                            issue_id=f"missing-photo:{part.part_id}",
                                            severity="warning",
                                            category="missing_photo",
                                            title=f"Missing photo: {part.label}",
                                            detail=f"Take a clear photo for '{part.label}' before leaving the site.",
                                            item_id=item.item_id,
                                            part_id=part.part_id,
                                            blocking=True,
                                        )
                                    )
                    elif item.item_type == "Signature":
                        if item.required and item.status != FieldStatus.FILLED:
                            _add(
                                ReadinessIssue(
                                    issue_id=f"signature:{item.item_id}",
                                    severity="info",
                                    category="needs_review",
                                    title=f"Signature pending: {item.title}",
                                    detail="Collect signature before final handover.",
                                    item_id=item.item_id,
                                    blocking=False,
                                )
                            )
                    elif item.required and item.status == FieldStatus.MISSING:
                        missing_required_non_sig += 1
                        _add(
                            ReadinessIssue(
                                issue_id=f"missing-field:{item.item_id}",
                                severity="warning",
                                category="missing_field",
                                title=f"Missing answer: {item.title}",
                                detail=f"Fill in '{item.title}' or record a voice note covering this detail.",
                                item_id=item.item_id,
                                blocking=True,
                            )
                        )
                    elif item.status == FieldStatus.NEEDS_HUMAN and not any(
                        i.item_id == item.item_id for i in blocking
                    ):
                        _add(
                            ReadinessIssue(
                                issue_id=f"review:{item.item_id}",
                                severity="info",
                                category="needs_review",
                                title=f"Confirm: {item.title}",
                                detail="AI proposed a value or detected uncertainty. Quick confirmation recommended.",
                                item_id=item.item_id,
                                blocking=False,
                            )
                        )

        is_ready = len(blocking) == 0
        if is_ready:
            rec_action: Any = "ready_to_submit"
            summary_msg = "Checklist is verified and ready to submit."
        elif open_conflicts > 0:
            rec_action = "resolve_conflicts"
            summary_msg = f"{open_conflicts} conflict(s) need confirmation before leaving."
        elif open_critical_flags > 0:
            rec_action = "review_hazards"
            summary_msg = f"{open_critical_flags} safety hazard(s) require on-site verification."
        elif missing_required_photos > 0 or pending_photos > 0:
            rec_action = "capture_missing_photos"
            summary_msg = f"{missing_required_photos} required photo(s) still missing."
        else:
            rec_action = "complete_required_fields"
            summary_msg = f"{missing_required_non_sig} required checklist field(s) still missing."

        total_items = checklist_y.summary.total_items
        filled_items = checklist_y.summary.filled_items
        completion_pct = round((filled_items / total_items) * 100.0, 1) if total_items > 0 else 0.0

        return VisitReadinessReport(
            visit_id=visit_state.visit_id,
            visit_revision=visit_state.visit_revision,
            is_ready_to_leave=is_ready,
            recommended_action=rec_action,
            summary_message=summary_msg,
            completion_pct=completion_pct,
            total_items=total_items,
            filled_items=filled_items,
            missing_required_items=checklist_y.summary.missing_required_items,
            missing_required_photos=missing_required_photos,
            open_conflicts=open_conflicts,
            open_critical_flags=open_critical_flags,
            pending_photo_analysis=pending_photos,
            blocking_issues=blocking,
            warnings=warnings,
            submission_status=checklist_y.summary.submission_status,
        )
