"""<5 ms ClickHouse D3 pre-visit risk engine and CompiledDecisionBatch builder."""

from __future__ import annotations

import json
import math
import re
import time
from typing import Any, Protocol

from app.contracts.common import (
    D3InsightTier,
    EraBucket,
    ProjectScope,
    year_to_era_bucket,
)
from app.contracts.ui_views import (
    CompiledDecisionBatch,
    CompiledDecisionQuestion,
    D1Intake,
    D3InsightCard,
    FlywheelProvenance,
)
from app.pipeline.checklist_compiler import ChecklistCompiler, CompiledChecklist

_Q_ID_SANITIZE_RE = re.compile(r"[^a-zA-Z0-9_.-]+")

# Conservative winter full-load A-7/W35 outdoor-unit sound power (dB(A)) used when
# no specific quiet archetype has been selected yet during pre-visit TA Laerm screening.
DEFAULT_UNMITIGATED_LWA_NIGHT_DB = 59.0
DEFAULT_WA_NIGHT_LIMIT_DB = 40.0
TA_LAERM_WARNING_MARGIN_DB = 3.0

# Short-code aliases accepted by confirm_flag_and_update_flywheel() in addition to exact rule codes.
_RULE_CODE_ALIASES: dict[str, str] = {
    "VDE4100": "VDE4100-APZ-RFZ",
    "TRGS519": "TRGS519-CORRUGATED",
    "R290": "DIN378-R290-SCHUTZBEREICH",
    "ENWG14A": "ENWG14A-CONTROLLABLE",
    "TA_LAERM": "TALAERM-WA-40DB",
    "TALAERM": "TALAERM-WA-40DB",
}

_PLACEMENT_K0_DB: dict[str, float] = {
    "free": 3.0,
    "free_field": 3.0,
    "wall": 6.0,
    "single_wall": 6.0,
    "corner": 9.0,
}

_SEVERITY_WEIGHT: dict[str, float] = {
    "critical": 1.4,
    "high": 1.35,
    "warning": 1.15,
    "medium": 1.15,
    "info": 1.0,
    "low": 1.0,
}

# Bridge between statutory rule target_canonical_keys in ClickHouse and
# verified canonical keys in app/mappings/reonic_h360_offer_en.json.
_CANONICAL_KEY_BRIDGE: dict[str, tuple[str, ...]] = {
    "roof.asbestos_suspect": ("pv.roof_surfaces_photos", "pv.roof_tile_photo"),
    "roof.covering_material": ("pv.roof_surfaces_photos",),
    "roof.tile_type": ("pv.roof_tile_type", "pv.roof_tile_photo"),
    "meter_cabinet.replacement_needed": ("electrical.meter_cabinet_replacement",),
    "meter_cabinet.board_type": ("electrical.meter_cabinet_open_photo",),
    "meter_cabinet.sls_present": ("electrical.meter_cabinet_open_photo",),
    "meter_cabinet.photo_open_verified": ("electrical.meter_cabinet_open_photo",),
    "meter_cabinet.apz_status": ("electrical.meter_cabinet_open_photo",),
    "meter_cabinet.free_slots": ("electrical.meter_cabinet_open_photo",),
    "electrical.earthing_upgrade_needed": ("electrical.meter_cabinet_open_photo",),
    "electrical.hak_fuse_amps": ("pv_grid.service_connection_box_photo",),
    "electrical.hak_photo_legible": ("pv_grid.service_connection_box_photo",),
    "grid.meter_change_needed": ("pv_grid.meter_change_needed",),
    "grid.meter_type": ("grid.meter_180_photo",),
    "grid.enwg14a_module": ("grid.enwg_14a_module",),
    "hp.distance_to_neighbour": ("hp.neighbour_distance_bucket",),
    "hp.outdoor_acoustic_risk": ("hp.outdoor_unit_location_photo",),
    "hp.outdoor_location_notes": ("hp.outdoor_area_notes",),
    "hp.outdoor_reflection_geometry": ("hp.outdoor_unit_location_photo",),
    "hp.r290_safety_zone_violation": ("hp.outdoor_unit_location_photo",),
    "hp.hot_water_supply_types": ("hp.hot_water_supply",),
    "hp.current_heating_fuel": ("hp.current_heating_photos",),
    "hp.current_heating_year": ("hp.current_heating_photos",),
    "building.scaffolding_feasible": ("pv.scaffolding_possible",),
    "building.scaffolding_notes": ("pv.scaffolding_area_photo",),
}


