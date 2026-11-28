"""Cross-check: deterministic flags over the filled items (no LLM).

Sources: trigger rules (shared with the phone) and backend-only flag rules, conflicts from fill,
missing or unusable required slots.
"""

import json
from pathlib import Path

from app.forms import load_form, load_rules
from app.models import Condition, Flag, Item, RuleFlag
from app.rules import all_hold

_FLAG_RULES = Path(__file__).parent.parent / "forms" / "flag_rules_v1.json"
_LEVEL = {"high": 0, "medium": 1, "info": 2}


def _flag_rules() -> list[tuple[list[Condition], RuleFlag]]:
    out = []
    for r in load_rules():
        if r.get("flag"):
            out.append(([Condition.model_validate(c) for c in r["when"]], RuleFlag.model_validate(r["flag"])))
    for r in json.loads(_FLAG_RULES.read_text(encoding="utf-8")):
        out.append(([Condition.model_validate(c) for c in r["when"]], RuleFlag.model_validate(r["flag"])))
    return out


def _evidence(keys: list[str], items: dict[str, Item]) -> list:
    return [e for k in keys if k in items for e in items[k].evidence]


def crosscheck(items: dict[str, Item]) -> list[Flag]:
    flags: list[Flag] = []

    seen_texts: set[str] = set()
    for conds, rf in _flag_rules():
        if all_hold(conds, items) and rf.text not in seen_texts:
            seen_texts.add(rf.text)
            keys = [c.fact_key for c in conds]
            flags.append(Flag(level=rf.level, kind="overlooked", text=rf.text, item_id=keys[-1],
                              evidence=_evidence(keys, items)))

    for key, item in items.items():
        if item.status == "conflict":
            flags.append(Flag(level="high", kind="conflict", text=f"Sources disagree on {key}: {item.note}",
                              item_id=key, evidence=item.evidence))

    for zone in load_form()["zones"]:
        for slot in zone["slots"]:
            if not slot["required"]:
                continue
            if slot["kind"] == "photo":
                key = f"photo.{slot['id']}"
                item = items.get(key)
                if item is None or item.status == "missing":
                    flags.append(Flag(level="medium", kind="missing", text=f"Missing required photo: {slot['id']}",
                                      item_id=key))
                elif item.status == "needs_human":
                    flags.append(Flag(level="medium", kind="quality", text=f"Photo unusable: {item.note}",
                                      item_id=key, evidence=item.evidence))
            elif all(items.get(k) is None or items[k].status == "missing" for k in slot["fact_keys"]):
                flags.append(Flag(level="medium", kind="missing", text=f"Missing required answer: {slot['id']}",
                                  item_id=slot["fact_keys"][0]))

    return sorted(flags, key=lambda f: _LEVEL[f.level])
