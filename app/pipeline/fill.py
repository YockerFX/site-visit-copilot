"""Deterministic reconcile of all facts into checklist items (no LLM).

Items are keyed by fact key until schema.json is mapped to Reonic item ids.
"""

from pathlib import Path

from app.forms import load_fact_keys, load_form
from app.grounding import enforce_grounding, numeric_confirmed
from app.models import Evidence, Fact, Item, PhotoInfo

OBSERVED = {"cloud", "transcript", "user"}
# Higher in the list wins when observed sources agree on the item value.
PRIORITY = {"user": 0, "cloud": 1, "transcript": 2}
TOL = 1e-6


def _norm(v: object) -> object:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        return v.strip().lower()
    if isinstance(v, list):
        return frozenset(_norm(x) for x in v)
    return v


def _same(a: object, b: object) -> bool:
    na, nb = _norm(a), _norm(b)
    if isinstance(na, float) and isinstance(nb, float):
        return abs(na - nb) <= TOL
    # True == 1.0 in Python, so require equal types
    return type(na) is type(nb) and na == nb


def _distinct_values(facts: list[Fact]) -> int:
    reps: list[object] = []
    for f in facts:
        if not any(_same(f.value, r) for r in reps):
            reps.append(f.value)
    return len(reps)


def _fmt(v: object) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, list):
        return "[" + ", ".join(str(x) for x in v) + "]"
    return str(v)


def _evidence(facts: list[Fact]) -> list[Evidence]:
    out: list[Evidence] = []
    for f in facts:
        if f.evidence:
            out.extend(e.model_copy(update={"fact_id": f.id}) for e in f.evidence)
        else:
            etype = "photo" if f.source in ("cloud", "on_device") else f.source
            out.append(Evidence(type=etype, fact_id=f.id))
    return out


def _best(facts: list[Fact]) -> Fact:
    return min(facts, key=lambda f: (PRIORITY.get(f.source, 9), -f.confidence))


def _top_confidence(facts: list[Fact]) -> Fact:
    return max(facts, key=lambda f: f.confidence)


def _conflict(facts: list[Fact], observed: list[Fact]) -> Item:
    seen: list[str] = []
    for f in observed:
        part = f"{f.source}: {_fmt(f.value)}"
        if part not in seen:
            seen.append(part)
    return Item(
        value=None,
        status="conflict",
        confidence=0.0,
        evidence=_evidence(facts),
        note=" vs ".join(seen),
    )


def _filled_from(group: list[Fact], source: str = "pipeline") -> Item:
    best = _best(group)
    return Item(
        value=best.value,
        status="filled",
        confidence=max(f.confidence for f in group),
        evidence=_evidence(group),
        source=source,  # type: ignore[arg-type]
    )


def _joined_text(observed: list[Fact]) -> Item:
    # differently worded notes complement each other, so they never conflict
    texts: list[str] = []
    for f in sorted(observed, key=lambda f: (PRIORITY.get(f.source, 9), -f.confidence)):
        t = str(f.value).strip() if f.value is not None else ""
        if t and t.lower() not in {x.lower() for x in texts}:
            texts.append(t)
    return Item(
        value="; ".join(texts),
        status="filled",
        confidence=max(f.confidence for f in observed),
        evidence=_evidence(observed),
    )


def _any_true(observed: list[Fact]) -> Item:
    # one true sighting (e.g. asbestos on the garage roof) must not be outvoted by a clean main roof
    true = [f for f in observed if f.value is True]
    group = true or observed
    return Item(
        value=bool(true),
        status="filled",
        confidence=max(f.confidence for f in group),
        evidence=_evidence(group),
    )


def _self_corrected(observed: list[Fact]) -> Item | None:
    """Numeric key stated several times by the transcript alone: the later segment is the correction."""
    if not all(f.source == "transcript" for f in observed):
        return None

    def seg(f: Fact) -> int:
        return max((e.segment for e in f.evidence if e.segment is not None), default=-1)

    last = max(observed, key=lambda f: (seg(f), f.confidence))
    return Item(
        value=last.value,
        status="filled",
        confidence=last.confidence,
        evidence=_evidence(observed),
        note="a later statement superseded an earlier one",
    )


