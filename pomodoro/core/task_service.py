from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from ..storage.db import SQLiteManager

VALID_STATUSES = ("todo", "in_progress", "done", "postponed", "archived")
VALID_MEMORY_TYPES = ("daily_review", "weekly_review", "habit_insight")


def _now_iso(now: Optional[datetime] = None) -> str:
    return (now or datetime.now()).isoformat(timespec="seconds")


def extract_time_hhmm(iso_ts: Optional[str]) -> Tuple[str, str]:
    """Return ('HH:MM', 'YYYY-MM-DD HH:MM') for a valid ISO timestamp, else ('', '')."""
    clean = (iso_ts or "").strip()
    if not clean:
        return "", ""
    try:
        dt = datetime.fromisoformat(clean)
    except ValueError:
        return "", ""
    return dt.strftime("%H:%M"), dt.strftime("%Y-%m-%d %H:%M")


def format_focus_duration(minutes: int) -> str:
    """Format accumulated focus minutes as concise Apple-style label (e.g. 45m / 1h 15m)."""
    mins = int(minutes or 0)
    if mins <= 0:
        return ""
    if mins < 60:
        return f"{mins}m"
    hours, rem = divmod(mins, 60)
    if rem == 0:
        return f"{hours}h"
    return f"{hours}h {rem}m"


def format_deadline_countdown(
    target_date: Optional[str],
    today: Optional[date] = None,
) -> Optional[Tuple[str, bool]]:
    """Return (label, is_urgent) if target_date is overdue or within 7 days, else None."""
    clean = (target_date or "").strip()
    if not clean:
        return None
    try:
        parsed = date.fromisoformat(clean[:10])
    except ValueError:
        return None
    ref_today = today or date.today()
    delta = (parsed - ref_today).days
    if delta < 0:
        return f"已超期 {abs(delta)} 天", True
    if delta == 0:
        return "今日截止", True
    if delta <= 3:
        return f"剩 {delta} 天", True
    if delta <= 7:
        return f"剩 {delta} 天", False
    return None


def _deadline_sort_rank(target_date: Optional[str], today: date) -> int:
    clean = (target_date or "").strip()
    if not clean:
        return 9999
    try:
        delta = (date.fromisoformat(clean[:10]) - today).days
    except ValueError:
        return 9999
    return delta if delta <= 7 else 9999


def _build_branch_expander(
    tasks: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], Any]:
    children_map: Dict[int, List[Dict[str, Any]]] = {}
    top_tasks: List[Dict[str, Any]] = []
    id_set = {int(t["id"]) for t in tasks}
    for t in tasks:
        pid = t.get("parent_task_id")
        if pid is not None and int(pid) in id_set:
            children_map.setdefault(int(pid), []).append(t)
        else:
            top_tasks.append(t)

    def _expand_branch(top_task: Dict[str, Any]) -> List[Tuple[Dict[str, Any], bool]]:
        branch: List[Tuple[Dict[str, Any], bool]] = [(top_task, False)]
        for child in children_map.get(int(top_task["id"]), []):
            branch.append((child, True))
        return branch

    return top_tasks, _expand_branch


