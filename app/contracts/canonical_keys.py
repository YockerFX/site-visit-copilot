"""Single source of truth for canonical checklist fact keys and legacy alias normalization."""

from __future__ import annotations

from enum import StrEnum


class CanonicalKey(StrEnum):
    """All 47 verified fillable canonical fact keys from Reonic H360 offer checklists."""

    # Building & general site metadata (4)
    BUILDING_IS_LISTED_HERITAGE = "building.is_listed_heritage"
    BUILDING_MORE_INFO = "building.more_info"
    BUILDING_OWNERSHIP_STATUS = "building.ownership_status"
    BUILDING_PROPERTY_TYPE = "building.property_type"

    # Electrical & meter cabinet (3)
    ELECTRICAL_METER_CABINET_NUMBER = "electrical.meter_cabinet_number"
    ELECTRICAL_METER_CABINET_OPEN_PHOTO = "electrical.meter_cabinet_open_photo"
    ELECTRICAL_METER_CABINET_REPLACEMENT = "electrical.meter_cabinet_replacement"

    # Shared Grid / VNB registration (Block 2 & Block 3 duplicates) (8)
    GRID_CONTROL_BOX_CONNECTION = "grid.control_box_connection"
    GRID_CUSTOMER_DOB = "grid.customer_dob"
    GRID_ENWG_14A_MODULE = "grid.enwg_14a_module"
    GRID_METER_180_PHOTO = "grid.meter_180_photo"
    GRID_METER_LOCATION = "grid.meter_location"
    GRID_METER_NUMBER = "grid.meter_number"
    GRID_PHOTO_QUALITY_CHECK = "grid.photo_quality_check"
    GRID_POWER_OF_ATTORNEY_PHOTO = "grid.power_of_attorney_photo"

    # Heat pump planning, indoor & outdoor feasibility (13)
    HP_BOILER_ROOM_NOTES = "hp.boiler_room_notes"
    HP_CURRENT_HEATING_PHOTOS = "hp.current_heating_photos"
    HP_HAS_SOLAR_THERMAL = "hp.has_solar_thermal"
    HP_HOT_WATER_MORE_INFO = "hp.hot_water_more_info"
    HP_HOT_WATER_SUPPLY = "hp.hot_water_supply"
    HP_INDOOR_UNIT_LOCATION_PHOTO = "hp.indoor_unit_location_photo"
    HP_NARROWEST_PASSAGE_DIMENSIONS = "hp.narrowest_passage_dimensions"
    HP_NEIGHBOUR_DISTANCE_BUCKET = "hp.neighbour_distance_bucket"
    HP_OUTDOOR_AREA_NOTES = "hp.outdoor_area_notes"
    HP_OUTDOOR_UNIT_LOCATION_PHOTO = "hp.outdoor_unit_location_photo"
    HP_SOLAR_THERMAL_PHOTO = "hp.solar_thermal_photo"
    HP_WALL_PENETRATION_INSIDE_PHOTO = "hp.wall_penetration_inside_photo"
    HP_WALL_PENETRATION_OUTSIDE_PHOTO = "hp.wall_penetration_outside_photo"

    # Heat pump grid registration (1)
    HP_GRID_APPLY_FOR_METER = "hp_grid.apply_for_meter"

    # PV planning, roof & scaffolding (11)
    PV_COMPETING_OFFER_RECEIVED = "pv.competing_offer_received"
    PV_DESIRED_SIZE_KWP = "pv.desired_size_kwp"
    PV_OTHER_CUSTOMER_WISHES = "pv.other_customer_wishes"
    PV_ROOF_PITCH = "pv.roof_pitch"
    PV_ROOF_SURFACES_PHOTOS = "pv.roof_surfaces_photos"
    PV_ROOF_TILE_PHOTO = "pv.roof_tile_photo"
    PV_ROOF_TILE_TYPE = "pv.roof_tile_type"
    PV_SCAFFOLDING_AREA_PHOTO = "pv.scaffolding_area_photo"
    PV_SCAFFOLDING_POSSIBLE = "pv.scaffolding_possible"
    PV_SMART_ENERGY_MANAGEMENT = "pv.smart_energy_management"
    PV_TARGET_TIMELINE = "pv.target_timeline"

    # PV grid registration & metering (7)
    PV_GRID_EXISTING_PV_DETAILS = "pv_grid.existing_pv_details"
    PV_GRID_EXISTING_PV_SYSTEM = "pv_grid.existing_pv_system"
    PV_GRID_MERGED_METER_NUMBERS = "pv_grid.merged_meter_numbers"
    PV_GRID_METER_280_PHOTO = "pv_grid.meter_280_photo"
    PV_GRID_METER_CHANGE_NEEDED = "pv_grid.meter_change_needed"
    PV_GRID_METERS_NEED_MERGING = "pv_grid.meters_need_merging"
    PV_GRID_SERVICE_CONNECTION_BOX_PHOTO = "pv_grid.service_connection_box_photo"


