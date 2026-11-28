"""Boundary parsing of model output against the fact key catalog. Shared by photo validation and
transcript extraction so both accept exactly the same values."""

import math
import re

from app.models import Scalar

TEXT_MAX = 300


def describe_key(key: str, spec: dict) -> str:
    t = spec["type"]
    if t == "enum":
        detail = "one of: " + ", ".join(spec["values"])
    elif t == "list":
        detail = "comma-separated, any of: " + ", ".join(spec["values"])
    elif t == "bool":
        detail = '"true" or "false"'
    elif t == "text":
        detail = "short free text in the speaker's own words"
    else:
        detail = f"number in {spec.get('unit', '')} between {spec.get('min')} and {spec.get('max')}"
    where = "number field" if t == "number" else "value field"
    return f"- {key} ({t}, {where}): {detail}. {spec.get('desc', '')}"


def parse_value(spec: dict, value: str | None, number: float | None) -> tuple[bool, Scalar]:
    t = spec["type"]
    if t == "number":
        n = number
        if n is None or not math.isfinite(n):
            return False, None
        if n < spec.get("min", -math.inf) or n > spec.get("max", math.inf):
            return False, None
        return True, int(n) if float(n).is_integer() else n
    if t == "text":
        txt = re.sub(r"\s+", " ", value or "").strip()[:TEXT_MAX].strip()
        return (True, txt) if any(c.isalnum() for c in txt) else (False, None)
    raw = (value or "").strip().lower()
    if t == "enum":
        return (True, raw) if raw in spec["values"] else (False, None)
    if t == "bool":
        return (True, raw == "true") if raw in ("true", "false") else (False, None)
    if t == "list":
        items = [p.strip().lower() for p in raw.split(",")]
        kept = list(dict.fromkeys(i for i in items if i in spec["values"]))
        return (True, kept) if kept else (False, None)
    return False, None


def _norm(v: Scalar) -> object:
    if isinstance(v, list):
        return frozenset(str(x).lower() for x in v)
    if isinstance(v, str):
        return v.lower()
    return v


def same_value(a: Scalar, b: Scalar) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-6
    return _norm(a) == _norm(b)
