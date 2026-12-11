from __future__ import annotations

"""App settings & separate local secret store."""

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional, Union

from .core.focus_reminder import normalize_hhmm, normalize_schedule_times
from .gift_profile import RECIPIENT_NAME

DEFAULTS: Dict[str, Any] = {
    "focus_minutes": 25,
    "break_minutes": 5,
    "long_break_minutes": 15,
    "rounds_per_long_break": 4,
    "sound_enabled": True,
    "sound_volume": 30,
    "theme": "sakura_mist",
    # LLM (DeepSeek single-engine in v1.0; base_url kept for future compatibility)
    "llm_provider": "deepseek",
    "llm_base_url": "https://api.deepseek.com",
    "llm_default_model": "deepseek-chat",
    "llm_reasoner_model": "deepseek-reasoner",
    "llm_timeout_seconds": 30,
    "llm_max_retries": 2,
    # Proactive Monitor
    "monitor_enabled": True,
    "dnd_during_pomodoro": True,
    "r1_consecutive_abort_threshold": 2,
    "r1_cooldown_minutes": 120,
    "r2_afternoon_check_time": "15:30",
    "r3_daily_review_time": "21:00",
    "r3_weekly_reasoner_weekday": 6,
    # UI Layout
    "user_name": RECIPIENT_NAME,
    "sidebar_visible": True,
    "task_panel_visible": False,
    "todo_sort_mode": "project",
    "welcome_shown": False,
    "focus_always_on_top": True,
    "idle_check_enabled": True,
    "idle_threshold_minutes": 3,
    # Start-Focus Reminder (pure local, zero token)
    "focus_reminder_interval_enabled": True,
    "focus_reminder_interval_minutes": 60,
    "focus_reminder_schedule_enabled": False,
    "focus_reminder_schedule_times": ["09:30", "14:00"],
    "focus_reminder_active_hours_enabled": True,
    "focus_reminder_active_start": "09:00",
    "focus_reminder_active_end": "21:00",
    # App Self-Update
    "auto_check_updates": True,
    "skipped_update_version": "",
    "last_update_prompt_at": "",
    "focus_window_pos": None,
    "capsule_window_pos": None,
    "window_width": 1160,
    "window_height": 740,
}

# 专注时长可选档位（分钟，最高 60 分钟）
FOCUS_OPTIONS = [5, 15, 25, 45, 60]
# 短休息时长可选档位（分钟）
BREAK_OPTIONS = [5, 10, 15]
# 长休息时长可选档位（分钟）
LONG_BREAK_OPTIONS = [10, 15, 20, 30]
# 每几轮触发一次长休息
LONG_BREAK_ROUNDS_OPTIONS = [2, 3, 4, 5, 6]
# 离席回归确认阈值（分钟）
IDLE_THRESHOLD_OPTIONS = [3, 5, 10]
# 开番茄空闲提醒常用间隔（分钟）
FOCUS_REMINDER_INTERVAL_OPTIONS = [30, 45, 60, 90, 120]
# 待办列表视角与排序模式
TODO_SORT_MODES = ("project", "urgency", "time")

SETTINGS_PATH = Path.home() / ".workbuddy" / "pomodoro-settings.json"
SECRETS_PATH = Path.home() / ".workbuddy" / "pomodoro-secrets.json"


class Settings:
    def __init__(
        self,
        path: Optional[Union[str, Path]] = None,
        secrets_path: Optional[Union[str, Path]] = None,
    ) -> None:
        self._path = Path(path) if path else SETTINGS_PATH
        self._secrets_path = Path(secrets_path) if secrets_path else SECRETS_PATH
        self._data: Dict[str, Any] = dict(DEFAULTS)
        self._load()

    def _load(self) -> None:
        if self._path.exists():
            try:
                loaded = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    loaded.pop("api_key", None)
                    loaded.pop("deepseek_api_key", None)
                    self._data.update(loaded)
            except (json.JSONDecodeError, OSError):
                pass
        if self._data.get("theme") == "light":
            self._data["theme"] = "apple_white"
        self._data["user_name"] = str(self._data.get("user_name") or "").strip()
        self._normalize_durations()

    def _normalize_durations(self) -> None:
        try:
            focus_val = int(self._data.get("focus_minutes", 25))
        except (TypeError, ValueError):
            focus_val = 25
        self._data["focus_minutes"] = min(
            FOCUS_OPTIONS, key=lambda x: (abs(x - focus_val), x)
        )

        for key, default_val, valid_max in (
            ("break_minutes", 5, 60),
            ("long_break_minutes", 15, 60),
            ("rounds_per_long_break", 4, 12),
        ):
            try:
                val = int(self._data.get(key, default_val))
            except (TypeError, ValueError):
                val = default_val
            self._data[key] = max(1, min(valid_max, val))

        if self._data.get("todo_sort_mode") not in TODO_SORT_MODES:
            self._data["todo_sort_mode"] = "project"

        try:
            vol_val = int(self._data.get("sound_volume", 30))
        except (TypeError, ValueError):
            vol_val = 30
        self._data["sound_volume"] = max(0, min(100, vol_val))

        try:
            rem_min = int(self._data.get("focus_reminder_interval_minutes", 60))
        except (TypeError, ValueError):
            rem_min = 60
        self._data["focus_reminder_interval_minutes"] = max(10, min(240, rem_min))

        raw_slots = self._data.get("focus_reminder_schedule_times")
        if isinstance(raw_slots, (list, tuple)):
            self._data["focus_reminder_schedule_times"] = normalize_schedule_times(
                raw_slots
            )
        else:
            self._data["focus_reminder_schedule_times"] = ["09:30", "14:00"]

        self._data["focus_reminder_active_start"] = (
            normalize_hhmm(self._data.get("focus_reminder_active_start")) or "09:00"
        )
        self._data["focus_reminder_active_end"] = (
            normalize_hhmm(self._data.get("focus_reminder_active_end")) or "21:00"
        )

    def save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        clean = dict(self._data)
        clean.pop("api_key", None)
        clean.pop("deepseek_api_key", None)
        self._path.write_text(
            json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def __getattr__(self, name: str) -> Any:
        if name in self._data:
            return self._data[name]
        raise AttributeError(name)

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value
        self.save()

    def update_many(self, mapping: Dict[str, Any]) -> None:
        self._data.update(mapping)
        self.save()

    def as_dict(self) -> Dict[str, Any]:
        return dict(self._data)

    def get_api_key(self) -> str:
        """Read DEEPSEEK_API_KEY from env first, then local secrets file."""
        env_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
        if env_key:
            return env_key
        if self._secrets_path.exists():
            try:
                data = json.loads(self._secrets_path.read_text(encoding="utf-8"))
                return str(data.get("deepseek_api_key") or "").strip()
            except (OSError, json.JSONDecodeError):
                return ""
        return ""

    def set_api_key(self, api_key: str) -> None:
        """Persist API key strictly in separate secrets file & process env."""
        clean_key = (api_key or "").strip()
        self._secrets_path.parent.mkdir(parents=True, exist_ok=True)
        self._secrets_path.write_text(
            json.dumps({"deepseek_api_key": clean_key}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        if clean_key:
            os.environ["DEEPSEEK_API_KEY"] = clean_key
        elif "DEEPSEEK_API_KEY" in os.environ:
            del os.environ["DEEPSEEK_API_KEY"]
