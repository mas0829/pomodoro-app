from __future__ import annotations

import threading
import uuid
from typing import Dict

from PyQt6.QtCore import QThread, pyqtSignal

from .engine import AgentEngine


class AgentWorker(QThread):
    """Background QThread executing a single AgentEngine turn without blocking UI."""

    thinking_delta = pyqtSignal(str)
    text_delta = pyqtSignal(str)
    tool_status = pyqtSignal(str)
    tool_receipt = pyqtSignal(str)
    data_changed = pyqtSignal()
    start_pomodoro_requested = pyqtSignal(int, int)
    confirm_requested = pyqtSignal(str, str)
    finished_ok = pyqtSignal()
    error_occurred = pyqtSignal(str)

    def __init__(
        self,
        engine: AgentEngine,
        user_text: str,
        use_reasoner: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._engine = engine
        self._user_text = user_text
        self._use_reasoner = use_reasoner

        self._confirm_lock = threading.Lock()
        self._confirm_events: Dict[str, threading.Event] = {}
        self._confirm_results: Dict[str, bool] = {}

    def request_confirm(self, description: str, timeout: float = 60.0) -> bool:
        """Called inside worker thread; blocks until UI calls resolve_confirm."""
        confirm_id = uuid.uuid4().hex
        event = threading.Event()
        with self._confirm_lock:
            self._confirm_events[confirm_id] = event
            self._confirm_results[confirm_id] = False

        self.confirm_requested.emit(confirm_id, description)
        signaled = event.wait(timeout=timeout)
        with self._confirm_lock:
            self._confirm_events.pop(confirm_id, None)
            accepted = self._confirm_results.pop(confirm_id, False)
        return bool(signaled and accepted)

    def resolve_confirm(self, confirm_id: str, accepted: bool) -> None:
        """Called on Qt main thread after user clicks Yes/No in QMessageBox."""
        with self._confirm_lock:
            if confirm_id in self._confirm_results:
                self._confirm_results[confirm_id] = bool(accepted)
            event = self._confirm_events.get(confirm_id)
            if event is not None:
                event.set()

    def run(self) -> None:
        try:
            self._engine.run_turn(
                user_text=self._user_text,
                use_reasoner=self._use_reasoner,
                on_thinking=self.thinking_delta.emit,
                on_text=self.text_delta.emit,
                on_tool_status=self.tool_status.emit,
                on_tool_done=self.tool_receipt.emit,
            )
            self.finished_ok.emit()
        except Exception as exc:
            self.error_occurred.emit(str(exc))
