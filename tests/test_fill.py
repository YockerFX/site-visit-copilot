from app.forms import load_fact_keys, load_form
from app.grounding import enforce_grounding
from app.models import Evidence, Fact, Item, PhotoInfo, PhotoQuality
from app.pipeline.fill import fill

TANK = "hot_water.tank_present"
FUSE = "house_connection.main_fuse_a"


def fact(id, key, value, source="cloud", conf=0.9, validated=False, ev=True):
    evidence = [Evidence(type="photo" if source == "cloud" else "transcript", text="e")] if ev else []
    return Fact(id=id, key=key, value=value, source=source, confidence=conf, validated=validated, evidence=evidence)


def run(facts, photos=None):
    return fill(facts, photos or {})


def test_grounding_demotes_fake_fact_id():
    items = {"k": Item(value=1, status="filled", confidence=1, evidence=[Evidence(type="photo", fact_id="nope")])}
    assert enforce_grounding(items, [])["k"].status == "missing"


def test_every_filled_item_cites_existing_ids():
    facts = [
        fact("c1", TANK, True),
        fact("c2", "building.type", "detached"),
        fact("c3", "roof.obstacles", ["chimney"], ev=False),
    ]
    items, all_facts = run(
        facts, {"a.jpg": PhotoInfo(category="x", quality=PhotoQuality(ok=True), slots=["house_front"])}
    )
    ids = {f.id for f in all_facts}
    filled = [i for i in items.values() if i.status == "filled"]
    assert filled
    for item in filled:
        assert item.evidence and all(e.fact_id in ids for e in item.evidence)


def test_hot_water_conflict():
    items, _ = run([fact("c1", TANK, True), fact("t1", TANK, False, source="transcript")])
    it = items[TANK]
    assert it.status == "conflict" and it.value is None
    assert it.note == "cloud: true vs transcript: false"
    assert {e.fact_id for e in it.evidence} == {"c1", "t1"}


def test_planner_validated_fact_resolves_conflict():
    facts = [
        fact("c1", TANK, True),
        fact("t1", TANK, False, source="transcript"),
        fact("u1", TANK, True, source="user", conf=1.0, validated=True),
    ]
    it = run(facts)[0][TANK]
    assert it.status == "filled" and it.value is True and it.confidence == 1.0 and it.source == "user"
    assert [e.fact_id for e in it.evidence] == ["u1"]


def test_last_validated_user_fact_wins():
    facts = [
        fact("u1", TANK, True, source="user", validated=True),
        fact("u2", TANK, False, source="user", validated=True),
    ]
    assert run(facts)[0][TANK].value is False


def test_on_device_vs_cloud_disagreement_cloud_wins():
    facts = [fact("d1", "building.type", "terraced", source="on_device"), fact("c1", "building.type", "detached")]
    it = run(facts)[0]["building.type"]
    assert it.status == "filled" and it.value == "detached"
    assert {e.fact_id for e in it.evidence} == {"c1"}


def test_source_priority_cloud_over_transcript_when_equal():
    facts = [
        fact("t1", "building.type", "Detached ", source="transcript", conf=0.99),
        fact("c1", "building.type", "detached", conf=0.7),
    ]
    it = run(facts)[0]["building.type"]
    assert it.status == "filled" and it.value == "detached" and it.confidence == 0.99
    assert {e.fact_id for e in it.evidence} == {"c1", "t1"}


def test_numeric_single_cloud_needs_human():
    it = run([fact("c1", FUSE, 35)])[0][FUSE]
    assert it.status == "needs_human" and it.value == 35
    assert it.note == "single source, needs confirmation"


def test_numeric_cloud_and_transcript_agree_filled():
    it = run([fact("c1", FUSE, 35), fact("t1", FUSE, 35.0, source="transcript")])[0][FUSE]
    assert it.status == "filled" and it.value == 35


def test_stated_numbers_fill_from_one_source():
    items, _ = run([fact("t1", "building.year", 1968, source="transcript"),
                    fact("t2", "customer.consumption_kwh", 4800, source="transcript")])
    assert items["building.year"].status == "filled" and items["building.year"].value == 1968
    assert items["customer.consumption_kwh"].status == "filled"


def test_single_cross_source_number_disagreement_still_conflict():
    items, _ = run([fact("c1", "building.year", 1968), fact("t1", "building.year", 1975, source="transcript")])
    assert items["building.year"].status == "conflict"


def test_two_source_keys_all_need_confirmation():
    for key, val in [("heating.power_kw", 20), ("hot_water.tank_volume_l", 150), ("access.stairs_width", 90)]:
        assert load_fact_keys()["keys"][key]["confirm"] == "two_sources"
        assert run([fact("c1", key, val)])[0][key].status == "needs_human"


def test_numeric_consultant_answer_alone_filled():
    it = run([fact("a1", "building.year", 1975, source="user", conf=1.0)])[0]["building.year"]
    assert it.status == "filled" and it.value == 1975


def test_numeric_conflict():
    it = run([fact("c1", FUSE, 35), fact("t1", FUSE, 50, source="transcript")])[0][FUSE]
    assert it.status == "conflict" and it.note == "cloud: 35 vs transcript: 50"


def test_lists_compared_as_sets():
    facts = [
        fact("c1", "roof.obstacles", ["chimney", "dormer"]),
        fact("t1", "roof.obstacles", ["dormer", "chimney"], source="transcript"),
    ]
    assert run(facts)[0]["roof.obstacles"].status == "filled"
    facts[1] = fact("t1", "roof.obstacles", ["chimney"], source="transcript")
    assert run(facts)[0]["roof.obstacles"].status == "conflict"


