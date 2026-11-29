"""Deterministic German statutory rules engine and Reonic ConditionalAction DAG evaluator.

Runs 100% offline in <2 ms with zero LLM calls. Produces:
- O(N) backward-scoped ConditionalAction visibility map (`visibility_by_item`)
- Logical `not_applicable` item and part UUID sets (`na_item_ids`, `na_part_ids`)
- Deterministic statutory hazard/compliance flags (`TRGS519-*`, `VDE4100-*`,
  `ENWG14A-*`, `TALAERM-*`, `DIN378-R290-*`) and cross-modal/post-edit conflict flags
- `safety_locked_item_ids` that AI adjudication may never clear to safe
"""

from __future__ import annotations

import re
import time
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field

from app.contracts.common import EraBucket, ProjectScope, ReviewReason
from app.contracts.d2_ingest import VisionObservationPayload
from app.contracts.ui_views import (
    CompiledDecisionBatch,
    D1Intake,
    FlagView,
    ProvenanceBadge,
)
from app.pipeline.checklist_compiler import (
    CompiledChecklist,
    CompiledItemMeta,
    evaluate_visibility,
)
from app.pipeline.d3_engine import (
    DEFAULT_UNMITIGATED_LWA_NIGHT_DB,
    DEFAULT_WA_NIGHT_LIMIT_DB,
    DEFAULT_WR_NIGHT_LIMIT_DB,
    TA_LAERM_WARNING_MARGIN_DB,
    compute_ta_laerm_margin,
)

if TYPE_CHECKING:
    from app.pipeline.facts import CanonicalFactStore

# Canonical UUIDs from app/mappings/reonic_h360_offer_en.json used as fallbacks
# when a key lookup on a partial template does not resolve directly.
SOLAR_THERMAL_PHOTO_ITEM_ID = "4a8e978c-35ba-49ef-b311-dc0b423a03d7"
SOLAR_THERMAL_PHOTO_PART_ID = "755742a1-44b7-4967-87e8-8d4a28a44bd9"

_PRE_1993_ERAS: frozenset[EraBucket] = frozenset(
    {
        EraBucket.PRE_1919,
        EraBucket.ERA_1919_1948,
        EraBucket.ERA_1949_1957,
        EraBucket.ERA_1958_1968,
        EraBucket.ERA_1969_1978,
        EraBucket.ERA_1979_1983,
        EraBucket.ERA_1984_1994,
    }
)

_NO_STRINGS: frozenset[str] = frozenset(
    {
        "no",
        "nein",
        "false",
        "0",
        "none",
        "n",
        "nicht vorhanden",
        "keine",
        "kein",
        "absent",
        "not_present",
    }
)
_YES_STRINGS: frozenset[str] = frozenset(
    {
        "yes",
        "ja",
        "true",
        "1",
        "y",
        "present",
        "vorhanden",
        "confirmed",
        "positive",
    }
)

_RADIO_SYNONYMS: dict[str, tuple[str, ...]] = {
    "yes": ("yes", "ja", "true", "1", "present", "vorhanden"),
    "no": ("no", "nein", "false", "0", "none", "nicht vorhanden", "keine", "kein"),
    "not sure": ("not sure", "unsicher", "uncertain", "unclear", "unknown", "maybe"),
    "module 1": ("module 1", "modul 1", "modul1", "module1", "m1"),
    "module 2": ("module 2", "modul 2", "modul2", "module2", "m2"),
    "eebus (digital)": ("eebus (digital)", "eebus", "eebus_digital", "digital"),
    "relay contact": ("relay contact", "relay", "relay_contact", "relais", "relaiskontakt"),
    "beaver tail": ("beaver tail", "beaver_tail", "biberschwanz"),
    "flat tile": ("flat tile", "flat_tile", "flachziegel"),
    "pantile": ("pantile", "pfanne", "tonpfanne"),
    "frankfurt pan tile": ("frankfurt pan tile", "frankfurt_pan_tile", "frankfurter pfanne"),
    "single-family house": ("single-family house", "sfh", "efh", "einfamilienhaus"),
    "multi-family house": ("multi-family house", "mfh", "mehrfamilienhaus"),
    "semi-detached house": ("semi-detached house", "semi_detached", "dhh", "doppelhaushälfte"),
    "owner and primary residence": (
        "owner and primary residence",
        "owner_occupied",
        "eigentümer selbstbewohnt",
    ),
    "< 5 m": ("< 5 m", "lt_5m", "under 5m", "<5m"),
    "5-10 m": ("5-10 m", "5_to_10m", "5-10m", "5 to 10 m"),
    "10-20 m": ("10-20 m", "10_to_20m", "10-20m", "10 to 20 m"),
    "20-50 m": ("20-50 m", "20_to_50m", "20-50m", "20 to 50 m"),
    "detached (> 50 m)": ("detached (> 50 m)", "gt_50m", "> 50 m", ">50m", "detached"),
}

_NUMBER_RE = re.compile(r"(\d+(?:[.,]\d+)?)")
_SLUG_RE = re.compile(r"[^a-zA-Z0-9]+")

_ASBESTOS_NEGATION_RE = re.compile(
    r"\b(?:no|kein|keine|without|ohne|free\s+of)\s+(?:asbest\w*|eternit|fibre[- ]?cement|fiber[- ]?cement)\b"
    r"|\basbestfrei\b|\basbestos[- ]?free\b",
    re.IGNORECASE,
)
_ASBESTOS_POSITIVE_RE = re.compile(
    r"\b(?:asbestos|asbest|wellasbest|eternit|welleternit|faserzement|"
    r"fiber[- ]?cement|fibre[- ]?cement|corrugated\s+(?:fibre|fiber|cement|asbest\w*|eternit)|"
    r"kunstschiefer|artificial\s+slate|trgs\s*519|trgs519)\b",
    re.IGNORECASE,
)
_VDE_NEGATION_PREFIX_RE = re.compile(
    r"\b(?:no|not|without|kein|keine|keinen|keiner|ohne|never|free\s+of|"
    r"already\s+replaced|replaced\s+(?:old|the)?|instead\s+of|rather\s+than)\s+(?:[\w-]+\s+){0,2}$",
    re.IGNORECASE,
)
_VDE_NEGATION_SUFFIX_RE = re.compile(
    r"^\s+(?:(?:was|were|has\s+been|have\s+been|already|wurde\w*|bereits)\s+"
    r"(?:replaced|removed|upgraded|ersetzt|entfernt)|not\s+present|absent|nicht\s+vorhanden)\b",
    re.IGNORECASE,
)
_WOOD_BAKELITE_RE = re.compile(
    r"\b(?:wood(?:en)?\s*(?:meter\s*)?(?:board|panel|backing)|holz(?:tafel|brett|zähler)|"
    r"bakelit\w*|open\s+busbar|offene\s+sammelschiene|vde4100[-_ ]wood)\b",
    re.IGNORECASE,
)
_SCREW_FUSE_RE = re.compile(
    r"\b(?:screw[- ]?fuse\w*|schraubsicherung\w*|diazed|neozed|schmelzsicherung\w*|"
    r"missing\s+sls|no\s+sls|kein\s+sls|sls\s+missing|vde4100[-_ ]screw)\b",
    re.IGNORECASE,
)
_FERRARIS_RE = re.compile(
    r"\b(?:ferraris|spinning[- ]?disc|drehscheibe|black\s+analog|schwarzer\s+zähler|"
    r"ferraris_analog|vde4100[-_ ]ferraris)\b",
    re.IGNORECASE,
)
_DOOR_CLOSED_RE = re.compile(
    r"\b(?:door[-_ ]?closed|closed[-_ ]?door|cabinet\s+door\s+closed|"
    r"tür\s+geschlossen|geschlossene\s+tür|vde4100[-_ ]opendoor)\b",
    re.IGNORECASE,
)
_APZ_MISSING_RE = re.compile(
    r"\b(?:apz[-_ ]?missing|missing[-_ ]?apz|no\s+apz|kein\s+apz|rfz\s+missing|"
    r"apz_missing_retrofittable|vde4100[-_ ]apz)\b",
    re.IGNORECASE,
)
_TNC_RE = re.compile(
    r"\b(?:tn[-_ ]?c\b|4[- ]?wire|vieradrig|missing\s+earthing|kein\s+potentialausgleich|"
    r"pen\s+split\s+missing|vde4100[-_ ]tnc)\b",
    re.IGNORECASE,
)
_R290_MENTION_RE = re.compile(
    r"\b(?:r290|propan\w*|din\s*378|din378|schutzbereich|safety\s+zone)\b",
    re.IGNORECASE,
)
_R290_OPENING_CUE_RE = re.compile(
    r"\b(?:schutzbereich\s*(?:violation|verletzung|problem|conflict|gefahr)?|"
    r"safety\s+zone\s+violation|r290\s+(?:safety\s+zone\s+)?violation|"
    r"din\s*378\s*r290\s*schutzbereich|"
    r"light[- ]?well|lichtschacht|kellerschacht|"
    r"cellar\s+(?:shaft|window|opening|door)|kellerfenster|kellertür|kelleröffnung|"
    r"basement\s+(?:window|opening|shaft|door|install\w*)|"
    r"gully|floor\s+drain|bodenablauf|abfluss|"
    r"ignition\s+source|zündquelle|"
    r"(?:window|opening|door|fenster|öffnung)\s+(?:within|under|less\s+than)\s*(?:1\s*m|one\s+meter|100\s*cm)|"
    r"(?:indoor|inside|basement|keller)\s+(?:r290|propan\w*|install\w*)|"
    r"(?:r290|propan\w*)\s+(?:indoor|inside|in\s+(?:the\s+)?basement|im\s+keller))\b",
    re.IGNORECASE,
)
_R290_NEGATION_RE = re.compile(
    r"\b(?:no|not|kein|keine|keinen|without|ohne|clear\s+of|free\s+of)\s+"
    r"(?:[\w-]+\s+){0,2}"
    r"(?:light[- ]?well|lichtschacht|kellerschacht|drain|floor\s+drain|bodenablauf|abfluss|"
    r"gully|cellar\s+(?:shaft|window|opening)|kellerfenster|basement\s+(?:window|opening)|"
    r"opening|window|ignition\s+source|zündquelle|violation|schutzbereich\w*)\b",
    re.IGNORECASE,
)
_R290_CLAUSE_NEG_LEAD_RE = re.compile(
    r"^\s*(?:no|not|kein|keine|keinen|without|ohne|clear\s+of|free\s+of)\b",
    re.IGNORECASE,
)
_ENWG14A_MODUL2_PART_IDS: frozenset[str] = frozenset(
    {
        "303e6ca1-269a-4c8b-a0d2-3cf55b167453",
        "2b0ef577-7e97-4563-b8be-2189e36221ac",
    }
)
_ENWG14A_MODUL2_RE = re.compile(r"\b(?:modul(?:e)?\s*2|mod\s*2|m2)\b", re.IGNORECASE)
_HP_ARCHETYPE_LWA_NIGHT_DB: dict[str, float] = {
    "viessmann_vitocal_250a": 48.0,
    "vaillant_arotherm_plus": 46.0,
    "bosch_compress_6800i_aw": 45.0,
    "stiebel_eltron_wpl_a": 47.0,
    "buderus_logatherm_wlw186i": 45.0,
    "daikin_altherma_3_h_ht": 49.0,
    "wolf_cha_07": 44.0,
    "nibe_s2125": 45.0,
}
_KW_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*kw\b", re.IGNORECASE)



