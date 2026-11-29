from pathlib import Path

import pytest

from app.forms import load_reonic_map
from app.models import Evidence, Item
from app.pipeline.fill import fill
from app.reonic import load_checklist, to_reonic

MAP = load_reonic_map()["items"]


def rid(key: str) -> str:
    return next(i for i, s in MAP.items() if s.get("key") == key)


def rid_title(title: str) -> str:
    return next(i for i, s in MAP.items() if s["title"] == title)


def checklist(ids=None) -> dict:
    return {"blocks": [{"items": [{"id": i} for i in (ids if ids is not None else MAP)]}]}


def it(value, status="filled", conf=0.9, fid="f1", note=None):
    return Item(
        value=value,
        status=status,
        confidence=conf,
        evidence=[Evidence(type="transcript", fact_id=fid, quote="q")],
        note=note,
    )


def run(items):
    return to_reonic(items, checklist())


def test_enum_maps_option_text_and_copies_status():
    out = run({"customer.desired_kwp": it("5_7", conf=0.7)})[rid("customer.desired_kwp")]
    assert out.value == "5-7 kWp" and out.status == "filled" and out.confidence == 0.7
    assert out.evidence[0].fact_id == "f1"


def test_enum_value_without_option_is_missing():
    out = run({"customer.timeline": it("open")})[rid("customer.timeline")]
    assert out.status == "missing" and out.value is None
    assert out.note == "value 'open' has no checklist option"
    out = run({"building.listed": it("unknown")})[rid("building.listed")]
    assert out.status == "missing"


def test_enum_conflict_and_needs_human():
    key = "customer.owner"
    c = run({key: Item(status="conflict", evidence=[Evidence(type="photo", fact_id="a")], note="cloud: x vs transcript: y")})
    assert c[rid(key)].status == "conflict" and c[rid(key)].value is None
    assert c[rid(key)].note == "cloud: x vs transcript: y"
    n = run({key: it("not_owner", status="needs_human", fid="a")})[rid(key)]
    assert n.status == "needs_human" and n.value == "Not the owner"


def test_bool():
    key = "customer.smart_energy"
    assert run({key: it(True)})[rid(key)].value == "Yes"
    assert run({key: it(False)})[rid(key)].value == "No"
    assert run({})[rid(key)].status == "missing"


def test_text_passthrough():
    out = run({"building.notes": it("garage left")})[rid("building.notes")]
    assert out.value == "garage left" and out.status == "filled"


def test_number_text_integral_and_fractional():
    key = "roof.pitch_deg"
    assert run({key: it(35.0)})[rid(key)].value == "35 deg"
    assert run({key: it(32.5, status="needs_human")})[rid(key)].value == "32.5 deg"
    assert run({key: it(32.5, status="needs_human")})[rid(key)].status == "needs_human"
    assert run({"access.stairs_width": it(80)})[rid("access.stairs_width")].value == "narrowest passage 80 cm"


def test_checkbox_conflict_hot_water():
    items = {
        "hot_water.tank_present": Item(
            status="conflict",
            evidence=[Evidence(type="photo", fact_id="c1"), Evidence(type="transcript", fact_id="t1")],
            note="cloud: true vs transcript: false",
        ),
        "hot_water.instantaneous_heater": it(False, fid="c2"),
    }
    out = run(items)[rid_title("How is hot water supplied?")]
    assert out.status == "conflict" and out.value is None
    assert out.note == "cloud: true vs transcript: false"
    assert {e.fact_id for e in out.evidence} == {"c1", "t1", "c2"}


def test_checkbox_both_true_and_one_true():
    cid = rid_title("How is hot water supplied?")
    both = run({"hot_water.tank_present": it(True, fid="a"), "hot_water.instantaneous_heater": it(True, fid="b")})[cid]
    assert both.value == ["Hot water storage tank", "Instantaneous water heater"] and both.status == "filled"
    one = run({"hot_water.tank_present": it(False, fid="a"), "hot_water.instantaneous_heater": it(True, fid="b", conf=0.6)})[cid]
    assert one.value == ["Instantaneous water heater"] and one.confidence == 0.9


