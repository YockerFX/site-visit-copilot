"""Tests for option-field normalization (no free-text fallback) in d2_ingest."""

from __future__ import annotations

import pytest

from app.contracts.d2_ingest import VisionObservationPayload
from app.pipeline.d2_ingest import D2Ingestor, normalize_value_for_key
from app.pipeline.facts import CanonicalFactStore


@pytest.mark.parametrize(
    ("canonical_key", "raw_value"),
    [
        ("pv.target_timeline", "vor dem Sommer"),
        ("pv.target_timeline", "sometime next spring"),
        ("building.ownership_status", "unklar"),
        ("building.property_type", "Schloss"),
        ("pv.roof_tile_type", "unbekannte Eindeckung"),
        ("pv.desired_size_kwp", "etwas größer"),
        ("hp.hot_water_supply", "unbekannt"),
        ("hp.hot_water_supply", ["unbekannt"]),
        ("hp.neighbour_distance_bucket", "weit weg"),
        ("grid.enwg_14a_module", "keine Angabe"),
        ("grid.control_box_connection", "Funk"),
        ("electrical.meter_cabinet_replacement", "vielleicht später"),
        ("electrical.meter_type", "altes Gerät"),
        ("heating.type", "unbekannte Heizung"),
        ("pv.smart_energy_management", "vielleicht"),
        ("building.is_listed_heritage", "unklar"),
    ],
)
def test_invalid_option_values_return_none(canonical_key: str, raw_value: object) -> None:
    assert normalize_value_for_key(canonical_key, raw_value) is None


@pytest.mark.parametrize(
    ("canonical_key", "raw_value", "expected"),
    [
        ("building.ownership_status", "Eigentümer", "Owner and primary residence"),
        ("building.ownership_status", "Eigentümerin, Hauptwohnsitz", "Owner and primary residence"),
        ("building.ownership_status", "nur Eigentümer", "Owner only"),
        ("building.ownership_status", "Vermieterin", "Owner only"),
        ("building.ownership_status", "Mieter", "Not the owner"),
        ("building.ownership_status", "nicht Eigentümer", "Not the owner"),
        ("heating.type", "Gastherme", "gas"),
        ("heating.type", "Gasheizung", "gas"),
        ("heating.type", "Ölheizung", "oil"),
        ("heating.type", "Wärmepumpe", "heat_pump"),
        ("pv.target_timeline", "so schnell wie möglich", "As soon as possible"),
        ("pv.target_timeline", "sofort", "As soon as possible"),
    ],
)
def test_german_option_mappings(canonical_key: str, raw_value: str, expected: str) -> None:
    assert normalize_value_for_key(canonical_key, raw_value) == expected


@pytest.mark.parametrize(
    ("canonical_key", "raw_value"),
    [
        ("pv.other_customer_wishes", "Wallbox in der Garage gewünscht"),
        ("hp.boiler_room_notes", "Niedrige Decke im Heizungsraum"),
        ("pv_grid.existing_pv_details", "Balkonkraftwerk 800 W auf Südseite"),
        ("grid.meter_number", "1ESY1161204937"),
        ("grid.meter_location", "Kellerflur links"),
    ],
)
def test_free_text_fields_unchanged(canonical_key: str, raw_value: str) -> None:
    assert normalize_value_for_key(canonical_key, raw_value) == raw_value


def test_vision_ingestion_skips_invalid_option_candidates() -> None:
    store = CanonicalFactStore()
    ingestor = D2Ingestor()
    obs = VisionObservationPayload(
        photo_id="p_invalid_enum",
        model_used="test-model",
        extracted_facts={
            "pv.target_timeline": "vor dem Sommer",
            "heating.type": "Gastherme",
            "grid.meter_number": "1ESY1161204937",
        },
        confidence=0.9,
    )

    touched = ingestor.ingest_vision_observation(obs, store)

    assert "pv.target_timeline" not in touched
    assert store.get_record("pv.target_timeline") is None
    assert store.get_value("heating.type") == "gas"
    assert store.get_value("grid.meter_number") == "1ESY1161204937"
