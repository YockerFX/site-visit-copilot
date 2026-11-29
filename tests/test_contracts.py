"""Round-trip, schema fidelity, and UUID mapping integrity tests for Frozen v1.0 contracts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.contracts import (
    ApiErrorResponse,
    AudioOwner,
    BlockView,
    BuildingType,
    CanonicalFactView,
    ChatMessagePayload,
    Checklist,
    ChecklistYView,
    CompiledDecisionBatch,
    CompiledDecisionQuestion,
    ConditionalAction,
    ConflictCard,
    CopilotFeedView,
    CopilotNextAction,
    D1Intake,
    D2EventEnvelope,
    D3InsightCard,
    D3InsightTier,
    EraBucket,
    EvalVisitManifest,
    ExpectedChecklistFixture,
    ExpectedFlagAssertion,
    ExpectedFlagsFixture,
    ExpectedItemAssertion,
    FieldStatus,
    FlagPatchRequest,
    FlagView,
    FlywheelProvenance,
    GoldCalibrationFact,
    GoldCalibrationFixture,
    ItemOrigin,
    ItemPatchRequest,
    ItemView,
    PartFilledCondition,
    PartStateView,
    PhotoCapturePayload,
    PhotoSlotCoverage,
    PipelineStageTrace,
    PostVisitAction,
    ProjectScope,
    ProvenanceBadge,
    ReonicCheckboxAnswer,
    ReonicCheckboxPartAnswer,
    ReonicFreetextAnswer,
    ReonicImageAnswer,
    ReonicImagePartAnswer,
    ReonicRadioAnswer,
    ReonicSignatureAnswer,
    ReonicStrictExport,
    ReviewReason,
    SegmentView,
    SSEEventPayload,
    SyncBatchRequest,
    SyncBatchResponse,
    SyncPackResponse,
    SyncState,
    TranscriptChunkPayload,
    TranscriptSegmentIn,
    VisionObservationPayload,
    VisitSummaryView,
    VoiceNotePayload,
    year_to_era_bucket,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
MAPPING_PATH = REPO_ROOT / "app" / "mappings" / "reonic_h360_offer_en.json"
REONIC_EXAMPLE_PATH = (
    REPO_ROOT.parent / "data_reonic_big_hack" / "checklist.example.en.json"
)


@pytest.mark.parametrize(
    ("year", "expected"),
    [
        (1850, EraBucket.PRE_1919),
        (1918, EraBucket.PRE_1919),
        (1919, EraBucket.ERA_1919_1948),
        (1948, EraBucket.ERA_1919_1948),
        (1949, EraBucket.ERA_1949_1957),
        (1957, EraBucket.ERA_1949_1957),
        (1958, EraBucket.ERA_1958_1968),
        (1968, EraBucket.ERA_1958_1968),
        (1969, EraBucket.ERA_1969_1978),
        (1978, EraBucket.ERA_1969_1978),
        (1979, EraBucket.ERA_1979_1983),
        (1983, EraBucket.ERA_1979_1983),
        (1984, EraBucket.ERA_1984_1994),
        (1994, EraBucket.ERA_1984_1994),
        (1995, EraBucket.ERA_1995_2001),
        (2001, EraBucket.ERA_1995_2001),
        (2002, EraBucket.ERA_2002_2009),
        (2009, EraBucket.ERA_2002_2009),
        (2010, EraBucket.ERA_2010_PLUS),
        (2026, EraBucket.ERA_2010_PLUS),
    ],
)
def test_year_to_era_bucket_all_ten_buckets(year: int, expected: EraBucket) -> None:
    assert len(EraBucket) == 10
    assert year_to_era_bucket(year) == expected


def test_year_to_era_bucket_rejects_invalid_year() -> None:
    with pytest.raises(ValueError, match="out of supported range"):
        year_to_era_bucket(0)


def test_d1_intake_validation_and_dedup() -> None:
    intake = D1Intake(
        plz="01067",
        construction_year=1965,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP, ProjectScope.PV],
        building_type=BuildingType.SFH,
        hp_neighbour_distance_m=6.5,
    )
    assert intake.postal_code == "01067"
    assert intake.era_bucket == EraBucket.ERA_1958_1968
    assert intake.resolved_era_bucket == EraBucket.ERA_1958_1968
    assert intake.project_scope == [ProjectScope.PV, ProjectScope.HEAT_PUMP]

    era_only = D1Intake(
        postal_code="86150",
        era_bucket=EraBucket.ERA_2010_PLUS,
        project_scope=[ProjectScope.PV],
    )
    assert era_only.construction_year is None
    assert era_only.resolved_era_bucket == EraBucket.ERA_2010_PLUS

    with pytest.raises(ValidationError):
        D1Intake(postal_code="8615", construction_year=1990, project_scope=[ProjectScope.PV])

    with pytest.raises(ValidationError):
        D1Intake(postal_code="86150", project_scope=[ProjectScope.PV])

    with pytest.raises(ValidationError):
        D1Intake(
            postal_code="86150",
            construction_year=1965,
            era_bucket=EraBucket.ERA_2010_PLUS,
            project_scope=[ProjectScope.PV],
        )

    with pytest.raises(ValidationError):
        D1Intake(postal_code="86150", construction_year=1990, project_scope=[])


def test_compiled_decision_question_id_length_guard() -> None:
    ok_q = CompiledDecisionQuestion(
        q_id="q_" + "a" * 62,
        q_type="noul",
        instructions="Check open meter cabinet for ZAEHLERSCHRANK compliance.",
        criteria="Meter cabinet shows pre-1975 black Bakelite panel or missing SLS.",
        rule_code="VDE4100_CABINET",
        always_on_safety=True,
        target_item_ids=["9e18fc3f-02f8-4064-bc94-9179ee9393de"],
    )
    assert len(ok_q.q_id) == 64

    dict_q = CompiledDecisionQuestion(
        q_id="enwg14a_control_mode",
        q_type="choice",
        instructions="Classify control box connection visible in cabinet.",
        criteria={"eebus": "RJ45 / EEBUS gateway visible", "relay": "Ripple control relay visible"},
        rule_code="ENWG_14A",
    )
    assert isinstance(dict_q.criteria, dict)

    with pytest.raises(ValidationError):
        CompiledDecisionQuestion(
            q_id="q_" + "a" * 63,
            q_type="noul",
            instructions="Too long id",
            criteria="Criterion",
            rule_code="TRGS519",
        )


def test_ui_views_and_strict_export_round_trip() -> None:
    intake = D1Intake(
        postal_code="86150",
        construction_year=1972,
        project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
        city="Augsburg",
    )
    flywheel = FlywheelProvenance(
        alpha_prior=10.0,
        live_verified_count=1,
        posterior_before=0.75,
        posterior_after=0.773,
    )
    card = D3InsightCard(
        d3_fact_id="d3-86150-vde4100",
        tier=D3InsightTier.RISK_PRIOR,
        title="Legacy meter cabinet upgrade risk (VDE-AR-N 4100)",
        gitter_id_1km="CRS3035RES1000mN2812000E4389000",
        vnb_mastr_id="SNB935578300972",
        vnb_name="swa Netze GmbH",
        posterior=0.773,
        ci_lower_95=0.58,
        sample_n=11,
        prior_source="zensus_prior_bootstrap+live_verified_visit",
        compiled_decision_q_ids=["vde4100_sls_present"],
        cost_delta_eur_min=1800,
        cost_delta_eur_max=3500,
        delay_weeks_max=4,
        norm_ref="VDE-AR-N 4100",
        action_prompt="Photograph the open meter cabinet and verify SLS + APZ field.",
        linked_item_ids=["9e18fc3f-02f8-4064-bc94-9179ee9393de"],
        flywheel_provenance=flywheel,
    )
    batch = CompiledDecisionBatch(
        visit_id="vis-001",
        plz="86150",
        gitter_id_1km=card.gitter_id_1km,
        era_bucket=intake.resolved_era_bucket,
        vnb_mastr_id=card.vnb_mastr_id,
        vnb_name=card.vnb_name,
        silent_by_default=False,
        questions=[
            CompiledDecisionQuestion(
                q_id="vde4100_sls_present",
                q_type="noul",
                instructions="Inspect open meter cabinet.",
                criteria="SLS switch and surge protection are absent.",
                rule_code="VDE4100",
                always_on_safety=True,
                target_item_ids=["9e18fc3f-02f8-4064-bc94-9179ee9393de"],
            )
        ],
        insights=[card],
        server_elapsed_ms=2.4,
        engine_mode="cloud",
    )
    badge = ProvenanceBadge(
        source_type="transcript",
        source_id="transcript-3.json#24",
        label="Transcript seg 24",
        quote="My oil heating was put in at the end of 2005",
        time_seconds=142.5,
        speaker="Speaker 2",
        confidence=0.94,
    )
    fact = CanonicalFactView(
        fact_id="fact-meter-01",
        canonical_key="grid.meter_number",
        value="1EMH0012345678",
        normalized_value="1EMH0012345678",
        confidence=0.96,
        provenance=[badge],
        linked_item_ids=[
            "02312763-1094-45f4-89a8-7df62a843f2e",
            "8d990f28-3dc4-43fc-9476-e34b06c5bb4f",
        ],
    )
    item = ItemView(
        item_id="9e18fc3f-02f8-4064-bc94-9179ee9393de",
        item_type="Radio",
        title="Meter cabinet replacement",
        origin=ItemOrigin.REONIC_TEMPLATE,
        canonical_key="electrical.meter_cabinet_replacement",
        required=True,
        status=FieldStatus.NEEDS_HUMAN,
        review_reasons=[ReviewReason.D3_SUPPOSITION],
        parts=[
            PartStateView(
                part_id="b174a574-ffc1-40ec-9b8d-82e9fa590dd1",
                label="Yes",
                status=FieldStatus.MISSING,
            )
        ],
        d3_insight_ids=[card.d3_fact_id],
    )
    summary = VisitSummaryView(
        visit_id="vis-001",
        checklist_id="reonic_h360_offer_en",
        postal_code="86150",
        city="Augsburg",
        era_bucket=intake.resolved_era_bucket,
        project_scope=intake.project_scope,
        building_type=intake.building_type,
        vnb_name="swa Netze GmbH",
        total_items=76,
        filled_items=12,
        needs_human_items=3,
        missing_required_items=5,
        open_flags_count=1,
        post_visit_action=PostVisitAction.PLANNER_REVIEW,
    )
    flag = FlagView(
        flag_id="flag-001",
        visit_id="vis-001",
        reason=ReviewReason.HAZARD,
        severity="critical",
        title="Possible legacy cabinet non-compliance",
        detail="Verify SLS and APZ room before quoting.",
        item_id=item.item_id,
        d3_fact_id=card.d3_fact_id,
        rule_code="VDE4100",
        flywheel_provenance=flywheel,
    )
    view = ChecklistYView(
        visit_id="vis-001",
        checklist_id="reonic_h360_offer_en",
        intake=intake,
        blocks=[
            BlockView(
                block_index=0,
                name="PV",
                segments=[
                    SegmentView(
                        segment_index=3,
                        name="PV: Meter cabinet",
                        items=[item],
                    )
                ],
            )
        ],
        canonical_facts=[fact],
        flags=[flag],
        d3_insights=[card],
        compiled_batch=batch,
        pipeline_traces=[
            PipelineStageTrace(stage="d3_compile", elapsed_ms=2.4, model_used="clickhouse")
        ],
        summary=summary,
    )
    restored = ChecklistYView.model_validate_json(view.model_dump_json())
    assert restored.visit_id == "vis-001"
    assert restored.d3_insights[0].flywheel_provenance is not None
    assert restored.d3_insights[0].flywheel_provenance.posterior_after == 0.773

    patch = ItemPatchRequest(
        expected_item_revision=1,
        actor="consultant",
        action="set_value",
        selected_part_id="b174a574-ffc1-40ec-9b8d-82e9fa590dd1",
    )
    assert ItemPatchRequest.model_validate(patch.model_dump()) == patch

    flag_patch = FlagPatchRequest(status="confirmed", actor="consultant", resolution_note="Confirmed")
    assert FlagPatchRequest.model_validate(flag_patch.model_dump()) == flag_patch

    sse = SSEEventPayload(
        event_type="d3_update",
        visit_id="vis-001",
        visit_revision=2,
        d3_insights=[card],
        flywheel_provenance=flywheel,
    )
    assert SSEEventPayload.model_validate_json(sse.model_dump_json()).event_type == "d3_update"

    err = ApiErrorResponse(error_code="REVISION_CONFLICT", message="Stale item_revision")
    assert ApiErrorResponse.model_validate(err.model_dump()).error_code == "REVISION_CONFLICT"

    export = ReonicStrictExport(
        checklistType="h360Offer",
        answers={
            "6c27d96c-a094-4a04-a792-66b929c22029": ReonicRadioAnswer(
                selectedPartId="7c0e8c64-0a1e-4bd0-8cd9-d630a13a38e8"
            ),
            "02312763-1094-45f4-89a8-7df62a843f2e": ReonicFreetextAnswer(text="1EMH0012345678"),
            "148134d0-069e-402e-8098-3799af32c279": ReonicCheckboxAnswer(
                parts={
                    "9fa05e6f-ab61-4f8f-9e70-1aede7b1439a": ReonicCheckboxPartAnswer(checked=True)
                }
            ),
            "9b1143a1-f60c-4c6a-8344-c20a9f6817ee": ReonicImageAnswer(
                parts={
                    "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5": ReonicImagePartAnswer(
                        attachmentIds=["photo-001"]
                    )
                }
            ),
            "68c09b71-848e-4ce9-aa6e-0ef8574accba": ReonicSignatureAnswer(
                signed=True, signerName="Max Mustermann"
            ),
        },
    )
    assert ReonicStrictExport.model_validate_json(export.model_dump_json()) == export
    with pytest.raises(ValidationError):
        ReonicStrictExport.model_validate({"checklistType": "h360Offer", "d3_insights": []})


def test_d2_ingest_and_alias_round_trip() -> None:
    seg_camel = TranscriptSegmentIn.model_validate(
        {"timeSeconds": 12.5, "speaker": "Speaker 1", "text": "We want PV and heat pump."}
    )
    seg_snake = TranscriptSegmentIn.model_validate(
        {"time_seconds": 18.0, "speaker": "Speaker 2", "text": "Built in 1972."}
    )
    assert seg_camel.time_seconds == 12.5
    assert seg_snake.time_seconds == 18.0

    chunk = TranscriptChunkPayload.model_validate(
        {"meetingName": "First appointment", "segments": [seg_camel, seg_snake]}
    )
    assert chunk.meeting_name == "First appointment"

    env = D2EventEnvelope(
        event_id="evt-01",
        visit_id="vis-001",
        idempotency_key="idem-01",
        client_seq=1,
        sync_state=SyncState.CAPTURED_OFFLINE,
        event_kind="transcript_chunk",
        payload=chunk,
    )
    req = SyncBatchRequest(events=[env])
    assert SyncBatchRequest.model_validate_json(req.model_dump_json()).events[0].event_id == "evt-01"

    photo = PhotoCapturePayload(photo_id="p-1", filename="cabinet.heic", mime_type="image/heic", byte_size=123456)
    obs = VisionObservationPayload(
        photo_id="p-1",
        model_used="gemini-4-neon",
        detected_slot_part_ids=["fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5"],
        confidence=0.91,
    )
    vn = VoiceNotePayload(
        voice_note_id="vn-1",
        transcript_text="Customer says boiler was installed in 2005.",
        duration_seconds=8.4,
    )
    chat = ChatMessagePayload(message_id="msg-1", text="Door was locked on first pass.")
    assert (photo.photo_id, obs.photo_id, vn.voice_note_id, chat.message_id) == (
        "p-1",
        "p-1",
        "vn-1",
        "msg-1",
    )

    feed = CopilotFeedView(
        visit_id="vis-001",
        audio_owner=AudioOwner.SILENT_CARDS,
        next_actions=[
            CopilotNextAction(
                action_id="act-1",
                priority=1,
                kind="capture_photo",
                prompt="Photograph open meter cabinet",
                target_part_id="fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5",
            )
        ],
        conflicts=[
            ConflictCard(
                conflict_id="conf-1",
                canonical_key="building.is_listed_heritage",
                item_id="e38f2040-5ad2-462f-8bc6-6a44b1dc9762",
                title="Heritage listing conflict",
                existing_value="Yes",
                incoming_value="No",
                reason=ReviewReason.CONFLICT,
            )
        ],
        photo_coverage=[
            PhotoSlotCoverage(
                item_id="9b1143a1-f60c-4c6a-8344-c20a9f6817ee",
                part_id="fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5",
                slot_title="Open meter cabinet",
                required=True,
                captured_count=1,
                status=FieldStatus.FILLED,
            )
        ],
        completion_ratio=0.45,
    )
    resp = SyncBatchResponse(
        visit_id="vis-001",
        accepted_event_ids=["evt-01"],
        recomputed=True,
        copilot_feed=feed,
    )
    assert SyncBatchResponse.model_validate_json(resp.model_dump_json()).recomputed is True

    pack = SyncPackResponse(
        visit_id="vis-001",
        plz="86150",
        era_bucket=EraBucket.ERA_1969_1978,
        compiled_batch=CompiledDecisionBatch(
            visit_id="vis-001",
            plz="86150",
            era_bucket=EraBucket.ERA_1969_1978,
            server_elapsed_ms=1.8,
        ),
        photo_slots=feed.photo_coverage,
        estimated_bytes=2048,
    )
    assert SyncPackResponse.model_validate_json(pack.model_dump_json()).plz == "86150"


def test_eval_fixture_models_round_trip() -> None:
    manifest = EvalVisitManifest(
        case_id="augsburg_86150_1972",
        title="Augsburg 1972 SFH PV + HP",
        intake=D1Intake(
            postal_code="86150",
            construction_year=1972,
            project_scope=[ProjectScope.PV, ProjectScope.HEAT_PUMP],
        ),
        expected_vnb_name="swa Netze GmbH",
    )
    expected_checklist = ExpectedChecklistFixture(
        case_id=manifest.case_id,
        items=[
            ExpectedItemAssertion(
                item_id="9e18fc3f-02f8-4064-bc94-9179ee9393de",
                expected_status=FieldStatus.NEEDS_HUMAN,
                must_not_prefill=True,
            )
        ],
        expected_post_visit_action=PostVisitAction.PLANNER_REVIEW,
    )
    expected_flags = ExpectedFlagsFixture(
        case_id=manifest.case_id,
        flags=[
            ExpectedFlagAssertion(
                reason=ReviewReason.D3_SUPPOSITION,
                rule_code="VDE4100",
                min_severity="warning",
            )
        ],
        expected_d3_tiers=[D3InsightTier.RISK_PRIOR, D3InsightTier.VNB_TAB_PROFILE],
    )
    calibration = GoldCalibrationFixture(
        facts=[
            GoldCalibrationFact(
                fact_key="augsburg_meter_cabinet",
                case_id=manifest.case_id,
                item_id="9e18fc3f-02f8-4064-bc94-9179ee9393de",
                ground_truth_label="Yes",
                ground_truth_bool=True,
                rule_code="VDE4100",
                is_safety_critical=True,
            )
        ]
    )
    assert EvalVisitManifest.model_validate_json(manifest.model_dump_json()) == manifest
    assert (
        ExpectedChecklistFixture.model_validate_json(expected_checklist.model_dump_json())
        == expected_checklist
    )
    assert (
        ExpectedFlagsFixture.model_validate_json(expected_flags.model_dump_json())
        == expected_flags
    )
    assert (
        GoldCalibrationFixture.model_validate_json(calibration.model_dump_json()) == calibration
    )


def test_reonic_conditional_action_and_all_item_types() -> None:
    cond = ConditionalAction(
        action="show",
        condition=PartFilledCondition(
            filled=True,
            itemId="1de0a7b5-efbc-484b-8b99-b7894753754a",
            partId="1e25cf27-ece9-4fd2-9654-33b056c08c90",
        ),
    )
    assert cond.condition.type == "partFilled"
    assert ConditionalAction.model_validate(cond.model_dump()) == cond


def test_static_reonic_uuid_map_integrity() -> None:
    assert MAPPING_PATH.exists(), f"Missing static mapping: {MAPPING_PATH}"
    mapping = json.loads(MAPPING_PATH.read_text(encoding="utf-8"))

    assert mapping["checklist_id"] == "reonic_h360_offer_en"
    assert mapping["checklist_type"] == "h360Offer"
    assert mapping["stats"]["blocks"] == 4
    assert mapping["stats"]["segments"] == 9
    assert mapping["stats"]["total_items"] == 76
    assert mapping["stats"]["image_parts"] == 18
    assert mapping["stats"]["duplicate_canonical_keys"] == 8

    items_by_id = {entry["item_id"]: entry for entry in mapping["items"]}
    assert len(items_by_id) == 76
    assert len(mapping["image_slots"]) == 18
    assert len(mapping["duplicate_groups"]) == 8

    # Verify each of the 8 B2<->B3 duplicate groups pairs Block 2 and Block 3
    for ckey, grp in mapping["duplicate_groups"].items():
        assert len(grp["item_ids"]) == 2
        b2_id, b3_id = grp["item_ids"]
        assert items_by_id[b2_id]["block_index"] == 2
        assert items_by_id[b3_id]["block_index"] == 3
        assert items_by_id[b2_id]["canonical_key"] == ckey
        assert items_by_id[b3_id]["canonical_key"] == ckey

    # Distinctness guard 1: Apply for a meter? != Meters need merging? / Meter change needed?
    apply_key = items_by_id["3f99f655-a4fe-4fc8-87d0-411c9d5083c7"]["canonical_key"]
    merge_key = items_by_id["bbb6898c-dffd-44d9-8e06-a42e5643d9de"]["canonical_key"]
    change_key = items_by_id["c72e7218-9c14-4299-84a9-f85a80aee8dc"]["canonical_key"]
    assert len({apply_key, merge_key, change_key}) == 3

    # Distinctness guard 2: Meter cabinet number != Meter number
    cabinet_num_key = items_by_id["adf45a2f-3f33-4c4f-a737-c1ea25e40034"]["canonical_key"]
    meter_num_b2_key = items_by_id["02312763-1094-45f4-89a8-7df62a843f2e"]["canonical_key"]
    meter_num_b3_key = items_by_id["8d990f28-3dc4-43fc-9476-e34b06c5bb4f"]["canonical_key"]
    assert meter_num_b2_key == meter_num_b3_key
    assert cabinet_num_key != meter_num_b2_key


def test_real_reonic_example_checklist_parse_and_uuid_parity() -> None:
    if not REONIC_EXAMPLE_PATH.exists():
        pytest.skip("External Reonic challenge file not present in this environment")

    raw_bytes = REONIC_EXAMPLE_PATH.read_bytes()
    raw_json = json.loads(raw_bytes.decode("utf-8"))
    checklist = Checklist.model_validate(raw_json)

    assert checklist.type == "h360Offer"
    assert len(checklist.blocks) == 4
    segments = [seg for blk in checklist.blocks for seg in blk.segments]
    assert len(segments) == 9
    items = [it for seg in segments for it in seg.items]
    assert len(items) == 76

    image_parts = [p for it in items if it.type == "Image" for p in it.parts]
    assert len(image_parts) == 18

    # Exact SHA-256 and UUID parity with static reonic_h360_offer_en.json
    mapping = json.loads(MAPPING_PATH.read_text(encoding="utf-8"))
    assert mapping["template_sha256"] == hashlib.sha256(raw_bytes).hexdigest()
    assert [entry["item_id"] for entry in mapping["items"]] == [it.id for it in items]
    assert [slot["part_id"] for slot in mapping["image_slots"]] == [p.id for p in image_parts]

    # Round-trip serialization preserves exact structure
    dumped = checklist.model_dump(exclude_none=True)
    assert Checklist.model_validate(dumped) == checklist
