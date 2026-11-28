"""Grounding checks. Pure functions: the model may propose, only facts may fill."""

from app.models import Fact, Item


def enforce_grounding(items: dict[str, Item], facts: list[Fact]) -> dict[str, Item]:
    """Demote every 'filled' item that cites no existing fact id."""
    known = {f.id for f in facts}
    out: dict[str, Item] = {}
    for key, item in items.items():
        grounded = any(e.fact_id in known for e in item.evidence if e.fact_id)
        if item.status == "filled" and not grounded:
            item = item.model_copy(update={"status": "missing", "value": None, "note": "no grounded evidence"})
        out[key] = item
    return out


def _num(v: object) -> float | None:
    # bool is an int subclass but never a measurement
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def numeric_confirmed(key: str, facts: list[Fact]) -> bool:
    """True only if two facts on `key` from different sources agree on the number."""
    nums = [(f.source, n) for f in facts if f.key == key and (n := _num(f.value)) is not None]
    return any(
        s1 != s2 and abs(v1 - v2) <= 1e-6
        for i, (s1, v1) in enumerate(nums)
        for s2, v2 in nums[i + 1 :]
    )