_R290_ZONE_FACT = "hp.r290_safety_zone_violation"

class RuleEvaluationResult(BaseModel):
    """Deterministic statutory rules, visibility DAG, and N/A evaluation result."""

    flags: list[FlagView] = Field(default_factory=list)
    visibility_by_item: dict[str, bool] = Field(default_factory=dict)
    na_item_ids: set[str] = Field(default_factory=set)
    na_part_ids: set[str] = Field(default_factory=set)
    safety_locked_item_ids: set[str] = Field(default_factory=set)
    elapsed_ms: float = Field(default=0.0, ge=0.0)


def is_no_value(value: Any) -> bool:
    """Return True if a fact value semantically represents 'No' / False."""
    if value is False:
        return True
    if value is True or value is None:
        return False
    return str(value).strip().lower() in _NO_STRINGS


def is_yes_value(value: Any) -> bool:
    """Return True if a fact value semantically represents 'Yes' / True."""
    if value is True:
        return True
    if value is False or value is None:
        return False
    return str(value).strip().lower() in _YES_STRINGS


def extract_fact_records(fact_store: Any) -> dict[str, Any]:
    """Read canonical_key -> CanonicalFactRecord mapping cleanly from CanonicalFactStore or dict."""
    if fact_store is None:
        return {}
    if hasattr(fact_store, "all_records") and callable(fact_store.all_records):
        return dict(fact_store.all_records())
    if isinstance(fact_store, dict):
        return dict(fact_store)
    for attr in ("records", "facts_by_key", "_records"):
        raw = getattr(fact_store, attr, None)
        if isinstance(raw, dict):
            return dict(raw)
    return {}


def record_provenance_badges(record: Any) -> list[ProvenanceBadge]:
    """Extract deduplicated ProvenanceBadge objects from a CanonicalFactRecord."""
    if record is None:
        return []
    badges: list[ProvenanceBadge] = []
    seen: set[tuple[str, str, str | None]] = set()
    candidates = getattr(record, "candidates", None) or []
    for cand in candidates:
        badge: ProvenanceBadge | None = None
        if isinstance(cand, ProvenanceBadge):
            badge = cand
        elif hasattr(cand, "to_provenance_badge") and callable(cand.to_provenance_badge):
            badge = cand.to_provenance_badge()
        if badge is not None:
            sig = (badge.source_type, badge.source_id, badge.quote)
            if sig not in seen:
                seen.add(sig)
                badges.append(badge)
    if not badges:
        raw_prov = getattr(record, "provenance", None) or []
        for item in raw_prov:
            if isinstance(item, ProvenanceBadge):
                badges.append(item)
    return badges


def match_radio_part_id(meta: CompiledItemMeta, value: Any) -> str | None:
    """Resolve a canonical value to a RadioPart UUID on `meta`, or None if unmatched."""
    if value is None or not meta.parts:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    raw_lower = raw.lower()

    for part in meta.parts:
        if raw == part.part_id or raw_lower == part.label.strip().lower():
            return part.part_id

    for part in meta.parts:
        label_lower = part.label.strip().lower()
        synonyms = _RADIO_SYNONYMS.get(label_lower, ())
        if raw_lower in synonyms:
            return part.part_id

    # Fallback: unique substring match for clean descriptive values.
    matches = [
        part.part_id
        for part in meta.parts
        if raw_lower in part.label.strip().lower() or part.label.strip().lower() in raw_lower
    ]
    if len(matches) == 1:
        return matches[0]
    return None


def match_checkbox_part_ids(meta: CompiledItemMeta, value: Any) -> list[str]:
    """Resolve a canonical value (list/dict/str) to matching CheckboxPart UUIDs."""
    if value is None or not meta.parts:
        return []
    matched: list[str] = []
    seen: set[str] = set()

    if isinstance(value, dict):
        tokens = [str(k) for k, v in value.items() if is_yes_value(v)]
    elif isinstance(value, (list, tuple, set)):
        tokens = [str(v) for v in value if v is not None]
    else:
        raw = str(value).strip()
        if not raw or is_no_value(raw):
            return []
        tokens = [tok.strip() for tok in re.split(r"[;,|]+", raw) if tok.strip()]

    for tok in tokens:
        tok_lower = tok.strip().lower()
        for part in meta.parts:
            label_lower = part.label.strip().lower()
            if (
                tok == part.part_id
                or tok_lower == label_lower
                or tok_lower in label_lower
                or label_lower in tok_lower
            ):
                if part.part_id not in seen:
                    seen.add(part.part_id)
                    matched.append(part.part_id)
                break
    return matched


