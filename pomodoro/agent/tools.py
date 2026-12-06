from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Optional

from ..core.pomodoro_service import PomodoroService, STATE_IDLE
from ..core.project_service import ProjectService
from ..core.task_service import TaskService

MAX_TOOL_OUTPUT_CHARS = 4000

# 顺序严格固定，保证 DeepSeek 前缀缓存命中率
TOOLS_SCHEMA: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_today_overview",
            "description": "获取今日事项清单、完成进度以及今日番茄钟统计概览（只读）。",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_pomodoro_analytics",
            "description": "获取近 N 天的番茄钟完成率、专注总时长、中断原因分布和按小时段统计（只读）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {
                        "type": "integer",
                        "description": "统计天数，范围 1 到 90，默认 7",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_procrastinated_tasks",
            "description": "筛选顺延次数达到阈值且仍未完成的拖延任务列表（只读）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "min_postpone": {
                        "type": "integer",
                        "description": "最小顺延次数，默认 2",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_or_split_tasks",
            "description": "新建今日事项或将已有父任务拆解为多个 15-25 分钟可执行的小任务（单次最多 8 条）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "parent_task_id": {
                        "type": ["integer", "null"],
                        "description": "父任务 ID；新建独立任务时传 null",
                    },
                    "project_id": {
                        "type": ["integer", "null"],
                        "description": "所属项目 ID；无项目归属时传 null",
                    },
                    "tasks": {
                        "type": "array",
                        "description": "要创建的任务列表",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string", "description": "任务标题"},
                                "estimated_pomodoros": {
                                    "type": "integer",
                                    "description": "预计番茄数，默认 1",
                                },
                                "priority": {
                                    "type": "integer",
                                    "description": "优先级：1=高，2=中，3=低",
                                },
                            },
                            "required": ["title"],
                        },
                    },
                },
                "required": ["tasks"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "reschedule_tasks",
            "description": "将指定任务批量顺延或调整到目标日期（YYYY-MM-DD），批量 >= 2 条会弹窗请求用户确认。",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "待调整的任务 ID 列表",
                    },
                    "target_date": {
                        "type": "string",
                        "description": "目标日期，格式 YYYY-MM-DD",
                    },
                },
                "required": ["task_ids", "target_date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "start_pomodoro_for_task",
            "description": "为指定任务启动一个番茄钟倒计时（仅当当前空闲时允许启动，不可强行打断正在进行的专注）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_id": {
                        "type": "integer",
                        "description": "要专注的任务 ID",
                    },
                    "minutes": {
                        "type": "integer",
                        "description": "番茄钟分钟数（5 到 90，默认 25）",
                    },
                },
                "required": ["task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_memory_note",
            "description": "保存日终复盘、周度复盘或长期习惯洞察到记忆库中，供后续跨会话参考。",
            "parameters": {
                "type": "object",
                "properties": {
                    "memory_type": {
                        "type": "string",
                        "enum": ["daily_review", "weekly_review", "habit_insight"],
                        "description": "记忆类型",
                    },
                    "ref_date": {
                        "type": "string",
                        "description": "关联日期 YYYY-MM-DD",
                    },
                    "content": {
                        "type": "string",
                        "description": "复盘或洞察内容（建议 <= 500 字）",
                    },
                },
                "required": ["memory_type", "ref_date", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_completed_history",
            "description": "查询过往已完成的事项记录（按完成日期倒序，自动排除回收站中的任务，只读）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {
                        "type": "integer",
                        "description": "查询最近 N 天，范围 1 到 365，默认 7",
                    },
                    "keyword": {
                        "type": "string",
                        "description": "可选关键词过滤（匹配标题或备注）",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_project_overview",
            "description": "获取项目列表、关联文档（印象笔记/腾讯文档）、任务完成率与真实番茄专注耗时汇总（只读）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "include_archived": {
                        "type": "boolean",
                        "description": "是否包含已归档项目，默认 false",
                    }
                },
                "required": [],
            },
        },
    },
]

