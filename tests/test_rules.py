import json
from pathlib import Path

import pytest

from app.forms import load_fact_keys
from app.models import Condition, Evidence, Fact, Item, PhotoInfo, PhotoQuality
from app.pipeline.crosscheck import crosscheck
from app.pipeline.fill import fill
from app.rules import holds


def _items(**values) -> dict[str, Item]:
    return {k.replace("__", "."): Item(value=v, status="filled") for k, v in values.items()}


@pytest.mark.parametrize(
    ("op", "value", "item_value", "expected"),
    [
        ("lt", 1993, 1968, True),
        ("lt", 1993, 1995, False),
        ("gte", 35, 35, True),
        ("eq", True, True, True),
        ("eq", True, 1, False),
        ("eq", "screw_fuse", "Screw_Fuse", True),
        ("neq", "wood", "pertinax", True),
        ("in", ["fibre_cement", "corrugated_cement"], "corrugated_cement", True),
        ("in", ["chimney"], ["dormer", "chimney"], True),
        ("in", ["chimney"], ["dormer"], False),
        ("lt", 1993, "1968", False),
        ("present", None, "x", True),
        ("missing", None, "x", False),
    ],
)
def test_ops(op, value, item_value, expected):
    cond = Condition(fact_key="k", op=op, value=value)
    assert holds(cond, {"k": Item(value=item_value, status="filled")}) is expected


def test_missing_counts_unusable_statuses():
    cond = Condition(fact_key="k", op="missing")
    assert holds(cond, {})
    assert holds(cond, {"k": Item(value=None, status="missing")})
    assert holds(cond, {"k": Item(value=None, status="conflict")})
    assert not holds(cond, {"k": Item(value=40, status="needs_human")})


def test_comparison_on_absent_value_is_false():
    assert not holds(Condition(fact_key="k", op="lt", value=1993), {})
    assert not holds(Condition(fact_key="k", op="neq", value="x"), {})


def test_flag_rules_use_catalog_values():
    cat = load_fact_keys()["keys"]
    path = Path(__file__).parent.parent / "app" / "forms" / "flag_rules_v1.json"
    for r in json.loads(path.read_text(encoding="utf-8")):
        for c in r["when"]:
            spec = cat[c["fact_key"]]
            vals = c["value"] if isinstance(c["value"], list) else [c["value"]]
            if spec["type"] in {"enum", "list"} and c["op"] in {"eq", "neq", "in"}:
                assert set(vals) <= set(spec["values"]), r["id"]


def _fact(fid, key, value, source, file=None, quote=None):
    ev = Evidence(type="photo", file=file) if file else Evidence(type=source, quote=quote)
    return Fact(id=fid, key=key, value=value, source=source, confidence=0.9, validated=source == "cloud",
                evidence=[ev])


def _lindenweg():
    facts = [
        _fact("pr-1", "building.year", 1968, "prior"),
        _fact("c-roof-1", "roof.material", "corrugated_cement", "cloud", file="roof.jpg"),
        _fact("c-meter-1", "meter_cabinet.board_material", "wood", "cloud", file="meter.jpg"),
        _fact("c-meter-2", "meter_cabinet.fuse_type", "screw_fuse", "cloud", file="meter.jpg"),
        _fact("c-meter-3", "meter_cabinet.age_class", "pre_1990", "cloud", file="meter.jpg"),
        _fact("c-tank-1", "hot_water.tank_present", True, "cloud", file="tank.jpg"),
        _fact("t-14-1", "hot_water.tank_present", False, "transcript", quote="nur ein kleiner Boiler unter der Spuele"),
        _fact("t-20-1", "customer.timeline", "6_months", "transcript", quote="am liebsten vor dem Sommer"),
    ]
    ok = PhotoQuality(ok=True)
    photos = {
        "roof.jpg": PhotoInfo(category="roof_overview_1", quality=ok, slots=["roof_overview_1"]),
        "meter.jpg": PhotoInfo(category="meter_cabinet_open", quality=ok, slots=["meter_cabinet_open"]),
        "tank.jpg": PhotoInfo(category="hot_water_tank_photo", quality=ok, slots=["hot_water_tank_photo"]),
        "basement.jpg": PhotoInfo(category="heater_photo", quality=PhotoQuality(ok=False, issues=["blur"]),
                                  slots=["heater_photo"]),
    }
    return facts, photos


def test_lindenweg_traps_are_flagged():
    facts, photos = _lindenweg()
    items, _ = fill(facts, photos)
    flags = crosscheck(items)
    texts = [(f.level, f.kind, f.item_id) for f in flags]

    assert ("high", "overlooked", "roof.material") in texts  # asbestos: prior year 1968 + corrugated cement
    assert ("high", "overlooked", "meter_cabinet.board_material") in texts
    assert ("high", "conflict", "hot_water.tank_present") in texts
    assert ("medium", "missing", "photo.hak_photo") in texts
    assert ("medium", "quality", "photo.heater_photo") in texts
    assert flags[0].level == "high"
    conflict = next(f for f in flags if f.kind == "conflict")
    assert {e.fact_id for e in conflict.evidence} == {"c-tank-1", "t-14-1"}


def test_planner_resolution_clears_conflict_flag():
    facts, photos = _lindenweg()
    facts.append(Fact(id="u-1", key="hot_water.tank_present", value=True, source="user", validated=True,
                      confidence=1.0, evidence=[Evidence(type="user", text="planner: photo is right")]))
    items, _ = fill(facts, photos)
    flags = crosscheck(items)
    assert not any(f.kind == "conflict" for f in flags)
    assert items["hot_water.tank_present"].status == "filled"


def test_added_photo_clears_missing_flag():
    facts, photos = _lindenweg()
    photos["hak.jpg"] = PhotoInfo(category="hak_photo", quality=PhotoQuality(ok=True), slots=["hak_photo"])
    items, _ = fill(facts, photos)
    assert not any(f.item_id == "photo.hak_photo" for f in crosscheck(items))


def test_asbestos_flag_from_garage_roof_suspect_single_flag():
    flags = crosscheck(_items(building__year=1968, roof__material="concrete_tile", roof__asbestos_suspect=True))
    asb = [f for f in flags if "asbestos" in f.text.lower()]
    assert len(asb) == 1 and asb[0].level == "high"


def test_asbestos_material_rule_kept_and_not_doubled():
    flags = crosscheck(_items(building__year=1968, roof__material="corrugated_cement", roof__asbestos_suspect=True))
    assert len([f for f in flags if "asbestos" in f.text.lower()]) == 1
    flags = crosscheck(_items(building__year=1968, roof__material="fibre_cement"))
    assert len([f for f in flags if "asbestos" in f.text.lower()]) == 1


def test_no_asbestos_flag_for_new_building_or_clean_roofs():
    assert not [f for f in crosscheck(_items(building__year=2005, roof__asbestos_suspect=True)) if "asbestos" in f.text.lower()]
    assert not [f for f in crosscheck(_items(building__year=1968, roof__asbestos_suspect=False)) if "asbestos" in f.text.lower()]