class D3StoreLike(Protocol):
    """Minimal protocol satisfied by ClickHouseStore and InMemorySeedFallback."""

    @property
    def engine_mode(self) -> str: ...

    def query_d3_context(
        self,
        plz: str,
        gitter_id_1km: str | None = None,
        era_bucket: str | None = None,
    ) -> dict[str, Any]: ...

    def record_flag_confirmation(
        self,
        visit_id: str,
        plz: str,
        era_bucket: str,
        rule_code: str,
        confirmed: bool,
    ) -> dict[str, Any]: ...


def latlon_to_gitter_id_1km(lat: float, lon: float) -> str:
    """Project WGS84/ETRS89 (lat, lon) to INSPIRE ETRS89-LAEA (EPSG:3035) 1 km grid ID.

    Pure stdlib math implementation (GRS80 ellipsoid, origin 52N 10E, FE=4321000, FN=3210000).
    """
    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
        raise ValueError(f"Coordinates out of range: lat={lat}, lon={lon}")
    a = 6378137.0
    f = 1.0 / 298.257222101
    e2 = 2.0 * f - f * f
    e = math.sqrt(e2)
    phi, lam = math.radians(lat), math.radians(lon)
    phi0, lam0 = math.radians(52.0), math.radians(10.0)

    def _q(p: float) -> float:
        s = math.sin(p)
        return (1.0 - e2) * (
            s / (1.0 - e2 * s * s)
            - (1.0 / (2.0 * e)) * math.log((1.0 - e * s) / (1.0 + e * s))
        )

    qp = _q(math.pi / 2.0)
    beta = math.asin(max(-1.0, min(1.0, _q(phi) / qp)))
    beta0 = math.asin(max(-1.0, min(1.0, _q(phi0) / qp)))
    rq = a * math.sqrt(qp / 2.0)
    d = (a * math.cos(phi0) / math.sqrt(1.0 - e2 * math.sin(phi0) ** 2)) / (rq * math.cos(beta0))
    denom = 1.0 + math.sin(beta0) * math.sin(beta) + math.cos(beta0) * math.cos(beta) * math.cos(lam - lam0)
    b = rq * math.sqrt(2.0 / max(denom, 1e-12))
    easting = 4321000.0 + (b * d) * math.cos(beta) * math.sin(lam - lam0)
    northing = 3210000.0 + (b / d) * (
        math.cos(beta0) * math.sin(beta) - math.sin(beta0) * math.cos(beta) * math.cos(lam - lam0)
    )
    return f"CRS3035RES1000mN{int(math.floor(northing / 1000.0) * 1000)}E{int(math.floor(easting / 1000.0) * 1000)}"


def compute_ta_laerm_margin(
    distance_m: float,
    lwa_night_db: float,
    placement: str = "free",
    area_limit_night_db: float = DEFAULT_WA_NIGHT_LIMIT_DB,
) -> dict[str, Any]:
    """Compute TA Laerm night immission margin via hemispherical propagation.

    L_r = L_WA - 10 * log10(4 * pi * r^2) + K_0
    where K_0 = 3.0 dB (free-standing hemisphere on reflective ground),
    +3.0 dB additional (6.0 dB total) for a reflective wall, and
    +6.0 dB additional (9.0 dB total) for a corner installation.
    """
    if distance_m <= 0.0:
        raise ValueError(f"distance_m must be > 0, got {distance_m}")
    key = placement.strip().lower()
    if key not in _PLACEMENT_K0_DB:
        raise ValueError(
            f"Unsupported placement {placement!r}; expected one of {sorted(_PLACEMENT_K0_DB)}"
        )
    k0_db = _PLACEMENT_K0_DB[key]
    divergence_db = 10.0 * math.log10(4.0 * math.pi * distance_m * distance_m)
    immission_db = lwa_night_db - divergence_db + k0_db
    margin_db = area_limit_night_db - immission_db
    return {
        "distance_m": round(distance_m, 2),
        "lwa_night_db": round(lwa_night_db, 2),
        "placement": key,
        "k0_db": k0_db,
        "geometric_divergence_db": round(divergence_db, 2),
        "immission_db": round(immission_db, 2),
        "area_limit_night_db": round(area_limit_night_db, 2),
        "margin_db": round(margin_db, 2),
        "compliant": margin_db >= 0.0,
        "warning": margin_db < TA_LAERM_WARNING_MARGIN_DB,
    }


def wilson_ci_lower(
    probability: float,
    sample_n: float,
    z: float = 1.959963984540054,
) -> float:
    """Compute the Wilson 95% score interval lower bound, clamped to [0.0, 1.0]."""
    if sample_n <= 0:
        return 0.0
    p = max(0.0, min(1.0, float(probability)))
    n = float(sample_n)
    z2 = z * z
    denom = 1.0 + z2 / n
    center = p + z2 / (2.0 * n)
    margin = z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)
    return round(max(0.0, min(1.0, (center - margin) / denom)), 4)


