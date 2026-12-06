from __future__ import annotations

"""Pure-Python project hub, Yinxiang/Tencent-Doc link manager, and focus ledger."""

from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from ..storage.db import SQLiteManager
from .task_service import extract_time_hhmm

PROJECT_COLORS: List[Tuple[str, str]] = [
    ("#0071E3", "海蓝"),
    ("#5E7D6A", "鼠尾草"),
    ("#D97706", "琥珀"),
    ("#AF52DE", "薰衣草"),
    ("#D45348", "珊瑚"),
]

VALID_PROJECT_STATUSES = ("active", "paused", "archived")

_SOURCE_LABELS = {
    "yinxiang": "印象笔记",
    "tencent_doc": "腾讯文档",
    "web": "外部文档",
}


def _now_iso(now: Optional[datetime] = None) -> str:
    return (now or datetime.now()).isoformat(timespec="seconds")


def _validate_opt_date(value: Optional[str]) -> Optional[str]:
    clean = (value or "").strip()
    if not clean:
        return None
    try:
        return date.fromisoformat(clean).isoformat()
    except ValueError as exc:
        raise ValueError("截止日期格式必须为 YYYY-MM-DD") from exc


def detect_link_source(url: str) -> str:
    """Detect whether a URL belongs to Yinxiang/Evernote, Tencent Docs, or generic Web."""
    low = (url or "").strip().lower()
    if low.startswith("evernote://") or "yinxiang.com" in low or "evernote.com" in low:
        return "yinxiang"
    if "docs.qq.com" in low:
        return "tencent_doc"
    return "web"


