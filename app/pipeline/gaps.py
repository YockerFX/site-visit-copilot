"""Gap engine: which open points should Uwe fix before leaving (deterministic ranking, no LLM).

Order: open safety flag > required item missing > conflict > unusable photo > optional gaps are never asked.
At most MAX_FOLLOWUPS entries. Wording comes straight from the form slots (German, written by us).
"""

from app.forms import load_form
from app.models import FollowUp, Item

MAX_FOLLOWUPS = 5

_ANSWER_TYPE = {"photo": "photo", "choice": "choice", "number": "number", "voice": "voice", "text": "voice"}


def _slot_item(slot: dict, items: dict[str, Item]) -> Item | None:
    if slot["kind"] == "photo":
        return items.get(f"photo.{slot['id']}")
    for key in slot["fact_keys"]:
        item = items.get(key)
        if item is not None and item.status != "missing":
            return item
    return items.get(slot["fact_keys"][0])


def gaps(items: dict[str, Item]) -> list[FollowUp]:
    ranked: list[tuple[int, int, FollowUp]] = []
    order = 0
    for zone in sorted(load_form()["zones"], key=lambda z: z["order"]):
        for slot in zone["slots"]:
            order += 1
            if not slot.get("required"):
                continue
            item = _slot_item(slot, items)
            if item is None or item.status == "filled":
                continue
            fact_ids = [e.fact_id for e in item.evidence if e.fact_id]
            if item.status == "conflict":
                rank, kind, why = 2, "confirm", "Zwei Quellen widersprechen sich."
            elif item.status == "needs_human":
                rank, kind, why = 3, "retake" if slot["kind"] == "photo" else "confirm", "Das Bild oder die Antwort ist nicht eindeutig."
            else:
                rank, kind, why = 1, "photo" if slot["kind"] == "photo" else "question", "Das fehlt noch fuer die Planung."
            ranked.append(
                (
                    rank,
                    order,
                    FollowUp(
                        id=f"g-{slot['id']}",
                        slot_id=slot["id"],
                        zone_id=zone["id"],
                        kind=kind,
                        prompt_de=slot["prompt_de"],
                        reason=item.note or f"required slot {slot['id']} is {item.status}",
                        why_de=why,
                        impact=None,
                        priority=0,
                        answer_type=_ANSWER_TYPE[slot["kind"]],
                        choices=list(slot.get("choices", [])),
                        fact_ids=fact_ids,
                        origin="gap_engine",
                    ),
                )
            )
    ranked.sort(key=lambda t: (t[0], t[1]))
    out = []
    for n, (_, _, fu) in enumerate(ranked[:MAX_FOLLOWUPS], start=1):
        out.append(fu.model_copy(update={"priority": n}))
    return out