def group_tasks_by_project(
    tasks: List[Dict[str, Any]],
    filter_project_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """按项目轻分组待办列表，保持父子任务紧随关系。

    仅在未开启单项目筛选且至少有 1 个顶层任务归属项目时输出分组头；
    否则返回单一无标题组（header=None）。
    """
    top_tasks, _expand_branch = _build_branch_expander(tasks)

    has_any_project = any(
        t.get("project_id") is not None and t.get("project_name")
        for t in top_tasks
    )
    if filter_project_id is not None or not has_any_project:
        flat: List[Tuple[Dict[str, Any], bool]] = []
        for t in top_tasks:
            flat.extend(_expand_branch(t))
        return [
            {
                "header": None,
                "project_id": None,
                "project_color": None,
                "project_target_date": None,
                "items": flat,
            }
        ]

    project_order: List[int] = []
    project_meta: Dict[int, Tuple[str, str, Optional[str]]] = {}
    project_items: Dict[int, List[Tuple[Dict[str, Any], bool]]] = {}
    unassigned_items: List[Tuple[Dict[str, Any], bool]] = []

    for t in top_tasks:
        raw_pid = t.get("project_id")
        p_name = str(t.get("project_name") or "").strip()
        if raw_pid is not None and p_name:
            pid_int = int(raw_pid)
            if pid_int not in project_items:
                project_order.append(pid_int)
                project_meta[pid_int] = (
                    p_name,
                    str(t.get("project_color") or "#0071E3"),
                    t.get("project_target_date"),
                )
                project_items[pid_int] = []
            project_items[pid_int].extend(_expand_branch(t))
        else:
            unassigned_items.extend(_expand_branch(t))

    groups: List[Dict[str, Any]] = []
    for pid_int in project_order:
        p_name, p_color, p_target_date = project_meta[pid_int]
        groups.append(
            {
                "header": p_name,
                "project_id": pid_int,
                "project_color": p_color,
                "project_target_date": p_target_date,
                "items": project_items[pid_int],
            }
        )
    if unassigned_items:
        groups.append(
            {
                "header": "零散事项",
                "project_id": None,
                "project_color": None,
                "project_target_date": None,
                "items": unassigned_items,
            }
        )
    return groups


def organize_todo_pool(
    tasks: List[Dict[str, Any]],
    sort_mode: str = "project",
    filter_project_id: Optional[int] = None,
    today: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """Organize todo pool into display groups by 'project', 'urgency', or 'time'."""
    mode = sort_mode if sort_mode in ("project", "urgency", "time") else "project"
    ref_today = today or date.today()

    if mode == "project":
        groups = group_tasks_by_project(tasks, filter_project_id=filter_project_id)
        if len(groups) > 1:
            project_groups = []
            unassigned_groups = []
            for idx, grp in enumerate(groups):
                if grp.get("project_id") is None:
                    unassigned_groups.append(grp)
                else:
                    has_high = any(
                        t.get("status") != "done" and int(t.get("priority", 2)) == 1
                        for t, _ in grp["items"]
                    )
                    deadline_rank = _deadline_sort_rank(
                        grp.get("project_target_date"), ref_today
                    )
                    project_groups.append(
                        ((0 if has_high else 1, deadline_rank, idx), grp)
                    )
            project_groups.sort(key=lambda pair: pair[0])
            return [grp for _, grp in project_groups] + unassigned_groups
        return groups

    top_tasks, _expand_branch = _build_branch_expander(tasks)
    if mode == "urgency":
        ordered_top = sorted(
            top_tasks,
            key=lambda t: (
                1 if t.get("status") == "done" else 0,
                int(t.get("priority", 2)),
                0 if t.get("is_carried_over") else 1,
                _deadline_sort_rank(t.get("project_target_date"), ref_today),
                str(t.get("task_date") or ""),
                int(t["id"]),
            ),
        )
    else:
        ordered_top = sorted(
            top_tasks,
            key=lambda t: (
                -int(t.get("actual_focus_minutes") or 0),
                1 if t.get("status") == "done" else 0,
                int(t.get("priority", 2)),
                int(t["id"]),
            ),
        )

    flat_items: List[Tuple[Dict[str, Any], bool]] = []
    for t in ordered_top:
        flat_items.extend(_expand_branch(t))
    return [
        {
            "header": None,
            "project_id": None,
            "project_color": None,
            "project_target_date": None,
            "items": flat_items,
        }
    ]


def _today_str(now: Optional[datetime] = None) -> str:
    return (now or datetime.now()).date().isoformat()


def _validate_date_str(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise ValueError("日期格式必须为 YYYY-MM-DD") from exc


def _row_to_dict(row: Any) -> Dict[str, Any]:
    return dict(row)


def _format_remaining_label(hours_left: float) -> str:
    if hours_left <= 1.0:
        return "即将清理"
    if hours_left < 24.0:
        return f"剩余 {int(hours_left)} 小时"
    days = int((hours_left + 23.99) // 24)
    return f"剩余 {days} 天"


class TaskService:
    """Core task, history, 3-day trash & memory service backed by SQLite."""

    def __init__(self, db: SQLiteManager) -> None:
        self._db = db

    def create_task(
        self,
        title: str,
        task_date: Optional[str] = None,
        priority: int = 2,
        estimated_pomodoros: int = 1,
        notes: str = "",
        parent_task_id: Optional[int] = None,
        project_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        clean_title = (title or "").strip()
        if not clean_title:
            raise ValueError("任务标题不能为空")
        if priority not in (1, 2, 3):
            raise ValueError("priority 必须为 1（高）、2（中）或 3（低）")
        if estimated_pomodoros < 0:
            raise ValueError("estimated_pomodoros 不能为负数")

        target_date = _validate_date_str(task_date) if task_date else _today_str()
        now_str = _now_iso()
        clean_project_id = int(project_id) if project_id is not None else None

        with self._db.connection() as conn:
            if clean_project_id is not None:
                proj = conn.execute(
                    "SELECT id FROM projects WHERE id = ?", (clean_project_id,)
                ).fetchone()
                if proj is None:
                    raise ValueError(f"项目 ID={clean_project_id} 不存在")

            if parent_task_id is not None:
                parent = conn.execute(
                    "SELECT id FROM tasks WHERE id = ? AND deleted_at IS NULL",
                    (parent_task_id,),
                ).fetchone()
                if parent is None:
                    raise ValueError(f"父任务 ID={parent_task_id} 不存在")

            cur = conn.execute(
                """
                INSERT INTO tasks (
                    title, notes, task_date, priority, status,
                    estimated_pomodoros, completed_pomodoros, postpone_count,
                    parent_task_id, project_id, created_at, updated_at, completed_at, deleted_at
                ) VALUES (?, ?, ?, ?, 'todo', ?, 0, 0, ?, ?, ?, ?, NULL, NULL)
                """,
                (
                    clean_title,
                    notes or "",
                    target_date,
                    int(priority),
                    int(estimated_pomodoros),
                    parent_task_id,
                    clean_project_id,
                    now_str,
                    now_str,
                ),
            )
            new_id = int(cur.lastrowid)
        created = self.get_task(new_id, include_deleted=True)
        assert created is not None
        return created

    def get_task(
        self, task_id: int, include_deleted: bool = False
    ) -> Optional[Dict[str, Any]]:
        sql = """
            SELECT t.*, p.name AS project_name, p.color AS project_color
              FROM tasks t
              LEFT JOIN projects p ON t.project_id = p.id
             WHERE t.id = ?
        """
        if not include_deleted:
            sql += " AND t.deleted_at IS NULL"
        with self._db.connection() as conn:
            row = conn.execute(sql, (task_id,)).fetchone()
        return _row_to_dict(row) if row is not None else None

    def update_task(self, task_id: int, **fields: Any) -> Dict[str, Any]:
        allowed = {
            "title",
            "notes",
            "task_date",
            "priority",
            "estimated_pomodoros",
            "status",
            "project_id",
        }
        unknown = set(fields.keys()) - allowed
        if unknown:
            raise ValueError(f"不允许更新的字段: {', '.join(sorted(unknown))}")

        updates: Dict[str, Any] = {}
        if "title" in fields:
            t = str(fields["title"] or "").strip()
            if not t:
                raise ValueError("任务标题不能为空")
            updates["title"] = t
        if "notes" in fields:
            updates["notes"] = str(fields["notes"] or "")
        if "task_date" in fields:
            updates["task_date"] = _validate_date_str(str(fields["task_date"]))
        if "priority" in fields:
            p = int(fields["priority"])
            if p not in (1, 2, 3):
                raise ValueError("priority 必须为 1、2 或 3")
            updates["priority"] = p
        if "estimated_pomodoros" in fields:
            est = int(fields["estimated_pomodoros"])
            if est < 0:
                raise ValueError("estimated_pomodoros 不能为负数")
            updates["estimated_pomodoros"] = est
        if "status" in fields:
            st = str(fields["status"])
            if st not in VALID_STATUSES:
                raise ValueError(f"无效状态: {st}")
            updates["status"] = st
        if "project_id" in fields:
            raw_pid = fields["project_id"]
            updates["project_id"] = int(raw_pid) if raw_pid is not None else None

        now_str = _now_iso()
        with self._db.connection() as conn:
            if updates.get("project_id") is not None:
                proj = conn.execute(
                    "SELECT id FROM projects WHERE id = ?",
                    (updates["project_id"],),
                ).fetchone()
                if proj is None:
                    raise ValueError(f"项目 ID={updates['project_id']} 不存在")

            existing = conn.execute(
                "SELECT * FROM tasks WHERE id = ? AND deleted_at IS NULL",
                (task_id,),
            ).fetchone()
            if existing is None:
                raise ValueError(f"任务 ID={task_id} 不存在或已在回收站中")

            if not updates:
                res = self.get_task(task_id, include_deleted=True)
                assert res is not None
                return res

            if "status" in updates:
                if updates["status"] == "done" and existing["completed_at"] is None:
                    updates["completed_at"] = now_str
                elif updates["status"] != "done":
                    updates["completed_at"] = None

            updates["updated_at"] = now_str
            set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
            params = list(updates.values()) + [task_id]
            conn.execute(f"UPDATE tasks SET {set_clause} WHERE id = ?", params)
        updated = self.get_task(task_id, include_deleted=True)
        assert updated is not None
        return updated

    def soft_delete_task(
        self, task_id: int, now: Optional[datetime] = None
    ) -> bool:
        now_str = _now_iso(now)
        with self._db.connection() as conn:
            cur = conn.execute(
                """
                UPDATE tasks
                   SET deleted_at = ?,
                       updated_at = ?
                 WHERE id = ?
                   AND deleted_at IS NULL
                """,
                (now_str, now_str, task_id),
            )
        return cur.rowcount > 0

    def delete_task(self, task_id: int) -> bool:
        """Default deletion moves task to the 3-day trash."""
        return self.soft_delete_task(task_id)

    def complete_task(self, task_id: int) -> Dict[str, Any]:
        return self.update_task(task_id, status="done")

    def toggle_task(self, task_id: int) -> Dict[str, Any]:
        task = self.get_task(task_id)
        if task is None:
            raise ValueError(f"任务 ID={task_id} 不存在")
        new_status = "todo" if task["status"] == "done" else "done"
        return self.update_task(task_id, status=new_status)

    def postpone_tasks(
        self, task_ids: List[int], target_date: str
    ) -> List[Dict[str, Any]]:
        if not task_ids:
            raise ValueError("task_ids 不能为空")
        clean_date = _validate_date_str(target_date)
        now_str = _now_iso()
        updated: List[Dict[str, Any]] = []

        with self._db.connection() as conn:
            for tid in task_ids:
                row = conn.execute(
                    "SELECT * FROM tasks WHERE id = ? AND deleted_at IS NULL",
                    (tid,),
                ).fetchone()
                if row is None or row["status"] == "done":
                    continue
                conn.execute(
                    """
                    UPDATE tasks
                       SET task_date = ?,
                           postpone_count = postpone_count + 1,
                           status = 'todo',
                           updated_at = ?
                     WHERE id = ?
                    """,
                    (clean_date, now_str, tid),
                )
                refreshed = conn.execute(
                    "SELECT * FROM tasks WHERE id = ?", (tid,)
                ).fetchone()
                updated.append(_row_to_dict(refreshed))
        return updated

    def split_task(
        self, parent_task_id: int, subtasks: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        if not subtasks:
            raise ValueError("subtasks 不能为空")
        parent = self.get_task(parent_task_id)
        if parent is None:
            raise ValueError(f"父任务 ID={parent_task_id} 不存在")

        created: List[Dict[str, Any]] = []
        for item in subtasks:
            title = str(item.get("title") or "").strip()
            if not title:
                raise ValueError("子任务标题不能为空")
            est = int(item.get("estimated_pomodoros", 1))
            prio = int(item.get("priority", parent["priority"]))
            notes = str(item.get("notes", ""))
            created.append(
                self.create_task(
                    title=title,
                    task_date=parent["task_date"],
                    priority=prio,
                    estimated_pomodoros=est,
                    notes=notes,
                    parent_task_id=parent_task_id,
                    project_id=item.get("project_id", parent.get("project_id")),
                )
            )
        return created

    def get_tasks_by_date(self, task_date: str) -> List[Dict[str, Any]]:
        clean_date = _validate_date_str(task_date)
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM tasks
                 WHERE task_date = ?
                   AND status != 'archived'
                   AND deleted_at IS NULL
                 ORDER BY
                    CASE WHEN status = 'done' THEN 1 ELSE 0 END ASC,
                    priority ASC,
                    id ASC
                """,
                (clean_date,),
            ).fetchall()
        return [_row_to_dict(r) for r in rows]

    def get_active_todo_pool(
        self,
        today_date: Optional[str] = None,
        project_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Return unfinished tasks with task_date <= today (marked is_carried_over) + tasks done today."""
        today_str = (
            _validate_date_str(today_date) if today_date else _today_str()
        )
        params: List[Any] = [today_str, today_str, today_str]
        proj_clause = ""
        if project_id is not None:
            proj_clause = " AND t.project_id = ?"
            params.append(int(project_id))

        with self._db.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT t.*,
                       p.name AS project_name,
                       p.color AS project_color,
                       p.target_date AS project_target_date,
                       COALESCE(pl.actual_focus_minutes, 0) AS actual_focus_minutes,
                       COALESCE(pl.today_focus_minutes, 0) AS today_focus_minutes
                  FROM tasks t
                  LEFT JOIN projects p ON t.project_id = p.id
                  LEFT JOIN (
                      SELECT task_id,
                             COALESCE(SUM(actual_minutes), 0) AS actual_focus_minutes,
                             COALESCE(SUM(CASE WHEN substr(started_at, 1, 10) = ? THEN actual_minutes ELSE 0 END), 0) AS today_focus_minutes
                        FROM pomodoro_logs
                       WHERE task_id IS NOT NULL
                       GROUP BY task_id
                  ) pl ON pl.task_id = t.id
                 WHERE t.deleted_at IS NULL
                   AND t.status != 'archived'
                   AND (
                       (t.status != 'done' AND t.task_date <= ?)
                       OR (
                           t.status = 'done'
                           AND substr(COALESCE(t.completed_at, t.updated_at, t.task_date), 1, 10) = ?
                       )
                   )
                   {proj_clause}
                 ORDER BY
                    CASE WHEN t.status = 'done' THEN 1 ELSE 0 END ASC,
                    t.priority ASC,
                    t.task_date ASC,
                    t.id ASC
                """,
                params,
            ).fetchall()

        result: List[Dict[str, Any]] = []
        for r in rows:
            item = _row_to_dict(r)
            item["actual_focus_minutes"] = int(item.get("actual_focus_minutes") or 0)
            item["today_focus_minutes"] = int(item.get("today_focus_minutes") or 0)
            item["is_carried_over"] = bool(
                item["status"] != "done" and item["task_date"] < today_str
            )
            result.append(item)
        return result

    def get_completed_history(
        self,
        days: Optional[int] = None,
        keyword: str = "",
        today_date: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Return completed tasks (deleted_at IS NULL), newest completion date first."""
        today_str = (
            _validate_date_str(today_date) if today_date else _today_str()
        )
        clauses = ["deleted_at IS NULL", "status = 'done'"]
        params: List[Any] = []

        if days is not None:
            if int(days) < 1:
                raise ValueError("days 必须 >= 1")
            cutoff_date = (
                date.fromisoformat(today_str) - timedelta(days=int(days) - 1)
            ).isoformat()
            clauses.append(
                "substr(COALESCE(completed_at, updated_at, task_date), 1, 10) >= ?"
            )
            params.append(cutoff_date)

        kw = (keyword or "").strip().lower()
        if kw:
            clauses.append("(lower(title) LIKE ? OR lower(notes) LIKE ?)")
            like_val = f"%{kw}%"
            params.extend([like_val, like_val])

        where_sql = " AND ".join(clauses)
        with self._db.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT *,
                       substr(COALESCE(completed_at, updated_at, task_date), 1, 10) AS completed_date
                  FROM tasks
                 WHERE {where_sql}
                 ORDER BY COALESCE(completed_at, updated_at, task_date) DESC, id DESC
                """,
                params,
            ).fetchall()
        return [_row_to_dict(r) for r in rows]

    def get_procrastinated_tasks(self, min_postpone: int = 2) -> List[Dict[str, Any]]:
        if min_postpone < 1:
            raise ValueError("min_postpone 必须 >= 1")
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM tasks
                 WHERE deleted_at IS NULL
                   AND status IN ('todo', 'in_progress', 'postponed')
                   AND postpone_count >= ?
                 ORDER BY postpone_count DESC, priority ASC, id ASC
                """,
                (int(min_postpone),),
            ).fetchall()
        return [_row_to_dict(r) for r in rows]

    def get_today_summary(self, task_date: Optional[str] = None) -> Dict[str, Any]:
        target_date = _validate_date_str(task_date) if task_date else _today_str()
        tasks = self.get_active_todo_pool(today_date=target_date)
        total = len(tasks)
        done = sum(1 for t in tasks if t["status"] == "done")
        carried_over_count = sum(1 for t in tasks if t.get("is_carried_over"))
        high_total = sum(1 for t in tasks if t["priority"] == 1)
        high_done = sum(
            1 for t in tasks if t["priority"] == 1 and t["status"] == "done"
        )
        est_pomos = sum(int(t["estimated_pomodoros"]) for t in tasks)
        done_pomos = sum(int(t["completed_pomodoros"]) for t in tasks)
        return {
            "date": target_date,
            "total": total,
            "done": done,
            "carried_over_count": carried_over_count,
            "high_priority_total": high_total,
            "high_priority_done": high_done,
            "estimated_pomodoros": est_pomos,
            "completed_pomodoros": done_pomos,
            "tasks": tasks,
        }

    def clear_todo_tasks(
        self,
        mode: str = "completed_today",
        today_date: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> int:
        if mode not in ("completed_today", "all_current"):
            raise ValueError("mode 必须为 'completed_today' 或 'all_current'")
        today_str = (
            _validate_date_str(today_date) if today_date else _today_str(now)
        )
        pool = self.get_active_todo_pool(today_date=today_str)
        if mode == "completed_today":
            target_ids = [t["id"] for t in pool if t["status"] == "done"]
        else:
            target_ids = [t["id"] for t in pool]
        if not target_ids:
            return 0

        now_str = _now_iso(now)
        placeholders = ", ".join("?" for _ in target_ids)
        with self._db.connection() as conn:
            cur = conn.execute(
                f"""
                UPDATE tasks
                   SET deleted_at = ?,
                       updated_at = ?
                 WHERE id IN ({placeholders})
                   AND deleted_at IS NULL
                """,
                [now_str, now_str] + target_ids,
            )
        return cur.rowcount

    def get_trash_tasks(
        self, retention_days: int = 3, now: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        current = now or datetime.now()
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM tasks
                 WHERE deleted_at IS NOT NULL
                 ORDER BY deleted_at DESC, id DESC
                """
            ).fetchall()

        result: List[Dict[str, Any]] = []
        for r in rows:
            item = _row_to_dict(r)
            try:
                del_dt = datetime.fromisoformat(str(item["deleted_at"]))
                expire_dt = del_dt + timedelta(days=retention_days)
                hours_left = max(0.0, (expire_dt - current).total_seconds() / 3600.0)
            except ValueError:
                hours_left = 0.0
            item["remaining_hours"] = round(hours_left, 1)
            item["remaining_label"] = _format_remaining_label(hours_left)
            result.append(item)
        return result

    def restore_task(
        self, task_id: int, now: Optional[datetime] = None
    ) -> Optional[Dict[str, Any]]:
        now_str = _now_iso(now)
        with self._db.connection() as conn:
            cur = conn.execute(
                """
                UPDATE tasks
                   SET deleted_at = NULL,
                       updated_at = ?
                 WHERE id = ?
                   AND deleted_at IS NOT NULL
                """,
                (now_str, task_id),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
        return _row_to_dict(row) if row is not None else None

    def hard_delete_task(self, task_id: int) -> bool:
        with self._db.connection() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cur.rowcount > 0

    def empty_trash(self) -> int:
        with self._db.connection() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE deleted_at IS NOT NULL")
        return cur.rowcount

    def purge_expired_trash(
        self, retention_days: int = 3, now: Optional[datetime] = None
    ) -> int:
        current = now or datetime.now()
        cutoff_str = (current - timedelta(days=retention_days)).isoformat(
            timespec="seconds"
        )
        with self._db.connection() as conn:
            cur = conn.execute(
                """
                DELETE FROM tasks
                 WHERE deleted_at IS NOT NULL
                   AND deleted_at <= ?
                """,
                (cutoff_str,),
            )
        return cur.rowcount

    def save_memory_note(
        self, memory_type: str, ref_date: str, content: str
    ) -> Dict[str, Any]:
        if memory_type not in VALID_MEMORY_TYPES:
            raise ValueError(f"无效记忆类型: {memory_type}")
        clean_date = _validate_date_str(ref_date)
        clean_content = (content or "").strip()
        if not clean_content:
            raise ValueError("记忆内容不能为空")
        now_str = _now_iso()

        with self._db.connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO agent_memory (memory_type, ref_date, content, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (memory_type, clean_date, clean_content, now_str),
            )
            row = conn.execute(
                "SELECT * FROM agent_memory WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return _row_to_dict(row)

    def get_recent_memories(self, limit: int = 3) -> List[Dict[str, Any]]:
        if limit <= 0:
            return []
        with self._db.connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM agent_memory
                 ORDER BY ref_date DESC, id DESC
                 LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
        return [_row_to_dict(r) for r in rows]
