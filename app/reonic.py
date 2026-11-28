"""Maps filled items (keyed by fact key / photo slot) onto Reonic checklist item ids."""

import json
import os
from pathlib import Path

from app.forms import load_reonic_map
from app.models import Condition, Evidence, Item, Scalar
from app.rules import USABLE, holds

DEFAULT_CHECKLIST = "data/reonic/checklist.example.en.json"


def load_checklist(path: str | None = None) -> dict:
    p = path or os.environ.get("REONIC_CHECKLIST") or DEFAULT_CHECKLIST
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _checklist_ids(node: object, out: set[str]) -> set[str]:
    if isinstance(node, dict):
        if isinstance(node.get("id"), str):
            out.add(node["id"])
        for v in node.values():
            _checklist_ids(v, out)
    elif isinstance(node, list):
        for v in node:
            _checklist_ids(v, out)
    return out


def _union(items: list[Item]) -> list[Evidence]:
    out: list[Evidence] = []
    for it in items:
        for e in it.evidence:
            if e not in out:
                out.append(e)
    return out


def _missing(note: str | None) -> Item:
    return Item(status="missing", note=note)


def _copy(src: Item, value: Scalar) -> Item:
    """Carry status, evidence and note over; a conflict never carries a value."""
    if src.status == "missing":
        return _missing(src.note)
    return Item(
        value=None if src.status == "conflict" else value,
        status=src.status,
        confidence=src.confidence,
        evidence=list(src.evidence),
        note=src.note,
        source=src.source,
    )


def _enum(spec: dict, items: dict[str, Item]) -> Item:
    src = items.get(spec["key"])
    if src is None:
        return _missing("no fact")
    if src.status in ("missing", "conflict"):
        return _copy(src, None)
    option = spec["options"].get(src.value) if isinstance(src.value, str) else None
    if option is None:
        return _missing(f"value '{src.value}' has no checklist option")
    return _copy(src, option)


def _bool(spec: dict, items: dict[str, Item]) -> Item:
    src = items.get(spec["key"])
    if src is None:
        return _missing("no fact")
    if src.status in ("missing", "conflict"):
        return _copy(src, None)
    if not isinstance(src.value, bool):
        return _missing(f"value '{src.value}' is not a yes/no answer")
    return _copy(src, spec["true"] if src.value else spec["false"])


def _text(spec: dict, items: dict[str, Item]) -> Item:
    src = items.get(spec["key"])
    if src is None:
        return _missing("no fact")
    return _copy(src, src.value)


def _number_text(spec: dict, items: dict[str, Item]) -> Item:
    src = items.get(spec["key"])
    if src is None:
        return _missing("no fact")
    if src.status in ("missing", "conflict"):
        return _copy(src, None)
    v = src.value
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return _missing(f"value '{v}' is not a number")
    num = int(v) if float(v).is_integer() else v
    return _copy(src, spec["format"].format(v=num))


def _checkbox(spec: dict, items: dict[str, Item]) -> Item:
    # Filled if at least one part is filled, needs_human if only needs_human parts
    # are usable, missing if all parts are missing. Any conflicting part wins over all.
    sources = [(label, items.get(key)) for key, label in spec["parts"].items()]
    present = [(label, s) for label, s in sources if s is not None]
    conflicts = [s for _, s in present if s.status == "conflict"]
    if conflicts:
        return Item(
            status="conflict",
            evidence=_union([s for _, s in present]),
            note="; ".join(s.note for s in conflicts if s.note) or None,
        )
    usable = [(label, s) for label, s in present if s.status in USABLE]
    if not usable:
        return _missing("no fact")
    chosen = [label for label, s in usable if s.value is True]
    any_filled = any(s.status == "filled" for _, s in usable)
    return Item(
        value=chosen,
        status="filled" if any_filled else "needs_human",
        confidence=max(s.confidence for _, s in usable),
        evidence=_union([s for _, s in usable]),
    )


def _image(spec: dict, items: dict[str, Item]) -> Item:
    srcs = [it for slot in spec["slots"] if (it := items.get(f"photo.{slot}")) is not None]
    names: set[str] = set()
    for it in srcs:
        if it.status in USABLE and isinstance(it.value, list):
            names.update(str(n) for n in it.value)
    filled = [it for it in srcs if it.status == "filled"]
    pending = [it for it in srcs if it.status == "needs_human"]
    if not filled and not pending:
        return _missing("no photo")
    used = filled or pending
    return Item(
        value=sorted(names),
        status="filled" if filled else "needs_human",
        confidence=max(it.confidence for it in used),
        evidence=_union(used),
    )


def _describe(c: Condition) -> str:
    val = ", ".join(map(str, c.value)) if isinstance(c.value, list) else c.value
    return f"{c.fact_key} {c.op} [{val}]" if isinstance(c.value, list) else f"{c.fact_key} {c.op} {val}"


def _derived(spec: dict, items: dict[str, Item], rules: dict) -> Item:
    rule = rules[spec["rule"]]
    yes = [Condition(**c) for c in rule.get("yes_if_any", [])]
    no = [Condition(**c) for c in rule.get("no_if_all", [])]
    present = [k for k in rule.get("otherwise_if_any_present", []) if k in items and items[k].status in USABLE]

    deciding: list[Item]
    if (hits := [c for c in yes if holds(c, items)]):
        outcome, why = "yes", " or ".join(_describe(c) for c in hits)
        deciding = [items[c.fact_key] for c in hits]
    elif no and all(holds(c, items) for c in no):
        outcome, why = "no", " and ".join(_describe(c) for c in no)
        deciding = [items[c.fact_key] for c in no]
    elif present:
        outcome, why = rule.get("otherwise", "not_sure"), "facts present but inconclusive"
        deciding = [items[k] for k in present]
    else:
        return _missing("no meter cabinet facts")

    confident = outcome != rule.get("otherwise", "not_sure")
    return Item(
        value=spec["options"][outcome],
        status="filled" if all(it.status == "filled" for it in deciding) else "needs_human",
        confidence=min(it.confidence for it in deciding) if confident else 0.5,
        evidence=_union(deciding),
        note=f"derived: {why}",
    )


def to_reonic(items: dict[str, Item], checklist: dict) -> dict[str, Item]:
    spec_map = load_reonic_map()
    rules = spec_map.get("derived", {})
    ids = _checklist_ids(checklist, set())
    builders = {
        "enum": _enum,
        "bool": _bool,
        "text": _text,
        "number_text": _number_text,
        "checkbox": _checkbox,
        "image": _image,
    }
    out: dict[str, Item] = {}
    for item_id, spec in spec_map["items"].items():
        if item_id not in ids:
            continue
        kind = spec["kind"]
        if kind == "derived":
            item = _derived(spec, items, rules)
        elif kind == "unmapped":
            item = _missing(spec["reason"])
        else:
            item = builders[kind](spec, items)
        grounded = any(e.fact_id for e in item.evidence)
        if item.status == "filled" and not grounded:
            item = _missing("no grounded evidence")
        out[item_id] = item
    return out
