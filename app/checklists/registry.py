"""Modular checklist template registry & JSON-on-disk visit store.

Templates are discovered automatically from:
1. `data/reonic/checklist/examples/*.json` (gitignored Reonic hackathon templates, e.g. checklist.example.en.json)
2. `app/checklists/templates/*.json` (repo-tracked modular templates & custom extensions)
3. Optional `CHECKLIST_TEMPLATES_DIR` env var for external / runtime templates

Any template can be queried in full or filtered by block names, and extended at runtime
with new blocks, segments, or items without modifying pipeline code.
"""

from __future__ import annotations

import json
import os
import re
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path

from app.checklists.models import (
    AddBlockRequest,
    AddItemRequest,
    AddSegmentRequest,
    BlockDef,
    ChecklistTemplate,
    ChecklistVisit,
    CreateTemplateRequest,
    EvidenceEntry,
    ItemDef,
    ItemState,
    ItemUpdateRequest,
    ReonicStrictExport,
    SegmentDef,
    SourceHint,
    TemplateSummary,
    VisitChecklistSummary,
    VisitListEntry,
)

SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)

_TRANSCRIPT_ONLY_CUES = (
    "desired system size",
    "smart energy management",
    "when should the project",
    "competing offer",
    "other customer wishes",
    "heritage",
    "listed",
    "ownership",
    "date of birth",
    "14a enwg",
    "reduced grid fees",
    "control box",
    "meters need merging",
    "apply for a meter",
)

_PHOTO_ONLY_CUES = ("photo quality check",)


def utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _atomic_write_json(path: Path, payload: object, *, mode: int = 0o600) -> None:
    """Write JSON atomically via a private temp file and os.replace to prevent torn reads."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp_path = path.parent / f".{path.name}.{uuid.uuid4().hex}.tmp"
    encoded = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
        os.replace(tmp_path, path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def validate_safe_id(raw: str, label: str = "id") -> str:
    if not SAFE_ID_RE.match(raw):
        raise ValueError(f"Invalid {label}: must match {SAFE_ID_RE.pattern}")
    return raw


def infer_item_metadata(item: ItemDef) -> tuple[SourceHint, bool]:
    """Infer data source hint and whether AI auto-fill is allowed for any checklist item."""
    if item.type in ("Title", "Description"):
        return "layout", False
    if item.type == "Signature":
        return "human", False
    if item.type == "Image":
        return "photo", False

    title_low = f"{item.title} {item.description}".lower()
    if any(cue in title_low for cue in _PHOTO_ONLY_CUES):
        return "photo", False
    if any(cue in title_low for cue in _TRANSCRIPT_ONLY_CUES):
        return "transcript", True
    return "both", True


def enrich_template(template: ChecklistTemplate) -> ChecklistTemplate:
    """Populate modular metadata (`source_hint`, `fillable_by_ai`) across all items."""
    for block in template.blocks:
        for segment in block.segments:
            for item in segment.items:
                hint, fillable = infer_item_metadata(item)
                if item.source_hint is None:
                    item.source_hint = hint
                if item.fillable_by_ai is None:
                    item.fillable_by_ai = fillable
    return template


def summarize_template(template: ChecklistTemplate) -> TemplateSummary:
    seg_count = 0
    item_count = 0
    fillable_count = 0
    photo_slots = 0
    sig_count = 0
    for block in template.blocks:
        seg_count += len(block.segments)
        for seg in block.segments:
            item_count += len(seg.items)
            for item in seg.items:
                if item.fillable_by_ai:
                    fillable_count += 1
                if item.type == "Image":
                    photo_slots += max(1, len(item.parts))
                elif item.type == "Signature":
                    sig_count += 1
    return TemplateSummary(
        id=template.id,
        name=template.name,
        type=template.type,
        version=template.version,
        source=template.source,
        block_count=len(template.blocks),
        segment_count=seg_count,
        item_count=item_count,
        fillable_item_count=fillable_count,
        photo_slot_count=photo_slots,
        signature_count=sig_count,
        block_names=[b.name for b in template.blocks],
    )


def compute_visit_summary(visit: ChecklistVisit) -> VisitChecklistSummary:
    active = list(visit.items.values())
    filled = sum(1 for i in active if i.status == "filled")
    missing = sum(1 for i in active if i.status == "missing")
    conflict = sum(1 for i in active if i.status == "conflict")
    needs_human = sum(1 for i in active if i.status == "needs_human")
    req_missing = sum(1 for i in active if i.required and i.status in ("missing", "conflict"))
    total = len(active)
    pct = round((filled / total) * 100.0, 1) if total else 0.0
    return VisitChecklistSummary(
        total_active_items=total,
        filled_items=filled,
        missing_items=missing,
        conflict_items=conflict,
        needs_human_items=needs_human,
        required_missing_items=req_missing,
        completion_pct=pct,
        open_flags_count=len(visit.flags),
    )


def _slug_from_filename(path: Path) -> tuple[str, str]:
    stem = path.stem.lower()
    if stem == "checklist.example.en":
        return "reonic_h360_offer_en", "Reonic Offer Consultation Checklist (EN)"
    slug = re.sub(r"[^a-z0-9_-]+", "_", stem).strip("_") or "template"
    return slug[:64], path.stem.replace(".", " ").replace("_", " ").title()


class ChecklistRegistry:
    """Modular registry for templates and runtime checklist visits (JSON on disk)."""

    def __init__(
        self,
        *,
        reonic_dir: Path | None = None,
        builtin_dir: Path | None = None,
        custom_templates_dir: Path | None = None,
        visits_dir: Path | None = None,
    ) -> None:
        repo_root = Path(__file__).resolve().parent.parent.parent
        self.reonic_dir = reonic_dir or (repo_root / "data" / "reonic" / "checklist" / "examples")
        self.builtin_dir = builtin_dir or (Path(__file__).resolve().parent / "templates")
        env_tpl = os.environ.get("CHECKLIST_TEMPLATES_DIR", "").strip()
        self.custom_templates_dir = custom_templates_dir or (
            Path(env_tpl) if env_tpl else (repo_root / "cache" / "checklists" / "templates")
        )
        env_visits = os.environ.get("VISITS_STORAGE_DIR", "").strip()
        self.visits_dir = visits_dir or (
            Path(env_visits) if env_visits else (repo_root / "cache" / "checklists" / "visits")
        )
        self._templates: dict[str, ChecklistTemplate] = {}
        self._locks_guard = threading.Lock()
        self._visit_locks: dict[str, threading.Lock] = {}
        self._template_lock = threading.Lock()
        self.reload_templates()

    def visit_lock(self, visit_id: str) -> threading.Lock:
        """Return a per-visit lock serializing read-modify-write operations safely."""
        with self._locks_guard:
            lock = self._visit_locks.get(visit_id)
            if lock is None:
                lock = threading.Lock()
                self._visit_locks[visit_id] = lock
            return lock

    def reload_templates(self) -> None:
        self._templates.clear()
        # Load built-in starter first, then Reonic official templates, then runtime custom overrides.
        sources = [
            (self.builtin_dir, "builtin"),
            (self.reonic_dir, "reonic"),
            (self.custom_templates_dir, "custom"),
        ]
        for directory, source_label in sources:
            if not directory.exists() or not directory.is_dir():
                continue
            for path in sorted(directory.glob("*.json")):
                raw = json.loads(path.read_text(encoding="utf-8"))
                default_id, default_name = _slug_from_filename(path)
                tpl_id = str(raw.get("id") or default_id)
                tpl_name = str(raw.get("name") or default_name)
                tpl = ChecklistTemplate.model_validate(
                    {
                        **raw,
                        "id": tpl_id,
                        "name": tpl_name,
                        "source": source_label,
                    }
                )
                self._templates[tpl.id] = enrich_template(tpl)

    def list_templates(self) -> list[TemplateSummary]:
        return [summarize_template(t) for t in self._templates.values()]

    def get_template(self, template_id: str, *, blocks: list[str] | None = None) -> ChecklistTemplate:
        if template_id == "default":
            if "reonic_h360_offer_en" in self._templates:
                template_id = "reonic_h360_offer_en"
            elif self._templates:
                template_id = next(iter(self._templates))
        validate_safe_id(template_id, "template_id")
        tpl = self._templates.get(template_id)
        if tpl is None:
            raise KeyError(f"Template not found: {template_id}")
        copy = tpl.model_copy(deep=True)
        if blocks:
            wanted = {b.strip().lower() for b in blocks if b.strip()}
            copy.blocks = [b for b in copy.blocks if b.name.lower() in wanted]
        return copy

    def _persist_custom_template(self, tpl: ChecklistTemplate) -> None:
        validate_safe_id(tpl.id, "template_id")
        self.custom_templates_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        root = self.custom_templates_dir.resolve()
        target = (root / f"{tpl.id}.json").resolve()
        if not target.is_relative_to(root):
            raise ValueError("Template path escapes storage root.")
        _atomic_write_json(target, tpl.model_dump(mode="json", exclude_none=True), mode=0o600)

    def create_template(self, req: CreateTemplateRequest) -> ChecklistTemplate:
        validate_safe_id(req.id, "template_id")
        tpl = enrich_template(
            ChecklistTemplate(
                id=req.id,
                name=req.name,
                type=req.type,
                version=req.version,
                source="custom",
                blocks=req.blocks,
            )
        )
        self._templates[tpl.id] = tpl
        self._persist_custom_template(tpl)
        return tpl.model_copy(deep=True)

    def add_block(self, template_id: str, req: AddBlockRequest) -> ChecklistTemplate:
        tpl = self.get_template(template_id)
        block = BlockDef(
            name=req.name,
            textColor=req.textColor,
            backgroundColor=req.backgroundColor,
            segments=req.segments,
        )
        tpl.blocks.append(block)
        tpl.source = "custom"
        tpl = enrich_template(tpl)
        self._templates[tpl.id] = tpl
        self._persist_custom_template(tpl)
        return tpl.model_copy(deep=True)

    def add_segment(self, template_id: str, block_index: int, req: AddSegmentRequest) -> ChecklistTemplate:
        tpl = self.get_template(template_id)
        if not (0 <= block_index < len(tpl.blocks)):
            raise IndexError(f"block_index {block_index} out of range (0..{len(tpl.blocks) - 1})")
        block = tpl.blocks[block_index]
        seg = SegmentDef(
            name=req.name,
            textColor=req.textColor or block.textColor,
            backgroundColor=req.backgroundColor or block.backgroundColor,
            items=req.items,
        )
        block.segments.append(seg)
        tpl.source = "custom"
        tpl = enrich_template(tpl)
        self._templates[tpl.id] = tpl
        self._persist_custom_template(tpl)
        return tpl.model_copy(deep=True)

    def add_item(
        self,
        template_id: str,
        block_index: int,
        segment_index: int,
        req: AddItemRequest,
    ) -> ChecklistTemplate:
        tpl = self.get_template(template_id)
        if not (0 <= block_index < len(tpl.blocks)):
            raise IndexError(f"block_index {block_index} out of range")
        block = tpl.blocks[block_index]
        if not (0 <= segment_index < len(block.segments)):
            raise IndexError(f"segment_index {segment_index} out of range")
        item = ItemDef.model_validate(req.model_dump())
        block.segments[segment_index].items.append(item)
        tpl.source = "custom"
        tpl = enrich_template(tpl)
        self._templates[tpl.id] = tpl
        self._persist_custom_template(tpl)
        return tpl.model_copy(deep=True)

    # ---- Runtime Visit Persistence ----

    def _visit_path(self, visit_id: str) -> Path:
        validate_safe_id(visit_id, "visit_id")
        self.visits_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        root = self.visits_dir.resolve()
        target = (root / f"{visit_id}.json").resolve()
        if not target.is_relative_to(root):
            raise ValueError("Visit path escapes storage root.")
        return target

    def save_visit(self, visit: ChecklistVisit) -> ChecklistVisit:
        visit.summary = compute_visit_summary(visit)
        path = self._visit_path(visit.visit_id)
        _atomic_write_json(path, visit.model_dump(mode="json"), mode=0o600)
        return visit

    def create_visit(
        self,
        *,
        visit_id: str | None = None,
        template_id: str = "reonic_h360_offer_en",
        blocks: list[str] | None = None,
    ) -> ChecklistVisit:
        resolved_visit_id = validate_safe_id(
            visit_id or f"visit-{uuid.uuid4().hex[:8]}", "visit_id"
        )
        tpl = self.get_template(template_id, blocks=blocks)
        now = utc_now()
        items: dict[str, ItemState] = {}
        for block in tpl.blocks:
            for seg in block.segments:
                for item in seg.items:
                    if item.type in ("Title", "Description"):
                        continue
                    hint, fillable = infer_item_metadata(item)
                    is_sig = item.type == "Signature"
                    req = item.required or any(bool(p.required) for p in item.parts)
                    items[item.id] = ItemState(
                        item_id=item.id,
                        item_type=item.type,
                        block_name=block.name,
                        segment_name=seg.name,
                        title=item.title,
                        required=req,
                        source_hint=item.source_hint or hint,
                        fillable_by_ai=item.fillable_by_ai if item.fillable_by_ai is not None else fillable,
                        status="needs_human" if is_sig else "missing",
                        value=[] if item.type == "Image" else None,
                        note="Signature requires human confirmation (AI locked)." if is_sig else None,
                        updated_at=now,
                    )

        visit = ChecklistVisit(
            visit_id=resolved_visit_id,
            template_id=tpl.id,
            checklist_type=tpl.type,
            revision=1,
            created_at=now,
            updated_at=now,
            template=tpl,
            items=items,
            flags=[],
            transcript_segments=[],
            summary=VisitChecklistSummary(
                total_active_items=0,
                filled_items=0,
                missing_items=0,
                conflict_items=0,
                needs_human_items=0,
                required_missing_items=0,
                completion_pct=0.0,
                open_flags_count=0,
            ),
        )
        return self.save_visit(visit)

    def get_visit(self, visit_id: str) -> ChecklistVisit:
        path = self._visit_path(visit_id)
        if not path.exists():
            raise KeyError(f"Visit not found: {visit_id}")
        return ChecklistVisit.model_validate(json.loads(path.read_text(encoding="utf-8")))

    def delete_visit(self, visit_id: str) -> bool:
        """Delete a persisted checklist visit JSON file and clean up its per-visit lock."""
        validate_safe_id(visit_id, "visit_id")
        removed = False
        with self.visit_lock(visit_id):
            if self.visits_dir.exists():
                root = self.visits_dir.resolve()
                target = (root / f"{visit_id}.json").resolve()
                if target == root or target.parent != root or not target.is_relative_to(root):
                    raise ValueError("Visit path escapes storage root.")
                if target.is_file():
                    target.unlink()
                    removed = True
        with self._locks_guard:
            self._visit_locks.pop(visit_id, None)
        return removed

    def list_visits(self) -> list[VisitListEntry]:
        if not self.visits_dir.exists():
            return []
        entries: list[VisitListEntry] = []
        for path in sorted(self.visits_dir.glob("*.json")):
            visit = ChecklistVisit.model_validate(json.loads(path.read_text(encoding="utf-8")))
            entries.append(
                VisitListEntry(
                    visit_id=visit.visit_id,
                    template_id=visit.template_id,
                    checklist_type=visit.checklist_type,
                    revision=visit.revision,
                    created_at=visit.created_at,
                    updated_at=visit.updated_at,
                    summary=visit.summary,
                )
            )
        return entries

    def update_item(self, visit_id: str, item_id: str, req: ItemUpdateRequest) -> ChecklistVisit:
        with self.visit_lock(visit_id):
            visit = self.get_visit(visit_id)
            state = visit.items.get(item_id)
            if state is None:
                raise KeyError(f"Item not found in visit: {item_id}")

            item_def = _find_item_def(visit.template, item_id)
            if item_def is None:
                raise KeyError(f"Item definition missing: {item_id}")

            now = utc_now()
            if req.unlock:
                state.locked_by_user = False
            else:
                state.locked_by_user = True

            if item_def.type == "Radio" and req.selected_part_id is not None:
                part = next((p for p in item_def.parts if p.id == req.selected_part_id), None)
                if part is None:
                    raise ValueError(f"selected_part_id {req.selected_part_id!r} not valid for item {item_id}")
                state.selected_part_id = part.id
                state.value = part.display_label
                state.status = req.status or "filled"
            elif item_def.type == "Checkbox" and req.selected_part_ids is not None:
                part_map = {p.id: p for p in item_def.parts}
                invalid = [pid for pid in req.selected_part_ids if pid not in part_map]
                if invalid:
                    raise ValueError(f"Invalid checkbox part_ids: {invalid}")
                state.selected_part_ids = list(dict.fromkeys(req.selected_part_ids))
                state.value = [part_map[pid].display_label for pid in state.selected_part_ids]
                state.status = req.status or ("filled" if state.selected_part_ids else "missing")
            elif item_def.type in ("Freetext", "Signature") and req.text_value is not None:
                cleaned = req.text_value.strip()
                state.text_value = cleaned or None
                state.value = state.text_value
                state.status = req.status or ("filled" if cleaned else "missing")
            elif item_def.type == "Image" and req.attachment_ids is not None:
                state.attachment_ids = list(dict.fromkeys(req.attachment_ids))
                state.value = list(state.attachment_ids)
                state.status = req.status or ("filled" if state.attachment_ids else "missing")
            elif req.status is not None:
                state.status = req.status

            if req.note is not None:
                state.note = req.note
            # Clearing an item back to missing unlocks it so Voice AI can fill it again.
            if (
                state.status == "missing"
                and not state.selected_part_id
                and not state.selected_part_ids
                and not state.text_value
            ):
                state.locked_by_user = False
            state.source = "user"
            state.confidence = 1.0
            state.updated_at = now
            state.evidence.append(
                EvidenceEntry(
                    type="user",
                    fact_id=f"u-{visit.revision + 1}-{item_id[:8]}",
                    text=f"Updated by {req.actor}: {state.value}",
                )
            )
            # Clear conflict flags for this item once resolved by a human.
            if state.status != "conflict":
                visit.flags = [f for f in visit.flags if not (f.kind == "conflict" and f.item_id == item_id)]

            visit.revision += 1
            visit.updated_at = now
            return self.save_visit(visit)

    def export_reonic_strict(self, visit_id: str) -> ReonicStrictExport:
        """Zero-leakage export containing strictly verbatim Reonic item & part UUIDs."""
        visit = self.get_visit(visit_id)
        answers: dict[str, dict] = {}
        for block in visit.template.blocks:
            for seg in block.segments:
                for item in seg.items:
                    if item.type in ("Title", "Description") or not UUID_RE.match(item.id):
                        continue
                    st = visit.items.get(item.id)
                    if st is None:
                        continue
                    is_na = st.status == "not_applicable"
                    if item.type == "Radio":
                        sel = st.selected_part_id if (st.selected_part_id and UUID_RE.match(st.selected_part_id)) else None
                        answers[item.id] = {
                            "type": "Radio",
                            "selectedPartId": None if is_na else sel,
                            "notApplicable": is_na,
                        }
                    elif item.type == "Freetext":
                        answers[item.id] = {
                            "type": "Freetext",
                            "text": None if is_na else st.text_value,
                            "notApplicable": is_na,
                        }
                    elif item.type == "Checkbox":
                        parts_out = {
                            p.id: {"checked": p.id in st.selected_part_ids, "notApplicable": is_na}
                            for p in item.parts
                            if UUID_RE.match(p.id)
                        }
                        answers[item.id] = {"type": "Checkbox", "parts": parts_out}
                    elif item.type == "Image":
                        parts_out = {
                            p.id: {
                                "attachmentIds": st.attachment_ids if idx == 0 else [],
                                "notApplicable": is_na,
                            }
                            for idx, p in enumerate(item.parts)
                            if UUID_RE.match(p.id)
                        }
                        answers[item.id] = {"type": "Image", "parts": parts_out}
                    elif item.type == "Signature":
                        answers[item.id] = {
                            "type": "Signature",
                            "signed": st.status == "filled" and bool(st.text_value),
                            "signerName": st.text_value,
                        }
        return ReonicStrictExport(
            checklistType=visit.checklist_type,
            templateName=visit.template_id,
            answers=answers,
        )


def _find_item_def(template: ChecklistTemplate, item_id: str) -> ItemDef | None:
    for block in template.blocks:
        for seg in block.segments:
            for item in seg.items:
                if item.id == item_id:
                    return item
    return None
