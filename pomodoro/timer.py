from __future__ import annotations

"""Event-driven Pomodoro timer synchronized with PomodoroService."""

from enum import Enum
from typing import Any, Callable, Dict, Optional

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from .core.idle_tracker import IdleFocusTracker, get_system_idle_seconds
from .core.pomodoro_service import STATE_PAUSED, PomodoroService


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
    idle_return_detected = pyqtSignal(int)  # idle seconds returned mid-round
    idle_finish_pending = pyqtSignal(int)   # idle seconds pending at 00:00

    def __init__(
        self,
        settings: Any,
        pomodoro_service: Optional[PomodoroService] = None,
        parent=None,
        idle_seconds_provider: Optional[Callable[[], float]] = None,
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
        self._awaiting_idle_confirm = False
        self._awaiting_idle_finish = False
        self._idle_tracker = IdleFocusTracker(
            enabled_getter=lambda: bool(self._settings.idle_check_enabled),
            threshold_seconds_getter=lambda: int(self._settings.idle_threshold_minutes) * 60,
            idle_seconds_provider=idle_seconds_provider or get_system_idle_seconds,
        )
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
        self._awaiting_idle_confirm = False
        self._awaiting_idle_finish = False
        self._idle_tracker.reset_round()
        self._start(Phase.FOCUS, dur * 60)
        return True

    def skip(self) -> None:
        if self._phase == Phase.IDLE:
            return
        self._finish_phase(self._phase)

    def toggle_pause(self) -> None:
        if self._phase == Phase.IDLE or self._awaiting_idle_confirm:
            return
        self._paused = not self._paused
        self._idle_tracker.clear_idle_streak()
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
        self._awaiting_idle_confirm = False
        self._awaiting_idle_finish = False
        self._idle_tracker.clear_idle_streak()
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
        self._awaiting_idle_confirm = False
        self._awaiting_idle_finish = False
        self._idle_tracker.reset_round()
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
        self._awaiting_idle_confirm = False
        self._awaiting_idle_finish = False
        self._idle_tracker.reset_round()
        self._round_index = 0
        self._current_task_id = None
        self.phase_changed.emit(self._phase)
        self.tick.emit(0)

    def resolve_idle_keep_focus(self) -> None:
        """Keep progress and exempt the rest of this round from idle prompts."""
        if self._phase != Phase.FOCUS:
            return
        self._idle_tracker.mark_offline_exempt()
        self._awaiting_idle_confirm = False
        self._awaiting_idle_finish = False
        self._paused = False
        self._timer.start()
        self.pause_changed.emit(False)

    def resolve_idle_rewind(self, rewind_seconds: int) -> None:
        """Rewind away seconds back into remaining focus time and resume immediately."""
        if self._phase != Phase.FOCUS:
            return
        total = max(1, self.current_phase_total_seconds())
        new_rem = min(total, max(1, self._remaining + max(1, int(rewind_seconds))))
        self._remaining = new_rem
        if self._service is not None:
            self._service.update_remaining(new_rem)
            if self._service.get_state().get("state") == STATE_PAUSED:
                self._service.resume_session()
        self._idle_tracker.clear_idle_streak()
        self._awaiting_idle_confirm = False
        self._awaiting_idle_finish = False
        self._paused = False
        self._timer.start()
        self.pause_changed.emit(False)
        self.tick.emit(self._remaining)

    def resolve_idle_complete_finish(self) -> None:
        """Complete a focus round that finished while away (bell already played)."""
        if self._phase != Phase.FOCUS:
            return
        self._idle_tracker.mark_offline_exempt()
        self._awaiting_idle_confirm = False
        self._awaiting_idle_finish = False
        self._paused = False
        self._finish_phase(Phase.FOCUS, emit_finished_signal=False)

    def resolve_idle_abort_finish(self) -> None:
        """Abort a pending finished round without counting a completed pomodoro."""
        if self._phase != Phase.FOCUS:
            return
        self._awaiting_idle_confirm = False
        self._awaiting_idle_finish = False
        self.abort_focus("interrupted", note="离席后结束本轮")

    def _start(self, phase: Phase, seconds: int) -> None:
        self._timer.stop()
        self._phase = phase
        self._remaining = seconds
        self._paused = False
        self._timer.start()
        self.phase_changed.emit(phase)
        self.tick.emit(seconds)

    def _on_tick(self) -> None:
        if self._paused or self._awaiting_idle_confirm:
            return
        self._remaining -= 1
        if self._phase == Phase.FOCUS and self._service is not None:
            self._service.update_remaining(self._remaining)
        if self._remaining <= 0:
            if self._phase == Phase.FOCUS:
                pending = self._idle_tracker.check_on_focus_zero(
                    self.current_phase_total_seconds()
                )
                if pending is not None:
                    self._timer.stop()
                    self._remaining = 0
                    self._paused = True
                    self._awaiting_idle_confirm = True
                    self._awaiting_idle_finish = True
                    self.tick.emit(0)
                    self.pause_changed.emit(True)
                    self.phase_finished.emit(Phase.FOCUS)
                    self.idle_finish_pending.emit(int(pending["idle_seconds"]))
                    return
            self._finish_phase(self._phase)
        else:
            self.tick.emit(self._remaining)
            if self._phase == Phase.FOCUS:
                elapsed = max(
                    1, self.current_phase_total_seconds() - self._remaining
                )
                ev = self._idle_tracker.poll_running(True, max_seconds=elapsed)
                if ev is not None:
                    self._timer.stop()
                    self._paused = True
                    self._awaiting_idle_confirm = True
                    self.pause_changed.emit(True)
                    self.idle_return_detected.emit(int(ev["idle_seconds"]))

    def _finish_phase(
        self, phase: Phase, emit_finished_signal: bool = True
    ) -> None:
        self._timer.stop()
        if phase == Phase.FOCUS:
            record: Optional[Dict[str, Any]] = None
            if self._service is not None:
                record = self._service.complete_session()
            if emit_finished_signal:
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
            if emit_finished_signal:
                self.phase_finished.emit(phase)
            self._phase = Phase.IDLE
            self._remaining = 0
            self._paused = False
            self._current_task_id = None
            self.phase_changed.emit(self._phase)
            self.tick.emit(0)