def _sanitize_q_id(raw_id: str) -> str:
    """Enforce gemini-decision-1 q_id constraint: non-empty ASCII, <= 64 characters."""
    cleaned = _Q_ID_SANITIZE_RE.sub("_", raw_id.strip()).strip("_")
    if not cleaned:
        cleaned = "d3_check"
    return cleaned[:64]


def _parse_decision_criteria(
    q_type: str,
    raw_criteria_json: str | list[str] | dict[str, Any] | None,
    fallback_instruction: str,
) -> str | list[str]:
    """Normalize ClickHouse rule criteria into CompiledDecisionQuestion.criteria.

    For choice questions, ensures a non-empty list of clean labels with an
    alphabetical-safe ``other`` catch-all option.
    """
    parsed: Any = raw_criteria_json
    if isinstance(raw_criteria_json, str) and raw_criteria_json.strip():
        try:
            parsed = json.loads(raw_criteria_json)
        except json.JSONDecodeError:
            parsed = raw_criteria_json.strip()

    if q_type == "choice":
        options: list[str] = []
        if isinstance(parsed, dict):
            raw_choices = parsed.get("choices")
            if isinstance(raw_choices, list):
                options = [str(opt).strip() for opt in raw_choices if str(opt).strip()]
            else:
                for key, desc in parsed.items():
                    label = str(key).strip()
                    if label:
                        options.append(f"{label}: {desc}" if desc else label)
        elif isinstance(parsed, list):
            options = [str(opt).strip() for opt in parsed if str(opt).strip()]
        elif isinstance(parsed, str) and parsed:
            options = [parsed]

        if not options:
            options = ["confirmed", "not_observed"]

        # Keep options sorted alphabetically with 'other' catch-all present for decision-1 stability.
        has_other = any(
            opt.lower() == "other" or opt.lower().startswith("other:")
            for opt in options
        )
        non_other = sorted(
            (
                opt
                for opt in options
                if not (opt.lower() == "other" or opt.lower().startswith("other:"))
            ),
            key=str.lower,
        )
        if has_other:
            other_entries = [
                opt
                for opt in options
                if opt.lower() == "other" or opt.lower().startswith("other:")
            ]
            return [*non_other, other_entries[0]]
        return [*non_other, "other"]

    if isinstance(parsed, dict):
        criterion = parsed.get("criterion")
        if isinstance(criterion, str) and criterion.strip():
            return criterion.strip()
        return "; ".join(f"{k}: {v}" for k, v in parsed.items()) or fallback_instruction
    if isinstance(parsed, list):
        return "; ".join(str(x) for x in parsed) or fallback_instruction
    if isinstance(parsed, str) and parsed.strip():
        return parsed.strip()
    return fallback_instruction


def _rule_matches_scope(rule_domain: str, scope: list[ProjectScope]) -> bool:
    """Return True if a statutory rule applies to the requested project_scope."""
    domain = rule_domain.strip().lower()
    scope_set = set(scope)
    if domain in {"electrical", "grid", "vnb", "building", "safety", "meter", "general"}:
        return True
    if domain in {"pv", "roof", "scaffold", "scaffolding", "solar"}:
        return ProjectScope.PV in scope_set or ProjectScope.BATTERY in scope_set
    if domain.startswith("hp") or domain in {
        "heat_pump",
        "acoustics",
        "heating",
        "refrigerant",
        "subsidy",
    }:
        return ProjectScope.HEAT_PUMP in scope_set
    return True


def _resolve_era_bucket(d1: D1Intake, ctx: dict[str, Any] | None = None) -> EraBucket:
    """Resolve canonical EraBucket from D1Intake or ClickHouse Zensus context."""
    if d1.era_bucket is not None:
        return d1.era_bucket
    if d1.construction_year is not None:
        return year_to_era_bucket(d1.construction_year)
    if ctx is not None:
        resolved = ctx.get("resolved_era_bucket") or ctx.get("zensus_cell", {}).get(
            "dominant_era_bucket"
        )
        if resolved:
            return EraBucket(str(resolved))
    return EraBucket.ERA_1969_1978


