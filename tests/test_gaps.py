from app.forms import load_form
from app.models import Evidence, Flag, Item, PhotoInfo, PhotoQuality
from app.pipeline.crosscheck import crosscheck
from app.pipeline.fill import fill
from app.pipeline.gaps import MAX_FOLLOWUPS, gaps
from tests.test_rules import _lindenweg


def _all_filled() -> dict[str, Item]:
    items: dict[str, Item] = {}
    for zone in load_form()["zones"]:
        for slot in zone["slots"]:
            ev = [Evidence(type="photo", file="x.jpg", fact_id=f"f-{slot['id']}")]
            if slot["kind"] == "photo":
                items[f"photo.{slot['id']}"] = Item(value=["x.jpg"], status="filled", evidence=ev)
            for k in slot["fact_keys"]:
                items.setdefault(k, Item(value=1, status="filled", evidence=ev))
    return items


def _ids(fus):
    return [f.slot_id for f in fus]


def test_nothing_open_nothing_returned():
    assert gaps(_all_filled(), []) == []


def test_ranking_order_across_all_ranks():
    items = _all_filled()
    items["photo.hak_photo"] = Item(status="missing", note="no photo")  # rank 2
    items["hot_water.tank_present"] = Item(
        status="conflict", note="cloud: true vs transcript: false",
        evidence=[Evidence(type="photo", file="t.jpg", fact_id="a"), Evidence(type="transcript", fact_id="b")],
    )  # rank 3
    items["heat_pump.distance_to_neighbour_m"] = Item(value=4, status="needs_human")  # rank 4
    items["photo.heater_photo"] = Item(value=["b.jpg"], status="needs_human", note="blur")  # rank 5
    flags = [Flag(level="high", kind="overlooked", text="asbestos", item_id="roof.material")]  # rank 1
    out = gaps(items, flags)
    assert _ids(out) == [
        "roof_overview_1", "hak_photo", "hot_water_type", "hp_neighbour_distance", "heater_photo",
    ]
    assert [f.priority for f in out] == [1, 2, 3, 4, 5]
    assert out[4].kind == "retake"
    assert out[0].kind == "photo"
    assert len({f.why_de for f in out}) == 5


def test_conflict_followup_carries_both_fact_ids():
    items = _all_filled()
    items["hot_water.tank_present"] = Item(
        status="conflict",
        evidence=[Evidence(type="photo", fact_id="a"), Evidence(type="transcript", fact_id="b"),
                  Evidence(type="transcript", fact_id="b")],
    )
    (fu,) = gaps(items, [])
    assert fu.fact_ids == ["a", "b"]
    assert fu.item_id == "hot_water.tank_present"


def test_optional_slots_never_returned():
    items = _all_filled()
    optional = [s["id"] for z in load_form()["zones"] for s in z["slots"] if not s["required"]]
    for zone in load_form()["zones"]:
        for s in zone["slots"]:
            if not s["required"]:
                for k in ([f"photo.{s['id']}"] if s["kind"] == "photo" else s["fact_keys"]):
                    items[k] = Item(status="needs_human")
    flags = [Flag(level="high", kind="overlooked", text="x", item_id="building.year")]
    assert optional
    assert gaps(items, flags) == []


def test_max_five_and_form_order_on_ties():
    items = {k: Item(status="missing") for k in _all_filled()}
    out = gaps(items, [])
    assert len(out) == MAX_FOLLOWUPS
    assert _ids(out)[:2] == ["house_front", "building_listed"]


def test_ids_stable_and_item_id_always_set():
    items = {k: Item(status="missing") for k in _all_filled()}
    a, b = gaps(items, []), gaps(dict(items), [])
    assert [f.id for f in a] == [f.id for f in b]
    assert all(f.id == f"g-{f.slot_id}" and f.item_id and f.origin == "gap_engine" for f in a)
    assert next(f for f in a if f.slot_id == "house_front").item_id == "photo.house_front"


def test_lindenweg_followups(capsys):
    facts, photos = _lindenweg()
    items, _ = fill(facts, photos)
    flags = crosscheck(items)
    # The fixture only covers the traps; mark the other required slots done so the cap of 5 shows the traps.
    for key, filler in _all_filled().items():
        if key != "photo.hak_photo" and (key not in items or items[key].status == "missing"):
            items[key] = filler
    out = gaps(items, flags)
    for f in out:
        print(f"{f.priority}. {f.id} [{f.kind}] item={f.item_id} facts={f.fact_ids} | {f.prompt_de} | {f.why_de}")
    ids = _ids(out)
    assert "hot_water_type" in ids
    assert "hak_photo" in ids
    assert len(out) <= MAX_FOLLOWUPS
    conflict = next(f for f in out if f.slot_id == "hot_water_type")
    assert {"c-tank-1", "t-14-1"} <= set(conflict.fact_ids)


def test_planner_resolution_drops_conflict_followup():
    facts, photos = _lindenweg()
    photos["hak.jpg"] = PhotoInfo(category="hak_photo", quality=PhotoQuality(ok=True), slots=["hak_photo"])
    items, _ = fill(facts, photos)
    assert "hak_photo" not in _ids(gaps(items, crosscheck(items)))
