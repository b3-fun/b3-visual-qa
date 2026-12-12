"""SQLite persistence layer (WAL mode, fsync-friendly durability) for audit history and SSE events."""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def generate_audit_id() -> str:
    return f"qa_{secrets.token_hex(6)}"


# Older records have a scrape tier but no explicit execution mode. Unknown
# histories stay readable without being used as a live regression baseline.
_MODE_SQL = """COALESCE(json_extract(telemetry_json, '$.demo_mode'),
    CASE WHEN json_extract(telemetry_json, '$.scrape_tier') IS NOT NULL
    THEN json_extract(telemetry_json, '$.scrape_tier') = 'demo' END)"""


class AuditStore:
    """Thread-safe SQLite store for Visual QA audits, media artifacts, diffs, and live events."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    def init(self) -> None:
        with self._lock:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(
                str(self.db_path),
                check_same_thread=False,
                timeout=10.0,
            )
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA journal_mode = WAL;")
            self._conn.execute("PRAGMA synchronous = NORMAL;")
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("PRAGMA busy_timeout = 5000;")
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS daily_monitor (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    url TEXT NOT NULL,
                    demo INTEGER NOT NULL,
                    next_run INTEGER NOT NULL,
                    last_skip TEXT
                );

                CREATE TABLE IF NOT EXISTS audits (
                    id TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    normalized_url TEXT NOT NULL,
                    final_url TEXT,
                    goal TEXT NOT NULL,
                    include_video INTEGER NOT NULL DEFAULT 1,
                    stealth INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    current_stage TEXT NOT NULL,
                    http_status INTEGER,
                    page_title TEXT,
                    score INTEGER,
                    grade TEXT,
                    summary TEXT,
                    design_notes TEXT,
                    findings_json TEXT NOT NULL DEFAULT '[]',
                    static_checks_json TEXT NOT NULL DEFAULT '{}',
                    media_json TEXT NOT NULL DEFAULT '{}',
                    regression_diff_json TEXT,
                    telemetry_json TEXT NOT NULL DEFAULT '{}',
                    error_json TEXT,
                    previous_audit_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_audits_norm_completed
                    ON audits(normalized_url, status, completed_at DESC);

                CREATE INDEX IF NOT EXISTS idx_audits_created
                    ON audits(created_at DESC);

                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_id TEXT NOT NULL REFERENCES audits(id) ON DELETE CASCADE,
                    seq INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    message TEXT NOT NULL,
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_audit_events_audit_seq
                    ON audit_events(audit_id, seq ASC);
                """
            )
            self._conn.commit()
            self._fsync_dir()

    def _fsync_dir(self) -> None:
        try:
            dir_fd = os.open(str(self.db_path.parent), os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass

    @property
    def conn(self) -> sqlite3.Connection:
        if self._conn is None:
            raise RuntimeError("AuditStore is not initialized")
        return self._conn

    def health_check(self) -> bool:
        try:
            with self._lock:
                row = self.conn.execute("SELECT 1").fetchone()
                return row is not None and row[0] == 1
        except sqlite3.Error:
            return False

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                    self._conn.commit()
                except sqlite3.Error:
                    pass
                finally:
                    self._conn.close()
                    self._conn = None

    def finish_interrupted_audits(self) -> None:
        # This deployment uses one worker. No job survives a process exit.
        with self._lock, self.conn:
            self.conn.execute(
                """UPDATE audits SET status = 'failed', current_stage = 'failed', updated_at = ?, error_json = ?
                   WHERE status IN ('queued', 'running')""",
                (utc_now_iso(), json.dumps({"stage": "pipeline", "code": "interrupted",
                                            "message": "Service restarted before this audit finished."})),
            )

    def get_monitor(self) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute("SELECT * FROM daily_monitor").fetchone()
            return dict(row) if row else None

    def enable_monitor(self, url: str, demo: bool, next_run: int) -> None:
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT INTO daily_monitor (id, url, demo, next_run) VALUES (1, ?, ?, ?) ON CONFLICT(id) DO NOTHING",
                (url, demo, next_run),
            )

    def advance_monitor(self, config: dict[str, Any], next_run: int, skip: str | None) -> bool:
        with self._lock, self.conn:
            cur = self.conn.execute(
                """UPDATE daily_monitor SET next_run = ?, last_skip = ?
                   WHERE url = ? AND demo = ? AND next_run = ?""",
                (next_run, skip, config["url"], config["demo"], config["next_run"]),
            )
            return cur.rowcount == 1

    def stop_monitor(self) -> None:
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM daily_monitor")

    def active_or_recent(self, normalized_url: str, since: datetime) -> bool:
        with self._lock:
            row = self.conn.execute(
                """SELECT 1 FROM audits WHERE normalized_url = ?
                   AND (status IN ('queued', 'running') OR updated_at >= ?) LIMIT 1""",
                (normalized_url, since.isoformat().replace("+00:00", "Z")),
            ).fetchone()
            return row is not None

    def latest_summary(self, normalized_url: str, *, demo_mode: bool) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute(
                f"""SELECT * FROM audits WHERE normalized_url = ?
                    AND ({_MODE_SQL} = ? OR ({_MODE_SQL} IS NULL AND status = 'failed'))
                    ORDER BY created_at DESC LIMIT 1""",
                (normalized_url, demo_mode),
            ).fetchone()
            return self._row_to_summary(row) if row else None

    def create_audit(
        self,
        *,
        url: str,
        normalized_url: str,
        goal: str,
        include_video: bool,
        stealth: bool,
        scheduled: bool = False,
        demo_mode: bool | None = None,
    ) -> dict[str, Any]:
        audit_id = generate_audit_id()
        now = utc_now_iso()
        initial_media = {
            "desktop_screenshot": None,
            "mobile_screenshot": None,
            "video": {
                "enabled": include_video,
                "status": "pending" if include_video else "skipped",
                "job_id": None,
                "mp4_url": None,
                "gif_url": None,
                "poster_url": None,
                "vtt_url": None,
                "duration_s": None,
                "queue_position": None,
                "phase": None,
                "planned_beats": [],
                "error": None,
            },
        }
        initial_telemetry = {
            "scheduled": scheduled,
            "demo_mode": demo_mode,
            "stages": {},
            "calls": [],
            "warnings": [],
            "scrape_tier": None,
            "cache_state": None,
            "model": None,
            "ai_triage_status": "pending",
            "ai_triage_error": None,
        }
        with self._lock:
            self.conn.execute(
                """
                INSERT INTO audits (
                    id, url, normalized_url, final_url, goal, include_video, stealth,
                    status, current_stage, media_json, telemetry_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_id,
                    url,
                    normalized_url,
                    None,
                    goal,
                    1 if include_video else 0,
                    1 if stealth else 0,
                    "queued",
                    "queued",
                    json.dumps(initial_media),
                    json.dumps(initial_telemetry),
                    now,
                    now,
                ),
            )
            self.conn.commit()
        created = self.get_audit(audit_id)
        assert created is not None
        return created

    def update_audit(self, audit_id: str, **fields: Any) -> dict[str, Any] | None:
        json_columns = {
            "findings": "findings_json",
            "static_checks": "static_checks_json",
            "media": "media_json",
            "regression_diff": "regression_diff_json",
            "telemetry": "telemetry_json",
            "error": "error_json",
        }
        scalar_columns = {
            "final_url",
            "status",
            "current_stage",
            "http_status",
            "page_title",
            "score",
            "grade",
            "summary",
            "design_notes",
            "previous_audit_id",
            "completed_at",
        }

        sets: list[str] = []
        values: list[Any] = []
        for key, value in fields.items():
            if key in json_columns:
                sets.append(f"{json_columns[key]} = ?")
                values.append(None if value is None else json.dumps(value))
            elif key in scalar_columns:
                sets.append(f"{key} = ?")
                values.append(value)
            else:
                raise ValueError(f"Unsupported audit column: {key}")

        if not sets:
            return self.get_audit(audit_id)

        sets.append("updated_at = ?")
        values.append(utc_now_iso())
        values.append(audit_id)

        with self._lock:
            self.conn.execute(
                f"UPDATE audits SET {', '.join(sets)} WHERE id = ?",
                values,
            )
            self.conn.commit()
        return self.get_audit(audit_id)

    def append_event(
        self,
        audit_id: str,
        *,
        event_type: str,
        stage: str,
        message: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        now = utc_now_iso()
        payload_dict = payload or {}
        with self._lock:
            exists = self.conn.execute("SELECT 1 FROM audits WHERE id = ?", (audit_id,)).fetchone()
            if exists is None:
                return None
            row = self.conn.execute(
                "SELECT COALESCE(MAX(seq), 0) AS max_seq FROM audit_events WHERE audit_id = ?",
                (audit_id,),
            ).fetchone()
            seq = int(row["max_seq"]) + 1 if row is not None else 1
            try:
                self.conn.execute(
                    """
                    INSERT INTO audit_events (audit_id, seq, event_type, stage, message, payload_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (audit_id, seq, event_type, stage, message, json.dumps(payload_dict), now),
                )
                self.conn.commit()
            except sqlite3.IntegrityError:
                self.conn.rollback()
                return None
        return {
            "audit_id": audit_id,
            "seq": seq,
            "event_type": event_type,
            "stage": stage,
            "message": message,
            "payload": payload_dict,
            "created_at": now,
        }

    def list_events(self, audit_id: str, *, after_seq: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.conn.execute(
                """
                SELECT audit_id, seq, event_type, stage, message, payload_json, created_at
                FROM audit_events
                WHERE audit_id = ? AND seq > ?
                ORDER BY seq ASC
                """,
                (audit_id, after_seq),
            ).fetchall()
        return [
            {
                "audit_id": r["audit_id"],
                "seq": r["seq"],
                "event_type": r["event_type"],
                "stage": r["stage"],
                "message": r["message"],
                "payload": json.loads(r["payload_json"] or "{}"),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def get_audit(self, audit_id: str, *, include_events: bool = False) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute("SELECT * FROM audits WHERE id = ?", (audit_id,)).fetchone()
            if row is None:
                return None
            record = self._row_to_dict(row)
            if include_events:
                record["events"] = self.list_events(audit_id)
            return record

    def list_audits(self, *, limit: int = 50, url_filter: str | None = None) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        with self._lock:
            if url_filter:
                pattern = f"%{url_filter.strip()}%"
                rows = self.conn.execute(
                    """
                    SELECT * FROM audits
                    WHERE url LIKE ? OR normalized_url LIKE ? OR page_title LIKE ?
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (pattern, pattern, pattern, limit),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM audits ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._row_to_summary(row) for row in rows]

    def get_previous_completed_audit(
        self,
        normalized_url: str,
        *,
        exclude_audit_id: str,
        demo_mode: bool,
    ) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute(
                f"""
                SELECT * FROM audits
                WHERE normalized_url = ?
                  AND {_MODE_SQL} = ?
                  AND status = 'completed'
                  AND id != ?
                ORDER BY completed_at DESC, created_at DESC
                LIMIT 1
                """,
                (normalized_url, demo_mode, exclude_audit_id),
            ).fetchone()
        return None if row is None else self._row_to_dict(row)

    def delete_audit(self, audit_id: str) -> bool:
        with self._lock:
            cur = self.conn.execute("DELETE FROM audits WHERE id = ?", (audit_id,))
            self.conn.commit()
            return cur.rowcount > 0

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        telemetry = json.loads(row["telemetry_json"] or "{}")
        if telemetry.get("demo_mode") is None and telemetry.get("scrape_tier"):
            telemetry["demo_mode"] = telemetry["scrape_tier"] == "demo"
        findings = json.loads(row["findings_json"] or "[]")
        counts = {"Blocker": 0, "Major": 0, "Minor": 0, "Pass": 0}
        for item in findings:
            sev = item.get("severity")
            if sev in counts:
                counts[sev] += 1
        return {
            "id": row["id"],
            "url": row["url"],
            "normalized_url": row["normalized_url"],
            "final_url": row["final_url"],
            "goal": row["goal"],
            "include_video": bool(row["include_video"]),
            "stealth": bool(row["stealth"]),
            "status": row["status"],
            "current_stage": row["current_stage"],
            "http_status": row["http_status"],
            "page_title": row["page_title"],
            "score": row["score"],
            "grade": row["grade"],
            "summary": row["summary"],
            "design_notes": row["design_notes"],
            "counts": counts,
            "findings": findings,
            "static_checks": json.loads(row["static_checks_json"] or "{}"),
            "media": json.loads(row["media_json"] or "{}"),
            "regression_diff": json.loads(row["regression_diff_json"])
            if row["regression_diff_json"]
            else None,
            "telemetry": telemetry,
            "error": json.loads(row["error_json"]) if row["error_json"] else None,
            "previous_audit_id": row["previous_audit_id"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
        }

    def _row_to_summary(self, row: sqlite3.Row) -> dict[str, Any]:
        full = self._row_to_dict(row)
        diff = full["regression_diff"] or {}
        media = full["media"] or {}
        video = media.get("video") or {}
        desktop = media.get("desktop_screenshot") or {}
        return {
            "id": full["id"],
            "url": full["url"],
            "normalized_url": full["normalized_url"],
            "final_url": full["final_url"],
            "page_title": full["page_title"],
            "goal": full["goal"],
            "status": full["status"],
            "current_stage": full["current_stage"],
            "http_status": full["http_status"],
            "score": full["score"],
            "grade": full["grade"],
            "counts": full["counts"],
            "include_video": full["include_video"],
            "stealth": full["stealth"],
            "has_screenshot": bool(desktop.get("url")),
            "has_video": bool(video.get("mp4_url")),
            "scheduled": bool(full["telemetry"].get("scheduled")),
            "demo_mode": full["telemetry"].get("demo_mode"),
            "new_count": len(diff.get("new_findings") or []),
            "resolved_count": len(diff.get("resolved_findings") or []),
            "regression_trend": diff.get("trend", "baseline"),
            "score_delta": diff.get("score_delta", 0),
            "created_at": full["created_at"],
            "completed_at": full["completed_at"],
        }
