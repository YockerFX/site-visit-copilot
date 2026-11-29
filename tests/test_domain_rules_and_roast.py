"""Comprehensive regression tests for German PV/HP domain rules, fact fusion, projector, compiler, and VisitStore hardening."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from app.adapters.visit_store import VisitStore, validate_visit_id
from app.contracts.common import (
    BuildingType,
    D3InsightTier,
    EraBucket,
    FieldStatus,
    ProjectScope,
    ReviewReason,
)
from app.contracts.d2_ingest import (
    ChatMessagePayload,
    D2EventEnvelope,
    PhotoCapturePayload,
    TranscriptChunkPayload,
    TranscriptSegmentIn,
    VisionObservationPayload,
    VoiceNotePayload,
)
from app.contracts.reonic_schema import Checklist
from app.contracts.ui_views import (
    BlockView,
    ChecklistYView,
    CompiledDecisionBatch,
    D1Intake,
    D3InsightCard,
    ItemView,
    SegmentView,
    VisitSummaryView,
)
from app.pipeline import d2_ingest
from app.pipeline.checklist_compiler import ChecklistCompiler, evaluate_visibility
from app.pipeline.d2_ingest import D2Ingestor, _is_negative_confirmation
from app.pipeline.facts import (
    CanonicalFactStore,
    FactCandidate,
    source_priority_rank,
)
from app.pipeline.projector import ChecklistProjector, VisitState
from app.pipeline.rules_dag import DeterministicRulesEngine

REPO_ROOT = Path(__file__).resolve().parents[1]
REONIC_EXAMPLE_PATH = REPO_ROOT.parent / "data_reonic_big_hack" / "checklist.example.en.json"
MAPPING_PATH = REPO_ROOT / "app" / "mappings" / "reonic_h360_offer_en.json"

# Canonical Reonic UUIDs from reonic_h360_offer_en.json
METER_CABINET_PHOTO_ITEM_ID = "9b1143a1-f60c-4c6a-8344-c20a9f6817ee"
METER_CABINET_PHOTO_PART_ID = "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5"
METER_CABINET_NUMBER_ITEM_ID = "adf45a2f-3f33-4c4f-a737-c1ea25e40034"
BUILDING_MORE_INFO_ITEM_ID = "c492d8da-7a50-4054-b0ee-6a3420847abf"
ROOF_SURFACES_ITEM_ID = "1aa2942f-cf3c-4dbc-bd41-354d75390a11"
ROOF_SURFACES_COVER_PART_ID = "842e9534-7f80-452a-b4af-4f8159b44e9a"
ROOF_SURFACES_NO_COVER_PART_ID = "c917b002-098d-4a22-bc66-b1846b33a641"
ROOF_PITCH_ITEM_ID = "faf31360-166e-49e0-b2e1-0448c2138fc5"
HOT_WATER_ITEM_ID = "b4da743f-5a00-4b3f-b8d5-2a2760ad8a3a"
HAK_PHOTO_ITEM_ID = "2dd18f63-5bfd-474b-81d0-f7a8f4ebc287"
SIG_HP_BASIC_ITEM_ID = "b410e00a-2258-4c9b-b1a6-9a1f691150fe"
ENWG14A_B2_MOD1_PART_ID = "38985898-169d-44b2-8b58-20e571e8765e"
ENWG14A_B2_MOD2_PART_ID = "303e6ca1-269a-4c8b-a0d2-3cf55b167453"


def _load_compiled_reonic():
    compiler = ChecklistCompiler()
    if REONIC_EXAMPLE_PATH.is_file():
        return compiler.compile_file(REONIC_EXAMPLE_PATH, checklist_id="reonic_h360_offer_en")
    # Build minimal synthetic checklist mirroring the exact static UUIDs if drop is absent.
    mapping = json.loads(MAPPING_PATH.read_text(encoding="utf-8"))
    blocks_map: dict[int, dict[int, list[dict[str, Any]]]] = {}
    for entry in mapping["items"]:
        b_idx = entry["block_index"]
        s_idx = entry["segment_index"]
        raw_item: dict[str, Any] = {
            "id": entry["item_id"],
            "type": entry["item_type"],
            "title": entry["title"],
        }
        if entry["item_type"] == "Radio":
            raw_item["description"] = ""
            raw_item["required"] = entry["required"]
            raw_item["isDropdown"] = False
            raw_item["parts"] = [{"id": p["part_id"], "text": p["label"]} for p in entry["parts"]]
        elif entry["item_type"] == "Checkbox":
            raw_item["description"] = ""
            raw_item["parts"] = [
                {"id": p["part_id"], "text": p["label"], "required": False}
                for p in entry["parts"]
            ]
        elif entry["item_type"] == "Image":
            raw_item["description"] = ""
            raw_item["parts"] = [
                {
                    "id": p["part_id"],
                    "title": p["label"],
                    "description": "",
                    "required": True,
                    "maxAttachments": 10,
                    "allowedAttachmentType": "Image",
                }
                for p in entry["parts"]
            ]
        elif entry["item_type"] == "Freetext":
            raw_item["description"] = ""
            raw_item["required"] = entry["required"]
            raw_item["rows"] = 2
            raw_item["isSingleLine"] = False
        elif entry["item_type"] == "Signature":
            raw_item["description"] = ""
            raw_item["required"] = entry["required"]
            raw_item["locksSegment"] = False
            raw_item["signingPersonType"] = "User"
        blocks_map.setdefault(b_idx, {}).setdefault(s_idx, []).append(raw_item)

    blocks = []
    for b_idx in sorted(blocks_map):
        segs = []
        for s_idx in sorted(blocks_map[b_idx]):
            segs.append(
                {
                    "name": f"Seg {b_idx}-{s_idx}",
                    "textColor": "#000000",
                    "backgroundColor": "#ffffff",
                    "items": blocks_map[b_idx][s_idx],
                }
            )
        blocks.append(
            {
                "name": f"Block {b_idx}",
                "textColor": "#000000",
                "backgroundColor": "#ffffff",
                "segments": segs,
            }
        )
    return compiler.compile({"name": "reonic_h360_offer_en", "type": "h360Offer", "blocks": blocks})


# ---------------------------------------------------------------------------
# 1. Contracts: CompiledDecisionBatch.street_twin & D2EventEnvelope discriminator
# ---------------------------------------------------------------------------


def test_compiled_decision_batch_supports_street_twin_and_preserves_limits() -> None:
    batch = CompiledDecisionBatch(
        visit_id="vis-st-1",
        plz="86150",
        era_bucket=EraBucket.ERA_1958_1968,
        street_twin={"neighbor_count": 4, "radius_m": 500, "confirmed_rates": {"vde4100": 0.75}},
        server_elapsed_ms=1.9,
    )
    restored = CompiledDecisionBatch.model_validate_json(batch.model_dump_json())
    assert restored.street_twin is not None
    assert restored.street_twin["neighbor_count"] == 4


def test_d2_event_envelope_rejects_mismatched_event_kind_and_payload() -> None:
    photo = PhotoCapturePayload(photo_id="p1", filename="meter.jpg")
    chat = ChatMessagePayload(message_id="m1", text="Hello")
    vn = VoiceNotePayload(voice_note_id="vn1", transcript_text="Boiler from 2005")
    obs = VisionObservationPayload(photo_id="p1", model_used="gemini-4-neon")
    chunk = TranscriptChunkPayload(
        segments=[TranscriptSegmentIn(time_seconds=1.0, speaker="S1", text="Hi")]
    )

    # Matching envelopes succeed
    for kind, payload in (
        ("photo_capture", photo),
        ("vision_observation", obs),
        ("transcript_chunk", chunk),
        ("voice_note", vn),
        ("chat_message", chat),
    ):
        env = D2EventEnvelope(
            event_id=f"e-{kind}",
            visit_id="v1",
            idempotency_key=f"k-{kind}",
            event_kind=kind,  # type: ignore[arg-type]
            payload=payload,
        )
        assert env.event_kind == kind

    # Mismatched envelopes raise ValidationError (never silently no-op)
    with pytest.raises(ValidationError, match="requires payload of type ChatMessagePayload"):
        D2EventEnvelope(
            event_id="e-bad-1",
            visit_id="v1",
            idempotency_key="k-bad-1",
            event_kind="chat_message",
            payload=photo,
        )

    with pytest.raises(ValidationError, match="requires payload of type VisionObservationPayload"):
        D2EventEnvelope.model_validate(
            {
                "event_id": "e-bad-2",
                "visit_id": "v1",
                "idempotency_key": "k-bad-2",
                "event_kind": "vision_observation",
                "payload": {"message_id": "m1", "text": "wrong payload"},
            }
        )


# ---------------------------------------------------------------------------
# 2. TRGS 519 (Wellblech vs Eternit / Faserzement)
# ---------------------------------------------------------------------------


def test_trgs519_ignores_wellblech_and_corrugated_metal_but_catches_eternit() -> None:
    compiled = _load_compiled_reonic()
    engine = DeterministicRulesEngine()
    intake = D1Intake(postal_code="86150", construction_year=1972, project_scope=[ProjectScope.PV])

    # Wellblech / Trapezblech / corrugated steel -> NO TRGS 519 flag
    for material in ("Wellblech", "Trapezblech", "corrugated steel roof", "corrugated metal sheet"):
        store = CanonicalFactStore()
        store.add_candidate(
            FactCandidate(
                fact_id=f"f-{material}",
                canonical_key="roof.covering_material",
                value=material,
                source_type="transcript",
                source_id="t1",
                speaker_role="consultant",
                confidence=0.9,
            )
        )
        res = engine.evaluate("v-metal", compiled, store, intake=intake)
        assert not any(f.rule_code == "TRGS519-CORRUGATED" for f in res.flags), material

    # Eternit / Wellasbest / Faserzement / corrugated fibre cement -> CRITICAL TRGS 519
    for material in ("Eternit", "Wellasbest", "Faserzement", "corrugated_fibre_cement"):
        store = CanonicalFactStore()
        store.add_candidate(
            FactCandidate(
                fact_id=f"f-{material}",
                canonical_key="roof.covering_material",
                value=material,
                source_type="vision_observation",
                source_id="p1",
                photo_id="p1",
                confidence=0.92,
            )
        )
        res = engine.evaluate("v-asbest", compiled, store, intake=intake)
        trgs_flags = [f for f in res.flags if f.rule_code == "TRGS519-CORRUGATED"]
        assert len(trgs_flags) == 1, material
        assert trgs_flags[0].severity == "critical"
        assert ROOF_SURFACES_ITEM_ID in res.safety_locked_item_ids


# ---------------------------------------------------------------------------
# 3. DIN EN 378 R290 (Benign patio vs Schutzbereich violation)
# ---------------------------------------------------------------------------


def test_din378_r290_ignores_benign_patio_and_negations_but_flags_real_hazard() -> None:
    compiled = _load_compiled_reonic()
    engine = DeterministicRulesEngine()
    intake = D1Intake(
        postal_code="86150", construction_year=1985, project_scope=[ProjectScope.HEAT_PUMP]
    )

    # Benign patio mention with explicit negations -> NO flag and NO safety lock
    for note in (
        "R290 heat pump on patio, no cellar window or floor drain",
        "R290 outdoor unit on concrete pad, kein Lichtschacht, kein Kellerfenster, kein Bodenablauf",
        "Planning an R290 propane heat pump in open garden area",
    ):
        store = CanonicalFactStore()
        store.add_candidate(
            FactCandidate(
                fact_id="f-benign",
                canonical_key="hp.outdoor_area_notes",
                value=note,
                source_type="transcript",
                source_id="t1",
                speaker_role="consultant",
                confidence=0.9,
            )
        )
        res = engine.evaluate("v-r290-ok", compiled, store, intake=intake)
        assert not any(f.rule_code == "DIN378-R290-SCHUTZBEREICH" for f in res.flags), note
        assert not res.safety_locked_item_ids

    # Real hazard: R290 near cellar window / Lichtschacht -> CRITICAL + safety lock
    store_bad = CanonicalFactStore()
    store_bad.add_candidate(
        FactCandidate(
            fact_id="f-bad",
            canonical_key="hp.outdoor_area_notes",
            value="R290 heat pump planned 0.5 m beside cellar window and Lichtschacht",
            source_type="transcript",
            source_id="t1",
            speaker_role="consultant",
            confidence=0.9,
        )
    )
    res_bad = engine.evaluate("v-r290-bad", compiled, store_bad, intake=intake)
    r290_flags = [f for f in res_bad.flags if f.rule_code == "DIN378-R290-SCHUTZBEREICH"]
    assert len(r290_flags) == 1
    assert r290_flags[0].severity == "critical"
    assert res_bad.safety_locked_item_ids


# ---------------------------------------------------------------------------
# 4. VDE-AR-N 4100 negation guards & falsy boolean handling
# ---------------------------------------------------------------------------


def test_vde4100_negation_guards_and_falsy_booleans_do_not_false_fire() -> None:
    compiled = _load_compiled_reonic()
    engine = DeterministicRulesEngine()
    intake = D1Intake(postal_code="86150", construction_year=1998, project_scope=[ProjectScope.PV])

    obs_clean = VisionObservationPayload(
        photo_id="p-clean",
        model_used="gemini-4-neon",
        detected_slot_part_ids=[METER_CABINET_PHOTO_PART_ID],
        extracted_facts={
            "electrical.has_screw_fuses": False,
            "electrical.wooden_meter_board": False,
            "electrical.ferraris_meter": False,
            "electrical.tnc_mains": False,
            "electrical.notes": (
                "Replaced meter cabinet with modern circuit breakers, "
                "no screw fuses, kein Schraubsicherung, TN-S, not TN-C."
            ),
        },
        confidence=0.95,
    )
    store = CanonicalFactStore()
    store.add_candidate(
        FactCandidate(
            fact_id="f-notes",
            canonical_key="building.more_info",
            value="No screw fuses, no wooden board, TN-S not TN-C, replaced meter cabinet.",
            source_type="transcript",
            source_id="t1",
            speaker_role="consultant",
            confidence=0.9,
        )
    )
    res = engine.evaluate("v-vde-clean", compiled, store, intake=intake, vision_observations=[obs_clean])
    vde_flags = [f for f in res.flags if (f.rule_code or "").startswith("VDE4100-")]
    assert vde_flags == []

    # Real hazard still fires
    obs_bad = VisionObservationPayload(
        photo_id="p-bad",
        model_used="gemini-4-neon",
        detected_slot_part_ids=[METER_CABINET_PHOTO_PART_ID],
        extracted_facts={"meter_cabinet.sls_present": False},
        hazards_detected=["Diazed screw fuses", "4-wire TN-C mains"],
        confidence=0.92,
    )
    res_bad = engine.evaluate("v-vde-bad", compiled, CanonicalFactStore(), intake=intake, vision_observations=[obs_bad])
    codes = {f.rule_code for f in res_bad.flags}
    assert "VDE4100-SCREW-FUSE" in codes
    assert "VDE4100-TNC" in codes


# ---------------------------------------------------------------------------
# 5. §14a EnWG UUID "2" bug & PV-only Battery scope fix
# ---------------------------------------------------------------------------


def test_enwg14a_uuid_2_bug_and_pv_only_battery_scope() -> None:
    compiled = _load_compiled_reonic()
    engine = DeterministicRulesEngine()
    hp_intake = D1Intake(
        postal_code="86150", construction_year=1990, project_scope=[ProjectScope.HEAT_PUMP]
    )

    # Module 1 UUID contains digit "2" ("44b2", "20e571e8765e") -> MUST NOT trigger MODUL2-METER
    store_m1 = CanonicalFactStore()
    store_m1.add_candidate(
        FactCandidate(
            fact_id="f-m1",
            canonical_key="grid.enwg_14a_module",
            value=ENWG14A_B2_MOD1_PART_ID,
            source_type="transcript",
            source_id="t1",
            speaker_role="homeowner",
            confidence=0.9,
        )
    )
    store_m1.add_candidate(
        FactCandidate(
            fact_id="f-ctrl",
            canonical_key="grid.control_box_connection",
            value="EEBUS (digital)",
            source_type="transcript",
            source_id="t1",
            speaker_role="consultant",
            confidence=0.9,
        )
    )
    res_m1 = engine.evaluate("v-m1", compiled, store_m1, intake=hp_intake)
    assert not any(f.rule_code == "ENWG14A-MODUL2-METER" for f in res_m1.flags)

    # Module 2 UUID -> MUST trigger ENWG14A-MODUL2-METER when no free 2nd slot
    store_m2 = CanonicalFactStore()
    store_m2.add_candidate(
        FactCandidate(
            fact_id="f-m2",
            canonical_key="grid.enwg_14a_module",
            value=ENWG14A_B2_MOD2_PART_ID,
            source_type="transcript",
            source_id="t1",
            speaker_role="homeowner",
            confidence=0.9,
        )
    )
    store_m2.add_candidate(
        FactCandidate(
            fact_id="f-ctrl2",
            canonical_key="grid.control_box_connection",
            value="EEBUS (digital)",
            source_type="transcript",
            source_id="t1",
            speaker_role="consultant",
            confidence=0.9,
        )
    )
    res_m2 = engine.evaluate("v-m2", compiled, store_m2, intake=hp_intake)
    assert any(f.rule_code == "ENWG14A-MODUL2-METER" for f in res_m2.flags)

    # PV + non-grid-charging Battery -> NOT automatically §14a controllable
    pv_bat_intake = D1Intake(
        postal_code="86316",
        construction_year=2020,
        project_scope=[ProjectScope.PV, ProjectScope.BATTERY],
    )
    res_pv_bat = engine.evaluate("v-pv-bat", compiled, CanonicalFactStore(), intake=pv_bat_intake)
    assert not any(f.rule_code == "ENWG14A-CONTROLLABLE" for f in res_pv_bat.flags)

    # PV + Battery WITH grid-charging > 4.2 kW -> triggers ENWG14A-CONTROLLABLE
    store_grid_bat = CanonicalFactStore()
    store_grid_bat.add_candidate(
        FactCandidate(
            fact_id="f-bat-kw",
            canonical_key="battery.battery_grid_charge_kw",
            value=6.0,
            source_type="transcript",
            source_id="t1",
            speaker_role="consultant",
            confidence=0.9,
        )
    )
    res_grid_bat = engine.evaluate("v-grid-bat", compiled, store_grid_bat, intake=pv_bat_intake)
    assert any(f.rule_code == "ENWG14A-CONTROLLABLE" for f in res_grid_bat.flags)


# ---------------------------------------------------------------------------
# 6. Rule NA-5 HAK photo preserved for HP and Wallbox scopes
# ---------------------------------------------------------------------------


def test_rule_na5_keeps_hak_photo_for_heat_pump_and_wallbox() -> None:
    compiled = _load_compiled_reonic()
    engine = DeterministicRulesEngine()

    for scope in ([ProjectScope.HEAT_PUMP], [ProjectScope.WALLBOX]):
        intake = D1Intake(postal_code="86150", construction_year=1995, project_scope=scope)
        res = engine.evaluate("v-na5", compiled, CanonicalFactStore(), intake=intake)
        assert HAK_PHOTO_ITEM_ID not in res.na_item_ids
        # Pure PV items like roof tile type still become N/A when PV not in scope.
        roof_tile_ids = compiled.item_ids_for_canonical_key("pv.roof_tile_type")
        assert roof_tile_ids and roof_tile_ids[0] in res.na_item_ids


# ---------------------------------------------------------------------------
# 7. TA Laerm exact numeric distance preference, archetype L_WA & WR 35 dB
# ---------------------------------------------------------------------------


def test_ta_laerm_prefers_exact_distance_respects_archetype_and_wr_limit() -> None:
    compiled = _load_compiled_reonic()
    engine = DeterministicRulesEngine()

    # Exact 3.6 m + bucket "< 5 m" (midpoint 3.0 m) -> title MUST report 3.6 m, NOT 3.0 m
    intake = D1Intake(
        postal_code="86150",
        construction_year=1975,
        project_scope=[ProjectScope.HEAT_PUMP],
        hp_neighbour_distance_m=3.6,
        hp_placement="single_wall",
    )
    store = CanonicalFactStore()
    store.add_candidate(
        FactCandidate(
            fact_id="f-bucket",
            canonical_key="hp.neighbour_distance_bucket",
            value="< 5 m",
            source_type="transcript",
            source_id="t1",
            speaker_role="consultant",
            confidence=0.9,
        )
    )
    res = engine.evaluate("v-ta-1", compiled, store, intake=intake)
    ta_flags = [f for f in res.flags if f.rule_code == "TALAERM-WA-40DB"]
    assert len(ta_flags) == 1
    assert "3.6 m" in ta_flags[0].title
    assert "3.0 m" not in ta_flags[0].title
    assert ta_flags[0].severity == "critical"

    # Quiet HP archetype (wolf_cha_07: 44 dB(A)) at 4.5 m single_wall -> huge positive margin -> NO flag!
    intake_quiet = D1Intake(
        postal_code="86150",
        construction_year=2015,
        project_scope=[ProjectScope.HEAT_PUMP],
        hp_neighbour_distance_m=4.5,
        hp_placement="single_wall",
        hp_archetype_id="wolf_cha_07",
    )
    res_quiet = engine.evaluate("v-ta-quiet", compiled, CanonicalFactStore(), intake=intake_quiet)
    assert not any(f.rule_code == "TALAERM-WA-40DB" for f in res_quiet.flags)

    # WR 35 dB(A) zone at 8.0 m single_wall (59 dB -> immission 35.95 dB > 35 dB WR limit) -> CRITICAL!
    intake_wr = D1Intake(
        postal_code="86150",
        construction_year=1990,
        project_scope=[ProjectScope.HEAT_PUMP],
        hp_neighbour_distance_m=8.0,
        hp_placement="single_wall",
    )
    store_wr = CanonicalFactStore()
    store_wr.add_candidate(
        FactCandidate(
            fact_id="f-wr",
            canonical_key="hp.ta_laerm_zone",
            value="WR (Reines Wohngebiet, 35 dB)",
            source_type="transcript",
            source_id="t1",
            speaker_role="consultant",
            confidence=0.9,
        )
    )
    res_wr = engine.evaluate("v-ta-wr", compiled, store_wr, intake=intake_wr)
    wr_flags = [f for f in res_wr.flags if f.rule_code == "TALAERM-WA-40DB"]
    assert len(wr_flags) == 1
    assert wr_flags[0].severity == "critical"
    assert "WR" in wr_flags[0].detail


# ---------------------------------------------------------------------------
# 8. Retake supersession across D2Ingestor, RulesEngine, and Projector
# ---------------------------------------------------------------------------


def test_retake_supersession_clears_door_closed_and_photo_retake() -> None:
    compiled = _load_compiled_reonic()
    ingestor = D2Ingestor()
    store = CanonicalFactStore(canonical_to_items=compiled.canonical_to_items)
    engine = DeterministicRulesEngine()
    projector = ChecklistProjector()
    intake = D1Intake(
        postal_code="86316",
        construction_year=2018,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
    )

    obs_closed = VisionObservationPayload(
        photo_id="photo-cab-closed",
        model_used="gemini-4-neon",
        detected_slot_part_ids=[METER_CABINET_PHOTO_PART_ID],
        quality_scores={"no_reflections": 0.4, "good_brightness": 0.45, "no_fingers_shadows": 0.5},
        door_closed_detected=True,
        retake_recommended=True,
        confidence=0.91,
    )
    ingestor.ingest_vision_observation(obs_closed, store)
    rules_before = engine.evaluate(
        "v-retake", compiled, store, intake=intake, vision_observations=[obs_closed]
    )
    assert any(f.reason == ReviewReason.DOOR_CLOSED for f in rules_before.flags)
    assert any(f.rule_code == "PHOTO-RETAKE" for f in rules_before.flags)
    assert store.get_value("photo_quality.no_reflections") is False

    # Now ingest a clean open retake for the same slot
    obs_open = VisionObservationPayload(
        photo_id="photo-cab-open",
        model_used="gemini-4-neon",
        detected_slot_part_ids=[METER_CABINET_PHOTO_PART_ID],
        quality_scores={"no_reflections": 0.94, "good_brightness": 0.92, "no_fingers_shadows": 0.95},
        door_closed_detected=False,
        retake_recommended=False,
        confidence=0.95,
    )
    ingestor.ingest_vision_observation(obs_open, store)
    rules_after = engine.evaluate(
        "v-retake",
        compiled,
        store,
        intake=intake,
        vision_observations=[obs_closed, obs_open],
    )
    assert not any(f.reason == ReviewReason.DOOR_CLOSED for f in rules_after.flags)
    assert not any(f.rule_code == "PHOTO-RETAKE" for f in rules_after.flags)
    assert store.get_value("photo_quality.no_reflections") is True
    assert store.get_value("photo_quality.good_brightness") is True
    assert store.get_value("photo_quality.no_fingers_shadows") is True

    # Projector clears DOOR_CLOSED / RETAKE_RECOMMENDED on the ImagePart and marks it FILLED
    state = VisitState(
        visit_id="v-retake",
        checklist_id=compiled.checklist_id,
        intake=intake,
        compiled=compiled,
        fact_store=store,
        vision_observations=[obs_closed, obs_open],
        rules_result=rules_after,
    )
    y_view = projector.build_checklist_y(state)
    items = {i.item_id: i for b in y_view.blocks for s in b.segments for i in s.items}
    cab_item = items[METER_CABINET_PHOTO_ITEM_ID]
    assert cab_item.status == FieldStatus.FILLED
    assert ReviewReason.DOOR_CLOSED not in cab_item.review_reasons
    assert ReviewReason.RETAKE_RECOMMENDED not in cab_item.review_reasons


# ---------------------------------------------------------------------------
# 9. Projector: ReonicStrictExport zero-leakage, N/A signatures, D3 rollup, multi-part images
# ---------------------------------------------------------------------------


def test_projector_strict_export_filters_hidden_conflicts_and_door_closed() -> None:
    compiled = _load_compiled_reonic()
    store = CanonicalFactStore(canonical_to_items=compiled.canonical_to_items)
    engine = DeterministicRulesEngine()
    projector = ChecklistProjector()
    intake = D1Intake(
        postal_code="86316",
        construction_year=2018,
        project_scope=[ProjectScope.PV],  # PV only -> HP signatures should be N/A!
    )

    # 1. Clean filled Freetext item (Meter cabinet number)
    store.add_candidate(
        FactCandidate(
            fact_id="f-cab-num",
            canonical_key="electrical.meter_cabinet_number",
            value="CAB-42",
            source_type="transcript",
            source_id="t1",
            speaker_role="consultant",
            confidence=0.92,
        )
    )
    # 2. Unresolved conflict on hot water supply (NEEDS_HUMAN) -> MUST NOT export
    store.add_candidate(
        FactCandidate(
            fact_id="f-hw-1",
            canonical_key="hp.hot_water_supply",
            value="Hot water storage tank",
            source_type="vision_observation",
            source_id="p1",
            photo_id="p1",
            confidence=0.9,
        )
    )
    store.add_candidate(
        FactCandidate(
            fact_id="f-hw-2",
            canonical_key="hp.hot_water_supply",
            value="Instantaneous water heater",
            source_type="transcript",
            source_id="t1",
            speaker_role="homeowner",
            confidence=0.85,
        )
    )
    # 3. DOOR_CLOSED photo on meter cabinet -> MUST NOT export attachmentIds
    obs_door = VisionObservationPayload(
        photo_id="p-door-closed",
        model_used="gemini-4-neon",
        detected_slot_part_ids=[METER_CABINET_PHOTO_PART_ID],
        door_closed_detected=True,
        retake_recommended=True,
        confidence=0.9,
    )
    # 4. Multi-part ImageItem: photo ONLY in Roof surfaces to cover, NOT in Roof surfaces not to cover
    obs_roof = VisionObservationPayload(
        photo_id="p-roof-cover",
        model_used="gemini-4-neon",
        detected_slot_part_ids=[ROOF_SURFACES_COVER_PART_ID],
        door_closed_detected=False,
        retake_recommended=False,
        confidence=0.95,
    )
    D2Ingestor().ingest_vision_observation(obs_roof, store)

    rules = engine.evaluate(
        "v-proj", compiled, store, intake=intake, vision_observations=[obs_door, obs_roof]
    )
    d3_card = D3InsightCard(
        d3_fact_id="d3:VDE4100-APZ-RFZ",
        tier=D3InsightTier.SUPPOSITION_CHECK,
        title="APZ compartment check",
        posterior=0.75,
        ci_lower_95=0.55,
        sample_n=12,
        prior_source="zensus",
        action_prompt="Check APZ space",
        linked_item_ids=[METER_CABINET_NUMBER_ITEM_ID],
        status="confirmed",
    )
    state = VisitState(
        visit_id="v-proj",
        checklist_id=compiled.checklist_id,
        intake=intake,
        compiled=compiled,
        fact_store=store,
        vision_observations=[obs_door, obs_roof],
        d3_insights=[d3_card],
        flag_dispositions={
            "flag:d3:VDE4100-APZ-RFZ": {
                "status": "confirmed",
                "resolved_by": "consultant",
                "resolution_note": "Confirmed APZ retrofit required.",
            }
        },
        rules_result=rules,
    )
    y_view = projector.build_checklist_y(state)
    items = {i.item_id: i for b in y_view.blocks for s in b.segments for i in s.items}

    # Out-of-scope HP signature is NOT_APPLICABLE instead of NEEDS_HUMAN
    assert items[SIG_HP_BASIC_ITEM_ID].status == FieldStatus.NOT_APPLICABLE

    # Multi-part ImageItem has photo ONLY in cover part, NOT in no-cover part
    roof_parts = {p.part_id: p for p in items[ROOF_SURFACES_ITEM_ID].parts}
    assert roof_parts[ROOF_SURFACES_COVER_PART_ID].attachment_ids == ["p-roof-cover"]
    assert roof_parts[ROOF_SURFACES_NO_COVER_PART_ID].attachment_ids == []

    # Strict export verification
    strict = projector.build_reonic_strict_export(state, y_view)

    # Confirmed D3 note MUST NOT corrupt structured Meter cabinet number; goes to generic More info!
    assert strict.answers[METER_CABINET_NUMBER_ITEM_ID].text == "CAB-42"  # type: ignore[union-attr]
    assert "Confirmed APZ retrofit required." in (strict.answers[BUILDING_MORE_INFO_ITEM_ID].text or "")  # type: ignore[union-attr]

    # Unresolved hot water conflict MUST NOT leak into strict export
    hw_export = strict.answers[HOT_WATER_ITEM_ID]
    assert all(not p.checked for p in hw_export.parts.values())  # type: ignore[union-attr]

    # DOOR_CLOSED capture MUST NOT leak into strict export
    cab_export = strict.answers[METER_CABINET_PHOTO_ITEM_ID]
    assert cab_export.parts[METER_CABINET_PHOTO_PART_ID].attachmentIds == []  # type: ignore[union-attr]

    # Clean roof cover photo DOES export, while empty sibling part stays []
    roof_export = strict.answers[ROOF_SURFACES_ITEM_ID]
    assert roof_export.parts[ROOF_SURFACES_COVER_PART_ID].attachmentIds == ["p-roof-cover"]  # type: ignore[union-attr]
    assert roof_export.parts[ROOF_SURFACES_NO_COVER_PART_ID].attachmentIds == []  # type: ignore[union-attr]

    # Hidden items MUST NEVER leak into strict export
    y_hidden = y_view.model_copy(deep=True)
    for b in y_hidden.blocks:
        for s in b.segments:
            for item in s.items:
                if item.item_id == METER_CABINET_NUMBER_ITEM_ID:
                    item.visible = False
                    item.status = FieldStatus.HIDDEN
    strict_hidden = projector.build_reonic_strict_export(state, y_hidden)
    assert strict_hidden.answers[METER_CABINET_NUMBER_ITEM_ID].text is None  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
# 10. D2Ingestor: negative confirmation, clause hedging, low-beam height, >24k LLM chunking
# ---------------------------------------------------------------------------


def test_d2_ingest_negative_confirmation_clause_hedging_and_low_beam() -> None:
    assert _is_negative_confirmation("no, none.")
    assert _is_negative_confirmation("Nein, keine.")
    assert not _is_negative_confirmation("No, actually we have three collectors.")

    ingestor = D2Ingestor()
    store = CanonicalFactStore()
    segments = [
        TranscriptSegmentIn(
            segment_index=0,
            time_seconds=10.0,
            speaker="Speaker 1",
            speaker_role="consultant",
            text="The roof is covered with beaver tails, quite steep, I'd say around 45 degrees.",
        ),
        TranscriptSegmentIn(
            segment_index=1,
            time_seconds=20.0,
            speaker="Speaker 1",
            speaker_role="consultant",
            text="There's no solar thermal on the roof, right?",
        ),
        TranscriptSegmentIn(
            segment_index=2,
            time_seconds=25.0,
            speaker="Speaker 2",
            speaker_role="homeowner",
            text="No, none.",
        ),
        TranscriptSegmentIn(
            segment_index=3,
            time_seconds=40.0,
            speaker="Speaker 1",
            speaker_role="consultant",
            text="Watch out for the low beam in the cellar doorway at 185 cm.",
        ),
    ]
    ingestor.ingest_transcript_segments(segments, source="test", store=store, use_llm=False)

    # Cross-turn negative confirmation -> hp.has_solar_thermal == "No"
    assert store.get_value("hp.has_solar_thermal") == "No"

    # Clause-scoped hedging: Beaver tail is NOT hedged; 45 degrees IS hedged
    tile_rec = store.get_record("pv.roof_tile_type")
    pitch_rec = store.get_record("pv.roof_pitch")
    assert tile_rec is not None and tile_rec.resolved_value == "Beaver tail"
    assert tile_rec.resolved_candidate is not None and tile_rec.resolved_candidate.hedged is False
    assert pitch_rec is not None and pitch_rec.resolved_value == "45 degrees"
    assert pitch_rec.resolved_candidate is not None and pitch_rec.resolved_candidate.hedged is True

    # Standalone low-beam height clearance
    passage = store.get_value("hp.narrowest_passage_dimensions")
    assert passage is not None and "185 cm" in str(passage)


def test_d2_ingest_llm_augmentation_chunks_transcripts_over_24k_chars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    filler = "We discussed the garden layout and shading patterns in great detail today. " * 4
    segments = [
        TranscriptSegmentIn(
            segment_index=i,
            time_seconds=float(i * 5),
            speaker="Homeowner",
            speaker_role="homeowner",
            text=f"Segment {i}: {filler}",
        )
        for i in range(110)
    ]
    # Tail segment well past 24,000 characters
    tail_idx = len(segments)
    segments.append(
        TranscriptSegmentIn(
            segment_index=tail_idx,
            time_seconds=999.0,
            speaker="Homeowner",
            speaker_role="homeowner",
            text="My date of birth is 1971-08-14 for the registration form.",
        )
    )

    prompts_seen: list[str] = []

    def _fake_generate_json(**kwargs: Any) -> dict[str, Any]:
        prompt = str(kwargs["prompt"])
        prompts_seen.append(prompt)
        if f"[{tail_idx}]" in prompt:
            return {
                "facts": [
                    {
                        "canonical_key": "grid.customer_dob",
                        "value": "1971-08-14",
                        "segment_index": tail_idx,
                        "quote": "My date of birth is 1971-08-14",
                        "confidence": 0.9,
                    }
                ]
            }
        return {"facts": []}

    monkeypatch.setattr(d2_ingest.gemini, "generate_json", _fake_generate_json)

    ingestor = D2Ingestor()
    facts = ingestor._augment_with_llm(
        segments=segments,
        roles={"Homeowner": "homeowner"},
        source_type="transcript",
        source_id_prefix="long-t",
        existing_keys=set(),
    )
    assert len(prompts_seen) >= 2
    assert any(f.canonical_key == "grid.customer_dob" and f.value == "1971-08-14" for f in facts)


# ---------------------------------------------------------------------------
# 11. Facts: same-source hedge protection, bad photo priority, unlocked pin exclusion
# ---------------------------------------------------------------------------


def test_facts_hedge_protection_bad_photo_rank_and_unlocked_pin_exclusion() -> None:
    store = CanonicalFactStore()

    # 1. Later hedged remark from same speaker must NOT silently erase earlier firm fact
    store.add_candidate(
        FactCandidate(
            fact_id="f-firm",
            canonical_key="pv.target_timeline",
            value="As soon as possible",
            source_type="transcript",
            source_id="t1:s1",
            speaker="Speaker 2",
            speaker_role="homeowner",
            time_seconds=10.0,
            confidence=0.90,
            hedged=False,
        )
    )
    store.add_candidate(
        FactCandidate(
            fact_id="f-hedged",
            canonical_key="pv.target_timeline",
            value="In 6-12 months",
            source_type="transcript",
            source_id="t1:s9",
            speaker="Speaker 2",
            speaker_role="homeowner",
            time_seconds=90.0,
            confidence=0.60,
            hedged=True,
        )
    )
    assert store.get_value("pv.target_timeline") == "As soon as possible"

    # 2. Blurry / door_closed photo ranks below verified consultant (rank 3)
    bad_photo = FactCandidate(
        fact_id="f-bad-photo",
        canonical_key="pv.roof_tile_type",
        value="Flat tile",
        source_type="vision_observation",
        source_id="p-blur",
        photo_id="p-blur",
        confidence=0.80,
        quality_flags=["blurry"],
    )
    consultant = FactCandidate(
        fact_id="f-cons",
        canonical_key="pv.roof_tile_type",
        value="Beaver tail",
        source_type="transcript",
        source_id="t1:s2",
        speaker="Speaker 1",
        speaker_role="consultant",
        confidence=0.90,
    )
    assert source_priority_rank("physical_visible", bad_photo) < source_priority_rank(
        "physical_visible", consultant
    )
    store.add_candidate(bad_photo)
    store.add_candidate(consultant)
    assert store.get_record("pv.roof_tile_type").resolved_value == "Beaver tail"  # type: ignore[union-attr]

    # 3. Unlocked human pin MUST NOT leak into active_candidates() or provenance
    store.add_candidate(
        FactCandidate(
            fact_id="f-meter-orig",
            canonical_key="grid.meter_number",
            value="1ESY1111111111",
            source_type="transcript",
            source_id="t1:s3",
            speaker_role="consultant",
            confidence=0.9,
        )
    )
    store.pin_human_value("grid.meter_number", "1ESY9999999999", actor="consultant")
    store.unlock_fact("grid.meter_number")
    rec = store.get_record("grid.meter_number")
    assert rec is not None
    assert rec.resolved_value == "1ESY1111111111"
    assert all(c.source_type != "human_edit" for c in rec.active_candidates())
    assert all(c.source_type != "human_edit" for c in store.active_candidates("grid.meter_number"))
    assert all(b.source_type != "human_edit" for b in rec.provenance)


# ---------------------------------------------------------------------------
# 12. ChecklistCompiler: cyclic ConditionalAction guard, config.is_mock_gemini, concurrency
# ---------------------------------------------------------------------------


def test_checklist_compiler_handles_cyclic_conditional_actions_and_mock_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cyclic = Checklist.model_validate(
        {
            "name": "Cyclic Conditional Test",
            "type": "h360Offer",
            "blocks": [
                {
                    "name": "B0",
                    "textColor": "#000000",
                    "backgroundColor": "#ffffff",
                    "segments": [
                        {
                            "name": "S0",
                            "textColor": "#000000",
                            "backgroundColor": "#ffffff",
                            "items": [
                                {
                                    "id": "item-a",
                                    "type": "Radio",
                                    "title": "A",
                                    "description": "",
                                    "required": False,
                                    "isDropdown": False,
                                    "conditionalAction": {
                                        "action": "show",
                                        "condition": {
                                            "type": "partFilled",
                                            "filled": True,
                                            "itemId": "item-b",
                                            "partId": "part-b",
                                        },
                                    },
                                    "parts": [{"id": "part-a", "text": "Yes"}],
                                },
                                {
                                    "id": "item-b",
                                    "type": "Radio",
                                    "title": "B",
                                    "description": "",
                                    "required": False,
                                    "isDropdown": False,
                                    "conditionalAction": {
                                        "action": "show",
                                        "condition": {
                                            "type": "partFilled",
                                            "filled": True,
                                            "itemId": "item-a",
                                            "partId": "part-a",
                                        },
                                    },
                                    "parts": [{"id": "part-b", "text": "Yes"}],
                                },
                                {
                                    "id": "item-self",
                                    "type": "Radio",
                                    "title": "Self",
                                    "description": "",
                                    "required": False,
                                    "isDropdown": False,
                                    "conditionalAction": {
                                        "action": "show",
                                        "condition": {
                                            "type": "partFilled",
                                            "filled": True,
                                            "itemId": "item-self",
                                            "partId": "part-self",
                                        },
                                    },
                                    "parts": [{"id": "part-self", "text": "Yes"}],
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    )

    vis = evaluate_visibility(
        cyclic,
        filled_parts={("item-a", "part-a"), ("item-b", "part-b"), ("item-self", "part-self")},
    )
    assert set(vis.keys()) == {"item-a", "item-b", "item-self"}
    assert vis["item-self"] is False

    # config.is_mock_gemini() dynamically toggles decision model eligibility
    compiler = ChecklistCompiler()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("MOCK_GEMINI", "true")
    assert compiler._should_use_decision_model("auto", None) is False
    monkeypatch.setenv("MOCK_GEMINI", "0")
    assert compiler._should_use_decision_model("auto", None) is True

    # Concurrent threads compiling distinct checklists do not clobber each other's _last_compiled
    c_other = cyclic.model_copy(update={"name": "Other Template"})
    results: dict[str, str] = {}

    def _worker(tag: str, tpl: Checklist) -> None:
        compiler.compile(tpl, checklist_id=tag)
        results[tag] = compiler._last_compiled.checklist_id if compiler._last_compiled else ""

    t1 = threading.Thread(target=_worker, args=("tpl-one", cyclic))
    t2 = threading.Thread(target=_worker, args=("tpl-two", c_other))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert results == {"tpl-one": "tpl-one", "tpl-two": "tpl-two"}


# ---------------------------------------------------------------------------
# 13. VisitStore: safe visit_id regex, delete_visit, and unredacted WAL recovery
# ---------------------------------------------------------------------------


def _make_store_view(visit_id: str, street_address: str, text_value: str) -> ChecklistYView:
    intake = D1Intake(
        postal_code="86150",
        construction_year=1972,
        project_scope=[ProjectScope.PV],
        building_type=BuildingType.SFH,
        street_address=street_address,
        city="Augsburg",
    )
    return ChecklistYView(
        visit_id=visit_id,
        checklist_id=intake.checklist_id,
        visit_revision=1,
        intake=intake,
        blocks=[
            BlockView(
                block_index=0,
                name="PV",
                segments=[
                    SegmentView(
                        segment_index=0,
                        name="Main",
                        items=[
                            ItemView(
                                item_id="item-1",
                                item_type="Freetext",
                                title="Notes",
                                status=FieldStatus.FILLED,
                                text_value=text_value,
                            )
                        ],
                    )
                ],
            )
        ],
        summary=VisitSummaryView(
            visit_id=visit_id,
            checklist_id=intake.checklist_id,
            postal_code=intake.postal_code,
            city=intake.city,
            era_bucket=EraBucket.ERA_1969_1978,
            project_scope=intake.project_scope,
            building_type=intake.building_type,
        ),
    )


def test_visit_store_safe_id_delete_visit_and_wal_preserves_unredacted_snapshot(
    tmp_path: Path,
) -> None:
    # Leading punctuation rejected by unified _SAFE_VISIT_ID_RE
    for bad in ("-leading-dash", "_leading_underscore", "../escape", "a/b"):
        with pytest.raises(ValueError):
            validate_visit_id(bad)

    base = tmp_path / "visits"
    store = VisitStore(base, fsync=False)
    v1 = store.create_visit(
        _make_store_view("visit-del-1", "Lindenweg 12", "initial"),
        idempotency_key="create-del-1",
    )
    assert store.has_visit("visit-del-1")
    assert (base / "visit-del-1").is_dir()

    # Delete removes both disk directory and in-memory state + idempotency key
    assert store.delete_visit("visit-del-1") is True
    assert store.delete_visit("visit-del-1") is False
    assert not store.has_visit("visit-del-1")
    # VisitStore removes only its own files; the orchestrator owns the visit directory.
    assert not any((base / "visit-del-1").glob("*"))

    # Can recreate cleanly with the same visit_id and idempotency_key after deletion
    recreated = store.create_visit(v1, idempotency_key="create-del-1")
    assert recreated.visit_id == "visit-del-1"

    # WAL recovery: newer redacted events.jsonl MUST NOT overwrite unredacted snapshot.json PII
    v_wal = store.create_visit(_make_store_view("visit-wal-1", "Eichenallee 77", "rev1"))
    stale_unredacted = (base / "visit-wal-1" / "snapshot.json").read_text(encoding="utf-8")
    v_wal.blocks[0].segments[0].items[0].text_value = "rev2-updated"
    store.save_snapshot(v_wal, event_type="item_patched")

    # Simulate crash window: snapshot.json stayed at rev 1 (unredacted), events.jsonl reached rev 2 (redacted)
    (base / "visit-wal-1" / "snapshot.json").write_text(stale_unredacted, encoding="utf-8")

    recovered_store = VisitStore(base, fsync=False)
    recovered = recovered_store.get_visit("visit-wal-1")
    assert recovered is not None
    assert recovered.visit_revision == 2
    assert recovered.blocks[0].segments[0].items[0].text_value == "rev2-updated"
    assert recovered.intake.street_address == "Eichenallee 77"
