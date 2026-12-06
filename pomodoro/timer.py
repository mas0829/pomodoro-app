from __future__ import annotations

"""Event-driven Pomodoro timer synchronized with PomodoroService."""

from enum import Enum
from typing import Any, Dict, Optional

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from .core.pomodoro_service import PomodoroService


class Phase(Enum):
    IDLE = "idle"
    FOCUS = "focus"
    SHORT_BREAK = "short_break"
    LONG_BREAK = "long_break"


class TimerEngine(QObject):
    tick = pyqtSignal(int)              # remaining seconds
    phase_changed = pyqtSignal(object)  # Phase
    pause_changed = pyqtSignal(bool)    # True when paused
    phase_finished = pyqtSignal(object) # completed Phase
    focus_completed = pyqtSignal(dict)  # persisted pomodoro_log record
    focus_aborted = pyqtSignal(dict)    # persisted pomodoro_log record

    def __init__(
        self,
        settings: Any,
        pomodoro_service: Optional[PomodoroService] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._service = pomodoro_service
        self._phase = Phase.IDLE
        self._remaining = 0
        self._paused = False
        self._round_index = 0
        self._current_task_id: Optional[int] = None
        self._current_planned_minutes: int = int(settings.focus_minutes)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_tick)

    @property
    def phase(self) -> Phase:
        return self._phase

    @property
    def remaining(self) -> int:
        return self._remaining

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def round_index(self) -> int:
        return self._round_index

    @property
    def current_task_id(self) -> Optional[int]:
        return self._current_task_id

    @property
    def current_planned_minutes(self) -> int:
        return self._current_planned_minutes

    def current_phase_total_seconds(self) -> int:
        if self._phase == Phase.FOCUS:
            return self._current_planned_minutes * 60
        if self._phase == Phase.SHORT_BREAK:
            return int(self._settings.break_minutes) * 60
        if self._phase == Phase.LONG_BREAK:
            return int(self._settings.long_break_minutes) * 60
        return 0

    def start_focus(
        self, task_id: Optional[int] = None, minutes: Optional[int] = None
    ) -> bool:
        dur = int(minutes if minutes is not None else self._settings.focus_minutes)
        if self._service is not None:
            try:
                self._service.start_session(task_id=task_id, planned_minutes=dur)
            except RuntimeError:
                return False

        self._current_task_id = task_id
        self._current_planned_minutes = dur
        self._round_index += 1
        self._start(Phase.FOCUS, dur * 60)
        return True

    def skip(self) -> None:
        if self._phase == Phase.IDLE:
            return
        self._finish_phase(self._phase)

    def toggle_pause(self) -> None:
        if self._phase == Phase.IDLE:
            return
        self._paused = not self._paused
        if self._phase == Phase.FOCUS and self._service is not None:
            if self._paused:
                self._service.pause_session()
            else:
                self._service.resume_session()
        if not self._paused:
            self._timer.start()
        self.pause_changed.emit(self._paused)

    def shorten_focus(self, new_minutes: int) -> bool:
        """Lower remaining focus minutes to rescue the current pomodoro."""
        if self._phase != Phase.FOCUS or int(new_minutes) < 1:
            return False
        self._timer.stop()
        if self._service is not None:
            self._service.update_remaining(self._remaining)
            self._service.shorten_session(int(new_minutes))
        self._current_planned_minutes = int(new_minutes)
        self._remaining = int(new_minutes) * 60
        self._paused = False
        self._timer.start()
        self.pause_changed.emit(False)
        self.tick.emit(self._remaining)
        return True

    def abort_focus(
        self, abort_reason: str, note: str = ""
    ) -> Optional[Dict[str, Any]]:
        if self._phase != Phase.FOCUS:
            return None
        self._timer.stop()
        record: Optional[Dict[str, Any]] = None
        if self._service is not None:
            self._service.update_remaining(self._remaining)
            record = self._service.abort_session(abort_reason, note=note)
        self._phase = Phase.IDLE
        self._remaining = 0
        self._paused = False
        self._current_task_id = None
        self.phase_changed.emit(self._phase)
        self.tick.emit(0)
        if record is not None:
            self.focus_aborted.emit(record)
        return record

    def reset(self) -> None:
        self._timer.stop()
        if self._service is not None:
            self._service.reset_to_idle()
        self._phase = Phase.IDLE
        self._remaining = 0
        self._paused = False
        self._round_index = 0
        self._current_task_id = None
        self.phase_changed.emit(self._phase)
        self.tick.emit(0)

    def _start(self, phase: Phase, seconds: int) -> None:
        self._timer.stop()
        self._phase = phase
        self._remaining = seconds
        self._paused = False
        self._timer.start()
        self.phase_changed.emit(phase)
        self.tick.emit(seconds)

    def _on_tick(self) -> None:
        if self._paused:
            return
        self._remaining -= 1
        if self._phase == Phase.FOCUS and self._service is not None:
            self._service.update_remaining(self._remaining)
        if self._remaining <= 0:
            self._finish_phase(self._phase)
        else:
            self.tick.emit(self._remaining)

    def _finish_phase(self, phase: Phase) -> None:
        self._timer.stop()
        if phase == Phase.FOCUS:
            record: Optional[Dict[str, Any]] = None
            if self._service is not None:
                record = self._service.complete_session()
            self.phase_finished.emit(phase)
            if record is not None:
                self.focus_completed.emit(record)
            if self._round_index % int(self._settings.rounds_per_long_break) == 0:
                self._start(
                    Phase.LONG_BREAK, int(self._settings.long_break_minutes) * 60
                )
            else:
                self._start(
                    Phase.SHORT_BREAK, int(self._settings.break_minutes) * 60
                )
        else:
            self.phase_finished.emit(phase)
            self._phase = Phase.IDLE
            self._remaining = 0
            self._paused = False
            self._current_task_id = None
            self.phase_changed.emit(self._phase)
            self.tick.emit(0)
