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
