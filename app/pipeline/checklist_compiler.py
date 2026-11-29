"""Any-Reonic Checklist compiler, canonical mapper, and O(N) ConditionalAction DAG evaluator."""

from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import os
import re
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

from app import config
from app.contracts.canonical_keys import (
    ALL_CANONICAL_KEYS,
    CANONICAL_KEY_DESCRIPTIONS,
    CanonicalKey,
    is_canonical_key,
)
from app.contracts.reonic_schema import (
    CheckboxItem,
    Checklist,
    ChecklistItem,
    ChecklistItemType,
    ConditionalAction,
    FreetextItem,
    ImageItem,
    RadioItem,
    SignatureItem,
)

log = logging.getLogger("checklist_compiler")

_Q_ID_DECISION_RE = re.compile(r"[^A-Za-z0-9_-]+")
_CUSTOM_OTHER_CHOICE = "custom_other"

DISPLAY_ONLY_TYPES: frozenset[ChecklistItemType] = frozenset(
    {
        "Title",
        "Description",
        "PlannedLayout",
        "Datasheets",
        "ComponentList",
        "CircuitPlan",
    }
)
FILLABLE_TYPES: frozenset[ChecklistItemType] = frozenset(
    {"Checkbox", "Radio", "Image", "Freetext"}
)
DEFAULT_STATIC_MAPPING_PATH = (
    Path(__file__).resolve().parent.parent / "mappings" / "reonic_h360_offer_en.json"
)

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def compute_checklist_hash(
    checklist: Checklist | dict[str, Any],
    *,
    raw_bytes: bytes | None = None,
) -> str:
    """Compute a deterministic SHA-256 fingerprint for a Reonic checklist template."""
    if raw_bytes is not None:
        return hashlib.sha256(raw_bytes).hexdigest()
    payload = (
        checklist.model_dump(mode="json", exclude_none=True)
        if isinstance(checklist, Checklist)
        else checklist
    )
    encoded = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _slugify(text: str, max_len: int = 48) -> str:
    """Convert arbitrary text to a lowercase underscore slug."""
    cleaned = _NON_ALNUM_RE.sub("_", text.lower()).strip("_")
    if not cleaned:
        return "unnamed"
    return cleaned[:max_len].rstrip("_")


def _eval_condition(
    action: ConditionalAction | None,
    item_visibility: dict[str, bool],
    filled_parts: set[tuple[str, str]],
    *,
    resolve_item: Callable[[str], bool] | None = None,
) -> bool:
    """Evaluate a single Reonic ConditionalAction using cycle-safe item visibility."""
    if action is None:
        return True
    cond = action.condition
    # Parts of a hidden item count as not filled per Reonic checklist.types.ts.
    if cond.itemId in item_visibility:
        target_visible = item_visibility[cond.itemId]
    elif resolve_item is not None:
        target_visible = resolve_item(cond.itemId)
    else:
        target_visible = False
    effective_filled = target_visible and ((cond.itemId, cond.partId) in filled_parts)
    condition_holds = effective_filled == cond.filled
    if action.action == "show":
        return condition_holds
    return not condition_holds


def evaluate_visibility(
    checklist: Checklist,
    filled_parts: set[tuple[str, str]],
) -> dict[str, bool]:
    """O(N) cycle-safe ConditionalAction DAG evaluator (Block -> Segment -> Item).

    Hidden parents cascade to all child segments and items.
    Parts belonging to a hidden item count as filled=False for downstream conditions.
    Malformed self-references or cyclic ConditionalAction chains are broken safely to False.
    Supports Checkbox, Radio, and Image partFilled triggers.
    """
    item_visibility: dict[str, bool] = {}
    block_visibility: dict[int, bool] = {}
    segment_visibility: dict[tuple[int, int], bool] = {}

    item_index: dict[str, tuple[int, int, ChecklistItem]] = {}
    for b_idx, block in enumerate(checklist.blocks):
        for s_idx, segment in enumerate(block.segments):
            for item in segment.items:
                if item.id not in item_index:
                    item_index[item.id] = (b_idx, s_idx, item)

    visiting_nodes: set[str] = set()

    def _resolve_block(b_idx: int) -> bool:
        if b_idx in block_visibility:
            return block_visibility[b_idx]
        node_key = f"block:{b_idx}"
        if node_key in visiting_nodes:
            log.warning("Cycle detected while evaluating block %d conditionalAction", b_idx)
            return False
        visiting_nodes.add(node_key)
        try:
            vis = _eval_condition(
                checklist.blocks[b_idx].conditionalAction,
                item_visibility,
                filled_parts,
                resolve_item=_resolve_item,
            )
            block_visibility[b_idx] = vis
            return vis
        finally:
            visiting_nodes.discard(node_key)

    def _resolve_segment(b_idx: int, s_idx: int) -> bool:
        key = (b_idx, s_idx)
        if key in segment_visibility:
            return segment_visibility[key]
        node_key = f"segment:{b_idx}:{s_idx}"
        if node_key in visiting_nodes:
            log.warning(
                "Cycle detected while evaluating segment (%d, %d) conditionalAction", b_idx, s_idx
            )
            return False
        visiting_nodes.add(node_key)
        try:
            b_vis = _resolve_block(b_idx)
            vis = b_vis and _eval_condition(
                checklist.blocks[b_idx].segments[s_idx].conditionalAction,
                item_visibility,
                filled_parts,
                resolve_item=_resolve_item,
            )
            segment_visibility[key] = vis
            return vis
        finally:
            visiting_nodes.discard(node_key)

    def _resolve_item(item_id: str) -> bool:
        if item_id in item_visibility:
            return item_visibility[item_id]
        entry = item_index.get(item_id)
        if entry is None:
            return False
        node_key = f"item:{item_id}"
        if node_key in visiting_nodes:
            log.warning("Cycle detected while evaluating item %s conditionalAction", item_id)
            return False
        b_idx, s_idx, item = entry
        visiting_nodes.add(node_key)
        try:
            s_vis = _resolve_segment(b_idx, s_idx)
            vis = s_vis and _eval_condition(
                item.conditionalAction,
                item_visibility,
                filled_parts,
                resolve_item=_resolve_item,
            )
            item_visibility[item_id] = vis
            return vis
        finally:
            visiting_nodes.discard(node_key)

    for b_idx, block in enumerate(checklist.blocks):
        _resolve_block(b_idx)
        for s_idx, segment in enumerate(block.segments):
            _resolve_segment(b_idx, s_idx)
            for item in segment.items:
                _resolve_item(item.id)
    return item_visibility


