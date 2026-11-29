import csv
from pathlib import Path

from app.forms import load_form, load_reonic_map, load_rules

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
    assert len(rules) == 4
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


def test_fact_key_catalog_covers_form_and_rules():
    from app.forms import load_fact_keys

    cat = load_fact_keys()["keys"]
    form_keys = {k for s in _slots() for k in s["fact_keys"]}
    assert form_keys <= set(cat)
    for key in set(cat) - form_keys:
        assert cat[key].get("capture") == "transcript", key  # no slot, so only the conversation can fill it
    for key, spec in cat.items():
        assert spec["type"] in {"enum", "list", "bool", "number", "text"}, key
        if spec["type"] in {"enum", "list"}:
            assert spec["values"], key
    for r in load_rules():
        for c in r["when"]:
            spec = cat[c["fact_key"]]
            vals = c["value"] if isinstance(c["value"], list) else [c["value"]]
            if spec["type"] in {"enum", "list"} and c["op"] in {"eq", "neq", "in"}:
                assert set(vals) <= set(spec["values"]), (r["id"], vals)


def test_choice_map_matches_slots_and_vocabulary():
    from app.forms import load_fact_keys

    fk = load_fact_keys()
    cat, cmap = fk["keys"], fk["choice_map"]
    slots = {s["id"]: s for s in _slots()}
    for slot_id, options in cmap.items():
        assert set(options) == set(slots[slot_id]["choices"]), slot_id
        for facts in options.values():
            for key, value in facts.items():
                spec = cat[key]
                vals = value if isinstance(value, list) else [value]
                if spec["type"] == "bool":
                    assert all(isinstance(v, bool) for v in vals), key
                else:
                    assert set(vals) <= set(spec["values"]), (key, value)
    # every choice slot needs a mapping unless its single key takes the label verbatim
    for s in slots.values():
        if s["kind"] == "choice":
            assert s["id"] in cmap, s["id"]


def test_reonic_map_references_known_keys_options_and_slots():
    from app.forms import load_fact_keys

    cat = load_fact_keys()["keys"]
    photo_slots = {s["id"] for s in _slots() if s["kind"] == "photo"}
    m = load_reonic_map()
    for item_id, spec in m["items"].items():
        kind = spec["kind"]
        if kind in {"enum", "bool", "text", "number_text"}:
            assert spec["key"] in cat, item_id
        if kind == "enum":
            assert set(spec["options"]) <= set(cat[spec["key"]]["values"]), item_id
        if kind == "bool":
            assert cat[spec["key"]]["type"] == "bool", item_id
        if kind == "text":
            assert cat[spec["key"]]["type"] == "text", item_id
        if kind == "number_text":
            assert cat[spec["key"]]["type"] == "number", item_id
        if kind == "checkbox":
            assert all(cat[k]["type"] == "bool" for k in spec["parts"]), item_id
        if kind == "image":
            assert set(spec["slots"]) <= photo_slots, item_id
        if kind == "derived":
            assert spec["rule"] in m["derived"], item_id


def test_reonic_map_covers_checklist_when_available():
    import json

    import pytest

    path = Path(__file__).parent.parent / "data" / "reonic" / "checklist.example.en.json"
    if not path.exists():
        pytest.skip("Reonic checklist is not committed (data/reonic/ is gitignored)")
    checklist = json.loads(path.read_text(encoding="utf-8"))
    m = load_reonic_map()["items"]
    for block in checklist["blocks"][:2]:  # PV and Heat pump; grid registration is office paperwork
        for seg in block["segments"]:
            for item in seg["items"]:
                if item["type"] in {"Title", "Description", "Signature"}:
                    continue
                assert item["id"] in m, (item["id"], item["title"])
                spec = m[item["id"]]
                if spec["kind"] in {"enum", "derived", "bool"} and item["type"] == "Radio":
                    texts = {p["text"] for p in item["parts"]}
                    mapped = set(spec["options"].values()) if "options" in spec else {spec["true"], spec["false"]}
                    assert mapped <= texts, (item["title"], mapped - texts)
                if spec["kind"] == "checkbox":
                    assert set(spec["parts"].values()) <= {p["text"] for p in item["parts"]}, item["title"]
def test_roof_overview_1_asks_for_existing_systems():
    slots = {s["id"]: s for s in _slots()}
    assert "roof.existing_systems" in slots["roof_overview_1"]["fact_keys"]
