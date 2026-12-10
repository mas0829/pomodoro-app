from __future__ import annotations

"""Pure-Python local state machine for start-focus reminders (zero token, zero PyQt)."""

from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, Iterable, List, Optional, Set

from .idle_tracker import get_system_idle_seconds

MAX_SCHEDULE_SLOTS = 12
MIN_INTERVAL_MINUTES = 10
MAX_INTERVAL_MINUTES = 240
MAX_POLL_DELTA_SECONDS = 120.0


def normalize_hhmm(value: Any) -> Optional[str]:
    """Validate and normalize an HH:MM string (00:00 - 23:59)."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    parts = text.split(":")
    if len(parts) != 2:
        return None
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError:
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


def normalize_schedule_times(times: Iterable[Any]) -> List[str]:
    """Deduplicate, validate, sort ascending, and cap schedule HH:MM slots."""
    seen: Set[str] = set()
    valid: List[str] = []
    if times is None:
        return []
    for item in times:
        norm = normalize_hhmm(item)
        if norm and norm not in seen:
            seen.add(norm)
            valid.append(norm)
    valid.sort()
    return valid[:MAX_SCHEDULE_SLOTS]


def _hhmm_to_minutes(hhmm: str) -> int:
    hour_str, min_str = hhmm.split(":")
    return int(hour_str) * 60 + int(min_str)


def is_within_active_hours(
    now: datetime,
    enabled: bool,
    start_hhmm: str,
    end_hhmm: str,
) -> bool:
    """Return True if now falls inside active reminder hours (or if active hours disabled)."""
    if not enabled:
        return True
    norm_start = normalize_hhmm(start_hhmm) or "09:00"
    norm_end = normalize_hhmm(end_hhmm) or "21:00"
    start_m = _hhmm_to_minutes(norm_start)
    end_m = _hhmm_to_minutes(norm_end)
    cur_m = now.hour * 60 + now.minute

    if start_m == end_m:
        return True
    if start_m < end_m:
        return start_m <= cur_m <= end_m
    return cur_m >= start_m or cur_m <= end_m


def format_reminder_minutes(minutes: int) -> str:
    """Format interval minutes concisely in Chinese, e.g. 60 -> '1 小时'."""
    mins = max(1, int(minutes))
    hours, rem = divmod(mins, 60)
    if hours > 0 and rem == 0:
        return f"{hours} 小时"
    if hours > 0:
        return f"{hours} 小时 {rem} 分钟"
    return f"{mins} 分钟"


class StartFocusReminderEngine:
    """Deterministic reminder scheduler combining idle-interval and daily clock slots."""

    def __init__(
        self,
        config_getter: Callable[[], Dict[str, Any]],
        idle_seconds_provider: Callable[[], float] = get_system_idle_seconds,
        user_away_threshold_seconds: int = 300,
    ) -> None:
        self._get_config = config_getter
        self._idle_provider = idle_seconds_provider
        self._away_threshold = max(30, int(user_away_threshold_seconds))

        self._active_idle_seconds: float = 0.0
        self._last_poll_at: Optional[datetime] = None
        self._snooze_until: Optional[datetime] = None
        self._paused_date: Optional[date] = None
        self._fired_schedule_keys: Set[str] = set()
        self._last_date: Optional[date] = None
        self._card_visible: bool = False

    @property
    def active_idle_seconds(self) -> float:
        return self._active_idle_seconds

    @property
    def snooze_until(self) -> Optional[datetime]:
        return self._snooze_until

    def is_paused_today(self, now: Optional[datetime] = None) -> bool:
        today = (now or datetime.now()).date()
        return self._paused_date == today

    def pause_today(self, now: Optional[datetime] = None) -> None:
        current = now or datetime.now()
        self._paused_date = current.date()
        self._active_idle_seconds = 0.0
        self._snooze_until = None

    def resume_today(self) -> None:
        self._paused_date = None
        self._active_idle_seconds = 0.0
        self._last_poll_at = None

    def snooze(self, minutes: int = 15, now: Optional[datetime] = None) -> None:
        current = now or datetime.now()
        mins = max(1, int(minutes))
        self._snooze_until = current + timedelta(minutes=mins)
        self._active_idle_seconds = 0.0
        self._last_poll_at = current

    def reset_interval(self) -> None:
        self._active_idle_seconds = 0.0
        self._last_poll_at = None

    def set_card_visible(self, visible: bool) -> None:
        self._card_visible = bool(visible)

    def _safe_idle_seconds(self) -> float:
        try:
            return max(0.0, float(self._idle_provider()))
        except Exception:
            return 0.0

    def _rollover_if_needed(self, current: datetime) -> None:
        today = current.date()
        if self._last_date is not None and self._last_date != today:
            self._fired_schedule_keys.clear()
            self._active_idle_seconds = 0.0
            self._snooze_until = None
            if self._paused_date is not None and self._paused_date != today:
                self._paused_date = None
        elif self._paused_date is not None and self._paused_date != today:
            self._paused_date = None
        self._last_date = today

    def _mark_current_schedule_slots(self, current: datetime, cfg: Dict[str, Any]) -> None:
        if not cfg.get("focus_reminder_schedule_enabled", False):
            return
        cur_slot = current.strftime("%H:%M")
        today_iso = current.date().isoformat()
        slots = normalize_schedule_times(cfg.get("focus_reminder_schedule_times") or [])
        if cur_slot in slots:
            self._fired_schedule_keys.add(f"{today_iso}_{cur_slot}")

    def poll(
        self,
        is_pomodoro_idle: bool,
        now: Optional[datetime] = None,
    ) -> Optional[Dict[str, Any]]:
        """Advance state by elapsed time and return a reminder event if triggered."""
        current = now or datetime.now()
        self._rollover_if_needed(current)

        prev_poll = self._last_poll_at
        self._last_poll_at = current
        if prev_poll is None:
            delta = 0.0
        else:
            raw_delta = (current - prev_poll).total_seconds()
            delta = max(0.0, min(MAX_POLL_DELTA_SECONDS, raw_delta))

        cfg = self._get_config() or {}

        if not is_pomodoro_idle:
            self._active_idle_seconds = 0.0
            self._snooze_until = None
            self._mark_current_schedule_slots(current, cfg)
            return None

        if self._card_visible or self.is_paused_today(current):
            return None

        if self._safe_idle_seconds() >= self._away_threshold:
            self._mark_current_schedule_slots(current, cfg)
            return None

        active_enabled = bool(cfg.get("focus_reminder_active_hours_enabled", True))
        active_start = str(cfg.get("focus_reminder_active_start", "09:00"))
        active_end = str(cfg.get("focus_reminder_active_end", "21:00"))
        if not is_within_active_hours(current, active_enabled, active_start, active_end):
            return None

        # 1. Snooze takes precedence once active and within hours
        if self._snooze_until is not None:
            if current < self._snooze_until:
                return None
            self._snooze_until = None
            self._active_idle_seconds = 0.0
            return {
                "kind": "snooze",
                "headline": "稍后提醒时间到了，开一轮专注吧 🍅",
                "created_at": current.isoformat(timespec="seconds"),
            }

        # 2. Fixed daily clock slots
        if cfg.get("focus_reminder_schedule_enabled", False):
            cur_slot = current.strftime("%H:%M")
            today_iso = current.date().isoformat()
            slots = normalize_schedule_times(cfg.get("focus_reminder_schedule_times") or [])
            key = f"{today_iso}_{cur_slot}"
            if cur_slot in slots and key not in self._fired_schedule_keys:
                self._fired_schedule_keys.add(key)
                self._active_idle_seconds = 0.0
                return {
                    "kind": "schedule",
                    "slot": cur_slot,
                    "headline": f"到了 {cur_slot} 的专注提醒 🍅",
                    "created_at": current.isoformat(timespec="seconds"),
                }

        # 3. Idle interval accumulation
        if cfg.get("focus_reminder_interval_enabled", True):
            try:
                mins = int(cfg.get("focus_reminder_interval_minutes", 60))
            except (TypeError, ValueError):
                mins = 60
            mins = max(MIN_INTERVAL_MINUTES, min(MAX_INTERVAL_MINUTES, mins))
            self._active_idle_seconds += delta
            if self._active_idle_seconds >= mins * 60:
                self._active_idle_seconds = 0.0
                dur_label = format_reminder_minutes(mins)
                return {
                    "kind": "interval",
                    "minutes": mins,
                    "headline": f"已经忙了 {dur_label}，来一轮专注吧 🍅",
                    "created_at": current.isoformat(timespec="seconds"),
                }

        return None