class D3Engine:
    """Compiles <5 ms ClickHouse regional/statutory context into a CompiledDecisionBatch."""

    def __init__(
        self,
        store: D3StoreLike,
        compiler: ChecklistCompiler | None = None,
        compiled_checklist: CompiledChecklist | None = None,
    ) -> None:
        self.store = store
        self.compiler = compiler or ChecklistCompiler()
        self.compiled_checklist = compiled_checklist

    def _linked_targets(
        self,
        canonical_keys: list[str],
    ) -> tuple[list[str], list[str]]:
        """Resolve canonical fact keys into Reonic item_ids and part_ids."""
        item_ids: list[str] = []
        part_ids: list[str] = []
        seen_items: set[str] = set()
        seen_parts: set[str] = set()
        for key in canonical_keys:
            expanded = (key, *_CANONICAL_KEY_BRIDGE.get(key, ()))
            for candidate in expanded:
                targets = self.compiler.project_canonical_fact(
                    candidate, compiled=self.compiled_checklist
                )
                for item_id, part_id in targets:
                    if item_id not in seen_items:
                        seen_items.add(item_id)
                        item_ids.append(item_id)
                    if part_id is not None and part_id not in seen_parts:
                        seen_parts.add(part_id)
                        part_ids.append(part_id)
        return item_ids, part_ids

    def _compile_question(
        self,
        rule: dict[str, Any],
        *,
        always_on_safety: bool,
    ) -> CompiledDecisionQuestion:
        rule_code = str(rule["rule_code"])
        raw_q_id = str(rule.get("decision_q_id") or f"d3_{rule_code.lower()}")
        q_id = _sanitize_q_id(raw_q_id)
        raw_q_type = str(rule.get("decision_q_type") or "noul").lower()
        q_type = raw_q_type if raw_q_type in {"noul", "choice", "score"} else "noul"
        instructions = str(
            rule.get("decision_q_instructions")
            or rule.get("action_prompt_en")
            or f"Verify positive visual evidence for {rule.get('title_en', rule_code)}."
        ).strip()
        criteria = _parse_decision_criteria(
            q_type,
            rule.get("decision_q_criteria_json"),
            instructions,
        )
        raw_keys = rule.get("target_canonical_keys") or []
        if isinstance(raw_keys, str):
            canonical_keys = [k.strip() for k in raw_keys.split(",") if k.strip()]
        else:
            canonical_keys = [str(k).strip() for k in raw_keys if str(k).strip()]
        target_item_ids, target_part_ids = self._linked_targets(canonical_keys)
        return CompiledDecisionQuestion(
            q_id=q_id,
            q_type=q_type,  # type: ignore[arg-type]
            instructions=instructions,
            criteria=criteria,
            rule_code=rule_code,
            always_on_safety=always_on_safety,
            target_item_ids=target_item_ids,
            target_part_ids=target_part_ids,
            canonical_key=canonical_keys[0] if canonical_keys else None,
        )

    def _build_rule_card(
        self,
        rule: dict[str, Any],
        tier: D3InsightTier,
        *,
        gitter_id_1km: str | None,
        vnb_mastr_id: str | None,
        vnb_name: str | None,
        compiled_q_ids: list[str],
    ) -> D3InsightCard:
        rule_code = str(rule["rule_code"])
        posterior = float(rule.get("posterior_prob", rule.get("prior_prob", 0.5)))
        prior_prob = float(rule.get("prior_prob", posterior))
        alpha_prior = float(rule.get("alpha_prior", 10.0))
        live_verified = int(rule.get("live_verified_count", 0))
        sample_n = max(1, round(alpha_prior) + live_verified)
        raw_keys = rule.get("target_canonical_keys") or []
        canonical_keys = (
            [k.strip() for k in raw_keys.split(",") if k.strip()]
            if isinstance(raw_keys, str)
            else [str(k).strip() for k in raw_keys if str(k).strip()]
        )
        linked_item_ids, _ = self._linked_targets(canonical_keys)
        provenance_label = str(rule.get("provenance_label") or "zensus_prior_bootstrap")
        cost_min = max(0, int(rule.get("cost_delta_eur_min", 0)))
        cost_max = max(cost_min, int(rule.get("cost_delta_eur_max", cost_min)))
        delay_weeks = max(0, int(rule.get("delay_weeks_max", 0)))

        return D3InsightCard(
            d3_fact_id=f"d3:{rule_code}",
            tier=tier,
            title=str(rule.get("title_en") or rule_code),
            gitter_id_1km=gitter_id_1km,
            vnb_mastr_id=vnb_mastr_id,
            vnb_name=vnb_name,
            posterior=round(max(0.0, min(1.0, posterior)), 4),
            ci_lower_95=wilson_ci_lower(posterior, sample_n),
            sample_n=sample_n,
            prior_source=provenance_label,
            compiled_decision_q_ids=compiled_q_ids,
            cost_delta_eur_min=cost_min,
            cost_delta_eur_max=cost_max,
            delay_weeks_max=delay_weeks,
            norm_ref=str(rule["norm_ref"]) if rule.get("norm_ref") else None,
            action_prompt=str(
                rule.get("action_prompt_en")
                or f"Verify {rule.get('title_en', rule_code)} on site."
            ),
            linked_item_ids=linked_item_ids,
            flywheel_provenance=FlywheelProvenance(
                alpha_prior=alpha_prior,
                live_verified_count=live_verified,
                posterior_before=round(max(0.0, min(1.0, prior_prob)), 4),
                posterior_after=round(max(0.0, min(1.0, posterior)), 4),
            ),
            status="active",
        )

    def _build_acoustic_card(
        self,
        d1: D1Intake,
        ctx: dict[str, Any],
        *,
        gitter_id_1km: str | None,
        vnb_mastr_id: str | None,
        vnb_name: str | None,
        acoustic_q_ids: list[str],
    ) -> tuple[D3InsightCard | None, CompiledDecisionQuestion | None]:
        if d1.hp_neighbour_distance_m is None:
            return None, None
        archetypes: list[dict[str, Any]] = list(ctx.get("hp_acoustic_archetypes") or [])
        selected_lwa = DEFAULT_UNMITIGATED_LWA_NIGHT_DB
        selected_label = f"standard winter reference ({DEFAULT_UNMITIGATED_LWA_NIGHT_DB:.0f} dB(A))"
        if d1.hp_archetype_id:
            for arch in archetypes:
                if str(arch.get("archetype_id")) == d1.hp_archetype_id:
                    selected_lwa = float(arch["lwa_night_db"])
                    selected_label = (
                        f"{arch['manufacturer']} {arch['model_name']} ({selected_lwa:.1f} dB(A))"
                    )
                    break

        ta = compute_ta_laerm_margin(
            distance_m=d1.hp_neighbour_distance_m,
            lwa_night_db=selected_lwa,
            placement=d1.hp_placement,
            area_limit_night_db=DEFAULT_WA_NIGHT_LIMIT_DB,
        )
        if ta["margin_db"] >= TA_LAERM_WARNING_MARGIN_DB:
            return None, None

        quiet_candidates = [
            f"{a['manufacturer']} {a['model_name']} ({float(a['lwa_night_db']):.0f} dB)"
            for a in sorted(archetypes, key=lambda row: float(row.get("lwa_night_db", 99.0)))[:2]
            if compute_ta_laerm_margin(
                distance_m=d1.hp_neighbour_distance_m,
                lwa_night_db=float(a["lwa_night_db"]),
                placement=d1.hp_placement,
                area_limit_night_db=DEFAULT_WA_NIGHT_LIMIT_DB,
            )["margin_db"]
            >= TA_LAERM_WARNING_MARGIN_DB
        ]
        recommendation = (
            f" Quiet archetypes passing at {d1.hp_neighbour_distance_m:.1f} m: {', '.join(quiet_candidates)}."
            if quiet_candidates
            else " Verify silent-mode derating or acoustic barrier."
        )

        linked_items, linked_parts = self._linked_targets(
            ["hp.neighbour_distance_bucket", "hp.outdoor_unit_location_photo"]
        )
        extra_question: CompiledDecisionQuestion | None = None
        q_ids = list(acoustic_q_ids)
        if not q_ids:
            extra_question = CompiledDecisionQuestion(
                q_id="d3_ta_laerm_reflective_surface",
                q_type="choice",
                instructions=(
                    "Identify reflective building walls or corner surfaces within 3 m "
                    "of the planned outdoor heat pump unit."
                ),
                criteria=[
                    "corner_two_walls",
                    "free_standing_open",
                    "single_facade_wall",
                    "other",
                ],
                rule_code="TALAERM-WA-40DB",
                always_on_safety=False,
                target_item_ids=linked_items,
                target_part_ids=linked_parts,
                canonical_key="hp.outdoor_unit_location_photo",
            )
            q_ids = [extra_question.q_id]

        risk_posterior = 0.92 if ta["margin_db"] < 0.0 else 0.78
        card = D3InsightCard(
            d3_fact_id="d3:TALAERM-WA-40DB",
            tier=D3InsightTier.ACOUSTIC_CHECK,
            title=(
                f"TA Laerm night acoustic margin {ta['margin_db']:+.1f} dB(A) "
                f"at {d1.hp_neighbour_distance_m:.1f} m"
            ),
            gitter_id_1km=gitter_id_1km,
            vnb_mastr_id=vnb_mastr_id,
            vnb_name=vnb_name,
            posterior=risk_posterior,
            ci_lower_95=wilson_ci_lower(risk_posterior, 20),
            sample_n=20,
            prior_source="ta_laerm_hemispherical_physics",
            compiled_decision_q_ids=q_ids,
            cost_delta_eur_min=600,
            cost_delta_eur_max=2800,
            delay_weeks_max=4,
            norm_ref="TA Laerm (WA 40 dB(A) night) / ISO 9613-2",
            action_prompt=(
                f"At {d1.hp_neighbour_distance_m:.1f} m ({d1.hp_placement}), "
                f"{selected_label} reaches {ta['immission_db']:.1f} dB(A) vs "
                f"{ta['area_limit_night_db']:.0f} dB(A) WA night limit "
                f"(margin {ta['margin_db']:+.1f} dB). Photograph outdoor surroundings "
                f"and neighbouring window distance.{recommendation}"
            ),
            linked_item_ids=linked_items,
            flywheel_provenance=None,
            status="active",
            acoustic_db_a_margin=float(ta["margin_db"]),
        )
        return card, extra_question

    def _build_vnb_card(
        self,
        ctx: dict[str, Any],
        *,
        gitter_id_1km: str | None,
        vnb_q_ids: list[str],
    ) -> D3InsightCard | None:
        vnb = ctx.get("vnb_tab_profile") or {}
        mastr = ctx.get("mastr_context") or {}
        vnb_mastr_id = vnb.get("vnb_mastr_id") or mastr.get("vnb_mastr_id")
        vnb_name = vnb.get("vnb_name") or mastr.get("vnb_name")
        if not vnb_name:
            return None

        preferred_box = str(vnb.get("preferred_control_box") or "EEBUS")
        apz_strictness = str(vnb.get("apz_strictness") or "strict")
        sls_amps = int(vnb.get("sls_default_amps") or 35)
        modul1_eur = float(vnb.get("modul1_discount_eur") or 140.0)
        tab_edition = str(vnb.get("tab_edition") or "TAB 2023")
        pv_count = int(mastr.get("pv_count") or 0)
        balcony_count = int(mastr.get("balcony_solar_count") or 0)
        linked_items, _ = self._linked_targets(
            ["grid.enwg_14a_module", "grid.control_box_connection", "pv_grid.existing_pv_system"]
        )
        return D3InsightCard(
            d3_fact_id=f"d3:VNB:{vnb_mastr_id or 'UNKNOWN'}",
            tier=D3InsightTier.VNB_TAB_PROFILE,
            title=f"VNB TAB profile: {vnb_name} ({preferred_box} / APZ {apz_strictness})",
            gitter_id_1km=gitter_id_1km,
            vnb_mastr_id=str(vnb_mastr_id) if vnb_mastr_id else None,
            vnb_name=str(vnb_name),
            posterior=0.95,
            ci_lower_95=wilson_ci_lower(0.95, max(10, pv_count)),
            sample_n=max(10, pv_count),
            prior_source=f"bnetza_mastr_{mastr.get('match_level', 'exact_5digit')}",
            compiled_decision_q_ids=vnb_q_ids,
            cost_delta_eur_min=0,
            cost_delta_eur_max=1200 if apz_strictness == "strict" else 600,
            delay_weeks_max=4 if apz_strictness == "strict" else 2,
            norm_ref=f"{vnb_name} {tab_edition} / §14a EnWG",
            action_prompt=(
                f"Grid operator {vnb_name} ({vnb_mastr_id or 'MaStR'}): verify control box "
                f"interface ({preferred_box}), SLS {sls_amps} A, APZ ({apz_strictness}), "
                f"and §14a EnWG Modul 1 (~EUR {modul1_eur:.0f}/yr). "
                f"Local PLZ MaStR density: {pv_count} PV, {balcony_count} balcony solar."
            ),
            linked_item_ids=linked_items,
            flywheel_provenance=None,
            status="active",
        )

    def analyze_pre_visit(
        self,
        visit_id: str,
        d1: D1Intake,
    ) -> CompiledDecisionBatch:
        """Execute <5 ms D3 lookup and compile dynamic gemini-decision-1 questions + insights."""
        t0 = time.perf_counter()
        requested_era = d1.era_bucket or (
            year_to_era_bucket(d1.construction_year)
            if d1.construction_year is not None
            else None
        )
        computed_gitter = (
            latlon_to_gitter_id_1km(d1.lat, d1.lon)
            if d1.lat is not None and d1.lon is not None
            else None
        )
        ctx = self.store.query_d3_context(
            plz=d1.postal_code,
            gitter_id_1km=computed_gitter,
            era_bucket=requested_era.value if requested_era is not None else None,
        )
        era_bucket = _resolve_era_bucket(d1, ctx)
        plz_info = ctx.get("plz_info") or {}
        zensus_cell = ctx.get("zensus_cell") or {}
        mastr = ctx.get("mastr_context") or {}
        vnb = ctx.get("vnb_tab_profile") or {}
        gitter_id_1km = (
            computed_gitter
            or zensus_cell.get("gitter_id_1km")
            or plz_info.get("gitter_id_1km")
        )
        vnb_mastr_id = vnb.get("vnb_mastr_id") or mastr.get("vnb_mastr_id")
        vnb_name = vnb.get("vnb_name") or mastr.get("vnb_name")

        # Silent-by-Default suppresses pre-visit clutter cards on modern builds ONLY;
        # always-on safety photo checks (prior_activation_threshold == 0.0) ALWAYS compile.
        share_2010_plus = float(zensus_cell.get("share_2010_plus") or 0.0)
        silent_by_default = (
            bool(ctx.get("silent_by_default", False))
            or share_2010_plus >= 0.70
            or era_bucket == EraBucket.ERA_2010_PLUS
        )

        rules: list[dict[str, Any]] = list(ctx.get("statutory_rules") or [])
        questions: list[CompiledDecisionQuestion] = []
        seen_q_ids: set[str] = set()
        rule_to_q_ids: dict[str, list[str]] = {}
        elevated_rules: list[dict[str, Any]] = []

        for rule in rules:
            threshold = float(rule.get("prior_activation_threshold", 0.0))
            posterior = float(rule.get("posterior_prob", rule.get("prior_prob", 0.0)))
            rule_code = str(rule["rule_code"])
            is_always_on = threshold <= 0.0

            if is_always_on:
                q = self._compile_question(rule, always_on_safety=True)
                if q.q_id not in seen_q_ids:
                    seen_q_ids.add(q.q_id)
                    questions.append(q)
                rule_to_q_ids.setdefault(rule_code, []).append(q.q_id)
                if not silent_by_default and posterior >= 0.15 and _rule_matches_scope(
                    str(rule.get("rule_domain", "general")), d1.project_scope
                ):
                    elevated_rules.append(rule)
                continue

            if silent_by_default:
                continue

            if not _rule_matches_scope(
                str(rule.get("rule_domain", "general")), d1.project_scope
            ):
                continue

            if posterior >= threshold:
                q = self._compile_question(rule, always_on_safety=False)
                if q.q_id not in seen_q_ids:
                    seen_q_ids.add(q.q_id)
                    questions.append(q)
                rule_to_q_ids.setdefault(rule_code, []).append(q.q_id)
                elevated_rules.append(rule)

        insights: list[D3InsightCard] = []
        if not silent_by_default:
            # 1. Acoustic check when neighbour distance is tight (margin < 3 dB).
            acoustic_q_ids = [
                q_id
                for code, q_ids in rule_to_q_ids.items()
                if code.startswith("TALAERM")
                for q_id in q_ids
            ]
            acoustic_card, extra_acoustic_q = self._build_acoustic_card(
                d1,
                ctx,
                gitter_id_1km=str(gitter_id_1km) if gitter_id_1km else None,
                vnb_mastr_id=str(vnb_mastr_id) if vnb_mastr_id else None,
                vnb_name=str(vnb_name) if vnb_name else None,
                acoustic_q_ids=acoustic_q_ids,
            )
            if extra_acoustic_q is not None and extra_acoustic_q.q_id not in seen_q_ids:
                seen_q_ids.add(extra_acoustic_q.q_id)
                questions.append(extra_acoustic_q)

            # 2. Pick top VDE4100 supposition card and top TRGS519 / structural risk card.
            def _rule_score(r: dict[str, Any]) -> float:
                sev = _SEVERITY_WEIGHT.get(str(r.get("severity", "warning")).lower(), 1.0)
                return float(r.get("posterior_prob", 0.0)) * sev

            vde_candidates = sorted(
                (r for r in elevated_rules if str(r["rule_code"]).startswith("VDE4100")),
                key=lambda r: (
                    1 if str(r["rule_code"]) == "VDE4100-APZ-RFZ" else 0,
                    _rule_score(r),
                ),
                reverse=True,
            )
            trgs_candidates = sorted(
                (r for r in elevated_rules if str(r["rule_code"]).startswith("TRGS519")),
                key=_rule_score,
                reverse=True,
            )
            other_candidates = sorted(
                (
                    r
                    for r in elevated_rules
                    if not str(r["rule_code"]).startswith(("VDE4100", "TRGS519", "TALAERM", "ENWG14A"))
                ),
                key=_rule_score,
                reverse=True,
            )

            if vde_candidates:
                top_vde = vde_candidates[0]
                vde_q_ids = [
                    q_id
                    for code, q_ids in rule_to_q_ids.items()
                    if code.startswith("VDE4100")
                    for q_id in q_ids
                ]
                insights.append(
                    self._build_rule_card(
                        top_vde,
                        D3InsightTier.SUPPOSITION_CHECK,
                        gitter_id_1km=str(gitter_id_1km) if gitter_id_1km else None,
                        vnb_mastr_id=str(vnb_mastr_id) if vnb_mastr_id else None,
                        vnb_name=str(vnb_name) if vnb_name else None,
                        compiled_q_ids=vde_q_ids,
                    )
                )

            if trgs_candidates:
                top_trgs = trgs_candidates[0]
                trgs_q_ids = [
                    q_id
                    for code, q_ids in rule_to_q_ids.items()
                    if code.startswith("TRGS519")
                    for q_id in q_ids
                ]
                insights.append(
                    self._build_rule_card(
                        top_trgs,
                        D3InsightTier.RISK_PRIOR,
                        gitter_id_1km=str(gitter_id_1km) if gitter_id_1km else None,
                        vnb_mastr_id=str(vnb_mastr_id) if vnb_mastr_id else None,
                        vnb_name=str(vnb_name) if vnb_name else None,
                        compiled_q_ids=trgs_q_ids,
                    )
                )
            elif other_candidates:
                top_other = other_candidates[0]
                insights.append(
                    self._build_rule_card(
                        top_other,
                        D3InsightTier.RISK_PRIOR,
                        gitter_id_1km=str(gitter_id_1km) if gitter_id_1km else None,
                        vnb_mastr_id=str(vnb_mastr_id) if vnb_mastr_id else None,
                        vnb_name=str(vnb_name) if vnb_name else None,
                        compiled_q_ids=rule_to_q_ids.get(str(top_other["rule_code"]), []),
                    )
                )

            if acoustic_card is not None:
                insights.append(acoustic_card)

            vnb_q_ids = [
                q_id
                for code, q_ids in rule_to_q_ids.items()
                if code.startswith(("ENWG14A", "EEG9"))
                for q_id in q_ids
            ]
            vnb_card = self._build_vnb_card(
                ctx,
                gitter_id_1km=str(gitter_id_1km) if gitter_id_1km else None,
                vnb_q_ids=vnb_q_ids,
            )
            if vnb_card is not None:
                insights.append(vnb_card)

            # Cap to max 4 ranked cards so UI remains focused and uncluttered.
            insights = insights[:4]

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return CompiledDecisionBatch(
            visit_id=visit_id,
            plz=d1.postal_code,
            gitter_id_1km=str(gitter_id_1km) if gitter_id_1km else None,
            era_bucket=era_bucket,
            vnb_mastr_id=str(vnb_mastr_id) if vnb_mastr_id else None,
            vnb_name=str(vnb_name) if vnb_name else None,
            silent_by_default=silent_by_default,
            questions=questions,
            insights=insights,
            server_elapsed_ms=elapsed_ms,
            engine_mode=str(ctx.get("engine_mode") or self.store.engine_mode),
        )

    def confirm_flag_and_update_flywheel(
        self,
        visit_id: str,
        plz: str,
        era_bucket: str | EraBucket,
        rule_code: str,
        confirmed: bool = True,
    ) -> FlywheelProvenance:
        """Persist a verified flag disposition to ClickHouse and return updated Empirical-Bayes bounds."""
        era_str = era_bucket.value if isinstance(era_bucket, EraBucket) else str(era_bucket)
        resolved_code = _RULE_CODE_ALIASES.get(rule_code.upper(), rule_code)
        res = self.store.record_flag_confirmation(
            visit_id=visit_id,
            plz=plz,
            era_bucket=era_str,
            rule_code=resolved_code,
            confirmed=confirmed,
        )
        return FlywheelProvenance(
            alpha_prior=float(res["alpha_prior"]),
            live_verified_count=int(res["live_verified_count"]),
            posterior_before=round(max(0.0, min(1.0, float(res["posterior_before"]))), 4),
            posterior_after=round(max(0.0, min(1.0, float(res["posterior_after"]))), 4),
        )