ALL_CANONICAL_KEYS: frozenset[str] = frozenset(key.value for key in CanonicalKey)

# Concise bilingual-aware rubric descriptions used by ChecklistCompiler's decision mapper.
CANONICAL_KEY_DESCRIPTIONS: dict[CanonicalKey, str] = {
    CanonicalKey.BUILDING_IS_LISTED_HERITAGE: (
        "Listed heritage / historic monument protection status (Denkmalschutz)."
    ),
    CanonicalKey.BUILDING_MORE_INFO: (
        "General additional notes about the building or scaffolding."
    ),
    CanonicalKey.BUILDING_OWNERSHIP_STATUS: (
        "Homeowner / landlord / tenant ownership status (Eigentumsverhaeltnis)."
    ),
    CanonicalKey.BUILDING_PROPERTY_TYPE: (
        "Building or property type (SFH/EFH, MFH, semi-detached/DHH, commercial)."
    ),
    CanonicalKey.ELECTRICAL_METER_CABINET_NUMBER: (
        "Number or ID of the meter cabinet itself (Zaehlerschrank-Nummer, NOT electricity meter number)."
    ),
    CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO: (
        "Photo of the open electricity meter cabinet interior (offener Zaehlerschrank)."
    ),
    CanonicalKey.ELECTRICAL_METER_CABINET_REPLACEMENT: (
        "Whether meter cabinet replacement or upgrade is required (Zaehlerschranktausch / VDE 4100)."
    ),
    CanonicalKey.GRID_CONTROL_BOX_CONNECTION: (
        "VNB grid control box interface choice (EEBUS digital vs Relay contact / Steuerbox)."
    ),
    CanonicalKey.GRID_CUSTOMER_DOB: (
        "Customer date of birth for grid operator registration (Geburtsdatum)."
    ),
    CanonicalKey.GRID_ENWG_14A_MODULE: (
        "Selected section 14a EnWG controllable-load tariff module (Module 1 vs Module 2)."
    ),
    CanonicalKey.GRID_METER_180_PHOTO: (
        "Photo of electricity meter 1.8.0 register showing readable meter number and reading."
    ),
    CanonicalKey.GRID_METER_LOCATION: (
        "Physical room or location of the electricity meter (Zaehlerstandort)."
    ),
    CanonicalKey.GRID_METER_NUMBER: (
        "Electricity meter serial number (Zaehlernummer, NOT meter cabinet number)."
    ),
    CanonicalKey.GRID_PHOTO_QUALITY_CHECK: (
        "Checklist confirming photo clarity, brightness, no reflections, and multiple angles."
    ),
    CanonicalKey.GRID_POWER_OF_ATTORNEY_PHOTO: (
        "Photo or document of signed customer power of attorney (Vollmacht) for VNB registration."
    ),
    CanonicalKey.HP_BOILER_ROOM_NOTES: (
        "Additional notes about the boiler/utility room or indoor heat pump installation."
    ),
    CanonicalKey.HP_CURRENT_HEATING_PHOTOS: (
        "Photos of the existing heating generator and its nameplate (Bestandsheizung / Typenschild)."
    ),
    CanonicalKey.HP_HAS_SOLAR_THERMAL: (
        "Whether an existing solar thermal system is installed (Solarthermie vorhanden)."
    ),
    CanonicalKey.HP_HOT_WATER_MORE_INFO: (
        "Additional freetext notes about domestic hot water setup (Warmwasser Hinweise)."
    ),
    CanonicalKey.HP_HOT_WATER_SUPPLY: (
        "Current domestic hot water supply type (storage tank vs instantaneous heater / Warmwasser)."
    ),
    CanonicalKey.HP_INDOOR_UNIT_LOCATION_PHOTO: (
        "Photo of the planned indoor heat pump unit location (Aufstellort Inneneinheit)."
    ),
    CanonicalKey.HP_NARROWEST_PASSAGE_DIMENSIONS: (
        "Dimensions of the narrowest doorway, corridor, or cellar stairs for HP delivery (Engstelle)."
    ),
    CanonicalKey.HP_NEIGHBOUR_DISTANCE_BUCKET: (
        "Distance bucket from planned outdoor HP unit to nearest neighbour building/window (Nachbarabstand)."
    ),
    CanonicalKey.HP_OUTDOOR_AREA_NOTES: (
        "Additional notes on the outdoor heat pump placement area (Aussenbereich / Schutzbereich)."
    ),
    CanonicalKey.HP_OUTDOOR_UNIT_LOCATION_PHOTO: (
        "Photo of the planned outdoor heat pump unit location and surroundings (Aufstellort Ausseneinheit)."
    ),
    CanonicalKey.HP_SOLAR_THERMAL_PHOTO: (
        "Photo of the existing solar thermal system outside view (Foto Solarthermie)."
    ),
    CanonicalKey.HP_WALL_PENETRATION_INSIDE_PHOTO: (
        "Photo of the planned heat pump wall penetration from inside (Wanddurchbruch innen)."
    ),
    CanonicalKey.HP_WALL_PENETRATION_OUTSIDE_PHOTO: (
        "Photo of the planned heat pump wall penetration from outside (Wanddurchbruch aussen)."
    ),
    CanonicalKey.HP_GRID_APPLY_FOR_METER: (
        "Whether to apply for a dedicated new heat pump meter (Waermepumpenzaehler beantragen)."
    ),
    CanonicalKey.PV_COMPETING_OFFER_RECEIVED: (
        "Whether the customer already received a competing offer (Vergleichsangebot)."
    ),
    CanonicalKey.PV_DESIRED_SIZE_KWP: (
        "Desired PV system capacity in kWp (gewuenschte Anlagengroesse kWp)."
    ),
    CanonicalKey.PV_OTHER_CUSTOMER_WISHES: (
        "Other customer wishes or preferences for the PV system (sonstige Kundenwuensche)."
    ),
    CanonicalKey.PV_ROOF_PITCH: (
        "Roof pitch angle in degrees (Dachneigung)."
    ),
    CanonicalKey.PV_ROOF_SURFACES_PHOTOS: (
        "Photos of roof surfaces to cover and not to cover with PV modules (Dachflaechen)."
    ),
    CanonicalKey.PV_ROOF_TILE_PHOTO: (
        "Close-up photo of a single roof tile (Foto Dachziegel)."
    ),
    CanonicalKey.PV_ROOF_TILE_TYPE: (
        "Roof tile or roof covering type selection (Dachziegeltyp / Dacheindeckung)."
    ),
    CanonicalKey.PV_SCAFFOLDING_AREA_PHOTO: (
        "Photos of exterior scaffolding setup areas around the house (Gerueststellflaeche)."
    ),
    CanonicalKey.PV_SCAFFOLDING_POSSIBLE: (
        "Whether standard scaffolding can be erected around the building (Gerueststellung moeglich)."
    ),
    CanonicalKey.PV_SMART_ENERGY_MANAGEMENT: (
        "Whether the customer wants a smart home energy management system (HEMS / Energiemanagement)."
    ),
    CanonicalKey.PV_TARGET_TIMELINE: (
        "Desired project installation timeline (Umsetzungszeitraum)."
    ),
    CanonicalKey.PV_GRID_EXISTING_PV_DETAILS: (
        "Freetext details about an existing PV system on site (Details Bestandsanlage PV)."
    ),
    CanonicalKey.PV_GRID_EXISTING_PV_SYSTEM: (
        "Whether an existing PV system is already installed (Bestandsanlage PV vorhanden)."
    ),
    CanonicalKey.PV_GRID_MERGED_METER_NUMBERS: (
        "Freetext list of meter numbers to be merged (zusammenzulegende Zaehlernummern)."
    ),
    CanonicalKey.PV_GRID_METER_280_PHOTO: (
        "Photo of electricity meter 2.8.0 feed-in register (Zaehler 2.8.0)."
    ),
    CanonicalKey.PV_GRID_METER_CHANGE_NEEDED: (
        "Whether an electricity meter swap/change is required (Zaehlerwechsel erforderlich)."
    ),
    CanonicalKey.PV_GRID_METERS_NEED_MERGING: (
        "Whether multiple electricity meters should be merged (Zaehler zusammenlegen)."
    ),
    CanonicalKey.PV_GRID_SERVICE_CONNECTION_BOX_PHOTO: (
        "Photo of the main house service connection box / HAK (Hausanschlusskasten)."
    ),
}

