"""Comprehensive end-to-end HTTP verifier for Reonic Site Visit Copilot.

Exercises the complete backend + iOS Auto Mode + backoffice contract over HTTP
against a live running FastAPI server:
  1. Liveness (GET /api/health without auth) and auth enforcement (401 without token)
  2. Seeded visits inbox metadata (GET /api/visits)
  3. Fresh visit creation (POST /api/visits)
  4. iOS Auto Mode batch capture:
     - 4 real photo uploads with ?defer_recompute=true
     - EXIF/GPS stripping verification via GET /api/visits/{id}/photos/{photo_id}
     - Generated WAV upload to POST /api/visits/{id}/voice-note + GET audio playback
     - iOS-shaped IOSSyncBatchIn to POST /api/visits/{id}/sync
     - Batch processing via POST /api/visits/{id}/process + grounding + readiness checks
  5. Backoffice contract checks:
     - POST /api/d3/preview
     - GET /api/visits/{id}/sync-pack
     - GET /api/eval
     - PATCH /api/visits/{id}/items/{item_id} (canonical ItemPatchRequest + shorthand)
     - PATCH /api/visits/{id}/flags/{flag_id}
     - Late HAK photo upload -> HAK slot populated
     - GET /api/visits/{id}/export/reonic (strict zero-leakage Reonic export)
  6. Visit submission (POST /api/visits/{id}/submit)
  7. GDPR erasure (DELETE /api/visits/{id} -> subsequent GET returns 404)

Usage:
    API_TOKEN=... uv run python scripts/e2e_full.py --base-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import io
import json
import math
import os
import struct
import sys
import time
import uuid
import wave
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
PHOTOS_DIR = REPO_ROOT / "eval" / "visits" / "demo-lindenweg" / "photos"

HAK_PART_ID = "d9ccf6b2-9ec7-43bb-b41a-c7a26471bcd0"
GPS_EXIF_TAG = 34853

BATCH_PHOTOS: tuple[tuple[str, str], ...] = (
    ("01_roof_overview_main.jpg", "842e9534-7f80-452a-b4af-4f8159b44e9a"),
    ("03_garage_roof_asbestos.jpg", "c917b002-098d-4a22-bc66-b1846b33a641"),
    ("05_meter_cabinet_old.jpg", "fc1b7bf0-dd6a-4ac6-9c5e-d78966699ce5"),
    ("06_heating_gas_boiler_with_tank.jpg", "a154952f-5a94-4b6b-b528-904b8e5683f7"),
)
LATE_HAK_PHOTO = "08_hak_service_connection_box.jpg"

REQUIRED_SEED_METADATA_FIELDS: tuple[str, ...] = (
    "title",
    "street_address",
    "homeowner_name",
    "scheduled_date",
    "scheduled_window",
)


@dataclass
class CheckResult:
    step: str
    name: str
    passed: bool
    detail: str
    elapsed_ms: float


def _generate_valid_wav(duration_s: float = 0.5, sample_rate: int = 24_000) -> bytes:
    """Generate a valid mono 16-bit PCM RIFF/WAVE clip with a gentle 440 Hz tone."""
    num_frames = int(duration_s * sample_rate)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        samples = [
            int(6000 * math.sin(2.0 * math.pi * 440.0 * i / sample_rate))
            for i in range(num_frames)
        ]
        wf.writeframes(struct.pack(f"<{num_frames}h", *samples))
    return buf.getvalue()


def _iter_items(checklist_y: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        item
        for block in checklist_y.get("blocks", [])
        for seg in block.get("segments", [])
        for item in seg.get("items", [])
    ]


def _find_part(checklist_y: dict[str, Any], part_id: str) -> dict[str, Any] | None:
    for item in _iter_items(checklist_y):
        for part in item.get("parts", []):
            if part.get("part_id") == part_id:
                return part
    return None


def _item_has_non_d3_provenance(item: dict[str, Any]) -> bool:
    for badge in item.get("provenance", []):
        if badge.get("source_type") != "d3_prior" and str(badge.get("source_id") or "").strip():
            return True
    for part in item.get("parts", []):
        for badge in part.get("provenance", []):
            if badge.get("source_type") != "d3_prior" and str(badge.get("source_id") or "").strip():
                return True
    return False


def _verify_filled_items_grounded(checklist_y: dict[str, Any]) -> tuple[int, list[str]]:
    """Return (filled_count, ungrounded_item_ids) across ChecklistYView JSON."""
    canonical_fact_ids = {
        str(f.get("fact_id"))
        for f in checklist_y.get("canonical_facts", [])
        if f.get("fact_id")
    }
    canonical_keys = {
        str(f.get("canonical_key"))
        for f in checklist_y.get("canonical_facts", [])
        if f.get("canonical_key")
    }
    filled_count = 0
    ungrounded: list[str] = []
    for item in _iter_items(checklist_y):
        if item.get("status") != "filled":
            continue
        filled_count += 1
        has_prov = _item_has_non_d3_provenance(item)
        cand_fids = [
            str(fid).strip()
            for fid in [
                item.get("fact_id"),
                *(p.get("fact_id") for p in item.get("parts", [])),
            ]
            if fid and str(fid).strip()
        ]
        has_fact_ref = any(
            fid in canonical_fact_ids or any(tok in canonical_keys for tok in fid.split(":"))
            for fid in cand_fids
        )
        if item.get("item_type") == "Image":
            has_attached_slot = any(
                bool(p.get("attachment_ids"))
                and f"photo_slot.{p.get('part_id')}" in canonical_keys
                for p in item.get("parts", [])
            )
            if has_attached_slot:
                has_fact_ref = True
        if item.get("locked_by_user") and any(
            b.get("source_type") == "human_edit" and str(b.get("source_id") or "").strip()
            for b in item.get("provenance", [])
        ):
            has_fact_ref = True
        if not (has_prov and has_fact_ref):
            ungrounded.append(str(item.get("item_id")))
    return filled_count, ungrounded


def _verify_exif_stripped_jpeg(raw: bytes) -> tuple[bool, str]:
    if not raw.startswith(b"\xff\xd8\xff"):
        return False, "missing JPEG magic bytes"
    if b"Exif\x00\x00" in raw:
        return False, "raw JPEG still contains Exif APP1 header"
    try:
        with Image.open(io.BytesIO(raw)) as img:
            exif = img.getexif()
            if len(exif) > 0:
                return False, f"PIL reported {len(exif)} EXIF tag(s)"
            if GPS_EXIF_TAG in exif:
                return False, "GPS EXIF tag present"
            dims = f"{img.width}x{img.height}"
    except OSError as exc:
        return False, f"PIL failed to decode JPEG ({type(exc).__name__})"
    return True, f"{len(raw)} bytes, {dims}, 0 EXIF tags"


class E2ERunner:
    """Executes all E2E contract checks over HTTP without leaking tokens or PII."""

    def __init__(self, base_url: str, token: str, timeout: float = 180.0) -> None:
        self.base_url = base_url.rstrip("/")
        self._auth_headers = {"Authorization": f"Bearer {token}"}
        self.client = httpx.Client(base_url=self.base_url, timeout=timeout)
        self.results: list[CheckResult] = []
        self.created_visit_id: str | None = None
        self.visit_deleted = False

    def close(self) -> None:
        self.client.close()

    def record(self, step: str, name: str, ok: bool, detail: str, started: float) -> bool:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 1)
        res = CheckResult(
            step=step,
            name=name,
            passed=ok,
            detail=detail,
            elapsed_ms=elapsed_ms,
        )
        self.results.append(res)
        tag = "PASS" if ok else "FAIL"
        print(f"  [{tag}] {step:4s} {name} ({elapsed_ms:.1f} ms) - {detail}")
        return ok

    def run_all(self) -> bool:
        print(f"\n=== Reonic Site Visit Copilot Full E2E Check ({self.base_url}) ===")
        try:
            if not self._step1_health_and_auth():
                return False
            self._step2_seeded_visits()
            created_y = self._step3_create_visit()
            if created_y is None or self.created_visit_id is None:
                return False
            processed_y = self._step4_batch_walkthrough_capture(self.created_visit_id, created_y)
            if processed_y is None:
                return False
            self._step5_backoffice_contracts(self.created_visit_id, processed_y)
            self._step6_submit_visit(self.created_visit_id)
            self._step7_delete_visit(self.created_visit_id)
        finally:
            if self.created_visit_id and not self.visit_deleted:
                try:
                    self.client.delete(
                        f"/api/visits/{self.created_visit_id}",
                        headers=self._auth_headers,
                    )
                except httpx.HTTPError as exc:
                    print(
                        f"  [WARN] cleanup DELETE failed for {self.created_visit_id}: "
                        f"{type(exc).__name__}"
                    )

        return all(r.passed for r in self.results)

    def _step1_health_and_auth(self) -> bool:
        print("\n1. Health and Auth Enforcement")
        t0 = time.perf_counter()
        try:
            resp = self.client.get("/api/health")
            body = resp.json() if resp.content else {}
            ok = resp.status_code == 200 and body.get("ok") is True
            detail = f"HTTP {resp.status_code}, ok={body.get('ok')}"
        except (httpx.HTTPError, ValueError) as exc:
            ok = False
            detail = f"request error: {type(exc).__name__}"
        if not self.record("1a", "GET /api/health (unauthenticated)", ok, detail, t0):
            return False

        t0 = time.perf_counter()
        try:
            resp = self.client.get("/api/visits")
            ok = resp.status_code == 401
            detail = f"HTTP {resp.status_code} (expected 401 without bearer token)"
        except httpx.HTTPError as exc:
            ok = False
            detail = f"request error: {type(exc).__name__}"
        return self.record("1b", "GET /api/visits rejected without auth", ok, detail, t0)

    def _step2_seeded_visits(self) -> None:
        print("\n2. Seeded Visits Metadata (GET /api/visits)")
        t0 = time.perf_counter()
        resp = self.client.get("/api/visits", headers=self._auth_headers)
        if resp.status_code != 200:
            self.record(
                "2a",
                "GET /api/visits returns seeded visits",
                False,
                f"HTTP {resp.status_code}",
                t0,
            )
            return

        visits = resp.json()
        by_id = {v.get("visit_id"): v for v in visits if isinstance(v, dict)}
        expected_seeded = ["demo-lindenweg", "demo-sonnenallee"]
        missing_seeded = [vid for vid in expected_seeded if vid not in by_id]
        missing_meta: list[str] = []
        for vid in expected_seeded:
            entry = by_id.get(vid)
            if not entry:
                continue
            for field in REQUIRED_SEED_METADATA_FIELDS:
                if not str(entry.get(field) or "").strip():
                    missing_meta.append(f"{vid}.{field}")

        ok = isinstance(visits, list) and not missing_seeded and not missing_meta
        detail = (
            f"{len(visits)} visit(s) returned; seeded={expected_seeded}; "
            f"missing_seeded={missing_seeded}; missing_meta={missing_meta}"
        )
        self.record("2a", "Seeded visits present with rich metadata", ok, detail, t0)

    def _step3_create_visit(self) -> dict[str, Any] | None:
        print("\n3. Create Fresh Test Visit (POST /api/visits)")
        t0 = time.perf_counter()
        payload = {
            "postal_code": "86150",
            "construction_year": 1968,
            "project_scope": ["pv", "battery", "heat_pump"],
            "building_type": "sfh",
            "street_address": "E2E Testweg 7",
            "city": "Augsburg",
            "visit_label": "e2e-walkthrough-check",
            "homeowner_name": "Familie Test",
            "hp_neighbour_distance_m": 4.2,
            "hp_placement": "single_wall",
        }
        resp = self.client.post("/api/visits", json=payload, headers=self._auth_headers)
        if resp.status_code != 201:
            self.record(
                "3a",
                "POST /api/visits creates e2e-walkthrough-check",
                False,
                f"HTTP {resp.status_code}: {resp.text[:200]}",
                t0,
            )
            return None

        body = resp.json()
        vid = str(body.get("visit_id") or "")
        self.created_visit_id = vid or None
        intake = body.get("intake") or {}
        ok = (
            bool(vid)
            and intake.get("postal_code") == "86150"
            and intake.get("construction_year") == 1968
            and (body.get("summary") or {}).get("title") == "e2e-walkthrough-check"
        )
        self.record(
            "3a",
            "POST /api/visits creates e2e-walkthrough-check",
            ok,
            f"visit_id={vid}, PLZ={intake.get('postal_code')}, year={intake.get('construction_year')}",
            t0,
        )
        return body if ok else None

    def _step4_batch_walkthrough_capture(
        self,
        vid: str,
        initial_y: dict[str, Any],
    ) -> dict[str, Any] | None:
        print("\n4. Batch Walkthrough Capture Flow (iOS Auto Mode)")

        # 4a. Upload 4 real photos with ?defer_recompute=true
        t0 = time.perf_counter()
        uploaded_photo_ids: list[str] = []
        upload_errors: list[str] = []
        for filename, slot_part_id in BATCH_PHOTOS:
            photo_path = PHOTOS_DIR / filename
            if not photo_path.is_file():
                upload_errors.append(f"missing local fixture {filename}")
                continue
            resp = self.client.post(
                f"/api/visits/{vid}/photos",
                params={"defer_recompute": "true"},
                data={"hint_part_id": slot_part_id},
                files={"file": (filename, photo_path.read_bytes(), "image/jpeg")},
                headers=self._auth_headers,
            )
            if resp.status_code != 202:
                upload_errors.append(f"{filename} -> HTTP {resp.status_code}")
                continue
            pid = str(resp.json().get("photo_id") or "")
            if not pid:
                upload_errors.append(f"{filename} -> empty photo_id")
            else:
                uploaded_photo_ids.append(pid)

        ok_upload = len(uploaded_photo_ids) == len(BATCH_PHOTOS) and not upload_errors
        self.record(
            "4a",
            "Upload 4 real photos with defer_recompute=true",
            ok_upload,
            f"uploaded={len(uploaded_photo_ids)}/{len(BATCH_PHOTOS)}; errors={upload_errors}",
            t0,
        )
        if not ok_upload:
            return None

        # 4b. Verify GET /api/visits/{id}/photos/{photo_id} returns EXIF-stripped JPEG
        t0 = time.perf_counter()
        exif_errors: list[str] = []
        exif_notes: list[str] = []
        for pid in uploaded_photo_ids:
            resp = self.client.get(f"/api/visits/{vid}/photos/{pid}", headers=self._auth_headers)
            ctype = resp.headers.get("content-type", "")
            if resp.status_code != 200 or not ctype.lower().startswith("image/jpeg"):
                exif_errors.append(f"{pid}: HTTP {resp.status_code} ({ctype})")
                continue
            stripped_ok, note = _verify_exif_stripped_jpeg(resp.content)
            if not stripped_ok:
                exif_errors.append(f"{pid}: {note}")
            else:
                exif_notes.append(note)
        self.record(
            "4b",
            "GET /photos/{photo_id} serves EXIF-stripped JPEGs",
            not exif_errors,
            f"verified {len(exif_notes)}/{len(uploaded_photo_ids)} JPEGs; errors={exif_errors}",
            t0,
        )

        # 4c. Upload generated WAV audio note + verify GET /audio/{audio_id}
        t0 = time.perf_counter()
        wav_bytes = _generate_valid_wav()
        vn_resp = self.client.post(
            f"/api/visits/{vid}/voice-note",
            data={"language": "de", "speaker": "consultant", "sample_rate": "24000"},
            files={"audio": ("e2e_note.wav", wav_bytes, "audio/wav")},
            headers=self._auth_headers,
        )
        audio_id = ""
        audio_get_ok = False
        audio_detail = ""
        if vn_resp.status_code == 200:
            vn_body = vn_resp.json()
            audio_id = str(vn_body.get("audio_id") or "")
            if audio_id:
                get_audio_resp = self.client.get(
                    f"/api/visits/{vid}/audio/{audio_id}",
                    headers=self._auth_headers,
                )
                audio_get_ok = (
                    get_audio_resp.status_code == 200
                    and get_audio_resp.content[:4] == b"RIFF"
                    and get_audio_resp.content[8:12] == b"WAVE"
                    and len(get_audio_resp.content) == len(wav_bytes)
                )
                audio_detail = (
                    f"POST HTTP 200 (audio_id={audio_id}, engine={vn_body.get('voice_engine')}); "
                    f"GET HTTP {get_audio_resp.status_code} ({len(get_audio_resp.content)} bytes)"
                )
            else:
                audio_detail = "POST HTTP 200 but missing audio_id"
        else:
            audio_detail = f"POST HTTP {vn_resp.status_code}: {vn_resp.text[:200]}"
        self.record(
            "4c",
            "POST /voice-note + GET /audio/{audio_id}",
            vn_resp.status_code == 200 and audio_get_ok,
            audio_detail,
            t0,
        )

        # 4d. POST /api/visits/{id}/sync with iOS-shaped IOSSyncBatchIn (transcript + manual answer)
        t0 = time.perf_counter()
        manual_radio = next(
            (
                it
                for it in _iter_items(initial_y)
                if it.get("origin") == "reonic_template"
                and it.get("item_type") == "Radio"
                and it.get("visible", True)
                and it.get("parts")
            ),
            None,
        )
        if manual_radio is None:
            self.record("4d", "POST /sync (IOSSyncBatchIn)", False, "no Radio item found", t0)
            return None

        manual_item_id = str(manual_radio["item_id"])
        manual_value = str(manual_radio["parts"][0]["label"])
        ios_batch = {
            "client_batch_id": f"ios-e2e-{uuid.uuid4().hex[:8]}",
            "answers": [
                {
                    "client_id": "ios-ans-1",
                    "item_id": manual_item_id,
                    "value": manual_value,
                }
            ],
            "audio": [
                {
                    "client_id": "ios-aud-1",
                    "transcript": (
                        "Das Haus ist Baujahr 1968, kein Denkmalschutz. Warmwasser kommt aus "
                        "dem Durchlauferhitzer, kein Warmwasserspeicher. Im Keller haengt ein "
                        "alter Zaehlerschrank auf Holztafel mit Schraubsicherungen."
                    ),
                    "duration_s": 6.5,
                }
            ],
        }
        sync_resp = self.client.post(
            f"/api/visits/{vid}/sync",
            json=ios_batch,
            headers=self._auth_headers,
        )
        sync_ok = False
        sync_detail = f"HTTP {sync_resp.status_code}"
        if sync_resp.status_code == 200:
            sb = sync_resp.json()
            applied = sb.get("applied_answer_ids") or []
            followups = sb.get("followups") or []
            readiness = sb.get("readiness") or {}
            sync_ok = (
                sb.get("accepted") is True
                and manual_item_id in applied
                and isinstance(followups, list)
                and len(followups) > 0
                and isinstance(readiness, dict)
                and "is_ready_to_leave" in readiness
            )
            sync_detail = (
                f"accepted={sb.get('accepted')}, applied_answers={len(applied)}, "
                f"followups={len(followups)}, ready={readiness.get('is_ready_to_leave')}"
            )
        self.record("4d", "POST /sync with IOSSyncBatchIn", sync_ok, sync_detail, t0)

        # 4e. POST /api/visits/{id}/process -> deferred photos processed + grounded + readiness
        t0 = time.perf_counter()
        proc_resp = self.client.post(
            f"/api/visits/{vid}/process",
            headers=self._auth_headers,
        )
        if proc_resp.status_code != 200:
            self.record(
                "4e",
                "POST /process runs batch analysis and readiness",
                False,
                f"HTTP {proc_resp.status_code}: {proc_resp.text[:200]}",
                t0,
            )
            return None

        proc_body = proc_resp.json()
        processed_ids = proc_body.get("processed_photo_ids") or []
        failed_ids = proc_body.get("failed_photo_ids") or []
        checklist_y = proc_body.get("checklist_y") or {}
        readiness = proc_body.get("readiness") or {}

        filled_count, ungrounded_ids = _verify_filled_items_grounded(checklist_y)
        all_deferred_done = set(uploaded_photo_ids).issubset(set(processed_ids))
        readiness_accurate = (
            readiness.get("is_ready_to_leave") is False
            and readiness.get("pending_photo_analysis") == 0
            and (
                int(readiness.get("missing_required_photos") or 0) > 0
                or int(readiness.get("open_critical_flags") or 0) > 0
                or int(readiness.get("missing_required_items") or 0) > 0
            )
        )
        proc_ok = (
            all_deferred_done
            and len(failed_ids) == 0
            and filled_count > 0
            and len(ungrounded_ids) == 0
            and readiness_accurate
        )
        self.record(
            "4e",
            "POST /process processes deferred photos, grounds items, reports readiness",
            proc_ok,
            (
                f"processed={len(processed_ids)}/{len(uploaded_photo_ids)}, "
                f"failed={len(failed_ids)}, filled={filled_count}, "
                f"ungrounded={len(ungrounded_ids)}, ready={readiness.get('is_ready_to_leave')}, "
                f"missing_photos={readiness.get('missing_required_photos')}, "
                f"critical_flags={readiness.get('open_critical_flags')}"
            ),
            t0,
        )
        return checklist_y

    def _step5_backoffice_contracts(
        self,
        vid: str,
        checklist_y: dict[str, Any],
    ) -> None:
        print("\n5. Backoffice Contract Checks")

        # 5a. POST /api/d3/preview
        t0 = time.perf_counter()
        d3_resp = self.client.post(
            "/api/d3/preview",
            json={
                "postal_code": "86150",
                "construction_year": 1968,
                "project_scope": ["pv", "battery", "heat_pump"],
                "hp_neighbour_distance_m": 4.2,
            },
            headers=self._auth_headers,
        )
        d3_ok = False
        d3_detail = f"HTTP {d3_resp.status_code}"
        if d3_resp.status_code == 200:
            d3_body = d3_resp.json()
            insights = d3_body.get("insights")
            elapsed = d3_body.get("server_elapsed_ms")
            d3_ok = (
                isinstance(insights, list)
                and len(insights) > 0
                and isinstance(elapsed, (int, float))
                and elapsed >= 0
            )
            d3_detail = (
                f"insights={len(insights) if isinstance(insights, list) else 'invalid'}, "
                f"server_elapsed_ms={elapsed}, mode={d3_body.get('engine_mode')}"
            )
        self.record("5a", "POST /api/d3/preview returns insights and elapsed_ms", d3_ok, d3_detail, t0)

        # 5b. GET /api/visits/{id}/sync-pack
        t0 = time.perf_counter()
        sp_resp = self.client.get(f"/api/visits/{vid}/sync-pack", headers=self._auth_headers)
        sp_ok = False
        sp_detail = f"HTTP {sp_resp.status_code}"
        if sp_resp.status_code == 200:
            sp_body = sp_resp.json()
            est_bytes = sp_body.get("estimated_bytes")
            sp_ok = isinstance(est_bytes, int) and est_bytes > 0 and sp_body.get("visit_id") == vid
            sp_detail = f"estimated_bytes={est_bytes}, photo_slots={len(sp_body.get('photo_slots') or [])}"
        self.record("5b", "GET /sync-pack returns estimated_bytes > 0", sp_ok, sp_detail, t0)

        # 5c. GET /api/eval
        t0 = time.perf_counter()
        ev_resp = self.client.get("/api/eval", headers=self._auth_headers)
        ev_ok = False
        ev_detail = f"HTTP {ev_resp.status_code}"
        if ev_resp.status_code == 200:
            ev_body = ev_resp.json()
            lb = ev_body.get("leaderboard")
            cal = ev_body.get("calibration")
            ev_ok = isinstance(lb, list) and isinstance(cal, dict)
            ev_detail = (
                f"leaderboard_entries={len(lb) if isinstance(lb, list) else 'invalid'}, "
                f"calibration_keys={sorted(cal.keys()) if isinstance(cal, dict) else 'invalid'}"
            )
        self.record("5c", "GET /api/eval returns leaderboard and calibration", ev_ok, ev_detail, t0)

        # 5d. PATCH /api/visits/{id}/items/{item_id} (canonical + shorthand)
        t0 = time.perf_counter()
        items = _iter_items(checklist_y)
        freetext_item = next(
            (
                it
                for it in items
                if it.get("origin") == "reonic_template"
                and it.get("item_type") == "Freetext"
                and it.get("visible", True)
                and not it.get("locked_by_user")
            ),
            None,
        )
        radio_item = next(
            (
                it
                for it in items
                if it.get("origin") == "reonic_template"
                and it.get("item_type") == "Radio"
                and it.get("visible", True)
                and not it.get("locked_by_user")
                and it.get("parts")
            ),
            None,
        )
        if freetext_item is None or radio_item is None:
            self.record(
                "5d",
                "PATCH /items/{item_id} (canonical + shorthand)",
                False,
                "could not find unlocked Freetext and Radio items",
                t0,
            )
        else:
            ft_id = str(freetext_item["item_id"])
            ft_rev = int(freetext_item["item_revision"])
            canon_resp = self.client.patch(
                f"/api/visits/{vid}/items/{ft_id}",
                json={
                    "expected_item_revision": ft_rev,
                    "actor": "planner",
                    "action": "set_value",
                    "text_value": "Confirmed 35 deg south pitch",
                    "note": "E2E canonical patch",
                },
                headers=self._auth_headers,
            )
            canon_ok = False
            if canon_resp.status_code == 200:
                cb = canon_resp.json()
                canon_ok = (
                    cb.get("locked_by_user") is True
                    and cb.get("status") == "filled"
                    and cb.get("item_revision") == ft_rev + 1
                    and cb.get("text_value") == "Confirmed 35 deg south pitch"
                )

            rd_id = str(radio_item["item_id"])
            rd_part = radio_item["parts"][0]
            short_resp = self.client.patch(
                f"/api/visits/{vid}/items/{rd_id}",
                json={
                    "value": rd_part["label"],
                    "resolved_by": "planner",
                },
                headers=self._auth_headers,
            )
            short_ok = False
            if short_resp.status_code == 200:
                sb = short_resp.json()
                short_ok = (
                    sb.get("locked_by_user") is True
                    and sb.get("status") == "filled"
                    and sb.get("selected_part_id") == rd_part["part_id"]
                )

            self.record(
                "5d",
                "PATCH /items/{item_id} updates and locks (canonical + shorthand)",
                canon_ok and short_ok,
                (
                    f"canonical={canon_resp.status_code} (ok={canon_ok}, item={ft_id[:8]}); "
                    f"shorthand={short_resp.status_code} (ok={short_ok}, item={rd_id[:8]})"
                ),
                t0,
            )

        # 5e. PATCH /api/visits/{id}/flags/{flag_id}
        t0 = time.perf_counter()
        fresh_y = self.client.get(
            f"/api/visits/{vid}/checklist-y",
            headers=self._auth_headers,
        ).json()
        open_flag = next(
            (f for f in fresh_y.get("flags", []) if f.get("status") == "open"),
            None,
        )
        if open_flag is None:
            self.record("5e", "PATCH /flags/{flag_id} resolves flag", False, "no open flag found", t0)
        else:
            flag_id = str(open_flag["flag_id"])
            fl_resp = self.client.patch(
                f"/api/visits/{vid}/flags/{flag_id}",
                json={
                    "status": "resolved",
                    "actor": "planner",
                    "resolution_note": "Resolved during E2E verification",
                },
                headers=self._auth_headers,
            )
            fl_ok = False
            fl_detail = f"HTTP {fl_resp.status_code}"
            if fl_resp.status_code == 200:
                fb = fl_resp.json()
                fl_ok = fb.get("flag_id") == flag_id and fb.get("status") == "resolved"
                fl_detail = f"flag_id={flag_id}, status={fb.get('status')}, rule={fb.get('rule_code')}"
            self.record("5e", "PATCH /flags/{flag_id} resolves flag cleanly", fl_ok, fl_detail, t0)

        # 5f. Upload late HAK photo -> verify HAK slot populated
        t0 = time.perf_counter()
        hak_path = PHOTOS_DIR / LATE_HAK_PHOTO
        hak_before = _find_part(fresh_y, HAK_PART_ID)
        before_count = len(hak_before.get("attachment_ids") or []) if hak_before else -1

        hak_resp = self.client.post(
            f"/api/visits/{vid}/photos",
            data={"hint_part_id": HAK_PART_ID},
            files={"file": (LATE_HAK_PHOTO, hak_path.read_bytes(), "image/jpeg")},
            headers=self._auth_headers,
        )
        hak_ok = False
        hak_detail = f"upload HTTP {hak_resp.status_code}"
        if hak_resp.status_code == 202:
            hak_pid = str(hak_resp.json().get("photo_id") or "")
            after_y = self.client.get(
                f"/api/visits/{vid}/checklist-y",
                headers=self._auth_headers,
            ).json()
            hak_after = _find_part(after_y, HAK_PART_ID)
            after_atts = list(hak_after.get("attachment_ids") or []) if hak_after else []
            after_status = hak_after.get("status") if hak_after else None
            hak_ok = (
                bool(hak_pid)
                and hak_pid in after_atts
                and after_status == "filled"
            )
            hak_detail = (
                f"photo_id={hak_pid}, attachments {before_count} -> {len(after_atts)}, "
                f"status={after_status}"
            )
        self.record("5f", "Late HAK photo populates HAK slot", hak_ok, hak_detail, t0)

        # 5g. GET /api/visits/{id}/export/reonic
        t0 = time.perf_counter()
        latest_y = self.client.get(
            f"/api/visits/{vid}/checklist-y",
            headers=self._auth_headers,
        ).json()
        exp_resp = self.client.get(
            f"/api/visits/{vid}/export/reonic",
            headers=self._auth_headers,
        )
        exp_ok = False
        exp_detail = f"HTTP {exp_resp.status_code}"
        if exp_resp.status_code == 200:
            exp_body = exp_resp.json()
            answers = exp_body.get("answers")
            template_ids = {
                str(it.get("item_id"))
                for it in _iter_items(latest_y)
                if it.get("origin") == "reonic_template"
            }
            if isinstance(answers, dict) and answers:
                leaked = [
                    k
                    for k in answers
                    if k not in template_ids or k.lower().startswith(("d3:", "d3_", "d3-"))
                ]
                exp_ok = exp_body.get("checklistType") == "h360Offer" and not leaked
                exp_detail = (
                    f"checklistType={exp_body.get('checklistType')}, "
                    f"answers={len(answers)}, leaked_keys={len(leaked)}"
                )
            else:
                exp_detail = "export answers empty or invalid"
        self.record("5g", "GET /export/reonic returns strict Reonic export", exp_ok, exp_detail, t0)

    def _step6_submit_visit(self, vid: str) -> None:
        print("\n6. Submit Visit (POST /api/visits/{id}/submit)")
        t0 = time.perf_counter()
        sub_resp = self.client.post(
            f"/api/visits/{vid}/submit",
            json={"submission_completeness": "complete"},
            headers=self._auth_headers,
        )
        sub_ok = False
        sub_detail = f"HTTP {sub_resp.status_code}"
        if sub_resp.status_code == 200:
            sb = sub_resp.json()
            check_y = self.client.get(
                f"/api/visits/{vid}/checklist-y",
                headers=self._auth_headers,
            ).json()
            persisted_status = (check_y.get("summary") or {}).get("submission_status")
            sub_ok = (
                sb.get("ok") is True
                and sb.get("submission_status") == "submitted"
                and persisted_status == "submitted"
            )
            sub_detail = (
                f"response_status={sb.get('submission_status')}, "
                f"persisted_status={persisted_status}"
            )
        self.record("6a", "POST /submit persists submission_status='submitted'", sub_ok, sub_detail, t0)

    def _step7_delete_visit(self, vid: str) -> None:
        print("\n7. GDPR Visit Erasure (DELETE /api/visits/{id})")
        t0 = time.perf_counter()
        del_resp = self.client.delete(
            f"/api/visits/{vid}",
            headers=self._auth_headers,
        )
        del_ok = False
        del_detail = f"DELETE HTTP {del_resp.status_code}"
        if del_resp.status_code == 200 and (del_resp.json() or {}).get("ok") is True:
            self.visit_deleted = True
            get_after = self.client.get(
                f"/api/visits/{vid}/checklist-y",
                headers=self._auth_headers,
            )
            list_after = self.client.get("/api/visits", headers=self._auth_headers)
            still_listed = any(
                v.get("visit_id") == vid
                for v in (list_after.json() if list_after.status_code == 200 else [])
            )
            del_ok = get_after.status_code == 404 and not still_listed
            del_detail = (
                f"DELETE HTTP 200, subsequent GET HTTP {get_after.status_code}, "
                f"in_list={still_listed}"
            )
        self.record("7a", "DELETE /visits/{id} erases visit and GET returns 404", del_ok, del_detail, t0)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Full HTTP end-to-end verifier for Reonic Site Visit Copilot."
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Running FastAPI server base URL (default: http://127.0.0.1:8000).",
    )
    parser.add_argument(
        "--token-env",
        default="API_TOKEN",
        help="Environment variable name holding the bearer API token (default: API_TOKEN).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=180.0,
        help="Per-request HTTP timeout in seconds (default: 180).",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to export structured JSON check results.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    base_url = str(args.base_url).strip()
    if not base_url.startswith(("http://", "https://")):
        print("ERROR: --base-url must start with http:// or https://", file=sys.stderr)
        return 2

    token = os.environ.get(str(args.token_env), "").strip()
    if not token:
        print(
            f"ERROR: environment variable {args.token_env!r} is empty or unset.",
            file=sys.stderr,
        )
        return 2

    started = time.perf_counter()
    runner = E2ERunner(base_url=base_url, token=token, timeout=float(args.timeout))
    try:
        all_passed = runner.run_all()
    finally:
        runner.close()

    total_ms = round((time.perf_counter() - started) * 1000.0, 1)
    passed_count = sum(1 for r in runner.results if r.passed)
    total_count = len(runner.results)
    failed = [r for r in runner.results if not r.passed]

    print("\n=== E2E Summary ===")
    print(f"Checks passed: {passed_count}/{total_count} in {total_ms:.1f} ms")
    if failed:
        print("Failed checks:")
        for r in failed:
            print(f"  - {r.step} {r.name}: {r.detail}")
        print("RESULT: FAIL")
    else:
        print("RESULT: PASS")

    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(
                {
                    "base_url": base_url,
                    "passed": all_passed,
                    "passed_count": passed_count,
                    "total_count": total_count,
                    "total_ms": total_ms,
                    "checks": [asdict(r) for r in runner.results],
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        print(f"JSON report written to {args.json_out}")

    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