TOOL_STATUS_LABELS: Dict[str, str] = {
    "get_today_overview": "正在查看今日事项与专注进度…",
    "get_pomodoro_analytics": "正在分析近期番茄钟数据…",
    "get_procrastinated_tasks": "正在检索反复顺延的任务…",
    "create_or_split_tasks": "正在为你创建 / 拆解任务…",
    "reschedule_tasks": "正在调整任务排期…",
    "start_pomodoro_for_task": "正在准备启动番茄钟…",
    "save_memory_note": "正在归档复盘记忆…",
    "get_completed_history": "正在翻阅过往已完成事项…",
    "get_project_overview": "正在查看项目进度与耗时账本…",
}


def _truncate_json_payload(payload: Any, max_chars: int = MAX_TOOL_OUTPUT_CHARS) -> str:
    text = json.dumps(payload, ensure_ascii=False)
    if len(text) <= max_chars:
        return text

    if isinstance(payload, dict):
        shrunk = dict(payload)
        for key in ("tasks", "hourly_distribution"):
            if isinstance(shrunk.get(key), list) and len(shrunk[key]) > 3:
                items = list(shrunk[key])
                while len(items) > 1:
                    items.pop()
                    shrunk[key] = items
                    shrunk["_truncated"] = True
                    candidate = json.dumps(shrunk, ensure_ascii=False)
                    if len(candidate) <= max_chars:
                        return candidate

    return json.dumps(
        {
            "_truncated": True,
            "preview": text[: max_chars - 64],
        },
        ensure_ascii=False,
    )


