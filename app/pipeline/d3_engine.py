"""<5 ms ClickHouse D3 pre-visit risk engine and CompiledDecisionBatch builder."""

from __future__ import annotations

import inspect
import json
import math
import re
import time
import unicodedata
from typing import Any, Protocol

from app.contracts.canonical_keys import (
    normalize_canonical_key,
    resolve_canonical_keys,
)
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

# Strict v1beta decisions.create question key regex: 1..64 ASCII [A-Za-z0-9_-] (no dots).
_Q_ID_SANITIZE_RE = re.compile(r"[^A-Za-z0-9_-]+")

# Conservative winter full-load A-7/W35 outdoor-unit sound power (dB(A)) used when
# no specific quiet archetype has been selected yet during pre-visit TA Laerm screening.
DEFAULT_UNMITIGATED_LWA_NIGHT_DB = 59.0
DEFAULT_WA_NIGHT_LIMIT_DB = 40.0
DEFAULT_WR_NIGHT_LIMIT_DB = 35.0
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

_OTHER_OPTION_DESC = "None of the above or cannot be determined from the evidence."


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
    """Compute dual-zone TA Laerm night immission margins (WA 40 dB & WR 35 dB).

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
    wa_margin_db = DEFAULT_WA_NIGHT_LIMIT_DB - immission_db
    wr_margin_db = DEFAULT_WR_NIGHT_LIMIT_DB - immission_db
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
        "wa_limit_night_db": round(DEFAULT_WA_NIGHT_LIMIT_DB, 2),
        "wr_limit_night_db": round(DEFAULT_WR_NIGHT_LIMIT_DB, 2),
        "wa_margin_db": round(wa_margin_db, 2),
        "wr_margin_db": round(wr_margin_db, 2),
        "wa_compliant": wa_margin_db >= 0.0,
        "wr_compliant": wr_margin_db >= 0.0,
        "wa_warning": wa_margin_db < TA_LAERM_WARNING_MARGIN_DB,
        "wr_warning": wr_margin_db < TA_LAERM_WARNING_MARGIN_DB,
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
    """Enforce gemini-decision-1 q_id constraint: 1..64 ASCII matching ^[A-Za-z0-9_-]+$."""
    cleaned = _Q_ID_SANITIZE_RE.sub("_", raw_id.strip()).strip("_")
    if not cleaned:
        cleaned = "d3_check"
    return cleaned[:64]


def _sanitize_choice_key(raw_key: str) -> str:
    """Sanitize a choice option key for v1beta decisions.create (1..128 chars, <=512 bytes)."""
    chars: list[str] = []
    for ch in raw_key:
        if unicodedata.category(ch) in ("Cc", "Cf"):
            continue
        chars.append(" " if ch.isspace() else ch)
    cleaned = " ".join("".join(chars).split()).strip()
    if len(cleaned) > 128:
        cleaned = cleaned[:128].strip()
    while len(cleaned.encode("utf-8")) > 512:
        cleaned = cleaned[:-1].strip()
    return cleaned


def _default_choice_description(option_key: str) -> str:
    """Build a concise human-readable description from a snake_case choice option key."""
    if option_key.lower() == "other":
        return _OTHER_OPTION_DESC
    readable = option_key.replace("_", " ").strip()
    return readable[:1].upper() + readable[1:] if readable else option_key


def _parse_decision_criteria(
    q_type: str,
    raw_criteria_json: str | list[str] | dict[str, Any] | None,
    fallback_instruction: str,
) -> str | list[str] | dict[str, str]:
    """Normalize ClickHouse rule criteria into v1beta-ready CompiledDecisionQuestion.criteria.

    - ``choice`` -> ``dict[str, str]`` sorted in UTF-8 byte order with ``"other"`` catch-all.
    - ``noul`` -> ``dict[str, str]`` (``{"true_description": ...}`` + optional ``false_description``).
    - ``score`` -> ``list[str]`` of >= 2 non-empty rubric levels.
    """
    parsed: Any = raw_criteria_json
    if isinstance(raw_criteria_json, str) and raw_criteria_json.strip():
        try:
            parsed = json.loads(raw_criteria_json)
        except json.JSONDecodeError:
            parsed = raw_criteria_json.strip()

    if q_type == "choice":
        option_map: dict[str, str] = {}
        if isinstance(parsed, dict):
            raw_choices = parsed.get("choices")
            if isinstance(raw_choices, list):
                for raw_opt in raw_choices:
                    text = str(raw_opt).strip()
                    if not text:
                        continue
                    if ":" in text:
                        raw_k, raw_d = text.split(":", 1)
                        opt_k = _sanitize_choice_key(raw_k)
                        opt_d = raw_d.strip() or _default_choice_description(opt_k)
                    else:
                        opt_k = _sanitize_choice_key(text)
                        opt_d = _default_choice_description(opt_k)
                    if opt_k:
                        option_map[opt_k] = opt_d
            elif isinstance(raw_choices, dict):
                for raw_k, raw_d in raw_choices.items():
                    opt_k = _sanitize_choice_key(str(raw_k))
                    if opt_k:
                        desc = str(raw_d).strip() if raw_d is not None else ""
                        option_map[opt_k] = desc or _default_choice_description(opt_k)
            else:
                for raw_k, raw_d in parsed.items():
                    opt_k = _sanitize_choice_key(str(raw_k))
                    if opt_k:
                        desc = str(raw_d).strip() if raw_d is not None else ""
                        option_map[opt_k] = desc or _default_choice_description(opt_k)
        elif isinstance(parsed, list):
            for raw_opt in parsed:
                text = str(raw_opt).strip()
                if not text:
                    continue
                if ":" in text:
                    raw_k, raw_d = text.split(":", 1)
                    opt_k = _sanitize_choice_key(raw_k)
                    opt_d = raw_d.strip() or _default_choice_description(opt_k)
                else:
                    opt_k = _sanitize_choice_key(text)
                    opt_d = _default_choice_description(opt_k)
                if opt_k:
                    option_map[opt_k] = opt_d
        elif isinstance(parsed, str) and parsed.strip():
            opt_k = _sanitize_choice_key(parsed)
            if opt_k:
                option_map[opt_k] = parsed.strip()

        if not option_map:
            option_map = {
                "confirmed": "Condition positively observed in the evidence.",
                "not_observed": "Condition not observed in the evidence.",
            }

        # Guarantee an explicit 'other' catch-all option for gemini-decision-1 calibration.
        has_other = any(k.lower() == "other" for k in option_map)
        if not has_other:
            option_map["other"] = _OTHER_OPTION_DESC

        sorted_keys = sorted(option_map.keys(), key=lambda k: k.encode("utf-8"))
        return {k: option_map[k] for k in sorted_keys[:255]}

    if q_type == "score":
        levels: list[str] = []
        if isinstance(parsed, list):
            levels = [str(item).strip() for item in parsed if str(item).strip()]
        elif isinstance(parsed, dict):
            raw_levels = parsed.get("levels") or parsed.get("criteria")
            if isinstance(raw_levels, list):
                levels = [str(item).strip() for item in raw_levels if str(item).strip()]
            else:
                levels = [
                    str(v).strip()
                    for _, v in sorted(parsed.items(), key=lambda kv: str(kv[0]))
                    if str(v).strip()
                ]
        elif isinstance(parsed, str) and parsed.strip():
            levels = ["Not met", parsed.strip()]
        if len(levels) == 1:
            levels = ["Not met", levels[0]]
        elif not levels:
            levels = ["Not observed", fallback_instruction.strip() or "Observed"]
        return levels[:255]

    # Noul (binary calibrated probability): emit clean positive NoulCriteria dict.
    true_desc = ""
    false_desc = ""
    if isinstance(parsed, dict):
        true_desc = str(
            parsed.get("true_description") or parsed.get("criterion") or ""
        ).strip()
        false_desc = str(parsed.get("false_description") or "").strip()
        if not true_desc:
            true_desc = "; ".join(f"{k}: {v}" for k, v in parsed.items() if v) or fallback_instruction
    elif isinstance(parsed, list):
        true_desc = "; ".join(str(x).strip() for x in parsed if str(x).strip()) or fallback_instruction
    elif isinstance(parsed, str) and parsed.strip():
        true_desc = parsed.strip()
    else:
        true_desc = fallback_instruction.strip()

    noul_criteria: dict[str, str] = {"true_description": true_desc}
    if false_desc:
        noul_criteria["false_description"] = false_desc
    return noul_criteria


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
        """Resolve canonical or legacy fact keys into Reonic item_ids and part_ids."""
        item_ids: list[str] = []
        part_ids: list[str] = []
        seen_items: set[str] = set()
        seen_parts: set[str] = set()
        for key in canonical_keys:
            resolved = resolve_canonical_keys(key)
            candidates = (key, *resolved) if key not in resolved else resolved
            for candidate in candidates:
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
        # Keep VDE4100-OPENDOOR polarity aligned with adjudicator.py (yes/TRUE => DOOR_CLOSED).
        if rule_code == "VDE4100-OPENDOOR" and q_type == "noul":
            low_instr = instructions.lower()
            if "closed" not in low_instr and "obscured" not in low_instr and "obstructed" not in low_instr:
                instructions = (
                    "Check whether the meter cabinet door is closed or the cabinet interior "
                    "is obscured so the meter field, lower connection space (NAR), and breakers "
                    "cannot be inspected."
                )
            if isinstance(criteria, dict):
                low_true = str(criteria.get("true_description", "")).lower()
                if "closed" not in low_true and "obscured" not in low_true and "obstructed" not in low_true:
                    criteria = {
                        "true_description": (
                            "Meter cabinet door is closed or cabinet interior is obscured/illegible."
                        ),
                        "false_description": (
                            "Meter cabinet door is fully open and interior components are clearly visible."
                        ),
                    }
        raw_keys = rule.get("target_canonical_keys") or []
        if isinstance(raw_keys, str):
            canonical_keys = [k.strip() for k in raw_keys.split(",") if k.strip()]
        else:
            canonical_keys = [str(k).strip() for k in raw_keys if str(k).strip()]
        target_item_ids, target_part_ids = self._linked_targets(canonical_keys)
        primary_canonical = normalize_canonical_key(canonical_keys[0]) if canonical_keys else None
        return CompiledDecisionQuestion(
            q_id=q_id,
            q_type=q_type,  # type: ignore[arg-type]
            instructions=instructions,
            criteria=criteria,
            rule_code=rule_code,
            always_on_safety=always_on_safety,
            target_item_ids=target_item_ids,
            target_part_ids=target_part_ids,
            canonical_key=primary_canonical or None,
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
        if ProjectScope.HEAT_PUMP not in d1.project_scope or d1.hp_neighbour_distance_m is None:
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
        wa_margin_db = float(ta["wa_margin_db"])
        wr_margin_db = float(ta["wr_margin_db"])
        if wa_margin_db >= TA_LAERM_WARNING_MARGIN_DB and ta["wr_compliant"]:
            return None, None

        quiet_candidates = [
            f"{a['manufacturer']} {a['model_name']} ({float(a['lwa_night_db']):.0f} dB)"
            for a in sorted(archetypes, key=lambda row: float(row.get("lwa_night_db", 99.0)))[:2]
            if (
                (
                    arch_ta := compute_ta_laerm_margin(
                        distance_m=d1.hp_neighbour_distance_m,
                        lwa_night_db=float(a["lwa_night_db"]),
                        placement=d1.hp_placement,
                        area_limit_night_db=DEFAULT_WA_NIGHT_LIMIT_DB,
                    )
                )["wa_margin_db"]
                >= TA_LAERM_WARNING_MARGIN_DB
                and arch_ta["wr_compliant"]
            )
        ]
        recommendation = (
            f" Quiet archetypes passing WA & WR at {d1.hp_neighbour_distance_m:.1f} m: "
            f"{', '.join(quiet_candidates)}."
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
                criteria={
                    "corner_two_walls": "Unit positioned inside a two-wall L-corner or courtyard (+6 dB reflection).",
                    "free_standing_open": "Unit free-standing with no reflective wall within 3 m (0 dB extra reflection).",
                    "other": _OTHER_OPTION_DESC,
                    "single_facade_wall": "Unit positioned against a single reflective facade wall (+3 dB reflection).",
                },
                rule_code="TALAERM-WA-40DB",
                always_on_safety=False,
                target_item_ids=linked_items,
                target_part_ids=linked_parts,
                canonical_key="hp.outdoor_unit_location_photo",
            )
            q_ids = [extra_question.q_id]

        if not ta["wa_compliant"]:
            risk_posterior = 0.92
        elif not ta["wr_compliant"]:
            risk_posterior = 0.85
        else:
            risk_posterior = 0.78

        card = D3InsightCard(
            d3_fact_id="d3:TALAERM-WA-40DB",
            tier=D3InsightTier.ACOUSTIC_CHECK,
            title=(
                f"TA Laerm night acoustic margin WA {wa_margin_db:+.1f} / WR {wr_margin_db:+.1f} dB(A) "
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
            norm_ref="TA Laerm (WA 40 dB(A) / WR 35 dB(A) night) / ISO 9613-2",
            action_prompt=(
                f"At {d1.hp_neighbour_distance_m:.1f} m ({d1.hp_placement}), "
                f"{selected_label} reaches {ta['immission_db']:.1f} dB(A) vs "
                f"WA {ta['wa_limit_night_db']:.0f} dB(A) (margin {wa_margin_db:+.1f} dB) and "
                f"WR {ta['wr_limit_night_db']:.0f} dB(A) (margin {wr_margin_db:+.1f} dB). "
                f"Photograph outdoor surroundings and neighbouring window distance.{recommendation}"
            ),
            linked_item_ids=linked_items,
            flywheel_provenance=None,
            status="active",
            acoustic_db_a_margin=wa_margin_db,
            wa_margin_db=wa_margin_db,
            wr_margin_db=wr_margin_db,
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
        match_level = str(mastr.get("match_level") or "exact_5digit")
        is_unmapped = (
            match_level == "default"
            or vnb.get("known") is False
            or mastr.get("known") is False
            or str(vnb_mastr_id or "") == "UNMAPPED"
        )
        linked_items, _ = self._linked_targets(
            ["grid.enwg_14a_module", "grid.control_box_connection", "pv_grid.existing_pv_system"]
        )
        if is_unmapped:
            posterior = 0.5
            sample_n = 0
            ci_lower = 0.0
            prior_source = "regional_default_unmapped"
            action_prompt = (
                f"Unmapped PLZ fallback ({vnb_name}): confirm the local distribution system "
                f"operator (VNB) and verify control box interface ({preferred_box}), "
                f"SLS {sls_amps} A, APZ ({apz_strictness}), and §14a EnWG Modul 1."
            )
        else:
            posterior = 0.95
            sample_n = max(10, pv_count)
            ci_lower = wilson_ci_lower(posterior, sample_n)
            prior_source = f"bnetza_mastr_{match_level}"
            action_prompt = (
                f"Grid operator {vnb_name} ({vnb_mastr_id or 'MaStR'}): verify control box "
                f"interface ({preferred_box}), SLS {sls_amps} A, APZ ({apz_strictness}), "
                f"and §14a EnWG Modul 1 (~EUR {modul1_eur:.0f}/yr). "
                f"Local PLZ MaStR density: {pv_count} PV, {balcony_count} balcony solar."
            )
        return D3InsightCard(
            d3_fact_id=f"d3:VNB:{vnb_mastr_id or 'UNKNOWN'}",
            tier=D3InsightTier.VNB_TAB_PROFILE,
            title=f"VNB TAB profile: {vnb_name} ({preferred_box} / APZ {apz_strictness})",
            gitter_id_1km=gitter_id_1km,
            vnb_mastr_id=str(vnb_mastr_id) if vnb_mastr_id else None,
            vnb_name=str(vnb_name),
            posterior=posterior,
            ci_lower_95=ci_lower,
            sample_n=sample_n,
            prior_source=prior_source,
            compiled_decision_q_ids=vnb_q_ids,
            cost_delta_eur_min=0,
            cost_delta_eur_max=1200 if apz_strictness == "strict" else 600,
            delay_weeks_max=4 if apz_strictness == "strict" else 2,
            norm_ref=f"{vnb_name} {tab_edition} / §14a EnWG",
            action_prompt=action_prompt,
            linked_item_ids=linked_items,
            flywheel_provenance=None,
            status="active",
        )

    def _query_d3_context(
        self,
        *,
        plz: str,
        gitter_id_1km: str | None,
        era_bucket: str | None,
        lat: float | None,
        lon: float | None,
    ) -> dict[str, Any]:
        """Call store.query_d3_context safely, passing lat/lon only when supported."""
        base_kwargs: dict[str, Any] = {
            "plz": plz,
            "gitter_id_1km": gitter_id_1km,
            "era_bucket": era_bucket,
        }
        pass_coords = lat is not None and lon is not None
        if pass_coords:
            try:
                sig = inspect.signature(self.store.query_d3_context)
                params = sig.parameters
                has_varkw = any(
                    p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
                )
                if has_varkw or ("lat" in params and "lon" in params):
                    try:
                        return self.store.query_d3_context(
                            **base_kwargs, lat=lat, lon=lon
                        )
                    except TypeError:
                        pass
            except (TypeError, ValueError):
                pass
        return self.store.query_d3_context(**base_kwargs)

    def _build_street_twin_card(
        self,
        street_twin: dict[str, Any] | None,
        *,
        era_bucket: EraBucket,
        gitter_id_1km: str | None,
        vnb_mastr_id: str | None,
        vnb_name: str | None,
    ) -> D3InsightCard | None:
        """Build an anonymized 500 m geoDistance street-twin insight card when N >= 3."""
        if not isinstance(street_twin, dict):
            return None
        neighbor_count = int(street_twin.get("neighbor_count") or 0)
        if neighbor_count < 3:
            return None

        radius_m = int(street_twin.get("radius_m") or 500)
        st_era = str(street_twin.get("era_bucket") or era_bucket.value)
        raw_rates = street_twin.get("confirmed_rates")
        confirmed_rates = raw_rates if isinstance(raw_rates, dict) else {}
        common_roof_tile = street_twin.get("common_roof_tile")

        numeric_rates: list[tuple[str, float]] = []
        for k, v in confirmed_rates.items():
            try:
                rate = max(0.0, min(1.0, float(v)))
            except (TypeError, ValueError):
                continue
            numeric_rates.append((str(k), rate))
        numeric_rates.sort(key=lambda kv: (-kv[1], kv[0]))

        parts: list[str] = [
            f"{label.replace('_', ' ')}: {rate:.0%}"
            for label, rate in numeric_rates[:3]
        ]
        if common_roof_tile:
            parts.append(f"common roof tile: {common_roof_tile}")
        summary_text = "; ".join(parts) if parts else "confirmed neighborhood baseline available"

        max_rate = numeric_rates[0][1] if numeric_rates else 0.5
        posterior = round(max(0.0, min(1.0, max_rate)), 4)
        sample_n = max(3, neighbor_count)
        linked_items, _ = self._linked_targets(
            ["electrical.meter_cabinet_replacement", "pv.roof_covering"]
        )

        return D3InsightCard(
            d3_fact_id="d3:STREET-TWIN-500M",
            tier=D3InsightTier.RISK_PRIOR,
            title=f"Street twin ({neighbor_count} same-era homes within {radius_m} m)",
            gitter_id_1km=gitter_id_1km,
            vnb_mastr_id=vnb_mastr_id,
            vnb_name=vnb_name,
            posterior=posterior,
            ci_lower_95=wilson_ci_lower(posterior, sample_n),
            sample_n=sample_n,
            prior_source="anonymized_street_twin_geodistance",
            compiled_decision_q_ids=[],
            cost_delta_eur_min=0,
            cost_delta_eur_max=0,
            delay_weeks_max=0,
            norm_ref=f"Anonymized geoDistance <= {radius_m} m ({st_era})",
            action_prompt=(
                f"Anonymized {radius_m} m street-twin cohort ({neighbor_count} verified "
                f"{st_era} homes): {summary_text}."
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
        ctx = self._query_d3_context(
            plz=d1.postal_code,
            gitter_id_1km=computed_gitter,
            era_bucket=requested_era.value if requested_era is not None else None,
            lat=d1.lat,
            lon=d1.lon,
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
        # an explicit pre-2000 house overrides neighborhood Zensus share_2010_plus,
        # and scope-matched always-on safety checks (threshold == 0.0) ALWAYS compile.
        share_2010_plus = float(zensus_cell.get("share_2010_plus") or 0.0)
        explicit_pre_2000 = (
            (d1.construction_year is not None and d1.construction_year < 2000)
            or (
                d1.construction_year is None
                and d1.era_bucket
                in {
                    EraBucket.PRE_1919,
                    EraBucket.ERA_1919_1948,
                    EraBucket.ERA_1949_1957,
                    EraBucket.ERA_1958_1968,
                    EraBucket.ERA_1969_1978,
                    EraBucket.ERA_1979_1983,
                    EraBucket.ERA_1984_1994,
                    EraBucket.ERA_1995_2001,
                }
            )
        )
        if explicit_pre_2000:
            silent_by_default = False
        else:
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
                if not _rule_matches_scope(
                    str(rule.get("rule_domain", "general")), d1.project_scope
                ):
                    continue
                q = self._compile_question(rule, always_on_safety=True)
                if q.q_id not in seen_q_ids:
                    seen_q_ids.add(q.q_id)
                    questions.append(q)
                rule_to_q_ids.setdefault(rule_code, []).append(q.q_id)
                if not silent_by_default and posterior >= 0.15:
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

        # Deterministic physics acoustic screening runs EVEN when silent_by_default=True:
        # TA Laerm propagation does not depend on building age/era.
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

        raw_street_twin = ctx.get("street_twin")
        street_twin = dict(raw_street_twin) if isinstance(raw_street_twin, dict) else None

        if not silent_by_default:
            # Pick top VDE4100 supposition card and top TRGS519 / structural risk card.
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

            street_twin_card = self._build_street_twin_card(
                street_twin,
                era_bucket=era_bucket,
                gitter_id_1km=str(gitter_id_1km) if gitter_id_1km else None,
                vnb_mastr_id=str(vnb_mastr_id) if vnb_mastr_id else None,
                vnb_name=str(vnb_name) if vnb_name else None,
            )
            if street_twin_card is not None:
                insights.append(street_twin_card)

            # Cap to max 4 ranked cards so UI remains focused and uncluttered.
            insights = insights[:4]
        elif acoustic_card is not None:
            insights.append(acoustic_card)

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
            street_twin=street_twin,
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
