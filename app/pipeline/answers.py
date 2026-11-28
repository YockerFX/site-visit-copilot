"""Turn the consultant's on-site slot answers into facts (deterministic, no LLM)."""

from app.forms import load_fact_keys, load_form
from app.models import Evidence, Fact, SyncAnswer


def _is_number(v: object) -> bool:
    # bool is an int subclass but never a measurement
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def answers_to_facts(answers: list[SyncAnswer]) -> list[Fact]:
    form = load_form()
    catalog = load_fact_keys()
    keys = catalog["keys"]
    choice_map = catalog["choice_map"]
    slots = {s["id"]: s for z in form["zones"] for s in z["slots"]}

    facts: list[Fact] = []
    for ans in answers:
        slot = slots.get(ans.slot_id)
        if slot is None:
            continue
        pairs: dict[str, object] = {}
        if slot["kind"] == "choice":
            if isinstance(ans.value, str):
                pairs = choice_map.get(ans.slot_id, {}).get(ans.value, {})
        elif slot["kind"] == "number":
            spec = keys.get(slot["fact_keys"][0], {})
            if _is_number(ans.value) and spec.get("min", float("-inf")) <= ans.value <= spec.get("max", float("inf")):
                pairs = {slot["fact_keys"][0]: ans.value}
        for n, (key, value) in enumerate(pairs.items(), start=1):
            facts.append(
                Fact(
                    id=f"a-{ans.client_id}-{n}",
                    key=key,
                    value=value,
                    source="user",
                    validated=False,
                    confidence=1.0,
                    item_ids=[key],
                    evidence=[Evidence(type="user", text=f"on-site answer to {ans.slot_id}: {ans.value}")],
                )
            )
    return facts