class ToolExecutor:
    """Executes the 8 business-level tools via TaskService and PomodoroService."""

    def __init__(
        self,
        task_service: TaskService,
        pomodoro_service: PomodoroService,
        on_data_changed: Optional[Callable[[], None]] = None,
        on_start_pomodoro: Optional[Callable[[int, int], None]] = None,
        confirm_callback: Optional[Callable[[str], bool]] = None,
        project_service: Optional[ProjectService] = None,
    ) -> None:
        self._tasks = task_service
        self._pomodoro = pomodoro_service
        self._projects = project_service or ProjectService(task_service._db)
        self._on_data_changed = on_data_changed
        self._on_start_pomodoro = on_start_pomodoro
        self._confirm_callback = confirm_callback

    def execute(self, name: str, raw_args: Any) -> str:
        try:
            if isinstance(raw_args, dict):
                args = raw_args
            elif isinstance(raw_args, str):
                args = json.loads(raw_args.strip() or "{}")
            else:
                args = {}
            if not isinstance(args, dict):
                raise ValueError("工具参数必须是 JSON 对象")

            result = self._dispatch(name, args)
            return _truncate_json_payload(result)
        except Exception as exc:
            return json.dumps({"error": str(exc)}, ensure_ascii=False)

    def _dispatch(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        if name == "get_today_overview":
            summary = self._tasks.get_today_summary()
            stats = self._pomodoro.get_stats(days=1)
            return {
                "date": summary["date"],
                "summary": {
                    "total": summary["total"],
                    "done": summary["done"],
                    "carried_over_count": summary["carried_over_count"],
                    "high_priority_total": summary["high_priority_total"],
                    "high_priority_done": summary["high_priority_done"],
                },
                "tasks": summary["tasks"],
                "pomodoro_today": stats["today"],
            }

        if name == "get_pomodoro_analytics":
            days = int(args.get("days", 7))
            if days < 1 or days > 90:
                raise ValueError("days 必须在 1 到 90 之间")
            return self._pomodoro.get_stats(days=days)

        if name == "get_procrastinated_tasks":
            min_postpone = int(args.get("min_postpone", 2))
            if min_postpone < 1:
                raise ValueError("min_postpone 必须 >= 1")
            tasks = self._tasks.get_procrastinated_tasks(min_postpone=min_postpone)
            return {"count": len(tasks), "tasks": tasks}

        if name == "create_or_split_tasks":
            parent_id = args.get("parent_task_id")
            if parent_id is not None:
                parent_id = int(parent_id)
            project_id = args.get("project_id")
            if project_id is not None:
                project_id = int(project_id)
            items = args.get("tasks")
            if not isinstance(items, list) or not items:
                raise ValueError("tasks 必须是非空数组")
            if len(items) > 8:
                raise ValueError("单次最多创建 8 条任务")

            if parent_id is not None:
                enriched = []
                for item in items:
                    if not isinstance(item, dict):
                        raise ValueError("每条任务必须是对象")
                    entry = dict(item)
                    if project_id is not None and entry.get("project_id") is None:
                        entry["project_id"] = project_id
                    enriched.append(entry)
                created = self._tasks.split_task(parent_id, enriched)
            else:
                created = []
                for item in items:
                    if not isinstance(item, dict):
                        raise ValueError("每条任务必须是对象")
                    created.append(
                        self._tasks.create_task(
                            title=str(item.get("title") or ""),
                            priority=int(item.get("priority", 2)),
                            estimated_pomodoros=int(item.get("estimated_pomodoros", 1)),
                            project_id=(
                                int(item["project_id"])
                                if item.get("project_id") is not None
                                else project_id
                            ),
                        )
                    )
            if self._on_data_changed is not None:
                self._on_data_changed()
            return {"created_count": len(created), "tasks": created}

        if name == "reschedule_tasks":
            raw_ids = args.get("task_ids")
            target_date = str(args.get("target_date") or "").strip()
            if not isinstance(raw_ids, list) or not raw_ids:
                raise ValueError("task_ids 必须是非空整数列表")
            task_ids = [int(i) for i in raw_ids]
            if not target_date:
                raise ValueError("target_date 不能为空")

            if len(task_ids) >= 2 and self._confirm_callback is not None:
                titles = []
                for tid in task_ids:
                    t = self._tasks.get_task(tid)
                    titles.append(t["title"] if t else f"ID={tid}")
                desc = (
                    f"AI 建议将以下 {len(task_ids)} 项任务顺延至 {target_date}：\n"
                    + "\n".join(f"• {name_str}" for name_str in titles)
                    + "\n\n是否确认执行？"
                )
                if not self._confirm_callback(desc):
                    return {"cancelled_by_user": True}

            updated = self._tasks.postpone_tasks(task_ids, target_date)
            if self._on_data_changed is not None:
                self._on_data_changed()
            return {
                "updated_count": len(updated),
                "target_date": target_date,
                "tasks": updated,
            }

        if name == "start_pomodoro_for_task":
            task_id = int(args["task_id"])
            minutes = int(args.get("minutes", 25))
            if minutes < 5 or minutes > 90:
                raise ValueError("minutes 必须在 5 到 90 之间")

            if self._tasks.get_task(task_id, include_deleted=False) is None:
                raise ValueError(f"任务 ID={task_id} 不存在或已在回收站中")

            if self._pomodoro.get_state()["state"] != STATE_IDLE:
                return {"status": "conflict", "reason": "已有番茄钟正在进行中"}

            if self._on_start_pomodoro is not None:
                self._on_start_pomodoro(task_id, minutes)
            else:
                self._pomodoro.start_session(task_id=task_id, planned_minutes=minutes)
            return {"status": "started", "task_id": task_id, "minutes": minutes}

        if name == "save_memory_note":
            memory_type = str(args.get("memory_type") or "")
            ref_date = str(args.get("ref_date") or "")
            content = str(args.get("content") or "")
            saved = self._tasks.save_memory_note(memory_type, ref_date, content)
            return {"saved": True, "id": saved["id"]}

        if name == "get_completed_history":
            days = int(args.get("days", 7))
            if days < 1 or days > 365:
                raise ValueError("days 必须在 1 到 365 之间")
            keyword = str(args.get("keyword") or "").strip()
            tasks = self._tasks.get_completed_history(days=days, keyword=keyword)
            return {"count": len(tasks), "tasks": tasks}

        if name == "get_project_overview":
            include_archived = bool(args.get("include_archived", False))
            projects = self._projects.list_projects(include_archived=include_archived)
            return {"count": len(projects), "projects": projects}

        raise ValueError(f"未知工具：{name}")
