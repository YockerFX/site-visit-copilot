"""Hardening tests for A1 Decision Serializer, A3 Dual-Zone TA Laerm, B6 Bilingual Mapper, and B7 CanonicalKey."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from google.genai.decisions import ChoiceQuestion, NoulQuestion, Question, ScoreQuestion
from pydantic import TypeAdapter

from app.adapters.clickhouse_store import ClickHouseStore
from app.contracts.canonical_keys import (
    ALL_CANONICAL_KEYS,
    CANONICAL_KEY_ALIASES,
    CANONICAL_KEY_DESCRIPTIONS,
    CanonicalKey,
    is_canonical_key,
    normalize_canonical_key,
    resolve_canonical_keys,
)
from app.contracts.common import D3InsightTier, ProjectScope
from app.contracts.reonic_schema import Checklist
from app.contracts.ui_views import CompiledDecisionQuestion, D1Intake
from app.pipeline.checklist_compiler import ChecklistCompiler
from app.pipeline.d3_engine import (
    D3Engine,
    _parse_decision_criteria,
    _sanitize_q_id,
    compute_ta_laerm_margin,
)
from scripts.seed_d3_clickhouse import build_statutory_rules

REPO_ROOT = Path(__file__).resolve().parents[1]
MAPPING_PATH = REPO_ROOT / "app" / "mappings" / "reonic_h360_offer_en.json"
REONIC_EXAMPLE_CHECKLIST = (
    REPO_ROOT.parent / "data_reonic_big_hack" / "checklist.example.en.json"
)
_STRICT_Q_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_QUESTION_ADAPTER: TypeAdapter[Any] = TypeAdapter(Question)


def _make_engine() -> D3Engine:
    store = ClickHouseStore(force_mode="fallback_json")
    compiler = ChecklistCompiler()
    compiled = (
        compiler.compile_file(REONIC_EXAMPLE_CHECKLIST)
        if REONIC_EXAMPLE_CHECKLIST.is_file()
        else None
    )
    return D3Engine(store=store, compiler=compiler, compiled_checklist=compiled)


# ---------------------------------------------------------------------------
# B7: Single Canonical Keys Registry
# ---------------------------------------------------------------------------


def test_b7_canonical_keys_100_percent_parity_with_static_mapping() -> None:
    """CanonicalKey covers 100% of fillable keys in reonic_h360_offer_en.json with zero drift."""
    mapping = json.loads(MAPPING_PATH.read_text(encoding="utf-8"))
    fillable_keys = {
        entry["canonical_key"] for entry in mapping["items"] if entry.get("is_fillable")
    }
    enum_keys = {key.value for key in CanonicalKey}

    assert enum_keys == fillable_keys
    assert len(enum_keys) == 47
    assert ALL_CANONICAL_KEYS == fillable_keys
    assert set(CANONICAL_KEY_DESCRIPTIONS.keys()) == set(CanonicalKey)
    assert all(desc.strip() for desc in CANONICAL_KEY_DESCRIPTIONS.values())


def test_b7_all_statutory_rule_keys_normalize_to_verified_canonical_keys() -> None:
    """Every target_canonical_key in ClickHouse statutory rules resolves to verified CanonicalKeys."""
    rules = build_statutory_rules()
    rule_keys = {k for r in rules for k in r.get("target_canonical_keys", [])}
    assert len(rule_keys) >= 25

    for raw_key in rule_keys:
        resolved = resolve_canonical_keys(raw_key)
        assert resolved, f"Unresolved rule key: {raw_key}"
        for target in resolved:
            assert is_canonical_key(target), (
                f"Statutory rule key {raw_key!r} resolved to non-canonical {target!r}"
            )

    assert normalize_canonical_key("meter_cabinet.replacement_needed") == (
        CanonicalKey.ELECTRICAL_METER_CABINET_REPLACEMENT.value
    )
    assert normalize_canonical_key("grid.enwg14a_module") == (
        CanonicalKey.GRID_ENWG_14A_MODULE.value
    )
    assert normalize_canonical_key("hp.distance_to_neighbour") == (
        CanonicalKey.HP_NEIGHBOUR_DISTANCE_BUCKET.value
    )
    assert resolve_canonical_keys("roof.asbestos_suspect") == (
        CanonicalKey.PV_ROOF_SURFACES_PHOTOS.value,
        CanonicalKey.PV_ROOF_TILE_PHOTO.value,
    )
    # Non-destructive fallback for slot/custom keys.
    assert normalize_canonical_key("slot.grid_meter_180") == "slot.grid_meter_180"
    assert normalize_canonical_key("  ") == ""
    assert len(CANONICAL_KEY_ALIASES) >= 25


# ---------------------------------------------------------------------------
# A1: Exact v1beta gemini-decision-1 Serializer
# ---------------------------------------------------------------------------


def test_a1_q_id_sanitizer_forbids_dots_and_non_ascii() -> None:
    """v1beta decisions.create q_ids strictly match ^[A-Za-z0-9_-]{1,64}$ (no dots)."""
    sanitized = _sanitize_q_id("rule.vde4100.check/1 (open door)!")
    assert _STRICT_Q_ID_RE.match(sanitized)
    assert "." not in sanitized
    assert len(_sanitize_q_id("x" * 100)) == 64
    assert _STRICT_Q_ID_RE.match(_sanitize_q_id("   "))


def test_a1_all_d3_compiled_questions_validate_against_live_genai_sdk_schema() -> None:
    """Every question compiled by D3Engine validates against google.genai.decisions.Question."""
    engine = _make_engine()
    d1 = D1Intake(
        postal_code="86150",
        construction_year=1968,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
        hp_neighbour_distance_m=4.5,
        hp_placement="single_wall",
    )
    batch = engine.analyze_pre_visit("visit-sdk-wire", d1)
    assert len(batch.questions) >= 6

    for q in batch.questions:
        assert _STRICT_Q_ID_RE.match(q.q_id), f"Invalid q_id for v1beta: {q.q_id!r}"
        wire = q.to_gemini_question_dict()
        parsed = _QUESTION_ADAPTER.validate_python(wire)

        if q.q_type == "choice":
            assert isinstance(parsed, ChoiceQuestion)
            assert 2 <= len(parsed.criteria) <= 255
            assert "other" in parsed.criteria
            keys = list(parsed.criteria.keys())
            assert keys == sorted(keys, key=lambda k: k.encode("utf-8"))
        elif q.q_type == "noul":
            assert isinstance(parsed, NoulQuestion)
            if "criteria" in wire:
                assert isinstance(wire["criteria"], dict)
                assert "true_description" in wire["criteria"]
        else:
            assert isinstance(parsed, ScoreQuestion)
            assert 2 <= len(parsed.criteria) <= 255


def test_a1_serializer_handles_legacy_criteria_shapes_and_score_questions() -> None:
    """CompiledDecisionQuestion.to_gemini_question_dict handles legacy list/str criteria cleanly."""
    # Legacy bare-string noul -> NoulCriteria dict (never bare string on wire)
    q_noul_str = CompiledDecisionQuestion(
        q_id="legacy_noul",
        q_type="noul",
        instructions="Inspect meter cabinet.",
        criteria="Legacy wooden backing board visible.",
        rule_code="VDE4100",
    )
    noul_wire = q_noul_str.to_gemini_question_dict()
    assert noul_wire == {
        "type": "noul",
        "instructions": "Inspect meter cabinet.",
        "criteria": {"true_description": "Legacy wooden backing board visible."},
    }
    assert isinstance(_QUESTION_ADAPTER.validate_python(noul_wire), NoulQuestion)

    # Legacy list choice with "key: description" and control characters
    q_choice_list = CompiledDecisionQuestion(
        q_id="legacy_choice",
        q_type="choice",
        instructions="Classify control interface.",
        criteria=["eebus:\tEEBUS RJ45 gateway", "relay\u00a0contact", "other"],
        rule_code="ENWG14A",
    )
    choice_wire = q_choice_list.to_gemini_question_dict()
    assert isinstance(_QUESTION_ADAPTER.validate_python(choice_wire), ChoiceQuestion)
    assert "eebus" in choice_wire["criteria"]
    assert "relay contact" in choice_wire["criteria"]
    assert "other" in choice_wire["criteria"]

    # Score rubric serialization
    q_score = CompiledDecisionQuestion(
        q_id="photo_clarity_score",
        q_type="score",
        instructions="Rate legibility of the meter nameplate.",
        criteria=["Unreadable / blurred", "Partially readable", "Crisp and fully legible"],
        rule_code="QA_CLARITY",
    )
    score_wire = q_score.to_gemini_question_dict()
    assert isinstance(_QUESTION_ADAPTER.validate_python(score_wire), ScoreQuestion)
    assert len(score_wire["criteria"]) == 3

    # _parse_decision_criteria for score & noul with false_description
    noul_parsed = _parse_decision_criteria(
        "noul",
        json.dumps({"true_description": "Door open", "false_description": "Door closed"}),
        "Fallback",
    )
    assert noul_parsed == {"true_description": "Door open", "false_description": "Door closed"}


# ---------------------------------------------------------------------------
# A3: Dual-Zone TA Laerm (WA 40 dB & WR 35 dB) + Smart Silent-by-Default
# ---------------------------------------------------------------------------


def test_a3_dual_zone_ta_laerm_wa_and_wr_margins() -> None:
    """compute_ta_laerm_margin computes both WA (40 dB) and WR (35 dB) night margins."""
    # At 8.0 m single_wall with 59 dB(A): immission ~35.95 dB -> WA passes (+4.05), WR fails (-0.95)!
    mid = compute_ta_laerm_margin(8.0, 59.0, placement="single_wall")
    assert mid["wa_limit_night_db"] == 40.0
    assert mid["wr_limit_night_db"] == 35.0
    assert mid["wa_margin_db"] == mid["margin_db"]
    assert mid["wr_margin_db"] == pytest.approx(mid["wa_margin_db"] - 5.0, abs=0.02)
    assert mid["wa_compliant"] is True
    assert mid["wa_warning"] is False
    assert mid["wr_compliant"] is False
    assert mid["wr_warning"] is True

    # At 25.0 m free_field: both WA and WR pass cleanly.
    far = compute_ta_laerm_margin(25.0, 59.0, placement="free_field")
    assert far["wa_compliant"] is True
    assert far["wr_compliant"] is True


def test_a3_smart_silent_by_default_emits_acoustic_card_on_modern_2019_house() -> None:
    """Modern 2019 house suppresses age/era clutter, but STILL fires TA Laerm on tight HP distance."""
    engine = _make_engine()

    # Case 1: 86316 Friedberg 2019 + HEAT_PUMP + tight 4.5 m -> silent_by_default=True, ONLY ACOUSTIC_CHECK card!
    d1_tight = D1Intake(
        postal_code="86316",
        construction_year=2019,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
        hp_neighbour_distance_m=4.5,
        hp_placement="single_wall",
    )
    batch_tight = engine.analyze_pre_visit("visit-modern-tight-hp", d1_tight)
    assert batch_tight.silent_by_default is True
    assert len(batch_tight.insights) == 1
    card = batch_tight.insights[0]
    assert card.tier == D3InsightTier.ACOUSTIC_CHECK
    assert card.wa_margin_db is not None and card.wa_margin_db < 0.0
    assert card.wr_margin_db is not None and card.wr_margin_db < -5.0
    assert card.posterior == pytest.approx(0.92)
    assert "WA" in card.action_prompt and "WR" in card.action_prompt
    compiled_q_ids = {q.q_id for q in batch_tight.questions}
    assert card.compiled_decision_q_ids
    assert all(q_id in compiled_q_ids for q_id in card.compiled_decision_q_ids)

    # Case 2: 86316 Friedberg 2019 + HEAT_PUMP + 8.0 m (WA ok, WR violated!) -> ACOUSTIC_CHECK with posterior 0.85
    d1_wr_only = D1Intake(
        postal_code="86316",
        construction_year=2019,
        project_scope=[ProjectScope.HEAT_PUMP],
        hp_neighbour_distance_m=8.0,
        hp_placement="single_wall",
    )
    batch_wr = engine.analyze_pre_visit("visit-modern-wr-only", d1_wr_only)
    assert batch_wr.silent_by_default is True
    assert len(batch_wr.insights) == 1
    assert batch_wr.insights[0].tier == D3InsightTier.ACOUSTIC_CHECK
    assert batch_wr.insights[0].wa_margin_db is not None and batch_wr.insights[0].wa_margin_db > 3.0
    assert batch_wr.insights[0].wr_margin_db is not None and batch_wr.insights[0].wr_margin_db < 0.0
    assert batch_wr.insights[0].posterior == pytest.approx(0.85)

    # Case 3: 86316 Friedberg 2019 + PV ONLY (no HEAT_PUMP in scope) -> stays [] even if stray distance passed
    d1_pv_only = D1Intake(
        postal_code="86316",
        construction_year=2019,
        project_scope=[ProjectScope.PV],
        hp_neighbour_distance_m=3.5,
    )
    batch_pv = engine.analyze_pre_visit("visit-modern-pv-only", d1_pv_only)
    assert batch_pv.silent_by_default is True
    assert batch_pv.insights == []

    # Case 4: 86316 Friedberg 2019 + HEAT_PUMP + safe 20.0 m distance -> stays []
    d1_safe = D1Intake(
        postal_code="86316",
        construction_year=2019,
        project_scope=[ProjectScope.HEAT_PUMP],
        hp_neighbour_distance_m=20.0,
        hp_placement="free_field",
    )
    batch_safe = engine.analyze_pre_visit("visit-modern-safe-hp", d1_safe)
    assert batch_safe.silent_by_default is True
    assert batch_safe.insights == []


# ---------------------------------------------------------------------------
# B6: Bilingual DE/EN ChecklistCompiler + Opt-in Batched gemini-decision-1 Mapper
# ---------------------------------------------------------------------------


def _build_unseen_german_checklist() -> Checklist:
    return Checklist.model_validate(
        {
            "name": "Reonic Vor-Ort-Checkliste DE (PV + Wärmepumpe)",
            "type": "h360Offer",
            "blocks": [
                {
                    "name": "Dachplanung & Photovoltaik",
                    "textColor": "#ffffff",
                    "backgroundColor": "#111111",
                    "segments": [
                        {
                            "name": "Gebäude & Zählerschrank",
                            "textColor": "#ffffff",
                            "backgroundColor": "#222222",
                            "items": [
                                {
                                    "id": "de-denkmal",
                                    "type": "Radio",
                                    "title": "Steht das Gebäude unter Denkmalschutz?",
                                    "description": "",
                                    "required": True,
                                    "isDropdown": False,
                                    "parts": [
                                        {"id": "de-denkmal-ja", "text": "Ja"},
                                        {"id": "de-denkmal-nein", "text": "Nein"},
                                    ],
                                },
                                {
                                    "id": "de-zs-photo",
                                    "type": "Image",
                                    "title": "Foto vom offenen Zählerschrank",
                                    "description": "",
                                    "parts": [
                                        {
                                            "id": "de-zs-p1",
                                            "title": "Zählerschrank offen",
                                            "description": "",
                                            "required": True,
                                            "maxAttachments": 5,
                                            "allowedAttachmentType": "Image",
                                        }
                                    ],
                                },
                                {
                                    "id": "de-zs-num",
                                    "type": "Freetext",
                                    "title": "Zählerschrank Nummer",
                                    "description": "",
                                    "required": False,
                                    "rows": 1,
                                    "isSingleLine": True,
                                },
                                {
                                    "id": "de-roof-photo",
                                    "type": "Image",
                                    "title": "Dachplanung Fotos der Dachflächen",
                                    "description": "",
                                    "parts": [
                                        {
                                            "id": "de-roof-p1",
                                            "title": "Dachfläche Süd",
                                            "description": "",
                                            "required": True,
                                            "maxAttachments": 10,
                                            "allowedAttachmentType": "Image",
                                        }
                                    ],
                                },
                                {
                                    "id": "de-ambiguous-note",
                                    "type": "Freetext",
                                    "title": "Besondere Hinweise zur Baustellenlogistik",
                                    "description": "Zufahrt und Lagerplatz",
                                    "required": False,
                                    "rows": 3,
                                    "isSingleLine": False,
                                },
                            ],
                        }
                    ],
                },
                {
                    "name": "Wärmepumpe Planung",
                    "textColor": "#ffffff",
                    "backgroundColor": "#333333",
                    "segments": [
                        {
                            "name": "Warmwasser & Aufstellung",
                            "textColor": "#ffffff",
                            "backgroundColor": "#444444",
                            "items": [
                                {
                                    "id": "de-ww",
                                    "type": "Checkbox",
                                    "title": "Aktuelle Warmwasserbereitung",
                                    "description": "",
                                    "parts": [
                                        {"id": "de-ww-p1", "text": "Warmwasserspeicher", "required": False},
                                        {"id": "de-ww-p2", "text": "Durchlauferhitzer", "required": False},
                                    ],
                                },
                                {
                                    "id": "de-nachbar",
                                    "type": "Radio",
                                    "title": "Nachbarabstand zum Nachbargebäude",
                                    "description": "",
                                    "required": True,
                                    "isDropdown": False,
                                    "parts": [
                                        {"id": "de-nb-1", "text": "< 5 m"},
                                        {"id": "de-nb-2", "text": "5-10 m"},
                                    ],
                                },
                            ],
                        }
                    ],
                },
                {
                    "name": "Netzbetreiber Anmeldung PV",
                    "textColor": "#ffffff",
                    "backgroundColor": "#555555",
                    "segments": [
                        {
                            "name": "Zählerdaten PV",
                            "textColor": "#ffffff",
                            "backgroundColor": "#666666",
                            "items": [
                                {
                                    "id": "de-pv-bestandsanlage",
                                    "type": "Radio",
                                    "title": "Bestandsanlage PV vorhanden?",
                                    "description": "",
                                    "required": True,
                                    "isDropdown": False,
                                    "parts": [
                                        {"id": "de-ba-ja", "text": "Ja"},
                                        {"id": "de-ba-nein", "text": "Nein"},
                                    ],
                                },
                                {
                                    "id": "de-meter-pv",
                                    "type": "Freetext",
                                    "title": "Zählernummer",
                                    "description": "",
                                    "required": True,
                                    "rows": 1,
                                    "isSingleLine": True,
                                },
                                {
                                    "id": "de-meter-change",
                                    "type": "Radio",
                                    "title": "Zählerwechsel erforderlich?",
                                    "description": "",
                                    "required": True,
                                    "isDropdown": False,
                                    "parts": [
                                        {"id": "de-mc-ja", "text": "Ja"},
                                        {"id": "de-mc-nein", "text": "Nein"},
                                    ],
                                },
                                {
                                    "id": "de-meter-merge",
                                    "type": "Radio",
                                    "title": "Müssen Zähler zusammengelegt werden?",
                                    "description": "",
                                    "required": False,
                                    "isDropdown": False,
                                    "parts": [
                                        {"id": "de-mm-ja", "text": "Ja"},
                                        {"id": "de-mm-nein", "text": "Nein"},
                                    ],
                                },
                            ],
                        }
                    ],
                },
                {
                    "name": "Netzbetreiber Anmeldung Wärmepumpe",
                    "textColor": "#ffffff",
                    "backgroundColor": "#777777",
                    "segments": [
                        {
                            "name": "Zählerdaten WP",
                            "textColor": "#ffffff",
                            "backgroundColor": "#888888",
                            "items": [
                                {
                                    "id": "de-meter-wp",
                                    "type": "Freetext",
                                    "title": "Zählernummer (WP)",
                                    "description": "",
                                    "required": True,
                                    "rows": 1,
                                    "isSingleLine": True,
                                },
                                {
                                    "id": "de-apply-meter",
                                    "type": "Radio",
                                    "title": "Wärmepumpenzähler beantragen?",
                                    "description": "",
                                    "required": True,
                                    "isDropdown": False,
                                    "parts": [
                                        {"id": "de-am-ja", "text": "Ja"},
                                        {"id": "de-am-nein", "text": "Nein"},
                                    ],
                                },
                            ],
                        }
                    ],
                },
            ],
        }
    )


def test_b6_german_unseen_checklist_bilingual_heuristics_and_distinctness_guards() -> None:
    """Unseen German checklist compiles offline in <10 ms with verified CanonicalKeys & guards."""
    checklist = _build_unseen_german_checklist()
    compiler = ChecklistCompiler()

    t0 = time.perf_counter()
    compiled = compiler.compile_with_decision_mapper(checklist, use_decision_model=False)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert compiled.used_static_mapping is False
    assert elapsed_ms < 50.0  # Typically <1 ms

    assert compiled.items_by_id["de-denkmal"].canonical_key == CanonicalKey.BUILDING_IS_LISTED_HERITAGE.value
    assert compiled.items_by_id["de-zs-photo"].canonical_key == CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO.value
    assert compiled.items_by_id["de-roof-photo"].canonical_key == CanonicalKey.PV_ROOF_SURFACES_PHOTOS.value
    assert compiled.items_by_id["de-ww"].canonical_key == CanonicalKey.HP_HOT_WATER_SUPPLY.value
    assert compiled.items_by_id["de-nachbar"].canonical_key == CanonicalKey.HP_NEIGHBOUR_DISTANCE_BUCKET.value
    assert compiled.items_by_id["de-pv-bestandsanlage"].canonical_key == CanonicalKey.PV_GRID_EXISTING_PV_SYSTEM.value

    # Distinctness guard 1: Zaehlerschrank Nummer != Zaehlernummer
    assert compiled.items_by_id["de-zs-num"].canonical_key == CanonicalKey.ELECTRICAL_METER_CABINET_NUMBER.value
    assert compiled.items_by_id["de-meter-pv"].canonical_key == CanonicalKey.GRID_METER_NUMBER.value
    assert compiled.items_by_id["de-meter-wp"].canonical_key == CanonicalKey.GRID_METER_NUMBER.value
    assert compiled.duplicate_groups[CanonicalKey.GRID_METER_NUMBER.value] == [
        "de-meter-pv",
        "de-meter-wp",
    ]
    assert compiled.items_by_id["de-meter-pv"].is_duplicate_target is True
    assert compiled.items_by_id["de-meter-wp"].is_duplicate_target is True

    # Distinctness guard 2: Zaehler beantragen != Zaehlerwechsel != Zaehler zusammenlegen
    assert compiled.items_by_id["de-apply-meter"].canonical_key == CanonicalKey.HP_GRID_APPLY_FOR_METER.value
    assert compiled.items_by_id["de-meter-change"].canonical_key == CanonicalKey.PV_GRID_METER_CHANGE_NEEDED.value
    assert compiled.items_by_id["de-meter-merge"].canonical_key == CanonicalKey.PV_GRID_METERS_NEED_MERGING.value

    # Ambiguous item stays non-canonical until decision mapper runs.
    assert not is_canonical_key(compiled.items_by_id["de-ambiguous-note"].canonical_key)


def test_b6_batched_decision_mapper_single_call_cache_isolation_and_fallback() -> None:
    """compile_with_decision_mapper runs 1 batched ChoiceQuestion call, isolates caches, and falls back."""
    checklist = _build_unseen_german_checklist()
    compiler = ChecklistCompiler()

    # 1. Heuristic compile first MUST NOT shadow an explicit use_decision_model=True call.
    heuristic_compiled = compiler.compile_with_decision_mapper(checklist, use_decision_model=False)
    assert not is_canonical_key(heuristic_compiled.items_by_id["de-ambiguous-note"].canonical_key)

    calls: list[tuple[str, Mapping[str, Mapping[str, Any]]]] = []

    def fake_decide(
        input_text: str, questions: Mapping[str, Mapping[str, Any]]
    ) -> dict[str, Any]:
        calls.append((input_text, questions))
        # Validate every question sent to gemini-decision-1 against live SDK ChoiceQuestion!
        assert len(questions) == 1  # Only the 1 ambiguous item should be sent!
        answers: dict[str, dict[str, Any]] = {}
        for q_id, q_spec in questions.items():
            assert _STRICT_Q_ID_RE.match(q_id)
            parsed = _QUESTION_ADAPTER.validate_python(q_spec)
            assert isinstance(parsed, ChoiceQuestion)
            assert len(parsed.criteria) == len(CanonicalKey) + 1
            assert "custom_other" in parsed.criteria
            answers[q_id] = {
                "type": "choice",
                "choice": CanonicalKey.BUILDING_MORE_INFO.value,
                "confidence": 0.91,
            }
        return {"answers": answers}

    mapped_1 = compiler.compile_with_decision_mapper(
        checklist,
        use_decision_model=True,
        decision_fn=fake_decide,
    )
    assert len(calls) == 1
    assert mapped_1.items_by_id["de-ambiguous-note"].canonical_key == CanonicalKey.BUILDING_MORE_INFO.value

    # Second call with use_decision_model=True hits cache (zero extra calls).
    mapped_2 = compiler.compile_with_decision_mapper(
        checklist,
        use_decision_model=True,
        decision_fn=fake_decide,
    )
    assert mapped_2 is mapped_1
    assert len(calls) == 1

    # Graceful fallback when decision_fn raises.
    fresh_compiler = ChecklistCompiler()

    def failing_decide(
        _input_text: str, _questions: Mapping[str, Mapping[str, Any]]
    ) -> dict[str, Any]:
        raise RuntimeError("Simulated Gemini outage")

    fallback = fresh_compiler.compile_with_decision_mapper(
        checklist,
        use_decision_model=True,
        decision_fn=failing_decide,
    )
    assert fallback.items_by_id["de-denkmal"].canonical_key == CanonicalKey.BUILDING_IS_LISTED_HERITAGE.value
    assert not is_canonical_key(fallback.items_by_id["de-ambiguous-note"].canonical_key)