@dataclass(frozen=True, slots=True)
class CompiledPartMeta:
    """Normalized metadata for a CheckboxPart, RadioPart, or ImagePart."""

    part_id: str
    part_index: int
    label: str
    required: bool = False
    max_attachments: int | None = None
    allowed_attachment_type: str | None = None


@dataclass(frozen=True, slots=True)
class CompiledImageSlot:
    """Flattened upload slot corresponding to one Reonic ImagePart UUID."""

    slot_key: str
    canonical_key: str
    item_id: str
    part_id: str
    block_index: int
    segment_index: int
    item_title: str
    part_title: str
    required: bool
    max_attachments: int
    allowed_attachment_type: str


@dataclass(frozen=True, slots=True)
class CompiledItemMeta:
    """Normalized metadata for one Reonic ChecklistItem in display order."""

    item_id: str
    canonical_key: str
    block_index: int
    block_name: str
    segment_index: int
    segment_name: str
    item_index: int
    item_type: ChecklistItemType
    title: str
    description: str
    required: bool
    is_fillable: bool
    is_signature: bool
    is_display_only: bool
    is_duplicate_target: bool
    parts: tuple[CompiledPartMeta, ...] = ()


@dataclass(slots=True)
class CompiledChecklist:
    """Compiled checklist artifact with canonical projections and visibility helpers."""

    checklist: Checklist
    checklist_id: str
    template_sha256: str
    used_static_mapping: bool
    items_by_id: dict[str, CompiledItemMeta]
    image_slots: list[CompiledImageSlot]
    canonical_to_items: dict[str, list[str]]
    canonical_to_targets: dict[str, list[tuple[str, str | None]]]
    slot_key_to_targets: dict[str, list[tuple[str, str]]]
    duplicate_groups: dict[str, list[str]] = field(default_factory=dict)

    @property
    def total_items(self) -> int:
        return len(self.items_by_id)

    @property
    def image_slot_count(self) -> int:
        return len(self.image_slots)

    @property
    def checkbox_item_count(self) -> int:
        return sum(1 for item in self.items_by_id.values() if item.item_type == "Checkbox")

    @property
    def signature_item_count(self) -> int:
        return sum(1 for item in self.items_by_id.values() if item.is_signature)

    @property
    def display_only_item_count(self) -> int:
        return sum(1 for item in self.items_by_id.values() if item.is_display_only)

    @property
    def fillable_item_count(self) -> int:
        return sum(1 for item in self.items_by_id.values() if item.is_fillable)

    def evaluate_visibility(
        self,
        filled_parts: set[tuple[str, str]],
    ) -> dict[str, bool]:
        """Evaluate visibility for all items given currently filled (item_id, part_id) pairs."""
        return evaluate_visibility(self.checklist, filled_parts)

    def project_canonical_fact(
        self,
        canonical_key: str,
        *,
        part_label: str | None = None,
    ) -> list[tuple[str, str | None]]:
        """Fan out 1 canonical fact key across all mapped (item_id, part_id) UUIDs.

        Supports both item-level canonical keys (e.g. ``grid.meter_number``,
        ``grid.meter_180_photo``) and image slot keys (e.g. ``slot.grid_meter_180``).
        When ``part_label`` is supplied, resolves matching Radio/Checkbox/Image part UUIDs.
        """
        if canonical_key in self.slot_key_to_targets:
            return [(item_id, part_id) for item_id, part_id in self.slot_key_to_targets[canonical_key]]

        item_ids = self.canonical_to_items.get(canonical_key)
        if not item_ids:
            return []

        if part_label is not None:
            needle = part_label.strip().lower()
            matched: list[tuple[str, str | None]] = []
            for item_id in item_ids:
                meta = self.items_by_id[item_id]
                for part in meta.parts:
                    if part.label.strip().lower() == needle:
                        matched.append((item_id, part.part_id))
                        break
            return matched

        return list(self.canonical_to_targets.get(canonical_key, []))

    def item_ids_for_canonical_key(self, canonical_key: str) -> list[str]:
        """Return deduplicated item UUIDs in display order for a canonical or slot key."""
        seen: set[str] = set()
        result: list[str] = []
        for item_id, _ in self.project_canonical_fact(canonical_key):
            if item_id not in seen:
                seen.add(item_id)
                result.append(item_id)
        return result

    def part_ids_for_canonical_key(self, canonical_key: str) -> list[str]:
        """Return deduplicated non-null part UUIDs in display order for a canonical or slot key."""
        seen: set[str] = set()
        result: list[str] = []
        for _, part_id in self.project_canonical_fact(canonical_key):
            if part_id is not None and part_id not in seen:
                seen.add(part_id)
                result.append(part_id)
        return result


def _item_required(item: ChecklistItem) -> bool:
    """Compute whether a ChecklistItem has any required task."""
    if isinstance(item, (RadioItem, FreetextItem, SignatureItem)):
        return item.required
    if isinstance(item, (CheckboxItem, ImageItem)):
        return any(part.required for part in item.parts)
    return False


def _item_description(item: ChecklistItem) -> str:
    """Extract description text when present on an item variant."""
    return getattr(item, "description", "")


def _extract_parts(item: ChecklistItem) -> tuple[CompiledPartMeta, ...]:
    """Extract normalized part metadata for Checkbox, Radio, and Image items."""
    if isinstance(item, CheckboxItem):
        return tuple(
            CompiledPartMeta(
                part_id=part.id,
                part_index=idx,
                label=part.text,
                required=part.required,
            )
            for idx, part in enumerate(item.parts)
        )
    if isinstance(item, RadioItem):
        return tuple(
            CompiledPartMeta(
                part_id=part.id,
                part_index=idx,
                label=part.text,
                required=item.required,
            )
            for idx, part in enumerate(item.parts)
        )
    if isinstance(item, ImageItem):
        return tuple(
            CompiledPartMeta(
                part_id=part.id,
                part_index=idx,
                label=part.title,
                required=part.required,
                max_attachments=part.maxAttachments,
                allowed_attachment_type=part.allowedAttachmentType,
            )
            for idx, part in enumerate(item.parts)
        )
    return ()


