from app.models import SyncAnswer
from app.pipeline.answers import answers_to_facts


def ans(slot, value, cid="c1"):
    return SyncAnswer(client_id=cid, slot_id=slot, value=value, captured_at="2026-11-28T10:00:00Z")


def test_choice_produces_one_fact_per_mapped_key():
    facts = answers_to_facts([ans("hot_water_type", "Durchlauferhitzer")])
    by_key = {f.key: f for f in facts}
    assert by_key["hot_water.tank_present"].value is False
    assert by_key["hot_water.instantaneous_heater"].value is True
    assert len(facts) == 2
    for f in facts:
        assert f.source == "user" and not f.validated and f.confidence == 1.0
        assert f.item_ids == [f.key]
        assert f.evidence[0].type == "user" and "hot_water_type" in f.evidence[0].text


def test_unknown_label_or_empty_mapping_skipped():
    assert answers_to_facts([ans("hot_water_type", "weiss nicht")]) == []
    assert answers_to_facts([ans("hot_water_type", "gibts nicht")]) == []
    assert answers_to_facts([ans("roof_existing_systems", "mehreres")]) == []


def test_number_in_range():
    (f,) = answers_to_facts([ans("building_year", 1975)])
    assert f.key == "building.year" and f.value == 1975


def test_number_out_of_range_and_bool_rejected():
    assert answers_to_facts([ans("building_year", 1700)]) == []
    assert answers_to_facts([ans("building_year", 2100)]) == []
    assert answers_to_facts([ans("building_year", True)]) == []
    assert answers_to_facts([ans("building_year", "1975")]) == []


def test_distance_bucket_not_derived():
    (f,) = answers_to_facts([ans("hp_neighbour_distance", 4)])
    assert f.key == "heat_pump.distance_to_neighbour_m"


def test_unknown_and_other_slots_skipped():
    assert answers_to_facts([ans("nope", "ja"), ans("house_front", "x")]) == []


def test_ids_deterministic():
    a = answers_to_facts([ans("hot_water_type", "beides", cid="x9")])
    b = answers_to_facts([ans("hot_water_type", "beides", cid="x9")])
    assert [f.id for f in a] == ["a-x9-1", "a-x9-2"] == [f.id for f in b]
