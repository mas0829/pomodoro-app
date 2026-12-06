from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional, Union

DEFAULT_DB_PATH = Path.home() / ".workbuddy" / "focus_agent.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS projects (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL CHECK (length(trim(name)) > 0),
    color       TEXT    NOT NULL DEFAULT '#0071E3',
    status      TEXT    NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'paused', 'archived')),
    target_date TEXT    NULL,
    notes       TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS project_links (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    title       TEXT    NOT NULL DEFAULT '',
    url         TEXT    NOT NULL CHECK (length(trim(url)) > 0),
    source_type TEXT    NOT NULL DEFAULT 'web'
                CHECK (source_type IN ('yinxiang', 'tencent_doc', 'web')),
    created_at  TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_project_links_project_id
    ON project_links (project_id);

CREATE TABLE IF NOT EXISTS tasks (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    title               TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    notes               TEXT    NOT NULL DEFAULT '',
    task_date           TEXT    NOT NULL,
    priority            INTEGER NOT NULL DEFAULT 2 CHECK (priority IN (1, 2, 3)),
    status              TEXT    NOT NULL DEFAULT 'todo'
                        CHECK (status IN ('todo', 'in_progress', 'done', 'postponed', 'archived')),
    estimated_pomodoros INTEGER NOT NULL DEFAULT 1 CHECK (estimated_pomodoros >= 0),
    completed_pomodoros INTEGER NOT NULL DEFAULT 0 CHECK (completed_pomodoros >= 0),
    postpone_count      INTEGER NOT NULL DEFAULT 0 CHECK (postpone_count >= 0),
    parent_task_id      INTEGER NULL REFERENCES tasks(id) ON DELETE SET NULL,
    project_id          INTEGER NULL REFERENCES projects(id) ON DELETE SET NULL,
    created_at          TEXT    NOT NULL,
    updated_at          TEXT    NOT NULL,
    completed_at        TEXT    NULL,
    deleted_at          TEXT    NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_date_status
    ON tasks (task_date, status);

CREATE INDEX IF NOT EXISTS idx_tasks_postpone
    ON tasks (postpone_count, status);

CREATE TABLE IF NOT EXISTS pomodoro_logs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id         INTEGER NULL REFERENCES tasks(id) ON DELETE SET NULL,
    planned_minutes INTEGER NOT NULL DEFAULT 25 CHECK (planned_minutes > 0),
    actual_minutes  INTEGER NOT NULL DEFAULT 0 CHECK (actual_minutes >= 0),
    started_at      TEXT    NOT NULL,
    ended_at        TEXT    NOT NULL,
    status          TEXT    NOT NULL CHECK (status IN ('completed', 'aborted')),
    abort_reason    TEXT    NULL
                    CHECK (abort_reason IS NULL OR abort_reason IN (
                        'distraction', 'interrupted', 'too_hard', 'fatigue', 'other'
                    )),
    note            TEXT    NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_pomodoro_started_at
    ON pomodoro_logs (started_at);

CREATE INDEX IF NOT EXISTS idx_pomodoro_task_id
    ON pomodoro_logs (task_id);

CREATE TABLE IF NOT EXISTS agent_memory (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_type TEXT    NOT NULL CHECK (memory_type IN ('daily_review', 'weekly_review', 'habit_insight')),
    ref_date    TEXT    NOT NULL,
    content     TEXT    NOT NULL CHECK (length(trim(content)) > 0),
    created_at  TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_memory_type_date
    ON agent_memory (memory_type, ref_date DESC);
"""


class SQLiteManager:
    """Thread-safe short-connection SQLite manager with WAL mode."""

    def __init__(self, db_path: Optional[Union[str, Path]] = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a fresh short-lived connection configured for WAL concurrency."""
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA busy_timeout = 5000;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(SCHEMA_SQL)
            cols = {
                row[1]
                for row in conn.execute("PRAGMA table_info(tasks);").fetchall()
            }
            if "deleted_at" not in cols:
                conn.execute("ALTER TABLE tasks ADD COLUMN deleted_at TEXT NULL;")
            if "project_id" not in cols:
                conn.execute("ALTER TABLE tasks ADD COLUMN project_id INTEGER NULL;")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_deleted_at ON tasks (deleted_at);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_project_id ON tasks (project_id);"
            )

    def migrate_legacy_json(self, json_path: Optional[Union[str, Path]] = None) -> dict:
        """Idempotently import tasks & history from legacy JSON when DB is empty."""
        legacy_path = (
            Path(json_path)
            if json_path
            else Path.home() / ".workbuddy" / "pomodoro-data.json"
        )
        if not legacy_path.exists():
            return {"migrated": False, "tasks": 0, "logs": 0}

        try:
            raw = json.loads(legacy_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"migrated": False, "tasks": 0, "logs": 0}

        legacy_tasks = raw.get("tasks", [])
        legacy_history = raw.get("history", [])

        with self.connection() as conn:
            task_cnt = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
            log_cnt = conn.execute("SELECT COUNT(*) FROM pomodoro_logs").fetchone()[0]
            if task_cnt > 0 or log_cnt > 0:
                return {"migrated": False, "tasks": 0, "logs": 0}

            id_map = {}
            migrated_tasks = 0
            migrated_logs = 0
            now_str = datetime.now().isoformat(timespec="seconds")

            for item in legacy_tasks:
                title = str(item.get("title", "")).strip()
                if not title:
                    continue
                created_at = str(item.get("created_at") or now_str)
                task_date = created_at[:10] if len(created_at) >= 10 else now_str[:10]
                done = bool(item.get("done", False))
                status = "done" if done else "todo"
                completed_at = created_at if done else None
                cur = conn.execute(
                    """
                    INSERT INTO tasks (
                        title, notes, task_date, priority, status,
                        estimated_pomodoros, completed_pomodoros, postpone_count,
                        parent_task_id, created_at, updated_at, completed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        title,
                        "",
                        task_date,
                        2,
                        status,
                        1,
                        0,
                        0,
                        None,
                        created_at,
                        created_at,
                        completed_at,
                    ),
                )
                legacy_id = str(item.get("id") or uuid.uuid4().hex)
                id_map[legacy_id] = cur.lastrowid
                migrated_tasks += 1

            for entry in legacy_history:
                minutes = int(entry.get("minutes") or 25)
                if minutes <= 0:
                    minutes = 25
                ended_at = str(entry.get("finished_at") or now_str)
                legacy_tid = entry.get("task_id")
                mapped_tid = id_map.get(str(legacy_tid)) if legacy_tid else None
                note = str(entry.get("task_title") or "")
                conn.execute(
                    """
                    INSERT INTO pomodoro_logs (
                        task_id, planned_minutes, actual_minutes,
                        started_at, ended_at, status, abort_reason, note
                    ) VALUES (?, ?, ?, ?, ?, 'completed', NULL, ?)
                    """,
                    (mapped_tid, minutes, minutes, ended_at, ended_at, note),
                )
                migrated_logs += 1

        return {"migrated": True, "tasks": migrated_tasks, "logs": migrated_logs}
