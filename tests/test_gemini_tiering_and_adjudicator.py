"""Tests for 3-tier Gemini routing, vision downscaling & Tier-2 escalation,
concurrent transcript extraction, and hardened Decision-1 adjudication."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import threading
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image

from app import config
from app.adapters.clickhouse_store import ClickHouseStore
from app.clients import gemini
from app.contracts.common import EraBucket, FieldStatus, ProjectScope, ReviewReason
from app.contracts.reonic_schema import Checklist
from app.contracts.ui_views import (
    CompiledDecisionBatch,
    CompiledDecisionQuestion,
    D1Intake,
)
from app.forms import load_form
from app.pipeline import adjudicator as adj_mod
from app.pipeline import ai_layer_bridge as bridge
from app.pipeline import transcript as transcript_mod
from app.pipeline import validate as validate_mod
from app.pipeline.adjudicator import Decision1Adjudicator
from app.pipeline.checklist_compiler import ChecklistCompiler
from app.pipeline.facts import CanonicalFactStore, FactCandidate
from app.pipeline.rules_dag import DeterministicRulesEngine


def _make_jpeg(width: int, height: int, color: tuple[int, int, int] = (70, 130, 180)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _mini_checklist() -> Checklist:
    return Checklist.model_validate(
        {
            "name": "Adjudicator Hardening Checklist",
            "type": "h360Offer",
            "blocks": [
                {
                    "name": "Block 1",
                    "textColor": "#111111",
                    "backgroundColor": "#ffffff",
                    "segments": [
                        {
                            "name": "Seg 1",
                            "textColor": "#111111",
                            "backgroundColor": "#f3f4f6",
                            "items": [
                                {
                                    "id": "item-roof-pitch",
                                    "type": "Freetext",
                                    "title": "Roof pitch",
                                    "description": "",
                                    "required": True,
                                    "rows": 1,
                                    "isSingleLine": True,
                                },
                                {
                                    "id": "item-hot-water",
                                    "type": "Checkbox",
                                    "title": "Hot water supply",
                                    "description": "",
                                    "parts": [
                                        {
                                            "id": "part-tank",
                                            "text": "Hot water storage tank",
                                            "required": False,
                                        },
                                        {
                                            "id": "part-inst",
                                            "text": "Instantaneous water heater",
                                            "required": False,
                                        },
                                    ],
                                },
                                {
                                    "id": "item-dob",
                                    "type": "Freetext",
                                    "title": "Customer DOB",
                                    "description": "",
                                    "required": False,
                                    "rows": 1,
                                    "isSingleLine": True,
                                },
                                {
                                    "id": "item-meter-photo",
                                    "type": "Image",
                                    "title": "Open meter cabinet",
                                    "description": "",
                                    "parts": [
                                        {
                                            "id": "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5",
                                            "title": "Open meter cabinet",
                                            "required": True,
                                            "maxAttachments": 10,
                                            "allowedAttachmentType": "Image",
                                        }
                                    ],
                                },
                                {
                                    "id": "item-sig",
                                    "type": "Signature",
                                    "title": "Customer signature",
                                    "description": "",
                                    "required": True,
                                    "locksSegment": False,
                                    "signingPersonType": "Customer",
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    )


def _bind_mini_keys(compiled: Any) -> Any:
    mapping = {
        "item-roof-pitch": "pv.roof_pitch",
        "item-hot-water": "hp.hot_water_supply",
        "item-dob": "grid.customer_dob",
        "item-meter-photo": "electrical.meter_cabinet_open_photo",
        "item-sig": "sig.customer",
    }
    compiled.canonical_to_items.clear()
    for iid, key in mapping.items():
        compiled.items_by_id[iid] = replace(compiled.items_by_id[iid], canonical_key=key)
        compiled.canonical_to_items.setdefault(key, []).append(iid)
    return compiled


# ---------------------------------------------------------------------------
# 1. Config 3-tier model registry & MOCK_GEMINI boolean parsing
# ---------------------------------------------------------------------------


def test_config_mock_gemini_boolean_parsing_and_3tier_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert config.MODEL_DECISION
    assert config.MODEL_VISION_FAST
    assert config.MODEL_VISION
    assert config.MODEL_OCR
    assert config.MODEL_FAST
    assert config.GEMINI_THINKING_LEVEL

    for truthy in ("1", "true", "TRUE", "yes", "Yes", "on", " ON "):
        monkeypatch.setenv("MOCK_GEMINI", truthy)
        assert config.is_mock_gemini() is True

    for falsy in ("0", "false", "FALSE", "no", "off", ""):
        monkeypatch.setenv("MOCK_GEMINI", falsy)
        assert config.is_mock_gemini() is False

    monkeypatch.delenv("MOCK_GEMINI", raising=False)
    assert config.is_mock_gemini() is False


# ---------------------------------------------------------------------------
# 2. Gemini client: thinking_level, media_resolution, cache key, log redaction, async
# ---------------------------------------------------------------------------


def test_generate_json_thinking_and_media_res_cache_key_and_redacted_logs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    cache_dir = tmp_path / "cache"
    monkeypatch.setattr(gemini, "CACHE", cache_dir)
    monkeypatch.setenv("MOCK_GEMINI", "0")
    monkeypatch.setenv("CACHE_KEY", "unit-test-cache-key")

    seen_configs: list[Any] = []

    class FakeModels:
        def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
            seen_configs.append((model, config))
            return SimpleNamespace(text=json.dumps({"call_index": len(seen_configs)}))

    monkeypatch.setattr(gemini, "_get_client", lambda: SimpleNamespace(models=FakeModels()))

    homeowner_prompt = "Analyze site photo for Frau Erika Muster at Lindenweg 7"
    with caplog.at_level(logging.INFO, logger="gemini"):
        r1 = gemini.generate_json(
            "gemini-4-hydrogen",
            homeowner_prompt,
            thinking_level="low",
            media_resolution="MEDIUM",
        )
        # Identical args hit cache
        r1_cached = gemini.generate_json(
            "gemini-4-hydrogen",
            homeowner_prompt,
            thinking_level="low",
            media_resolution="MEDIUM",
        )
        # Different thinking_level produces a separate cache entry
        r2 = gemini.generate_json(
            "gemini-4-hydrogen",
            homeowner_prompt,
            thinking_level="high",
            media_resolution="MEDIUM",
        )
        # Different media_resolution produces a separate cache entry
        r3 = gemini.generate_json(
            "gemini-4-hydrogen",
            homeowner_prompt,
            thinking_level="low",
            media_resolution="HIGH",
        )

    assert r1 == {"call_index": 1}
    assert r1_cached == {"call_index": 1}
    assert r2 == {"call_index": 2}
    assert r3 == {"call_index": 3}
    assert len(seen_configs) == 3
    assert len(list(cache_dir.glob("*.json"))) == 3

    # Verify GenerateContentConfig fields were populated
    assert seen_configs[0][1].thinking_config is not None
    assert seen_configs[0][1].media_resolution is not None
    assert seen_configs[1][1].thinking_config != seen_configs[0][1].thinking_config
    assert seen_configs[2][1].media_resolution != seen_configs[0][1].media_resolution

    # Verify structured logs include thinking, media_res, prompt_sha256 and NEVER leak prompt text
    assert "thinking=low" in caplog.text
    assert "thinking=high" in caplog.text
    assert "media_res=MEDIUM" in caplog.text
    assert "media_res=HIGH" in caplog.text
    assert "prompt_sha256=" in caplog.text
    assert "Muster" not in caplog.text
    assert "Lindenweg" not in caplog.text


def test_generate_json_async_uses_to_thread_and_semaphore(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gemini, "CACHE", tmp_path / "cache")
    monkeypatch.setenv("MOCK_GEMINI", "0")
    monkeypatch.setenv("CACHE_KEY", "async-test-cache-key")

    class FakeModels:
        def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
            return SimpleNamespace(text=json.dumps({"ok": True, "model": model}))

    monkeypatch.setattr(gemini, "_get_client", lambda: SimpleNamespace(models=FakeModels()))

    async def _run() -> dict[str, Any]:
        sem = asyncio.Semaphore(2)
        return await gemini.generate_json_async(
            "gemini-4-hydrogen",
            "Check meter photo",
            thinking_level="low",
            media_resolution="HIGH",
            semaphore=sem,
        )

    res = asyncio.run(_run())
    assert res == {"ok": True, "model": "gemini-4-hydrogen"}


# ---------------------------------------------------------------------------
# 3. Vision image downscaling, "other" retention, and Tier-2 gemini-4-neon escalation
# ---------------------------------------------------------------------------


def test_prepare_vision_image_downscales_large_and_preserves_small() -> None:
    small = _make_jpeg(64, 48)
    assert validate_mod._prepare_vision_image(small, max_edge=1280) == small
    assert validate_mod._prepare_vision_image(b"not-an-image", max_edge=1280) == b"not-an-image"

    large = _make_jpeg(2400, 1600)
    down_std = validate_mod._prepare_vision_image(large, max_edge=1280)
    with Image.open(io.BytesIO(down_std)) as im_std:
        assert max(im_std.size) == 1280
        assert im_std.size == (1280, 853) or im_std.size == (1280, 854)

    down_ocr = validate_mod._prepare_vision_image(large, max_edge=1600)
    with Image.open(io.BytesIO(down_ocr)) as im_ocr:
        assert max(im_ocr.size) == 1600


def test_validate_photo_retains_valid_observations_for_other_slot() -> None:
    seen_kwargs: list[dict[str, Any]] = []

    def fake_call(
        model: str,
        prompt: str,
        images: list[bytes],
        schema: Any,
        *,
        thinking_level: str | None = None,
        media_resolution: str | None = None,
    ) -> dict[str, Any]:
        seen_kwargs.append(
            {"model": model, "thinking_level": thinking_level, "media_resolution": media_resolution}
        )
        return {
            "slot_id": "other",
            "quality_issues": [],
            "observations": [
                {
                    "text": "corrugated grey sheets on shed",
                    "key": "roof.asbestos_suspect",
                    "value": "true",
                    "number": None,
                    "bbox": [10, 20, 400, 600],
                    "confidence": 0.91,
                },
                {
                    "text": "detached house",
                    "key": "building.type",
                    "value": "detached",
                    "number": None,
                    "bbox": None,
                    "confidence": 0.88,
                },
                {
                    "text": "transcript only key should be dropped",
                    "key": "customer.desired_kwp",
                    "value": "max",
                    "number": None,
                    "bbox": None,
                    "confidence": 0.9,
                },
            ],
        }

    res = validate_mod.validate_photo(_make_jpeg(64, 64), "yard.jpg", None, [], call=fake_call)
    assert res.photo.category == "other"
    assert res.photo.slots == []
    keys = {f.key: f.value for f in res.facts}
    assert keys == {"roof.asbestos_suspect": True, "building.type": "detached"}
    assert res.dropped == 1
    assert seen_kwargs[0]["thinking_level"] == "low"
    assert seen_kwargs[0]["media_resolution"] == "MEDIUM"


def test_validate_photo_tier2_neon_escalation_on_empty_and_ambiguous_hazard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MOCK_GEMINI", "0")

    # Case A: Dense OCR slot (heater_nameplate) returns quality.ok=True with empty observations -> escalates ONCE
    calls_empty: list[dict[str, Any]] = []

    def fake_gen_empty(
        model: str,
        prompt: str,
        images: list[bytes],
        schema: Any,
        *,
        thinking_level: str | None = None,
        media_resolution: str | None = None,
    ) -> dict[str, Any]:
        calls_empty.append(
            {"model": model, "thinking_level": thinking_level, "media_resolution": media_resolution}
        )
        if len(calls_empty) == 1:
            return {"slot_id": "heater_nameplate", "quality_issues": [], "observations": []}
        return {
            "slot_id": "heater_nameplate",
            "quality_issues": [],
            "observations": [
                {
                    "text": "Baujahr 2004",
                    "key": "heating.age",
                    "value": None,
                    "number": 2004,
                    "bbox": [100, 100, 200, 300],
                    "confidence": 0.93,
                }
            ],
        }

    monkeypatch.setattr(validate_mod, "generate_json", fake_gen_empty)
    res_a = validate_mod.validate_photo(_make_jpeg(2000, 1500), "plate.jpg", "heater_nameplate", [])
    assert len(calls_empty) == 2
    assert calls_empty[0] == {
        "model": config.MODEL_VISION,
        "thinking_level": "low",
        "media_resolution": "HIGH",
    }
    assert calls_empty[1] == {
        "model": config.MODEL_OCR,
        "thinking_level": "high",
        "media_resolution": "HIGH",
    }
    assert len(res_a.facts) == 1
    assert res_a.facts[0].key == "heating.age"
    assert res_a.facts[0].value == 2004
    assert res_a.facts[0].model == config.MODEL_OCR

    # Case B: Ambiguous statutory hazard (0.35 <= conf <= 0.84) on roof_covering_closeup -> escalates ONCE
    calls_ambig: list[str] = []

    def fake_gen_ambig(
        model: str,
        prompt: str,
        images: list[bytes],
        schema: Any,
        *,
        thinking_level: str | None = None,
        media_resolution: str | None = None,
    ) -> dict[str, Any]:
        calls_ambig.append(model)
        if len(calls_ambig) == 1:
            return {
                "slot_id": "roof_covering_closeup",
                "quality_issues": [],
                "observations": [
                    {
                        "text": "possibly fibre cement",
                        "key": "roof.asbestos_suspect",
                        "value": "true",
                        "number": None,
                        "bbox": None,
                        "confidence": 0.62,
                    }
                ],
            }
        return {
            "slot_id": "roof_covering_closeup",
            "quality_issues": [],
            "observations": [
                {
                    "text": "clear weathered corrugated fibre-cement",
                    "key": "roof.asbestos_suspect",
                    "value": "true",
                    "number": None,
                    "bbox": [20, 20, 800, 800],
                    "confidence": 0.95,
                }
            ],
        }

    monkeypatch.setattr(validate_mod, "generate_json", fake_gen_ambig)
    res_b = validate_mod.validate_photo(_make_jpeg(64, 64), "roof.jpg", "roof_covering_closeup", [])
    assert calls_ambig == [config.MODEL_VISION, config.MODEL_OCR]
    assert res_b.facts[0].confidence == 0.95
    assert res_b.facts[0].model == config.MODEL_OCR

    # Case C: Escalation exception degrades gracefully without losing Tier-1 result
    def fake_gen_fail_tier2(
        model: str,
        prompt: str,
        images: list[bytes],
        schema: Any,
        *,
        thinking_level: str | None = None,
        media_resolution: str | None = None,
    ) -> dict[str, Any]:
        if model == config.MODEL_OCR:
            raise RuntimeError("503 overloaded")
        return {
            "slot_id": "roof_covering_closeup",
            "quality_issues": [],
            "observations": [
                {
                    "text": "uncertain sheet",
                    "key": "roof.asbestos_suspect",
                    "value": "true",
                    "number": None,
                    "bbox": None,
                    "confidence": 0.58,
                }
            ],
        }

    monkeypatch.setattr(validate_mod, "generate_json", fake_gen_fail_tier2)
    res_c = validate_mod.validate_photo(_make_jpeg(64, 64), "roof2.jpg", "roof_covering_closeup", [])
    assert len(res_c.facts) == 1
    assert res_c.facts[0].confidence == 0.58
    assert res_c.facts[0].model == config.MODEL_VISION


# ---------------------------------------------------------------------------
# 4. Transcript concurrent extraction, thinking_level="low", Q&A grounding rule
# ---------------------------------------------------------------------------


def test_transcript_concurrent_windows_preserve_order_and_pass_thinking_low(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    segments = [
        {"speaker": "Consultant", "text": "Do you have a competing offer?"},
        {"speaker": "Homeowner", "text": "No, none."},
        {"speaker": "Homeowner", "text": "The house was built in 1974."},
        {"speaker": "Homeowner", "text": "The roof pitch is 38 degrees."},
        {"speaker": "Homeowner", "text": "We want scaffolding on the south side."},
        {"speaker": "Homeowner", "text": "Yes, scaffolding is possible."},
    ]
    seen_thinking: list[str | None] = []
    seen_threads: set[int] = set()
    lock = threading.Lock()

    def fake_generate_json(
        model: str,
        prompt: str,
        images: list[bytes],
        schema: Any,
        *,
        thinking_level: str | None = None,
    ) -> dict[str, Any]:
        time.sleep(0.02)
        with lock:
            seen_thinking.append(thinking_level)
            seen_threads.add(threading.get_ident())
        assert "Cross-turn Q&A" in prompt
        facts: list[dict[str, Any]] = []
        if "[1] Homeowner: No, none." in prompt:
            facts.append(
                {
                    "segment": 1,
                    "quote": "No, none.",
                    "key": "customer.competing_offer",
                    "value": "false",
                    "number": None,
                    "confidence": 0.9,
                }
            )
        if "[2] Homeowner: The house was built in 1974." in prompt:
            facts.append(
                {
                    "segment": 2,
                    "quote": "built in 1974",
                    "key": "building.year",
                    "value": None,
                    "number": 1974,
                    "confidence": 0.92,
                }
            )
        if "[3] Homeowner: The roof pitch is 38 degrees." in prompt:
            facts.append(
                {
                    "segment": 3,
                    "quote": "pitch is 38 degrees",
                    "key": "roof.pitch_deg",
                    "value": None,
                    "number": 38,
                    "confidence": 0.9,
                }
            )
        return {"speaker_roles": [], "facts": facts}

    monkeypatch.setattr(transcript_mod, "generate_json", fake_generate_json)
    res = transcript_mod.extract_transcript({"segments": segments}, chunk_size=2, overlap=0)
    assert res.chunks == 3
    assert seen_thinking == ["low", "low", "low"]
    assert [(f.id, f.key, f.value) for f in res.facts] == [
        ("t1-1", "customer.competing_offer", False),
        ("t2-1", "building.year", 1974),
        ("t3-1", "roof.pitch_deg", 38),
    ]


# ---------------------------------------------------------------------------
# 5. AI Layer Bridge house_front slot & standard_v1.json meter_type
# ---------------------------------------------------------------------------


def test_house_front_routes_to_scaffolding_slot_and_meter_cabinet_has_meter_type() -> None:
    assert bridge.AI_SLOT_TO_REONIC_PART_IDS["house_front"] == (
        "806a352f-7026-44bc-9101-d8dc8f9bd449",
    )
    slots = {s["id"]: s for z in load_form()["zones"] for s in z["slots"]}
    assert "meter_cabinet.meter_type" in slots["meter_cabinet_open"]["fact_keys"]


# ---------------------------------------------------------------------------
# 6. Adjudicator: Pass 1 skip, VDE4100-OPENDOOR polarity, safe mc_ opt_i keys,
#    non-safety conflict clearing, outage fallback, Zero-PII scrubbing, async offload
# ---------------------------------------------------------------------------


def test_adjudicator_skips_pass1_without_photo_bytes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MOCK_GEMINI", "0")
    decide_calls: list[dict[str, Any]] = []

    def spy_decide(input_content: Any, questions: Any, model: str | None = None) -> dict[str, Any]:
        decide_calls.append({"questions": dict(questions)})
        return {
            "model": model or config.MODEL_DECISION,
            "answers": {},
            "usage": {"input_tokens": 10, "output_tokens": 0, "total_tokens": 10},
            "latency_ms": 1,
            "cached": False,
            "mock": False,
        }

    monkeypatch.setattr(adj_mod, "decide", spy_decide)

    compiled = _bind_mini_keys(ChecklistCompiler().compile(_mini_checklist()))
    fact_store = CanonicalFactStore(canonical_to_items=compiled.canonical_to_items)
    rules_res = DeterministicRulesEngine().evaluate(
        visit_id="v-skip-p1",
        compiled=compiled,
        fact_store=fact_store,
    )
    d3_batch = CompiledDecisionBatch(
        visit_id="v-skip-p1",
        plz="86150",
        era_bucket=EraBucket.ERA_1958_1968,
        server_elapsed_ms=1.0,
        questions=[
            CompiledDecisionQuestion(
                q_id="vde4100_door_closed",
                q_type="noul",
                instructions="Is the meter cabinet door closed or interior obscured?",
                criteria={"true_description": "Door closed or interior obscured."},
                rule_code="VDE4100-OPENDOOR",
                always_on_safety=True,
                target_item_ids=["item-meter-photo"],
                canonical_key="electrical.meter_cabinet_open_photo",
            )
        ],
    )

    adj = Decision1Adjudicator(ClickHouseStore(force_mode="fallback_json"))
    res = adj.adjudicate(
        visit_id="v-skip-p1",
        compiled=compiled,
        fact_store=fact_store,
        rules_result=rules_res,
        d3_batch=d3_batch,
        include_photo_bytes=(),
    )
    assert decide_calls == []
    p1_trace = next(t for t in res.decision_traces if t.stage == "decision1_pass1_d3")
    assert p1_trace.status == "skipped"
    assert p1_trace.detail == "no_photo_bytes_attached"


def test_adjudicator_vde4100_opendoor_polarity_with_photo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_decide(input_content: Any, questions: Any, model: str | None = None) -> dict[str, Any]:
        return {
            "model": config.MODEL_DECISION,
            "answers": {
                q_id: {"type": "noul", "noul": 0.93, "confidence": 0.93}
                for q_id in questions
            },
            "usage": {"input_tokens": 50, "output_tokens": 0, "total_tokens": 50},
            "latency_ms": 5,
            "cached": False,
            "mock": False,
        }

    monkeypatch.setattr(adj_mod, "decide", fake_decide)
    compiled = _bind_mini_keys(ChecklistCompiler().compile(_mini_checklist()))
    fact_store = CanonicalFactStore(canonical_to_items=compiled.canonical_to_items)
    rules_res = DeterministicRulesEngine().evaluate(
        visit_id="v-door",
        compiled=compiled,
        fact_store=fact_store,
    )
    d3_batch = CompiledDecisionBatch(
        visit_id="v-door",
        plz="86150",
        era_bucket=EraBucket.ERA_1958_1968,
        server_elapsed_ms=1.0,
        questions=[
            CompiledDecisionQuestion(
                q_id="vde4100_door_closed",
                q_type="noul",
                instructions="Is the meter cabinet door closed or interior obscured?",
                criteria={"true_description": "Door closed or interior obscured."},
                rule_code="VDE4100-OPENDOOR",
                always_on_safety=True,
                target_item_ids=["item-meter-photo"],
                canonical_key="electrical.meter_cabinet_open_photo",
            )
        ],
    )
    adj = Decision1Adjudicator(ClickHouseStore(force_mode="fallback_json"))
    res = adj.adjudicate(
        visit_id="v-door",
        compiled=compiled,
        fact_store=fact_store,
        rules_result=rules_res,
        d3_batch=d3_batch,
        include_photo_bytes=[(_make_jpeg(32, 32), "image/jpeg")],
    )
    door_flags = [f for f in res.flags if f.rule_code == "VDE4100-OPENDOOR"]
    assert len(door_flags) == 1
    assert door_flags[0].reason == ReviewReason.DOOR_CLOSED


def test_adjudicator_mc_safe_ascii_keys_and_non_safety_conflict_clearing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    compiled = _bind_mini_keys(ChecklistCompiler().compile(_mini_checklist()))
    fact_store = CanonicalFactStore(canonical_to_items=compiled.canonical_to_items)

    # Non-safety conflict with untrusted newlines, tabs, and control chars in values
    fact_store.add_candidate(
        FactCandidate(
            fact_id="f-pitch-1",
            canonical_key="pv.roof_pitch",
            value="35 degrees\n\tverified\x00",
            source_type="transcript",
            source_id="t1",
            confidence=0.88,
        )
    )
    fact_store.add_candidate(
        FactCandidate(
            fact_id="f-pitch-2",
            canonical_key="pv.roof_pitch",
            value="42 degrees\r\nmeasured",
            source_type="photo",
            source_id="p1",
            confidence=0.88,
        )
    )
    # Protected cross-modal conflict on hp.hot_water_supply MUST remain NEEDS_HUMAN + CONFLICT
    fact_store.add_candidate(
        FactCandidate(
            fact_id="f-hw-1",
            canonical_key="hp.hot_water_supply",
            value="Hot water storage tank",
            source_type="photo",
            source_id="p2",
            confidence=0.90,
        )
    )
    fact_store.add_candidate(
        FactCandidate(
            fact_id="f-hw-2",
            canonical_key="hp.hot_water_supply",
            value="Instantaneous water heater",
            source_type="transcript",
            source_id="t2",
            confidence=0.90,
        )
    )

    rules_res = DeterministicRulesEngine().evaluate(
        visit_id="v-mc",
        compiled=compiled,
        fact_store=fact_store,
        intake=D1Intake(
            postal_code="86150",
            construction_year=1968,
            project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
        ),
    )

    captured_questions: list[dict[str, Any]] = []

    def fake_decide(input_content: Any, questions: Any, model: str | None = None) -> dict[str, Any]:
        # Must strictly pass gemini's wire schema validator with zero ValueError!
        normalized = gemini.validate_and_normalize_questions(questions)
        captured_questions.append(normalized)
        answers: dict[str, Any] = {}
        for q_id, q_spec in normalized.items():
            if q_spec["type"] == "choice":
                opts = list(q_spec["criteria"].keys())
                # Verify all keys are safe ASCII opt_i or "other"
                assert set(opts) <= {"opt_0", "opt_1", "other"}
                for desc in q_spec["criteria"].values():
                    assert "\n" not in desc and "\r" not in desc and "\t" not in desc and "\x00" not in desc
                answers[q_id] = {
                    "type": "choice",
                    "choice": "opt_1",
                    "probabilities": {"opt_0": 0.03, "opt_1": 0.96, "other": 0.01},
                    "confidence": 0.96,
                }
        return {
            "model": config.MODEL_DECISION,
            "answers": answers,
            "usage": {"input_tokens": 100, "output_tokens": 0, "total_tokens": 100},
            "latency_ms": 8,
            "cached": False,
            "mock": False,
        }

    monkeypatch.setattr(adj_mod, "decide", fake_decide)
    adj = Decision1Adjudicator(ClickHouseStore(force_mode="fallback_json"))
    res = adj.adjudicate(
        visit_id="v-mc",
        compiled=compiled,
        fact_store=fact_store,
        rules_result=rules_res,
    )
    assert len(captured_questions) == 1

    # Non-safety pv.roof_pitch conflict resolved to FILLED with CONFLICT cleared
    pitch_dec = res.item_decisions["item-roof-pitch"]
    assert pitch_dec.status == FieldStatus.FILLED
    assert ReviewReason.CONFLICT not in pitch_dec.review_reasons
    assert pitch_dec.winning_rule == "decision1_conflict_resolved"
    assert pitch_dec.value == "42 degrees\r\nmeasured"

    # Protected hp.hot_water_supply stays NEEDS_HUMAN + CONFLICT
    hw_dec = res.item_decisions["item-hot-water"]
    assert hw_dec.status == FieldStatus.NEEDS_HUMAN
    assert ReviewReason.CONFLICT in hw_dec.review_reasons


def test_adjudicator_decide_outage_falls_back_cleanly_without_500(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("Gemini 503 outage with secret-token-xyz")

    async def boom_async(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("Gemini async 503 outage")

    monkeypatch.setattr(adj_mod, "decide", boom)
    monkeypatch.setattr(adj_mod, "decide_async", boom_async)

    compiled = _bind_mini_keys(ChecklistCompiler().compile(_mini_checklist()))
    fact_store = CanonicalFactStore(canonical_to_items=compiled.canonical_to_items)
    fact_store.add_candidate(
        FactCandidate(
            fact_id="f-pitch-ok",
            canonical_key="pv.roof_pitch",
            value="35 degrees",
            source_type="photo",
            source_id="p1",
            confidence=0.90,
        )
    )
    rules_res = DeterministicRulesEngine().evaluate(
        visit_id="v-outage",
        compiled=compiled,
        fact_store=fact_store,
    )

    adj = Decision1Adjudicator(ClickHouseStore(force_mode="fallback_json"))
    res = adj.adjudicate(
        visit_id="v-outage",
        compiled=compiled,
        fact_store=fact_store,
        rules_result=rules_res,
    )
    p2_trace = next(t for t in res.decision_traces if t.stage == "decision1_pass2_adjudication")
    assert p2_trace.status == "fallback"
    assert p2_trace.detail == "error=RuntimeError"
    assert "secret-token" not in (p2_trace.detail or "")
    # Deterministic fusion still filled pv.roof_pitch and kept Signature NEEDS_HUMAN!
    assert res.item_decisions["item-roof-pitch"].status == FieldStatus.FILLED
    assert res.item_decisions["item-sig"].status == FieldStatus.NEEDS_HUMAN

    res_async = asyncio.run(
        adj.adjudicate_async(
            visit_id="v-outage-async",
            compiled=compiled,
            fact_store=fact_store,
            rules_result=rules_res,
        )
    )
    p2_async_trace = next(
        t for t in res_async.decision_traces if t.stage == "decision1_pass2_adjudication"
    )
    assert p2_async_trace.status == "fallback"
    assert res_async.item_decisions["item-roof-pitch"].status == FieldStatus.FILLED


def test_adjudicator_zero_pii_scrubbing_and_async_offload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logged: list[dict[str, Any]] = []

    class _SpyStore:
        engine_mode = "fallback_json"

        def log_decision_event(self, **kwargs: Any) -> dict[str, Any]:
            logged.append(kwargs)
            return {"logged": True}

    adj = Decision1Adjudicator(_SpyStore())  # type: ignore[arg-type]
    resp = {
        "model": config.MODEL_DECISION,
        "answers": {
            "mc_0": {
                "type": "choice",
                "choice": "1970-03-17",
                "probabilities": {"1970-03-17": 0.95, "other": 0.05},
                "confidence": 0.95,
            },
            "mc_1": {
                "type": "choice",
                "choice": "Call +49 170 5551234 or erika@example.com",
                "probabilities": {"Call +49 170 5551234 or erika@example.com": 0.9, "other": 0.1},
                "confidence": 0.9,
            },
        },
        "usage": {"input_tokens": 80, "output_tokens": 0, "total_tokens": 80},
        "latency_ms": 12,
    }
    questions = {
        "mc_0": {"type": "choice", "instructions": "DOB?", "criteria": {"a": "a", "b": "b"}},
        "mc_1": {"type": "choice", "instructions": "Note?", "criteria": {"a": "a", "b": "b"}},
    }
    count = adj._log_batch_events(
        visit_id="v-pii",
        stage="pass2_adjudication",
        resp=resp,
        questions=questions,
        key_by_qid={"mc_0": "grid.customer_dob", "mc_1": "building.more_info"},
    )
    assert count == 2
    by_q = {e["question_id"]: e["predicted_label"] for e in logged}
    assert by_q["mc_0"] == "[REDACTED]"
    assert "erika@example.com" not in by_q["mc_1"]
    assert "5551234" not in by_q["mc_1"]
    assert "[REDACTED]" in by_q["mc_1"]

    # Verify adjudicate_async offloads _log_batch_events via asyncio.to_thread
    offloaded: list[str] = []
    real_to_thread = asyncio.to_thread

    async def _recording_to_thread(fn: Any, *args: Any, **kwargs: Any) -> Any:
        offloaded.append(getattr(fn, "__name__", str(fn)))
        return await real_to_thread(fn, *args, **kwargs)

    monkeypatch.setattr(adj_mod.asyncio, "to_thread", _recording_to_thread)
    monkeypatch.setenv("MOCK_GEMINI", "1")

    compiled = _bind_mini_keys(ChecklistCompiler().compile(_mini_checklist()))
    fact_store = CanonicalFactStore(canonical_to_items=compiled.canonical_to_items)
    fact_store.add_candidate(
        FactCandidate(
            fact_id="f-p-1",
            canonical_key="pv.roof_pitch",
            value="35 degrees",
            source_type="transcript",
            source_id="t1",
            confidence=0.80,
        )
    )
    rules_res = DeterministicRulesEngine().evaluate(
        visit_id="v-async-log",
        compiled=compiled,
        fact_store=fact_store,
    )
    asyncio.run(
        adj.adjudicate_async(
            visit_id="v-async-log",
            compiled=compiled,
            fact_store=fact_store,
            rules_result=rules_res,
        )
    )
    assert "_log_batch_events" in offloaded
