"""Any-Reonic Checklist compiler, canonical mapper, and O(N) ConditionalAction DAG evaluator."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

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
) -> bool:
    """Evaluate a single Reonic ConditionalAction using backward item visibility."""
    if action is None:
        return True
    cond = action.condition
    # Parts of a hidden item count as not filled per Reonic checklist.types.ts.
    target_visible = item_visibility.get(cond.itemId, False)
    effective_filled = target_visible and ((cond.itemId, cond.partId) in filled_parts)
    condition_holds = effective_filled == cond.filled
    if action.action == "show":
        return condition_holds
    return not condition_holds


def evaluate_visibility(
    checklist: Checklist,
    filled_parts: set[tuple[str, str]],
) -> dict[str, bool]:
    """O(N) backward-scoped ConditionalAction DAG evaluator (Block -> Segment -> Item).

    Hidden parents cascade to all child segments and items.
    Parts belonging to a hidden item count as filled=False for downstream conditions.
    Supports Checkbox, Radio, and Image partFilled triggers.
    """
    item_visibility: dict[str, bool] = {}
    for block in checklist.blocks:
        block_visible = _eval_condition(
            block.conditionalAction, item_visibility, filled_parts
        )
        for segment in block.segments:
            segment_visible = block_visible and _eval_condition(
                segment.conditionalAction, item_visibility, filled_parts
            )
            for item in segment.items:
                item_visible = segment_visible and _eval_condition(
                    item.conditionalAction, item_visibility, filled_parts
                )
                item_visibility[item.id] = item_visible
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


def _heuristic_domain_prefix(
    block_name: str,
    segment_name: str,
    item_type: ChecklistItemType,
    title: str,
) -> str:
    """Infer a deterministic canonical namespace prefix for unseen Reonic templates."""
    if item_type == "Signature":
        return "sig"
    if item_type in DISPLAY_ONLY_TYPES:
        return "display"
    lower_title = title.lower()
    lower_block = block_name.lower()
    lower_seg = segment_name.lower()

    if "grid" in lower_block or "netz" in lower_block or "registration" in lower_block:
        if "apply for a meter" in lower_title:
            return "hp_grid"
        if "meter cabinet" in lower_title:
            return "electrical"
        return "grid"
    if "meter cabinet" in lower_title or "zählerschrank" in lower_title or "hak" in lower_title:
        return "electrical"
    if "listed" in lower_title or "heritage" in lower_title or "ownership" in lower_title:
        return "building"
    if "heat pump" in lower_block or lower_seg.startswith("hp"):
        return "hp"
    if "pv" in lower_block or lower_seg.startswith("pv") or "roof" in lower_title:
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
        self._last_compiled: CompiledChecklist | None = None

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
        if template_sha256 in self._cache:
            cached = self._cache[template_sha256]
            self._last_compiled = cached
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

        self._cache[template_sha256] = compiled
        self._last_compiled = compiled
        return compiled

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

        for b_idx, block in enumerate(checklist.blocks):
            for s_idx, segment in enumerate(block.segments):
                for i_idx, item in enumerate(segment.items):
                    slug = _slugify(item.title)
                    is_cross_block_dup = (
                        item.type in FILLABLE_TYPES
                        and len(title_blocks.get((item.type, slug), set())) > 1
                    )
                    prefix = _heuristic_domain_prefix(
                        block.name, segment.name, item.type, item.title
                    )
                    if is_cross_block_dup:
                        canonical_key = f"shared.{slug}"
                    else:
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
                        description=_item_description(item),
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