# Normalization map from legacy ClickHouse statutory rule keys and common aliases
# onto one or more verified CanonicalKey targets.
CANONICAL_KEY_ALIASES: dict[str, tuple[CanonicalKey, ...]] = {
    "roof.asbestos_suspect": (
        CanonicalKey.PV_ROOF_SURFACES_PHOTOS,
        CanonicalKey.PV_ROOF_TILE_PHOTO,
    ),
    "roof.covering_material": (CanonicalKey.PV_ROOF_SURFACES_PHOTOS,),
    "roof.tile_type": (
        CanonicalKey.PV_ROOF_TILE_TYPE,
        CanonicalKey.PV_ROOF_TILE_PHOTO,
    ),
    "meter_cabinet.replacement_needed": (CanonicalKey.ELECTRICAL_METER_CABINET_REPLACEMENT,),
    "meter_cabinet.board_type": (CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO,),
    "meter_cabinet.sls_present": (CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO,),
    "meter_cabinet.photo_open_verified": (CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO,),
    "meter_cabinet.apz_status": (CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO,),
    "meter_cabinet.free_slots": (CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO,),
    "meter_cabinet.door_closed": (CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO,),
    "electrical.earthing_upgrade_needed": (CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO,),
    "electrical.meter_cabinet_door_closed": (CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO,),
    "electrical.meter_cabinet_open": (CanonicalKey.ELECTRICAL_METER_CABINET_OPEN_PHOTO,),
    "electrical.hak_fuse_amps": (CanonicalKey.PV_GRID_SERVICE_CONNECTION_BOX_PHOTO,),
    "electrical.hak_photo_legible": (CanonicalKey.PV_GRID_SERVICE_CONNECTION_BOX_PHOTO,),
    "grid.meter_change_needed": (CanonicalKey.PV_GRID_METER_CHANGE_NEEDED,),
    "grid.meter_type": (CanonicalKey.GRID_METER_180_PHOTO,),
    "grid.enwg14a_module": (CanonicalKey.GRID_ENWG_14A_MODULE,),
    "hp.distance_to_neighbour": (CanonicalKey.HP_NEIGHBOUR_DISTANCE_BUCKET,),
    "hp.outdoor_acoustic_risk": (CanonicalKey.HP_OUTDOOR_UNIT_LOCATION_PHOTO,),
    "hp.outdoor_location_notes": (CanonicalKey.HP_OUTDOOR_AREA_NOTES,),
    "hp.outdoor_reflection_geometry": (CanonicalKey.HP_OUTDOOR_UNIT_LOCATION_PHOTO,),
    "hp.r290_safety_zone_violation": (CanonicalKey.HP_OUTDOOR_UNIT_LOCATION_PHOTO,),
    "hp.hot_water_supply_types": (CanonicalKey.HP_HOT_WATER_SUPPLY,),
    "hp.current_heating_fuel": (CanonicalKey.HP_CURRENT_HEATING_PHOTOS,),
    "hp.current_heating_year": (CanonicalKey.HP_CURRENT_HEATING_PHOTOS,),
    "building.scaffolding_feasible": (CanonicalKey.PV_SCAFFOLDING_POSSIBLE,),
    "building.scaffolding_notes": (CanonicalKey.PV_SCAFFOLDING_AREA_PHOTO,),
    "building.listed": (CanonicalKey.BUILDING_IS_LISTED_HERITAGE,),
}


def is_canonical_key(key: str) -> bool:
    """Return True if ``key`` is a verified fillable CanonicalKey value."""
    return key.strip().lower() in ALL_CANONICAL_KEYS


def resolve_canonical_keys(raw_key: str) -> tuple[str, ...]:
    """Resolve a raw or legacy key into one or more verified canonical key strings.

    Returns an empty tuple for blank inputs. Unknown custom keys (e.g. ``slot.*``,
    ``display.*``, ``sig.*``, or unseen template slugs) are returned unchanged as a
    1-tuple so downstream projections remain non-destructive.
    """
    cleaned = raw_key.strip()
    if not cleaned:
        return ()
    lowered = cleaned.lower()
    if lowered in ALL_CANONICAL_KEYS:
        return (lowered,)
    alias_targets = CANONICAL_KEY_ALIASES.get(lowered)
    if alias_targets is not None:
        return tuple(target.value for target in alias_targets)
    return (cleaned,)


def normalize_canonical_key(raw_key: str) -> str:
    """Normalize a raw or legacy key to its primary verified canonical key string."""
    resolved = resolve_canonical_keys(raw_key)
    return resolved[0] if resolved else ""
