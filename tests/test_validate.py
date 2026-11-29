from app.models import Evidence, Fact
from app.pipeline.validate import PhotoObservation, validate_photo


def obs(key, text="seen", value=None, number=None, bbox=None, confidence=0.9):
    return {"key": key, "text": text, "value": value, "number": number, "bbox": bbox, "confidence": confidence}


def run(response, slot="roof_overview_1", drafts=(), filename="IMG_01.jpg"):
    seen = {}

    def call(model, prompt, images, schema):
        seen.update(model=model, prompt=prompt, images=images, schema=schema)
        return response

    res = validate_photo(b"img", filename, slot, list(drafts), call=call, model="m")
    return res, seen


def draft(id, key, value, file="IMG_01.jpg"):
    return Fact(
        id=id, key=key, value=value, source="on_device", confidence=0.5,
        evidence=[Evidence(type="photo", file=file)] if file else [],
    )


def test_valid_parse_builds_cloud_facts():
    res, seen = run({
        "slot_id": "roof_overview_1", "quality_issues": ["blur", "nonsense"],
        "observations": [
            obs("roof.material", "red tiles", value="clay_tile", bbox=[10, 20, 900, 800]),
            obs("roof.obstacles", "chimney", value="chimney"),
        ],
    })
    assert seen["schema"] is PhotoObservation and seen["images"] == [b"img"]
    assert [f.id for f in res.facts] == ["c-IMG_01-1", "c-IMG_01-2"]
    f = res.facts[0]
    assert (f.source, f.validated, f.model, f.item_ids) == ("cloud", True, "m", ["roof.material"])
    assert f.evidence[0].file == "IMG_01.jpg" and f.evidence[0].bbox == [10, 20, 900, 800]
    assert f.evidence[0].text == "red tiles"
    assert res.photo.category == "roof_overview_1" and res.photo.slots == ["roof_overview_1"]
    assert res.photo.quality.issues == ["blur"] and not res.photo.quality.ok
    assert res.dropped == 0


def test_drops_unasked_enum_and_range():
    res, _ = run({
        "slot_id": "meter_closeup", "quality_issues": [],
        "observations": [
            obs("roof.material", value="clay_tile"),  # not asked for this slot
            obs("meter_cabinet.meter_type", value="analog"),  # outside vocabulary
            obs("meter_cabinet.age_class", value="pre_1990"),
        ],
    }, slot="meter_closeup")
    assert [f.key for f in res.facts] == ["meter_cabinet.age_class"]
    assert res.dropped == 2 and res.photo.quality.ok


def test_number_range_and_int_normalisation():
    ok, _ = run({"slot_id": "main_fuse_label", "quality_issues": [],
                 "observations": [obs("house_connection.main_fuse_a", number=63.0)]}, slot="main_fuse_label")
    assert ok.facts[0].value == 63 and isinstance(ok.facts[0].value, int) and ok.facts[0].unit == "A"
    bad, _ = run({"slot_id": "main_fuse_label", "quality_issues": [],
                  "observations": [obs("house_connection.main_fuse_a", number=5000)]}, slot="main_fuse_label")
    assert bad.facts == [] and bad.dropped == 1


def test_bad_bbox_kept_without_bbox():
    for bb in ([5, 5, 5, 10], [0, 0, 1001, 10], [1, 2, 3], [10, 10, 5, 20]):
        res, _ = run({"slot_id": "roof_overview_1", "quality_issues": [],
                      "observations": [obs("roof.material", value="slate", bbox=bb)]})
        assert len(res.facts) == 1 and res.facts[0].evidence[0].bbox is None


def test_bool_parsing():
    res, _ = run({"slot_id": "hak_photo", "quality_issues": [],
                  "observations": [obs("house_connection.box_present", value="TRUE")]}, slot="hak_photo")
    assert res.facts[0].value is True
    res, _ = run({"slot_id": "hak_photo", "quality_issues": [],
                  "observations": [obs("house_connection.box_present", value="maybe")]}, slot="hak_photo")
    assert res.facts == [] and res.dropped == 1


def test_list_partial_unknown_items():
    res, _ = run({"slot_id": "roof_overview_1", "quality_issues": [],
                  "observations": [obs("roof.obstacles", value="chimney, Dormer, unicorn")]})
    assert res.facts[0].value == ["chimney", "dormer"]
    res, _ = run({"slot_id": "roof_overview_1", "quality_issues": [],
                  "observations": [obs("roof.obstacles", value="unicorn")]})
    assert res.facts == [] and res.dropped == 1


def test_duplicate_key_keeps_higher_confidence():
    res, _ = run({"slot_id": "roof_overview_1", "quality_issues": [], "observations": [
        obs("roof.material", value="slate", confidence=0.4),
        obs("roof.material", value="clay_tile", confidence=0.8),
    ]})
    assert [f.value for f in res.facts] == ["clay_tile"] and res.dropped == 1


