"""Crash-safe event-sourced VisitStore with per-visit locking and persistent idempotency.

Zero-teammate-complexity persistence layer for Reonic Site Visit Copilot:
- Pure Python stdlib + Pydantic v2 (zero external DB daemons or new env vars).
- Per-visit ``asyncio.Lock`` (``visit_lock``) + ``threading.RLock`` (``visit_sync_lock``)
  to prevent lost updates between concurrent ``PATCH /items/{id}`` and ``POST /sync``.
- Write-ahead append-only ``events.jsonl`` (flush + fsync) paired with atomic
  ``snapshot.json`` writes (unique same-dir ``.tmp`` + fsync + ``os.replace``).
- Automatic startup recovery with corrupt-line resilience and self-healing snapshots.
- Built-in per-visit and create-visit persistent idempotency ledger rebuilt from disk.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import threading
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from weakref import WeakKeyDictionary

from pydantic import BaseModel, Field, ValidationError

from app.contracts.common import utc_now
from app.contracts.ui_views import ChecklistYView, VisitSummaryView
from app.security import redact_pii_dict

log = logging.getLogger("visit_store")

DEFAULT_VISITS_DIR = Path("data/visits")
_SAFE_VISIT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
SAFE_VISIT_ID_RE = _SAFE_VISIT_ID_RE
MAX_IDEMPOTENCY_KEY_LENGTH = 256
_TMP_PREFIX = ".snapshot."
_TMP_SUFFIX = ".tmp"
_REPLACE_MAX_ATTEMPTS = 5
_REPLACE_BASE_DELAY_SECONDS = 0.005

VisitEventType = Literal[
    "visit_created",
    "d2_event",
    "item_patched",
    "flag_patched",
    "snapshot_saved",
    "idempotency_recorded",
]


class VisitAlreadyExistsError(ValueError):
    """Raised when creating a visit whose visit_id already exists without matching idempotency."""

    def __init__(self, visit_id: str) -> None:
        self.visit_id = visit_id
        super().__init__(f"Visit {visit_id!r} already exists.")


class StaleRevisionError(ValueError):
    """Raised when save_snapshot is asked not to bump and receives a regressing visit_revision."""

    def __init__(self, visit_id: str, *, expected_min: int, provided: int) -> None:
        self.visit_id = visit_id
        self.expected_min = expected_min
        self.provided = provided
        super().__init__(
            f"Stale visit_revision for visit {visit_id!r}: "
            f"expected >= {expected_min}, got {provided}."
        )


class VisitEvent(BaseModel):
    """Single newline-delimited audit and recovery record persisted in events.jsonl."""

    seq: int = Field(ge=1)
    event_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    visit_id: str = Field(min_length=1, max_length=64)
    event_type: VisitEventType
    visit_revision: int = Field(default=1, ge=1)
    idempotency_key: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    recorded_at: datetime = Field(default_factory=utc_now)


class RecoveryStats(BaseModel):
    """Observability counters captured during VisitStore startup recovery."""

    loaded_visits: int = 0
    replayed_from_events: int = 0
    skipped_corrupt_lines: int = 0
    skipped_corrupt_dirs: int = 0
    cleaned_temp_files: int = 0


def validate_visit_id(visit_id: str) -> str:
    """Validate visit_id against the strict filesystem-safe allowlist ``^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$``."""
    if not isinstance(visit_id, str) or not _SAFE_VISIT_ID_RE.fullmatch(visit_id):
        raise ValueError(
            "Invalid visit_id: must match ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$ "
            "with no leading punctuation, path separators, or traversal."
        )
    return visit_id


def _normalize_optional_key(key: str | None) -> str | None:
    if key is None:
        return None
    cleaned = key.strip()
    if not cleaned:
        return None
    if len(cleaned) > MAX_IDEMPOTENCY_KEY_LENGTH or any(ord(ch) < 32 for ch in cleaned):
        raise ValueError("Invalid idempotency_key: exceeds max length or contains control chars.")
    return cleaned


def _require_idempotency_key(key: str) -> str:
    if not isinstance(key, str):
        raise TypeError("idempotency_key must be a non-empty string.")
    normalized = _normalize_optional_key(key)
    if normalized is None:
        raise ValueError("idempotency_key must be a non-empty string.")
    return normalized


def _utc_epoch(dt: datetime) -> float:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC).timestamp()
    return dt.astimezone(UTC).timestamp()


def _atomic_write_text(target_path: Path, content: str, *, fsync: bool) -> None:
    """Atomically write UTF-8 text via a unique sibling .tmp file, fsync, and os.replace."""
    parent = target_path.parent
    parent.mkdir(parents=True, exist_ok=True)
    tmp_path = parent / f"{_TMP_PREFIX}{uuid.uuid4().hex}{_TMP_SUFFIX}"
    try:
        with tmp_path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            if fsync:
                os.fsync(handle.fileno())

        last_err: PermissionError | None = None
        for attempt in range(_REPLACE_MAX_ATTEMPTS):
            try:
                os.replace(tmp_path, target_path)
                last_err = None
                break
            except PermissionError as exc:
                # Transient WinError 5 / 32 when antivirus or a concurrent reader briefly holds target.
                last_err = exc
                if attempt + 1 < _REPLACE_MAX_ATTEMPTS:
                    time.sleep(_REPLACE_BASE_DELAY_SECONDS * (attempt + 1))
        if last_err is not None:
            raise last_err
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            log.warning("Failed to remove temporary snapshot file in %s", parent.name)
        raise


def _append_jsonl_line(events_path: Path, record: dict[str, Any], *, fsync: bool) -> None:
    """Append one compact UTF-8 JSON line to events.jsonl with flush and optional fsync."""
    events_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
    with events_path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line)
        handle.flush()
        if fsync:
            os.fsync(handle.fileno())


class VisitStore:
    """Crash-safe event-sourced visit store with per-visit locking and persistent idempotency.

    Storage layout::

        <base_dir>/<safe_visit_id>/
            events.jsonl     # write-ahead append-only VisitEvent log (PII-redacted by default)
            snapshot.json    # atomically replaced latest ChecklistYView snapshot
    """

    def __init__(
        self,
        base_dir: str | Path = DEFAULT_VISITS_DIR,
        *,
        fsync: bool = True,
        redact_event_pii: bool = True,
        redact_snapshot_pii: bool = False,
    ) -> None:
        self._base_dir = Path(base_dir).resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)
        self._fsync = fsync
        self._redact_event_pii = redact_event_pii
        self._redact_snapshot_pii = redact_snapshot_pii

        self._meta_lock = threading.RLock()
        self._create_lock = threading.RLock()
        self._visit_thread_locks: dict[str, threading.RLock] = {}
        self._loop_locks: WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Lock]] = (
            WeakKeyDictionary()
        )

        self._visits: dict[str, ChecklistYView] = {}
        self._events: dict[str, list[VisitEvent]] = {}
        self._next_seq: dict[str, int] = {}
        self._idempotency_keys: dict[str, set[str]] = {}
        self._idempotency_events: dict[str, dict[str, VisitEvent]] = {}
        self._create_idempotency_index: dict[str, str] = {}
        self._recovery_stats = RecoveryStats()

        self._recover_from_disk()

    @property
    def base_dir(self) -> Path:
        """Resolved root directory holding per-visit subdirectories."""
        return self._base_dir

    @property
    def recovery_stats(self) -> RecoveryStats:
        """Return startup recovery diagnostics (defensive copy)."""
        return self._recovery_stats.model_copy(deep=True)

    def _visit_dir(self, visit_id: str) -> Path:
        safe_id = validate_visit_id(visit_id)
        root = self._base_dir.resolve()
        target = (root / safe_id).resolve()
        if target == root or target.parent != root or not target.is_relative_to(root):
            raise ValueError(f"Resolved visit directory escapes base_dir for visit {safe_id!r}.")
        return target

    def _events_path(self, visit_id: str) -> Path:
        return self._visit_dir(visit_id) / "events.jsonl"

    def _snapshot_path(self, visit_id: str) -> Path:
        return self._visit_dir(visit_id) / "snapshot.json"

    def _get_thread_lock(self, visit_id: str) -> threading.RLock:
        safe_id = validate_visit_id(visit_id)
        with self._meta_lock:
            lock = self._visit_thread_locks.get(safe_id)
            if lock is None:
                lock = threading.RLock()
                self._visit_thread_locks[safe_id] = lock
            return lock

    @asynccontextmanager
    async def visit_lock(self, visit_id: str) -> AsyncIterator[None]:
        """Serialize async operations for a single visit_id without blocking the event loop.

        Holds ``_meta_lock`` only while retrieving/creating the loop-scoped ``asyncio.Lock``
        and never across ``await``.
        """
        safe_id = validate_visit_id(visit_id)
        loop = asyncio.get_running_loop()
        with self._meta_lock:
            per_loop = self._loop_locks.get(loop)
            if per_loop is None:
                per_loop = {}
                self._loop_locks[loop] = per_loop
            async_lock = per_loop.get(safe_id)
            if async_lock is None:
                async_lock = asyncio.Lock()
                per_loop[safe_id] = async_lock
        async with async_lock:
            yield

    @contextmanager
    def visit_sync_lock(self, visit_id: str) -> Iterator[None]:
        """Serialize synchronous / threadpool operations for a single visit_id."""
        lock = self._get_thread_lock(visit_id)
        with lock:
            yield

    def _prepare_event_payload(
        self,
        payload: dict[str, Any] | None,
        *,
        snapshot_view: ChecklistYView | None = None,
    ) -> dict[str, Any]:
        combined: dict[str, Any] = dict(payload) if payload else {}
        if snapshot_view is not None:
            combined["snapshot"] = snapshot_view.model_dump(mode="json")
        if self._redact_event_pii:
            return redact_pii_dict(combined)
        return combined

    def _serialize_snapshot(self, view: ChecklistYView) -> str:
        data = view.model_dump(mode="json")
        if self._redact_snapshot_pii:
            data = redact_pii_dict(data)
        return json.dumps(data, ensure_ascii=False, indent=2) + "\n"

    def _write_event_locked(
        self,
        visit_id: str,
        event_type: VisitEventType,
        *,
        visit_revision: int,
        payload: dict[str, Any],
        idempotency_key: str | None = None,
    ) -> VisitEvent:
        """Write one event to events.jsonl and update in-memory event/idempotency structures.

        Caller must hold the per-visit threading.RLock.
        """
        seq = self._next_seq.get(visit_id, 0) + 1
        event = VisitEvent(
            seq=seq,
            visit_id=visit_id,
            event_type=event_type,
            visit_revision=max(1, visit_revision),
            idempotency_key=idempotency_key,
            payload=payload,
        )
        _append_jsonl_line(
            self._events_path(visit_id),
            event.model_dump(mode="json"),
            fsync=self._fsync,
        )
        with self._meta_lock:
            self._next_seq[visit_id] = seq
            self._events.setdefault(visit_id, []).append(event)
            if idempotency_key is not None:
                self._idempotency_keys.setdefault(visit_id, set()).add(idempotency_key)
                self._idempotency_events.setdefault(visit_id, {})[idempotency_key] = event
                if event_type == "visit_created":
                    self._create_idempotency_index.setdefault(idempotency_key, visit_id)
        return event

    def create_visit(
        self,
        view: ChecklistYView,
        *,
        idempotency_key: str | None = None,
    ) -> ChecklistYView:
        """Persist a new visit (events.jsonl first, then atomic snapshot.json).

        - If ``idempotency_key`` was already used for ``create_visit``, returns a defensive
          copy of that existing visit's latest snapshot without creating a duplicate.
        - If ``view.visit_id`` already exists without a matching ``idempotency_key``,
          raises ``VisitAlreadyExistsError``.
        """
        safe_id = validate_visit_id(view.visit_id)
        norm_key = _normalize_optional_key(idempotency_key)

        with self._create_lock:
            if norm_key is not None:
                with self._meta_lock:
                    existing_id = self._create_idempotency_index.get(norm_key)
                    if existing_id is not None:
                        existing_view = self._visits.get(existing_id)
                        if existing_view is not None:
                            return existing_view.model_copy(deep=True)

            visit_lock = self._get_thread_lock(safe_id)
            with visit_lock:
                with self._meta_lock:
                    if norm_key is not None:
                        existing_id = self._create_idempotency_index.get(norm_key)
                        if existing_id is not None and existing_id in self._visits:
                            return self._visits[existing_id].model_copy(deep=True)
                    if safe_id in self._visits:
                        raise VisitAlreadyExistsError(safe_id)

                persisted = view.model_copy(deep=True)
                event_payload = self._prepare_event_payload(None, snapshot_view=persisted)
                # Write-ahead: append + fsync events.jsonl BEFORE atomic snapshot.json replace.
                self._write_event_locked(
                    safe_id,
                    "visit_created",
                    visit_revision=persisted.visit_revision,
                    payload=event_payload,
                    idempotency_key=norm_key,
                )
                _atomic_write_text(
                    self._snapshot_path(safe_id),
                    self._serialize_snapshot(persisted),
                    fsync=self._fsync,
                )
                with self._meta_lock:
                    self._visits[safe_id] = persisted
                    if norm_key is not None:
                        self._create_idempotency_index[norm_key] = safe_id
                return persisted.model_copy(deep=True)

    def get_visit(self, visit_id: str) -> ChecklistYView | None:
        """Return a defensive copy of the latest ChecklistYView, or None if not found."""
        safe_id = validate_visit_id(visit_id)
        with self._meta_lock:
            view = self._visits.get(safe_id)
            return view.model_copy(deep=True) if view is not None else None

    def has_visit(self, visit_id: str) -> bool:
        """Return True if a persisted visit snapshot exists for visit_id."""
        safe_id = validate_visit_id(visit_id)
        with self._meta_lock:
            return safe_id in self._visits

    def list_visits(self) -> list[VisitSummaryView]:
        """Return all VisitSummaryView records sorted newest-first (tie-break visit_id asc)."""
        with self._meta_lock:
            items = list(self._visits.items())
        items.sort(key=lambda pair: (-_utc_epoch(pair[1].summary.updated_at), pair[0]))
        return [view.summary.model_copy(deep=True) for _, view in items]

    def delete_visit(self, visit_id: str) -> bool:
        """Safely delete a visit directory from disk and purge all in-memory state."""
        safe_id = validate_visit_id(visit_id)
        root = self._base_dir.resolve()
        target = self._visit_dir(safe_id)
        visit_lock = self._get_thread_lock(safe_id)

        with self._create_lock, visit_lock:
            existed_in_mem = False
            with self._meta_lock:
                if safe_id in self._visits:
                    existed_in_mem = True
                    self._visits.pop(safe_id, None)
                if safe_id in self._events:
                    existed_in_mem = True
                    self._events.pop(safe_id, None)
                self._next_seq.pop(safe_id, None)
                self._idempotency_keys.pop(safe_id, None)
                self._idempotency_events.pop(safe_id, None)
                stale_create_keys = [
                    k for k, v in self._create_idempotency_index.items() if v == safe_id
                ]
                for key in stale_create_keys:
                    self._create_idempotency_index.pop(key, None)

            existed_on_disk = False
            if target.exists():
                resolved = target.resolve()
                if resolved == root or resolved.parent != root or not resolved.is_relative_to(root):
                    raise ValueError(
                        f"Refusing to delete path outside base_dir for visit {safe_id!r}."
                    )
                shutil.rmtree(resolved)
                existed_on_disk = True

            return existed_in_mem or existed_on_disk

    def save_snapshot(
        self,
        view: ChecklistYView,
        *,
        event_type: VisitEventType = "snapshot_saved",
        event_payload: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        bump_revision: bool = True,
    ) -> ChecklistYView:
        """Persist an updated (or new) ChecklistYView with write-ahead event log + atomic snapshot.

        - Gracefully upserts if ``view.visit_id`` does not exist yet.
        - Deduplicates cleanly if ``idempotency_key`` was already processed for this visit.
        - Enforces strictly monotonic ``visit_revision``: if ``view.visit_revision <= prev_rev``
          and ``bump_revision=True``, bumps to ``prev_rev + 1``; if ``bump_revision=False`` and
          ``view.visit_revision < prev_rev``, raises ``StaleRevisionError``.
        """
        safe_id = validate_visit_id(view.visit_id)
        norm_key = _normalize_optional_key(idempotency_key)
        visit_lock = self._get_thread_lock(safe_id)

        with visit_lock:
            with self._meta_lock:
                existing = self._visits.get(safe_id)
                seen_keys = self._idempotency_keys.get(safe_id)
                if (
                    norm_key is not None
                    and seen_keys is not None
                    and norm_key in seen_keys
                    and existing is not None
                ):
                    return existing.model_copy(deep=True)

            persisted = view.model_copy(deep=True)
            if existing is not None:
                prev_rev = existing.visit_revision
                if persisted.visit_revision <= prev_rev:
                    if bump_revision:
                        persisted = persisted.model_copy(
                            update={"visit_revision": prev_rev + 1}
                        )
                    elif persisted.visit_revision < prev_rev:
                        raise StaleRevisionError(
                            safe_id,
                            expected_min=prev_rev,
                            provided=persisted.visit_revision,
                        )

            prepared_payload = self._prepare_event_payload(
                event_payload,
                snapshot_view=persisted,
            )
            # Write-ahead: append + fsync events.jsonl BEFORE atomic snapshot.json replace.
            self._write_event_locked(
                safe_id,
                event_type,
                visit_revision=persisted.visit_revision,
                payload=prepared_payload,
                idempotency_key=norm_key,
            )
            _atomic_write_text(
                self._snapshot_path(safe_id),
                self._serialize_snapshot(persisted),
                fsync=self._fsync,
            )
            with self._meta_lock:
                self._visits[safe_id] = persisted
            return persisted.model_copy(deep=True)

    def append_event(
        self,
        visit_id: str,
        event_type: VisitEventType,
        payload: dict[str, Any] | None = None,
        *,
        idempotency_key: str | None = None,
        visit_revision: int | None = None,
    ) -> VisitEvent:
        """Append one durable event to ``<visit_id>/events.jsonl``.

        If ``idempotency_key`` was already recorded for ``visit_id``, returns a defensive
        copy of the original ``VisitEvent`` without writing a duplicate line.
        """
        safe_id = validate_visit_id(visit_id)
        norm_key = _normalize_optional_key(idempotency_key)
        visit_lock = self._get_thread_lock(safe_id)

        with visit_lock:
            with self._meta_lock:
                if norm_key is not None:
                    existing_event = self._idempotency_events.get(safe_id, {}).get(norm_key)
                    if existing_event is not None:
                        return existing_event.model_copy(deep=True)
                current = self._visits.get(safe_id)
                resolved_revision = (
                    visit_revision
                    if visit_revision is not None
                    else (current.visit_revision if current is not None else 1)
                )

            prepared_payload = self._prepare_event_payload(payload)
            event = self._write_event_locked(
                safe_id,
                event_type,
                visit_revision=resolved_revision,
                payload=prepared_payload,
                idempotency_key=norm_key,
            )
            return event.model_copy(deep=True)

    def get_events(self, visit_id: str, *, since_seq: int = 0) -> list[VisitEvent]:
        """Return ordered VisitEvent records for visit_id (optionally with seq > since_seq)."""
        safe_id = validate_visit_id(visit_id)
        with self._meta_lock:
            events = list(self._events.get(safe_id, ()))
        if since_seq > 0:
            return [ev.model_copy(deep=True) for ev in events if ev.seq > since_seq]
        return [ev.model_copy(deep=True) for ev in events]

    def has_idempotency_key(self, visit_id: str, key: str) -> bool:
        """Return True if ``key`` has already been processed for ``visit_id``."""
        safe_id = validate_visit_id(visit_id)
        if not isinstance(key, str):
            return False
        norm_key = key.strip()
        if not norm_key:
            return False
        with self._meta_lock:
            return norm_key in self._idempotency_keys.get(safe_id, ())

    def register_idempotency_key(
        self,
        visit_id: str,
        key: str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        """Atomically check-and-register a persistent idempotency key for ``visit_id``.

        Returns ``True`` if newly registered (and persisted to ``events.jsonl``),
        or ``False`` if the key was already present.
        """
        safe_id = validate_visit_id(visit_id)
        norm_key = _require_idempotency_key(key)
        visit_lock = self._get_thread_lock(safe_id)

        with visit_lock:
            with self._meta_lock:
                seen = self._idempotency_keys.get(safe_id)
                if seen is not None and norm_key in seen:
                    return False
                current = self._visits.get(safe_id)
                rev = current.visit_revision if current is not None else 1

            prepared_payload = self._prepare_event_payload(metadata)
            self._write_event_locked(
                safe_id,
                "idempotency_recorded",
                visit_revision=rev,
                payload=prepared_payload,
                idempotency_key=norm_key,
            )
            return True

    def _cleanup_stale_temps(self, visit_dir: Path) -> int:
        cleaned = 0
        for child in visit_dir.iterdir():
            if (
                child.is_file()
                and child.name.startswith(_TMP_PREFIX)
                and child.name.endswith(_TMP_SUFFIX)
            ):
                try:
                    child.unlink(missing_ok=True)
                    cleaned += 1
                except OSError:
                    log.warning(
                        "Unable to clean stale temp file in visit directory %s", visit_dir.name
                    )
        return cleaned

    def _read_events_file(
        self,
        visit_id: str,
        events_path: Path,
    ) -> tuple[list[VisitEvent], ChecklistYView | None, int]:
        """Parse events.jsonl line-by-line in binary mode, skipping corrupt/truncated lines."""
        events: list[VisitEvent] = []
        latest_snapshot: ChecklistYView | None = None
        skipped_lines = 0

        if not events_path.is_file():
            return events, latest_snapshot, skipped_lines

        with events_path.open("rb") as handle:
            for line_no, raw_line in enumerate(handle, start=1):
                stripped = raw_line.strip()
                if not stripped:
                    continue
                try:
                    text = stripped.decode("utf-8")
                    raw_obj = json.loads(text)
                    if not isinstance(raw_obj, dict):
                        raise TypeError("Event line is not a JSON object.")
                    event = VisitEvent.model_validate(raw_obj)
                    if event.visit_id != visit_id:
                        raise ValueError("Event visit_id does not match directory.")
                except (
                    UnicodeDecodeError,
                    json.JSONDecodeError,
                    ValidationError,
                    TypeError,
                    ValueError,
                ):
                    skipped_lines += 1
                    log.warning(
                        "Skipping corrupt events.jsonl line %d for visit %s",
                        line_no,
                        visit_id,
                    )
                    continue

                events.append(event)
                snap_payload = event.payload.get("snapshot")
                if isinstance(snap_payload, dict):
                    try:
                        candidate = ChecklistYView.model_validate(snap_payload)
                        if candidate.visit_id == visit_id and (
                            latest_snapshot is None
                            or candidate.visit_revision >= latest_snapshot.visit_revision
                        ):
                            latest_snapshot = candidate
                    except ValidationError:
                        log.warning(
                            "Skipping invalid embedded snapshot at seq=%d for visit %s",
                            event.seq,
                            visit_id,
                        )
        return events, latest_snapshot, skipped_lines

    def _read_snapshot_file(self, visit_id: str, snapshot_path: Path) -> ChecklistYView | None:
        if not snapshot_path.is_file():
            return None
        try:
            raw_text = snapshot_path.read_text(encoding="utf-8")
            loaded = ChecklistYView.model_validate_json(raw_text)
        except (OSError, UnicodeDecodeError, ValidationError, ValueError):
            log.warning("Snapshot file corrupt or unreadable for visit %s; will try replay.", visit_id)
            return None
        if loaded.visit_id != visit_id:
            log.warning(
                "Snapshot visit_id mismatch in directory %s; ignoring snapshot file.", visit_id
            )
            return None
        return loaded

    @staticmethod
    def _merge_unredacted_fields(base_obj: Any, newer_obj: Any) -> Any:
        """Preserve non-redacted strings from an existing snapshot when replaying redacted WAL."""
        if newer_obj == "[REDACTED]" and isinstance(base_obj, str) and base_obj and base_obj != "[REDACTED]":
            return base_obj
        if isinstance(newer_obj, dict) and isinstance(base_obj, dict):
            merged: dict[str, Any] = {}
            for k, v in newer_obj.items():
                if k in base_obj:
                    merged[k] = VisitStore._merge_unredacted_fields(base_obj[k], v)
                else:
                    merged[k] = v
            return merged
        if isinstance(newer_obj, list) and isinstance(base_obj, list):
            if len(newer_obj) == len(base_obj):
                return [
                    VisitStore._merge_unredacted_fields(b_item, n_item)
                    for b_item, n_item in zip(base_obj, newer_obj, strict=False)
                ]
            # Match dict items by stable identifier when list lengths diverge.
            id_keys = ("item_id", "part_id", "fact_id", "flag_id", "block_index", "segment_index")
            id_key = next(
                (
                    k
                    for k in id_keys
                    if all(isinstance(x, dict) and k in x for x in newer_obj)
                    and all(isinstance(x, dict) and k in x for x in base_obj)
                ),
                None,
            )
            if id_key is not None:
                base_by_id = {x[id_key]: x for x in base_obj}
                return [
                    VisitStore._merge_unredacted_fields(base_by_id[x[id_key]], x)
                    if x[id_key] in base_by_id
                    else x
                    for x in newer_obj
                ]
        return newer_obj

    @classmethod
    def _preserve_snapshot_unredacted_fields(
        cls,
        file_snapshot: ChecklistYView,
        event_snapshot: ChecklistYView,
    ) -> ChecklistYView:
        """Replay a newer redacted WAL snapshot without clobbering unredacted snapshot PII."""
        merged_dict = cls._merge_unredacted_fields(
            file_snapshot.model_dump(mode="json"),
            event_snapshot.model_dump(mode="json"),
        )
        try:
            return ChecklistYView.model_validate(merged_dict)
        except ValidationError:
            return event_snapshot

    def _recover_from_disk(self) -> None:
        """Auto-load snapshots and rebuild event/idempotency ledgers from base_dir."""
        stats = RecoveryStats()
        if not self._base_dir.is_dir():
            self._recovery_stats = stats
            return

        root = self._base_dir.resolve()
        for entry in sorted(self._base_dir.iterdir(), key=lambda p: p.name):
            if not entry.is_dir():
                continue
            if not _SAFE_VISIT_ID_RE.fullmatch(entry.name):
                stats.skipped_corrupt_dirs += 1
                log.warning("Skipping visit directory with unsafe name.")
                continue
            resolved = entry.resolve()
            if resolved == root or resolved.parent != root or not resolved.is_relative_to(root):
                stats.skipped_corrupt_dirs += 1
                log.warning("Skipping symlinked visit directory outside base_dir.")
                continue

            visit_id = entry.name
            stats.cleaned_temp_files += self._cleanup_stale_temps(resolved)

            events, event_snapshot, skipped_lines = self._read_events_file(
                visit_id, resolved / "events.jsonl"
            )
            stats.skipped_corrupt_lines += skipped_lines

            if events:
                self._events[visit_id] = events
                self._next_seq[visit_id] = max(ev.seq for ev in events)
                key_set = self._idempotency_keys.setdefault(visit_id, set())
                key_events = self._idempotency_events.setdefault(visit_id, {})
                for ev in events:
                    if ev.idempotency_key:
                        key_set.add(ev.idempotency_key)
                        key_events.setdefault(ev.idempotency_key, ev)
                        if ev.event_type == "visit_created":
                            self._create_idempotency_index.setdefault(
                                ev.idempotency_key, visit_id
                            )

            file_snapshot = self._read_snapshot_file(visit_id, resolved / "snapshot.json")
            chosen_snapshot: ChecklistYView | None = None
            needs_heal = False

            if file_snapshot is not None and event_snapshot is not None:
                if event_snapshot.visit_revision > file_snapshot.visit_revision:
                    chosen_snapshot = self._preserve_snapshot_unredacted_fields(
                        file_snapshot,
                        event_snapshot,
                    )
                    needs_heal = True
                else:
                    chosen_snapshot = file_snapshot
            elif file_snapshot is not None:
                chosen_snapshot = file_snapshot
            elif event_snapshot is not None:
                chosen_snapshot = event_snapshot
                needs_heal = True

            if chosen_snapshot is not None:
                self._visits[visit_id] = chosen_snapshot
                stats.loaded_visits += 1
                if needs_heal:
                    stats.replayed_from_events += 1
                    try:
                        _atomic_write_text(
                            resolved / "snapshot.json",
                            self._serialize_snapshot(chosen_snapshot),
                            fsync=self._fsync,
                        )
                    except OSError:
                        log.warning("Failed to self-heal snapshot.json for visit %s", visit_id)
            elif not events:
                stats.skipped_corrupt_dirs += 1

        self._recovery_stats = stats


__all__ = [
    "DEFAULT_VISITS_DIR",
    "SAFE_VISIT_ID_RE",
    "RecoveryStats",
    "StaleRevisionError",
    "VisitAlreadyExistsError",
    "VisitEvent",
    "VisitEventType",
    "VisitStore",
    "validate_visit_id",
]