def _normalize_de_en(text: str) -> str:
    """Lowercase and fold German umlauts/eszett for resilient bilingual keyword matching."""
    folded = text.lower()
    for src, dst in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        folded = folded.replace(src, dst)
    return folded


def _match_bilingual_canonical_key(
    block_name: str,
    segment_name: str,
    item_type: ChecklistItemType,
    title: str,
    description: str = "",
) -> CanonicalKey | None:
    """Deterministically map unseen German or English fillable items to verified CanonicalKeys."""
    if item_type not in FILLABLE_TYPES:
        return None

    t = _normalize_de_en(title)
    d = _normalize_de_en(description)
    td = f"{t} {d}".strip()
    b = _normalize_de_en(block_name)
    s = _normalize_de_en(segment_name)
    bs = f"{b} {s}"
    is_hp_ctx = any(
        tok in bs or tok in t
        for tok in ("waermepumpe", "heat pump", "heizung", "warmwasser", "hp:", "wp")
    )

    # Distinctness Guard 1: Meter cabinet number vs merged meter numbers vs electricity meter number.
    if (
        ("zaehlerschrank" in t or "meter cabinet" in t)
        and any(tok in t for tok in ("nummer", "anzahl", "nr", "number"))
        and item_type == "Freetext"
    ):
        return CanonicalKey.ELECTRICAL_METER_CABINET_NUMBER
    if (
        any(tok in t for tok in ("zusammengelegt", "zusammenzulegend", "merged meter"))
        and item_type == "Freetext"
    ):
        return CanonicalKey.PV_GRID_MERGED_METER_NUMBERS
    if any(tok in t for tok in ("zaehlernummer", "meter number")) and item_type == "Freetext":
        return CanonicalKey.GRID_METER_NUMBER

    # Distinctness Guard 2: Apply for meter vs Merge meters vs Meter change needed.
    if any(
        tok in t
        for tok in (
            "zaehler beantragen",
            "neuen zaehler",
            "waermepumpenzaehler",
            "apply for a meter",
            "apply for meter",
        )
    ):
        return CanonicalKey.HP_GRID_APPLY_FOR_METER
    if any(
        tok in t
        for tok in (
            "zaehler zusammenlegen",
            "zusammengelegt",
            "zusammenlegung",
            "meters need merging",
            "merge meter",
        )
    ):
        return CanonicalKey.PV_GRID_METERS_NEED_MERGING
    if any(
        tok in t
        for tok in ("zaehlerwechsel", "zaehlertausch", "zaehler tauschen", "meter change")
    ):
        return CanonicalKey.PV_GRID_METER_CHANGE_NEEDED

    # Electrical & meter cabinet / HAK.
    if "zaehlerschrank" in t or "meter cabinet" in t:
        if item_type == "Image":
            return CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO
        if any(
            tok in td
            for tok in ("tausch", "erneuer", "ersetz", "austausch", "replacement", "umbau")
        ):
            return CanonicalKey.ELECTRICAL_METER_CABINET_REPLACEMENT
    if (
        item_type == "Image"
        and any(
            tok in td
            for tok in ("hausanschlusskasten", "hausanschluss", "service connection box")
        )
    ) or (item_type == "Image" and re.search(r"\bhak\b", td)):
        return CanonicalKey.PV_GRID_SERVICE_CONNECTION_BOX_PHOTO

    # Grid / Netzbetreiber registration.
    if item_type == "Image" and any(tok in td for tok in ("1.8.0", "1_8_0")):
        return CanonicalKey.GRID_METER_180_PHOTO
    if item_type == "Image" and any(tok in td for tok in ("2.8.0", "2_8_0")):
        return CanonicalKey.PV_GRID_METER_280_PHOTO
    if any(tok in td for tok in ("14a", "enwg")):
        return CanonicalKey.GRID_ENWG_14A_MODULE
    if any(tok in td for tok in ("steuerbox", "eebus", "rundsteuer", "control box")):
        return CanonicalKey.GRID_CONTROL_BOX_CONNECTION
    if item_type == "Image" and any(tok in td for tok in ("vollmacht", "power of attorney")):
        return CanonicalKey.GRID_POWER_OF_ATTORNEY_PHOTO
    if any(tok in t for tok in ("geburtsdatum", "date of birth")):
        return CanonicalKey.GRID_CUSTOMER_DOB
    if any(tok in t for tok in ("zaehlerstandort", "standort zaehler", "meter location")):
        return CanonicalKey.GRID_METER_LOCATION
    if item_type == "Checkbox" and any(
        tok in td for tok in ("fotoqualitaet", "bildqualitaet", "photo quality")
    ):
        return CanonicalKey.GRID_PHOTO_QUALITY_CHECK
    if any(
        tok in t
        for tok in ("bestandsanlage", "bestehende pv", "existing pv", "existing system")
    ):
        if item_type == "Freetext":
            return CanonicalKey.PV_GRID_EXISTING_PV_DETAILS
        if item_type in ("Radio", "Checkbox"):
            return CanonicalKey.PV_GRID_EXISTING_PV_SYSTEM

    # Building metadata.
    if any(tok in td for tok in ("denkmalschutz", "denkmalgeschuetzt", "listed", "heritage")):
        return CanonicalKey.BUILDING_IS_LISTED_HERITAGE
    if any(tok in t for tok in ("eigentumsverhaeltnis", "eigentuemer", "ownership")):
        return CanonicalKey.BUILDING_OWNERSHIP_STATUS
    if any(tok in t for tok in ("gebaeudetyp", "objekttyp", "haustyp", "property type")):
        return CanonicalKey.BUILDING_PROPERTY_TYPE

    # PV, Dachplanung, roof & scaffolding.
    if any(tok in t for tok in ("geruest", "scaffolding")):
        if item_type == "Image":
            return CanonicalKey.PV_SCAFFOLDING_AREA_PHOTO
        if item_type in ("Radio", "Checkbox"):
            return CanonicalKey.PV_SCAFFOLDING_POSSIBLE
    if any(tok in t for tok in ("dachneigung", "roof pitch")):
        return CanonicalKey.PV_ROOF_PITCH
    if any(tok in t for tok in ("dachziegel", "ziegeltyp", "dacheindeckung", "roof tile", "tile type")):
        if item_type == "Image":
            return CanonicalKey.PV_ROOF_TILE_PHOTO
        return CanonicalKey.PV_ROOF_TILE_TYPE
    if item_type == "Image" and any(
        tok in td for tok in ("dachflaeche", "dachplanung", "roof surface", "roof photo")
    ):
        return CanonicalKey.PV_ROOF_SURFACES_PHOTOS
    if any(tok in t for tok in ("anlagengroesse", "kwp", "desired system size", "system size")):
        return CanonicalKey.PV_DESIRED_SIZE_KWP
    if any(tok in td for tok in ("energiemanagement", "hems", "smart energy")):
        return CanonicalKey.PV_SMART_ENERGY_MANAGEMENT
    if any(
        tok in t
        for tok in (
            "umsetzungszeitraum",
            "zeitplan",
            "wann soll",
            "when should the project",
            "timeline",
        )
    ):
        return CanonicalKey.PV_TARGET_TIMELINE
    if any(tok in t for tok in ("vergleichsangebot", "konkurrenzangebot", "competing offer")):
        return CanonicalKey.PV_COMPETING_OFFER_RECEIVED
    if any(tok in t for tok in ("kundenwuensche", "other customer wishes")):
        return CanonicalKey.PV_OTHER_CUSTOMER_WISHES

    # Heat pump / Waermepumpe.
    if any(tok in t for tok in ("solarthermie", "solar thermal")):
        if item_type == "Image":
            return CanonicalKey.HP_SOLAR_THERMAL_PHOTO
        if item_type in ("Radio", "Checkbox"):
            return CanonicalKey.HP_HAS_SOLAR_THERMAL
    if any(tok in t for tok in ("warmwasser", "trinkwarmwasser", "hot water")):
        if item_type == "Freetext":
            return CanonicalKey.HP_HOT_WATER_MORE_INFO
        if item_type in ("Checkbox", "Radio"):
            return CanonicalKey.HP_HOT_WATER_SUPPLY
    if item_type == "Image" and any(
        tok in td
        for tok in ("bestandsheizung", "aktuelle heizung", "typenschild", "current heating")
    ):
        return CanonicalKey.HP_CURRENT_HEATING_PHOTOS
    if any(
        tok in td for tok in ("engstelle", "durchgang", "kellertreppe", "narrowest passage")
    ):
        return CanonicalKey.HP_NARROWEST_PASSAGE_DIMENSIONS
    if item_type == "Image" and any(tok in t for tok in ("wanddurchbruch", "wall penetration")):
        if any(tok in t for tok in ("aussen", "outside", "outdoor")):
            return CanonicalKey.HP_WALL_PENETRATION_OUTSIDE_PHOTO
        if any(tok in t for tok in ("innen", "inside", "indoor")):
            return CanonicalKey.HP_WALL_PENETRATION_INSIDE_PHOTO
    if item_type == "Image" and (
        is_hp_ctx or any(tok in t for tok in ("inneneinheit", "ausseneinheit", "indoor unit", "outdoor unit"))
    ):
        if any(tok in t for tok in ("ausseneinheit", "outdoor unit", "aufstellort aussen", "aussen")):
            return CanonicalKey.HP_OUTDOOR_UNIT_LOCATION_PHOTO
        if any(tok in t for tok in ("inneneinheit", "indoor unit", "aufstellort innen", "innen")):
            return CanonicalKey.HP_INDOOR_UNIT_LOCATION_PHOTO
    if any(
        tok in td
        for tok in (
            "nachbarabstand",
            "abstand zum nachbar",
            "nachbargebaeude",
            "neighbour distance",
            "neighbor distance",
            "neighbouring building",
            "neighboring building",
        )
    ):
        return CanonicalKey.HP_NEIGHBOUR_DISTANCE_BUCKET
    if item_type == "Freetext" and any(tok in t for tok in ("heizungsraum", "boiler room")):
        return CanonicalKey.HP_BOILER_ROOM_NOTES
    if item_type == "Freetext" and any(tok in t for tok in ("aussenbereich", "outdoor area")):
        return CanonicalKey.HP_OUTDOOR_AREA_NOTES

    return None


