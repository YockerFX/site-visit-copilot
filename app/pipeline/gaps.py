"""Gap engine: which open points should Uwe fix before leaving (deterministic ranking, no LLM).

Rank: 1 open high-level "overlooked" flag on a form slot (safety), 2 required slot missing,
3 required slot in conflict, 4 required numeric slot not confirmed by two sources,
5 required slot needs_human. Optional slots are never asked. Ties: form walking order.
At most MAX_FOLLOWUPS entries. Wording comes straight from the form slots (German, written by us).

Rank 4 needs no facts: fill() only keeps a numeric answer "filled" when two sources (or the user)
agree (app.grounding.numeric_confirmed), everything else arrives as needs_human.
"""

from app.forms import load_form
from app.models import Flag, FollowUp, Item

MAX_FOLLOWUPS = 5

_ANSWER_TYPE = {"photo": "photo", "choice": "choice", "number": "number", "voice": "voice", "text": "voice"}

_WHY = {
    1: "Hier koennte ein Sicherheitsrisiko liegen, bitte genauer pruefen.",
    2: "Das fehlt noch fuer die Planung.",
    3: "Zwei Quellen widersprechen sich, bitte klaeren.",
    4: "Diese Zahl ist nur einmal belegt, bitte bestaetigen.",
    5: "Das Bild oder die Antwort ist nicht eindeutig.",
}


def _slot_item(slot: dict, items: dict[str, Item]) -> tuple[str, Item | None]:
    """Return the item key and item that represent the slot; the worst status among its keys wins."""
    if slot["kind"] == "photo":
        key = f"photo.{slot['id']}"
        return key, items.get(key)
    found = [(k, items[k]) for k in slot["fact_keys"] if k in items]
    for status in ("conflict", "needs_human"):
        for k, it in found:
            if it.status == status:
                return k, it
    for k, it in found:
        if it.status != "missing":
            return k, it
    return slot["fact_keys"][0], items.get(slot["fact_keys"][0])


def _fact_ids(*groups) -> list[str]:
    out: list[str] = []
    for evidence in groups:
        for e in evidence:
            if e.fact_id and e.fact_id not in out:
                out.append(e.fact_id)
    return out


def _flag_slots(flags: list[Flag], walk: list[tuple[dict, dict]]) -> dict[str, list[Flag]]:
    """Open high-level overlooked flags -> the first required slot that carries the flagged item."""
    out: dict[str, list[Flag]] = {}
    for flag in flags:
        if flag.level != "high" or flag.kind != "overlooked" or not flag.item_id:
            continue
        for _, slot in walk:
            if not slot.get("required"):
                continue
            if flag.item_id == f"photo.{slot['id']}" or flag.item_id in slot["fact_keys"]:
                out.setdefault(slot["id"], []).append(flag)
                break
    return out


def gaps(items: dict[str, Item], flags: list[Flag]) -> list[FollowUp]:
    walk = [(zone, slot) for zone in sorted(load_form()["zones"], key=lambda z: z["order"]) for slot in zone["slots"]]
    flagged = _flag_slots(flags, walk)
    ranked: list[tuple[int, int, FollowUp]] = []
    for order, (zone, slot) in enumerate(walk):
        if not slot.get("required"):
            continue
        key, item = _slot_item(slot, items)
        slot_flags = flagged.get(slot["id"], [])
        is_photo = slot["kind"] == "photo"
        kind = "photo" if is_photo else "question"
        if slot_flags:
            rank, kind = 1, "photo" if is_photo else "confirm"
            reason = slot_flags[0].text
        elif item is None or item.status == "missing":
            rank, reason = 2, (item.note if item and item.note else f"required slot {slot['id']} is missing")
        elif item.status == "conflict":
            rank, kind, reason = 3, "confirm", item.note or f"conflict on {key}"
        elif item.status == "needs_human" and slot["kind"] == "number":
            rank, kind, reason = 4, "confirm", item.note or f"{key} not confirmed by two sources"
        elif item.status == "needs_human":
            rank, kind = 5, "retake" if is_photo else "confirm"
            reason = item.note or f"{key} needs a human"
        else:
            continue
        ranked.append(
            (
                rank,
                order,
                FollowUp(
                    id=f"g-{slot['id']}",
                    slot_id=slot["id"],
                    zone_id=zone["id"],
                    item_id=key,
                    kind=kind,
                    prompt_de=slot["prompt_de"],
                    reason=reason,
                    why_de=_WHY[rank],
                    impact=None,
                    priority=0,
                    answer_type=_ANSWER_TYPE[slot["kind"]],
                    choices=list(slot.get("choices", [])),
                    fact_ids=_fact_ids(*(f.evidence for f in slot_flags), item.evidence if item else []),
                    origin="gap_engine",
                ),
            )
        )
    ranked.sort(key=lambda t: (t[0], t[1]))
    return [fu.model_copy(update={"priority": n}) for n, (_, _, fu) in enumerate(ranked[:MAX_FOLLOWUPS], start=1)]