def parse_distance_m(value: Any) -> float | None:
    """Parse a neighbour distance in metres from numeric values, text, or Reonic buckets."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        dist = float(value)
        return dist if dist > 0.0 else None

    text = str(value).strip().lower()
    if not text:
        return None
    if text in {"< 5 m", "<5m", "lt_5m", "under 5 m", "under 5m"}:
        return 3.0
    if text in {"5-10 m", "5-10m", "5_to_10m", "5 to 10 m"}:
        return 7.5
    if text in {"10-20 m", "10-20m", "10_to_20m", "10 to 20 m"}:
        return 15.0
    if text in {"20-50 m", "20-50m", "20_to_50m", "20 to 50 m"}:
        return 35.0
    if "detached" in text or text in {"> 50 m", ">50m", "gt_50m"}:
        return 60.0

    match = _NUMBER_RE.search(text)
    if not match:
        return None
    val = float(match.group(1).replace(",", "."))
    if "cm" in text and "m" not in text.replace("cm", ""):
        val /= 100.0
    return val if val > 0.0 else None


def _norm_match_text(text: str) -> str:
    """Normalize snake_case and kebab-case tokens so word-boundary regexes match slugs cleanly."""
    return text.replace("_", " ").replace("-", " ")


def _matches_any(pattern: re.Pattern[str], text: str) -> bool:
    return bool(pattern.search(_norm_match_text(text)))


def _matches_unnegated(pattern: re.Pattern[str], text: str) -> bool:
    """Return True if `pattern` matches an unnegated occurrence in any clause of `text`."""
    norm = _norm_match_text(text)
    for clause in re.split(r"[.;,]+", norm):
        if not clause.strip():
            continue
        for match in pattern.finditer(clause):
            prefix = clause[: match.start()]
            suffix = clause[match.end() :]
            if _VDE_NEGATION_PREFIX_RE.search(prefix):
                continue
            if _VDE_NEGATION_SUFFIX_RE.search(suffix):
                continue
            return True
    return False


def _has_unnegated_r290_hazard(
    text: str,
    *,
    require_r290_context: bool = True,
) -> bool:
    """Return True only when R290/propane/DIN 378 has an unnegated protective-zone hazard cue."""
    norm = _norm_match_text(text)
    if require_r290_context and not _R290_MENTION_RE.search(norm):
        return False
    for clause in re.split(r"[.;,]+|\b(?:but|aber|jedoch)\b", norm, flags=re.IGNORECASE):
        c_stripped = clause.strip()
        if not c_stripped:
            continue
        if not _R290_OPENING_CUE_RE.search(c_stripped):
            continue
        if _R290_CLAUSE_NEG_LEAD_RE.search(c_stripped) or _R290_NEGATION_RE.search(c_stripped):
            continue
        return True
    return False


def _latest_observations_by_slot(
    vision_observations: Sequence[VisionObservationPayload],
) -> tuple[
    dict[str, VisionObservationPayload],
    dict[str, VisionObservationPayload],
    set[str],
]:
    """Group observations by slot (latest wins per slot) plus unassigned observations by photo_id."""
    latest_by_slot: dict[str, VisionObservationPayload] = {}
    latest_unassigned: dict[str, VisionObservationPayload] = {}
    for obs in vision_observations:
        if obs.detected_slot_part_ids:
            for part_id in obs.detected_slot_part_ids:
                latest_by_slot[part_id] = obs
        else:
            latest_unassigned[obs.photo_id] = obs
    active_photo_ids = {obs.photo_id for obs in latest_by_slot.values()} | set(
        latest_unassigned.keys()
    )
    return latest_by_slot, latest_unassigned, active_photo_ids


def _make_flag_id(visit_id: str, rule_code: str, item_id: str | None = None) -> str:
    slug = _SLUG_RE.sub("_", rule_code.lower()).strip("_") or "rule"
    suffix = item_id[:8] if item_id else "visit"
    return f"flag_{visit_id}_{slug}_{suffix}"


def _vision_badge(obs: VisionObservationPayload, label: str) -> ProvenanceBadge:
    return ProvenanceBadge(
        source_type="photo",
        source_id=obs.photo_id,
        photo_id=obs.photo_id,
        label=label,
        confidence=obs.confidence,
    )


_NOT_APPLICABLE_SENTINEL = "__NOT_APPLICABLE__"
_NOT_APPLICABLE_STRINGS: frozenset[str] = frozenset(
    {
        "__not_applicable__",
        "not_applicable",
        "n/a",
        "na",
        "nicht zutreffend",
    }
)


def _active_candidates(record: Any) -> list[Any]:
    if record is None:
        return []
    if hasattr(record, "active_candidates") and callable(record.active_candidates):
        return list(record.active_candidates())
    return list(getattr(record, "candidates", None) or [])


def _is_record_not_applicable(record: Any) -> bool:
    if record is None:
        return False
    if bool(getattr(record, "not_applicable", False)):
        return True
    pinned = getattr(record, "human_pinned_value", None)
    if isinstance(pinned, str) and pinned.strip().lower() in _NOT_APPLICABLE_STRINGS:
        return True
    resolved = getattr(record, "resolved_value", None)
    return isinstance(resolved, str) and resolved.strip().lower() in _NOT_APPLICABLE_STRINGS


def _record_value(record: Any) -> Any:
    if record is None or _is_record_not_applicable(record):
        return None
    if getattr(record, "locked_by_user", False) and getattr(record, "human_pinned_value", None) is not None:
        return record.human_pinned_value
    return getattr(record, "resolved_value", None)


def _record_texts(record: Any) -> list[str]:
    if _is_record_not_applicable(record):
        return []
    texts: list[str] = []
    val = _record_value(record)
    if val is not None and not isinstance(val, bool):
        texts.append(str(val))
    for cand in _active_candidates(record):
        c_val = getattr(cand, "value", None)
        if c_val is not None and not isinstance(c_val, bool):
            c_str = str(c_val)
            if c_str != _NOT_APPLICABLE_SENTINEL:
                texts.append(c_str)
        quote = getattr(cand, "quote", None)
        if quote:
            texts.append(str(quote))
        for qf in getattr(cand, "quality_flags", None) or []:
            texts.append(str(qf))
    return texts


def _first_item_id(compiled: CompiledChecklist, *canonical_keys: str) -> str | None:
    for key in canonical_keys:
        ids = compiled.item_ids_for_canonical_key(key)
        if ids:
            return ids[0]
    return None


def _all_item_ids(compiled: CompiledChecklist, *canonical_keys: str) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for key in canonical_keys:
        for item_id in compiled.item_ids_for_canonical_key(key):
            if item_id not in seen:
                seen.add(item_id)
                result.append(item_id)
    return result


class DeterministicRulesEngine:
    """Offline <2 ms German statutory compliance engine and Reonic visibility DAG evaluator."""

    def compute_filled_parts(
        self,
        compiled: CompiledChecklist,
        fact_store: CanonicalFactStore | Any,
        vision_observations: Sequence[VisionObservationPayload] = (),
        base_filled_parts: set[tuple[str, str]] | None = None,
    ) -> set[tuple[str, str]]:
        """Derive currently filled `(item_id, part_id)` pairs for Reonic ConditionalAction DAG."""
        filled: set[tuple[str, str]] = set(base_filled_parts) if base_filled_parts else set()
        records = extract_fact_records(fact_store)

        part_to_item: dict[str, str] = {}
        for item_id, meta in compiled.items_by_id.items():
            for part in meta.parts:
                part_to_item[part.part_id] = item_id

        for obs in vision_observations:
            if obs.door_closed_detected:
                continue
            for part_id in obs.detected_slot_part_ids:
                item_id = part_to_item.get(part_id)
                if item_id is not None:
                    filled.add((item_id, part_id))

        for item_id, meta in compiled.items_by_id.items():
            rec = records.get(meta.canonical_key)
            if rec is None:
                continue
            status = str(getattr(rec, "status", "resolved"))
            if status == "missing":
                continue
            val = _record_value(rec)
            if val is None:
                continue

            if meta.item_type == "Radio":
                matched_part = match_radio_part_id(meta, val)
                if matched_part is not None:
                    filled.add((item_id, matched_part))
            elif meta.item_type == "Checkbox":
                for part_id in match_checkbox_part_ids(meta, val):
                    filled.add((item_id, part_id))
            elif meta.item_type == "Image":
                for part in meta.parts:
                    if (isinstance(val, (list, tuple, set)) and len(val) > 0) or (
                        isinstance(val, str) and val.strip()
                    ):
                        filled.add((item_id, part.part_id))

        return filled

    def evaluate(
        self,
        visit_id: str,
        compiled: CompiledChecklist,
        fact_store: CanonicalFactStore | Any,
        intake: D1Intake | None = None,
        vision_observations: Sequence[VisionObservationPayload] = (),
        filled_parts: set[tuple[str, str]] | None = None,
        d3_batch: CompiledDecisionBatch | None = None,
    ) -> RuleEvaluationResult:
        """Evaluate visibility DAG, N/A items, German statutory rules, and conflicts in <2 ms."""
        t0 = time.perf_counter()
        records = extract_fact_records(fact_store)

        # 1. ConditionalAction Visibility DAG (O(N) backward-scoped)
        effective_filled = self.compute_filled_parts(
            compiled,
            fact_store,
            vision_observations=vision_observations,
            base_filled_parts=filled_parts,
        )
        visibility_by_item = evaluate_visibility(compiled.checklist, effective_filled)

        # 2. Logical Not-Applicable Computation
        na_item_ids, na_part_ids = self._compute_not_applicable(
            compiled=compiled,
            records=records,
            intake=intake,
            vision_observations=vision_observations,
        )

        # 3. Deterministic German Statutory Rules + Cross-Modal / Post-Edit Conflicts
        flags: list[FlagView] = []
        seen_flag_ids: set[str] = set()
        safety_locked_item_ids: set[str] = set()

        def _add_flag(flag: FlagView) -> None:
            if flag.flag_id not in seen_flag_ids:
                seen_flag_ids.add(flag.flag_id)
                flags.append(flag)

        self._eval_trgs519_asbestos(
            visit_id=visit_id,
            compiled=compiled,
            records=records,
            intake=intake,
            vision_observations=vision_observations,
            add_flag=_add_flag,
            safety_locked=safety_locked_item_ids,
        )
        self._eval_vde4100_rules(
            visit_id=visit_id,
            compiled=compiled,
            records=records,
            vision_observations=vision_observations,
            add_flag=_add_flag,
            safety_locked=safety_locked_item_ids,
        )
        self._eval_enwg14a_rules(
            visit_id=visit_id,
            compiled=compiled,
            records=records,
            intake=intake,
            d3_batch=d3_batch,
            add_flag=_add_flag,
        )
        self._eval_ta_laerm_rules(
            visit_id=visit_id,
            compiled=compiled,
            records=records,
            intake=intake,
            add_flag=_add_flag,
        )
        self._eval_din378_r290(
            visit_id=visit_id,
            compiled=compiled,
            records=records,
            intake=intake,
            vision_observations=vision_observations,
            add_flag=_add_flag,
            safety_locked=safety_locked_item_ids,
        )
        self._eval_conflicts_and_retakes(
            visit_id=visit_id,
            compiled=compiled,
            records=records,
            vision_observations=vision_observations,
            add_flag=_add_flag,
        )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return RuleEvaluationResult(
            flags=flags,
            visibility_by_item=visibility_by_item,
            na_item_ids=na_item_ids,
            na_part_ids=na_part_ids,
            safety_locked_item_ids=safety_locked_item_ids,
            elapsed_ms=elapsed_ms,
        )

    def _compute_not_applicable(
        self,
        *,
        compiled: CompiledChecklist,
        records: dict[str, Any],
        intake: D1Intake | None,
        vision_observations: Sequence[VisionObservationPayload],
    ) -> tuple[set[str], set[str]]:
        na_items: set[str] = set()
        na_parts: set[str] = set()

        def _mark_canonical_na(canonical_key: str) -> None:
            for item_id, part_id in compiled.project_canonical_fact(canonical_key):
                na_items.add(item_id)
                if part_id is not None:
                    na_parts.add(part_id)
                meta = compiled.items_by_id.get(item_id)
                if meta is not None:
                    for part in meta.parts:
                        na_parts.add(part.part_id)

        # Rule NA-1: hp.has_solar_thermal == "No" -> solar thermal photo is not_applicable, NOT missing.
        solar_thermal_rec = records.get("hp.has_solar_thermal")
        solar_thermal_val = _record_value(solar_thermal_rec)
        if solar_thermal_val is not None and (
            is_no_value(solar_thermal_val)
            or str(solar_thermal_val).strip() == "7c454444-86a4-4995-8aac-2abdaa94133a"
        ):
            _mark_canonical_na("hp.solar_thermal_photo")
            if SOLAR_THERMAL_PHOTO_ITEM_ID in compiled.items_by_id:
                na_items.add(SOLAR_THERMAL_PHOTO_ITEM_ID)
                na_parts.add(SOLAR_THERMAL_PHOTO_PART_ID)

        # Rule NA-2: pv_grid.existing_pv_system == "No" -> existing PV details not_applicable.
        existing_pv_rec = records.get("pv_grid.existing_pv_system")
        existing_pv_val = _record_value(existing_pv_rec)
        if existing_pv_val is not None and is_no_value(existing_pv_val):
            details_rec = records.get("pv_grid.existing_pv_details")
            if _record_value(details_rec) is None:
                _mark_canonical_na("pv_grid.existing_pv_details")

        # Rule NA-3: pv_grid.meters_need_merging == "No" -> merged meter numbers not_applicable.
        merging_rec = records.get("pv_grid.meters_need_merging")
        merging_val = _record_value(merging_rec)
        if merging_val is not None and is_no_value(merging_val):
            merged_rec = records.get("pv_grid.merged_meter_numbers")
            if _record_value(merged_rec) is None:
                _mark_canonical_na("pv_grid.merged_meter_numbers")

        # Rule NA-4: Human-pinned explicit NOT_APPLICABLE markers on any canonical key.
        for key, rec in records.items():
            if _is_record_not_applicable(rec):
                _mark_canonical_na(key)

        # Rule NA-5: Out-of-scope technology blocks (only when no evidence exists for the item).
        if intake is not None:
            scope = set(intake.project_scope)
            observed_parts: set[str] = {
                pid for obs in vision_observations for pid in obs.detected_slot_part_ids
            }

            def _item_has_evidence(meta: CompiledItemMeta) -> bool:
                rec = records.get(meta.canonical_key)
                if rec is not None and _record_value(rec) is not None:
                    return True
                return any(part.part_id in observed_parts for part in meta.parts)

            if ProjectScope.HEAT_PUMP not in scope:
                for item_id, meta in compiled.items_by_id.items():
                    if meta.canonical_key.startswith(("hp.", "hp_grid.", "sig.hp_")) and not _item_has_evidence(meta):
                        na_items.add(item_id)
                        for part in meta.parts:
                            na_parts.add(part.part_id)

            if ProjectScope.PV not in scope:
                keep_hak = bool(scope.intersection({ProjectScope.HEAT_PUMP, ProjectScope.WALLBOX}))
                for item_id, meta in compiled.items_by_id.items():
                    if keep_hak and meta.canonical_key == "pv_grid.service_connection_box_photo":
                        continue
                    if meta.canonical_key.startswith(
                        ("pv.", "pv_grid.", "sig.pv_building", "sig.pv_roof")
                    ) and not _item_has_evidence(meta):
                        na_items.add(item_id)
                        for part in meta.parts:
                            na_parts.add(part.part_id)

        return na_items, na_parts

    def _eval_trgs519_asbestos(
        self,
        *,
        visit_id: str,
        compiled: CompiledChecklist,
        records: dict[str, Any],
        intake: D1Intake | None,
        vision_observations: Sequence[VisionObservationPayload],
        add_flag: Any,
        safety_locked: set[str],
    ) -> None:
        triggered = False
        reasons: list[str] = []
        provenance: list[ProvenanceBadge] = []

        is_pre_1993 = bool(
            intake is not None
            and (
                (intake.construction_year is not None and intake.construction_year < 1993)
                or intake.era_bucket in _PRE_1993_ERAS
            )
        )

        # Check structured VisionObservationPayload hazards & extracted facts.
        for obs in vision_observations:
            for hazard in obs.hazards_detected:
                if _matches_any(_ASBESTOS_POSITIVE_RE, hazard) and not _matches_any(
                    _ASBESTOS_NEGATION_RE, hazard
                ):
                    triggered = True
                    reasons.append(f"Vision hazard '{hazard}' on photo {obs.photo_id}")
                    provenance.append(_vision_badge(obs, f"Photo hazard: {hazard}"))
            for f_key, f_val in obs.extracted_facts.items():
                key_l = f_key.lower()
                text = f"{f_key}={f_val}"
                if "asbest" in key_l and is_yes_value(f_val):
                    triggered = True
                    reasons.append(f"Vision fact {f_key}=True on photo {obs.photo_id}")
                    provenance.append(_vision_badge(obs, f"Photo fact: {f_key}"))
                elif (
                    isinstance(f_val, str)
                    and _matches_any(_ASBESTOS_POSITIVE_RE, f_val)
                    and not _matches_any(_ASBESTOS_NEGATION_RE, f_val)
                ):
                    triggered = True
                    reasons.append(f"Vision fact '{text}' on photo {obs.photo_id}")
                    provenance.append(_vision_badge(obs, f"Photo observation: {f_val[:60]}"))

        # Check CanonicalFactStore records (hazards, roof facts, building notes).
        roof_keys = {
            "roof.asbestos_suspect",
            "roof.covering_material",
            "roof.tile_type",
            "pv.roof_tile_type",
            "pv.roof_surfaces_photos",
            "pv.roof_tile_photo",
            "building.more_info",
            "pv.other_customer_wishes",
        }
        for key, rec in records.items():
            if not (key in roof_keys or key.startswith("hazard.") or "asbest" in key.lower()):
                continue
            val = _record_value(rec)
            if ("asbest" in key.lower() or "trgs519" in key.lower()) and is_yes_value(val):
                triggered = True
                reasons.append(f"Fact {key}={val!r}")
                provenance.extend(record_provenance_badges(rec))
                continue
            if (
                key.startswith("hazard.")
                and _matches_any(_ASBESTOS_POSITIVE_RE, key)
                and not is_no_value(val)
            ):
                triggered = True
                reasons.append(f"Hazard fact {key}")
                provenance.extend(record_provenance_badges(rec))
                continue
            for text in _record_texts(rec):
                if _matches_any(_ASBESTOS_POSITIVE_RE, text) and not _matches_any(
                    _ASBESTOS_NEGATION_RE, text
                ):
                    triggered = True
                    reasons.append(f"Evidence in {key}: '{text[:80]}'")
                    provenance.extend(record_provenance_badges(rec))
                    break

        if not triggered:
            return

        roof_item_ids = _all_item_ids(
            compiled,
            "pv.roof_surfaces_photos",
            "pv.roof_tile_type",
            "pv.roof_tile_photo",
        )
        safety_locked.update(roof_item_ids)
        primary_item = roof_item_ids[0] if roof_item_ids else None
        era_note = " Pre-1993 building era increases TRGS 519 asbestos risk." if is_pre_1993 else ""
        detail = (
            "Statutory TRGS 519 asbestos / corrugated fibre-cement hazard detected: "
            + "; ".join(dict.fromkeys(reasons))
            + f".{era_note} Stop PV roof work clearance and commission certified laboratory "
            "asbestos testing (TRGS 519 / GefStoffV Anh. II Nr. 1). Cannot be AI-cleared."
        )
        add_flag(
            FlagView(
                flag_id=_make_flag_id(visit_id, "TRGS519-CORRUGATED", primary_item),
                visit_id=visit_id,
                reason=ReviewReason.HAZARD,
                severity="critical",
                title="TRGS 519 asbestos / corrugated fibre-cement roof hazard",
                detail=detail,
                item_id=primary_item,
                rule_code="TRGS519-CORRUGATED",
                provenance=provenance[:8],
            )
        )

    def _eval_vde4100_rules(
        self,
        *,
        visit_id: str,
        compiled: CompiledChecklist,
        records: dict[str, Any],
        vision_observations: Sequence[VisionObservationPayload],
        add_flag: Any,
        safety_locked: set[str],
    ) -> None:
        cabinet_photo_item = _first_item_id(compiled, "electrical.meter_cabinet_open_photo")
        cabinet_photo_parts = compiled.part_ids_for_canonical_key(
            "electrical.meter_cabinet_open_photo"
        )
        cabinet_photo_part = cabinet_photo_parts[0] if cabinet_photo_parts else None
        cabinet_replace_item = _first_item_id(compiled, "electrical.meter_cabinet_replacement")
        meter_change_item = _first_item_id(compiled, "pv_grid.meter_change_needed", "grid.meter_180_photo")

        electrical_texts: list[tuple[str, list[ProvenanceBadge]]] = []

        door_closed = False
        door_badges: list[ProvenanceBadge] = []

        latest_by_slot, latest_unassigned, active_photo_ids = _latest_observations_by_slot(
            vision_observations
        )
        superseded_photo_ids = {
            obs.photo_id
            for obs in vision_observations
            if obs.photo_id not in active_photo_ids
        }
        cabinet_clean_retake = any(
            (latest := latest_by_slot.get(pid)) is not None
            and not latest.door_closed_detected
            and not latest.retake_recommended
            for pid in cabinet_photo_parts
        )

        # Evaluate door_closed only on active (non-superseded) observations per slot.
        active_obs_list: list[VisionObservationPayload] = []
        seen_active_obs_ids: set[str] = set()
        for obs in [*latest_by_slot.values(), *latest_unassigned.values()]:
            if obs.photo_id not in seen_active_obs_ids:
                seen_active_obs_ids.add(obs.photo_id)
                active_obs_list.append(obs)

        for obs in active_obs_list:
            if obs.door_closed_detected:
                door_closed = True
                door_badges.append(_vision_badge(obs, "Meter cabinet door closed"))
            for hz in obs.hazards_detected:
                if _matches_any(_DOOR_CLOSED_RE, hz):
                    door_closed = True
                    door_badges.append(_vision_badge(obs, f"Photo hazard: {hz}"))
            for f_key, f_val in obs.extracted_facts.items():
                key_l = f_key.lower()
                if key_l in {"meter_cabinet.photo_open_verified", "electrical.meter_cabinet_open"} and is_no_value(f_val):
                    door_closed = True
                    door_badges.append(_vision_badge(obs, f"Photo fact: {f_key}"))
                if key_l in {"electrical.meter_cabinet_door_closed", "meter_cabinet.door_closed"} and is_yes_value(f_val):
                    door_closed = True
                    door_badges.append(_vision_badge(obs, f"Photo fact: {f_key}"))

        for obs in vision_observations:
            for hz in obs.hazards_detected:
                if _matches_any(_DOOR_CLOSED_RE, hz):
                    continue
                badge = [_vision_badge(obs, f"Photo hazard: {hz}")]
                electrical_texts.append((hz, badge))
            for f_key, f_val in obs.extracted_facts.items():
                key_l = f_key.lower()
                badge = [_vision_badge(obs, f"Photo fact: {f_key}")]
                if key_l in {"meter_cabinet.sls_present", "electrical.sls_present"} and is_no_value(f_val):
                    electrical_texts.append(("missing sls", badge))
                    continue
                if f_val is False or (isinstance(f_val, str) and is_no_value(f_val)):
                    # Never serialize falsy booleans/negatives like has_screw_fuses=False into hazard text.
                    continue
                if isinstance(f_val, bool):
                    electrical_texts.append((f_key, badge))
                else:
                    electrical_texts.append((f"{f_key}={f_val}", badge))

        for key, rec in records.items():
            key_l = key.lower()
            val = _record_value(rec)
            badges = record_provenance_badges(rec)
            if key_l in {"electrical.meter_cabinet_door_closed", "meter_cabinet.door_closed"} and is_yes_value(val):
                rec_photo_ids = {b.photo_id for b in badges if b.photo_id}
                if not (
                    cabinet_clean_retake
                    and (not rec_photo_ids or rec_photo_ids.issubset(superseded_photo_ids))
                ):
                    door_closed = True
                    door_badges.extend(badges)
            if key_l == "meter_cabinet.photo_open_verified" and is_no_value(val):
                rec_photo_ids = {b.photo_id for b in badges if b.photo_id}
                if not (
                    cabinet_clean_retake
                    and (not rec_photo_ids or rec_photo_ids.issubset(superseded_photo_ids))
                ):
                    door_closed = True
                    door_badges.extend(badges)
            if key_l == "meter_cabinet.sls_present" and is_no_value(val):
                electrical_texts.append(("missing sls", badges))
            if key_l == "meter_cabinet.apz_status" and isinstance(val, str) and val.lower() in {
                "apz_missing_retrofittable",
                "replacement_required",
                "missing",
                "absent",
            }:
                electrical_texts.append((f"apz_missing {val}", badges))
            if key_l == "electrical.earthing_upgrade_needed" and is_yes_value(val):
                electrical_texts.append(("tn-c missing earthing", badges))
            if key_l == "grid.meter_type" and isinstance(val, str) and "ferraris" in val.lower():
                electrical_texts.append(("ferraris_analog", badges))

            if key_l.startswith(("electrical.", "meter_cabinet.", "grid.", "pv_grid.", "hazard.")) or key_l == "building.more_info":
                if key_l.startswith("hazard.") and not is_no_value(val):
                    electrical_texts.append((key_l, badges))
                for txt in _record_texts(rec):
                    electrical_texts.append((txt, badges))

        # 1. VDE4100-OPENDOOR -> ReviewReason.DOOR_CLOSED
        if door_closed:
            if cabinet_photo_item:
                safety_locked.add(cabinet_photo_item)
            add_flag(
                FlagView(
                    flag_id=_make_flag_id(visit_id, "VDE4100-OPENDOOR", cabinet_photo_item),
                    visit_id=visit_id,
                    reason=ReviewReason.DOOR_CLOSED,
                    severity="warning",
                    title="Meter cabinet photographed with door closed",
                    detail=(
                        "Meter cabinet door is closed or interior is obstructed. "
                        "Retake photo with cabinet door fully open to inspect NAR, SLS switch, "
                        "busbars, and APZ/RfZ compartment (VDE-AR-N 4100)."
                    ),
                    item_id=cabinet_photo_item,
                    part_id=cabinet_photo_part,
                    rule_code="VDE4100-OPENDOOR",
                    provenance=door_badges[:6],
                )
            )

        def _collect_matches(pattern: re.Pattern[str]) -> tuple[list[str], list[ProvenanceBadge]]:
            hits: list[str] = []
            provs: list[ProvenanceBadge] = []
            for txt, badges in electrical_texts:
                if _matches_unnegated(pattern, txt):
                    hits.append(txt[:80])
                    provs.extend(badges)
            return list(dict.fromkeys(hits)), provs[:8]

        # 2. VDE4100-WOOD-BAKELITE (critical, safety-locked)
        wood_hits, wood_prov = _collect_matches(_WOOD_BAKELITE_RE)
        if wood_hits:
            for item_id in (cabinet_replace_item, cabinet_photo_item):
                if item_id:
                    safety_locked.add(item_id)
            add_flag(
                FlagView(
                    flag_id=_make_flag_id(visit_id, "VDE4100-WOOD-BAKELITE", cabinet_replace_item),
                    visit_id=visit_id,
                    reason=ReviewReason.HAZARD,
                    severity="critical",
                    title="Legacy wooden/Bakelite meter board requires VDE-AR-N 4100 replacement",
                    detail=(
                        "Detected non-compliant wooden/Bakelite meter board or open busbars: "
                        + "; ".join(wood_hits)
                        + ". Mandatory full meter cabinet replacement per VDE-AR-N 4100 / DIN VDE 0603."
                    ),
                    item_id=cabinet_replace_item,
                    rule_code="VDE4100-WOOD-BAKELITE",
                    provenance=wood_prov,
                )
            )

        # 3. VDE4100-SCREW-FUSE (critical, safety-locked)
        screw_hits, screw_prov = _collect_matches(_SCREW_FUSE_RE)
        if screw_hits:
            if cabinet_replace_item:
                safety_locked.add(cabinet_replace_item)
            add_flag(
                FlagView(
                    flag_id=_make_flag_id(visit_id, "VDE4100-SCREW-FUSE", cabinet_replace_item),
                    visit_id=visit_id,
                    reason=ReviewReason.HAZARD,
                    severity="critical",
                    title="Diazed/Neozed screw fuses or missing SLS breaker (VDE-AR-N 4100)",
                    detail=(
                        "Detected legacy screw fuses or missing 3-pole SLS selective main circuit breaker: "
                        + "; ".join(screw_hits)
                        + ". Meter cabinet upgrade with 35A/50A SLS and Type 1+2 SPD required."
                    ),
                    item_id=cabinet_replace_item,
                    rule_code="VDE4100-SCREW-FUSE",
                    provenance=screw_prov,
                )
            )

        # 4. VDE4100-FERRARIS (warning)
        ferraris_hits, ferraris_prov = _collect_matches(_FERRARIS_RE)
        if ferraris_hits:
            add_flag(
                FlagView(
                    flag_id=_make_flag_id(visit_id, "VDE4100-FERRARIS", meter_change_item),
                    visit_id=visit_id,
                    reason=ReviewReason.HAZARD,
                    severity="warning",
                    title="Analog Ferraris spinning-disc meter requires bidirectional meter swap",
                    detail=(
                        "Detected legacy black analog Ferraris meter: "
                        + "; ".join(ferraris_hits)
                        + ". Set 'Meter change needed = Yes' and request bidirectional meter (1.8.0/2.8.0)."
                    ),
                    item_id=meter_change_item,
                    rule_code="VDE4100-FERRARIS",
                    provenance=ferraris_prov,
                )
            )

        # 5. VDE4100-APZ-RFZ (warning)
        apz_hits, apz_prov = _collect_matches(_APZ_MISSING_RE)
        if apz_hits:
            add_flag(
                FlagView(
                    flag_id=_make_flag_id(visit_id, "VDE4100-APZ-RFZ", cabinet_replace_item),
                    visit_id=visit_id,
                    reason=ReviewReason.HAZARD,
                    severity="warning",
                    title="Missing APZ/RfZ smart-meter communication compartment (VDE-AR-N 4100)",
                    detail=(
                        "Missing APZ/RfZ space detected: "
                        + "; ".join(apz_hits)
                        + ". Verify local VNB TAB 2023 strictness and quote external APZ or cabinet upgrade."
                    ),
                    item_id=cabinet_replace_item,
                    rule_code="VDE4100-APZ-RFZ",
                    provenance=apz_prov,
                )
            )

        # 6. VDE4100-TNC (critical, safety-locked)
        tnc_hits, tnc_prov = _collect_matches(_TNC_RE)
        if tnc_hits:
            if cabinet_replace_item:
                safety_locked.add(cabinet_replace_item)
            add_flag(
                FlagView(
                    flag_id=_make_flag_id(visit_id, "VDE4100-TNC", cabinet_replace_item),
                    visit_id=visit_id,
                    reason=ReviewReason.HAZARD,
                    severity="critical",
                    title="Legacy 4-wire TN-C mains or missing equipotential bonding",
                    detail=(
                        "TN-C / earthing compliance issue detected: "
                        + "; ".join(tnc_hits)
                        + ". Verify PEN split and main equipotential bonding (DIN VDE 0100-410)."
                    ),
                    item_id=cabinet_replace_item,
                    rule_code="VDE4100-TNC",
                    provenance=tnc_prov,
                )
            )

    def _eval_enwg14a_rules(
        self,
        *,
        visit_id: str,
        compiled: CompiledChecklist,
        records: dict[str, Any],
        intake: D1Intake | None,
        d3_batch: CompiledDecisionBatch | None,
        add_flag: Any,
    ) -> None:
        has_controllable_scope = False
        controllable_devices: list[str] = []
        has_battery_in_scope = False
        if intake is not None:
            scope = set(intake.project_scope)
            if ProjectScope.HEAT_PUMP in scope:
                has_controllable_scope = True
                controllable_devices.append("heat pump")
            if ProjectScope.WALLBOX in scope:
                has_controllable_scope = True
                controllable_devices.append("wallbox")
            if ProjectScope.BATTERY in scope:
                has_battery_in_scope = True

        max_power_kw = 0.0
        battery_grid_charging = False
        for key, rec in records.items():
            key_l = key.lower()
            val = _record_value(rec)
            if key_l in {"battery.grid_charging", "battery.grid_charging_enabled"} and is_yes_value(val):
                battery_grid_charging = True
            if any(
                tok in key_l
                for tok in (
                    "elec_max_kw",
                    "wallbox_kw",
                    "battery_grid_charge_kw",
                    "battery_charge_kw",
                    "hp_elec_kw",
                    "load_kw",
                )
            ):
                if isinstance(val, (int, float)):
                    max_power_kw = max(max_power_kw, float(val))
                elif isinstance(val, str):
                    m = _KW_RE.search(val) or _NUMBER_RE.search(val)
                    if m:
                        max_power_kw = max(max_power_kw, float(m.group(1).replace(",", ".")))
            elif key_l in {"pv.other_customer_wishes", "hp.boiler_room_notes", "building.more_info"}:
                for txt in _record_texts(rec):
                    txt_l = txt.lower()
                    is_non_battery_load = any(
                        w in txt_l
                        for w in ("wallbox", "11 kw", "11kw", "22 kw", "22kw", "wärmepumpe", "heat pump")
                    )
                    is_grid_charge_battery = any(
                        w in txt_l for w in ("speicher", "battery")
                    ) and any(w in txt_l for w in ("grid", "netz", "charge", "lade"))
                    if is_non_battery_load or is_grid_charge_battery:
                        for m in _KW_RE.finditer(txt):
                            kw = float(m.group(1).replace(",", "."))
                            if kw > 4.2:
                                max_power_kw = max(max_power_kw, kw)
                                has_controllable_scope = True
                                if is_grid_charge_battery:
                                    battery_grid_charging = True

        if has_battery_in_scope and (battery_grid_charging or max_power_kw > 4.2):
            has_controllable_scope = True
            if "battery storage" not in controllable_devices:
                controllable_devices.append("battery storage")

        if not has_controllable_scope and max_power_kw <= 4.2:
            return

        enwg_item = _first_item_id(compiled, "grid.enwg_14a_module")
        enwg_rec = records.get("grid.enwg_14a_module") or records.get("grid.enwg14a_module")
        ctrl_rec = records.get("grid.control_box_connection")
        enwg_val = _record_value(enwg_rec)
        ctrl_val = _record_value(ctrl_rec)

        vnb_note = ""
        if d3_batch is not None and d3_batch.vnb_name:
            vnb_note = f" (VNB: {d3_batch.vnb_name})"

        dynamic_modul2_part_ids: set[str] = set(_ENWG14A_MODUL2_PART_IDS)
        for item_id in compiled.item_ids_for_canonical_key("grid.enwg_14a_module"):
            meta = compiled.items_by_id.get(item_id)
            if meta is not None:
                for part in meta.parts:
                    if _ENWG14A_MODUL2_RE.search(part.label):
                        dynamic_modul2_part_ids.add(part.part_id)

        enwg_str = enwg_val.strip() if isinstance(enwg_val, str) else ""
        is_modul2 = bool(
            enwg_str
            and (
                enwg_str in dynamic_modul2_part_ids
                or _ENWG14A_MODUL2_RE.search(enwg_str)
            )
        )
        free_slots_rec = records.get("meter_cabinet.free_slots")
        free_slots_val = _record_value(free_slots_rec)
        has_second_slot = (
            (isinstance(free_slots_val, (int, float)) and free_slots_val >= 1)
            or is_yes_value(free_slots_val)
        )

        # Fire ENWG14A-CONTROLLABLE if § 14a module or control box choice is not yet confirmed,
        # OR explicit controllable draw > 4.2 kW was reported without full confirmation.
        if enwg_val is None or ctrl_val is None:
            devices_desc = ", ".join(controllable_devices) or f"controllable load ({max_power_kw:.1f} kW)"
            add_flag(
                FlagView(
                    flag_id=_make_flag_id(visit_id, "ENWG14A-CONTROLLABLE", enwg_item),
                    visit_id=visit_id,
                    reason=ReviewReason.D3_SUPPOSITION,
                    severity="warning",
                    title="§ 14a EnWG controllable load (>4.2 kW) registration check",
                    detail=(
                        f"Planned {devices_desc} is subject to § 14a EnWG / BK6-22-300 (>4.2 kW){vnb_note}. "
                        "Confirm § 14a EnWG Module 1 vs Module 2 and VNB control-box interface "
                        "(EEBUS digital vs Relay contact); Module 2 requires a dedicated 2nd meter slot."
                    ),
                    item_id=enwg_item,
                    rule_code="ENWG14A-CONTROLLABLE",
                    provenance=(
                        record_provenance_badges(enwg_rec) + record_provenance_badges(ctrl_rec)
                    )[:6],
                )
            )

        if is_modul2 and not has_second_slot:
            add_flag(
                FlagView(
                    flag_id=_make_flag_id(visit_id, "ENWG14A-MODUL2-METER", enwg_item),
                    visit_id=visit_id,
                    reason=ReviewReason.D3_SUPPOSITION,
                    severity="warning",
                    title="§ 14a EnWG Module 2 requires dedicated second meter slot",
                    detail=(
                        f"Customer selected § 14a EnWG Module 2{vnb_note}, which mandates a separate "
                        "meter slot for the controllable consumption device. Verify a free 2nd meter "
                        "field in the cabinet or switch to Module 1 flat grid-fee discount."
                    ),
                    item_id=enwg_item,
                    rule_code="ENWG14A-MODUL2-METER",
                    provenance=record_provenance_badges(enwg_rec)[:6],
                )
            )

    def _eval_ta_laerm_rules(
        self,
        *,
        visit_id: str,
        compiled: CompiledChecklist,
        records: dict[str, Any],
        intake: D1Intake | None,
        add_flag: Any,
    ) -> None:
        if intake is not None and ProjectScope.HEAT_PUMP not in intake.project_scope:
            return

        exact_candidates: list[float] = []
        bucket_candidates: list[float] = []
        provenance: list[ProvenanceBadge] = []

        if intake is not None and intake.hp_neighbour_distance_m is not None:
            exact_candidates.append(float(intake.hp_neighbour_distance_m))
            provenance.append(
                ProvenanceBadge(
                    source_type="d1_intake",
                    source_id=f"d1:{visit_id}",
                    label=f"D1 intake neighbour distance: {intake.hp_neighbour_distance_m:.1f} m",
                    confidence=0.95,
                )
            )

        _bucket_labels = {
            "< 5 m",
            "<5m",
            "lt_5m",
            "under 5 m",
            "under 5m",
            "5-10 m",
            "5-10m",
            "5_to_10m",
            "5 to 10 m",
            "10-20 m",
            "10-20m",
            "10_to_20m",
            "10 to 20 m",
            "20-50 m",
            "20-50m",
            "20_to_50m",
            "20 to 50 m",
            "> 50 m",
            ">50m",
            "gt_50m",
            "detached (> 50 m)",
            "detached",
        }

        for key in (
            "hp.neighbour_distance_m",
            "hp.distance_to_neighbour",
            "hp.neighbour_distance_bucket",
        ):
            rec = records.get(key)
            if rec is None:
                continue
            raw_val = _record_value(rec)
            parsed = parse_distance_m(raw_val)
            if parsed is None:
                continue
            is_bucket = key == "hp.neighbour_distance_bucket" or (
                isinstance(raw_val, str) and raw_val.strip().lower() in _bucket_labels
            )
            if is_bucket:
                bucket_candidates.append(parsed)
            else:
                exact_candidates.append(parsed)
            provenance.extend(record_provenance_badges(rec))

        # Prefer exact numeric neighbour distance over bucket midpoint estimates.
        if exact_candidates:
            distance_m = min(exact_candidates)
        elif bucket_candidates:
            distance_m = min(bucket_candidates)
        else:
            return

        placement = intake.hp_placement if intake is not None else "single_wall"
        refl_rec = records.get("hp.outdoor_reflection_geometry")
        refl_val = str(_record_value(refl_rec) or "").lower()
        if "corner" in refl_val:
            placement = "corner"
        elif "free" in refl_val:
            placement = "free_field"
        elif "wall" in refl_val or "facade" in refl_val:
            placement = "single_wall"

        lwa_night_db = DEFAULT_UNMITIGATED_LWA_NIGHT_DB
        if intake is not None and intake.hp_archetype_id:
            lwa_night_db = _HP_ARCHETYPE_LWA_NIGHT_DB.get(
                intake.hp_archetype_id.strip().lower(),
                lwa_night_db,
            )
        for lwa_key in ("hp.lwa_night_db", "hp.archetype_lwa_night_db"):
            lwa_rec = records.get(lwa_key)
            lwa_val = _record_value(lwa_rec)
            if isinstance(lwa_val, (int, float)) and not isinstance(lwa_val, bool) and 25.0 <= float(lwa_val) <= 85.0:
                lwa_night_db = float(lwa_val)
                break

        area_limit_night_db = DEFAULT_WA_NIGHT_LIMIT_DB
        zone_label = "WA"
        for z_key in ("hp.night_limit_db", "hp.ta_laerm_limit_db"):
            z_rec = records.get(z_key)
            z_val = _record_value(z_rec)
            if isinstance(z_val, (int, float)) and not isinstance(z_val, bool) and 30.0 <= float(z_val) <= 50.0:
                area_limit_night_db = float(z_val)
                zone_label = "WR" if area_limit_night_db <= DEFAULT_WR_NIGHT_LIMIT_DB else "WA"
                break
        if zone_label == "WA":
            for z_key in ("hp.area_type", "hp.ta_laerm_zone", "building.zoning", "building.area_type"):
                z_rec = records.get(z_key)
                if z_rec is None:
                    continue
                for txt in _record_texts(z_rec):
                    low_txt = txt.lower()
                    if re.search(r"\b(?:wr|reines\s+wohngebiet|35\s*db)\b", low_txt):
                        area_limit_night_db = DEFAULT_WR_NIGHT_LIMIT_DB
                        zone_label = "WR"
                        break
                if zone_label == "WR":
                    break

        ta = compute_ta_laerm_margin(
            distance_m=distance_m,
            lwa_night_db=lwa_night_db,
            placement=placement,
            area_limit_night_db=area_limit_night_db,
        )

        margin_db = float(ta["margin_db"])
        wr_margin_db = float(ta["wr_margin_db"])
        if margin_db >= TA_LAERM_WARNING_MARGIN_DB and wr_margin_db >= 0.0:
            return

        severity: Literal["warning", "critical"] = "critical" if margin_db < 0.0 else "warning"
        reason = ReviewReason.HAZARD if severity == "critical" else ReviewReason.D3_SUPPOSITION
        rule_code = "TALAERM-WA-40DB"
        dist_item = _first_item_id(
            compiled,
            "hp.neighbour_distance_bucket",
            "hp.outdoor_unit_location_photo",
        )
        add_flag(
            FlagView(
                flag_id=_make_flag_id(visit_id, rule_code, dist_item),
                visit_id=visit_id,
                reason=reason,
                severity=severity,
                title=f"TA Laerm acoustic risk at {distance_m:.1f} m (margin {margin_db:+.1f} dB(A))",
                detail=(
                    f"Outdoor heat pump distance {distance_m:.1f} m ({placement}, K0={ta['k0_db']:.0f} dB, "
                    f"L_WA={lwa_night_db:.1f} dB(A)) yields {ta['immission_db']:.1f} dB(A) night immission vs "
                    f"{ta['area_limit_night_db']:.0f} dB(A) {zone_label} limit "
                    f"(margin {margin_db:+.1f} dB(A), WR 35 dB(A) margin {wr_margin_db:+.1f} dB(A)). "
                    + (
                        "CRITICAL (limit exceeded): verify low-noise HP archetype <=45 dB(A), silent night mode, "
                        "or relocate outdoor unit."
                        if severity == "critical"
                        else "WARNING (tight WA margin or WR 35 dB(A) exceeded): verify reflection walls and specify quiet night-mode schedule."
                    )
                ),
                item_id=dist_item,
                rule_code=rule_code,
                provenance=provenance[:6],
            )
        )

    def _eval_din378_r290(
        self,
        *,
        visit_id: str,
        compiled: CompiledChecklist,
        records: dict[str, Any],
        intake: D1Intake | None,
        vision_observations: Sequence[VisionObservationPayload],
        add_flag: Any,
        safety_locked: set[str],
    ) -> None:
        triggered = False
        reasons: list[str] = []
        provenance: list[ProvenanceBadge] = []

        for obs in vision_observations:
            for hz in obs.hazards_detected:
                if _has_unnegated_r290_hazard(hz, require_r290_context=False):
                    triggered = True
                    reasons.append(f"Vision hazard '{hz}' on photo {obs.photo_id}")
                    provenance.append(_vision_badge(obs, f"Photo hazard: {hz}"))
            for f_key, f_val in obs.extracted_facts.items():
                key_l = f_key.lower()
                if (
                    "r290" in key_l
                    and any(tok in key_l for tok in ("violation", "hazard", "risk", "schutzbereich", "zone"))
                    and is_yes_value(f_val)
                ):
                    triggered = True
                    reasons.append(f"Vision fact {f_key}=True on photo {obs.photo_id}")
                    provenance.append(_vision_badge(obs, f"Photo fact: {f_key}"))
                elif (
                    isinstance(f_val, str)
                    and any(tok in key_l for tok in ("hp", "outdoor", "r290", "hazard", "safety"))
                    and _has_unnegated_r290_hazard(
                        f_val,
                        require_r290_context=("r290" not in key_l and "din378" not in key_l),
                    )
                ):
                    triggered = True
                    reasons.append(f"Vision fact '{f_key}={f_val}' on photo {obs.photo_id}")
                    provenance.append(_vision_badge(obs, f"Photo observation: {f_val[:60]}"))

        r290_keys = {
            "hp.r290_safety_zone_violation",
            "hp.outdoor_area_notes",
            "hp.outdoor_location_notes",
            "hp.outdoor_unit_location_photo",
        }
        hp_in_scope = intake is None or ProjectScope.HEAT_PUMP in intake.project_scope
        for key, rec in records.items():
            key_l = key.lower()
            val = _record_value(rec)
            if _R290_ZONE_FACT == key_l and is_yes_value(val):
                triggered = True
                reasons.append(f"Fact {key}={val!r}")
                provenance.extend(record_provenance_badges(rec))
                continue
            if (
                key_l.startswith("hazard.")
                and _has_unnegated_r290_hazard(key_l, require_r290_context=False)
                and not is_no_value(val)
            ):
                triggered = True
                reasons.append(f"Hazard fact {key}")
                provenance.extend(record_provenance_badges(rec))
                continue
            if hp_in_scope and (key_l in r290_keys or key_l.startswith("hazard.")):
                for txt in _record_texts(rec):
                    if _has_unnegated_r290_hazard(
                        txt,
                        require_r290_context=not key_l.startswith("hazard."),
                    ):
                        triggered = True
                        reasons.append(f"Evidence in {key}: '{txt[:80]}'")
                        provenance.extend(record_provenance_badges(rec))
                        break

        if not triggered:
            return

        outdoor_items = _all_item_ids(
            compiled,
            "hp.outdoor_unit_location_photo",
            "hp.outdoor_area_notes",
        )
        safety_locked.update(outdoor_items)
        primary_item = outdoor_items[0] if outdoor_items else None
        add_flag(
            FlagView(
                flag_id=_make_flag_id(visit_id, "DIN378-R290-SCHUTZBEREICH", primary_item),
                visit_id=visit_id,
                reason=ReviewReason.HAZARD,
                severity="critical",
                title="R290 propane safety zone (Schutzbereich) violation near opening/lightwell/drain",
                detail=(
                    "DIN EN 378 / VDMA 24020-3 R290 safety zone hazard detected: "
                    + "; ".join(dict.fromkeys(reasons))
                    + ". Relocate R290 outdoor heat pump unit >=1 m from cellar lightwells, "
                    "drains, windows, and ignition sources, or specify non-R290 refrigerant. "
                    "Cannot be AI-cleared."
                ),
                item_id=primary_item,
                rule_code="DIN378-R290-SCHUTZBEREICH",
                provenance=provenance[:8],
            )
        )

    def _eval_conflicts_and_retakes(
        self,
        *,
        visit_id: str,
        compiled: CompiledChecklist,
        records: dict[str, Any],
        vision_observations: Sequence[VisionObservationPayload],
        add_flag: Any,
    ) -> None:
        for key, rec in records.items():
            linked = list(getattr(rec, "linked_item_ids", None) or [])
            if not linked:
                linked = compiled.item_ids_for_canonical_key(key)
            primary_item = linked[0] if linked else None
            badges = record_provenance_badges(rec)
            slug = _SLUG_RE.sub("-", key.upper()).strip("-")[:32]

            if bool(getattr(rec, "post_edit_conflict", False)):
                pinned = getattr(rec, "human_pinned_value", None)
                active_cands = _active_candidates(rec)
                conflict_ids = list(getattr(rec, "conflict_fact_ids", None) or [])
                newest_val = None
                if conflict_ids:
                    for cand in reversed(active_cands):
                        if getattr(cand, "fact_id", None) == conflict_ids[-1]:
                            newest_val = getattr(cand, "value", None)
                            break
                if newest_val is None:
                    non_human = [
                        c
                        for c in active_cands
                        if str(getattr(c, "source_type", "")).lower() != "human_edit"
                    ]
                    if non_human:
                        newest_val = getattr(non_human[-1], "value", None)
                    elif active_cands:
                        newest_val = getattr(active_cands[-1], "value", None)
                add_flag(
                    FlagView(
                        flag_id=_make_flag_id(visit_id, f"POST-EDIT-{slug}", primary_item),
                        visit_id=visit_id,
                        reason=ReviewReason.POST_EDIT_EVIDENCE_CONFLICT,
                        severity="warning",
                        title=f"New evidence conflicts with human-locked value for {key}",
                        detail=(
                            f"Human-pinned value {pinned!r} for '{key}' is preserved, "
                            f"but later evidence reported {newest_val!r}. Review and confirm or unlock."
                        ),
                        item_id=primary_item,
                        rule_code=f"POST-EDIT-{slug}",
                        provenance=badges[:8],
                    )
                )
            elif str(getattr(rec, "status", "")) == "conflict":
                cand_vals = list(
                    dict.fromkeys(
                        str(getattr(c, "value", ""))
                        for c in _active_candidates(rec)
                        if getattr(c, "value", None) is not None
                        and str(getattr(c, "value", "")) != _NOT_APPLICABLE_SENTINEL
                    )
                )
                add_flag(
                    FlagView(
                        flag_id=_make_flag_id(visit_id, f"CONFLICT-{slug}", primary_item),
                        visit_id=visit_id,
                        reason=ReviewReason.CONFLICT,
                        severity="warning",
                        title=f"Cross-modal evidence conflict on {key}",
                        detail=(
                            f"Conflicting values detected for '{key}': "
                            + " vs ".join(cand_vals or ["<unknown>"])
                            + ". Consultant verification required."
                        ),
                        item_id=primary_item,
                        rule_code=f"CONFLICT-{slug}",
                        provenance=badges[:8],
                    )
                )

        # Photo quality retake flags from structured VisionObservationPayload (latest per slot).
        part_to_item: dict[str, str] = {}
        for item_id, meta in compiled.items_by_id.items():
            for part in meta.parts:
                part_to_item[part.part_id] = item_id

        latest_by_slot, latest_unassigned, _ = _latest_observations_by_slot(vision_observations)
        emitted_retake_photos: set[str] = set()

        for slot_part_id, obs in latest_by_slot.items():
            if not obs.retake_recommended:
                continue
            if obs.photo_id in emitted_retake_photos:
                continue
            emitted_retake_photos.add(obs.photo_id)
            target_item = part_to_item.get(slot_part_id)
            add_flag(
                FlagView(
                    flag_id=_make_flag_id(visit_id, f"RETAKE-{obs.photo_id}", target_item),
                    visit_id=visit_id,
                    reason=ReviewReason.RETAKE_RECOMMENDED,
                    severity="warning",
                    title=f"Photo retake recommended ({obs.photo_id})",
                    detail=(
                        f"Vision QA flagged photo '{obs.photo_id}' for retake "
                        f"(quality_scores={obs.quality_scores}). Capture a clearer, unobstructed shot."
                    ),
                    item_id=target_item,
                    part_id=slot_part_id,
                    rule_code="PHOTO-RETAKE",
                    provenance=[_vision_badge(obs, "Photo QA retake recommended")],
                )
            )

        for obs in latest_unassigned.values():
            if not obs.retake_recommended or obs.photo_id in emitted_retake_photos:
                continue
            emitted_retake_photos.add(obs.photo_id)
            add_flag(
                FlagView(
                    flag_id=_make_flag_id(visit_id, f"RETAKE-{obs.photo_id}", None),
                    visit_id=visit_id,
                    reason=ReviewReason.RETAKE_RECOMMENDED,
                    severity="warning",
                    title=f"Photo retake recommended ({obs.photo_id})",
                    detail=(
                        f"Vision QA flagged photo '{obs.photo_id}' for retake "
                        f"(quality_scores={obs.quality_scores}). Capture a clearer, unobstructed shot."
                    ),
                    item_id=None,
                    part_id=None,
                    rule_code="PHOTO-RETAKE",
                    provenance=[_vision_badge(obs, "Photo QA retake recommended")],
                )
            )