def test_checkbox_needs_human_and_missing():
    cid = rid_title("How is hot water supplied?")
    nh = run({"hot_water.tank_present": it(True, status="needs_human")})[cid]
    assert nh.status == "needs_human" and nh.value == ["Hot water storage tank"]
    assert run({})[cid].status == "missing"


def test_image_union_across_slots():
    cid = rid_title("Photos of the meter cabinet")
    items = {
        "photo.meter_cabinet_open": it(["b.jpg"], fid="p1"),
        "photo.meter_closeup": it(["a.jpg", "b.jpg"], fid="p2"),
        "photo.meter_cabinet_interior": Item(status="missing", note="no photo"),
    }
    out = run(items)[cid]
    assert out.value == ["a.jpg", "b.jpg"] and out.status == "filled"
    assert {e.fact_id for e in out.evidence} == {"p1", "p2"}


def test_image_needs_human_and_missing():
    cid = rid_title("Photos of the roof surfaces")
    nh = run({"photo.roof_overview_1": it(["x.jpg"], status="needs_human", fid="p")})[cid]
    assert nh.status == "needs_human" and nh.value == ["x.jpg"]
    miss = run({})[cid]
    assert miss.status == "missing" and miss.note == "no photo"


DERIVED = rid_title("Meter cabinet replacement")


def test_derived_yes_wood_board():
    out = run({"meter_cabinet.board_material": it("wood", fid="m1")})[DERIVED]
    assert out.value == "Yes" and out.status == "filled"
    assert out.note == "derived: meter_cabinet.board_material in [wood, pertinax]"
    assert [e.fact_id for e in out.evidence] == ["m1"]


def test_derived_yes_needs_human_when_source_unconfirmed():
    out = run({"meter_cabinet.fuse_type": it("screw_fuse", status="needs_human")})[DERIVED]
    assert out.value == "Yes" and out.status == "needs_human"


def test_derived_no_modern():
    items = {
        "meter_cabinet.age_class": it("post_2007", conf=0.8, fid="a"),
        "meter_cabinet.board_material": it("modern_plastic_metal", conf=0.6, fid="b"),
    }
    out = run(items)[DERIVED]
    assert out.value == "No" and out.status == "filled" and out.confidence == 0.6
    assert {e.fact_id for e in out.evidence} == {"a", "b"}


def test_derived_not_sure_and_missing():
    out = run({"meter_cabinet.age_class": it("1990_2007", fid="a")})[DERIVED]
    assert out.value == "Not sure" and out.confidence == 0.5 and out.status == "filled"
    assert out.evidence[0].fact_id == "a"
    assert run({})[DERIVED].status == "missing"


def test_unmapped_is_missing_with_reason():
    out = run({})[rid_title("Wall penetration, inside")]
    assert out.status == "missing" and out.note == MAP[rid_title("Wall penetration, inside")]["reason"]


def test_only_items_in_checklist_are_output():
    keep = [rid("customer.owner"), rid_title("Wall penetration, inside")]
    out = to_reonic({}, checklist(keep))
    assert set(out) == set(keep)
    assert to_reonic({}, {"blocks": []}) == {}


def test_filled_without_fact_id_is_demoted():
    ungrounded = Item(value="5_7", status="filled", confidence=0.9, evidence=[Evidence(type="transcript")])
    out = run({"customer.desired_kwp": ungrounded})[rid("customer.desired_kwp")]
    assert out.status == "missing" and out.value is None and out.note == "no grounded evidence"
    bare = Item(value=True, status="filled", confidence=0.9)
    assert run({"customer.smart_energy": bare})[rid("customer.smart_energy")].status == "missing"


def test_real_checklist_empty_fill_is_all_missing():
    path = Path("data/reonic/checklist.example.en.json")
    if not path.exists():
        pytest.skip("real Reonic checklist not available")
    checklist_real = load_checklist(str(path))
    items, _ = fill([], {})
    out = to_reonic(items, checklist_real)
    assert len(out) == len(MAP)
    assert {i.status for i in out.values()} == {"missing"}
