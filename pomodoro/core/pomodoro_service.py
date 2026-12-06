from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, Optional

from ..storage.db import SQLiteManager

VALID_ABORT_REASONS = ("distraction", "interrupted", "too_hard", "fatigue", "other")

STATE_IDLE = "IDLE"
STATE_RUNNING = "RUNNING"
STATE_PAUSED = "PAUSED"


class PomodoroService:
    """Pomodoro session state machine and analytics backed by SQLite."""

    def __init__(self, db: SQLiteManager) -> None:
        self._db = db
        self._state: str = STATE_IDLE
        self._task_id: Optional[int] = None
        self._planned_minutes: int = 25
        self._remaining_seconds: int = 0
        self._segment_total_seconds: int = 0
        self._accumulated_elapsed_seconds: int = 0
        self._was_shortened: bool = False
        self._session_start: Optional[str] = None
        self._on_aborted_cb: Optional[Callable[[Dict[str, Any]], None]] = None

    def set_on_aborted(
        self, callback: Optional[Callable[[Dict[str, Any]], None]]
    ) -> None:
        self._on_aborted_cb = callback

    def get_state(self) -> Dict[str, Any]:
        return {
            "state": self._state,
            "task_id": self._task_id,
            "planned_minutes": self._planned_minutes,
            "remaining_seconds": self._remaining_seconds,
        }

    def start_session(
        self, task_id: Optional[int] = None, planned_minutes: int = 25
    ) -> Dict[str, Any]:
        if self._state != STATE_IDLE:
            raise RuntimeError("已有番茄钟正在进行中")
        if planned_minutes <= 0:
            raise ValueError("planned_minutes 必须大于 0")

        now_str = datetime.now().isoformat(timespec="seconds")
        if task_id is not None:
            with self._db.connection() as conn:
                row = conn.execute(
                    "SELECT id, status FROM tasks WHERE id = ?", (task_id,)
                ).fetchone()
                if row is None:
                    raise ValueError(f"关联任务 ID={task_id} 不存在")
                if row["status"] == "todo":
                    conn.execute(
                        "UPDATE tasks SET status = 'in_progress', updated_at = ? WHERE id = ?",
                        (now_str, task_id),
                    )

        self._state = STATE_RUNNING
        self._task_id = task_id
        self._planned_minutes = int(planned_minutes)
        self._segment_total_seconds = int(planned_minutes) * 60
        self._remaining_seconds = self._segment_total_seconds
        self._accumulated_elapsed_seconds = 0
        self._was_shortened = False
        self._session_start = now_str
        return self.get_state()

    def pause_session(self) -> Dict[str, Any]:
        if self._state != STATE_RUNNING:
            raise RuntimeError("仅 RUNNING 状态可暂停")
        self._state = STATE_PAUSED
        return self.get_state()

    def resume_session(self) -> Dict[str, Any]:
        if self._state != STATE_PAUSED:
            raise RuntimeError("仅 PAUSED 状态可继续")
        self._state = STATE_RUNNING
        return self.get_state()

    def update_remaining(self, remaining_seconds: int) -> None:
        if self._state in (STATE_RUNNING, STATE_PAUSED):
            self._remaining_seconds = max(0, int(remaining_seconds))

    def shorten_session(self, new_remaining_minutes: int) -> Dict[str, Any]:
        """Lower remaining target minutes to rescue the session, keeping elapsed seconds."""
        if self._state not in (STATE_RUNNING, STATE_PAUSED):
            raise RuntimeError("当前没有进行中的番茄钟")
        if int(new_remaining_minutes) < 1:
            raise ValueError("new_remaining_minutes 必须 >= 1")

        self._accumulated_elapsed_seconds += max(
            0, self._segment_total_seconds - self._remaining_seconds
        )
        self._segment_total_seconds = int(new_remaining_minutes) * 60
        self._remaining_seconds = self._segment_total_seconds
        self._was_shortened = True
        self._state = STATE_RUNNING
        return self.get_state()

    def complete_session(self, note: str = "") -> Dict[str, Any]:
        if self._state not in (STATE_RUNNING, STATE_PAUSED):
            raise RuntimeError("当前没有进行中的番茄钟")

        ended_at = datetime.now().isoformat(timespec="seconds")
        started_at = self._session_start or ended_at
        planned_min = self._planned_minutes
        task_id = self._task_id

        if self._was_shortened:
            total_elapsed = (
                self._accumulated_elapsed_seconds + self._segment_total_seconds
            )
            actual_minutes = max(1, int(round(total_elapsed / 60.0)))
            clean_note = (note or "").strip()
            final_note = (
                f"{clean_note}（降时冲刺完成）" if clean_note else "降时冲刺完成"
            )
        else:
            actual_minutes = planned_min
            final_note = note or ""

        with self._db.connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO pomodoro_logs (
                    task_id, planned_minutes, actual_minutes,
                    started_at, ended_at, status, abort_reason, note
                ) VALUES (?, ?, ?, ?, ?, 'completed', NULL, ?)
                """,
                (task_id, planned_min, actual_minutes, started_at, ended_at, final_note),
            )
            if task_id is not None:
                conn.execute(
                    """
                    UPDATE tasks
                       SET completed_pomodoros = completed_pomodoros + 1,
                           updated_at = ?
                     WHERE id = ?
                    """,
                    (ended_at, task_id),
                )
            row = conn.execute(
                "SELECT * FROM pomodoro_logs WHERE id = ?", (cur.lastrowid,)
            ).fetchone()

        self._reset_state()
        return dict(row)

    def abort_session(
        self, abort_reason: str, note: str = ""
    ) -> Dict[str, Any]:
        if self._state not in (STATE_RUNNING, STATE_PAUSED):
            raise RuntimeError("当前没有进行中的番茄钟")
        if abort_reason not in VALID_ABORT_REASONS:
            raise ValueError(f"无效的中断原因: {abort_reason}")

        ended_at = datetime.now().isoformat(timespec="seconds")
        started_at = self._session_start or ended_at
        total_elapsed = self._accumulated_elapsed_seconds + max(
            0, self._segment_total_seconds - self._remaining_seconds
        )
        actual_minutes = max(0, int(round(total_elapsed / 60.0)))
        task_id = self._task_id
        planned_min = self._planned_minutes

        with self._db.connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO pomodoro_logs (
                    task_id, planned_minutes, actual_minutes,
                    started_at, ended_at, status, abort_reason, note
                ) VALUES (?, ?, ?, ?, ?, 'aborted', ?, ?)
                """,
                (
                    task_id,
                    planned_min,
                    actual_minutes,
                    started_at,
                    ended_at,
                    abort_reason,
                    note or "",
                ),
            )
            row = conn.execute(
                "SELECT * FROM pomodoro_logs WHERE id = ?", (cur.lastrowid,)
            ).fetchone()

        record = dict(row)
        self._reset_state()
        if self._on_aborted_cb is not None:
            self._on_aborted_cb(record)
        return record

    def reset_to_idle(self) -> None:
        self._reset_state()

    def _reset_state(self) -> None:
        self._state = STATE_IDLE
        self._task_id = None
        self._remaining_seconds = 0
        self._segment_total_seconds = 0
        self._accumulated_elapsed_seconds = 0
        self._was_shortened = False
        self._session_start = None

    def get_stats(
        self, days: int = 7, today_date: Optional[str] = None
    ) -> Dict[str, Any]:
        if days < 1:
            raise ValueError("days 必须 >= 1")

        today_dt = (
            date.fromisoformat(today_date) if today_date else date.today()
        )
        today_str = today_dt.isoformat()
        start_str = (today_dt - timedelta(days=days - 1)).isoformat()

        with self._db.connection() as conn:
            period_rows = conn.execute(
                """
                SELECT * FROM pomodoro_logs
                 WHERE substr(ended_at, 1, 10) >= ?
                   AND substr(ended_at, 1, 10) <= ?
                 ORDER BY ended_at DESC, id DESC
                """,
                (start_str, today_str),
            ).fetchall()

            today_rows = conn.execute(
                """
                SELECT * FROM pomodoro_logs
                 WHERE substr(ended_at, 1, 10) = ?
                 ORDER BY ended_at DESC, id DESC
                """,
                (today_str,),
            ).fetchall()

        today_completed = sum(1 for r in today_rows if r["status"] == "completed")
        today_aborted = sum(1 for r in today_rows if r["status"] == "aborted")
        today_minutes = sum(int(r["actual_minutes"]) for r in today_rows)

        consecutive_aborted = 0
        for r in today_rows:
            if r["status"] == "aborted":
                consecutive_aborted += 1
            else:
                break

        total_completed = sum(1 for r in period_rows if r["status"] == "completed")
        total_aborted = sum(1 for r in period_rows if r["status"] == "aborted")
        total_sessions = total_completed + total_aborted
        completion_rate = (
            round(total_completed / total_sessions, 3) if total_sessions > 0 else 0.0
        )
        total_focus_minutes = sum(int(r["actual_minutes"]) for r in period_rows)

        abort_breakdown: Dict[str, int] = defaultdict(int)
        hourly_map: Dict[int, Dict[str, int]] = {}
        for r in period_rows:
            if r["status"] == "aborted" and r["abort_reason"]:
                abort_breakdown[r["abort_reason"]] += 1
            ts = str(r["started_at"] or r["ended_at"])
            hour = 0
            if len(ts) >= 13 and ts[11:13].isdigit():
                hour = int(ts[11:13])
            bucket = hourly_map.setdefault(
                hour, {"hour": hour, "completed": 0, "aborted": 0, "focus_minutes": 0}
            )
            if r["status"] == "completed":
                bucket["completed"] += 1
            else:
                bucket["aborted"] += 1
            bucket["focus_minutes"] += int(r["actual_minutes"])

        hourly_distribution = [
            hourly_map[h] for h in sorted(hourly_map.keys())
        ]

        return {
            "days": int(days),
            "today": {
                "completed_count": today_completed,
                "aborted_count": today_aborted,
                "consecutive_aborted": consecutive_aborted,
                "focus_minutes": today_minutes,
            },
            "period": {
                "total_completed": total_completed,
                "total_aborted": total_aborted,
                "completion_rate": completion_rate,
                "total_focus_minutes": total_focus_minutes,
                "abort_reason_breakdown": dict(abort_breakdown),
                "hourly_distribution": hourly_distribution,
            },
        }
