import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
VISITS = ROOT / "eval" / "visits"
KEYS = json.loads((ROOT / "app/forms/fact_keys_v1.json").read_text(encoding="utf-8"))["keys"]
FORM = json.loads((ROOT / "app/forms/standard_v1.json").read_text(encoding="utf-8"))
SLOTS = {s["id"] for z in FORM["zones"] for s in z["slots"] if s["kind"] == "photo"}
STATUSES = {"filled", "missing", "conflict", "needs_human"}
LEVELS = {"high", "medium", "info"}
VISIT_IDS = ["demo-lindenweg", "new-build-clean"]


def load(visit, name):
    return json.loads((VISITS / visit / name).read_text(encoding="utf-8"))


def value_ok(spec, value):
    t = spec["type"]
    if t == "enum":
        return value in spec["values"]
    if t == "bool":
        return isinstance(value, bool)
    if t == "number":
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and spec["min"] <= value <= spec["max"]
        )
    if t == "list":
        return isinstance(value, list) and value != [] and all(v in spec["values"] for v in value)
    if t == "text":
        return isinstance(value, str) and value != ""
    return False


@pytest.mark.parametrize("visit", VISIT_IDS)
def test_expected_matches_contract(visit):
    exp = load(visit, "expected.json")
    assert exp["visit_id"] == visit
    assert exp["description"]
    for key, item in exp["items"].items():
        if key.startswith("photo."):
            assert key[len("photo."):] in SLOTS, key
        else:
            assert key in KEYS, key
        assert item["status"] in STATUSES, key
        if "value" in item:
            assert value_ok(KEYS[key], item["value"]), (key, item["value"])
    for f in exp["flags"]:
        assert f["level"] in LEVELS and f["contains"]
    for slot in exp["followups_include"]:
        assert slot in SLOTS
    for group in ("photos", "later_photos"):
        for fname, slot in exp[group].items():
            assert (VISITS / visit / "photos" / fname).is_file(), fname
            assert slot is None or slot in SLOTS, slot
    for entry in exp["known_failures"]:
        head = entry.split(":", 1)[0]
        assert ":" in entry and (head in exp["items"] or any(f["contains"] in entry for f in exp["flags"])), entry


@pytest.mark.parametrize("visit", VISIT_IDS)
def test_transcript_shape(visit):
    t = load(visit, "transcript.json")
    assert t["meetingName"]
    segs = t["segments"]
    assert segs
    times = [s["timeSeconds"] for s in segs]
    assert times == sorted(times)
    for s in segs:
        assert isinstance(s["timeSeconds"], (int, float))
        assert s["speaker"].startswith("Speaker ")
        assert s["text"].strip()


def test_demo_segment_count():
    assert 60 <= len(load("demo-lindenweg", "transcript.json")["segments"]) <= 90


def test_demo_covers_every_trap():
    exp = load("demo-lindenweg", "expected.json")
    items, flags = exp["items"], exp["flags"]
    assert any(f["level"] == "high" and "asbestos" in f["contains"].lower() for f in flags)
    assert any(f["level"] == "high" and "meter cabinet" in f["contains"].lower() for f in flags)
    assert items["meter_cabinet.age_class"]["value"] == "pre_1990"
    assert items["meter_cabinet.board_material"]["value"] in ("wood", "pertinax")
    assert items["meter_cabinet.fuse_type"]["value"] == "screw_fuse"
    assert items["hot_water.tank_present"]["status"] == "conflict"
    assert items["photo.hak_photo"]["status"] == "missing"
    assert "hak_photo" in exp["followups_include"]
    assert "08_hak_service_connection_box.jpg" in exp["later_photos"]
    assert "08_hak_service_connection_box.jpg" not in exp["photos"]
    assert items["photo.heater_nameplate"]["status"] == "needs_human"
    assert any("unusable" in f["contains"].lower() for f in flags)
    assert items["customer.timeline"]["status"] == "filled"
    assert items["building.year"]["value"] < 1993
    text = " ".join(s["text"] for s in load("demo-lindenweg", "transcript.json")["segments"])
    for phrase in ("vor dem Sommer", "Durchlauferhitzer", "Wärmepumpe", "E-Auto"):
        assert phrase in text


def test_clean_visit_has_no_traps():
    exp = load("new-build-clean", "expected.json")
    assert not [f for f in exp["flags"] if f["level"] == "high"]
    assert 30 <= len(load("new-build-clean", "transcript.json")["segments"]) <= 50