class ProjectService:
    """Core service for lightweight project tracking, external doc links, and Markdown reports."""

    def __init__(self, db: SQLiteManager) -> None:
        self._db = db

    def create_project(
        self,
        name: str,
        color: str = "#0071E3",
        target_date: Optional[str] = None,
        notes: str = "",
        links: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("项目名称不能为空")
        clean_color = (color or "#0071E3").strip() or "#0071E3"
        clean_target = _validate_opt_date(target_date)
        now_str = _now_iso()

        with self._db.connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO projects (name, color, status, target_date, notes, created_at, updated_at)
                VALUES (?, ?, 'active', ?, ?, ?, ?)
                """,
                (clean_name, clean_color, clean_target, (notes or "").strip(), now_str, now_str),
            )
            project_id = int(cur.lastrowid)

        if links:
            self.replace_links(project_id, links)
        proj = self.get_project(project_id)
        if proj is None:
            raise RuntimeError("创建项目后读取失败")
        return proj

    def update_project(self, project_id: int, **fields: Any) -> Dict[str, Any]:
        allowed = {"name", "color", "status", "target_date", "notes"}
        unknown = set(fields.keys()) - allowed
        if unknown:
            raise ValueError(f"不允许更新的字段: {', '.join(sorted(unknown))}")

        updates: Dict[str, Any] = {}
        if "name" in fields:
            clean_name = str(fields["name"] or "").strip()
            if not clean_name:
                raise ValueError("项目名称不能为空")
            updates["name"] = clean_name
        if "color" in fields:
            updates["color"] = str(fields["color"] or "#0071E3").strip() or "#0071E3"
        if "status" in fields:
            st = str(fields["status"] or "")
            if st not in VALID_PROJECT_STATUSES:
                raise ValueError(f"无效项目状态: {st}")
            updates["status"] = st
        if "target_date" in fields:
            updates["target_date"] = _validate_opt_date(fields["target_date"])
        if "notes" in fields:
            updates["notes"] = str(fields["notes"] or "").strip()

        with self._db.connection() as conn:
            existing = conn.execute(
                "SELECT id FROM projects WHERE id = ?", (int(project_id),)
            ).fetchone()
            if existing is None:
                raise ValueError(f"项目 ID={project_id} 不存在")
            if updates:
                updates["updated_at"] = _now_iso()
                set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
                conn.execute(
                    f"UPDATE projects SET {set_clause} WHERE id = ?",
                    list(updates.values()) + [int(project_id)],
                )

        proj = self.get_project(int(project_id))
        if proj is None:
            raise RuntimeError("更新项目后读取失败")
        return proj

    def replace_links(
        self, project_id: int, links: List[Dict[str, str]]
    ) -> List[Dict[str, Any]]:
        now_str = _now_iso()
        normalized: List[Tuple[str, str, str]] = []
        for item in links or []:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "").strip()
            if not url:
                continue
            source_type = detect_link_source(url)
            title = str(item.get("title") or "").strip() or _SOURCE_LABELS[source_type]
            normalized.append((title, url, source_type))

        with self._db.connection() as conn:
            existing = conn.execute(
                "SELECT id FROM projects WHERE id = ?", (int(project_id),)
            ).fetchone()
            if existing is None:
                raise ValueError(f"项目 ID={project_id} 不存在")
            conn.execute(
                "DELETE FROM project_links WHERE project_id = ?", (int(project_id),)
            )
            for title, url, source_type in normalized:
                conn.execute(
                    """
                    INSERT INTO project_links (project_id, title, url, source_type, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (int(project_id), title, url, source_type, now_str),
                )
            rows = conn.execute(
                "SELECT * FROM project_links WHERE project_id = ? ORDER BY id ASC",
                (int(project_id),),
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_project(self, project_id: int) -> bool:
        """Delete a project while preserving its tasks (project_id -> NULL) and pomodoro logs."""
        with self._db.connection() as conn:
            existing = conn.execute(
                "SELECT id FROM projects WHERE id = ?", (int(project_id),)
            ).fetchone()
            if existing is None:
                return False
            conn.execute(
                "UPDATE tasks SET project_id = NULL WHERE project_id = ?",
                (int(project_id),),
            )
            conn.execute(
                "DELETE FROM projects WHERE id = ?", (int(project_id),)
            )
        return True

    def _enrich_project_row(
        self, conn: Any, row: Any
    ) -> Dict[str, Any]:
        proj = dict(row)
        pid = int(proj["id"])

        link_rows = conn.execute(
            "SELECT * FROM project_links WHERE project_id = ? ORDER BY id ASC",
            (pid,),
        ).fetchall()
        proj["links"] = [dict(r) for r in link_rows]

        task_agg = conn.execute(
            """
            SELECT
                COUNT(*) AS total_tasks,
                COALESCE(SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END), 0) AS done_tasks,
                COALESCE(SUM(completed_pomodoros), 0) AS task_pomodoros
              FROM tasks
             WHERE project_id = ?
               AND deleted_at IS NULL
               AND status != 'archived'
            """,
            (pid,),
        ).fetchone()

        log_agg = conn.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN l.status = 'completed' THEN 1 ELSE 0 END), 0) AS completed_logs,
                COALESCE(SUM(CASE WHEN l.status = 'aborted' THEN 1 ELSE 0 END), 0) AS aborted_count,
                COALESCE(SUM(l.actual_minutes), 0) AS focus_minutes
              FROM pomodoro_logs l
              JOIN tasks t ON l.task_id = t.id
             WHERE t.project_id = ?
               AND t.deleted_at IS NULL
            """,
            (pid,),
        ).fetchone()

        proj["total_tasks"] = int(task_agg["total_tasks"] or 0)
        proj["done_tasks"] = int(task_agg["done_tasks"] or 0)
        proj["completed_pomodoros"] = max(
            int(task_agg["task_pomodoros"] or 0),
            int(log_agg["completed_logs"] or 0),
        )
        proj["focus_minutes"] = int(log_agg["focus_minutes"] or 0)
        proj["aborted_count"] = int(log_agg["aborted_count"] or 0)
        return proj

    def get_project(self, project_id: int) -> Optional[Dict[str, Any]]:
        with self._db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM projects WHERE id = ?", (int(project_id),)
            ).fetchone()
            if row is None:
                return None
            return self._enrich_project_row(conn, row)

    def list_projects(
        self, include_archived: bool = False
    ) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM projects"
        if not include_archived:
            sql += " WHERE status != 'archived'"
        sql += (
            " ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'paused' THEN 1 ELSE 2 END ASC,"
            " id DESC"
        )
        with self._db.connection() as conn:
            rows = conn.execute(sql).fetchall()
            return [self._enrich_project_row(conn, r) for r in rows]

    def format_progress_report(
        self, project_id: int, today_date: Optional[str] = None
    ) -> str:
        """Generate a ready-to-paste Markdown progress brief for Yinxiang / Tencent Docs."""
        proj = self.get_project(int(project_id))
        if proj is None:
            raise ValueError(f"项目 ID={project_id} 不存在")

        today_str = today_date or date.today().isoformat()
        with self._db.connection() as conn:
            tasks = conn.execute(
                """
                SELECT * FROM tasks
                 WHERE project_id = ?
                   AND deleted_at IS NULL
                   AND status != 'archived'
                 ORDER BY
                    CASE WHEN status = 'done' THEN 1 ELSE 0 END ASC,
                    priority ASC,
                    id ASC
                """,
                (int(project_id),),
            ).fetchall()

        done_list = [dict(r) for r in tasks if r["status"] == "done"]
        todo_list = [dict(r) for r in tasks if r["status"] != "done"]
        stalled_list = [
            t for t in todo_list if int(t["postpone_count"] or 0) >= 2 or t["task_date"] < today_str
        ]

        total = proj["total_tasks"]
        done = proj["done_tasks"]
        pct = int(round((done / total) * 100)) if total > 0 else 0
        target_label = proj["target_date"] or "未设定"

        lines: List[str] = [
            f"## {proj['name']} · 项目进展（{today_str}）",
            f"- **进度概览**：已完成 {done}/{total} 项（{pct}%） | 目标日期：{target_label}",
            f"- **真实投入**：🍅 {proj['completed_pomodoros']} 颗番茄（累计专注 {proj['focus_minutes']} 分钟，中断 {proj['aborted_count']} 次）",
        ]

        if done_list:
            lines.append("")
            lines.append("### 已完成")
            for t in done_list:
                pomos = int(t["completed_pomodoros"] or 0)
                hhmm, _ = extract_time_hhmm(t.get("completed_at"))
                meta = f"🍅 {pomos} · {hhmm}" if hhmm else f"🍅 {pomos}"
                lines.append(f"- [x] {t['title']}（{meta}）")

        if todo_list:
            lines.append("")
            lines.append("### 进行中 / 待办")
            for t in todo_list:
                prio_tag = {1: "[高优] ", 2: "", 3: "[低优] "}.get(int(t["priority"]), "")
                lines.append(
                    f"- [ ] {prio_tag}{t['title']}（计划 {t['task_date']}）"
                )

        if stalled_list:
            lines.append("")
            lines.append("### 卡点 / 顺延关注")
            for t in stalled_list:
                lines.append(
                    f"- {t['title']}（已顺延 {int(t['postpone_count'] or 0)} 次，计划日期 {t['task_date']}）"
                )

        if proj["links"]:
            lines.append("")
            lines.append("### 关联文档")
            for lk in proj["links"]:
                src_name = _SOURCE_LABELS.get(lk["source_type"], "文档")
                lines.append(f"- [{src_name}] {lk['title']}: {lk['url']}")

        return "\n".join(lines)