def _fill_key(key: str, spec: dict, facts: list[Fact]) -> Item:
    on_key = [f for f in facts if f.key == key]
    if not on_key:
        return Item(status="missing", note="no fact")

    validated = [f for f in on_key if f.source == "user" and f.validated]
    if validated:
        f = validated[-1]
        return Item(value=f.value, status="filled", confidence=1.0, evidence=_evidence([f]), source="user")

    observed = [f for f in on_key if f.source in OBSERVED]
    on_device = [f for f in on_key if f.source == "on_device"]
    prior = [f for f in on_key if f.source == "prior"]
    numeric = spec.get("type") == "number"
    # two-source confirmation guards digits misread from photos, nothing else
    needs_two = numeric and spec.get("confirm") == "two_sources"

    if observed and spec.get("type") == "text":
        return _joined_text(observed)
    if observed and spec.get("type") == "bool" and spec.get("merge") == "any_true":
        return _any_true(observed)
    if observed:
        if _distinct_values(observed) > 1:
            if numeric and (corrected := _self_corrected(observed)) is not None:
                return corrected
            return _conflict(on_key, observed)
        if not needs_two or any(f.source == "user" for f in observed) or numeric_confirmed(key, facts):
            return _filled_from(observed)
        best = _best(observed)
        return Item(
            value=best.value,
            status="needs_human",
            confidence=best.confidence,
            evidence=_evidence(observed),
            note="single source, needs confirmation",
        )
    if on_device:
        best = _top_confidence(on_device)
        return Item(
            value=best.value,
            status="needs_human",
            confidence=best.confidence,
            evidence=_evidence(on_device),
            note="on-device draft, not validated",
        )
    if prior:
        best = _top_confidence(prior)
        if numeric:
            return Item(
                value=best.value,
                status="needs_human",
                confidence=best.confidence,
                evidence=_evidence([best]),
                note="prior estimate, needs confirmation",
            )
        return Item(
            value=best.value,
            status="filled",
            confidence=best.confidence,
            evidence=_evidence([best]),
            note="from prior data",
        )
    return Item(status="missing", note="no fact")


def _photo_slot(slot_id: str, photos: dict[str, PhotoInfo]) -> tuple[Item, list[Fact]]:
    key = f"photo.{slot_id}"
    facts: list[Fact] = []
    ok_names: list[str] = []
    problems: list[str] = []
    for filename in sorted(photos):
        info = photos[filename]
        if slot_id not in info.slots:
            continue
        ok = info.quality.ok
        facts.append(
            Fact(
                id=f"ph-{Path(filename).stem}-{slot_id}",
                key=key,
                value=filename,
                source="cloud",
                validated=True,
                confidence=1.0 if ok else 0.5,
                item_ids=[key],
                evidence=[Evidence(type="photo", file=filename)],
            )
        )
        if ok:
            ok_names.append(filename)
        else:
            problems.append(f"{filename}: {', '.join(info.quality.issues) or 'quality not ok'}")
    if not facts:
        return Item(status="missing", note="no photo"), facts
    if ok_names:
        good = [f for f in facts if f.value in ok_names]
        return Item(value=ok_names, status="filled", confidence=1.0, evidence=_evidence(good)), facts
    return (
        Item(
            value=sorted(str(f.value) for f in facts),
            status="needs_human",
            confidence=0.5,
            evidence=_evidence(facts),
            note="photo quality issues: " + "; ".join(problems),
        ),
        facts,
    )


def fill(facts: list[Fact], photos: dict[str, PhotoInfo]) -> tuple[dict[str, Item], list[Fact]]:
    items: dict[str, Item] = {}
    for key, spec in load_fact_keys()["keys"].items():
        items[key] = _fill_key(key, spec, facts)

    all_facts = list(facts)
    for zone in load_form()["zones"]:
        for slot in zone["slots"]:
            if slot["kind"] != "photo":
                continue
            item, photo_facts = _photo_slot(slot["id"], photos)
            items[f"photo.{slot['id']}"] = item
            all_facts.extend(photo_facts)

    return enforce_grounding(items, all_facts), all_facts
