"""Condition evaluation over checklist items. Same semantics as the phone's offline trigger rules."""

from app.models import Condition, Item, Scalar

# needs_human values are proposals, but still good enough to raise a warning on
USABLE = {"filled", "needs_human"}


def _value(key: str, items: dict[str, Item]) -> Scalar:
    item = items.get(key)
    return item.value if item is not None and item.status in USABLE else None


def _num(v: Scalar) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v)


def _eq(a: Scalar, b: Scalar) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    na, nb = _num(a), _num(b)
    if na is not None and nb is not None:
        return abs(na - nb) <= 1e-6
    if isinstance(a, str) and isinstance(b, str):
        return a.strip().lower() == b.strip().lower()
    return a == b


def holds(cond: Condition, items: dict[str, Item]) -> bool:
    v = _value(cond.fact_key, items)
    if cond.op == "missing":
        return v is None
    if cond.op == "present":
        return v is not None
    if v is None:
        return False
    if cond.op == "eq":
        return _eq(v, cond.value)
    if cond.op == "neq":
        return not _eq(v, cond.value)
    if cond.op == "in":
        options = cond.value if isinstance(cond.value, list) else [cond.value]
        values = v if isinstance(v, list) else [v]
        return any(_eq(x, o) for x in values for o in options)
    a, b = _num(v), _num(cond.value)
    if a is None or b is None:
        return False
    return {"lt": a < b, "lte": a <= b, "gt": a > b, "gte": a >= b}[cond.op]


def all_hold(conds: list[Condition], items: dict[str, Item]) -> bool:
    return all(holds(c, items) for c in conds)
