import pytest
from pydantic import ValidationError

from app.models import (
    Fact,
    FollowUp,
    Result,
    SyncBatch,
    SyncResponse,
    TriggerRule,
    VisitPacket,
)

FACT = {
    "id": "p3-1", "key": "meter_cabinet.age_class", "value": "old", "unit": None, "item_ids": ["i1"],
    "source": "cloud", "model": "gemini-4-neon", "validated": True, "confidence": 0.8,
    "evidence": [{"type": "photo", "file": "photo_03.jpg", "bbox": [0, 0, 500, 500], "text": "ferraris meter"}],
}
FOLLOWUP = {
    "id": "f1", "item_id": None, "slot_id": "s1", "zone_id": "z1", "kind": "retake",
    "prompt_de": "Bitte nochmal.", "reason": "blur", "why_de": "Unscharf.", "impact": None,
    "priority": 1, "answer_type": "photo", "choices": [], "fact_ids": ["p3-1"], "origin": "zone_check",
}
RULE = {
    "id": "r1", "description": "old meter", "when": [{"fact_key": "meter_cabinet.age_class", "op": "eq", "value": "old"}],
    "then": {"kind": "photo", "prompt_de": "Zaehlerschrank innen?", "why_de": "Wichtig.", "impact": None,
             "answer_type": "photo", "slot_id": "s2", "item_id": None, "priority": 2},
    "flag": {"level": "high", "kind": "overlooked", "text": "Old cabinet"},
}
PACKET = {
    "visit_id": "v1",
    "form": {"version": "1", "zones": [{"id": "z1", "title_de": "Keller", "order": 1, "slots": [
        {"id": "s1", "kind": "photo", "required": True, "prompt_de": "Foto", "hint_de": "", "fact_keys": ["k"],
         "expects_number": False, "choices": [], "unit": None}]}]},
    "priors": [FACT], "rules": [RULE],
}
BATCH = {
    "client_batch_id": "b1",
    "answers": [{"client_id": "a1", "slot_id": "s1", "value": 35, "captured_at": "2026-11-28T10:00:00Z"}],
    "photos": [{"client_id": "c1", "slot_id": "s1", "filename": "a.jpg", "captured_at": "2026-11-28T10:00:00Z",
                "sharpness": 0.9, "quality_issues": []}],
    "audio": [{"client_id": "c2", "zone_id": "z1", "filename": "a.m4a", "duration_s": 3.5,
               "captured_at": "2026-11-28T10:00:00Z"}],
    "draft_facts": [FACT],
}
RESULT = {
    "items": {"i1": {"value": "old", "status": "filled", "confidence": 0.9, "note": None, "source": "pipeline",
                     "evidence": [{"type": "photo", "file": "photo_03.jpg", "fact_id": "p3-1"}]}},
    "photos": {"photo_03.jpg": {"category": "meter", "quality": {"ok": False, "issues": ["blur"]}, "slots": ["i1"]}},
    "flags": [{"level": "high", "kind": "overlooked", "text": "x", "item_id": "i1", "evidence": []}],
    "progress": {"triage": "done", "facts": "done", "fill": "running", "crosscheck": "pending"},
    "facts": [FACT],
}


@pytest.mark.parametrize(
    "model,data",
    [(Fact, FACT), (FollowUp, FOLLOWUP), (TriggerRule, RULE), (VisitPacket, PACKET), (SyncBatch, BATCH),
     (SyncResponse, {"accepted": ["c1", "c2"], "followups": [FOLLOWUP]}), (Result, RESULT)],
)
def test_round_trip(model, data):
    obj = model.model_validate(data)
    again = model.model_validate_json(obj.model_dump_json())
    assert again == obj


def test_rejects_bad_enum_and_confidence():
    with pytest.raises(ValidationError):
        Fact.model_validate({**FACT, "source": "magic"})
    with pytest.raises(ValidationError):
        Fact.model_validate({**FACT, "confidence": 1.5})
    with pytest.raises(ValidationError):
        Result.model_validate({"progress": {"triage": "queued"}})


def test_result_defaults():
    r = Result()
    assert r.progress.triage == "pending" and r.items == {} and r.facts == []
