"""Batched `gemini-decision-1` confidence & adjudication engine with hard safety invariants.

Combines:
- Pass 1: Compiled ClickHouse D3 `gemini-decision-1` checks against serialized
  `CanonicalFactStore` + `VisionObservationPayload` summaries (plus optional photo bytes).
- Pass 2: Single batched adjudication call (<=300 parallel questions, <=64 char
  prefixed keys `mc_`, `dr_`, `v_`, `m_`, alphabetical-safe `"other"` catch-all)
  for multi-source conflict adjudication (`mc_<idx>`) and non-statutory D3
  supposition checks (`dr_<rule_code>`).
- Deterministic evidence-feature fusion:
      C_e = p_dec1(e) * q_e * w_s(c)
      C_fused = min(0.99, 1 - prod(1 - C_e))
  with tau_fill = 0.82 (standard) / 0.90 (grid-compliance fields).
- Hard code invariants with zero exceptions:
  1. `visible == False` -> `FieldStatus.HIDDEN`
  2. `item_type == "Signature"` -> ALWAYS `FieldStatus.NEEDS_HUMAN` +
     `ReviewReason.SIGNATURE_REQUIRED` (unless explicitly signed by a human)
  3. `item_id in na_item_ids` -> `FieldStatus.NOT_APPLICABLE`
  4. `FieldStatus.FILLED` ONLY when `len(evidence_fact_ids) >= 1` AND every
     `fact_id` exists in `CanonicalFactStore` (never D3 priors)
  5. Statutory hazards (`safety_locked_item_ids`) are NEVER AI-cleared to safe
- ClickHouse `log_decision_event(...)` telemetry per question with `call_id`,
  `is_first_in_call`, and cost saved vs `$0.045/call` baseline.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
import unicodedata
import uuid
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from app.adapters.protocols import ClickHouseStoreProtocol
from app.clients.gemini import build_decision_media_block, decide, decide_async
from app.config import MODEL_DECISION
from app.contracts.common import D3InsightTier, FieldStatus, ReviewReason
from app.contracts.d2_ingest import VisionObservationPayload
from app.contracts.ui_views import (
    CompiledDecisionBatch,
    CompiledDecisionQuestion,
    D1Intake,
    FlagView,
    PipelineStageTrace,
)
from app.pipeline.checklist_compiler import CompiledChecklist, CompiledItemMeta
from app.pipeline.rules_dag import (
    RuleEvaluationResult,
    extract_fact_records,
    is_yes_value,
    match_checkbox_part_ids,
    match_radio_part_id,
)
from app.security import is_pii_key, redact_pii_text

if TYPE_CHECKING:
    from app.adapters.clickhouse_store import ClickHouseStore
    from app.pipeline.facts import CanonicalFactStore, FactCandidate

log = logging.getLogger("adjudicator")

# Decision-1 batching and key hygiene limits.
MAX_QUESTIONS_PER_CALL = 300
MAX_QUESTION_KEY_LEN = 64

# Calibrated fill thresholds.
TAU_FILL_STANDARD = 0.82
TAU_FILL_GRID_COMPLIANCE = 0.90
TAU_CONFLICT_OVERRIDE = 0.92

# Cost telemetry constants for live ClickHouse 10-bin ECE & Cost Saved dashboard.
DECISION1_USD_PER_1K_INPUT_TOKENS = 0.0001
BASELINE_ALL_LLM_COST_PER_CALL_USD = 0.045

HIGH_THRESHOLD_KEYS: frozenset[str] = frozenset(
    {
        "grid.meter_number",
        "grid.customer_dob",
        "grid.enwg_14a_module",
        "grid.control_box_connection",
        "grid.meter_location",
        "grid.meter_180_photo",
        "grid.power_of_attorney_photo",
        "electrical.meter_cabinet_replacement",
        "electrical.meter_cabinet_number",
        "electrical.meter_cabinet_open_photo",
        "pv_grid.meter_change_needed",
        "pv_grid.meters_need_merging",
        "pv_grid.merged_meter_numbers",
        "pv_grid.existing_pv_system",
        "hp_grid.apply_for_meter",
    }
)

_VISUAL_PRIORITY_PREFIXES: tuple[str, ...] = (
    "electrical.",
    "meter_cabinet.",
    "grid.meter_",
    "pv.roof_",
    "pv.scaffolding_area",
    "pv_grid.service_connection",
    "hp.current_heating",
    "hp.indoor_unit",
    "hp.outdoor_unit",
    "hp.wall_penetration",
)

_STATUTORY_NON_CLEARABLE_PREFIXES: tuple[str, ...] = (
    "TRGS519",
    "VDE4100-WOOD",
    "VDE4100-SCREW",
    "VDE4100-OPENDOOR",
    "VDE4100-TNC",
    "DIN378-R290",
)

# High-stakes / cross-modal conflict keys that must stay NEEDS_HUMAN + CONFLICT for human review.
_CONFLICT_PRESERVE_KEYS: frozenset[str] = frozenset(
    {
        "hp.hot_water_supply",
        "hot_water.tank_present",
        "electrical.meter_cabinet_replacement",
        "pv.roof_asbestos_suspect",
        "roof.asbestos_suspect",
    }
)

_PHOTO_QUALITY_PART_KEYS: tuple[tuple[str, str], ...] = (
    ("photo_quality.no_reflections", "no distracting reflections"),
    ("photo_quality.good_brightness", "correct brightness"),
    ("photo_quality.no_fingers_shadows", "no fingers, shadows"),
    ("photo_quality.multiple_angles", "different angles"),
)

_KEY_SANITIZE_RE = re.compile(r"[^a-zA-Z0-9_-]+")


class ItemDecision(BaseModel):
    """Final adjudicated state for one Reonic ChecklistItem UUID."""

    item_id: str
    canonical_key: str | None = None
    status: FieldStatus
    value: Any = None
    selected_part_id: str | None = None
    checked_part_ids: list[str] = Field(default_factory=list)
    attachment_ids_by_part: dict[str, list[str]] = Field(default_factory=dict)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    review_reasons: list[ReviewReason] = Field(default_factory=list)
    evidence_fact_ids: list[str] = Field(default_factory=list)
    winning_rule: str = "no_evidence"
    note: str | None = None


class AdjudicationResult(BaseModel):
    """Complete output of `Decision1Adjudicator.adjudicate(...)`."""

    item_decisions: dict[str, ItemDecision] = Field(default_factory=dict)
    decision_traces: list[PipelineStageTrace] = Field(default_factory=list)
    decision_events_logged: int = Field(default=0, ge=0)
    flags: list[FlagView] = Field(default_factory=list)
    raw_decision_answers: dict[str, dict[str, Any]] = Field(default_factory=dict)


def threshold_for_canonical_key(canonical_key: str | None) -> float:
    """Return calibrated auto-fill threshold tau_fill (0.90 grid-compliance vs 0.82 standard)."""
    if canonical_key and canonical_key in HIGH_THRESHOLD_KEYS:
        return TAU_FILL_GRID_COMPLIANCE
    return TAU_FILL_STANDARD


def source_weight(source_type: str, canonical_key: str | None = None) -> float:
    """Deterministic source reliability weight w_s(c) in [0.0, 1.0].

    D3 priors strictly receive weight 0.0 and may never ground a FILLED item.
    """
    st = source_type.strip().lower()
    if st == "d3_prior":
        return 0.0
    if st == "human_edit":
        return 1.0
    is_visual_key = bool(canonical_key and canonical_key.startswith(_VISUAL_PRIORITY_PREFIXES))
    if st in {"photo", "vision_observation"}:
        return 0.98 if is_visual_key else 0.94
    if st in {"transcript", "voice_note"}:
        return 0.90 if is_visual_key else 0.95
    if st == "chat":
        return 0.93
    if st == "d1_intake":
        return 0.92
    return 0.85


def compute_candidate_quality(candidate: FactCandidate | Any) -> float:
    """Deterministic evidence quality factor q_e in [0.0, 1.0] for one FactCandidate."""
    quality = 1.0
    if bool(getattr(candidate, "hedged", False)):
        quality *= 0.72
    q_flags = [str(f).lower() for f in (getattr(candidate, "quality_flags", None) or [])]
    if any("door_closed" in f for f in q_flags):
        return 0.0
    if any(
        tok in f
        for f in q_flags
        for tok in ("blur", "glare", "obstruct", "low_light", "retake", "illegible")
    ):
        quality *= 0.65
    canonical_key = str(getattr(candidate, "canonical_key", "") or "")
    speaker_role = str(getattr(candidate, "speaker_role", "unknown") or "unknown").lower()
    if speaker_role == "homeowner" and canonical_key.startswith(("electrical.", "meter_cabinet.")):
        quality *= 0.88
    return round(max(0.0, min(1.0, quality)), 4)


def fuse_evidence_confidence(evidence_features: Sequence[tuple[float, float, float]]) -> float:
    """Fuse per-evidence `(p_dec1, q_e, w_s)` tuples via noisy-OR corroboration.

    C_e = clamp(p_dec1 * q_e * w_s, 0.0, 0.99)
    C_fused = min(0.99, 1.0 - prod(1.0 - C_e))
    """
    if not evidence_features:
        return 0.0
    complement = 1.0
    for p_dec1, q_e, w_s in evidence_features:
        c_e = max(0.0, min(0.99, float(p_dec1) * float(q_e) * float(w_s)))
        complement *= 1.0 - c_e
    return round(min(0.99, max(0.0, 1.0 - complement)), 4)


def _sanitize_prefixed_key(prefix: str, raw: str, used: set[str]) -> str:
    """Construct a unique `<= 64 char` prefixed key (`mc_`, `dr_`, `v_`, `m_`)."""
    body = _KEY_SANITIZE_RE.sub("_", raw.strip()).strip("_") or "q"
    if body.startswith(prefix):
        base = body[:MAX_QUESTION_KEY_LEN]
    else:
        base = f"{prefix}{body}"[:MAX_QUESTION_KEY_LEN]
    candidate = base
    counter = 1
    while candidate in used:
        suffix = f"_{counter}"
        candidate = f"{base[: MAX_QUESTION_KEY_LEN - len(suffix)]}{suffix}"
        counter += 1
    used.add(candidate)
    return candidate


def _sanitize_option_desc(raw: str, max_len: int = 240) -> str:
    """Strip control characters, newlines, and tabs from untrusted option values for descriptions."""
    chars: list[str] = []
    for ch in raw:
        if unicodedata.category(ch) in {"Cc", "Cf"} or ch.isspace():
            chars.append(" ")
        else:
            chars.append(ch)
    cleaned = " ".join("".join(chars).split()).strip()
    return cleaned[:max_len]


def _normalize_choice_criteria(options: Sequence[str]) -> list[str]:
    """Ensure choice criteria are sorted alphabetically with an alphabetical-safe `'other'` catch-all."""
    cleaned: list[str] = []
    seen: set[str] = set()
    other_label: str | None = None
    for opt in options:
        text = str(opt).strip()
        if not text:
            continue
        low = text.lower()
        if low == "other" or low.startswith("other:"):
            if other_label is None:
                other_label = text
            continue
        if low not in seen:
            seen.add(low)
            cleaned.append(text)
    cleaned.sort(key=str.lower)
    cleaned.append(other_label or "other")
    return cleaned


def _extract_answer_label_and_prob(
    q_type: str,
    answer: Mapping[str, Any],
) -> tuple[str, float]:
    """Parse `(predicted_label, predicted_prob)` from a `gemini.decide()` answer entry."""
    ans_type = str(answer.get("type") or q_type).lower()
    if ans_type == "choice":
        label = str(answer.get("choice") or "other")
        probs = answer.get("probabilities")
        if isinstance(probs, Mapping) and label in probs:
            prob = float(probs[label])
        else:
            prob = float(answer.get("confidence", 0.5))
        return label, max(0.0, min(1.0, prob))
    if ans_type == "score":
        score_val = float(answer.get("score", 0.0))
        prob = float(answer.get("confidence", 0.5))
        return f"score:{score_val:.2f}", max(0.0, min(1.0, prob))
    noul_val = float(answer.get("noul", 0.5))
    label = "yes" if noul_val >= 0.5 else "no"
    prob = noul_val if noul_val >= 0.5 else 1.0 - noul_val
    return label, max(0.0, min(1.0, prob))


def _has_fact_id(fact_store: Any, fact_id: str) -> bool:
    if not fact_id or fact_store is None:
        return False
    if hasattr(fact_store, "has_fact_id") and callable(fact_store.has_fact_id):
        return bool(fact_store.has_fact_id(fact_id))
    if hasattr(fact_store, "get_candidate") and callable(fact_store.get_candidate):
        return fact_store.get_candidate(fact_id) is not None
    for rec in extract_fact_records(fact_store).values():
        if getattr(rec, "resolved_fact_id", None) == fact_id:
            return True
        for cand in getattr(rec, "candidates", None) or []:
            if getattr(cand, "fact_id", None) == fact_id:
                return True
    return False


def _get_candidate(fact_store: Any, fact_id: str) -> Any | None:
    if not fact_id or fact_store is None:
        return None
    if hasattr(fact_store, "get_candidate") and callable(fact_store.get_candidate):
        return fact_store.get_candidate(fact_id)
    for rec in extract_fact_records(fact_store).values():
        for cand in getattr(rec, "candidates", None) or []:
            if getattr(cand, "fact_id", None) == fact_id:
                return cand
    return None


def _active_candidates(rec: Any) -> list[Any]:
    if rec is None:
        return []
    if hasattr(rec, "active_candidates") and callable(rec.active_candidates):
        return list(rec.active_candidates())
    return list(getattr(rec, "candidates", None) or [])


def _is_not_applicable_record(rec: Any) -> bool:
    if rec is None:
        return False
    if bool(getattr(rec, "not_applicable", False)):
        return True
    pinned = getattr(rec, "human_pinned_value", None)
    return isinstance(pinned, str) and pinned.strip().lower() in {
        "__not_applicable__",
        "not_applicable",
    }


def _is_d3_prior_candidate(cand: Any) -> bool:
    return str(getattr(cand, "source_type", "")).strip().lower() == "d3_prior"


def _serialize_decision_context(
    *,
    visit_id: str,
    records: dict[str, Any],
    vision_observations: Sequence[VisionObservationPayload],
    intake: D1Intake | None,
) -> str:
    """Serialize structured CanonicalFactStore + VisionObservationPayload summaries for decision-1."""
    facts_summary: list[dict[str, Any]] = []
    for key in sorted(records):
        rec = records[key]
        cands_brief = []
        for cand in (getattr(rec, "candidates", None) or [])[:6]:
            cands_brief.append(
                {
                    "fact_id": getattr(cand, "fact_id", None),
                    "source_type": getattr(cand, "source_type", None),
                    "value": getattr(cand, "value", None),
                    "confidence": getattr(cand, "confidence", None),
                    "hedged": bool(getattr(cand, "hedged", False)),
                    "speaker_role": getattr(cand, "speaker_role", None),
                    "quote": str(getattr(cand, "quote", "") or "")[:160],
                    "quality_flags": list(getattr(cand, "quality_flags", None) or []),
                }
            )
        facts_summary.append(
            {
                "canonical_key": key,
                "status": getattr(rec, "status", "resolved"),
                "resolved_value": getattr(rec, "resolved_value", None),
                "locked_by_user": bool(getattr(rec, "locked_by_user", False)),
                "post_edit_conflict": bool(getattr(rec, "post_edit_conflict", False)),
                "candidates": cands_brief,
            }
        )

    vision_summary = [
        {
            "photo_id": obs.photo_id,
            "detected_slot_part_ids": list(obs.detected_slot_part_ids),
            "extracted_facts": dict(obs.extracted_facts),
            "quality_scores": dict(obs.quality_scores),
            "hazards_detected": list(obs.hazards_detected),
            "door_closed_detected": obs.door_closed_detected,
            "retake_recommended": obs.retake_recommended,
            "confidence": obs.confidence,
        }
        for obs in vision_observations
    ]

    intake_summary: dict[str, Any] = {}
    if intake is not None:
        intake_summary = {
            "postal_code": intake.postal_code,
            "construction_year": intake.construction_year,
            "era_bucket": intake.era_bucket.value if intake.era_bucket else None,
            "project_scope": [s.value for s in intake.project_scope],
            "building_type": intake.building_type.value,
            "hp_neighbour_distance_m": intake.hp_neighbour_distance_m,
            "hp_placement": intake.hp_placement,
        }

    payload = {
        "visit_id": visit_id,
        "intake": intake_summary,
        "canonical_facts": facts_summary,
        "vision_observations": vision_summary,
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _build_decision_input(
    context_text: str,
    include_photo_bytes: Sequence[tuple[bytes, str]],
) -> str | list[dict[str, Any]]:
    if not include_photo_bytes:
        return context_text
    blocks: list[dict[str, Any]] = [{"type": "text", "text": context_text}]
    for data, mime_type in include_photo_bytes:
        blocks.append(build_decision_media_block(data, mime_type))
    return blocks


def _chunk_questions(
    questions: Mapping[str, dict[str, Any]],
    chunk_size: int = MAX_QUESTIONS_PER_CALL,
) -> list[dict[str, dict[str, Any]]]:
    items = list(questions.items())
    return [
        dict(items[idx : idx + chunk_size])
        for idx in range(0, len(items), chunk_size)
    ]


class Decision1Adjudicator:
    """Runs batched `gemini-decision-1` adjudication, noisy-OR fusion, and hard safety invariants."""

    def __init__(self, ch_store: ClickHouseStore | ClickHouseStoreProtocol) -> None:
        self.ch_store = ch_store

    def _resolve_thresholds(self) -> tuple[float, float]:
        """Resolve dynamic conformal fill thresholds from ClickHouse with safe lower clamps."""
        tau_std = TAU_FILL_STANDARD
        tau_grid = TAU_FILL_GRID_COMPLIANCE
        getter = getattr(self.ch_store, "get_calibrated_thresholds", None)
        if callable(getter):
            try:
                res = getter()
                if isinstance(res, Mapping):
                    if res.get("tau_fill_standard") is not None:
                        tau_std = float(res["tau_fill_standard"])
                    if res.get("tau_fill_grid") is not None:
                        tau_grid = float(res["tau_fill_grid"])
            except Exception:  # noqa: BLE001 — fall back to static thresholds if ClickHouse calibration query fails
                tau_std = TAU_FILL_STANDARD
                tau_grid = TAU_FILL_GRID_COMPLIANCE
        tau_std = round(max(0.80, min(1.0, tau_std)), 4)
        tau_grid = round(max(0.88, min(1.0, tau_grid)), 4)
        return tau_std, tau_grid

    def _log_batch_events(
        self,
        *,
        visit_id: str,
        stage: str,
        resp: Mapping[str, Any],
        questions: Mapping[str, Mapping[str, Any]],
        key_by_qid: Mapping[str, str] | None = None,
    ) -> int:
        """Log every question in a `gemini-decision-1` call to ClickHouse for ECE & Cost Saved."""
        call_id = str(uuid.uuid4())
        model_name = str(resp.get("model") or MODEL_DECISION)
        usage = resp.get("usage") or {}
        input_tokens = int(usage.get("input_tokens") or 0)
        output_tokens = int(usage.get("output_tokens") or 0)
        latency_ms = int(resp.get("latency_ms") or 0)
        answers = resp.get("answers") or {}

        call_cost_usd = round(
            (input_tokens / 1000.0) * DECISION1_USD_PER_1K_INPUT_TOKENS, 8
        )
        logged = 0
        for idx, (q_id, q_spec) in enumerate(questions.items()):
            q_type = str(q_spec.get("type", "noul")).lower()
            ans = answers.get(q_id)
            if isinstance(ans, Mapping):
                pred_label, pred_prob = _extract_answer_label_and_prob(q_type, ans)
            else:
                pred_label, pred_prob = "unknown", 0.5
            # Zero-PII gate: never send raw homeowner PII or contact text to ClickHouse telemetry.
            canonical_key = (key_by_qid or {}).get(q_id, "")
            if is_pii_key(q_id) or (canonical_key and is_pii_key(canonical_key)):
                safe_label = "[REDACTED]"
            else:
                safe_label = redact_pii_text(str(pred_label))
            is_first = idx == 0
            self.ch_store.log_decision_event(
                call_id=call_id,
                visit_id=visit_id,
                model_name=model_name,
                stage=stage,
                question_id=q_id,
                question_type=q_type,
                predicted_label=safe_label,
                predicted_prob=pred_prob,
                is_first_in_call=is_first,
                call_latency_ms=latency_ms,
                input_tokens=input_tokens if is_first else 0,
                output_tokens=output_tokens if is_first else 0,
                cost_usd=call_cost_usd if is_first else 0.0,
                baseline_all_llm_cost_usd=(
                    BASELINE_ALL_LLM_COST_PER_CALL_USD if is_first else 0.0
                ),
            )
            logged += 1
        return logged

    def _prepare_pass1_questions(
        self,
        d3_batch: CompiledDecisionBatch | None,
    ) -> tuple[dict[str, dict[str, Any]], dict[str, CompiledDecisionQuestion]]:
        if d3_batch is None or not d3_batch.questions:
            return {}, {}
        questions: dict[str, dict[str, Any]] = {}
        key_to_q: dict[str, CompiledDecisionQuestion] = {}
        used_keys: set[str] = set()

        for q in d3_batch.questions:
            prefix = "v_" if q.always_on_safety or q.q_type != "score" else "m_"
            q_key = _sanitize_prefixed_key(prefix, q.q_id, used_keys)
            questions[q_key] = q.to_gemini_question_dict()
            key_to_q[q_key] = q
        return questions, key_to_q

    def _prepare_pass2_questions(
        self,
        *,
        records: dict[str, Any],
        d3_batch: CompiledDecisionBatch | None,
    ) -> tuple[
        dict[str, dict[str, Any]],
        dict[str, tuple[str, dict[str, str]]],
        dict[str, tuple[str, str]],
        dict[str, str],
    ]:
        """Build single batched Pass 2 questions (`mc_`, `dr_`, `m_`), capped at <=300."""
        questions: dict[str, dict[str, Any]] = {}
        mc_map: dict[str, tuple[str, dict[str, str]]] = {}
        dr_map: dict[str, tuple[str, str]] = {}
        m_map: dict[str, str] = {}
        used_keys: set[str] = set()

        # 1. Multi-source conflict adjudication (mc_<idx>)
        mc_idx = 0
        for key in sorted(records):
            rec = records[key]
            if bool(getattr(rec, "locked_by_user", False)) or _is_not_applicable_record(rec):
                continue
            if str(getattr(rec, "status", "")) != "conflict":
                continue
            if len(questions) >= MAX_QUESTIONS_PER_CALL:
                break

            unique_vals: list[str] = []
            seen_low: set[str] = set()
            for cand in _active_candidates(rec):
                c_val = getattr(cand, "value", None)
                if c_val is None:
                    continue
                val_str = str(c_val).strip()
                if not val_str:
                    continue
                low = val_str.lower()
                if low not in seen_low:
                    seen_low.add(low)
                    unique_vals.append(val_str)

            if len(unique_vals) < 2:
                continue
            unique_vals.sort(key=str.lower)
            option_to_value: dict[str, str] = {}
            choice_criteria: dict[str, str] = {}
            for opt_idx, val_str in enumerate(unique_vals[:254]):
                opt_key = f"opt_{opt_idx}"
                safe_desc = _sanitize_option_desc(val_str)
                option_to_value[opt_key] = val_str
                choice_criteria[opt_key] = f"Site evidence best supports value: {safe_desc}"
            choice_criteria["other"] = "None of the conflicting values can be safely confirmed."
            choice_criteria = {
                opt_k: choice_criteria[opt_k]
                for opt_k in sorted(choice_criteria, key=lambda s: s.encode("utf-8"))
            }
            q_key = _sanitize_prefixed_key("mc_", f"{mc_idx}", used_keys)
            mc_idx += 1
            questions[q_key] = {
                "type": "choice",
                "instructions": (
                    f"Resolve conflicting evidence for canonical field '{key}'. "
                    "Choose the best-supported option based on site evidence, or 'other' "
                    "if the conflict cannot be safely resolved."
                ),
                "criteria": choice_criteria,
            }
            mc_map[q_key] = (key, option_to_value)

        # 2. Non-statutory D3 supposition checks (dr_<rule_code>)
        if d3_batch is not None and not d3_batch.silent_by_default:
            for card in d3_batch.insights:
                if len(questions) >= MAX_QUESTIONS_PER_CALL:
                    break
                if card.tier not in {
                    D3InsightTier.SUPPOSITION_CHECK,
                    D3InsightTier.RISK_PRIOR,
                    D3InsightTier.VNB_TAB_PROFILE,
                }:
                    continue
                rule_code = card.d3_fact_id.replace("d3:", "")
                if rule_code.startswith(_STATUTORY_NON_CLEARABLE_PREFIXES):
                    continue
                q_key = _sanitize_prefixed_key("dr_", rule_code.lower(), used_keys)
                questions[q_key] = {
                    "type": "noul",
                    "instructions": (
                        f"Does the collected site evidence positively confirm the D3 supposition "
                        f"'{card.title}' ({card.action_prompt[:140]})?"
                    ),
                    "criteria": {
                        "true_description": (
                            "Positive site evidence confirms this regional D3 supposition."
                        ),
                    },
                }
                dr_map[q_key] = (card.d3_fact_id, rule_code)

        # 3. Uncertain / moderate-confidence candidate verification (m_<idx>)
        m_idx = 0
        for key in sorted(records):
            if len(questions) >= MAX_QUESTIONS_PER_CALL:
                break
            rec = records[key]
            if bool(getattr(rec, "locked_by_user", False)) or _is_not_applicable_record(rec):
                continue
            status = str(getattr(rec, "status", ""))
            if status not in {"resolved", "uncertain"}:
                continue
            conf = float(getattr(rec, "confidence", 0.0) or 0.0)
            if conf <= 0.0 or conf >= 0.92:
                continue
            val = getattr(rec, "resolved_value", None)
            if val is None:
                continue
            q_key = _sanitize_prefixed_key("m_", f"{m_idx}", used_keys)
            m_idx += 1
            questions[q_key] = {
                "type": "noul",
                "instructions": (
                    f"Is the extracted value {str(val)[:80]!r} for field '{key}' "
                    "clearly and unambiguously supported by the visit evidence?"
                ),
                "criteria": {
                    "true_description": (
                        f"Visit evidence unambiguously supports {key} = {str(val)[:60]}"
                    ),
                },
            }
            m_map[q_key] = key

        return questions, mc_map, dr_map, m_map

    def adjudicate(
        self,
        visit_id: str,
        compiled: CompiledChecklist,
        fact_store: CanonicalFactStore | Any,
        rules_result: RuleEvaluationResult,
        d3_batch: CompiledDecisionBatch | None = None,
        vision_observations: Sequence[VisionObservationPayload] = (),
        include_photo_bytes: Sequence[tuple[bytes, str]] = (),
        intake: D1Intake | None = None,
        human_signed_item_ids: set[str] | None = None,
        model: str | None = None,
    ) -> AdjudicationResult:
        """Execute Pass 1 & Pass 2 `gemini-decision-1` adjudication + fusion + hard invariants."""
        records = extract_fact_records(fact_store)
        context_text = _serialize_decision_context(
            visit_id=visit_id,
            records=records,
            vision_observations=vision_observations,
            intake=intake,
        )
        decision_input = _build_decision_input(context_text, include_photo_bytes)
        resolved_model = model or MODEL_DECISION

        traces: list[PipelineStageTrace] = []
        raw_answers: dict[str, dict[str, Any]] = {}
        events_logged = 0
        pass1_mock = False
        pass2_mock = False

        # --- Pass 1: Compiled ClickHouse D3 Decision-1 Questions (only when photos are attached) ---
        pass1_questions, pass1_map = self._prepare_pass1_questions(d3_batch)
        pass1_key_by_qid = {
            q_key: q_spec.canonical_key
            for q_key, q_spec in pass1_map.items()
            if q_spec.canonical_key
        }
        pass2_questions, mc_map, dr_map, m_map = self._prepare_pass2_questions(
            records=records,
            d3_batch=d3_batch,
        )
        # Pass 2 questions come from the records, not from pass 1 answers, so every
        # decision call of both passes runs concurrently; answers are consumed in order.
        p1_chunks = list(_chunk_questions(pass1_questions)) if pass1_questions and include_photo_bytes else []
        p2_chunks = list(_chunk_questions(pass2_questions)) if pass2_questions else []
        pool = ThreadPoolExecutor(max_workers=max(1, min(4, len(p1_chunks) + len(p2_chunks))))
        p1_futures = [pool.submit(decide, decision_input, c, model=resolved_model) for c in p1_chunks]
        p2_futures = [pool.submit(decide, decision_input, c, model=resolved_model) for c in p2_chunks]

        if pass1_questions and include_photo_bytes:
            t0 = time.perf_counter()
            try:
                for chunk, fut in zip(p1_chunks, p1_futures, strict=True):
                    resp = fut.result()
                    pass1_mock = pass1_mock or bool(resp.get("mock", False))
                    for q_id, ans in (resp.get("answers") or {}).items():
                        if isinstance(ans, Mapping):
                            raw_answers[q_id] = dict(ans)
                    events_logged += self._log_batch_events(
                        visit_id=visit_id,
                        stage="pass1_d3_checks",
                        resp=resp,
                        questions=chunk,
                        key_by_qid=pass1_key_by_qid,
                    )
                traces.append(
                    PipelineStageTrace(
                        stage="decision1_pass1_d3",
                        status="ok",
                        elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                        model_used=resolved_model,
                        detail=f"questions={len(pass1_questions)} mock={pass1_mock}",
                    )
                )
            except Exception as exc:  # noqa: BLE001 — degrade to deterministic rules instead of HTTP 500 on Gemini outage
                log.warning("adjudicator pass1_fallback error=%s", type(exc).__name__)
                traces.append(
                    PipelineStageTrace(
                        stage="decision1_pass1_d3",
                        status="fallback",
                        elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                        model_used=resolved_model,
                        detail=f"error={type(exc).__name__}",
                    )
                )
        else:
            traces.append(
                PipelineStageTrace(
                    stage="decision1_pass1_d3",
                    status="skipped",
                    elapsed_ms=0.0,
                    model_used=resolved_model,
                    detail=(
                        "no_photo_bytes_attached"
                        if pass1_questions and not include_photo_bytes
                        else "no_compiled_d3_questions"
                    ),
                )
            )

        # --- Pass 2: Single Batched Conflict + D3 Supposition + Evidence Support ---
        pass2_key_by_qid: dict[str, str] = {
            **{q_key: c_key for q_key, (c_key, _opts) in mc_map.items()},
            **m_map,
        }
        if pass2_questions:
            t1 = time.perf_counter()
            try:
                for chunk, fut in zip(p2_chunks, p2_futures, strict=True):
                    resp = fut.result()
                    pass2_mock = pass2_mock or bool(resp.get("mock", False))
                    for q_id, ans in (resp.get("answers") or {}).items():
                        if isinstance(ans, Mapping):
                            raw_answers[q_id] = dict(ans)
                    events_logged += self._log_batch_events(
                        visit_id=visit_id,
                        stage="pass2_adjudication",
                        resp=resp,
                        questions=chunk,
                        key_by_qid=pass2_key_by_qid,
                    )
                traces.append(
                    PipelineStageTrace(
                        stage="decision1_pass2_adjudication",
                        status="ok",
                        elapsed_ms=round((time.perf_counter() - t1) * 1000.0, 3),
                        model_used=resolved_model,
                        detail=(
                            f"questions={len(pass2_questions)} mc={len(mc_map)} "
                            f"dr={len(dr_map)} m={len(m_map)} mock={pass2_mock}"
                        ),
                    )
                )
            except Exception as exc:  # noqa: BLE001 — degrade to deterministic rules instead of HTTP 500 on Gemini outage
                log.warning("adjudicator pass2_fallback error=%s", type(exc).__name__)
                traces.append(
                    PipelineStageTrace(
                        stage="decision1_pass2_adjudication",
                        status="fallback",
                        elapsed_ms=round((time.perf_counter() - t1) * 1000.0, 3),
                        model_used=resolved_model,
                        detail=f"error={type(exc).__name__}",
                    )
                )
        else:
            traces.append(
                PipelineStageTrace(
                    stage="decision1_pass2_adjudication",
                    status="skipped",
                    elapsed_ms=0.0,
                    model_used=resolved_model,
                    detail="no_conflicts_or_suppositions",
                )
            )
        pool.shutdown(wait=False)

        return self._finalize_adjudication(
            visit_id=visit_id,
            compiled=compiled,
            fact_store=fact_store,
            records=records,
            rules_result=rules_result,
            d3_batch=d3_batch,
            vision_observations=vision_observations,
            include_photo_bytes=include_photo_bytes,
            human_signed_item_ids=human_signed_item_ids or set(),
            pass1_map=pass1_map,
            mc_map=mc_map,
            dr_map=dr_map,
            m_map=m_map,
            raw_answers=raw_answers,
            pass1_mock=pass1_mock,
            pass2_mock=pass2_mock,
            traces=traces,
            events_logged=events_logged,
        )

    async def adjudicate_async(
        self,
        visit_id: str,
        compiled: CompiledChecklist,
        fact_store: CanonicalFactStore | Any,
        rules_result: RuleEvaluationResult,
        d3_batch: CompiledDecisionBatch | None = None,
        vision_observations: Sequence[VisionObservationPayload] = (),
        include_photo_bytes: Sequence[tuple[bytes, str]] = (),
        intake: D1Intake | None = None,
        human_signed_item_ids: set[str] | None = None,
        model: str | None = None,
        semaphore: asyncio.Semaphore | None = None,
    ) -> AdjudicationResult:
        """Async counterpart to `adjudicate(...)` using `gemini.decide_async`."""
        records = extract_fact_records(fact_store)
        context_text = _serialize_decision_context(
            visit_id=visit_id,
            records=records,
            vision_observations=vision_observations,
            intake=intake,
        )
        decision_input = _build_decision_input(context_text, include_photo_bytes)
        resolved_model = model or MODEL_DECISION

        traces: list[PipelineStageTrace] = []
        raw_answers: dict[str, dict[str, Any]] = {}
        events_logged = 0
        pass1_mock = False
        pass2_mock = False

        pass1_questions, pass1_map = self._prepare_pass1_questions(d3_batch)
        pass1_key_by_qid = {
            q_key: q_spec.canonical_key
            for q_key, q_spec in pass1_map.items()
            if q_spec.canonical_key
        }
        if pass1_questions and include_photo_bytes:
            t0 = time.perf_counter()
            try:
                for chunk in _chunk_questions(pass1_questions):
                    resp = await decide_async(
                        decision_input, chunk, model=resolved_model, semaphore=semaphore
                    )
                    pass1_mock = pass1_mock or bool(resp.get("mock", False))
                    for q_id, ans in (resp.get("answers") or {}).items():
                        if isinstance(ans, Mapping):
                            raw_answers[q_id] = dict(ans)
                    events_logged += await asyncio.to_thread(
                        self._log_batch_events,
                        visit_id=visit_id,
                        stage="pass1_d3_checks",
                        resp=resp,
                        questions=chunk,
                        key_by_qid=pass1_key_by_qid,
                    )
                traces.append(
                    PipelineStageTrace(
                        stage="decision1_pass1_d3",
                        status="ok",
                        elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                        model_used=resolved_model,
                        detail=f"questions={len(pass1_questions)} mock={pass1_mock}",
                    )
                )
            except Exception as exc:  # noqa: BLE001 — degrade to deterministic rules instead of HTTP 500 on Gemini outage
                log.warning("adjudicator pass1_async_fallback error=%s", type(exc).__name__)
                traces.append(
                    PipelineStageTrace(
                        stage="decision1_pass1_d3",
                        status="fallback",
                        elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                        model_used=resolved_model,
                        detail=f"error={type(exc).__name__}",
                    )
                )
        else:
            traces.append(
                PipelineStageTrace(
                    stage="decision1_pass1_d3",
                    status="skipped",
                    elapsed_ms=0.0,
                    model_used=resolved_model,
                    detail=(
                        "no_photo_bytes_attached"
                        if pass1_questions and not include_photo_bytes
                        else "no_compiled_d3_questions"
                    ),
                )
            )

        pass2_questions, mc_map, dr_map, m_map = self._prepare_pass2_questions(
            records=records,
            d3_batch=d3_batch,
        )
        pass2_key_by_qid: dict[str, str] = {
            **{q_key: c_key for q_key, (c_key, _opts) in mc_map.items()},
            **m_map,
        }
        if pass2_questions:
            t1 = time.perf_counter()
            try:
                for chunk in _chunk_questions(pass2_questions):
                    resp = await decide_async(
                        decision_input, chunk, model=resolved_model, semaphore=semaphore
                    )
                    pass2_mock = pass2_mock or bool(resp.get("mock", False))
                    for q_id, ans in (resp.get("answers") or {}).items():
                        if isinstance(ans, Mapping):
                            raw_answers[q_id] = dict(ans)
                    events_logged += await asyncio.to_thread(
                        self._log_batch_events,
                        visit_id=visit_id,
                        stage="pass2_adjudication",
                        resp=resp,
                        questions=chunk,
                        key_by_qid=pass2_key_by_qid,
                    )
                traces.append(
                    PipelineStageTrace(
                        stage="decision1_pass2_adjudication",
                        status="ok",
                        elapsed_ms=round((time.perf_counter() - t1) * 1000.0, 3),
                        model_used=resolved_model,
                        detail=(
                            f"questions={len(pass2_questions)} mc={len(mc_map)} "
                            f"dr={len(dr_map)} m={len(m_map)} mock={pass2_mock}"
                        ),
                    )
                )
            except Exception as exc:  # noqa: BLE001 — degrade to deterministic rules instead of HTTP 500 on Gemini outage
                log.warning("adjudicator pass2_async_fallback error=%s", type(exc).__name__)
                traces.append(
                    PipelineStageTrace(
                        stage="decision1_pass2_adjudication",
                        status="fallback",
                        elapsed_ms=round((time.perf_counter() - t1) * 1000.0, 3),
                        model_used=resolved_model,
                        detail=f"error={type(exc).__name__}",
                    )
                )
        else:
            traces.append(
                PipelineStageTrace(
                    stage="decision1_pass2_adjudication",
                    status="skipped",
                    elapsed_ms=0.0,
                    model_used=resolved_model,
                    detail="no_conflicts_or_suppositions",
                )
            )

        return self._finalize_adjudication(
            visit_id=visit_id,
            compiled=compiled,
            fact_store=fact_store,
            records=records,
            rules_result=rules_result,
            d3_batch=d3_batch,
            vision_observations=vision_observations,
            include_photo_bytes=include_photo_bytes,
            human_signed_item_ids=human_signed_item_ids or set(),
            pass1_map=pass1_map,
            mc_map=mc_map,
            dr_map=dr_map,
            m_map=m_map,
            raw_answers=raw_answers,
            pass1_mock=pass1_mock,
            pass2_mock=pass2_mock,
            traces=traces,
            events_logged=events_logged,
        )

    def _finalize_adjudication(
        self,
        *,
        visit_id: str,
        compiled: CompiledChecklist,
        fact_store: Any,
        records: dict[str, Any],
        rules_result: RuleEvaluationResult,
        d3_batch: CompiledDecisionBatch | None,
        vision_observations: Sequence[VisionObservationPayload],
        include_photo_bytes: Sequence[tuple[bytes, str]],
        human_signed_item_ids: set[str],
        pass1_map: dict[str, CompiledDecisionQuestion],
        mc_map: dict[str, tuple[str, dict[str, str]]],
        dr_map: dict[str, tuple[str, str]],
        m_map: dict[str, str],
        raw_answers: dict[str, dict[str, Any]],
        pass1_mock: bool,
        pass2_mock: bool,
        traces: list[PipelineStageTrace],
        events_logged: int,
    ) -> AdjudicationResult:
        t_fuse = time.perf_counter()

        # Index Pass 2 evidence-support probabilities by canonical_key.
        m_prob_by_key: dict[str, float] = {}
        for q_key, canonical_key in m_map.items():
            ans = raw_answers.get(q_key)
            if ans is not None and not pass2_mock:
                m_prob_by_key[canonical_key] = float(ans.get("noul", 0.5))

        # Index Pass 2 conflict resolutions by canonical_key (live decision-1 only;
        # mock mode preserves NEEDS_HUMAN + CONFLICT to avoid hash-random flips).
        mc_choice_by_key: dict[str, tuple[str, float]] = {}
        for q_key, (canonical_key, opt_to_val) in mc_map.items():
            ans = raw_answers.get(q_key)
            if ans is None or pass2_mock:
                continue
            label, prob = _extract_answer_label_and_prob("choice", ans)
            if label != "other" and label in opt_to_val:
                mc_choice_by_key[canonical_key] = (opt_to_val[label], prob)

        # Index existing rules flags by item_id for fast reason propagation.
        rule_reasons_by_item: dict[str, list[ReviewReason]] = {}
        existing_rule_codes: set[str] = set()
        for flag in rules_result.flags:
            if flag.rule_code:
                existing_rule_codes.add(flag.rule_code)
            if flag.item_id:
                bucket = rule_reasons_by_item.setdefault(flag.item_id, [])
                if flag.reason not in bucket:
                    bucket.append(flag.reason)

        extra_flags: list[FlagView] = []

        # Live Pass 1 multimodal safety corroboration (never fires fake flags in mock mode).
        if not pass1_mock and include_photo_bytes:
            for q_key, q_spec in pass1_map.items():
                if not q_spec.always_on_safety or q_spec.rule_code in existing_rule_codes:
                    continue
                ans = raw_answers.get(q_key)
                if ans is None:
                    continue
                is_door = q_spec.rule_code == "VDE4100-OPENDOOR"
                noul_val = float(ans.get("noul", 0.0))
                instr_low = (q_spec.instructions or "").lower()
                # Updated seed_d3_clickhouse asks "door closed or interior obscured" (noul >= 0.85 -> DOOR_CLOSED).
                # Guard against legacy "door is open" wording (noul <= 0.15 -> DOOR_CLOSED).
                door_inverted_legacy = (
                    is_door
                    and "door is open" in instr_low
                    and not any(tok in instr_low for tok in ("closed", "obscured", "obstructed"))
                )
                hazard_prob = (1.0 - noul_val) if door_inverted_legacy else noul_val
                if q_spec.q_type == "noul" and hazard_prob >= 0.85:
                    target_item = q_spec.target_item_ids[0] if q_spec.target_item_ids else None
                    extra_flags.append(
                        FlagView(
                            flag_id=f"flag_{visit_id}_dec1_{q_spec.rule_code.lower()}",
                            visit_id=visit_id,
                            reason=ReviewReason.DOOR_CLOSED if is_door else ReviewReason.HAZARD,
                            severity="warning" if is_door else "critical",
                            title=f"Decision-1 safety check triggered ({q_spec.rule_code})",
                            detail=(
                                f"gemini-decision-1 detected positive evidence for {q_spec.rule_code} "
                                f"(p={hazard_prob:.2f}). Verify on site."
                            ),
                            item_id=target_item,
                            rule_code=q_spec.rule_code,
                        )
                    )
                    if target_item:
                        rule_reasons_by_item.setdefault(target_item, []).append(
                            ReviewReason.DOOR_CLOSED if is_door else ReviewReason.HAZARD
                        )

        # Live Pass 2 non-statutory D3 supposition checks (never fires on silent_by_default).
        if not pass2_mock and d3_batch is not None and not d3_batch.silent_by_default:
            card_by_id = {c.d3_fact_id: c for c in d3_batch.insights}
            for q_key, (d3_fact_id, rule_code) in dr_map.items():
                if rule_code in existing_rule_codes:
                    continue
                ans = raw_answers.get(q_key)
                if ans is None:
                    continue
                noul_p = float(ans.get("noul", 0.0))
                if noul_p >= 0.78:
                    card = card_by_id.get(d3_fact_id)
                    target_item = card.linked_item_ids[0] if (card and card.linked_item_ids) else None
                    extra_flags.append(
                        FlagView(
                            flag_id=f"flag_{visit_id}_d3sup_{rule_code.lower()}",
                            visit_id=visit_id,
                            reason=ReviewReason.D3_SUPPOSITION,
                            severity="warning",
                            title=card.title if card else f"D3 supposition confirmed ({rule_code})",
                            detail=(
                                f"gemini-decision-1 corroborated D3 supposition {rule_code} "
                                f"(p={noul_p:.2f}): {card.action_prompt if card else ''}"
                            ),
                            item_id=target_item,
                            d3_fact_id=d3_fact_id,
                            rule_code=rule_code,
                        )
                    )

        # Map VisionObservationPayload photos to ImagePart UUIDs.
        attachments_by_part: dict[str, list[str]] = {}
        retake_parts: set[str] = set()
        door_closed_parts: set[str] = set()
        for obs in vision_observations:
            for part_id in obs.detected_slot_part_ids:
                bucket = attachments_by_part.setdefault(part_id, [])
                if obs.photo_id not in bucket:
                    bucket.append(obs.photo_id)
                if obs.retake_recommended:
                    retake_parts.add(part_id)
                if obs.door_closed_detected:
                    door_closed_parts.add(part_id)

        # Build per-item decisions with deterministic fusion + hard code invariants.
        tau_std, tau_grid = self._resolve_thresholds()
        item_decisions: dict[str, ItemDecision] = {}
        for item_id, meta in compiled.items_by_id.items():
            decision = self._decide_single_item(
                meta=meta,
                fact_store=fact_store,
                records=records,
                rules_result=rules_result,
                rule_reasons=rule_reasons_by_item.get(item_id, []),
                attachments_by_part=attachments_by_part,
                retake_parts=retake_parts,
                door_closed_parts=door_closed_parts,
                human_signed_item_ids=human_signed_item_ids,
                m_prob_by_key=m_prob_by_key,
                mc_choice_by_key=mc_choice_by_key,
                tau_std=tau_std,
                tau_grid=tau_grid,
            )
            # Final hard-invariant gatekeeper (zero exceptions).
            decision = self._enforce_hard_invariants(
                meta=meta,
                decision=decision,
                fact_store=fact_store,
                records=records,
                rules_result=rules_result,
                human_signed_item_ids=human_signed_item_ids,
            )
            item_decisions[item_id] = decision

        traces.append(
            PipelineStageTrace(
                stage="evidence_fusion_and_invariants",
                status="ok",
                elapsed_ms=round((time.perf_counter() - t_fuse) * 1000.0, 3),
                model_used="deterministic",
                detail=(
                    f"items={len(item_decisions)} events_logged={events_logged} "
                    f"tau_std={tau_std:.3f} tau_grid={tau_grid:.3f}"
                ),
            )
        )

        return AdjudicationResult(
            item_decisions=item_decisions,
            decision_traces=traces,
            decision_events_logged=events_logged,
            flags=extra_flags,
            raw_decision_answers=raw_answers,
        )

    def _decide_single_item(
        self,
        *,
        meta: CompiledItemMeta,
        fact_store: Any,
        records: dict[str, Any],
        rules_result: RuleEvaluationResult,
        rule_reasons: list[ReviewReason],
        attachments_by_part: dict[str, list[str]],
        retake_parts: set[str],
        door_closed_parts: set[str],
        human_signed_item_ids: set[str],
        m_prob_by_key: dict[str, float],
        mc_choice_by_key: dict[str, tuple[str, float]],
        tau_std: float = TAU_FILL_STANDARD,
        tau_grid: float = TAU_FILL_GRID_COMPLIANCE,
    ) -> ItemDecision:
        item_id = meta.item_id
        canonical_key = meta.canonical_key
        visible = rules_result.visibility_by_item.get(item_id, True)

        # Invariant 1: hidden items
        if not visible:
            return ItemDecision(
                item_id=item_id,
                canonical_key=canonical_key,
                status=FieldStatus.HIDDEN,
                winning_rule="dag_hidden",
            )

        # Display-only items (Title, Description, etc.)
        if meta.is_display_only:
            return ItemDecision(
                item_id=item_id,
                canonical_key=canonical_key,
                status=FieldStatus.NOT_APPLICABLE,
                winning_rule="display_only",
            )

        # Invariant 3: not_applicable items
        if item_id in rules_result.na_item_ids:
            return ItemDecision(
                item_id=item_id,
                canonical_key=canonical_key,
                status=FieldStatus.NOT_APPLICABLE,
                winning_rule="deterministic_not_applicable",
            )

        # Invariant 2: Signature items (NEVER AI-signed)
        if meta.is_signature or meta.item_type == "Signature":
            rec = records.get(canonical_key)
            human_fact_ids = self._grounded_human_fact_ids(fact_store, rec)
            if item_id in human_signed_item_ids or (
                rec is not None and bool(getattr(rec, "locked_by_user", False)) and human_fact_ids
            ):
                signer_val = (
                    getattr(rec, "human_pinned_value", None)
                    or getattr(rec, "resolved_value", None)
                    or "signed"
                )
                return ItemDecision(
                    item_id=item_id,
                    canonical_key=canonical_key,
                    status=FieldStatus.FILLED if human_fact_ids else FieldStatus.NEEDS_HUMAN,
                    value=signer_val,
                    confidence=1.0 if human_fact_ids else None,
                    review_reasons=[] if human_fact_ids else [ReviewReason.SIGNATURE_REQUIRED],
                    evidence_fact_ids=human_fact_ids,
                    winning_rule="human_signature" if human_fact_ids else "signature_required",
                )
            return ItemDecision(
                item_id=item_id,
                canonical_key=canonical_key,
                status=FieldStatus.NEEDS_HUMAN,
                review_reasons=[ReviewReason.SIGNATURE_REQUIRED],
                winning_rule="signature_required",
            )

        # Special handling for Image items
        if meta.item_type == "Image":
            return self._decide_image_item(
                meta=meta,
                fact_store=fact_store,
                records=records,
                rule_reasons=rule_reasons,
                attachments_by_part=attachments_by_part,
                retake_parts=retake_parts,
                door_closed_parts=door_closed_parts,
                tau_std=tau_std,
                tau_grid=tau_grid,
            )

        # Special handling for grid.photo_quality_check Checkbox from D2Ingestor sub-keys
        if meta.item_type == "Checkbox" and canonical_key == "grid.photo_quality_check":
            pq_decision = self._decide_photo_quality_checkbox(
                meta=meta,
                fact_store=fact_store,
                records=records,
                rule_reasons=rule_reasons,
                tau_std=tau_std,
            )
            if pq_decision is not None:
                return pq_decision

        rec = records.get(canonical_key)
        if rec is None:
            return ItemDecision(
                item_id=item_id,
                canonical_key=canonical_key,
                status=FieldStatus.NEEDS_HUMAN if rule_reasons else FieldStatus.MISSING,
                review_reasons=list(dict.fromkeys(rule_reasons)),
                winning_rule="rule_flag_only" if rule_reasons else "no_evidence",
            )

        # Collect grounded non-D3-prior active candidates from CanonicalFactStore.
        if _is_not_applicable_record(rec):
            return ItemDecision(
                item_id=item_id,
                canonical_key=canonical_key,
                status=FieldStatus.NOT_APPLICABLE,
                winning_rule="human_not_applicable",
            )

        candidates = [
            c
            for c in _active_candidates(rec)
            if not _is_d3_prior_candidate(c)
            and _has_fact_id(fact_store, str(getattr(c, "fact_id", "")))
        ]
        all_fact_ids = list(
            dict.fromkeys(str(getattr(c, "fact_id", "")) for c in candidates if getattr(c, "fact_id", None))
        )

        # Post-edit conflict: preserve human-pinned value, NEVER silently overwrite.
        if bool(getattr(rec, "post_edit_conflict", False)):
            pinned_val = getattr(rec, "human_pinned_value", None)
            reasons = list(dict.fromkeys([ReviewReason.POST_EDIT_EVIDENCE_CONFLICT, *rule_reasons]))
            selected_part = (
                match_radio_part_id(meta, pinned_val) if meta.item_type == "Radio" else None
            )
            checked_parts = (
                match_checkbox_part_ids(meta, pinned_val) if meta.item_type == "Checkbox" else []
            )
            return ItemDecision(
                item_id=item_id,
                canonical_key=canonical_key,
                status=FieldStatus.NEEDS_HUMAN,
                value=pinned_val,
                selected_part_id=selected_part,
                checked_part_ids=checked_parts,
                confidence=float(getattr(rec, "confidence", 1.0) or 1.0),
                review_reasons=reasons,
                evidence_fact_ids=all_fact_ids,
                winning_rule="post_edit_conflict_preserved",
                note="Human-locked value preserved while newer evidence conflicts.",
            )

        # Human-locked value with no post-edit conflict.
        if bool(getattr(rec, "locked_by_user", False)) and getattr(rec, "human_pinned_value", None) is not None:
            pinned_val = getattr(rec, "human_pinned_value", None)
            selected_part = (
                match_radio_part_id(meta, pinned_val) if meta.item_type == "Radio" else None
            )
            checked_parts = (
                match_checkbox_part_ids(meta, pinned_val) if meta.item_type == "Checkbox" else []
            )
            return ItemDecision(
                item_id=item_id,
                canonical_key=canonical_key,
                status=FieldStatus.FILLED if all_fact_ids else FieldStatus.NEEDS_HUMAN,
                value=pinned_val,
                selected_part_id=selected_part,
                checked_part_ids=checked_parts,
                confidence=1.0,
                review_reasons=list(dict.fromkeys(rule_reasons)),
                evidence_fact_ids=all_fact_ids,
                winning_rule="human_edit_locked",
            )

        # Determine winning value and handle cross-modal conflict adjudication.
        rec_status = str(getattr(rec, "status", "resolved"))
        resolved_val = getattr(rec, "resolved_value", None)
        reasons = list(dict.fromkeys(rule_reasons))
        winning_rule = str(getattr(rec, "winning_rule", "evidence_fusion") or "evidence_fusion")

        if rec_status == "conflict":
            mc_override = mc_choice_by_key.get(canonical_key)
            can_auto_resolve = (
                mc_override is not None
                and mc_override[1] >= TAU_CONFLICT_OVERRIDE
                and item_id not in rules_result.safety_locked_item_ids
                and canonical_key not in _CONFLICT_PRESERVE_KEYS
            )
            if can_auto_resolve and mc_override is not None:
                resolved_val, override_prob = mc_override
                winning_rule = "decision1_conflict_resolved"
                fused_conf = round(min(0.99, override_prob), 4)
                reasons = [r for r in reasons if r != ReviewReason.CONFLICT]
            else:
                if ReviewReason.CONFLICT not in reasons:
                    reasons.insert(0, ReviewReason.CONFLICT)
                selected_part = (
                    match_radio_part_id(meta, resolved_val) if meta.item_type == "Radio" else None
                )
                checked_parts = (
                    match_checkbox_part_ids(meta, resolved_val)
                    if meta.item_type == "Checkbox"
                    else []
                )
                return ItemDecision(
                    item_id=item_id,
                    canonical_key=canonical_key,
                    status=FieldStatus.NEEDS_HUMAN,
                    value=resolved_val,
                    selected_part_id=selected_part,
                    checked_part_ids=checked_parts,
                    confidence=round(float(getattr(rec, "confidence", 0.5) or 0.5), 4),
                    review_reasons=reasons,
                    evidence_fact_ids=all_fact_ids,
                    winning_rule="unresolved_conflict",
                )
        else:
            # Deterministic Evidence-Feature Fusion:
            # C_e = p_dec1(e) * q_e * w_s(c), C_fused = min(0.99, 1 - prod(1 - C_e))
            supporting = self._supporting_candidates(candidates, resolved_val)
            p_override = m_prob_by_key.get(canonical_key)
            features: list[tuple[float, float, float]] = []
            for cand in supporting:
                cand_conf = float(getattr(cand, "confidence", 0.5) or 0.5)
                p_dec1 = p_override if p_override is not None else cand_conf
                q_e = compute_candidate_quality(cand)
                w_s = source_weight(str(getattr(cand, "source_type", "transcript")), canonical_key)
                features.append((p_dec1, q_e, w_s))
            fused_conf = fuse_evidence_confidence(features)
            all_fact_ids = list(
                dict.fromkeys(
                    str(getattr(c, "fact_id", ""))
                    for c in supporting
                    if getattr(c, "fact_id", None)
                )
            ) or all_fact_ids

        if resolved_val is None or not all_fact_ids:
            return ItemDecision(
                item_id=item_id,
                canonical_key=canonical_key,
                status=FieldStatus.NEEDS_HUMAN if reasons else FieldStatus.MISSING,
                review_reasons=reasons,
                winning_rule="no_grounded_evidence",
            )

        # Resolve part bindings for Radio / Checkbox items.
        selected_part_id: str | None = None
        checked_part_ids: list[str] = []
        if meta.item_type == "Radio":
            selected_part_id = match_radio_part_id(meta, resolved_val)
            if selected_part_id is None:
                if ReviewReason.LOW_CONFIDENCE not in reasons:
                    reasons.append(ReviewReason.LOW_CONFIDENCE)
                return ItemDecision(
                    item_id=item_id,
                    canonical_key=canonical_key,
                    status=FieldStatus.NEEDS_HUMAN,
                    value=resolved_val,
                    confidence=fused_conf,
                    review_reasons=reasons,
                    evidence_fact_ids=all_fact_ids,
                    winning_rule="unmapped_radio_option",
                )
        elif meta.item_type == "Checkbox":
            checked_part_ids = match_checkbox_part_ids(meta, resolved_val)

        tau = tau_grid if (canonical_key and canonical_key in HIGH_THRESHOLD_KEYS) else tau_std
        if fused_conf >= tau and not reasons:
            return ItemDecision(
                item_id=item_id,
                canonical_key=canonical_key,
                status=FieldStatus.FILLED,
                value=resolved_val,
                selected_part_id=selected_part_id,
                checked_part_ids=checked_part_ids,
                confidence=fused_conf,
                review_reasons=[],
                evidence_fact_ids=all_fact_ids,
                winning_rule=winning_rule,
            )

        if fused_conf < tau and ReviewReason.LOW_CONFIDENCE not in reasons:
            reasons.append(ReviewReason.LOW_CONFIDENCE)
        return ItemDecision(
            item_id=item_id,
            canonical_key=canonical_key,
            status=FieldStatus.NEEDS_HUMAN,
            value=resolved_val,
            selected_part_id=selected_part_id,
            checked_part_ids=checked_part_ids,
            confidence=fused_conf,
            review_reasons=reasons,
            evidence_fact_ids=all_fact_ids,
            winning_rule="below_tau_fill" if fused_conf < tau else winning_rule,
        )

    def _decide_image_item(
        self,
        *,
        meta: CompiledItemMeta,
        fact_store: Any,
        records: dict[str, Any],
        rule_reasons: list[ReviewReason],
        attachments_by_part: dict[str, list[str]],
        retake_parts: set[str],
        door_closed_parts: set[str],
        tau_std: float = TAU_FILL_STANDARD,
        tau_grid: float = TAU_FILL_GRID_COMPLIANCE,
    ) -> ItemDecision:
        item_attachments: dict[str, list[str]] = {}
        reasons = list(dict.fromkeys(rule_reasons))

        for part in meta.parts:
            photos = list(attachments_by_part.get(part.part_id, []))
            if photos:
                item_attachments[part.part_id] = photos
            if part.part_id in door_closed_parts and ReviewReason.DOOR_CLOSED not in reasons:
                reasons.append(ReviewReason.DOOR_CLOSED)
            if part.part_id in retake_parts and ReviewReason.RETAKE_RECOMMENDED not in reasons:
                reasons.append(ReviewReason.RETAKE_RECOMMENDED)

        # Also collect grounded fact IDs from CanonicalFactStore matching this image item or its photo_ids.
        photo_id_set = {pid for pids in item_attachments.values() for pid in pids}
        grounded_fact_ids: list[str] = []
        features: list[tuple[float, float, float]] = []

        rec = records.get(meta.canonical_key)
        if rec is not None:
            for cand in getattr(rec, "candidates", None) or []:
                fid = str(getattr(cand, "fact_id", "") or "")
                if fid and not _is_d3_prior_candidate(cand) and _has_fact_id(fact_store, fid):
                    grounded_fact_ids.append(fid)
                    features.append(
                        (
                            float(getattr(cand, "confidence", 0.9) or 0.9),
                            compute_candidate_quality(cand),
                            source_weight(str(getattr(cand, "source_type", "photo")), meta.canonical_key),
                        )
                    )
                    c_photo = getattr(cand, "photo_id", None)
                    if c_photo and meta.parts and c_photo not in photo_id_set:
                        # Only fall back to the first part if this photo was not already mapped
                        # to a specific sub-part (e.g. "Roof surfaces not to cover").
                        first_pid = meta.parts[0].part_id
                        bucket = item_attachments.setdefault(first_pid, [])
                        if c_photo not in bucket:
                            bucket.append(c_photo)
                            photo_id_set.add(c_photo)

        if photo_id_set and not grounded_fact_ids:
            # Link any CanonicalFactStore candidate produced by those exact photo_ids.
            for other_rec in records.values():
                for cand in getattr(other_rec, "candidates", None) or []:
                    if getattr(cand, "photo_id", None) in photo_id_set:
                        fid = str(getattr(cand, "fact_id", "") or "")
                        if fid and not _is_d3_prior_candidate(cand) and _has_fact_id(fact_store, fid):
                            grounded_fact_ids.append(fid)
                            features.append(
                                (
                                    float(getattr(cand, "confidence", 0.9) or 0.9),
                                    compute_candidate_quality(cand),
                                    source_weight(
                                        str(getattr(cand, "source_type", "photo")),
                                        meta.canonical_key,
                                    ),
                                )
                            )

        grounded_fact_ids = list(dict.fromkeys(grounded_fact_ids))
        fused_conf = fuse_evidence_confidence(features) if features else None

        if not item_attachments:
            return ItemDecision(
                item_id=meta.item_id,
                canonical_key=meta.canonical_key,
                status=FieldStatus.NEEDS_HUMAN if reasons else FieldStatus.MISSING,
                review_reasons=reasons,
                winning_rule="missing_photo",
            )

        required_parts = [p.part_id for p in meta.parts if p.required]
        all_required_covered = all(
            bool(item_attachments.get(pid)) for pid in (required_parts or [p.part_id for p in meta.parts])
        )
        tau = (
            tau_grid
            if (meta.canonical_key and meta.canonical_key in HIGH_THRESHOLD_KEYS)
            else tau_std
        )
        if (
            all_required_covered
            and not reasons
            and grounded_fact_ids
            and fused_conf is not None
            and fused_conf >= tau
        ):
            return ItemDecision(
                item_id=meta.item_id,
                canonical_key=meta.canonical_key,
                status=FieldStatus.FILLED,
                value=sorted(photo_id_set),
                attachment_ids_by_part=item_attachments,
                confidence=fused_conf,
                review_reasons=[],
                evidence_fact_ids=grounded_fact_ids,
                winning_rule="vision_slot_grounded",
            )

        if not reasons and not all_required_covered:
            return ItemDecision(
                item_id=meta.item_id,
                canonical_key=meta.canonical_key,
                status=FieldStatus.MISSING,
                value=sorted(photo_id_set),
                attachment_ids_by_part=item_attachments,
                confidence=fused_conf,
                review_reasons=[],
                evidence_fact_ids=grounded_fact_ids,
                winning_rule="partial_photo_slots",
            )

        return ItemDecision(
            item_id=meta.item_id,
            canonical_key=meta.canonical_key,
            status=FieldStatus.NEEDS_HUMAN,
            value=sorted(photo_id_set),
            attachment_ids_by_part=item_attachments,
            confidence=fused_conf,
            review_reasons=reasons or [ReviewReason.LOW_CONFIDENCE],
            evidence_fact_ids=grounded_fact_ids,
            winning_rule="photo_review_required",
        )

    def _decide_photo_quality_checkbox(
        self,
        *,
        meta: CompiledItemMeta,
        fact_store: Any,
        records: dict[str, Any],
        rule_reasons: list[ReviewReason],
        tau_std: float = TAU_FILL_STANDARD,
    ) -> ItemDecision | None:
        checked_parts: list[str] = []
        fact_ids: list[str] = []
        features: list[tuple[float, float, float]] = []
        found_any = False

        for sub_key, label_fragment in _PHOTO_QUALITY_PART_KEYS:
            sub_rec = records.get(sub_key)
            if sub_rec is None:
                continue
            found_any = True
            val = getattr(sub_rec, "resolved_value", None)
            sub_cands = [
                c
                for c in (getattr(sub_rec, "candidates", None) or [])
                if not _is_d3_prior_candidate(c)
                and _has_fact_id(fact_store, str(getattr(c, "fact_id", "")))
            ]
            for c in sub_cands:
                fact_ids.append(str(getattr(c, "fact_id", "")))
                features.append(
                    (
                        float(getattr(c, "confidence", 0.9) or 0.9),
                        compute_candidate_quality(c),
                        source_weight(str(getattr(c, "source_type", "vision_observation")), sub_key),
                    )
                )
            if is_yes_value(val):
                for part in meta.parts:
                    if label_fragment in part.label.lower():
                        checked_parts.append(part.part_id)
                        break

        if not found_any:
            return None

        fact_ids = list(dict.fromkeys(fact_ids))
        fused_conf = fuse_evidence_confidence(features)
        reasons = list(dict.fromkeys(rule_reasons))
        if checked_parts and fact_ids and fused_conf >= tau_std and not reasons:
            return ItemDecision(
                item_id=meta.item_id,
                canonical_key=meta.canonical_key,
                status=FieldStatus.FILLED,
                value=checked_parts,
                checked_part_ids=checked_parts,
                confidence=fused_conf,
                review_reasons=[],
                evidence_fact_ids=fact_ids,
                winning_rule="photo_quality_fusion",
            )
        return ItemDecision(
            item_id=meta.item_id,
            canonical_key=meta.canonical_key,
            status=FieldStatus.NEEDS_HUMAN if (reasons or checked_parts) else FieldStatus.MISSING,
            value=checked_parts or None,
            checked_part_ids=checked_parts,
            confidence=fused_conf if features else None,
            review_reasons=reasons,
            evidence_fact_ids=fact_ids,
            winning_rule="photo_quality_partial",
        )

    def _grounded_human_fact_ids(self, fact_store: Any, rec: Any) -> list[str]:
        if rec is None:
            return []
        ids: list[str] = []
        for cand in getattr(rec, "candidates", None) or []:
            if str(getattr(cand, "source_type", "")).lower() != "human_edit":
                continue
            fid = str(getattr(cand, "fact_id", "") or "")
            if fid and _has_fact_id(fact_store, fid):
                ids.append(fid)
        return list(dict.fromkeys(ids))

    def _supporting_candidates(self, candidates: list[Any], resolved_val: Any) -> list[Any]:
        if resolved_val is None:
            return candidates
        target = str(resolved_val).strip().lower()
        matched = [
            c
            for c in candidates
            if str(getattr(c, "normalized_value", None) or getattr(c, "value", "")).strip().lower()
            == target
            or str(getattr(c, "value", "")).strip().lower() == target
        ]
        return matched or candidates

    def _enforce_hard_invariants(
        self,
        *,
        meta: CompiledItemMeta,
        decision: ItemDecision,
        fact_store: Any,
        records: dict[str, Any],
        rules_result: RuleEvaluationResult,
        human_signed_item_ids: set[str],
    ) -> ItemDecision:
        """Zero-exception code invariant gatekeeper applied to every ItemDecision."""
        item_id = meta.item_id

        # Hard Invariant 1: visible == False -> HIDDEN
        if not rules_result.visibility_by_item.get(item_id, True):
            return ItemDecision(
                item_id=item_id,
                canonical_key=meta.canonical_key,
                status=FieldStatus.HIDDEN,
                winning_rule="invariant_hidden",
            )

        # Hard Invariant 3: na_item_ids -> NOT_APPLICABLE
        if item_id in rules_result.na_item_ids:
            return ItemDecision(
                item_id=item_id,
                canonical_key=meta.canonical_key,
                status=FieldStatus.NOT_APPLICABLE,
                winning_rule="invariant_not_applicable",
            )

        # Hard Invariant 2: Signature items ALWAYS NEEDS_HUMAN + SIGNATURE_REQUIRED unless human-signed
        if meta.is_signature or meta.item_type == "Signature":
            rec = records.get(meta.canonical_key)
            human_fact_ids = self._grounded_human_fact_ids(fact_store, rec)
            if item_id not in human_signed_item_ids and not (
                rec is not None and bool(getattr(rec, "locked_by_user", False)) and human_fact_ids
            ):
                reasons = list(dict.fromkeys([ReviewReason.SIGNATURE_REQUIRED, *decision.review_reasons]))
                return decision.model_copy(
                    update={
                        "status": FieldStatus.NEEDS_HUMAN,
                        "review_reasons": reasons,
                        "winning_rule": "invariant_signature_required",
                    }
                )

        # Hard Invariant 5: Statutory hazards NEVER AI-cleared to safe!
        if item_id in rules_result.safety_locked_item_ids:
            rec = records.get(meta.canonical_key)
            human_locked = bool(rec is not None and getattr(rec, "locked_by_user", False))
            if not human_locked:
                reasons = list(decision.review_reasons)
                if ReviewReason.DOOR_CLOSED not in reasons and ReviewReason.HAZARD not in reasons:
                    reasons.append(ReviewReason.HAZARD)
                decision = decision.model_copy(
                    update={
                        "status": FieldStatus.NEEDS_HUMAN,
                        "review_reasons": list(dict.fromkeys(reasons)),
                        "winning_rule": "invariant_statutory_safety_lock",
                    }
                )

        # Hard Invariant 4: FILLED ONLY if len(evidence_fact_ids) >= 1 AND every fact_id exists
        # in CanonicalFactStore AND none is a D3 prior.
        if decision.status == FieldStatus.FILLED:
            verified_ids = [
                fid
                for fid in decision.evidence_fact_ids
                if _has_fact_id(fact_store, fid)
                and not _is_d3_prior_candidate(_get_candidate(fact_store, fid))
            ]
            if not verified_ids or len(verified_ids) != len(decision.evidence_fact_ids):
                fallback_status = (
                    FieldStatus.NEEDS_HUMAN
                    if decision.review_reasons or decision.value is not None
                    else FieldStatus.MISSING
                )
                return decision.model_copy(
                    update={
                        "status": fallback_status,
                        "value": None if fallback_status == FieldStatus.MISSING else decision.value,
                        "selected_part_id": (
                            None
                            if fallback_status == FieldStatus.MISSING
                            else decision.selected_part_id
                        ),
                        "evidence_fact_ids": verified_ids,
                        "winning_rule": "invariant_ungrounded_fill_blocked",
                    }
                )

        return decision


def _count_batches(n_questions: int) -> int:
    if n_questions <= 0:
        return 0
    return math.ceil(n_questions / MAX_QUESTIONS_PER_CALL)