def _heuristic_domain_prefix(
    block_name: str,
    segment_name: str,
    item_type: ChecklistItemType,
    title: str,
) -> str:
    """Infer a deterministic bilingual canonical namespace prefix for unseen Reonic templates."""
    if item_type == "Signature":
        return "sig"
    if item_type in DISPLAY_ONLY_TYPES:
        return "display"
    lower_title = _normalize_de_en(title)
    lower_block = _normalize_de_en(block_name)
    lower_seg = _normalize_de_en(segment_name)

    if any(tok in lower_block for tok in ("grid", "netz", "netzbetreiber", "registration", "anmeldung")):
        if any(tok in lower_title for tok in ("apply for a meter", "zaehler beantragen")):
            return "hp_grid"
        if any(tok in lower_title for tok in ("meter cabinet", "zaehlerschrank")):
            return "electrical"
        return "grid"
    if any(
        tok in lower_title
        for tok in ("meter cabinet", "zaehlerschrank", "hausanschluss", "hak")
    ):
        return "electrical"
    if any(
        tok in lower_title
        for tok in ("listed", "heritage", "denkmalschutz", "ownership", "eigentum", "gebaeude")
    ):
        return "building"
    if any(
        tok in lower_block or tok in lower_seg
        for tok in ("heat pump", "waermepumpe", "heizung", "warmwasser")
    ) or lower_seg.startswith(("hp", "wp")):
        return "hp"
    if any(
        tok in lower_block or tok in lower_seg or tok in lower_title
        for tok in ("pv", "photovoltaik", "dachplanung", "dach", "roof", "geruest", "bestandsanlage")
    ):
        return "pv"
    return _slugify(block_name, max_len=20)


