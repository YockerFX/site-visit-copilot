"""Translation between the iOS app's wire contract and the pipeline.

Pure functions: no I/O, no locks. The orchestrator calls them and owns the state changes.
Logs carry ids and counts only, never values or transcript text.
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass, field
from typing import Any

from app.contracts.app_ios import (
    AppSyncBatch,
    FollowUpOut,
    PacketFormOut,
    PacketSlotOut,
    PacketZoneOut,
    SyncAnswerIn,
    SyncDraftFactIn,
    VisitPacketOut,
)
from app.contracts.common import FieldStatus, ItemOrigin, ReviewReason
from app.contracts.d2_ingest import (
    CopilotFeedView,
    D2EventEnvelope,
    TranscriptChunkPayload,
    TranscriptSegmentIn,
)
from app.contracts.ui_views import ChecklistYView
from app.forms import load_fact_keys, load_form
from app.pipeline import ai_layer_bridge as bridge
from app.pipeline.facts import ON_DEVICE_SOURCE_PREFIX, FactCandidate
from app.vocab import parse_value

log = logging.getLogger("app_contract")

MAX_FOLLOWUPS = 5
ANSWER_CONFIDENCE = 0.9
DRAFT_CONFIDENCE_CAP = 0.35
_TRANSCRIPT_SEGMENT_CHARS = 1800
_SAFE_PART = re.compile(r"[^A-Za-z0-9._-]+")

# English titles for the capture slots of app/forms/standard_v1.json (the form itself is German).
SLOT_TITLES: dict[str, str] = {
    "house_front": "House front",
    "building_year": "Year of construction",
    "building_listed": "Listed building",
    "roof_overview_1": "Roof overview 1",
    "roof_overview_2": "Roof overview 2",
    "roof_covering_closeup": "Roof covering close-up",
    "roof_edge_closeup": "Roof edge close-up",
    "roof_existing_systems": "Existing roof systems",
    "access_scaffolding_photo": "Scaffolding access",
    "hak_photo": "House connection box",
    "main_fuse_label": "Main fuse label",
    "meter_cabinet_open": "Meter cabinet, open",
    "meter_closeup": "Meter close-up",
    "meter_cabinet_interior": "Meter cabinet interior",
    "meter_free_space": "Free meter places",
    "basement_stairs_width": "Basement stairs width",
    "heater_photo": "Heating system",
    "heater_nameplate": "Heater nameplate",
    "hot_water_type": "Hot water supply",
    "hot_water_tank_photo": "Hot water tank",
    "hp_spot_photo": "Heat pump spot",
    "hp_neighbour_distance": "Distance to neighbour",
    "customer_owner": "Ownership",
    "customer_timeline": "Timeline",
    "customer_consumption": "Annual consumption",
    "customer_wants": "Wallbox or electric car",
}

# EquipmentCategory raw values of the app (Models/AuditModels.swift) per photo slot.
SLOT_CATEGORY: dict[str, str] = {
    "house_front": "other",
    "roof_overview_1": "roof",
    "roof_overview_2": "roof",
    "roof_covering_closeup": "roof_closeup",
    "roof_edge_closeup": "roof_closeup",
    "access_scaffolding_photo": "other",
    "hak_photo": "house_connection_box",
    "main_fuse_label": "main_fuse_label",
    "meter_cabinet_open": "meter_cabinet",
    "meter_closeup": "meter_cabinet",
    "meter_cabinet_interior": "meter_cabinet",
    "heater_photo": "heating_system",
    "heater_nameplate": "heater_nameplate",
    "hot_water_tank_photo": "heating_system",
    "hp_spot_photo": "outdoor_unit",
}

_HEAT_PUMP_ONLY_ZONES = frozenset({"z5_heat_pump_outdoor"})
VALID_JOB_TYPES = ("pv", "heat_pump", "battery", "wallbox")


def _form_slots() -> dict[str, dict[str, Any]]:
    return {s["id"]: s for z in load_form()["zones"] for s in z["slots"]}


def is_photo_slot(slot_id: str) -> bool:
    return _form_slots().get(slot_id, {}).get("kind") == "photo"


def slot_title(slot_id: str) -> str:
    return SLOT_TITLES.get(slot_id, slot_id.replace("_", " ").capitalize())


def _zone_of_slot() -> dict[str, str]:
    return {s["id"]: z["id"] for z in load_form()["zones"] for s in z["slots"]}


# ---------------------------------------------------------------------------
# Packet
# ---------------------------------------------------------------------------


def build_packet(
    *,
    visit_id: str,
    checklist_id: str | None,
    template_name: str | None,
    job_types: list[str],
) -> VisitPacketOut:
    """Capture form for the phone, built from the standard form."""
    include_heat_pump = "heat_pump" in job_types
    zones: list[PacketZoneOut] = []
    for zone in load_form()["zones"]:
        if zone["id"] in _HEAT_PUMP_ONLY_ZONES and not include_heat_pump:
            continue
        slots = [
            PacketSlotOut(
                id=s["id"],
                title=SLOT_TITLES.get(s["id"], s["id"].replace("_", " ").capitalize()),
                prompt=s.get("prompt_en") or s.get("prompt_de"),
                hint=s.get("hint_en") or s.get("hint_de"),
                kind=s["kind"],
                required=bool(s["required"]),
                target_category=SLOT_CATEGORY.get(s["id"]) if s["kind"] == "photo" else None,
                fact_keys=list(s["fact_keys"]),
                choices=list(s.get("choices_en") or s.get("choices") or []),
                unit=s.get("unit"),
            )
            for s in zone["slots"]
        ]
        zones.append(
            PacketZoneOut(id=zone["id"], title=zone.get("title_en") or zone["title_de"], order=int(zone["order"]), slots=slots)
        )
    return VisitPacketOut(
        visit_id=visit_id,
        checklist_id=checklist_id,
        template_name=template_name,
        job_types=job_types,
        form=PacketFormOut(zones=zones),
    )


# ---------------------------------------------------------------------------
# Sync: answers, draft facts, transcripts
# ---------------------------------------------------------------------------


def _choice_for(slot: dict[str, Any], value: Any) -> str | None:
    """Canonical (form) choice for an answer; the app sends the English label, older clients German."""
    choices = list(slot.get("choices") or [])
    english = list(slot.get("choices_en") or [])
    if isinstance(value, str) and len(english) == len(choices):
        lowered_en = value.strip().lower()
        for en, canonical in zip(english, choices, strict=True):
            if en.lower() == lowered_en:
                return canonical
    if isinstance(value, bool):
        wanted = ("ja", "yes") if value else ("nein", "no")
        return next((c for c in choices if c.lower() in wanted), None)
    if isinstance(value, str):
        stripped = value.strip()
        if stripped in choices:
            return stripped
        lowered = stripped.lower()
        return next((c for c in choices if c.lower() == lowered), None)
    return None


def _answer_facts(slot_id: str, slot: dict[str, Any], value: Any) -> list[tuple[str, Any]] | None:
    """Our fact keys and values for one answer, or None when the answer is not usable."""
    catalog = load_fact_keys()
    kind = slot["kind"]
    if kind == "choice":
        choice = _choice_for(slot, value)
        if choice is None:
            return None
        return list((catalog["choice_map"].get(slot_id, {}).get(choice) or {}).items())
    if kind == "number":
        number = value if isinstance(value, (int, float)) and not isinstance(value, bool) else None
        if number is None and isinstance(value, str):
            try:
                number = float(value.strip().replace(",", "."))
            except ValueError:
                return None
        if number is None or not math.isfinite(number):
            return None
        key = slot["fact_keys"][0]
        ok, parsed = parse_value(catalog["keys"][key], None, float(number))
        return [(key, parsed)] if ok else None
    return None  # photo slots take no typed answer


@dataclass
class AnswerResult:
    candidates: list[FactCandidate] = field(default_factory=list)
    ignored_client_ids: list[str] = field(default_factory=list)


def answer_candidates(answers: list[SyncAnswerIn]) -> AnswerResult:
    """Consultant answers as candidates. Rank: below cloud photo for physical keys, never pinned."""
    slots = _form_slots()
    result = AnswerResult()
    for ans in answers:
        slot = slots.get(ans.slot_id)
        facts = _answer_facts(ans.slot_id, slot, ans.value) if slot is not None else None
        if facts is None:
            result.ignored_client_ids.append(ans.client_id)
            continue
        for key, value in facts:
            for canonical_key, canonical_value in bridge.translate(key, value):
                result.candidates.append(
                    FactCandidate(
                        fact_id=f"app:ans:{ans.slot_id}:{canonical_key}",
                        canonical_key=canonical_key,
                        value=canonical_value,
                        source_type="chat",
                        source_id=f"app-answer:{ans.slot_id}",
                        confidence=ANSWER_CONFIDENCE,
                        speaker="consultant",
                        speaker_role="consultant",
                        captured_at=ans.captured_at,
                    )
                )
    result.candidates = bridge.fold_lists(result.candidates, "app-ans")
    return result


@dataclass
class DraftResult:
    candidates: list[FactCandidate] = field(default_factory=list)
    dropped: int = 0


def draft_candidates(drafts: list[SyncDraftFactIn]) -> DraftResult:
    """On-device guesses as low-priority candidates (see facts.is_on_device_draft)."""
    keys = load_fact_keys()["keys"]
    result = DraftResult()
    for draft in drafts:
        spec = keys.get(draft.key)
        if spec is None or draft.key not in bridge.KEY_MAP:
            result.dropped += 1
            continue
        number: float | None = None
        if spec["type"] == "number":
            try:
                number = float(draft.value.strip().replace(",", "."))
            except ValueError:
                number = None
        ok, parsed = parse_value(spec, draft.value, number)
        pairs = bridge.translate(draft.key, parsed) if ok else []
        if not pairs:
            result.dropped += 1
            continue
        owner = _SAFE_PART.sub("_", draft.source_photo_id or "none")[:64]
        for canonical_key, value in pairs:
            result.candidates.append(
                FactCandidate(
                    fact_id=f"app:draft:{draft.key}:{owner}:{canonical_key}",
                    canonical_key=canonical_key,
                    value=value,
                    source_type="chat",
                    source_id=f"{ON_DEVICE_SOURCE_PREFIX}{owner}",
                    confidence=min(draft.confidence, DRAFT_CONFIDENCE_CAP),
                    speaker="on-device draft",
                    quality_flags=["on_device_draft"],
                )
            )
    result.candidates = bridge.fold_lists(result.candidates, "app-draft")
    return result


def transcript_events(visit_id: str, batch: AppSyncBatch) -> list[D2EventEnvelope]:
    """Audio entries that carry transcript text become transcript_chunk events (idempotent ids)."""
    events: list[D2EventEnvelope] = []
    for note in batch.audio:
        text = (note.transcript or "").strip()
        if not text:
            continue
        segments = [
            TranscriptSegmentIn(
                segment_index=i,
                time_seconds=0.0,
                speaker="Consultant",
                speaker_role="consultant",
                text=text[start : start + _TRANSCRIPT_SEGMENT_CHARS],
            )
            for i, start in enumerate(range(0, len(text), _TRANSCRIPT_SEGMENT_CHARS))
        ]
        events.append(
            D2EventEnvelope(
                event_id=f"app-audio-{note.client_id}",
                visit_id=visit_id,
                idempotency_key=f"app-audio-{visit_id}-{note.client_id}"[:128],
                event_kind="transcript_chunk",
                captured_at=note.captured_at,
                payload=TranscriptChunkPayload(source="external_stt", segments=segments),
            )
        )
    return events


# ---------------------------------------------------------------------------
# Follow-ups
# ---------------------------------------------------------------------------


def _fmt(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (list, tuple)):
        return ", ".join(_fmt(v) for v in value)
    return str(value)[:60]


def _slot_for_part(part_id: str | None) -> str | None:
    """First required photo slot of the form that routes into this Reonic image part."""
    if not part_id:
        return None
    slots = _form_slots()
    matches = [
        sid
        for sid, parts in bridge.AI_SLOT_TO_REONIC_PART_IDS.items()
        if part_id in parts and slots.get(sid, {}).get("kind") == "photo"
    ]
    if not matches:
        return None
    return next((sid for sid in matches if slots[sid]["required"]), matches[0])


def slot_for_part(part_id: str) -> str | None:
    return _slot_for_part(part_id)


def _zone_for(slot_id: str | None) -> str | None:
    return _zone_of_slot().get(slot_id) if slot_id else None


def build_followups(
    checklist_y: ChecklistYView,
    feed: CopilotFeedView,
    requests: list[dict[str, Any]] | None = None,
) -> list[FollowUpOut]:
    """What is still missing before the consultant leaves, most important first, at most five.

    Rank: critical flag without photo evidence (1) > missing required photo or retake (2)
    > conflict (3) > missing required answer (4).
    """
    out: list[FollowUpOut] = []
    seen: set[str] = set()

    def add(item: FollowUpOut) -> None:
        if item.id not in seen:
            seen.add(item.id)
            out.append(item)

    # 0. explicit planner requests; they outrank everything the pipeline derives
    for req in requests or []:
        if req.get("status") != "requested":
            continue
        slot_id = str(req["slot_id"])
        title = SLOT_TITLES.get(slot_id, slot_id.replace("_", " ").capitalize())
        note = str(req.get("note") or "").strip()
        prompt = f"Planner needs: {title}." + (f" {note}" if note else "")
        add(
            FollowUpOut(
                id=f"request-{req['request_id']}"[:128],
                slot_id=slot_id,
                zone_id=_zone_for(slot_id),
                kind="photo",
                prompt=prompt,
                reason="Requested by the planner.",
                priority=1,
                answer_type="photo",
            )
        )

    # 1. critical flags nobody has photographed yet. A regional prior and a photo-backed rule flag
    # can both exist for one checklist item; the photo-backed one closes the gap for that item.
    def is_critical(flag: Any) -> bool:
        return flag.status in {"open", "acknowledged"} and (
            flag.severity == "critical" or flag.reason == ReviewReason.HAZARD
        )

    def has_photo(flag: Any) -> bool:
        return any(p.source_type == "photo" for p in flag.provenance)

    backed_items = {
        f.item_id for f in checklist_y.flags if is_critical(f) and has_photo(f) and f.item_id
    }
    for flag in checklist_y.flags:
        if not is_critical(flag) or has_photo(flag) or flag.item_id in backed_items:
            continue
        slot_id = _slot_for_part(flag.part_id)
        add(
            FollowUpOut(
                id=f"flag-photo-{flag.flag_id}",
                item_id=flag.item_id,
                slot_id=slot_id,
                zone_id=_zone_for(slot_id),
                kind="photo",
                prompt=f"A photo is needed to verify: {flag.title.rstrip('.')}.",
                reason="Critical flag has no photo evidence yet.",
                priority=1,
                answer_type="photo",
            )
        )

    # 2. required photo slots: missing first, then retakes
    parts_by_id = {c.part_id: c for c in feed.photo_coverage}
    missing = [c for c in feed.photo_coverage if c.required and c.status == FieldStatus.MISSING]
    seen_slots: set[str] = set()
    for cov in missing:
        slot_id = _slot_for_part(cov.part_id)
        if slot_id is None or slot_id in seen_slots:
            continue  # the phone cannot capture a part that has no slot in its form
        seen_slots.add(slot_id)
        title = SLOT_TITLES.get(slot_id, cov.slot_title)
        add(
            FollowUpOut(
                id=f"photo-{cov.part_id}",
                item_id=cov.item_id,
                slot_id=slot_id,
                zone_id=_zone_for(slot_id),
                kind="photo",
                prompt=f"The {title.lower()} photo is still missing.",
                reason="Required photo slot is empty.",
                priority=2,
                answer_type="photo",
            )
        )
    for action in feed.next_actions:
        if action.kind != "retake_photo":
            continue
        part_id = action.target_part_id
        slot_id = _slot_for_part(part_id)
        cov = parts_by_id.get(part_id or "")
        add(
            FollowUpOut(
                id=f"retake-{part_id or action.action_id}"[:128],
                item_id=action.target_item_id or (cov.item_id if cov else None),
                slot_id=slot_id,
                zone_id=_zone_for(slot_id),
                kind="retake",
                prompt=action.prompt,
                reason="The last photo cannot be used.",
                priority=2,
                answer_type="photo",
            )
        )

    # 3. conflicts between sources
    for conflict in feed.conflicts:
        add(
            FollowUpOut(
                id=f"conflict-{conflict.canonical_key}"[:128],
                item_id=conflict.item_id,
                kind="confirm",
                prompt=(
                    f"Please confirm {conflict.title.lower()}: "
                    f"{_fmt(conflict.existing_value)} or {_fmt(conflict.incoming_value)}?"
                ),
                reason="Photo and conversation disagree.",
                priority=3,
                answer_type="choice",
                choices=[_fmt(conflict.existing_value), _fmt(conflict.incoming_value)],
            )
        )

    # 4. required answers still empty
    for block in checklist_y.blocks:
        if not block.visible:
            continue
        for segment in block.segments:
            if not segment.visible:
                continue
            for item in segment.items:
                if (
                    item.origin != ItemOrigin.REONIC_TEMPLATE
                    or not item.visible
                    or not item.required
                    or item.status != FieldStatus.MISSING
                    or item.item_type not in {"Radio", "Checkbox", "Freetext"}
                ):
                    continue
                choices = (
                    [p.label[:80] for p in item.parts][:12] if item.item_type != "Freetext" else []
                )
                add(
                    FollowUpOut(
                        id=f"answer-{item.item_id}"[:128],
                        item_id=item.item_id,
                        kind="question",
                        prompt=f"Please answer: {item.title.strip()[:120]}",
                        reason="Required answer is still empty.",
                        priority=4,
                        answer_type="choice" if choices else "voice",
                        choices=choices,
                    )
                )
    out.sort(key=lambda f: f.priority)  # stable: keeps the order within a tier
    # planner requests are never cut off by the limit
    requested = [f for f in out if f.id.startswith("request-")]
    rest = [f for f in out if not f.id.startswith("request-")]
    return (requested + rest)[: max(MAX_FOLLOWUPS, len(requested))]
