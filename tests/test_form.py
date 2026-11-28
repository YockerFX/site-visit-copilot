from app.forms import load_fact_keys, load_form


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


def test_form_matches_contract_model():
    from app.models import Form

    Form.model_validate(load_form())


def test_fact_key_catalog_covers_form():
    cat = load_fact_keys()["keys"]
    form_keys = {k for s in _slots() for k in s["fact_keys"]}
    assert form_keys <= set(cat)
    for key in set(cat) - form_keys:
        assert cat[key].get("capture") == "transcript", key
    for key, spec in cat.items():
        assert spec["type"] in {"enum", "list", "bool", "number", "text"}, key
        if spec["type"] in {"enum", "list"}:
            assert spec["values"], key


def test_choice_map_matches_slots_and_vocabulary():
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
    for s in slots.values():
        if s["kind"] == "choice":
            assert s["id"] in cmap, s["id"]


def test_roof_overview_1_asks_for_existing_systems():
    slots = {s["id"]: s for s in _slots()}
    assert "roof.existing_systems" in slots["roof_overview_1"]["fact_keys"]
