"""Bridge from the AI layer (photo validation, quote-grounded transcript extraction) to the
canonical fact store. Our fact keys are translated to canonical keys and canonical option labels;
values without a counterpart are dropped and counted. Model output is untrusted data: it is
already checked against our key catalog by validate/transcript, and every value is checked again
against the target's allowed values here. Logs carry counts only, never quotes or values."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from typing import Any

from app.clients.gemini import generate_json
from app.config import MODEL_VISION
from app.contracts.d2_ingest import VisionObservationPayload
from app.models import Fact
from app.pipeline.d2_ingest import distance_meters_to_bucket
from app.pipeline.facts import FactCandidate, SpeakerRole
from app.pipeline.transcript import extract_transcript
from app.pipeline.validate import validate_photo

log = logging.getLogger("ai_layer_bridge")

ID_PREFIX = "ai:"

Converter = Callable[[Any], Any]  # returns the canonical value, or None when there is no counterpart


def _enum(table: dict[str, str]) -> Converter:
    return lambda v: table.get(v) if isinstance(v, str) else None


def _yes_no(v: Any) -> str | None:
    if isinstance(v, bool):
        return "Yes" if v else "No"
    return None


def _yes_only_label(label: str) -> Converter:
    """True means the label applies; False says nothing about the other options, so it is dropped."""
    return lambda v: label if v is True else None


def _true_only(v: Any) -> bool | None:
    # a photo without the sign must never clear a suspicion raised by another photo
    return True if v is True else None


def _text(v: Any) -> str | None:
    return v if isinstance(v, str) and v.strip() else None


def _bool(v: Any) -> bool | None:
    return v if isinstance(v, bool) else None


def _number(v: Any) -> int | float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return v


def _pitch(v: Any) -> str | None:
    n = _number(v)
    return None if n is None else f"{n:g} degrees"


def _stairs(v: Any) -> str | None:
    n = _number(v)
    return None if n is None else f"{n:g} cm wide (basement stairs)"


def _distance_m(v: Any) -> str | None:
    n = _number(v)
    return None if n is None else distance_meters_to_bucket(float(n))


def _apz(v: Any) -> str | None:
    # rules_dag raises VDE4100-APZ-RFZ for apz_status "missing"
    if isinstance(v, bool):
        return "present" if v else "missing"
    return None


def _free_places(v: Any) -> bool | None:
    return {"yes": True, "no": False}.get(v) if isinstance(v, str) else None


def _existing_pv(v: Any) -> str | None:
    if not isinstance(v, list):
        return None
    if "pv" in v:
        return "Yes"
    return "No" if v == ["none"] else None


def _existing_solar_thermal(v: Any) -> str | None:
    if not isinstance(v, list):
        return None
    if "solar_thermal" in v:
        return "Yes"
    return "No" if v == ["none"] else None


def _ferraris_means_meter_change(v: Any) -> str | None:
    # same inference as D2 (_expand_vision_fact): a Ferraris meter has to be swapped
    return "Yes" if v == "ferraris" else None


# Each of our keys maps to one or more (canonical_key, converter) targets.
# Teammate rule keys (roof.asbestos_suspect, meter_cabinet.*, electrical.*, heating.*) are used
# because rules_dag and the D2 path read exactly these keys and value spellings.
KEY_MAP: dict[str, tuple[tuple[str, Converter], ...]] = {
    "building.type": (
        (
            "building.property_type",
            _enum(
                {
                    "detached": "Single-family house",
                    "semi_detached": "Semi-detached house",
                    "apartment_building": "Multi-family house",
                }
            ),
        ),
    ),
    "building.listed": (("building.is_listed_heritage", _enum({"yes": "Yes", "no": "No"})),),
    "building.notes": (("building.more_info", _text),),
    "access.scaffolding_possible": (("pv.scaffolding_possible", _yes_no),),
    "access.stairs_width": (("hp.narrowest_passage_dimensions", _stairs),),
    "roof.material": (
        (
            # tiled roofs only say the covering, not the tile shape: dropped, roof.tile_type carries it
            "pv.roof_tile_type",
            _enum(
                {
                    "slate": "Other",
                    "fibre_cement": "Other",
                    "corrugated_cement": "Other",
                    "metal": "Other",
                    "bitumen": "Other",
                }
            ),
        ),
    ),
    "roof.tile_type": (
        (
            "pv.roof_tile_type",
            _enum(
                {
                    "beaver_tail": "Beaver tail",
                    "flat_tile": "Flat tile",
                    "pantile": "Pantile",
                    "frankfurt_pan": "Frankfurt pan tile",
                    "other": "Other",
                }
            ),
        ),
    ),
    "roof.existing_systems": (
        ("pv_grid.existing_pv_system", _existing_pv),
        ("hp.has_solar_thermal", _existing_solar_thermal),
    ),
    "roof.asbestos_suspect": (("roof.asbestos_suspect", _true_only),),
    "house_connection.main_fuse_a": (("electrical.main_fuse_amps", _number),),
    "meter_cabinet.fuse_type": (
        (
            "electrical.fuse_type",
            _enum(
                {
                    "screw_fuse": "screw fuses (Diazed/Neozed)",
                    "circuit_breaker": "circuit breakers",
                    "mixed": "mixed screw fuses and circuit breakers",
                }
            ),
        ),
    ),
    "meter_cabinet.board_material": (
        (
            "meter_cabinet.board_type",
            _enum(
                {
                    "wood": "wooden board",
                    "pertinax": "pertinax (bakelite) board",
                    "modern_plastic_metal": "modern plastic/metal board",
                }
            ),
        ),
    ),
    "meter_cabinet.cover_closed": (("electrical.meter_cabinet_door_closed", _bool),),
    "meter_cabinet.meter_type": (
        (
            "electrical.meter_type",
            _enum({"ferraris": "ferraris", "electronic_basic": "digital_mme", "smart_meter": "smart_imsys"}),
        ),
        ("pv_grid.meter_change_needed", _ferraris_means_meter_change),
    ),
    "meter_cabinet.has_comm_space": (("meter_cabinet.apz_status", _apz),),
    "meter_cabinet.free_meter_places": (("meter_cabinet.free_slots", _free_places),),
    "meter_cabinet.number": (("grid.meter_number", _text),),
    "heating.type": (
        (
            "heating.type",
            _enum(
                {
                    "gas_boiler": "gas",
                    "oil_boiler": "oil",
                    "heat_pump": "heat_pump",
                    "wood_pellet": "pellet",
                    "district": "district",
                    "electric_storage": "electric",
                    "other": "other",
                }
            ),
        ),
    ),
    "heating.age": (("heating.year", _number),),
    "heating.notes": (("hp.boiler_room_notes", _text),),
    "hot_water.tank_present": (("hp.hot_water_supply", _yes_only_label("Hot water storage tank")),),
    "hot_water.instantaneous_heater": (
        ("hp.hot_water_supply", _yes_only_label("Instantaneous water heater")),
    ),
    "hot_water.solar_thermal": (("hp.has_solar_thermal", _yes_no),),
    "hot_water.notes": (("hp.hot_water_more_info", _text),),
    "heat_pump.distance_to_neighbour_bucket": (
        (
            "hp.neighbour_distance_bucket",
            _enum(
                {
                    "under_5m": "< 5 m",
                    "5_10m": "5-10 m",
                    "10_20m": "10-20 m",
                    "20_50m": "20-50 m",
                    "over_50m": "Detached (> 50 m)",
                }
            ),
        ),
    ),
    "heat_pump.distance_to_neighbour_m": (("hp.neighbour_distance_bucket", _distance_m),),
    "heat_pump.notes": (("hp.outdoor_area_notes", _text),),
    "customer.owner": (
        (
            "building.ownership_status",
            _enum(
                {
                    "owner_resident": "Owner and primary residence",
                    "owner_not_resident": "Owner only",
                    "not_owner": "Not the owner",
                }
            ),
        ),
    ),
    "customer.timeline": (
        (
            "pv.target_timeline",
            _enum(
                {
                    "asap": "As soon as possible",
                    "2_3_months": "In 2-3 months",
                    "4_6_months": "In 4-6 months",
                    "6_12_months": "In 6-12 months",
                }
            ),
        ),
    ),
    "customer.desired_kwp": (
        (
            "pv.desired_size_kwp",
            _enum(
                {
                    "under_5": "< 5 kWp",
                    "5_7": "5-7 kWp",
                    "7_10": "7-10 kWp",
                    "10_15": "10-15 kWp",
                    "max": "As much as possible",
                }
            ),
        ),
    ),
    "customer.smart_energy": (("pv.smart_energy_management", _yes_no),),
    "customer.competing_offer": (("pv.competing_offer_received", _yes_no),),
    "customer.other_wishes": (("pv.other_customer_wishes", _text),),
    "roof.pitch_deg": (("pv.roof_pitch", _pitch),),
}

UNMAPPED_KEYS: dict[str, str] = {
    "building.year": "no canonical key; the construction year is part of the visit intake (D1)",
    "access.scaffolding_obstacles": "no dedicated field; building.more_info is reserved for building.notes",
    "roof.obstacles": "no canonical field for obstacles on the roof",
    "roof.edge_closeup": "capture flag for a photo slot, not a checklist answer",
    "house_connection.box_present": "capture flag; the HAK photo slot is filled by the photo path",
    "house_connection.main_fuse_label_captured": "capture flag for a photo slot, not a checklist answer",
    "meter_cabinet.age_class": "no canonical field; the board material and meter type carry the signal",
    "heating.power_kw": "no canonical field for the rated heat output",
    "hot_water.tank_volume_l": "only freetext hp.hot_water_more_info fits, which hot_water.notes owns",
    "heat_pump.location_candidate": "no canonical field; the location is a photo slot",
    "heat_pump.wall_opening_possible": "no canonical field; wall penetration is photo-only",
    "customer.consumption_kwh": "no canonical field for annual consumption",
    "customer.wants": "no canonical field for EV or wallbox interest",
}

# Canonical keys where several of our keys describe options of one answer (checkbox): their
# candidates of one extraction run are folded into a single list value, otherwise the store would
# report "tank" vs "instantaneous heater" as a conflict.
_LIST_KEYS = frozenset({"hp.hot_water_supply"})

_PHOTO_QUALITY_FLAGS = {
    "blur": "blurry",
    "reflection": "reflection",
    "finger": "occluded",
    "dark": "low_brightness",
    "cropped": "occluded",
}

_ROLES: dict[str, SpeakerRole] = {
    "consultant": "consultant",
    "homeowner": "homeowner",
    "other": "other",
}

# Maps standard_v1 photo slot categories from validate_photo() to verbatim Reonic ImagePart UUIDs
# (verified against app/mappings/reonic_h360_offer_en.json image_slots).
_SCAFFOLDING_PART_ID = "806a352f-7026-44bc-9101-d8dc8f9bd449"
_PHOTO_SLOT_TO_REONIC_PART_ID: dict[str, str] = {
    "roof_overview_1": "842e9534-7f80-452a-b4af-4f8159b44e9a",  # PV / Roof surfaces to cover
    "roof_overview_2": "c917b002-098d-4a22-bc66-b1846b33a641",  # PV / Roof surfaces not to cover
    "roof_covering_closeup": "a21f5534-2048-4635-9a47-4786677b58da",  # PV / Photo of a roof tile
    "roof_edge_closeup": "a21f5534-2048-4635-9a47-4786677b58da",  # PV / Photo of a roof tile (edge)
    "access_scaffolding_photo": _SCAFFOLDING_PART_ID,  # PV / Scaffolding area
    "house_front": _SCAFFOLDING_PART_ID,  # PV / Scaffolding / exterior view
    "meter_cabinet_open": "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5",  # PV / Open meter cabinet
    "meter_cabinet_interior": "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5",  # PV / Open meter cabinet
    "meter_closeup": "99f5a523-c637-4204-a0f9-2b7cf5a1cb3f",  # Grid / Meter 1.8.0 (mirrored PV+HP)
    "hak_photo": "d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0",  # Grid / Service connection box (HAK)
    "main_fuse_label": "d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0",  # Grid / Service connection box (HAK)
    "heater_photo": "a154952f-5a94-4b6b-b528-904b8e5683f7",  # HP / Current heating system
    "hot_water_tank_photo": "a154952f-5a94-4b6b-b528-904b8e5683f7",  # HP / Current heating system
    "heater_nameplate": "02baa8c8-cfca-40e3-a872-f7e2c1b1221e",  # HP / Current heating nameplate
    "hp_spot_photo": "1d850399-40ad-4972-ac1e-cdada9ff973c",  # HP / Heat pump location outdoors
}

_ROOF_NOT_TO_COVER_PART_ID = "c917b002-098d-4a22-bc66-b1846b33a641"


def translate(key: str, value: Any) -> list[tuple[str, Any]]:
    """Translate one of our facts into canonical (key, value) pairs; empty when it is dropped."""
    out: list[tuple[str, Any]] = []
    for canonical_key, convert in KEY_MAP.get(key, ()):
        converted = convert(value)
        if converted is not None:
            out.append((canonical_key, converted))
    return out


def _fold_lists(candidates: list[FactCandidate], prefix: str) -> list[FactCandidate]:
    keep: list[FactCandidate] = []
    folded: dict[str, list[FactCandidate]] = {}
    for cand in candidates:
        if cand.canonical_key in _LIST_KEYS:
            folded.setdefault(cand.canonical_key, []).append(cand)
        else:
            keep.append(cand)
    for canonical_key, group in folded.items():
        values = list(dict.fromkeys(c.value for c in group))
        last = group[-1]
        keep.append(
            last.model_copy(
                update={
                    "fact_id": f"{ID_PREFIX}{prefix}:{canonical_key}",
                    "value": values[0] if len(values) == 1 else values,
                    "normalized_value": None,
                    "confidence": max(c.confidence for c in group),
                    "supersedes_fact_id": None,
                }
            )
        )
    for cand in keep:
        if cand.normalized_value is None and cand.value is not None:
            cand.model_post_init(None)
    return keep


def _log_counts(kind: str, facts: Iterable[Fact], produced: int, dropped: int, unmapped: int) -> None:
    log.info(
        "ai_bridge %s facts=%d candidates=%d dropped=%d unmapped=%d",
        kind, len(list(facts)), produced, dropped, unmapped,
    )


def analyze_photo(
    photo_bytes: bytes,
    photo_id: str,
    slot_id: str | None = None,
    *,
    call: Callable[..., dict] = generate_json,
    model: str = MODEL_VISION,
) -> tuple[list[FactCandidate], VisionObservationPayload]:
    """Run verified cloud photo validation and return canonical facts + slotted VisionObservationPayload."""
    result = validate_photo(photo_bytes, f"{photo_id}.jpg", slot_id, [], call=call, model=model)
    flags = [_PHOTO_QUALITY_FLAGS[i] for i in dict.fromkeys(result.photo.quality.issues) if i in _PHOTO_QUALITY_FLAGS]
    flags = list(dict.fromkeys(flags))
    candidates: list[FactCandidate] = []
    dropped = unmapped = 0
    extracted_facts_map: dict[str, Any] = {}
    hazards: list[str] = []
    door_closed = False
    asbestos_suspect = False
    max_conf = 0.0

    for fact in result.facts:
        max_conf = max(max_conf, fact.confidence)
        if fact.key == "roof.asbestos_suspect" and fact.value is True:
            asbestos_suspect = True
            hazards.append("asbestos_suspect")
        elif fact.key == "meter_cabinet.board_material" and fact.value in ("wood", "pertinax"):
            hazards.append("legacy_meter_board")
        elif fact.key == "meter_cabinet.fuse_type" and fact.value in ("screw_fuse", "mixed"):
            hazards.append("screw_fuses")
        elif fact.key == "meter_cabinet.cover_closed" and fact.value is True:
            door_closed = True

        if fact.key not in KEY_MAP:
            unmapped += 1
            continue
        pairs = translate(fact.key, fact.value)
        if not pairs:
            dropped += 1
        quote = next((e.text for e in fact.evidence if e.text), None)
        for canonical_key, value in pairs:
            extracted_facts_map[canonical_key] = value
            candidates.append(
                FactCandidate(
                    fact_id=f"{ID_PREFIX}{photo_id}:{fact.key}:{canonical_key}",
                    canonical_key=canonical_key,
                    value=value,
                    source_type="vision_observation",
                    source_id=photo_id,
                    photo_id=photo_id,
                    confidence=fact.confidence,
                    quote=quote,
                    quality_flags=list(flags),
                )
            )

    out = _fold_lists(candidates, photo_id)

    # Resolve Reonic ImagePart UUID from the detected photo slot category.
    # Unusable photos (blur/finger/dark/reflection) trigger retake_recommended instead of polluting slots.
    detected_part_ids: list[str] = []
    category = result.photo.category
    if result.photo.quality.ok:
        if category == "roof_overview_1" and asbestos_suspect:
            detected_part_ids.append(_ROOF_NOT_TO_COVER_PART_ID)
        elif mapped_part := _PHOTO_SLOT_TO_REONIC_PART_ID.get(category):
            detected_part_ids.append(mapped_part)

    quality_scores = {
        "sharpness": 0.15 if "blur" in result.photo.quality.issues else 0.92,
        "brightness": 0.2 if "dark" in result.photo.quality.issues else 0.9,
        "glare_free": 0.2 if "reflection" in result.photo.quality.issues else 0.95,
        "unobstructed": 0.1 if "finger" in result.photo.quality.issues else 0.98,
    }
    vision_obs = VisionObservationPayload(
        photo_id=photo_id,
        model_used=model,
        detected_slot_part_ids=detected_part_ids,
        extracted_facts=extracted_facts_map,
        quality_scores=quality_scores,
        hazards_detected=list(dict.fromkeys(hazards)),
        door_closed_detected=door_closed,
        retake_recommended=(not result.photo.quality.ok) or door_closed,
        confidence=round(max_conf or (0.85 if detected_part_ids else 0.5), 3),
    )
    _log_counts("photo", result.facts, len(out), dropped, unmapped)
    return out, vision_obs


def facts_from_photo(
    photo_bytes: bytes,
    photo_id: str,
    slot_id: str | None = None,
    *,
    call: Callable[..., dict] = generate_json,
) -> list[FactCandidate]:
    """Run the verified cloud photo validation and return canonical fact candidates."""
    candidates, _ = analyze_photo(photo_bytes, photo_id, slot_id, call=call)
    return candidates


def _segment_role(seg: dict, roles: dict[str, str]) -> SpeakerRole:
    explicit = str(seg.get("speaker_role", "")).strip().lower()
    if explicit in _ROLES:
        return _ROLES[explicit]
    return _ROLES.get(roles.get(str(seg.get("speaker", "")), ""), "unknown")


def _segment_time(seg: dict) -> float | None:
    for name in ("time_seconds", "timeSeconds", "start", "start_s"):
        v = seg.get(name)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
            return float(v)
    return None


def facts_from_transcript(
    transcript: dict,
    *,
    call: Callable[..., dict] = generate_json,
    source_id: str | None = None,
    source_type: str = "transcript",
) -> list[FactCandidate]:
    """Run the quote-grounded transcript extraction and return canonical fact candidates.

    ``source_id`` namespaces the fact ids (D2 uses the event id); a later statement of the same
    speaker on the same canonical key supersedes the earlier one.
    """
    result = extract_transcript(transcript, call=call)
    segments = transcript.get("segments") or []
    prefix = source_id or str(transcript.get("id") or "transcript")
    stype: Any = source_type if source_type in ("transcript", "voice_note", "chat") else "transcript"
    candidates: list[FactCandidate] = []
    last_by_key_speaker: dict[tuple[str, str], str] = {}
    dropped = unmapped = 0
    for fact in result.facts:
        if fact.key not in KEY_MAP:
            unmapped += 1
            continue
        pairs = translate(fact.key, fact.value)
        if not pairs:
            dropped += 1
            continue
        ev = fact.evidence[0]
        seg_pos = ev.segment if ev.segment is not None else 0
        seg = segments[seg_pos] if 0 <= seg_pos < len(segments) and isinstance(segments[seg_pos], dict) else {}
        explicit_index = seg.get("segment_index")
        seg_index = explicit_index if isinstance(explicit_index, int) and explicit_index >= 0 else seg_pos
        speaker = str(seg.get("speaker") or "") or None
        for canonical_key, value in pairs:
            fid = f"{ID_PREFIX}{prefix}:s{seg_index}:{fact.key}:{canonical_key}"
            slot = (canonical_key, speaker or "")
            supersedes = last_by_key_speaker.get(slot)
            candidates.append(
                FactCandidate(
                    fact_id=fid,
                    canonical_key=canonical_key,
                    value=value,
                    source_type=stype,
                    source_id=f"{prefix}:seg{seg_index}",
                    confidence=fact.confidence,
                    speaker=speaker,
                    speaker_role=_segment_role(seg, result.speaker_roles),
                    quote=ev.quote,
                    time_seconds=_segment_time(seg),
                    segment_index=seg_index,
                    supersedes_fact_id=supersedes if supersedes != fid else None,
                )
            )
            last_by_key_speaker[slot] = fid
    out = _fold_lists(candidates, prefix)
    _log_counts("transcript", result.facts, len(out), dropped, unmapped)
    return out
