import importlib.util
import json
from pathlib import Path

from app.pipeline.transcript import TranscriptObservation
from app.pipeline.validate import PhotoObservation

spec = importlib.util.spec_from_file_location("eval_mod", Path(__file__).parent.parent / "eval" / "eval.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)

PHOTO = {"slot_id": "roof_overview_1", "quality_issues": [], "observations": [
    {"text": "grey wavy panels", "key": "roof.material", "value": "corrugated_cement",
     "number": None, "bbox": None, "confidence": 0.9}]}


def fake_call(model, prompt, images, schema):
    if schema is PhotoObservation:
        return PHOTO
    assert schema is TranscriptObservation
    return {"speaker_roles": [], "facts": []}


def make_visit(tmp_path, expected):
    d = tmp_path / "v1"
    (d / "photos").mkdir(parents=True)
    (d / "photos" / "roof.jpg").write_bytes(b"roof")
    base = {"visit_id": "v1", "photos": {"roof.jpg": "roof_overview_1"}}
    (d / "expected.json").write_text(json.dumps({**base, **expected}))
    return d


GOOD = {
    "items": {"roof.material": {"status": "filled", "value": "corrugated_cement"}},
    "flags": [],
}


def run(tmp_path, expected):
    return ev.eval_visit(make_visit(tmp_path, expected), call=fake_call)[0]


def test_perfect_run(tmp_path):
    r = run(tmp_path, GOOD)
    assert r["status_acc"] == 1.0 and r["value_acc"] == 1.0
    assert r["evidence_rate"] == 1.0 and r["flag_recall"] is None
    assert r["unexpected_high"] == 0 and r["failed"] == []


def test_wrong_status_lowers_accuracy(tmp_path):
    exp = {**GOOD, "items": {**GOOD["items"], "roof.orientation": {"status": "filled"}}}
    r = run(tmp_path, exp)
    assert r["status_acc"] == 0.5
    assert "item:roof.orientation" in r["failed"]


def test_missing_flag_lowers_recall(tmp_path):
    r = run(tmp_path, {**GOOD, "flags": [{"level": "high", "contains": "zaehlerschrank"}]})
    assert r["flag_recall"] == 0.0


def test_known_failure_that_passes_is_fixed(tmp_path):
    r = run(tmp_path, {**GOOD, "known_failures": ["roof.material: model used to misread it"]})
    assert "item:roof.material" in r["fixed"]
    assert r["failed"] == []


def test_cache_miss_reported(tmp_path):
    def miss(*a, **k):
        raise RuntimeError("MOCK_GEMINI=1, but no cache entry for this call (x)")

    r = ev.eval_visit(make_visit(tmp_path, GOOD), call=miss)[0]
    assert r["no_cache"] is True


def test_later_pass_expects_later_slot_filled_and_drops_its_flags():
    exp = {"later_photos": {"hak.jpg": "hak_photo"},
           "items": {"photo.hak_photo": {"status": "missing"}},
           "flags": [{"level": "medium", "contains": "Missing required photo: hak_photo"},
                     {"level": "high", "contains": "asbestos"}],
           "followups_include": ["hak_photo", "heater_nameplate"]}
    out = ev.expected_after_later(exp)
    assert out["items"]["photo.hak_photo"] == {"status": "filled"}
    assert [f["contains"] for f in out["flags"]] == ["asbestos"]
    assert out["followups_include"] == ["heater_nameplate"]
    assert exp["items"]["photo.hak_photo"] == {"status": "missing"}  # input untouched


def test_later_run_scored_against_later_expectations(tmp_path):
    d = make_visit(tmp_path, {**GOOD, "photos": {"roof.jpg": "roof_overview_1"},
                              "later_photos": {"hak.jpg": "hak_photo"},
                              "items": {**GOOD["items"], "photo.hak_photo": {"status": "missing"}}})
    (d / "photos" / "hak.jpg").write_bytes(b"hak")
    first, later = ev.eval_visit(d, call=fake_call)
    assert "item:photo.hak_photo" not in first["failed"]
    assert "item:photo.hak_photo" not in later["failed"]


def test_failed_item_diagnostics_show_values_only_for_non_text_keys(tmp_path, capsys):
    exp = {**GOOD, "items": {"roof.material": {"status": "filled", "value": "slate"},
                             "hot_water.notes": {"status": "filled"}}}
    r = run(tmp_path, exp)
    assert "roof.material: expected filled=\"slate\" got filled=\"corrugated_cement\"" in r["failed_detail"]
    assert "hot_water.notes: expected filled got missing" in r["failed_detail"]
    ev.print_table([{**r, "visit": "v"}])
    assert "expected filled=\"slate\"" in capsys.readouterr().out


def test_unexpected_high_flag_texts_reported(tmp_path):
    r = run(tmp_path, {**GOOD, "flags": []})
    assert r["unexpected_high"] == len(r["unexpected_high_texts"])
