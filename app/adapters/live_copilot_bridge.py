"""D2InputAdapter bridging Sami's live-copilot session bundles into D2EventEnvelopes."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.contracts.common import SyncState, utc_now
from app.contracts.d2_ingest import (
    D2EventEnvelope,
    PhotoCapturePayload,
    TranscriptChunkPayload,
    TranscriptSegmentIn,
    VisionObservationPayload,
)
from app.pipeline.d2_ingest import D2Ingestor
from app.pipeline.facts import CanonicalFactStore, SpeakerRole

_MAPPING_PATH = Path(__file__).resolve().parent.parent / "mappings" / "reonic_h360_offer_en.json"

_CONFIDENCE_LABEL_MAP: dict[str, float] = {
    "high": 0.90,
    "medium": 0.75,
    "low": 0.50,
}


def _load_reonic_lookups() -> tuple[dict[str, str], dict[str, str]]:
    """Return (item_id -> canonical_key, slot_key -> part_id) lookups from static mapping."""
    if not _MAPPING_PATH.is_file():
        return {}, {}
    raw = json.loads(_MAPPING_PATH.read_text(encoding="utf-8"))
    item_to_key = {
        str(entry["item_id"]): str(entry["canonical_key"])
        for entry in raw.get("items", [])
        if entry.get("item_id") and entry.get("canonical_key")
    }
    slot_to_part = {
        str(slot["slot_key"]): str(slot["part_id"])
        for slot in raw.get("image_slots", [])
        if slot.get("slot_key") and slot.get("part_id")
    }
    # Aliases for Vision Duo's built-in DEFAULT_REONIC_SCHEMA and AI-layer slot IDs
    slot_to_part.setdefault("photo_meter_cabinet_open", "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5")
    slot_to_part.setdefault("meter_cabinet", "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5")
    slot_to_part.setdefault("meter_cabinet_open", "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5")
    slot_to_part.setdefault("photo_hak", "d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0")
    slot_to_part.setdefault("hak_photo", "d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0")
    slot_to_part.setdefault("photo_roof_overview", "842e9534-7f80-452a-b4af-4f8159b44e9a")
    slot_to_part.setdefault("roof_overview_1", "842e9534-7f80-452a-b4af-4f8159b44e9a")
    slot_to_part.setdefault("photo_heating_room", "a154952f-5a94-4b6b-b528-904b8e5683f7")
    slot_to_part.setdefault("heater_photo", "a154952f-5a94-4b6b-b528-904b8e5683f7")
    return item_to_key, slot_to_part


_ITEM_ID_TO_CANONICAL, _SLOT_KEY_TO_PART_ID = _load_reonic_lookups()


def _ts_to_datetime(raw_ts: Any) -> datetime:
    if isinstance(raw_ts, datetime):
        return raw_ts
    if isinstance(raw_ts, (int, float)) and raw_ts > 0:
        return datetime.fromtimestamp(float(raw_ts), tz=UTC)
    if isinstance(raw_ts, str):
        try:
            return datetime.fromisoformat(raw_ts)
        except ValueError:
            pass
    return utc_now()


def _parse_confidence(raw: Any, default: float = 0.78) -> float:
    if isinstance(raw, (int, float)):
        return max(0.0, min(1.0, float(raw)))
    if isinstance(raw, str):
        mapped = _CONFIDENCE_LABEL_MAP.get(raw.strip().lower())
        if mapped is not None:
            return mapped
        try:
            return max(0.0, min(1.0, float(raw)))
        except ValueError:
            return default
    return default


def _normalize_sharpness(raw_sharpness: Any, *, is_blurry: bool) -> float:
    if raw_sharpness is None:
        return 0.30 if is_blurry else 0.85
    try:
        val = float(raw_sharpness)
    except (TypeError, ValueError):
        return 0.30 if is_blurry else 0.85
    if 0.0 <= val <= 1.0:
        return round(val, 4)
    # Laplacian variance (typically 0..500+) normalized smoothly onto [0, 1]
    return round(max(0.0, min(1.0, val / 250.0)), 4)


def _infer_mime_type(filename: str) -> str:
    low = filename.lower()
    if low.endswith(".png"):
        return "image/png"
    if low.endswith(".webp"):
        return "image/webp"
    if low.endswith(".heic"):
        return "image/heic"
    if low.endswith(".pdf"):
        return "application/pdf"
    return "image/jpeg"


def _make_idempotency_key(*parts: str) -> str:
    digest = hashlib.sha256("::".join(parts).encode("utf-8")).hexdigest()[:24]
    return f"lcb:{digest}"


class LiveCopilotBridge:
    """D2InputAdapter translating Sami's live-copilot session bundles into D2EventEnvelopes."""

    def __init__(
        self,
        *,
        ingestor: D2Ingestor | None = None,
        store: CanonicalFactStore | None = None,
    ) -> None:
        self._ingestor = ingestor or D2Ingestor()
        self._stores: dict[str, CanonicalFactStore] = {}
        self._default_store = store

    @property
    def adapter_name(self) -> str:
        """Identifier for tracing and diagnostics (D2InputAdapter protocol)."""
        return "live_copilot_bridge"

    def _get_store(self, visit_id: str) -> CanonicalFactStore:
        if self._default_store is not None:
            return self._default_store
        store = self._stores.get(visit_id)
        if store is None:
            store = CanonicalFactStore()
            self._stores[visit_id] = store
        return store

    def translate_bundle(
        self,
        visit_id: str,
        bundle: dict[str, Any],
    ) -> list[D2EventEnvelope]:
        """Translate a live-copilot bundle dict (`photos[]`, `observations[]`, `transcript[]`, `flags[]`)
        into a deterministic list of idempotent `D2EventEnvelope` records.
        """
        envelopes: list[D2EventEnvelope] = []
        session_id = str((bundle.get("session") or {}).get("id", "0"))
        seq = 0

        # Index flags by photo_id so hazards attach cleanly to the corresponding VisionObservationPayload.
        flags_by_photo: dict[str, list[dict[str, Any]]] = {}
        unattached_flags: list[dict[str, Any]] = []
        for raw_flag in bundle.get("flags") or []:
            if not isinstance(raw_flag, dict):
                continue
            pid = str(raw_flag.get("photo_id") or "").strip()
            if pid:
                flags_by_photo.setdefault(pid, []).append(raw_flag)
            else:
                unattached_flags.append(raw_flag)

        # 1. Photos -> photo_capture + vision_observation envelopes
        for idx, raw_photo in enumerate(bundle.get("photos") or []):
            if not isinstance(raw_photo, dict):
                continue
            photo_id = str(raw_photo.get("photo_id") or f"lcb_photo_{session_id}_{idx}")
            filename = str(raw_photo.get("filename") or f"{photo_id}.jpg")
            raw_slot = str(raw_photo.get("slot_id") or raw_photo.get("hint_part_id") or "").strip()
            resolved_part_id = _SLOT_KEY_TO_PART_ID.get(raw_slot, raw_slot) if raw_slot else None
            captured_at = _ts_to_datetime(raw_photo.get("ts") or raw_photo.get("captured_at"))

            seq += 1
            envelopes.append(
                D2EventEnvelope(
                    event_id=f"lcb_cap_{session_id}_{photo_id}",
                    visit_id=visit_id,
                    idempotency_key=_make_idempotency_key(visit_id, "photo_capture", session_id, photo_id),
                    client_seq=seq,
                    sync_state=SyncState.SYNCED,
                    captured_at=captured_at,
                    event_kind="photo_capture",
                    payload=PhotoCapturePayload(
                        photo_id=photo_id,
                        filename=filename,
                        mime_type=_infer_mime_type(filename),  # type: ignore[arg-type]
                        hint_part_id=resolved_part_id,
                        captured_at=captured_at,
                        storage_uri=raw_photo.get("path") or raw_photo.get("storage_uri"),
                    ),
                )
            )

            is_blurry = bool(raw_photo.get("is_blurry", False))
            sharpness = _normalize_sharpness(raw_photo.get("sharpness"), is_blurry=is_blurry)
            quality_scores: dict[str, float] = {
                "sharpness": sharpness,
                "no_reflections": 0.85,
                "good_brightness": 0.85,
                "no_fingers_shadows": 0.85,
            }
            if isinstance(raw_photo.get("quality_scores"), dict):
                for qk, qv in raw_photo["quality_scores"].items():
                    quality_scores[str(qk)] = float(qv)

            detected_parts: list[str] = []
            if resolved_part_id:
                detected_parts.append(resolved_part_id)
            for extra_pid in raw_photo.get("detected_slot_part_ids") or []:
                mapped = _SLOT_KEY_TO_PART_ID.get(str(extra_pid), str(extra_pid))
                if mapped not in detected_parts:
                    detected_parts.append(mapped)

            photo_flags = flags_by_photo.get(photo_id, [])
            hazards: list[str] = [str(h) for h in (raw_photo.get("hazards_detected") or [])]
            door_closed = bool(raw_photo.get("door_closed_detected", False))
            notes_low = str(raw_photo.get("notes") or "").lower()
            if "door closed" in notes_low or "cover closed" in notes_low:
                door_closed = True
            for flg in photo_flags:
                title = str(flg.get("title") or flg.get("kind") or "").strip()
                details = str(flg.get("details") or "").lower()
                if "door closed" in title.lower() or "door closed" in details or "cover closed" in details:
                    door_closed = True
                if title and title not in hazards:
                    hazards.append(title)

            extracted_facts = (
                dict(raw_photo["extracted_facts"])
                if isinstance(raw_photo.get("extracted_facts"), dict)
                else {}
            )

            seq += 1
            envelopes.append(
                D2EventEnvelope(
                    event_id=f"lcb_vis_{session_id}_{photo_id}",
                    visit_id=visit_id,
                    idempotency_key=_make_idempotency_key(
                        visit_id, "vision_observation", session_id, photo_id
                    ),
                    client_seq=seq,
                    sync_state=SyncState.SYNCED,
                    captured_at=captured_at,
                    event_kind="vision_observation",
                    payload=VisionObservationPayload(
                        photo_id=photo_id,
                        model_used=str(raw_photo.get("model_used") or "live-copilot"),
                        detected_slot_part_ids=detected_parts,
                        extracted_facts=extracted_facts,
                        quality_scores=quality_scores,
                        hazards_detected=hazards,
                        door_closed_detected=door_closed,
                        retake_recommended=bool(
                            raw_photo.get("retake_recommended", is_blurry or door_closed)
                        ),
                        confidence=_parse_confidence(raw_photo.get("confidence"), default=0.82),
                    ),
                )
            )

        # 2. Observations -> vision_observation envelopes
        for idx, raw_obs in enumerate(bundle.get("observations") or []):
            if not isinstance(raw_obs, dict):
                continue
            captured_at = _ts_to_datetime(raw_obs.get("ts") or raw_obs.get("captured_at"))
            if "extracted_facts" in raw_obs and "photo_id" in raw_obs:
                obs_payload = VisionObservationPayload(
                    photo_id=str(raw_obs["photo_id"]),
                    model_used=str(raw_obs.get("model_used") or "live-copilot"),
                    detected_slot_part_ids=[
                        _SLOT_KEY_TO_PART_ID.get(str(p), str(p))
                        for p in (raw_obs.get("detected_slot_part_ids") or [])
                    ],
                    extracted_facts=dict(raw_obs.get("extracted_facts") or {}),
                    quality_scores={
                        str(k): float(v)
                        for k, v in (raw_obs.get("quality_scores") or {}).items()
                    },
                    hazards_detected=[str(h) for h in (raw_obs.get("hazards_detected") or [])],
                    door_closed_detected=bool(raw_obs.get("door_closed_detected", False)),
                    retake_recommended=bool(raw_obs.get("retake_recommended", False)),
                    confidence=_parse_confidence(raw_obs.get("confidence"), default=0.84),
                )
            else:
                raw_item_id = str(raw_obs.get("item_id") or "").strip()
                canonical_key = _ITEM_ID_TO_CANONICAL.get(raw_item_id, raw_item_id)
                if not canonical_key:
                    continue
                photo_id = str(raw_obs.get("photo_id") or f"lcb_obs_{session_id}_{idx}")
                obs_payload = VisionObservationPayload(
                    photo_id=photo_id,
                    model_used=str(raw_obs.get("model_used") or "live-copilot-tool"),
                    detected_slot_part_ids=[],
                    extracted_facts={canonical_key: raw_obs.get("value")},
                    quality_scores={},
                    hazards_detected=[],
                    door_closed_detected=False,
                    retake_recommended=False,
                    confidence=_parse_confidence(raw_obs.get("confidence"), default=0.78),
                )

            seq += 1
            envelopes.append(
                D2EventEnvelope(
                    event_id=f"lcb_obs_{session_id}_{idx}",
                    visit_id=visit_id,
                    idempotency_key=_make_idempotency_key(
                        visit_id,
                        "observation",
                        session_id,
                        str(idx),
                        json.dumps(obs_payload.extracted_facts, sort_keys=True, default=str),
                    ),
                    client_seq=seq,
                    sync_state=SyncState.SYNCED,
                    captured_at=captured_at,
                    event_kind="vision_observation",
                    payload=obs_payload,
                )
            )

        # Unattached flags (no photo_id) -> synthetic hazard observation
        if unattached_flags:
            hazards_list = [
                str(f.get("title") or f.get("kind") or "hazard")
                for f in unattached_flags
                if f.get("title") or f.get("kind")
            ]
            if hazards_list:
                seq += 1
                envelopes.append(
                    D2EventEnvelope(
                        event_id=f"lcb_flags_{session_id}",
                        visit_id=visit_id,
                        idempotency_key=_make_idempotency_key(
                            visit_id, "flags", session_id, ",".join(hazards_list)
                        ),
                        client_seq=seq,
                        sync_state=SyncState.SYNCED,
                        event_kind="vision_observation",
                        payload=VisionObservationPayload(
                            photo_id=f"lcb_session_{session_id}_flags",
                            model_used="live-copilot-flags",
                            hazards_detected=hazards_list,
                            confidence=0.82,
                        ),
                    )
                )

        # 3. Transcript -> transcript_chunk envelope
        raw_transcript = bundle.get("transcript") or []
        segments: list[TranscriptSegmentIn] = []
        for idx, turn in enumerate(raw_transcript):
            if not isinstance(turn, dict):
                continue
            text = str(turn.get("text") or "").strip()
            if not text:
                continue
            raw_role = str(turn.get("role") or "").strip().lower()
            if raw_role in ("assistant", "model", "copilot"):
                # Skip copilot's own spoken prompts to avoid self-feedback ingestion.
                continue
            speaker = str(turn.get("speaker") or turn.get("role") or "Speaker 1")
            explicit_role = str(turn.get("speaker_role") or "").strip().lower()
            if explicit_role in ("consultant", "homeowner", "other", "unknown"):
                speaker_role: SpeakerRole = explicit_role  # type: ignore[assignment]
            elif raw_role == "user":
                speaker_role = "consultant"
            elif raw_role in ("consultant", "homeowner", "other"):
                speaker_role = raw_role  # type: ignore[assignment]
            else:
                speaker_role = "unknown"

            raw_time = turn.get("time_seconds", turn.get("timeSeconds"))
            time_seconds = float(raw_time) if raw_time is not None else float(idx * 5)
            segments.append(
                TranscriptSegmentIn(
                    segment_index=idx,
                    time_seconds=max(0.0, time_seconds),
                    speaker=speaker,
                    text=text,
                    speaker_role=speaker_role,
                )
            )

        if segments:
            seq += 1
            transcript_digest = hashlib.sha256(
                "\n".join(s.text for s in segments).encode("utf-8")
            ).hexdigest()[:16]
            envelopes.append(
                D2EventEnvelope(
                    event_id=f"lcb_tr_{session_id}_{transcript_digest}",
                    visit_id=visit_id,
                    idempotency_key=_make_idempotency_key(
                        visit_id, "transcript", session_id, transcript_digest
                    ),
                    client_seq=seq,
                    sync_state=SyncState.SYNCED,
                    event_kind="transcript_chunk",
                    payload=TranscriptChunkPayload(
                        meeting_name=str(
                            (bundle.get("session") or {}).get("scope") or f"live-session-{session_id}"
                        ),
                        source="gemini_live",
                        segments=segments,
                        is_final=True,
                    ),
                )
            )

        return envelopes

    async def ingest_event(self, envelope: D2EventEnvelope) -> dict[str, Any]:
        """Validate, deduplicate, and ingest a single D2EventEnvelope (D2InputAdapter protocol)."""
        store = self._get_store(envelope.visit_id)
        accepted, deduped, touched = self._ingestor.ingest_envelopes([envelope], store)
        return {
            "adapter": self.adapter_name,
            "visit_id": envelope.visit_id,
            "event_id": envelope.event_id,
            "accepted": envelope.event_id in accepted,
            "deduped": envelope.event_id in deduped,
            "touched_canonical_keys": sorted(touched),
        }

    async def ingest_batch(
        self,
        visit_id: str,
        envelopes: list[D2EventEnvelope],
    ) -> list[dict[str, Any]]:
        """Process a batch of D2EventEnvelope records (D2InputAdapter protocol)."""
        store = self._get_store(visit_id)
        accepted, deduped, touched = self._ingestor.ingest_envelopes(envelopes, store)
        accepted_set = set(accepted)
        deduped_set = set(deduped)
        sorted_touched = sorted(touched)
        return [
            {
                "adapter": self.adapter_name,
                "visit_id": visit_id,
                "event_id": env.event_id,
                "accepted": env.event_id in accepted_set,
                "deduped": env.event_id in deduped_set,
                "touched_canonical_keys": sorted_touched if env.event_id in accepted_set else [],
            }
            for env in envelopes
        ]
