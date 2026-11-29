"""Comprehensive unit and crash-recovery tests for app.adapters.visit_store (B8)."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.adapters.visit_store import (
    StaleRevisionError,
    VisitAlreadyExistsError,
    VisitStore,
    validate_visit_id,
)
from app.contracts.common import BuildingType, EraBucket, FieldStatus, ProjectScope
from app.contracts.ui_views import (
    BlockView,
    ChecklistYView,
    D1Intake,
    ItemView,
    SegmentView,
    VisitSummaryView,
)


def _make_visit(
    visit_id: str = "visit_001",
    *,
    visit_revision: int = 1,
    street_address: str | None = "Musterstrasse 42",
    updated_at: datetime | None = None,
    text_value: str | None = "initial",
) -> ChecklistYView:
    ts = updated_at or datetime(2026, 11, 28, 12, 0, 0, tzinfo=UTC)
    intake = D1Intake(
        postal_code="80331",
        construction_year=1972,
        project_scope=[ProjectScope.HEAT_PUMP, ProjectScope.PV],
        building_type=BuildingType.SFH,
        street_address=street_address,
        city="Munich",
    )
    item = ItemView(
        item_id="item-main-001",
        item_type="Freetext",
        title="Meter Cabinet Notes",
        status=FieldStatus.FILLED if text_value else FieldStatus.MISSING,
        text_value=text_value,
    )
    segment = SegmentView(segment_index=0, name="Electrical", items=[item])
    block = BlockView(block_index=0, name="Site Survey", segments=[segment])
    summary = VisitSummaryView(
        visit_id=visit_id,
        checklist_id=intake.checklist_id,
        postal_code=intake.postal_code,
        city=intake.city,
        era_bucket=EraBucket.ERA_1969_1978,
        project_scope=intake.project_scope,
        building_type=intake.building_type,
        created_at=ts,
        updated_at=ts,
        total_items=1,
        filled_items=1 if text_value else 0,
    )
    return ChecklistYView(
        visit_id=visit_id,
        checklist_id=intake.checklist_id,
        visit_revision=visit_revision,
        intake=intake,
        blocks=[block],
        summary=summary,
        generated_at=ts,
    )


# ---------------------------------------------------------------------------
# 1. Path safety & visit_id validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "good_id",
    ["a", "visit_01", "V-2026-abc_XYZ", "0" * 64],
)
def test_validate_visit_id_accepts_safe_ids(good_id: str) -> None:
    assert validate_visit_id(good_id) == good_id


@pytest.mark.parametrize(
    "bad_id",
    [
        "",
        " ",
        ".",
        "..",
        "../escape",
        "..\\escape",
        "dir/sub",
        "dir\\sub",
        "visit.json",
        "visit id",
        "visit\x00id",
        "visit\nid",
        "x" * 65,
        "über-visit",
    ],
)
def test_validate_visit_id_rejects_traversal_and_unsafe_names(
    tmp_path: Path,
    bad_id: str,
) -> None:
    store = VisitStore(tmp_path / "visits", fsync=False)
    with pytest.raises(ValueError):
        validate_visit_id(bad_id)
    with pytest.raises(ValueError):
        store.get_visit(bad_id)
    with pytest.raises(ValueError):
        store.append_event(bad_id, "d2_event", {"note": "x"})
    with pytest.raises(ValueError):
        store.register_idempotency_key(bad_id, "key-1")
    with pytest.raises(ValueError), store.visit_sync_lock(bad_id):
        pass

    async def _try_async_lock() -> None:
        async with store.visit_lock(bad_id):
            pass

    with pytest.raises(ValueError):
        asyncio.run(_try_async_lock())


# ---------------------------------------------------------------------------
# 2. CRUD, defensive copies, duplicate create_visit, upsert, deterministic list
# ---------------------------------------------------------------------------


def test_create_get_list_and_defensive_copies(tmp_path: Path) -> None:
    store = VisitStore(tmp_path / "visits", fsync=False)
    t1 = datetime(2026, 11, 28, 10, 0, 0, tzinfo=UTC)
    t2 = t1 + timedelta(minutes=5)

    v_b = _make_visit("visit_b", updated_at=t2)
    v_a = _make_visit("visit_a", updated_at=t2)
    v_old = _make_visit("visit_old", updated_at=t1)

    created_b = store.create_visit(v_b)
    store.create_visit(v_old)
    store.create_visit(v_a)

    # Mutating caller objects must NOT corrupt internal store state.
    v_b.blocks[0].segments[0].items[0].text_value = "mutated_input"
    created_b.blocks[0].segments[0].items[0].text_value = "mutated_output"

    fetched = store.get_visit("visit_b")
    assert fetched is not None
    assert fetched.blocks[0].segments[0].items[0].text_value == "initial"
    assert fetched.intake.street_address == "Musterstrasse 42"

    # Mutating get_visit return value must also be isolated.
    fetched.blocks[0].segments[0].items[0].text_value = "mutated_fetched"
    refetched = store.get_visit("visit_b")
    assert refetched is not None
    assert refetched.blocks[0].segments[0].items[0].text_value == "initial"

    # Deterministic newest-first ordering with visit_id ascending tie-break.
    summaries = store.list_visits()
    assert [s.visit_id for s in summaries] == ["visit_a", "visit_b", "visit_old"]
    assert store.has_visit("visit_a") is True
    assert store.has_visit("visit_missing") is False
    assert store.get_visit("visit_missing") is None


def test_duplicate_create_visit_raises_without_idempotency_key(tmp_path: Path) -> None:
    store = VisitStore(tmp_path / "visits", fsync=False)
    v = _make_visit("visit_dup")
    store.create_visit(v)
    with pytest.raises(VisitAlreadyExistsError):
        store.create_visit(v)


def test_create_visit_idempotency_across_restarts_and_updates(tmp_path: Path) -> None:
    base = tmp_path / "visits"
    store1 = VisitStore(base, fsync=False)
    first = store1.create_visit(_make_visit("visit_first"), idempotency_key="create-req-42")
    assert first.visit_id == "visit_first"

    # Update visit to revision 2.
    first.blocks[0].segments[0].items[0].text_value = "updated"
    updated = store1.save_snapshot(first, event_type="item_patched")
    assert updated.visit_revision == 2

    # Retry create_visit with same idempotency_key (even with a newly generated visit_id).
    retry_same_proc = store1.create_visit(
        _make_visit("visit_second"),
        idempotency_key="create-req-42",
    )
    assert retry_same_proc.visit_id == "visit_first"
    assert retry_same_proc.visit_revision == 2
    assert store1.has_visit("visit_second") is False

    # Simulate process restart and retry again.
    store2 = VisitStore(base, fsync=False)
    retry_after_restart = store2.create_visit(
        _make_visit("visit_third"),
        idempotency_key="create-req-42",
    )
    assert retry_after_restart.visit_id == "visit_first"
    assert retry_after_restart.visit_revision == 2
    assert not (base / "visit_third").exists()


def test_save_snapshot_upserts_and_enforces_monotonic_revision(tmp_path: Path) -> None:
    store = VisitStore(tmp_path / "visits", fsync=False)
    # Upsert directly without prior create_visit.
    v1 = store.save_snapshot(_make_visit("visit_upsert", visit_revision=1))
    assert v1.visit_revision == 1
    assert store.has_visit("visit_upsert")

    # Caller forgot to bump visit_revision -> auto-bumped from 1 to 2.
    v1.blocks[0].segments[0].items[0].text_value = "step2"
    v2 = store.save_snapshot(v1, event_type="item_patched")
    assert v2.visit_revision == 2

    # Caller already incremented visit_revision (2 -> 3) -> stays 3, not 4.
    v2.visit_revision = 3
    v2.blocks[0].segments[0].items[0].text_value = "step3"
    v3 = store.save_snapshot(v2, event_type="flag_patched")
    assert v3.visit_revision == 3

    # Regressing revision with bump_revision=False raises StaleRevisionError.
    stale = v3.model_copy(update={"visit_revision": 2})
    with pytest.raises(StaleRevisionError):
        store.save_snapshot(stale, bump_revision=False)


# ---------------------------------------------------------------------------
# 3. Crash-safety, startup recovery, self-healing, corrupt-line resilience
# ---------------------------------------------------------------------------


def test_normal_restart_recovery_preserves_snapshot_and_events(tmp_path: Path) -> None:
    base = tmp_path / "visits"
    store1 = VisitStore(base, fsync=True)
    v = store1.create_visit(_make_visit("visit_restart", street_address="Hauptstr. 7"))
    v.blocks[0].segments[0].items[0].text_value = "confirmed_35A"
    saved = store1.save_snapshot(
        v,
        event_type="item_patched",
        event_payload={"item_id": "item-main-001", "actor": "consultant"},
        idempotency_key="patch-001",
    )
    assert saved.visit_revision == 2

    store2 = VisitStore(base, fsync=True)
    assert store2.recovery_stats.loaded_visits == 1
    assert store2.recovery_stats.replayed_from_events == 0
    assert store2.recovery_stats.skipped_corrupt_lines == 0

    reloaded = store2.get_visit("visit_restart")
    assert reloaded is not None
    assert reloaded.visit_revision == 2
    assert reloaded.blocks[0].segments[0].items[0].text_value == "confirmed_35A"
    # Snapshot keeps unredacted street_address for the planner UI by default.
    assert reloaded.intake.street_address == "Hauptstr. 7"
    assert store2.has_idempotency_key("visit_restart", "patch-001") is True
    assert len(store2.get_events("visit_restart")) == 2


def test_missing_and_corrupt_snapshot_recovers_and_self_heals_from_events(tmp_path: Path) -> None:
    base = tmp_path / "visits"
    store1 = VisitStore(base, fsync=False)
    v = store1.create_visit(_make_visit("visit_heal", street_address="Geheimweg 99"))
    v.blocks[0].segments[0].items[0].text_value = "recovered_value"
    store1.save_snapshot(v, event_type="snapshot_saved")

    snapshot_file = base / "visit_heal" / "snapshot.json"
    # Case A: Missing snapshot.json
    snapshot_file.unlink()

    store2 = VisitStore(base, fsync=False)
    assert store2.recovery_stats.loaded_visits == 1
    assert store2.recovery_stats.replayed_from_events == 1
    reloaded = store2.get_visit("visit_heal")
    assert reloaded is not None
    assert reloaded.visit_revision == 2
    assert reloaded.blocks[0].segments[0].items[0].text_value == "recovered_value"
    # Redacted embedded snapshot validates cleanly as ChecklistYView!
    assert reloaded.intake.street_address == "[REDACTED]"
    # Self-healed snapshot.json was atomically rewritten to disk.
    assert snapshot_file.is_file()

    # Case B: Corrupt truncated snapshot.json
    snapshot_file.write_text('{"visit_id": "visit_heal", "broken": ', encoding="utf-8")
    store3 = VisitStore(base, fsync=False)
    assert store3.recovery_stats.replayed_from_events == 1
    reloaded3 = store3.get_visit("visit_heal")
    assert reloaded3 is not None
    assert reloaded3.visit_revision == 2
    assert reloaded3.blocks[0].segments[0].items[0].text_value == "recovered_value"


def test_crash_window_events_ahead_of_snapshot_recovers_newer_revision(tmp_path: Path) -> None:
    base = tmp_path / "visits"
    store1 = VisitStore(base, fsync=False)
    v1 = store1.create_visit(_make_visit("visit_crash"))
    stale_snapshot_text = (base / "visit_crash" / "snapshot.json").read_text(encoding="utf-8")

    v1.blocks[0].segments[0].items[0].text_value = "rev2_value"
    v2 = store1.save_snapshot(v1, event_type="item_patched")
    v2.blocks[0].segments[0].items[0].text_value = "rev3_value"
    store1.save_snapshot(v2, event_type="d2_event")

    # Simulate power loss right after events.jsonl fsync, before snapshot.json os.replace.
    (base / "visit_crash" / "snapshot.json").write_text(stale_snapshot_text, encoding="utf-8")

    store2 = VisitStore(base, fsync=False)
    assert store2.recovery_stats.replayed_from_events == 1
    recovered = store2.get_visit("visit_crash")
    assert recovered is not None
    assert recovered.visit_revision == 3
    assert recovered.blocks[0].segments[0].items[0].text_value == "rev3_value"

    # Next boot should load cleanly from self-healed snapshot.json without needing replay.
    store3 = VisitStore(base, fsync=False)
    assert store3.recovery_stats.replayed_from_events == 0
    assert store3.get_visit("visit_crash").visit_revision == 3  # type: ignore[union-attr]


def test_corrupt_tail_lines_invalid_utf8_and_stale_tmp_cleanup(tmp_path: Path) -> None:
    base = tmp_path / "visits"
    store1 = VisitStore(base, fsync=False)
    store1.create_visit(_make_visit("visit_corrupt_log"))
    store1.append_event("visit_corrupt_log", "d2_event", {"ok": True}, idempotency_key="d2-1")

    visit_dir = base / "visit_corrupt_log"
    # Inject invalid UTF-8 bytes + truncated JSON tail line into events.jsonl.
    with (visit_dir / "events.jsonl").open("ab") as handle:
        handle.write(b"\xff\xfe\xfa invalid utf8 line\n")
        handle.write(b'{"seq": 99, "visit_id": "visit_corrupt_log", "truncated')

    # Leave an orphan .snapshot.*.tmp file from a simulated prior crash.
    orphan_tmp = visit_dir / ".snapshot.deadbeef.tmp"
    orphan_tmp.write_text("partial", encoding="utf-8")

    store2 = VisitStore(base, fsync=False)
    assert store2.recovery_stats.loaded_visits == 1
    assert store2.recovery_stats.skipped_corrupt_lines == 2
    assert store2.recovery_stats.cleaned_temp_files == 1
    assert not orphan_tmp.exists()
    assert store2.has_idempotency_key("visit_corrupt_log", "d2-1") is True
    assert len(store2.get_events("visit_corrupt_log")) == 2

    # Subsequent event gets strictly monotonic seq=3.
    ev3 = store2.append_event("visit_corrupt_log", "d2_event", {"after": "recovery"})
    assert ev3.seq == 3


# ---------------------------------------------------------------------------
# 4. Persistent idempotency ledger
# ---------------------------------------------------------------------------


def test_persistent_idempotency_ledger_across_restarts(tmp_path: Path) -> None:
    base = tmp_path / "visits"
    store1 = VisitStore(base, fsync=False)
    v = store1.create_visit(_make_visit("visit_idem"))

    # register_idempotency_key check-and-set
    assert store1.has_idempotency_key("visit_idem", "sync-evt-1") is False
    assert store1.register_idempotency_key("visit_idem", "sync-evt-1") is True
    assert store1.register_idempotency_key("visit_idem", "sync-evt-1") is False
    assert store1.has_idempotency_key("visit_idem", "sync-evt-1") is True

    # append_event dedup
    e1 = store1.append_event("visit_idem", "d2_event", {"k": "v"}, idempotency_key="d2-dup")
    e2 = store1.append_event("visit_idem", "d2_event", {"k": "v2"}, idempotency_key="d2-dup")
    assert e1.event_id == e2.event_id
    assert e1.seq == e2.seq

    # save_snapshot dedup
    v.blocks[0].segments[0].items[0].text_value = "first_patch"
    s1 = store1.save_snapshot(v, event_type="item_patched", idempotency_key="patch-dup")
    assert s1.visit_revision == 2

    v.blocks[0].segments[0].items[0].text_value = "should_be_ignored"
    s2 = store1.save_snapshot(v, event_type="item_patched", idempotency_key="patch-dup")
    assert s2.visit_revision == 2
    assert s2.blocks[0].segments[0].items[0].text_value == "first_patch"

    event_count_before = len(store1.get_events("visit_idem"))

    # Restart store and verify all keys persist and deduplicate.
    store2 = VisitStore(base, fsync=False)
    assert store2.has_idempotency_key("visit_idem", "sync-evt-1") is True
    assert store2.register_idempotency_key("visit_idem", "sync-evt-1") is False
    e3 = store2.append_event("visit_idem", "d2_event", {"k": "v3"}, idempotency_key="d2-dup")
    assert e3.event_id == e1.event_id
    s3 = store2.save_snapshot(v, event_type="item_patched", idempotency_key="patch-dup")
    assert s3.visit_revision == 2
    assert s3.blocks[0].segments[0].items[0].text_value == "first_patch"
    assert len(store2.get_events("visit_idem")) == event_count_before


# ---------------------------------------------------------------------------
# 5. Concurrency guards (visit_lock async + visit_sync_lock threads)
# ---------------------------------------------------------------------------


def test_async_visit_lock_serializes_concurrent_patch_and_sync_without_lost_updates(
    tmp_path: Path,
) -> None:
    store = VisitStore(tmp_path / "visits", fsync=False)
    store.create_visit(_make_visit("visit_race", text_value=""))

    async def _run_race() -> list[int]:
        observed_revisions: list[int] = []

        async def _worker(tag: str, idx: int) -> None:
            async with store.visit_lock("visit_race"):
                current = store.get_visit("visit_race")
                assert current is not None
                # Yield to event loop while holding visit_lock to force contention.
                await asyncio.sleep(0.002)
                prev_text = current.blocks[0].segments[0].items[0].text_value or ""
                token = f"{tag}:{idx}"
                current.blocks[0].segments[0].items[0].text_value = (
                    f"{prev_text},{token}" if prev_text else token
                )
                # Also prove calling sync store inside asyncio.to_thread does NOT deadlock!
                saved = await asyncio.to_thread(
                    store.save_snapshot,
                    current,
                    event_type="item_patched" if tag == "patch" else "d2_event",
                )
                observed_revisions.append(saved.visit_revision)

        tasks = [
            *[_worker("patch", i) for i in range(10)],
            *[_worker("sync", i) for i in range(10)],
        ]
        await asyncio.gather(*tasks)
        return observed_revisions

    revs = asyncio.run(_run_race())
    assert sorted(revs) == list(range(2, 22))
    assert revs == list(range(2, 22))  # strictly monotonic execution order

    final_view = store.get_visit("visit_race")
    assert final_view is not None
    assert final_view.visit_revision == 21
    tokens = set((final_view.blocks[0].segments[0].items[0].text_value or "").split(","))
    expected = {f"patch:{i}" for i in range(10)} | {f"sync:{i}" for i in range(10)}
    assert tokens == expected

    # Multi-loop safety: reusing the same VisitStore in a second asyncio.run() succeeds cleanly.
    async def _second_loop_check() -> int:
        async with store.visit_lock("visit_race"):
            cur = store.get_visit("visit_race")
            assert cur is not None
            saved = store.save_snapshot(cur, event_type="snapshot_saved")
            return saved.visit_revision

    assert asyncio.run(_second_loop_check()) == 22


def test_multithread_visit_sync_lock_and_concurrent_create_idempotency(tmp_path: Path) -> None:
    base = tmp_path / "visits"
    store = VisitStore(base, fsync=False)

    # Race 8 threads creating with the SAME idempotency_key but different visit_ids.
    def _create_racer(idx: int) -> str:
        created = store.create_visit(
            _make_visit(f"visit_racer_{idx}"),
            idempotency_key="shared-create-key",
        )
        return created.visit_id

    with ThreadPoolExecutor(max_workers=8) as pool:
        returned_ids = list(pool.map(_create_racer, range(8)))

    assert len(set(returned_ids)) == 1
    winner_id = returned_ids[0]
    assert len(store.list_visits()) == 1

    # Race 16 threads mutating the winning visit under visit_sync_lock.
    def _mutate_racer(idx: int) -> int:
        with store.visit_sync_lock(winner_id):
            cur = store.get_visit(winner_id)
            assert cur is not None
            cur.summary.filled_items += 1
            saved = store.save_snapshot(cur, event_type="item_patched")
            return saved.visit_revision

    with ThreadPoolExecutor(max_workers=8) as pool:
        revs = list(pool.map(_mutate_racer, range(16)))

    assert sorted(revs) == list(range(2, 18))
    final = store.get_visit(winner_id)
    assert final is not None
    assert final.visit_revision == 17
    assert final.summary.filled_items == 17  # started at 1 + 16 increments


# ---------------------------------------------------------------------------
# 6. PII redaction in events.jsonl & optional snapshot PII redaction
# ---------------------------------------------------------------------------


def test_pii_redacted_in_events_jsonl_and_opt_in_snapshot_redaction(tmp_path: Path) -> None:
    base = tmp_path / "visits"
    store = VisitStore(base, fsync=False)
    store.create_visit(_make_visit("visit_pii", street_address="Secret Strasse 123"))
    store.append_event(
        "visit_pii",
        "d2_event",
        {
            "customer_name": "Max Mustermann",
            "homeowner_name": "Erika Mustermann",
            "email": "max@example.de",
            "phone": "+49-170-1234567",
            "customer_dob": "1975-04-01",
            "nested": {"street_address": "Secret Strasse 123"},
            "safe_field": "35A SLS switch",
        },
    )

    events_raw = (base / "visit_pii" / "events.jsonl").read_text(encoding="utf-8")
    for secret in (
        "Secret Strasse 123",
        "Max Mustermann",
        "Erika Mustermann",
        "max@example.de",
        "+49-170-1234567",
        "1975-04-01",
    ):
        assert secret not in events_raw
    assert "35A SLS switch" in events_raw
    assert "[REDACTED]" in events_raw

    # Default snapshot keeps street_address intact for UI.
    snapshot_raw = (base / "visit_pii" / "snapshot.json").read_text(encoding="utf-8")
    assert "Secret Strasse 123" in snapshot_raw

    # Opt-in redact_snapshot_pii=True scrubs snapshot.json too.
    base_strict = tmp_path / "visits_strict"
    strict_store = VisitStore(base_strict, fsync=False, redact_snapshot_pii=True)
    strict_store.create_visit(_make_visit("visit_strict", street_address="Strict Ave 9"))
    strict_snapshot_raw = (base_strict / "visit_strict" / "snapshot.json").read_text(
        encoding="utf-8"
    )
    assert "Strict Ave 9" not in strict_snapshot_raw
    assert "[REDACTED]" in strict_snapshot_raw
