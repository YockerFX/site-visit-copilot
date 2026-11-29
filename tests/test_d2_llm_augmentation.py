"""Unit tests for D2 LLM augmentation hardening (#44)."""

from __future__ import annotations

import logging

import pytest

from app.contracts.d2_ingest import TranscriptSegmentIn
from app.pipeline import d2_ingest


def _make_segments() -> list[TranscriptSegmentIn]:
    long_wish = "Please include a wallbox charger in the garage " + ("details " * 40)
    return [
        TranscriptSegmentIn(
            segment_index=0,
            time_seconds=1.0,
            speaker="Homeowner",
            speaker_role="homeowner",
            text="Our roof has Frankfurt pan tiles from the renovation.",
        ),
        TranscriptSegmentIn(
            segment_index=1,
            time_seconds=5.0,
            speaker="Homeowner",
            speaker_role="homeowner",
            text="The building is definitely not listed heritage at all.",
        ),
        TranscriptSegmentIn(
            segment_index=2,
            time_seconds=10.0,
            speaker="Homeowner",
            speaker_role="homeowner",
            text=long_wish,
        ),
    ]


def test_llm_augmentation_allowlist_and_enum_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "facts": [
            {
                "canonical_key": "pv.roof_tile_type",
                "value": "frankfurt",
                "segment_index": 0,
                "quote": "Frankfurt pan tiles",
                "confidence": 0.95,
            },
            {
                "canonical_key": "hazard.asbestos_roof",
                "value": "Yes",
                "segment_index": 0,
                "quote": "Frankfurt pan tiles",
                "confidence": 0.9,
            },
            {
                "canonical_key": "building.is_listed_heritage",
                "value": "maybe_later",
                "segment_index": 1,
                "quote": "not listed heritage",
                "confidence": 0.9,
            },
            {
                "canonical_key": "pv.roof_tile_type",
                "value": "unknown_tile_material",
                "segment_index": 0,
                "quote": "Frankfurt pan tiles",
                "confidence": 0.9,
            },
        ]
    }
    monkeypatch.setattr(d2_ingest.gemini, "generate_json", lambda **_kwargs: payload)

    ingestor = d2_ingest.D2Ingestor()
    facts = ingestor._augment_with_llm(
        segments=_make_segments(),
        roles={"Homeowner": "homeowner"},
        source_type="transcript",
        source_id_prefix="t1",
        existing_keys=set(),
    )

    assert len(facts) == 1
    assert facts[0].canonical_key == "pv.roof_tile_type"
    assert facts[0].value == "Frankfurt pan tile"
    assert facts[0].segment_index == 0
    assert facts[0].confidence == 0.85


def test_llm_augmentation_quote_bounds_and_no_cross_segment_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    segments = _make_segments()
    long_text = segments[2].text
    payload = {
        "facts": [
            # Too-short quote (< 8 chars) -> dropped
            {
                "canonical_key": "pv.roof_tile_type",
                "value": "Frankfurt pan tile",
                "segment_index": 0,
                "quote": "tiles",
                "confidence": 0.8,
            },
            # Quote exists only in segment 1, cited as segment 0 -> dropped (no fallback)
            {
                "canonical_key": "building.is_listed_heritage",
                "value": "No",
                "segment_index": 0,
                "quote": "not listed heritage",
                "confidence": 0.8,
            },
            # segment_index out of window -> dropped
            {
                "canonical_key": "building.is_listed_heritage",
                "value": "No",
                "segment_index": 99,
                "quote": "not listed heritage",
                "confidence": 0.8,
            },
            # Overlong value and quote -> capped to 200 chars
            {
                "canonical_key": "pv.other_customer_wishes",
                "value": "W" * 260,
                "segment_index": 2,
                "quote": long_text,
                "confidence": 0.8,
            },
        ]
    }
    monkeypatch.setattr(d2_ingest.gemini, "generate_json", lambda **_kwargs: payload)

    ingestor = d2_ingest.D2Ingestor()
    facts = ingestor._augment_with_llm(
        segments=segments,
        roles={"Homeowner": "homeowner"},
        source_type="transcript",
        source_id_prefix="t2",
        existing_keys=set(),
    )

    assert len(facts) == 1
    assert facts[0].canonical_key == "pv.other_customer_wishes"
    assert facts[0].segment_index == 2
    assert len(facts[0].value) == 200
    assert len(facts[0].quote) == 200


def test_llm_augmentation_logs_only_exception_type(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def _boom(**_kwargs):
        raise ValueError("secret input_value=Example Homeowner +49 170 5550199")

    monkeypatch.setattr(d2_ingest.gemini, "generate_json", _boom)

    ingestor = d2_ingest.D2Ingestor()
    with caplog.at_level(logging.WARNING, logger="d2_ingest"):
        facts = ingestor._augment_with_llm(
            segments=_make_segments(),
            roles={"Homeowner": "homeowner"},
            source_type="transcript",
            source_id_prefix="t3",
            existing_keys=set(),
        )

    assert facts == []
    assert "ValueError" in caplog.text
    assert "Example Homeowner" not in caplog.text
    assert "5550199" not in caplog.text
