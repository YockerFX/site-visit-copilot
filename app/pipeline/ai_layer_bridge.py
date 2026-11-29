"""Bridge from the AI layer (photo validation, quote-grounded transcript extraction) to the
canonical fact store and VisionObservationPayload pipeline.

Our fact keys are translated to canonical keys and canonical option labels; values without a
counterpart are dropped and counted. Detected photo slots are translated into real Reonic
ImagePart UUIDs, and pure-NumPy Laplacian sharpness combines with Gemini quality issues to
populate VisionObservationPayload quality_scores for Reonic's 4-part photo quality checkbox.
Model output is untrusted data: it is checked against our key catalog by validate/transcript,
and every value is checked again against the target's allowed values here. Logs carry counts
only, never quotes or values."""

from __future__ import annotations

import io
import logging
from collections.abc import Callable, Iterable
from datetime import date
from typing import Any

import numpy as np
from PIL import Image, UnidentifiedImageError

from app import config
from app.contracts.d2_ingest import VisionObservationPayload
from app.models import Fact
from app.pipeline.d2_ingest import distance_meters_to_bucket
from app.pipeline.facts import FactCandidate, SpeakerRole
from app.pipeline.transcript import extract_transcript
from app.pipeline.validate import validate_photo

log = logging.getLogger("ai_layer_bridge")

ID_PREFIX = "ai:"

Converter = Callable[[Any], Any]  # returns the canonical value, or None when there is no counterpart

# Real Reonic ImagePart UUIDs (from app/mappings/reonic_h360_offer_en.json) for each
# AI-layer photo slot in app/forms/standard_v1.json.
SOLAR_THERMAL_PART_ID = "755742a1-44b7-4967-87e8-8d4a28a44bd9"

AI_SLOT_TO_REONIC_PART_IDS: dict[str, tuple[str, ...]] = {
    "access_scaffolding_photo": ("806a352f-7026-44bc-9101-d8dc8f9bd449",),
    "roof_overview_1": ("842e9534-7f80-452a-b4af-4f8159b44e9a",),
    "roof_overview_2": ("c917b002-098d-4a22-bc66-b1846b33a641",),
    "roof_covering_closeup": ("a21f5534-2048-4635-9a47-4786677b58da",),
    "roof_edge_closeup": ("a21f5534-2048-4635-9a47-4786677b58da",),
    "meter_cabinet_open": ("fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5",),
    "meter_cabinet_interior": ("fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5",),
    "meter_closeup": (
        "99f5a523-c637-4204-a0f9-2b7cf5a1cb3f",  # Meter 1.8.0 (projector mirrors Block 2 <-> 3)
        "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5",  # Open meter cabinet
    ),
    "hak_photo": ("d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0",),
    "main_fuse_label": ("d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0",),
    "heater_photo": ("a154952f-5a94-4b6b-b528-904b8e5683f7",),
    "heater_nameplate": ("02baa8c8-cfca-40e3-a872-f7e2c1b1221e",),
    "hot_water_tank_photo": ("a154952f-5a94-4b6b-b528-904b8e5683f7",),
    "hp_spot_photo": ("1d850399-40ad-4972-ac1e-cdada9ff973c",),
    "house_front": ("806a352f-7026-44bc-9101-d8dc8f9bd449",),  # exterior front view -> scaffolding/building slot
}

# Reverse lookup so Reonic ImagePart UUIDs sent as `hint_part_id` on POST /photos
# guide validate_photo() instead of falling back to untyped triage.
REONIC_PART_ID_TO_AI_SLOT: dict[str, str] = {
    "806a352f-7026-44bc-9101-d8dc8f9bd449": "access_scaffolding_photo",
    "842e9534-7f80-452a-b4af-4f8159b44e9a": "roof_overview_1",
    "c917b002-098d-4a22-bc66-b1846b33a641": "roof_overview_2",
    "a21f5534-2048-4635-9a47-4786677b58da": "roof_covering_closeup",
    "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5": "meter_cabinet_open",
    SOLAR_THERMAL_PART_ID: "roof_overview_2",
    "a154952f-5a94-4b6b-b528-904b8e5683f7": "heater_photo",
    "02baa8c8-cfca-40e3-a872-f7e2c1b1221e": "heater_nameplate",
    "30ec4aa4-f3d4-4958-adc6-c342358069c9": "heater_photo",
    "7f133743-6191-4ac3-8edb-3cdb1310937b": "hp_spot_photo",
    "1d850399-40ad-4972-ac1e-cdada9ff973c": "hp_spot_photo",
    "401c890e-5d90-461d-98ee-d9b7073abbb9": "hp_spot_photo",
    "99f5a523-c637-4204-a0f9-2b7cf5a1cb3f": "meter_closeup",
    "c2cc9f8f-e808-45d9-aae5-762d7e284408": "meter_closeup",  # Block 3 duplicate Meter 1.8.0
    "c7fb337b-54fe-4fa1-80a9-39bf2db2740b": "meter_closeup",  # Meter 2.8.0
    "d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0": "hak_photo",
    "e5d8e8bc-9bca-4106-be3b-8424e5bce0f4": "house_front",
    "90b82921-6619-43ba-a147-0b9f91d87485": "house_front",
}


