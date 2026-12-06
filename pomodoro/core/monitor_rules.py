from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from .pomodoro_service import PomodoroService, STATE_RUNNING
from .task_service import TaskService


def _parse_hhmm(value: str) -> tuple:
    parts = (value or "00:00").strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"时间格式必须为 HH:MM: {value}")
    return int(parts[0]), int(parts[1])


class MonitorRuleEngine:
    """Zero-token local rule gatekeeper that wakes DeepSeek only on thresholds."""

    def __init__(
        self,
        task_service: TaskService,
        pomodoro_service: PomodoroService,
        config_getter: Callable[[], Dict[str, Any]],
    ) -> None:
        self._tasks = task_service
        self._pomodoro = pomodoro_service
        self._get_config = config_getter

        self._last_r1_at: Optional[datetime] = None
        self._last_r2_date: Optional[str] = None
        self._last_r3_date: Optional[str] = None
        self._pending_triggers: List[Dict[str, Any]] = []

    @property
    def pending_triggers(self) -> List[Dict[str, Any]]:
        return list(self._pending_triggers)

    def _is_dnd(self, cfg: Dict[str, Any]) -> bool:
        if not cfg.get("dnd_during_pomodoro", True):
            return False
        return self._pomodoro.get_state()["state"] == STATE_RUNNING

    def _enqueue_or_emit(
        self, event: Dict[str, Any], cfg: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        if self._is_dnd(cfg):
            existing_ids = {item["rule_id"] for item in self._pending_triggers}
            if event["rule_id"] not in existing_ids:
                self._pending_triggers.append(event)
            return None
        return event

    def on_pomodoro_aborted(
        self, abort_record: Dict[str, Any], now: Optional[datetime] = None
    ) -> Optional[Dict[str, Any]]:
        cfg = self._get_config()
        if not cfg.get("monitor_enabled", True):
            return None

        current = now or datetime.now()
        today_str = current.date().isoformat()
        stats = self._pomodoro.get_stats(days=1, today_date=today_str)
        consecutive = stats["today"]["consecutive_aborted"]
        threshold = int(cfg.get("r1_consecutive_abort_threshold", 2))
        if consecutive < threshold:
            return None

        cooldown_min = int(cfg.get("r1_cooldown_minutes", 120))
        if self._last_r1_at is not None:
            if (current - self._last_r1_at) < timedelta(minutes=cooldown_min):
                return None

        task_id = abort_record.get("task_id")
        task_title = "未绑定具体任务"
        if task_id is not None:
            task = self._tasks.get_task(int(task_id), include_deleted=True)
            if task is not None:
                task_title = task["title"]

        abort_reason = abort_record.get("abort_reason") or "other"
        note = abort_record.get("note") or "无"

        self._last_r1_at = current
        prompt = (
            f"[系统监测事件 R1] 用户今天刚刚连续第 {consecutive} 次提前中断番茄钟，"
            f"最近一次关联任务 ID={task_id}（{task_title}），中断原因为 {abort_reason}（备注：{note}）。"
            "请先调用 get_today_overview 查询今日概览，分析卡点并温和地提供一个不超过 15 分钟的起步小步骤建议，"
            "询问是否需要帮他拆解该任务。"
        )
        event = {
            "rule_id": "R1",
            "title": "连续专注中断提醒",
            "model_mode": "chat",
            "use_reasoner": False,
            "prompt": prompt,
            "created_at": current.isoformat(timespec="seconds"),
        }
        return self._enqueue_or_emit(event, cfg)

    def check_scheduled(
        self, now: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        cfg = self._get_config()
        if not cfg.get("monitor_enabled", True):
            return []

        current = now or datetime.now()
        today_str = current.date().isoformat()
        emitted: List[Dict[str, Any]] = []

        # R2: 午后进度预警
        if self._last_r2_date != today_str:
            r2_h, r2_m = _parse_hhmm(cfg.get("r2_afternoon_check_time", "15:30"))
            r2_dt = current.replace(hour=r2_h, minute=r2_m, second=0, microsecond=0)
            if current >= r2_dt:
                summary = self._tasks.get_today_summary(today_str)
                stats = self._pomodoro.get_stats(days=1, today_date=today_str)
                if (
                    summary["total"] > 0
                    and summary["high_priority_done"] == 0
                    and stats["today"]["completed_count"] == 0
                ):
                    self._last_r2_date = today_str
                    event_r2 = {
                        "rule_id": "R2",
                        "title": "午后专注轻提醒",
                        "model_mode": "chat",
                        "use_reasoner": False,
                        "prompt": (
                            f"[系统监测事件 R2] 现在是下午 {current.strftime('%H:%M')}，"
                            "用户今天高优先级任务完成数为 0 且尚无完成的番茄钟。"
                            "请调用 get_today_overview 查看清单，挑出最适合启动的 1 件小事，"
                            "用轻松无压力的语气邀请用户开启一个 15 分钟热身番茄。"
                        ),
                        "created_at": current.isoformat(timespec="seconds"),
                    }
                    res = self._enqueue_or_emit(event_r2, cfg)
                    if res is not None:
                        emitted.append(res)

        # R3: 晚间自动复盘（周日切 Reasoner）
        if self._last_r3_date != today_str:
            r3_h, r3_m = _parse_hhmm(cfg.get("r3_daily_review_time", "21:00"))
            r3_dt = current.replace(hour=r3_h, minute=r3_m, second=0, microsecond=0)
            if current >= r3_dt:
                summary = self._tasks.get_today_summary(today_str)
                stats = self._pomodoro.get_stats(days=1, today_date=today_str)
                has_activity = (
                    summary["total"] > 0
                    or stats["today"]["completed_count"] > 0
                    or stats["today"]["aborted_count"] > 0
                )
                if has_activity:
                    self._last_r3_date = today_str
                    weekly_day = int(cfg.get("r3_weekly_reasoner_weekday", 6))
                    is_weekly = current.weekday() == weekly_day
                    if is_weekly:
                        prompt_r3 = (
                            f"[系统监测事件 R3-周度复盘] 现在是周日 {current.strftime('%H:%M')} 晚间复盘时间。"
                            "请调用 get_today_overview 与 get_pomodoro_analytics(days=7) 及 get_procrastinated_tasks，"
                            "先给出今天 3 行日终复盘，再做本周专注时段与打断根因深度复盘，"
                            f"分别调用 save_memory_note(memory_type='daily_review', ref_date='{today_str}') "
                            f"和 save_memory_note(memory_type='weekly_review', ref_date='{today_str}') 归档。"
                        )
                    else:
                        prompt_r3 = (
                            f"[系统监测事件 R3] 现在是晚间 {current.strftime('%H:%M')} 复盘时间，"
                            "请调用 get_today_overview 与 get_pomodoro_analytics(days=3)，"
                            "总结今天完成亮点、未完成原因，生成 3 行极简日终复盘卡并调用 "
                            f"save_memory_note(memory_type='daily_review', ref_date='{today_str}') 归档；"
                            "如有未完高优任务，询问是否顺延到明天。"
                        )
                    event_r3 = {
                        "rule_id": "R3",
                        "title": "每周深度复盘" if is_weekly else "晚间自动复盘",
                        "model_mode": "reasoner" if is_weekly else "chat",
                        "use_reasoner": is_weekly,
                        "prompt": prompt_r3,
                        "created_at": current.isoformat(timespec="seconds"),
                    }
                    res = self._enqueue_or_emit(event_r3, cfg)
                    if res is not None:
                        emitted.append(res)

        return emitted

    def flush_pending(self, now: Optional[datetime] = None) -> List[Dict[str, Any]]:
        cfg = self._get_config()
        if not cfg.get("monitor_enabled", True):
            self._pending_triggers.clear()
            return []
        if self._is_dnd(cfg):
            return []
        flushed = list(self._pending_triggers)
        self._pending_triggers.clear()
        return flushed