class ChecklistCompiler:
    """Validates Reonic checklists, applies verified or heuristic canonical mappings, and caches by SHA-256."""

    def __init__(self, static_mapping_path: str | Path | None = None) -> None:
        self._static_mapping_path = (
            Path(static_mapping_path)
            if static_mapping_path is not None
            else DEFAULT_STATIC_MAPPING_PATH
        )
        self._static_mapping: dict[str, Any] | None = self._load_static_mapping()
        self._static_item_signature: tuple[tuple[str, str], ...] = (
            tuple(
                (entry["item_id"], entry["item_type"])
                for entry in self._static_mapping.get("items", [])
            )
            if self._static_mapping
            else ()
        )
        self._cache: dict[str, CompiledChecklist] = {}
        self._mapper_cache: dict[tuple[str, bool], CompiledChecklist] = {}
        self._cache_lock = threading.RLock()
        self._last_compiled_var: contextvars.ContextVar[CompiledChecklist | None] = (
            contextvars.ContextVar(f"checklist_compiler_last_{id(self)}", default=None)
        )

    @property
    def _last_compiled(self) -> CompiledChecklist | None:
        return self._last_compiled_var.get()

    def _load_static_mapping(self) -> dict[str, Any] | None:
        if not self._static_mapping_path.is_file():
            return None
        return json.loads(self._static_mapping_path.read_text(encoding="utf-8"))

    def _matches_static_mapping(
        self,
        checklist: Checklist,
        template_sha256: str,
    ) -> bool:
        if self._static_mapping is None:
            return False
        if template_sha256 == self._static_mapping.get("template_sha256"):
            return True
        if not self._static_item_signature:
            return False
        current_signature = tuple(
            (item.id, item.type)
            for block in checklist.blocks
            for segment in block.segments
            for item in segment.items
        )
        return current_signature == self._static_item_signature

    def compile_file(
        self,
        path: str | Path,
        *,
        checklist_id: str | None = None,
    ) -> CompiledChecklist:
        """Load, validate, and compile a Reonic checklist JSON file from disk."""
        file_path = Path(path)
        raw_bytes = file_path.read_bytes()
        payload = json.loads(raw_bytes.decode("utf-8"))
        return self.compile(
            payload,
            raw_bytes=raw_bytes,
            checklist_id=checklist_id or file_path.stem,
        )

    def compile(
        self,
        checklist: Checklist | dict[str, Any],
        *,
        raw_bytes: bytes | None = None,
        checklist_id: str | None = None,
    ) -> CompiledChecklist:
        """Validate and compile any Reonic Checklist into a canonical CompiledChecklist."""
        model = (
            checklist
            if isinstance(checklist, Checklist)
            else Checklist.model_validate(checklist)
        )
        template_sha256 = compute_checklist_hash(model, raw_bytes=raw_bytes)
        with self._cache_lock:
            cached = self._cache.get(template_sha256)
        if cached is not None:
            self._last_compiled_var.set(cached)
            return cached

        if self._matches_static_mapping(model, template_sha256):
            compiled = self._compile_from_static_mapping(
                model,
                template_sha256=template_sha256,
                checklist_id=checklist_id,
            )
        else:
            compiled = self._compile_with_heuristics(
                model,
                template_sha256=template_sha256,
                checklist_id=checklist_id or model.name or f"custom_{template_sha256[:12]}",
            )

        with self._cache_lock:
            self._cache[template_sha256] = compiled
        self._last_compiled_var.set(compiled)
        return compiled

    def _should_use_decision_model(
        self,
        use_decision_model: bool | Literal["auto"],
        decision_fn: Callable[[str, Mapping[str, Mapping[str, Any]]], dict[str, Any]] | None,
    ) -> bool:
        if use_decision_model is True:
            return True
        if use_decision_model is False:
            return False
        if decision_fn is not None:
            return True
        return (not config.is_mock_gemini()) and bool(os.environ.get("GEMINI_API_KEY", "").strip())

    def compile_with_decision_mapper(
        self,
        checklist: Checklist | dict[str, Any],
        *,
        raw_bytes: bytes | None = None,
        checklist_id: str | None = None,
        use_decision_model: bool | Literal["auto"] = False,
        decision_fn: Callable[[str, Mapping[str, Mapping[str, Any]]], dict[str, Any]] | None = None,
        min_confidence: float = 0.65,
    ) -> CompiledChecklist:
        """Compile any Reonic checklist with optional 1-batch gemini-decision-1 semantic mapping.

        - Default ``use_decision_model=False`` stays 100% offline (<1 ms) with bilingual heuristics.
        - ``use_decision_model="auto"`` activates gemini-decision-1 only when live Gemini is enabled
          (or a ``decision_fn`` is injected).
        - Cached by ``(template_sha256, resolved_use_decision_model)`` so a heuristic compile
          never shadows an explicit decision-model compile.
        """
        model = (
            checklist
            if isinstance(checklist, Checklist)
            else Checklist.model_validate(checklist)
        )
        template_sha256 = compute_checklist_hash(model, raw_bytes=raw_bytes)
        resolved_use_dm = self._should_use_decision_model(use_decision_model, decision_fn)
        cache_key = (template_sha256, resolved_use_dm)
        with self._cache_lock:
            cached = self._mapper_cache.get(cache_key)
        if cached is not None:
            self._last_compiled_var.set(cached)
            return cached

        if self._matches_static_mapping(model, template_sha256):
            compiled = self._compile_from_static_mapping(
                model,
                template_sha256=template_sha256,
                checklist_id=checklist_id,
            )
            with self._cache_lock:
                self._cache[template_sha256] = compiled
                self._mapper_cache[cache_key] = compiled
            self._last_compiled_var.set(compiled)
            return compiled

        base = self._compile_with_heuristics(
            model,
            template_sha256=template_sha256,
            checklist_id=checklist_id or model.name or f"custom_{template_sha256[:12]}",
        )
        if not resolved_use_dm:
            with self._cache_lock:
                self._cache[template_sha256] = base
                self._mapper_cache[cache_key] = base
            self._last_compiled_var.set(base)
            return base

        # Only query gemini-decision-1 for fillable items that heuristics could not map to a CanonicalKey.
        ambiguous_items: list[CompiledItemMeta] = [
            meta
            for meta in base.items_by_id.values()
            if meta.is_fillable and not is_canonical_key(meta.canonical_key)
        ]
        if not ambiguous_items:
            with self._cache_lock:
                self._mapper_cache[cache_key] = base
            self._last_compiled_var.set(base)
            return base

        overrides = self._run_batched_decision_mapper(
            model=model,
            ambiguous_items=ambiguous_items,
            decision_fn=decision_fn,
            min_confidence=min_confidence,
        )
        compiled = (
            self._rebuild_with_key_overrides(base, overrides)
            if overrides
            else base
        )
        with self._cache_lock:
            self._mapper_cache[cache_key] = compiled
        self._last_compiled_var.set(compiled)
        return compiled

    def _run_batched_decision_mapper(
        self,
        *,
        model: Checklist,
        ambiguous_items: list[CompiledItemMeta],
        decision_fn: Callable[[str, Mapping[str, Mapping[str, Any]]], dict[str, Any]] | None,
        min_confidence: float,
    ) -> dict[str, str]:
        """Execute ONE batched gemini-decision-1 choice call over CanonicalKey + custom_other."""
        raw_criteria: dict[str, str] = {
            key.value: CANONICAL_KEY_DESCRIPTIONS[key] for key in CanonicalKey
        }
        raw_criteria[_CUSTOM_OTHER_CHOICE] = (
            "No standard canonical key matches this item; keep custom template-specific key."
        )
        sorted_criteria = {
            k: raw_criteria[k]
            for k in sorted(raw_criteria.keys(), key=lambda key: key.encode("utf-8"))
        }

        context_lines = [
            f"Reonic Checklist Template: {model.name or 'Unnamed'} (type={model.type})",
            "Unmapped fillable items to classify into a single canonical key:",
        ]
        questions: dict[str, dict[str, Any]] = {}
        q_id_to_item_id: dict[str, str] = {}

        for idx, meta in enumerate(ambiguous_items):
            part_labels = ", ".join(p.label for p in meta.parts[:6] if p.label)
            context_lines.append(
                f"[{idx}] block={meta.block_name!r} | segment={meta.segment_name!r} | "
                f"type={meta.item_type} | title={meta.title!r}"
                + (f" | description={meta.description!r}" if meta.description else "")
                + (f" | options=[{part_labels}]" if part_labels else "")
            )
            q_id = _Q_ID_DECISION_RE.sub("_", f"map_item_{idx}").strip("_")[:64]
            q_id_to_item_id[q_id] = meta.item_id
            questions[q_id] = {
                "type": "choice",
                "instructions": (
                    f"Select the best verified canonical fact key for checklist item [{idx}] "
                    f"(title={meta.title!r}, type={meta.item_type}, block={meta.block_name!r}). "
                    f"Choose '{_CUSTOM_OTHER_CHOICE}' if none matches closely."
                ),
                "criteria": sorted_criteria,
            }

        input_text = "\n".join(context_lines)
        fallback_errors: tuple[type[BaseException], ...] = (
            RuntimeError,
            ValueError,
            OSError,
            KeyError,
            TypeError,
            TimeoutError,
        )
        try:
            from google.genai.errors import APIError

            fallback_errors = (*fallback_errors, APIError)
        except ImportError:
            pass
        try:
            if decision_fn is not None:
                resp = decision_fn(input_text, questions)
            else:
                from app.clients.gemini import decide

                resp = decide(input_text, questions)
        except fallback_errors as exc:
            log.warning("checklist_compiler.decision_mapper fallback_to_heuristics error=%s", type(exc).__name__)
            return {}

        answers = resp.get("answers") if isinstance(resp, Mapping) else None
        if not isinstance(answers, Mapping):
            return {}

        overrides: dict[str, str] = {}
        for q_id, item_id in q_id_to_item_id.items():
            ans = answers.get(q_id)
            if not isinstance(ans, Mapping):
                continue
            choice = str(ans.get("choice") or "").strip()
            confidence = float(ans.get("confidence") or 0.0)
            if choice in ALL_CANONICAL_KEYS and confidence >= min_confidence:
                overrides[item_id] = choice
        return overrides

    def _rebuild_with_key_overrides(
        self,
        base: CompiledChecklist,
        overrides: dict[str, str],
    ) -> CompiledChecklist:
        """Rebuild CompiledChecklist indices cleanly after applying decision-mapper overrides."""
        items_by_id: dict[str, CompiledItemMeta] = {}
        image_slots: list[CompiledImageSlot] = []
        canonical_to_items: dict[str, list[str]] = {}
        canonical_to_targets: dict[str, list[tuple[str, str | None]]] = {}
        slot_key_to_targets: dict[str, list[tuple[str, str]]] = {}

        # Count occurrences of each final canonical key to flag duplicate targets cleanly.
        key_counts: dict[str, int] = {}
        for item_id, meta in base.items_by_id.items():
            final_key = overrides.get(item_id, meta.canonical_key)
            key_counts[final_key] = key_counts.get(final_key, 0) + 1

        for item_id, meta in base.items_by_id.items():
            final_key = overrides.get(item_id, meta.canonical_key)
            updated_meta = CompiledItemMeta(
                item_id=meta.item_id,
                canonical_key=final_key,
                block_index=meta.block_index,
                block_name=meta.block_name,
                segment_index=meta.segment_index,
                segment_name=meta.segment_name,
                item_index=meta.item_index,
                item_type=meta.item_type,
                title=meta.title,
                description=meta.description,
                required=meta.required,
                is_fillable=meta.is_fillable,
                is_signature=meta.is_signature,
                is_display_only=meta.is_display_only,
                is_duplicate_target=key_counts[final_key] > 1,
                parts=meta.parts,
            )
            items_by_id[item_id] = updated_meta
            canonical_to_items.setdefault(final_key, []).append(item_id)

            if meta.item_type == "Image":
                for part in meta.parts:
                    slot_key = f"slot.{_slugify(part.label or meta.title)}"
                    image_slots.append(
                        CompiledImageSlot(
                            slot_key=slot_key,
                            canonical_key=final_key,
                            item_id=item_id,
                            part_id=part.part_id,
                            block_index=meta.block_index,
                            segment_index=meta.segment_index,
                            item_title=meta.title,
                            part_title=part.label,
                            required=part.required,
                            max_attachments=part.max_attachments or 10,
                            allowed_attachment_type=part.allowed_attachment_type or "Image",
                        )
                    )
                    canonical_to_targets.setdefault(final_key, []).append((item_id, part.part_id))
                    slot_key_to_targets.setdefault(slot_key, []).append((item_id, part.part_id))
            else:
                canonical_to_targets.setdefault(final_key, []).append((item_id, None))

        duplicate_groups = {
            key: list(ids)
            for key, ids in canonical_to_items.items()
            if len(ids) > 1
        }
        for dup_ids in duplicate_groups.values():
            for dup_id in dup_ids:
                existing_meta = items_by_id[dup_id]
                if not existing_meta.is_duplicate_target:
                    items_by_id[dup_id] = replace(existing_meta, is_duplicate_target=True)
        return CompiledChecklist(
            checklist=base.checklist,
            checklist_id=base.checklist_id,
            template_sha256=base.template_sha256,
            used_static_mapping=base.used_static_mapping,
            items_by_id=items_by_id,
            image_slots=image_slots,
            canonical_to_items=canonical_to_items,
            canonical_to_targets=canonical_to_targets,
            slot_key_to_targets=slot_key_to_targets,
            duplicate_groups=duplicate_groups,
        )

    def _compile_from_static_mapping(
        self,
        checklist: Checklist,
        *,
        template_sha256: str,
        checklist_id: str | None,
    ) -> CompiledChecklist:
        if self._static_mapping is None:
            raise RuntimeError("Static mapping not loaded")
        static_items_by_id = {
            entry["item_id"]: entry for entry in self._static_mapping.get("items", [])
        }
        static_slots_by_part_id = {
            slot["part_id"]: slot for slot in self._static_mapping.get("image_slots", [])
        }
        duplicate_item_ids: set[str] = set()
        for group in self._static_mapping.get("duplicate_groups", {}).values():
            duplicate_item_ids.update(group.get("item_ids", []))

        items_by_id: dict[str, CompiledItemMeta] = {}
        image_slots: list[CompiledImageSlot] = []
        canonical_to_items: dict[str, list[str]] = {}
        canonical_to_targets: dict[str, list[tuple[str, str | None]]] = {}
        slot_key_to_targets: dict[str, list[tuple[str, str]]] = {}

        for b_idx, block in enumerate(checklist.blocks):
            for s_idx, segment in enumerate(block.segments):
                for i_idx, item in enumerate(segment.items):
                    static_entry = static_items_by_id[item.id]
                    canonical_key = str(static_entry["canonical_key"])
                    parts = _extract_parts(item)
                    meta = CompiledItemMeta(
                        item_id=item.id,
                        canonical_key=canonical_key,
                        block_index=b_idx,
                        block_name=block.name,
                        segment_index=s_idx,
                        segment_name=segment.name,
                        item_index=i_idx,
                        item_type=item.type,
                        title=item.title,
                        description=_item_description(item),
                        required=_item_required(item),
                        is_fillable=item.type in FILLABLE_TYPES,
                        is_signature=item.type == "Signature",
                        is_display_only=item.type in DISPLAY_ONLY_TYPES,
                        is_duplicate_target=item.id in duplicate_item_ids,
                        parts=parts,
                    )
                    items_by_id[item.id] = meta
                    canonical_to_items.setdefault(canonical_key, []).append(item.id)

                    if isinstance(item, ImageItem):
                        for part in item.parts:
                            slot_entry = static_slots_by_part_id[part.id]
                            slot_key = str(slot_entry["slot_key"])
                            image_slots.append(
                                CompiledImageSlot(
                                    slot_key=slot_key,
                                    canonical_key=canonical_key,
                                    item_id=item.id,
                                    part_id=part.id,
                                    block_index=b_idx,
                                    segment_index=s_idx,
                                    item_title=item.title,
                                    part_title=part.title,
                                    required=part.required,
                                    max_attachments=part.maxAttachments,
                                    allowed_attachment_type=part.allowedAttachmentType,
                                )
                            )
                            canonical_to_targets.setdefault(canonical_key, []).append(
                                (item.id, part.id)
                            )
                            slot_key_to_targets.setdefault(slot_key, []).append(
                                (item.id, part.id)
                            )
                    else:
                        canonical_to_targets.setdefault(canonical_key, []).append(
                            (item.id, None)
                        )

        duplicate_groups = {
            key: list(ids)
            for key, ids in canonical_to_items.items()
            if len(ids) > 1
        }
        for dup_ids in duplicate_groups.values():
            for dup_id in dup_ids:
                existing_meta = items_by_id[dup_id]
                if not existing_meta.is_duplicate_target:
                    items_by_id[dup_id] = replace(existing_meta, is_duplicate_target=True)
        return CompiledChecklist(
            checklist=checklist,
            checklist_id=checklist_id
            or str(self._static_mapping.get("checklist_id", "reonic_h360_offer_en")),
            template_sha256=template_sha256,
            used_static_mapping=True,
            items_by_id=items_by_id,
            image_slots=image_slots,
            canonical_to_items=canonical_to_items,
            canonical_to_targets=canonical_to_targets,
            slot_key_to_targets=slot_key_to_targets,
            duplicate_groups=duplicate_groups,
        )

    def _compile_with_heuristics(
        self,
        checklist: Checklist,
        *,
        template_sha256: str,
        checklist_id: str,
    ) -> CompiledChecklist:
        items_by_id: dict[str, CompiledItemMeta] = {}
        image_slots: list[CompiledImageSlot] = []
        canonical_to_items: dict[str, list[str]] = {}
        canonical_to_targets: dict[str, list[tuple[str, str | None]]] = {}
        slot_key_to_targets: dict[str, list[tuple[str, str]]] = {}

        # Count occurrences of (item_type, normalized_title) across distinct blocks
        # so exact cross-block fillable duplicates automatically share one canonical key.
        title_blocks: dict[tuple[str, str], set[int]] = {}
        for b_idx, block in enumerate(checklist.blocks):
            for segment in block.segments:
                for item in segment.items:
                    if item.type in FILLABLE_TYPES:
                        norm = (item.type, _slugify(item.title))
                        title_blocks.setdefault(norm, set()).add(b_idx)

        seen_non_dup_keys: dict[str, int] = {}
        seen_canonical_in_block: dict[tuple[int, str], int] = {}

        for b_idx, block in enumerate(checklist.blocks):
            for s_idx, segment in enumerate(block.segments):
                for i_idx, item in enumerate(segment.items):
                    slug = _slugify(item.title)
                    desc = _item_description(item)
                    matched_canonical = _match_bilingual_canonical_key(
                        block.name,
                        segment.name,
                        item.type,
                        item.title,
                        desc,
                    )
                    is_cross_block_dup = (
                        item.type in FILLABLE_TYPES
                        and len(title_blocks.get((item.type, slug), set())) > 1
                    )
                    if matched_canonical is not None:
                        block_key = (b_idx, matched_canonical.value)
                        in_block_count = seen_canonical_in_block.get(block_key, 0)
                        seen_canonical_in_block[block_key] = in_block_count + 1
                        if in_block_count == 0:
                            canonical_key = matched_canonical.value
                        else:
                            canonical_key = f"{matched_canonical.value}_{in_block_count + 1}"
                    elif is_cross_block_dup:
                        canonical_key = f"shared.{slug}"
                    else:
                        prefix = _heuristic_domain_prefix(
                            block.name, segment.name, item.type, item.title
                        )
                        base_key = f"{prefix}.{slug}"
                        count = seen_non_dup_keys.get(base_key, 0)
                        seen_non_dup_keys[base_key] = count + 1
                        canonical_key = base_key if count == 0 else f"{base_key}_{count + 1}"

                    parts = _extract_parts(item)
                    meta = CompiledItemMeta(
                        item_id=item.id,
                        canonical_key=canonical_key,
                        block_index=b_idx,
                        block_name=block.name,
                        segment_index=s_idx,
                        segment_name=segment.name,
                        item_index=i_idx,
                        item_type=item.type,
                        title=item.title,
                        description=desc,
                        required=_item_required(item),
                        is_fillable=item.type in FILLABLE_TYPES,
                        is_signature=item.type == "Signature",
                        is_display_only=item.type in DISPLAY_ONLY_TYPES,
                        is_duplicate_target=is_cross_block_dup,
                        parts=parts,
                    )
                    items_by_id[item.id] = meta
                    canonical_to_items.setdefault(canonical_key, []).append(item.id)

                    if isinstance(item, ImageItem):
                        for part in item.parts:
                            slot_key = f"slot.{_slugify(part.title or item.title)}"
                            image_slots.append(
                                CompiledImageSlot(
                                    slot_key=slot_key,
                                    canonical_key=canonical_key,
                                    item_id=item.id,
                                    part_id=part.id,
                                    block_index=b_idx,
                                    segment_index=s_idx,
                                    item_title=item.title,
                                    part_title=part.title,
                                    required=part.required,
                                    max_attachments=part.maxAttachments,
                                    allowed_attachment_type=part.allowedAttachmentType,
                                )
                            )
                            canonical_to_targets.setdefault(canonical_key, []).append(
                                (item.id, part.id)
                            )
                            slot_key_to_targets.setdefault(slot_key, []).append(
                                (item.id, part.id)
                            )
                    else:
                        canonical_to_targets.setdefault(canonical_key, []).append(
                            (item.id, None)
                        )

        duplicate_groups = {
            key: list(ids)
            for key, ids in canonical_to_items.items()
            if len(ids) > 1
        }
        for dup_ids in duplicate_groups.values():
            for dup_id in dup_ids:
                existing_meta = items_by_id[dup_id]
                if not existing_meta.is_duplicate_target:
                    items_by_id[dup_id] = replace(existing_meta, is_duplicate_target=True)
        return CompiledChecklist(
            checklist=checklist,
            checklist_id=checklist_id,
            template_sha256=template_sha256,
            used_static_mapping=False,
            items_by_id=items_by_id,
            image_slots=image_slots,
            canonical_to_items=canonical_to_items,
            canonical_to_targets=canonical_to_targets,
            slot_key_to_targets=slot_key_to_targets,
            duplicate_groups=duplicate_groups,
        )

    def evaluate_visibility(
        self,
        checklist: Checklist | CompiledChecklist,
        filled_parts: set[tuple[str, str]],
    ) -> dict[str, bool]:
        """Evaluate O(N) backward-scoped ConditionalAction visibility on a checklist."""
        target = checklist.checklist if isinstance(checklist, CompiledChecklist) else checklist
        return evaluate_visibility(target, filled_parts)

    def project_canonical_fact(
        self,
        canonical_key: str,
        *,
        compiled: CompiledChecklist | None = None,
        part_label: str | None = None,
    ) -> list[tuple[str, str | None]]:
        """Project a canonical fact key onto all mapped (item_id, part_id) UUIDs."""
        active = compiled or self._last_compiled
        if active is not None:
            return active.project_canonical_fact(canonical_key, part_label=part_label)
        if self._static_mapping is None:
            return []

        # Fallback projection directly from static mapping when compile() was not called yet.
        slot_matches = [
            (str(slot["item_id"]), str(slot["part_id"]))
            for slot in self._static_mapping.get("image_slots", [])
            if slot.get("slot_key") == canonical_key
        ]
        if slot_matches:
            return slot_matches

        item_ids = self._static_mapping.get("canonical_to_items", {}).get(canonical_key, [])
        if not item_ids:
            return []
        static_items = {
            entry["item_id"]: entry for entry in self._static_mapping.get("items", [])
        }
        targets: list[tuple[str, str | None]] = []
        needle = part_label.strip().lower() if part_label is not None else None
        for item_id in item_ids:
            entry = static_items.get(item_id)
            if entry is None:
                continue
            if needle is not None:
                for part in entry.get("parts", []):
                    if str(part.get("label", "")).strip().lower() == needle:
                        targets.append((item_id, str(part["part_id"])))
                        break
            elif entry.get("item_type") == "Image":
                for part in entry.get("parts", []):
                    targets.append((item_id, str(part["part_id"])))
            else:
                targets.append((item_id, None))
        return targets