def test_confidence_clamped():
    res, _ = run({"slot_id": "roof_overview_1", "quality_issues": [],
                  "observations": [obs("roof.material", value="slate", confidence=7)]})
    assert res.facts[0].confidence == 1.0


def test_triage_picks_slot_and_unknown_is_other():
    resp = {"slot_id": "hak_photo", "quality_issues": [], "observations": [
        obs("house_connection.box_present", value="true"), obs("roof.material", value="slate")]}
    res, seen = run(resp, slot=None)
    assert res.photo.category == "hak_photo" and [f.key for f in res.facts] == ["house_connection.box_present"]
    assert res.dropped == 1
    assert "hak_photo" in seen["prompt"] and "meter_closeup" in seen["prompt"]
    res, _ = run({"slot_id": "kitchen", "quality_issues": [], "observations": [obs("roof.material", value="slate")]},
                 slot=None)
    assert res.photo.category == "other" and res.photo.slots == [] and res.facts == []


def test_model_picks_different_slot_than_given():
    res, _ = run({"slot_id": "hak_photo", "quality_issues": [], "observations": [
        obs("roof.material", value="slate"), obs("house_connection.box_present", value="true")]})
    assert res.photo.category == "roof_overview_1"  # client slot is final
    assert res.facts == [] or all(f.key.startswith("roof.") for f in res.facts)
    assert [f.key for f in res.facts] == ["roof.material"]  # only keys asked for the given slot


def test_agreement_and_disagreement():
    drafts = [
        draft("d1", "roof.material", "Clay_Tile"),
        draft("d2", "roof.obstacles", ["dormer", "chimney"]),
        draft("d3", "roof.tile_type", "plain"),  # cloud silent: neither
        draft("d4", "roof.material", "slate", file="OTHER.jpg"),  # other photo: ignored
    ]
    res, _ = run({"slot_id": "roof_overview_1", "quality_issues": [], "observations": [
        obs("roof.material", value="clay_tile"), obs("roof.obstacles", value="chimney")]}, drafts=drafts)
    assert res.agreed == ["d1"]
    assert len(res.disagreements) == 1
    d = res.disagreements[0]
    assert (d.key, d.on_device_value, d.cloud_value, d.draft_fact_id, d.cloud_fact_id) == (
        "roof.obstacles", ["dormer", "chimney"], ["chimney"], "d2", "c-IMG_01-2")


def test_drafts_without_file_all_used_and_numbers_compare():
    drafts = [draft("d1", "house_connection.main_fuse_a", 63.0000001, file=None)]
    res, _ = run({"slot_id": "main_fuse_label", "quality_issues": [],
                  "observations": [obs("house_connection.main_fuse_a", number=63)]}, slot="main_fuse_label",
                 drafts=drafts)
    assert res.agreed == ["d1"] and res.disagreements == []


def test_prompt_has_keys_but_not_draft_values():
    drafts = [draft("d1", "roof.material", "draft-secret-xyz")]
    _, seen = run({"slot_id": "roof_overview_1", "quality_issues": [], "observations": []}, drafts=drafts)
    p = seen["prompt"]
    assert "roof.material" in p and "roof.obstacles" in p and "chimney" in p
    assert "building.year" not in p
    assert "draft-secret-xyz" not in p


def test_unknown_slot_id_falls_back_to_triage():
    res, seen = run({"slot_id": "hak_photo", "quality_issues": [],
                     "observations": [obs("house_connection.box_present", value="false")]}, slot="bogus")
    assert "First pick the slot" in seen["prompt"] and len(res.facts) == 1


def test_client_slot_is_final_even_when_blurry_and_model_says_other():
    res, _ = run({"slot_id": "other", "quality_issues": ["blur"], "observations": []}, slot="heater_nameplate")
    assert res.photo.category == "heater_nameplate" and res.photo.slots == ["heater_nameplate"]
    assert res.photo.quality.ok is False and res.photo.quality.issues == ["blur"]


def test_garage_roof_asbestos_suspect_observed_on_roof_slots():
    res, _ = run({"slot_id": "roof_overview_2", "quality_issues": [],
                  "observations": [obs("roof.asbestos_suspect", value="true")]}, slot="roof_overview_2")
    assert [(f.key, f.value) for f in res.facts] == [("roof.asbestos_suspect", True)]


def test_heater_photo_asks_for_tank():
    res, _ = run({"slot_id": "heater_photo", "quality_issues": [],
                  "observations": [obs("hot_water.tank_present", value="true")]}, slot="heater_photo")
    assert [f.key for f in res.facts] == ["hot_water.tank_present"]


def test_roof_overview_1_existing_systems_prompt_and_parse():
    res, seen = run({"slot_id": "roof_overview_1", "quality_issues": [],
                     "observations": [obs("roof.existing_systems", "bare roof", value="none")]},
                    slot="roof_overview_1")
    prompt = seen["prompt"]
    assert 'roof.existing_systems = ["none"]' in prompt
    assert "only partly visible" in prompt
    assert [(f.key, f.value) for f in res.facts] == [("roof.existing_systems", ["none"])]
