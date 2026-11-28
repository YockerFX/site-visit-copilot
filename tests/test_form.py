import csv
from pathlib import Path

from app.forms import load_form, load_rules

# Keys supplied by the visit packet (priors), not captured by a slot.
PRIOR_KEYS = {"building.year"}

MAPPING = Path(__file__).parent.parent / "app" / "forms" / "mapping.csv"


def _slots():
    return [s for z in load_form()["zones"] for s in z["slots"]]


def test_slot_count_and_unique_ids():
    ids = [s["id"] for s in _slots()]
    assert 18 <= len(ids) <= 26
    assert len(ids) == len(set(ids))


def test_slot_basics():
    for s in _slots():
        assert s["fact_keys"], s["id"]
        assert s["prompt_de"] and s["hint_de"], s["id"]
        if s["kind"] == "choice":
            assert s["choices"], s["id"]
        if s["kind"] == "number":
            assert s.get("unit"), s["id"]
        if s["expects_number"]:
            assert s["kind"] == "photo", s["id"]


def test_zone_order():
    orders = [z["order"] for z in load_form()["zones"]]
    assert orders == sorted(orders) == list(range(1, len(orders) + 1))


def test_rules_reference_known_keys_and_slots():
    slots = _slots()
    known = {k for s in slots for k in s["fact_keys"]} | PRIOR_KEYS
    slot_ids = {s["id"] for s in slots}
    rules = load_rules()
    assert len(rules) == 3
    for r in rules:
        for c in r["when"]:
            assert c["fact_key"] in known, (r["id"], c["fact_key"])
        assert r["then"]["slot_id"] in slot_ids, r["id"]


def test_mapping_covers_every_pair():
    with MAPPING.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0].keys()) == ["slot_id", "fact_key", "reonic_item_id"]
    have = {(r["slot_id"], r["fact_key"]) for r in rows}
    want = {(s["id"], k) for s in _slots() for k in s["fact_keys"]}
    assert have == want


def test_form_and_rules_match_contract_models():
    from app.models import Form, TriggerRule

    Form.model_validate(load_form())
    for rule in load_rules():
        TriggerRule.model_validate(rule)
