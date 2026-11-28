import time

from app.models import Evidence, Fact, SyncAnswer
from app.pipeline.run import PhotoIn, run_visit
from app.pipeline.transcript import TranscriptObservation
from app.pipeline.validate import PhotoObservation

PHOTO_RESP = {
    b"roof": {"slot_id": "roof_overview_1", "quality_issues": [], "observations": [
        {"text": "grey wavy panels", "key": "roof.material", "value": "corrugated_cement",
         "number": None, "bbox": None, "confidence": 0.9}]},
    b"tank": {"slot_id": "hot_water_tank_photo", "quality_issues": [], "observations": [
        {"text": "storage tank", "key": "hot_water.tank_present", "value": "true",
         "number": None, "bbox": None, "confidence": 0.9}]},
}
TRANSCRIPT = {"segments": [{"speaker": "S1", "text": "nur ein kleiner Boiler unter der Spuele"}]}
SPOKEN = {"speaker_roles": [], "facts": [{"segment": 0, "quote": "nur ein kleiner Boiler unter der Spuele",
                                         "key": "hot_water.tank_present", "value": "false", "number": None,
                                         "confidence": 0.9}]}


def make_call(transcript_fails=False):
    def call(model, prompt, images, schema):
        if schema is PhotoObservation:
            return PHOTO_RESP[images[0]]
        assert schema is TranscriptObservation
        if transcript_fails:
            raise RuntimeError("secret transcript text")
        return SPOKEN

    return call


def photos():
    return [PhotoIn("roof.jpg", b"roof", "roof_overview_1"), PhotoIn("tank.jpg", b"tank", "hot_water_tank_photo")]


def prior():
    return Fact(id="pr-1", key="building.year", value=1968, source="prior", confidence=0.9,
                evidence=[Evidence(type="prior", text="register")])


def test_lindenweg_run_flags_conflict_and_asbestos():
    run = run_visit(photos(), TRANSCRIPT, [], [prior()], call=make_call())
    p = run.result.progress
    assert (p.triage, p.facts, p.fill, p.crosscheck) == ("done",) * 4
    kinds = {(f.kind, f.item_id) for f in run.result.flags}
    assert ("conflict", "hot_water.tank_present") in kinds
    assert any(f.item_id == "roof.material" and "sbestos" in f.text for f in run.result.flags)
    assert run.internal["hot_water.tank_present"].status == "conflict"
    assert set(run.result.photos) == {"roof.jpg", "tank.jpg"}


def test_failing_transcript_step_keeps_photo_facts():
    run = run_visit(photos(), TRANSCRIPT, [], [prior()], call=make_call(transcript_fails=True))
    assert run.result.progress.facts == "error"
    assert run.result.progress.fill == "done"
    assert run.internal["roof.material"].status == "filled"
    assert run.internal["hot_water.tank_present"].status != "conflict"


def test_filled_items_have_fact_evidence():
    ans = [SyncAnswer(client_id="1", slot_id="roof_overview_1", value=None, captured_at="t")]
    run = run_visit(photos(), TRANSCRIPT, ans, [prior()], call=make_call())
    filled = [i for i in run.internal.values() if i.status == "filled"]
    assert filled
    assert all(any(e.fact_id for e in i.evidence) for i in filled)
    ids = {f.id for f in run.result.facts}
    assert all(e.fact_id in ids for i in filled for e in i.evidence if e.fact_id)


def test_flag_item_ids_become_reonic_ids():
    from app.forms import load_reonic_map

    m = load_reonic_map()["items"]
    hw = next(i for i, s in m.items() if "hot_water.tank_present" in s.get("parts", {}))
    run = run_visit(photos(), TRANSCRIPT, [], [prior()], {"items": [{"id": hw}]}, call=make_call())
    assert set(run.result.items) == {hw}
    conflict = next(f for f in run.result.flags if f.kind == "conflict")
    assert conflict.item_id == hw
    assert any(f.item_id == "roof.material" for f in run.result.flags)  # unmapped stays internal


def test_run_returns_ranked_followups_with_slot_ids():
    run = run_visit(photos(), TRANSCRIPT, [], [prior()], call=make_call())
    assert 1 <= len(run.followups) <= 5
    assert [f.priority for f in run.followups] == list(range(1, len(run.followups) + 1))
    assert all(f.slot_id and f.item_id and f.origin == "gap_engine" for f in run.followups)


def test_photos_run_in_parallel_and_keep_input_order():
    delay = 0.2

    def call(model, prompt, images, schema):
        if schema is PhotoObservation:
            time.sleep(delay)
            return {"slot_id": "roof_overview_1", "quality_issues": [], "observations": []}
        return SPOKEN

    ps = [PhotoIn(f"p{i}.jpg", b"x%d" % i, None) for i in range(4)]
    t0 = time.monotonic()
    run = run_visit(ps, TRANSCRIPT, [], [], call=call)
    elapsed = time.monotonic() - t0
    print(f"parallel 4 photos: {elapsed:.2f}s vs {4 * delay:.2f}s serial")
    assert elapsed < 2 * delay
    assert list(run.result.photos) == [p.filename for p in ps]
