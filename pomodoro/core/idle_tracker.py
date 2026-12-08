from __future__ import annotations

"""Non-intrusive system idle detection & return-confirmation state machine."""

import ctypes
import sys
from typing import Any, Callable, Dict, Optional


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_uint),
    ]


def get_system_idle_seconds() -> float:
    """Return seconds elapsed since the last keyboard/mouse input (Windows)."""
    if sys.platform != "win32":
        return 0.0
    try:
        lii = _LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(_LASTINPUTINFO)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            return 0.0
        tick_ms = ctypes.windll.kernel32.GetTickCount()
        elapsed_ms = (int(tick_ms) - int(lii.dwTime)) & 0xFFFFFFFF
        return max(0.0, elapsed_ms / 1000.0)
    except Exception:
        return 0.0


def format_idle_minutes(idle_seconds: int) -> int:
    """Round idle seconds cleanly to >= 1 display minute."""
    return max(1, int(round(max(0, int(idle_seconds)) / 60.0)))


class IdleFocusTracker:
    """Tracks prolonged keyboard/mouse inactivity without interrupting focus flow."""

    def __init__(
        self,
        enabled_getter: Callable[[], bool],
        threshold_seconds_getter: Callable[[], int],
        idle_seconds_provider: Callable[[], float] = get_system_idle_seconds,
    ) -> None:
        self._enabled_getter = enabled_getter
        self._threshold_getter = threshold_seconds_getter
        self._idle_provider = idle_seconds_provider
        self._offline_exempt: bool = False
        self._in_long_idle: bool = False
        self._active_idle_peak: float = 0.0

    @property
    def offline_exempt(self) -> bool:
        return self._offline_exempt

    def reset_round(self) -> None:
        self._offline_exempt = False
        self._in_long_idle = False
        self._active_idle_peak = 0.0

    def mark_offline_exempt(self) -> None:
        self._offline_exempt = True
        self._in_long_idle = False
        self._active_idle_peak = 0.0

    def clear_idle_streak(self) -> None:
        self._in_long_idle = False
        self._active_idle_peak = 0.0

    def _safe_threshold_seconds(self) -> int:
        try:
            val = int(self._threshold_getter())
        except (TypeError, ValueError):
            val = 180
        return max(60, val)

    def _safe_idle_seconds(self) -> float:
        try:
            return max(0.0, float(self._idle_provider()))
        except Exception:
            return 0.0

    def poll_running(
        self, is_focus_running: bool, max_seconds: Optional[int] = None
    ) -> Optional[Dict[str, Any]]:
        """Poll during active focus; returns {'kind': 'mid_round', 'idle_seconds': int} on return."""
        if (
            not self._enabled_getter()
            or self._offline_exempt
            or not is_focus_running
        ):
            self.clear_idle_streak()
            return None

        threshold = self._safe_threshold_seconds()
        idle_sec = self._safe_idle_seconds()

        if idle_sec >= threshold:
            self._in_long_idle = True
            self._active_idle_peak = max(self._active_idle_peak, idle_sec)
            return None

        if self._in_long_idle and idle_sec < 2.0:
            away = int(round(self._active_idle_peak))
            if max_seconds is not None:
                away = min(away, max(1, int(max_seconds)))
            away = max(1, away)
            self.clear_idle_streak()
            return {"kind": "mid_round", "idle_seconds": away}

        return None

    def check_on_focus_zero(
        self, elapsed_seconds: int
    ) -> Optional[Dict[str, Any]]:
        """Check at focus completion; returns {'kind': 'at_finish', 'idle_seconds': int} if away."""
        if not self._enabled_getter() or self._offline_exempt:
            return None

        threshold = self._safe_threshold_seconds()
        idle_sec = self._safe_idle_seconds()
        effective = max(
            idle_sec, self._active_idle_peak if self._in_long_idle else 0.0
        )
        if effective >= threshold:
            away = min(int(round(effective)), max(1, int(elapsed_seconds)))
            self.clear_idle_streak()
            return {"kind": "at_finish", "idle_seconds": max(1, away)}
        return None