def resolve_ai_slot_id(hint_part_id: str | None) -> str | None:
    """Resolve a Reonic ImagePart UUID (or AI-layer slot string) into an AI-layer slot ID."""
    if not hint_part_id:
        return None
    cleaned = hint_part_id.strip()
    if not cleaned:
        return None
    return REONIC_PART_ID_TO_AI_SLOT.get(cleaned, cleaned)


def compute_image_sharpness(photo_bytes: bytes) -> float | None:
    """Estimate image sharpness via pure-NumPy 2D discrete Laplacian variance, normalized to [0, 1].

    Downsamples large images to ~160px on the short edge so CPU cost stays <1 ms.
    Returns None when ``photo_bytes`` is not a decodable image (e.g., synthetic test stubs).
    """
    if not photo_bytes:
        return None
    try:
        with Image.open(io.BytesIO(photo_bytes)) as img:
            gray_img = img.convert("L")
            w, h = gray_img.size
            if w < 3 or h < 3:
                return None
            arr = np.asarray(gray_img, dtype=np.float32)
    except (OSError, ValueError, UnidentifiedImageError):
        return None

    step = max(1, min(arr.shape[0], arr.shape[1]) // 160)
    sub = arr[::step, ::step]
    if sub.shape[0] < 3 or sub.shape[1] < 3:
        return None

    lap = (
        -4.0 * sub[1:-1, 1:-1]
        + sub[:-2, 1:-1]
        + sub[2:, 1:-1]
        + sub[1:-1, :-2]
        + sub[1:-1, 2:]
    )
    variance = float(lap.var())
    return round(max(0.0, min(1.0, variance / 250.0)), 4)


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
    "heat_pump.distance_to_neighbour_m": (
        ("hp.neighbour_distance_m", _number),
        ("hp.neighbour_distance_bucket", _distance_m),
    ),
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


def _build_quality_scores(issues: Iterable[str], sharpness_laplacian: float | None) -> dict[str, float]:
    issue_set = {i.strip().lower() for i in issues}
    if "blur" in issue_set:
        sharpness = min(sharpness_laplacian, 0.30) if sharpness_laplacian is not None else 0.25
    elif sharpness_laplacian is not None:
        sharpness = sharpness_laplacian
    else:
        sharpness = 0.88
    return {
        "sharpness": round(max(0.0, min(1.0, sharpness)), 4),
        "no_reflections": 0.25 if "reflection" in issue_set else 0.90,
        "good_brightness": 0.30 if "dark" in issue_set else 0.90,
        "no_fingers_shadows": 0.25 if ("finger" in issue_set or "cropped" in issue_set) else 0.90,
    }


def _collect_hazards(extracted_facts: dict[str, Any]) -> list[str]:
    hazards: list[str] = []
    if extracted_facts.get("roof.asbestos_suspect") is True:
        hazards.append("asbestos_suspect")
    board = str(extracted_facts.get("meter_cabinet.board_type") or "").lower()
    if "wood" in board or "bakelite" in board or "pertinax" in board:
        hazards.append("wooden_meter_board")
    fuse = str(extracted_facts.get("electrical.fuse_type") or "").lower()
    if "screw" in fuse:
        hazards.append("screw_fuses")
    return hazards


def analyze_photo(
    photo_bytes: bytes,
    photo_id: str,
    slot_id: str | None = None,
    *,
    call: Callable[..., dict] | None = None,
    model: str | None = None,
) -> tuple[list[FactCandidate], VisionObservationPayload]:
    """Run cloud photo validation + local Laplacian sharpness check and return both
    canonical FactCandidates and a VisionObservationPayload with Reonic ImagePart routing."""
    resolved_slot = resolve_ai_slot_id(slot_id)
    resolved_model = model or config.MODEL_VISION
    result = validate_photo(
        photo_bytes, f"{photo_id}.jpg", resolved_slot, [], call=call, model=resolved_model
    )
    issues = list(dict.fromkeys(result.photo.quality.issues))
    flags = [_PHOTO_QUALITY_FLAGS[i] for i in issues if i in _PHOTO_QUALITY_FLAGS]
    flags = list(dict.fromkeys(flags))

    candidates: list[FactCandidate] = []
    dropped = unmapped = 0
    for fact in result.facts:
        if fact.key not in KEY_MAP:
            unmapped += 1
            continue
        pairs = translate(fact.key, fact.value)
        if not pairs:
            dropped += 1
        quote = next((e.text for e in fact.evidence if e.text), None)
        bbox = next((e.bbox for e in fact.evidence if e.bbox), None)  # already range-checked in validate
        for canonical_key, value in pairs:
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
                    bbox=bbox,
                    quality_flags=list(flags),
                )
            )
    out = _fold_lists(candidates, photo_id)

    # Map detected AI-layer photo slots into real Reonic ImagePart UUIDs.
    detected_part_ids: list[str] = []
    for detected_slot in result.photo.slots:
        for part_id in AI_SLOT_TO_REONIC_PART_IDS.get(detected_slot, ()):
            if part_id not in detected_part_ids:
                detected_part_ids.append(part_id)
    if slot_id and slot_id.strip() in REONIC_PART_ID_TO_AI_SLOT:
        raw_part = slot_id.strip()
        if raw_part not in detected_part_ids:
            detected_part_ids.append(raw_part)

    extracted_facts = {cand.canonical_key: cand.value for cand in out}
    # Suspect asbestos roofs must not be routed to "roof surfaces to cover" unless explicitly hinted.
    if (
        extracted_facts.get("roof.asbestos_suspect") is True
        and (slot_id or "").strip() != "842e9534-7f80-452a-b4af-4f8159b44e9a"
        and "842e9534-7f80-452a-b4af-4f8159b44e9a" in detected_part_ids
    ):
        detected_part_ids = [
            "c917b002-098d-4a22-bc66-b1846b33a641"
            if p == "842e9534-7f80-452a-b4af-4f8159b44e9a"
            else p
            for p in detected_part_ids
        ]
        detected_part_ids = list(dict.fromkeys(detected_part_ids))
    if extracted_facts.get("hp.has_solar_thermal") == "Yes" and SOLAR_THERMAL_PART_ID not in detected_part_ids:
        detected_part_ids.append(SOLAR_THERMAL_PART_ID)

    sharpness_lap = compute_image_sharpness(photo_bytes)
    quality_scores = _build_quality_scores(issues, sharpness_lap)
    door_closed = extracted_facts.get("electrical.meter_cabinet_door_closed") is True
    hazards = _collect_hazards(extracted_facts)
    retake = bool((not result.photo.quality.ok) or door_closed or quality_scores["sharpness"] < 0.35)
    confidence = round(max((c.confidence for c in out), default=0.85), 4)

    reported_model = (
        config.MODEL_OCR
        if any(f.model == config.MODEL_OCR for f in result.facts)
        else resolved_model
    )
    observation = VisionObservationPayload(
        photo_id=photo_id,
        model_used=reported_model,
        detected_slot_part_ids=detected_part_ids,
        extracted_facts=extracted_facts,
        quality_scores=quality_scores,
        hazards_detected=hazards,
        door_closed_detected=door_closed,
        retake_recommended=retake,
        confidence=confidence,
    )
    _log_counts("photo", result.facts, len(out), dropped, unmapped)
    return out, observation


def facts_from_photo(
    photo_bytes: bytes,
    photo_id: str,
    slot_id: str | None = None,
    *,
    call: Callable[..., dict] | None = None,
) -> list[FactCandidate]:
    """Run the verified cloud photo validation and return canonical fact candidates."""
    candidates, _observation = analyze_photo(photo_bytes, photo_id, slot_id, call=call)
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
    call: Callable[..., dict] | None = None,
    source_id: str | None = None,
    source_type: str = "transcript",
    visit_date: date | None = None,
) -> list[FactCandidate]:
    """Run the quote-grounded transcript extraction and return canonical fact candidates.

    ``source_id`` namespaces the fact ids (D2 uses the event id); a later statement of the same
    speaker on the same canonical key supersedes the earlier one.
    """
    result = extract_transcript(transcript, call=call, visit_date=visit_date)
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