def test_bool_is_not_a_number_in_comparison():
    facts = [fact("c1", TANK, True), fact("t1", TANK, 1, source="transcript")]
    assert run(facts)[0][TANK].status == "conflict"


def test_only_on_device_needs_human():
    facts = [fact("d1", "building.type", "terraced", source="on_device", conf=0.4),
             fact("d2", "building.type", "detached", source="on_device", conf=0.6)]
    it = run(facts)[0]["building.type"]
    assert it.status == "needs_human" and it.value == "detached"
    assert it.note == "on-device draft, not validated" and it.evidence[0].fact_id


def test_only_prior_filled_and_numeric_prior_needs_human():
    items, _ = run([
        fact("p1", "building.type", "detached", source="prior", conf=0.6),
        fact("p2", "building.year", 1980, source="prior", conf=0.5),
    ])
    assert items["building.type"].status == "filled" and items["building.type"].note == "from prior data"
    assert items["building.type"].confidence == 0.6
    assert items["building.year"].status == "needs_human"
    assert items["building.year"].note == "prior estimate, needs confirmation"


def test_empty_input_missing_everywhere():
    items, facts = run([])
    assert facts == []
    keys = load_fact_keys()["keys"]
    for k in keys:
        assert items[k].status == "missing" and items[k].note == "no fact"


def test_photo_slots():
    ok = PhotoInfo(category="x", quality=PhotoQuality(ok=True), slots=["hak_photo"])
    bad = PhotoInfo(category="x", quality=PhotoQuality(ok=False, issues=["blur"]), slots=["house_front", "hak_photo"])
    items, facts = run([], {"b.jpg": bad, "a.jpg": ok})
    assert items["photo.hak_photo"].status == "filled" and items["photo.hak_photo"].value == ["a.jpg"]
    assert items["photo.house_front"].status == "needs_human"
    assert "blur" in items["photo.house_front"].note
    assert items["photo.roof_overview_1"].status == "missing" and items["photo.roof_overview_1"].note == "no photo"
    ph = {f.id: f for f in facts}
    assert ph["ph-a-hak_photo"].confidence == 1.0 and ph["ph-b-hak_photo"].confidence == 0.5
    assert ph["ph-b-hak_photo"].validated and ph["ph-b-hak_photo"].source == "cloud"
    assert all(e.fact_id in ph for e in items["photo.hak_photo"].evidence)


def test_all_keys_and_photo_slots_present():
    items, _ = run([])
    expected = set(load_fact_keys()["keys"]) | {
        f"photo.{s['id']}" for z in load_form()["zones"] for s in z["slots"] if s["kind"] == "photo"
    }
    assert set(items) == expected


def test_text_facts_join_without_conflict():
    facts = [
        fact("t1", "customer.other_wishes", "wants a wallbox", source="transcript", conf=0.8),
        fact("c1", "customer.other_wishes", "battery storage", conf=0.6),
        fact("t2", "customer.other_wishes", " Wants a Wallbox ", source="transcript", conf=0.95),
    ]
    it = run(facts)[0]["customer.other_wishes"]
    assert it.status == "filled"
    assert it.value == "battery storage; Wants a Wallbox"
    assert it.confidence == 0.95
    assert {e.fact_id for e in it.evidence} == {"c1", "t1", "t2"}


def test_text_validated_user_still_wins():
    facts = [
        fact("t1", "building.notes", "garage left", source="transcript"),
        fact("u1", "building.notes", "garage right", source="user", conf=1.0, validated=True),
    ]
    it = run(facts)[0]["building.notes"]
    assert it.value == "garage right" and it.source == "user"


PITCH = "roof.pitch_deg"


def tfact(id, key, value, segment, conf=0.8):
    return Fact(
        id=id, key=key, value=value, source="transcript", confidence=conf,
        evidence=[Evidence(type="transcript", segment=segment, quote="q")],
    )


def test_numeric_self_correction_later_segment_wins():
    it = run([tfact("t10-1", PITCH, 30.0, 10, 0.9), tfact("t50-1", PITCH, 38.0, 50, 0.6)])[0][PITCH]
    assert it.status == "filled" and it.value == 38.0 and it.confidence == 0.6
    assert {e.fact_id for e in it.evidence} == {"t10-1", "t50-1"}
    assert "later statement superseded" in it.note


def test_numeric_cross_source_still_conflict():
    it = run([tfact("t1", PITCH, 30.0, 10), fact("c1", PITCH, 38.0)])[0][PITCH]
    assert it.status == "conflict" and it.value is None


ASB = "roof.asbestos_suspect"


def test_asbestos_any_true_wins_over_clean_roof():
    items, _ = run([fact("c1", ASB, False), fact("c2", ASB, True), fact("c3", ASB, False)])
    it = items[ASB]
    assert it.status == "filled" and it.value is True
    assert [e.fact_id for e in it.evidence] == ["c2"]


def test_asbestos_all_false_is_false_and_never_conflict():
    it = run([fact("c1", ASB, False), fact("c2", ASB, False)])[0][ASB]
    assert it.status == "filled" and it.value is False
    it = run([fact("c1", ASB, True), fact("t1", ASB, False, source="transcript")])[0][ASB]
    assert it.status == "filled" and it.value is True
