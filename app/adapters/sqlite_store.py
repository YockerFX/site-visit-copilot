"""Local SQLite persistence adapter (stdlib sqlite3, WAL mode, 0600 perms).

Provides durable storage for visit state, audio asset indexes, flywheel
confirmations, and eval runs without requiring an external database daemon.
ClickHouse Cloud remains an optional analytics mirror when CLICKHOUSE_HOST is set.
All SQL statements use bound ? parameters exclusively.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _ensure_private_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _ensure_private_file(path: Path) -> None:
    if path.exists():
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


class SQLiteVisitDB:
    """Thread-safe SQLite backing store co-located inside VisitPipeline's storage_dir."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        _ensure_private_dir(self.db_path.parent)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS visits (
                        visit_id TEXT PRIMARY KEY,
                        checklist_id TEXT NOT NULL,
                        postal_code TEXT NOT NULL,
                        title TEXT,
                        street_address TEXT,
                        homeowner_name TEXT,
                        scheduled_date TEXT,
                        scheduled_window TEXT,
                        submission_status TEXT NOT NULL DEFAULT 'not_started',
                        visit_revision INTEGER NOT NULL DEFAULT 1,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        state_json TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_visits_scheduled_date
                        ON visits (scheduled_date);

                    CREATE INDEX IF NOT EXISTS idx_visits_updated_at
                        ON visits (updated_at DESC);

                    CREATE TABLE IF NOT EXISTS flywheel_confirmations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        visit_id TEXT NOT NULL,
                        plz TEXT NOT NULL,
                        era_bucket TEXT NOT NULL,
                        rule_code TEXT NOT NULL,
                        confirmed INTEGER NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS eval_runs (
                        run_id TEXT PRIMARY KEY,
                        suite_id TEXT NOT NULL,
                        model_name TEXT NOT NULL,
                        field_accuracy REAL NOT NULL,
                        flag_recall REAL NOT NULL,
                        false_positives INTEGER NOT NULL,
                        hallucinated_fields INTEGER NOT NULL,
                        avg_latency_ms REAL NOT NULL,
                        payload_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    """
                )
                conn.commit()
            finally:
                conn.close()
            _ensure_private_file(self.db_path)

    def upsert_visit(
        self,
        *,
        visit_id: str,
        checklist_id: str,
        postal_code: str,
        title: str | None,
        street_address: str | None,
        homeowner_name: str | None,
        scheduled_date: str | None,
        scheduled_window: str | None,
        submission_status: str,
        visit_revision: int,
        created_at: str,
        updated_at: str,
        state_json: str,
    ) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO visits (
                        visit_id, checklist_id, postal_code, title, street_address,
                        homeowner_name, scheduled_date, scheduled_window,
                        submission_status, visit_revision, created_at, updated_at, state_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(visit_id) DO UPDATE SET
                        checklist_id = excluded.checklist_id,
                        postal_code = excluded.postal_code,
                        title = excluded.title,
                        street_address = excluded.street_address,
                        homeowner_name = excluded.homeowner_name,
                        scheduled_date = excluded.scheduled_date,
                        scheduled_window = excluded.scheduled_window,
                        submission_status = excluded.submission_status,
                        visit_revision = excluded.visit_revision,
                        updated_at = excluded.updated_at,
                        state_json = excluded.state_json
                    """,
                    (
                        visit_id,
                        checklist_id,
                        postal_code,
                        title,
                        street_address,
                        homeowner_name,
                        scheduled_date,
                        scheduled_window,
                        submission_status,
                        visit_revision,
                        created_at,
                        updated_at,
                        state_json,
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def load_all_state_payloads(self) -> list[tuple[str, dict[str, Any]]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    "SELECT visit_id, state_json FROM visits ORDER BY updated_at DESC"
                ).fetchall()
            finally:
                conn.close()
        out: list[tuple[str, dict[str, Any]]] = []
        for row in rows:
            try:
                out.append((str(row["visit_id"]), json.loads(str(row["state_json"]))))
            except json.JSONDecodeError:
                continue
        return out

    def load_state_payload(self, visit_id: str) -> dict[str, Any] | None:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT state_json FROM visits WHERE visit_id = ?",
                    (visit_id,),
                ).fetchone()
            finally:
                conn.close()
        if row is None:
            return None
        try:
            return json.loads(str(row["state_json"]))
        except json.JSONDecodeError:
            return None

    def delete_visit(self, visit_id: str) -> bool:
        with self._lock:
            conn = self._connect()
            try:
                cur = conn.execute("DELETE FROM visits WHERE visit_id = ?", (visit_id,))
                conn.execute("DELETE FROM flywheel_confirmations WHERE visit_id = ?", (visit_id,))
                conn.commit()
                return cur.rowcount > 0
            finally:
                conn.close()

    def record_flywheel_confirmation(
        self,
        *,
        visit_id: str,
        plz: str,
        era_bucket: str,
        rule_code: str,
        confirmed: bool,
    ) -> None:
        now_iso = datetime.now(UTC).isoformat()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO flywheel_confirmations (
                        visit_id, plz, era_bucket, rule_code, confirmed, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (visit_id, plz, era_bucket, rule_code, 1 if confirmed else 0, now_iso),
                )
                conn.commit()
            finally:
                conn.close()

    def record_eval_run(
        self,
        *,
        run_id: str,
        suite_id: str,
        model_name: str,
        field_accuracy: float,
        flag_recall: float,
        false_positives: int,
        hallucinated_fields: int,
        avg_latency_ms: float,
        payload: dict[str, Any],
    ) -> None:
        now_iso = datetime.now(UTC).isoformat()
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO eval_runs (
                        run_id, suite_id, model_name, field_accuracy, flag_recall,
                        false_positives, hallucinated_fields, avg_latency_ms,
                        payload_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        suite_id,
                        model_name,
                        field_accuracy,
                        flag_recall,
                        false_positives,
                        hallucinated_fields,
                        avg_latency_ms,
                        json.dumps(payload, ensure_ascii=False),
                        now_iso,
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def list_eval_runs(self, *, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect()
            try:
                rows = conn.execute(
                    """
                    SELECT run_id, suite_id, model_name, field_accuracy, flag_recall,
                           false_positives, hallucinated_fields, avg_latency_ms,
                           payload_json, created_at
                    FROM eval_runs
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            finally:
                conn.close()
        out: list[dict[str, Any]] = []
        for row in rows:
            out.append(
                {
                    "run_id": row["run_id"],
                    "suite_id": row["suite_id"],
                    "model_name": row["model_name"],
                    "field_accuracy": row["field_accuracy"],
                    "flag_recall": row["flag_recall"],
                    "false_positives": row["false_positives"],
                    "hallucinated_fields": row["hallucinated_fields"],
                    "avg_latency_ms": row["avg_latency_ms"],
                    "created_at": row["created_at"],
                }
            )
        return out
