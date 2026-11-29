"""Tests for ChecklistCompiler, O(N) ConditionalAction DAG, and <5 ms D3Engine."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.adapters.clickhouse_store import ClickHouseStore
from app.adapters.clickhouse_store import (
    latlon_to_gitter_id_1km as store_latlon_to_gitter_id_1km,
)
from app.contracts.common import D3InsightTier, EraBucket, ProjectScope
from app.contracts.reonic_schema import Checklist
from app.contracts.ui_views import D1Intake
from app.pipeline.checklist_compiler import (
    ChecklistCompiler,
    evaluate_visibility,
)
from app.pipeline.d3_engine import (
    D3Engine,
    compute_ta_laerm_margin,
    latlon_to_gitter_id_1km,
    wilson_ci_lower,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
REONIC_EXAMPLE_CHECKLIST = (
    REPO_ROOT.parent / "data_reonic_big_hack" / "checklist.example.en.json"
)


def _make_engine() -> tuple[D3Engine, ClickHouseStore]:
    """Build a fresh isolated D3Engine backed by the offline fallback JSON store."""
    store = ClickHouseStore(force_mode="fallback_json")
    compiler = ChecklistCompiler()
    compiled = (
        compiler.compile_file(REONIC_EXAMPLE_CHECKLIST)
        if REONIC_EXAMPLE_CHECKLIST.is_file()
        else None
    )
    return D3Engine(store=store, compiler=compiler, compiled_checklist=compiled), store


def test_latlon_to_gitter_id_1km_matches_inspire_epsg3035() -> None:
    """Pure-Python ETRS89-LAEA projection matches Destatis Zensus 2022 1 km cells."""
    assert latlon_to_gitter_id_1km(52.0, 10.0) == "CRS3035RES1000mN3210000E4321000"
    for lat, lon, expected in [
        (48.3705, 10.8978, "CRS3035RES1000mN2806000E4387000"),  # 86150 Augsburg
        (48.3568, 10.9806, "CRS3035RES1000mN2805000E4393000"),  # 86316 Friedberg
        (52.5323, 13.3846, "CRS3035RES1000mN3274000E4550000"),  # 10115 Berlin
    ]:
        cell = latlon_to_gitter_id_1km(lat, lon)
        assert cell == expected
        assert cell == store_latlon_to_gitter_id_1km(lat, lon)

    with pytest.raises(ValueError):
        latlon_to_gitter_id_1km(95.0, 10.0)


def test_compute_ta_laerm_margin_hemispherical_physics() -> None:
    """TA Laerm margin adds +3 dB for wall and +6 dB for corner relative to free-standing."""
    free = compute_ta_laerm_margin(4.5, 59.0, placement="free", area_limit_night_db=40.0)
    wall = compute_ta_laerm_margin(4.5, 59.0, placement="wall", area_limit_night_db=40.0)
    corner = compute_ta_laerm_margin(4.5, 59.0, placement="corner", area_limit_night_db=40.0)

    assert pytest.approx(wall["immission_db"] - free["immission_db"], abs=0.05) == 3.0
    assert pytest.approx(corner["immission_db"] - free["immission_db"], abs=0.05) == 6.0
    assert free["warning"] is True
    assert corner["compliant"] is False

    far = compute_ta_laerm_margin(25.0, 59.0, placement="free_field", area_limit_night_db=40.0)
    assert far["compliant"] is True
    assert far["warning"] is False

    with pytest.raises(ValueError):
        compute_ta_laerm_margin(0.0, 54.0)


def test_wilson_ci_lower_bounds() -> None:
    """Wilson 95% lower bound stays in [0, p] and tightens as sample_n grows."""
    ci_10 = wilson_ci_lower(0.75, 10)
    ci_100 = wilson_ci_lower(0.75, 100)
    assert 0.0 < ci_10 < ci_100 < 0.75
    assert wilson_ci_lower(0.5, 0) == 0.0


def test_d3_86150_augsburg_1968_swa_netze_and_ta_laerm() -> None:
    """86150 Augsburg (1968) -> swa Netze, VDE4100 + TRGS519 + TA Laerm at 4.5 m, valid decision-1 Qs."""
    engine, _ = _make_engine()
    d1 = D1Intake(
        postal_code="86150",
        construction_year=1968,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
        hp_neighbour_distance_m=4.5,
        hp_placement="single_wall",
    )
    batch = engine.analyze_pre_visit("visit-augsburg-1968", d1)

    assert batch.plz == "86150"
    assert batch.era_bucket == EraBucket.ERA_1958_1968
    assert batch.vnb_name == "swa Netze"
    assert batch.vnb_mastr_id == "SNB935578300972"
    assert batch.gitter_id_1km == "CRS3035RES1000mN2806000E4387000"
    assert batch.silent_by_default is False
    assert 2 <= len(batch.insights) <= 4

    fact_ids = {card.d3_fact_id for card in batch.insights}
    tiers = {card.tier for card in batch.insights}
    assert any(fid.startswith("d3:VDE4100") for fid in fact_ids)
    assert any(fid.startswith("d3:TRGS519") for fid in fact_ids)
    assert D3InsightTier.ACOUSTIC_CHECK in tiers
    assert D3InsightTier.VNB_TAB_PROFILE in tiers

    acoustic_card = next(c for c in batch.insights if c.tier == D3InsightTier.ACOUSTIC_CHECK)
    assert acoustic_card.acoustic_db_a_margin is not None
    assert acoustic_card.acoustic_db_a_margin < 3.0
    assert acoustic_card.wa_margin_db == acoustic_card.acoustic_db_a_margin
    assert acoustic_card.wr_margin_db is not None
    assert acoustic_card.wr_margin_db == pytest.approx(acoustic_card.wa_margin_db - 5.0, abs=0.05)

    # Verify all compiled gemini-decision-1 questions respect q_id <= 64 and v1beta choice dict criteria.
    assert len(batch.questions) >= 6
    for q in batch.questions:
        assert 1 <= len(q.q_id) <= 64
        assert q.q_type in {"noul", "choice", "score"}
        wire = q.to_gemini_question_dict()
        assert wire["type"] == q.q_type
        if q.q_type == "choice":
            assert isinstance(q.criteria, dict)
            assert any(opt.lower() == "other" for opt in q.criteria)
            assert isinstance(wire["criteria"], dict)
            assert len(wire["criteria"]) >= 2

    # Every insight card has valid Wilson lower bound <= posterior and compiled_decision_q_ids.
    compiled_q_id_set = {q.q_id for q in batch.questions}
    for card in batch.insights:
        assert 0.0 <= card.ci_lower_95 <= card.posterior <= 1.0
        for q_id in card.compiled_decision_q_ids:
            assert q_id in compiled_q_id_set


def test_d3_86316_friedberg_2019_silent_by_default_keeps_always_on_safety() -> None:
    """86316 Friedberg (2019) -> LEW Verteilnetz (5-digit split), silent_by_default=True, safety Qs retained."""
    engine, _ = _make_engine()
    d1 = D1Intake(
        postal_code="86316",
        construction_year=2019,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
    )
    batch = engine.analyze_pre_visit("visit-friedberg-2019", d1)

    assert batch.plz == "86316"
    assert batch.era_bucket == EraBucket.ERA_2010_PLUS
    assert batch.vnb_name == "LEW Verteilnetz"
    assert batch.vnb_mastr_id == "SNB983952647849"
    assert batch.silent_by_default is True
    assert batch.insights == []

    # Safety photo checks (prior_activation_threshold == 0.0) MUST still be compiled!
    assert len(batch.questions) == 6
    assert all(q.always_on_safety for q in batch.questions)
    always_on_rules = {q.rule_code for q in batch.questions}
    assert "TRGS519-CORRUGATED" in always_on_rules
    assert "VDE4100-WOOD-BAKELITE" in always_on_rules
    assert "DIN378-R290-SCHUTZBEREICH" in always_on_rules


def test_d3_silent_by_default_triggered_by_zensus_share_2010_plus() -> None:
    """81829 Munich Messestadt Riem (share_2010_plus=0.78 >= 0.70) triggers silent_by_default."""
    engine, _ = _make_engine()
    d1 = D1Intake(
        postal_code="81829",
        construction_year=2008,
        project_scope=[ProjectScope.PV],
    )
    batch = engine.analyze_pre_visit("visit-munich-modern", d1)
    assert batch.vnb_name == "SWM Infrastruktur"
    assert batch.silent_by_default is True
    assert batch.insights == []
    # PV-only scope filters out HP-only R290 always-on safety rule -> 5 safety checks.
    assert len(batch.questions) == 5
    assert all(q.always_on_safety for q in batch.questions)
    assert "DIN378-R290-SCHUTZBEREICH" not in {q.rule_code for q in batch.questions}


def test_d3_10115_berlin_1974_stromnetz_berlin() -> None:
    """10115 Berlin (1974) -> Stromnetz Berlin with active pre-visit insights."""
    engine, _ = _make_engine()
    d1 = D1Intake(
        postal_code="10115",
        construction_year=1974,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
    )
    batch = engine.analyze_pre_visit("visit-berlin-1974", d1)

    assert batch.plz == "10115"
    assert batch.era_bucket == EraBucket.ERA_1969_1978
    assert batch.vnb_name == "Stromnetz Berlin"
    assert batch.vnb_mastr_id == "SNB902975852968"
    assert batch.silent_by_default is False
    assert 2 <= len(batch.insights) <= 4
    assert any(c.tier == D3InsightTier.VNB_TAB_PROFILE for c in batch.insights)


def test_d3_live_flywheel_confirmation_shifts_posterior_750_to_773() -> None:
    """Confirming VDE4100 on 86150 (1958_1968) shifts posterior 75.0% -> 77.3% (alpha=10.0)."""
    engine, _ = _make_engine()
    d1 = D1Intake(
        postal_code="86150",
        construction_year=1968,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
    )

    before_batch = engine.analyze_pre_visit("visit-flywheel-1", d1)
    vde_before = next(c for c in before_batch.insights if c.d3_fact_id == "d3:VDE4100-APZ-RFZ")
    assert vde_before.posterior == pytest.approx(0.750, abs=1e-4)

    prov = engine.confirm_flag_and_update_flywheel(
        visit_id="visit-flywheel-1",
        plz="86150",
        era_bucket=EraBucket.ERA_1958_1968,
        rule_code="VDE4100",
        confirmed=True,
    )
    assert prov.alpha_prior == pytest.approx(10.0)
    assert prov.live_verified_count == 1
    assert prov.posterior_before == pytest.approx(0.750, abs=1e-4)
    assert prov.posterior_after == pytest.approx(0.7727, abs=1e-4)
    assert round(prov.posterior_after * 100.0, 1) == 77.3

    after_batch = engine.analyze_pre_visit("visit-flywheel-2", d1)
    vde_after = next(c for c in after_batch.insights if c.d3_fact_id == "d3:VDE4100-APZ-RFZ")
    assert vde_after.posterior == pytest.approx(0.7727, abs=1e-4)
    assert vde_after.flywheel_provenance is not None
    assert vde_after.flywheel_provenance.live_verified_count == 1


def test_checklist_compiler_loads_real_reonic_example_and_8_duplicates() -> None:
    """ChecklistCompiler loads real checklist.example.en.json with 76 items, 18 ImageParts, 8 B2<->B3 dups."""
    if not REONIC_EXAMPLE_CHECKLIST.is_file():
        pytest.skip("Local data_reonic_big_hack/checklist.example.en.json not available")

    compiler = ChecklistCompiler()
    compiled = compiler.compile_file(REONIC_EXAMPLE_CHECKLIST)

    assert compiled.used_static_mapping is True
    assert compiled.total_items == 76
    assert compiled.image_slot_count == 18
    assert compiled.checkbox_item_count == 3
    assert compiled.signature_item_count == 7
    assert compiled.display_only_item_count == 14
    assert compiled.fillable_item_count == 55

    # Exact 8 Block 2 <-> Block 3 duplicate canonical keys.
    expected_duplicates = {
        "grid.customer_dob",
        "grid.enwg_14a_module",
        "grid.control_box_connection",
        "grid.meter_number",
        "grid.meter_location",
        "grid.meter_180_photo",
        "grid.power_of_attorney_photo",
        "grid.photo_quality_check",
    }
    assert set(compiled.duplicate_groups.keys()) == expected_duplicates
    for key in expected_duplicates:
        assert len(compiled.duplicate_groups[key]) == 2
        projected = compiled.project_canonical_fact(key)
        assert len(projected) == 2

    # Part-level projection fans out to both Block 2 & Block 3 option/slot UUIDs.
    enwg_mod1 = compiled.project_canonical_fact("grid.enwg_14a_module", part_label="Module 1")
    assert len(enwg_mod1) == 2
    assert all(part_id is not None for _, part_id in enwg_mod1)

    meter_180_slots = compiled.project_canonical_fact("slot.grid_meter_180")
    assert len(meter_180_slots) == 2
    assert all(part_id is not None for _, part_id in meter_180_slots)

    # Distinctness guards: 'Apply for a meter?' and 'Meter cabinet number' are NOT merged.
    assert len(compiled.project_canonical_fact("hp_grid.apply_for_meter")) == 1
    assert len(compiled.project_canonical_fact("electrical.meter_cabinet_number")) == 1
    assert (
        compiled.item_ids_for_canonical_key("electrical.meter_cabinet_number")
        != compiled.item_ids_for_canonical_key("grid.meter_number")
    )

    # Second compile from Pydantic model hits static mapping cleanly too.
    recompiled = compiler.compile(compiled.checklist)
    assert recompiled.used_static_mapping is True
    assert recompiled.total_items == 76


def test_conditional_action_dag_cascading_and_hidden_part_semantics() -> None:
    """O(N) ConditionalAction evaluator handles Block/Segment/Item show+hide, cascade, and hidden=False."""
    synthetic = Checklist.model_validate(
        {
            "name": "Synthetic Conditional Test",
            "type": "h360Offer",
            "blocks": [
                {
                    "name": "Block 0 - Triggers",
                    "textColor": "#ffffff",
                    "backgroundColor": "#111111",
                    "segments": [
                        {
                            "name": "Seg 0 - Primary",
                            "textColor": "#ffffff",
                            "backgroundColor": "#222222",
                            "items": [
                                {
                                    "id": "radio-has-pv",
                                    "type": "Radio",
                                    "title": "Existing PV?",
                                    "description": "",
                                    "required": True,
                                    "isDropdown": False,
                                    "parts": [
                                        {"id": "p-yes", "text": "Yes"},
                                        {"id": "p-no", "text": "No"},
                                    ],
                                },
                                {
                                    "id": "cb-details",
                                    "type": "Checkbox",
                                    "title": "PV Details",
                                    "description": "",
                                    "conditionalAction": {
                                        "action": "show",
                                        "condition": {
                                            "type": "partFilled",
                                            "filled": True,
                                            "itemId": "radio-has-pv",
                                            "partId": "p-yes",
                                        },
                                    },
                                    "parts": [
                                        {"id": "p-bat", "text": "Has battery", "required": False}
                                    ],
                                },
                                {
                                    "id": "ft-battery-spec",
                                    "type": "Freetext",
                                    "title": "Battery spec",
                                    "description": "",
                                    "required": False,
                                    "rows": 2,
                                    "isSingleLine": True,
                                    "conditionalAction": {
                                        "action": "show",
                                        "condition": {
                                            "type": "partFilled",
                                            "filled": True,
                                            "itemId": "cb-details",
                                            "partId": "p-bat",
                                        },
                                    },
                                },
                                {
                                    "id": "img-roof",
                                    "type": "Image",
                                    "title": "Roof photo",
                                    "description": "",
                                    "parts": [
                                        {
                                            "id": "p-roof-img",
                                            "title": "Roof",
                                            "description": "",
                                            "required": True,
                                            "maxAttachments": 5,
                                            "allowedAttachmentType": "Image",
                                        }
                                    ],
                                },
                                {
                                    "id": "ft-no-photo-reason",
                                    "type": "Freetext",
                                    "title": "Reason no roof photo",
                                    "description": "",
                                    "required": False,
                                    "rows": 2,
                                    "isSingleLine": True,
                                    "conditionalAction": {
                                        "action": "hide",
                                        "condition": {
                                            "type": "partFilled",
                                            "filled": True,
                                            "itemId": "img-roof",
                                            "partId": "p-roof-img",
                                        },
                                    },
                                },
                            ],
                        },
                        {
                            "name": "Seg 1 - Conditional Segment",
                            "textColor": "#ffffff",
                            "backgroundColor": "#333333",
                            "conditionalAction": {
                                "action": "show",
                                "condition": {
                                    "type": "partFilled",
                                    "filled": True,
                                    "itemId": "radio-has-pv",
                                    "partId": "p-yes",
                                },
                            },
                            "items": [
                                {
                                    "id": "ft-seg1-child",
                                    "type": "Freetext",
                                    "title": "Seg 1 child",
                                    "description": "",
                                    "required": True,
                                    "rows": 2,
                                    "isSingleLine": True,
                                }
                            ],
                        },
                    ],
                },
                {
                    "name": "Block 1 - Conditional Block",
                    "textColor": "#ffffff",
                    "backgroundColor": "#444444",
                    "conditionalAction": {
                        "action": "show",
                        "condition": {
                            "type": "partFilled",
                            "filled": True,
                            "itemId": "cb-details",
                            "partId": "p-bat",
                        },
                    },
                    "segments": [
                        {
                            "name": "Seg B1",
                            "textColor": "#ffffff",
                            "backgroundColor": "#555555",
                            "items": [
                                {
                                    "id": "ft-block1-child",
                                    "type": "Freetext",
                                    "title": "Block 1 child",
                                    "description": "",
                                    "required": False,
                                    "rows": 2,
                                    "isSingleLine": True,
                                }
                            ],
                        }
                    ],
                },
            ],
        }
    )

    # Case 1: radio-has-pv is NOT answered 'Yes', EVEN THOUGH (cb-details, p-bat) is in filled_parts.
    # Because cb-details is hidden, its parts MUST count as filled=False!
    vis_hidden_cascade = evaluate_visibility(
        synthetic,
        filled_parts={("cb-details", "p-bat")},
    )
    assert vis_hidden_cascade["radio-has-pv"] is True
    assert vis_hidden_cascade["cb-details"] is False
    assert vis_hidden_cascade["ft-battery-spec"] is False
    assert vis_hidden_cascade["ft-seg1-child"] is False
    assert vis_hidden_cascade["ft-block1-child"] is False
    assert vis_hidden_cascade["ft-no-photo-reason"] is True  # Image part not uploaded yet

    # Case 2: radio-has-pv='Yes', cb-details='Has battery', AND roof image uploaded.
    vis_all_open = evaluate_visibility(
        synthetic,
        filled_parts={
            ("radio-has-pv", "p-yes"),
            ("cb-details", "p-bat"),
            ("img-roof", "p-roof-img"),
        },
    )
    assert vis_all_open["cb-details"] is True
    assert vis_all_open["ft-battery-spec"] is True
    assert vis_all_open["ft-seg1-child"] is True
    assert vis_all_open["ft-block1-child"] is True
    assert vis_all_open["ft-no-photo-reason"] is False  # Hidden once image is uploaded

    # Also verify heuristic compilation + sha256 cache on this unseen template!
    compiler = ChecklistCompiler()
    compiled_1 = compiler.compile(synthetic)
    compiled_2 = compiler.compile(synthetic)
    assert compiled_1.used_static_mapping is False
    assert compiled_1 is compiled_2  # Cache hit by sha256
    assert compiled_1.total_items == 7
    assert compiled_1.image_slot_count == 1


def test_d3_street_twin_k_anonymity_requires_at_least_3_neighbors() -> None:
    """Street twin card is suppressed when neighbor_count < 3 and emitted when neighbor_count >= 3."""
    engine, _ = _make_engine()

    card_n2 = engine._build_street_twin_card(
        {
            "radius_m": 500,
            "era_bucket": "1958_1968",
            "neighbor_count": 2,
            "confirmed_rates": {"VDE4100-APZ-RFZ": 1.0},
            "common_roof_tile": "concrete_tile",
        },
        era_bucket=EraBucket.ERA_1958_1968,
        gitter_id_1km="CRS3035RES1000mN2806000E4387000",
        vnb_mastr_id="SNB935578300972",
        vnb_name="swa Netze",
    )
    assert card_n2 is None

    card_n3 = engine._build_street_twin_card(
        {
            "radius_m": 500,
            "era_bucket": "1958_1968",
            "neighbor_count": 3,
            "confirmed_rates": {"VDE4100-APZ-RFZ": 0.6667},
            "common_roof_tile": "concrete_tile",
        },
        era_bucket=EraBucket.ERA_1958_1968,
        gitter_id_1km="CRS3035RES1000mN2806000E4387000",
        vnb_mastr_id="SNB935578300972",
        vnb_name="swa Netze",
    )
    assert card_n3 is not None
    assert card_n3.d3_fact_id == "d3:STREET-TWIN-500M"
    assert card_n3.sample_n == 3


def test_d3_68159_mannheim_lookup_and_street_twins() -> None:
    """68159 Mannheim (1968) resolves to MVV Netze with active pre-visit risk cards and 4 street twins."""
    engine, _ = _make_engine()
    d1 = D1Intake(
        postal_code="68159",
        construction_year=1968,
        project_scope=[ProjectScope.PV, ProjectScope.BATTERY, ProjectScope.HEAT_PUMP],
    )
    batch = engine.analyze_pre_visit("visit-mannheim-1968", d1)
    assert batch.plz == "68159"
    assert batch.vnb_name == "MVV Netze"
    assert batch.silent_by_default is False
    assert len(batch.insights) >= 2
    assert batch.street_twin is not None
    assert batch.street_twin["neighbor_count"] == 4


def test_d3_explicit_1968_house_not_silenced_by_modern_zensus_neighborhood() -> None:
    """Explicit 1968 house in 81829 (share_2010_plus=0.78) must NOT be silenced by Zensus prior."""
    engine, _ = _make_engine()
    d1 = D1Intake(
        postal_code="81829",
        construction_year=1968,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
    )
    batch = engine.analyze_pre_visit("visit-munich-1968-infill", d1)
    assert batch.silent_by_default is False
    assert len(batch.insights) >= 2
    assert any(c.d3_fact_id.startswith("d3:VDE4100") for c in batch.insights)


def test_d3_r290_scope_filtering_and_opendoor_polarity_and_unknown_plz_99999() -> None:
    """R290 stays out of PV-only visits, OPENDOOR asks door-closed polarity, and 99999 is honest."""
    engine, _ = _make_engine()

    # 1. PV-only visit: R290 must not leak into compiled always-on safety questions.
    pv_batch = engine.analyze_pre_visit(
        "visit-pv-only-scope",
        D1Intake(
            postal_code="86150",
            construction_year=1968,
            project_scope=[ProjectScope.PV],
        ),
    )
    pv_rule_codes = {q.rule_code for q in pv_batch.questions}
    assert "DIN378-R290-SCHUTZBEREICH" not in pv_rule_codes
    assert "TRGS519-CORRUGATED" in pv_rule_codes

    # VDE4100-OPENDOOR polarity: yes/TRUE means door closed or interior obscured.
    open_door_q = next(q for q in pv_batch.questions if q.rule_code == "VDE4100-OPENDOOR")
    assert "closed" in open_door_q.instructions.lower()
    assert isinstance(open_door_q.criteria, dict)
    assert "closed" in open_door_q.criteria["true_description"].lower()

    # 2. Unknown PLZ 99999: honest Regional Default VNB (no fabricated 95% / ENERGIE Region).
    unknown_batch = engine.analyze_pre_visit(
        "visit-unknown-99999",
        D1Intake(
            postal_code="99999",
            construction_year=1968,
            project_scope=[ProjectScope.PV],
        ),
    )
    assert unknown_batch.vnb_name == "Regional Default VNB"
    vnb_card = next(
        c for c in unknown_batch.insights if c.tier == D3InsightTier.VNB_TAB_PROFILE
    )
    assert vnb_card.vnb_name == "Regional Default VNB"
    assert vnb_card.sample_n == 0
    assert vnb_card.posterior == pytest.approx(0.5)
    assert vnb_card.ci_lower_95 == 0.0
