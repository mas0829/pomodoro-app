from __future__ import annotations

"""Non-intrusive bottom-right floating reminder card to nudge starting a pomodoro."""

from typing import Optional

from PyQt6.QtCore import QEvent, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class StartFocusReminderCard(QWidget):
    """Lightweight always-on-top bottom-right nudge card that never steals focus."""

    start_focus_requested = pyqtSignal()
    snooze_requested = pyqtSignal(int)
    pause_today_requested = pyqtSignal()
    dismissed = pyqtSignal()

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        auto_hide_ms: int = 30_000,
    ) -> None:
        super().__init__(parent)
        self._auto_hide_ms = max(0, int(auto_hide_ms))
        self._remaining_hide_ms = self._auto_hide_ms
        self._is_preview = False

        self.setObjectName("focusReminderRoot")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedWidth(332)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self._card = QFrame(self)
        self._card.setObjectName("focusReminderCard")
        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(16, 14, 14, 14)
        card_layout.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        self._title_label = QLabel("已经忙了 1 小时，来一轮专注吧 🍅", self._card)
        self._title_label.setObjectName("focusReminderTitle")
        self._title_label.setWordWrap(True)
        header.addWidget(self._title_label, stretch=1)

        self._close_btn = QPushButton("×", self._card)
        self._close_btn.setObjectName("focusReminderCloseBtn")
        self._close_btn.setFixedSize(22, 22)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setToolTip("关闭")
        self._close_btn.clicked.connect(self._on_close_clicked)
        header.addWidget(self._close_btn, alignment=Qt.AlignmentFlag.AlignTop)
        card_layout.addLayout(header)

        self._subtitle_label = QLabel("准备专注 · 自由专注（25 分钟）", self._card)
        self._subtitle_label.setObjectName("focusReminderSubtitle")
        self._subtitle_label.setWordWrap(True)
        card_layout.addWidget(self._subtitle_label)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 4, 0, 0)
        actions.setSpacing(8)

        self._start_btn = QPushButton("开始专注", self._card)
        self._start_btn.setObjectName("focusReminderPrimaryBtn")
        self._start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._start_btn.clicked.connect(self._on_start_clicked)
        actions.addWidget(self._start_btn)

        self._snooze_btn = QPushButton("稍后 15 分钟", self._card)
        self._snooze_btn.setObjectName("focusReminderSecondaryBtn")
        self._snooze_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._snooze_btn.clicked.connect(self._on_snooze_clicked)
        actions.addWidget(self._snooze_btn)

        actions.addStretch(1)

        self._pause_today_btn = QPushButton("今日暂停", self._card)
        self._pause_today_btn.setObjectName("focusReminderGhostBtn")
        self._pause_today_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pause_today_btn.clicked.connect(self._on_pause_today_clicked)
        actions.addWidget(self._pause_today_btn)

        card_layout.addLayout(actions)
        root.addWidget(self._card)

        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self._on_auto_hide)

    @property
    def is_preview(self) -> bool:
        return self._is_preview

    def show_reminder(
        self,
        headline: str,
        task_title: str = "",
        focus_minutes: int = 25,
        preview: bool = False,
    ) -> None:
        self._is_preview = bool(preview)
        self._title_label.setText((headline or "").strip() or "来一轮专注吧 🍅")
        clean_task = (task_title or "").strip() or "自由专注"
        if len(clean_task) > 22:
            clean_task = clean_task[:21] + "…"
        mins = max(1, int(focus_minutes))
        preview_suffix = " · 预览模式" if self._is_preview else ""
        self._subtitle_label.setText(
            f"准备专注 · {clean_task}（{mins} 分钟）{preview_suffix}"
        )

        self.adjustSize()
        self._position_bottom_right()
        self.show()
        self.raise_()

        self._auto_hide_timer.stop()
        self._remaining_hide_ms = self._auto_hide_ms
        if self._auto_hide_ms > 0:
            self._auto_hide_timer.start(self._auto_hide_ms)

    def dismiss_silently(self) -> None:
        self._auto_hide_timer.stop()
        self._is_preview = False
        if self.isVisible():
            self.hide()

    def _position_bottom_right(self) -> None:
        primary = QApplication.primaryScreen()
        if primary is not None:
            avail = primary.availableGeometry()
            x = max(avail.left() + 12, avail.right() - self.width() - 20)
            y = max(avail.top() + 12, avail.bottom() - self.height() - 20)
            self.move(x, y)
        else:
            self.move(24, 24)

    def enterEvent(self, event: QEvent) -> None:
        if self._auto_hide_timer.isActive():
            rem = self._auto_hide_timer.remainingTime()
            if rem > 0:
                floor_ms = 3000 if self._auto_hide_ms >= 3000 else max(80, self._auto_hide_ms // 2)
                self._remaining_hide_ms = max(floor_ms, rem)
            self._auto_hide_timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        if self.isVisible() and self._auto_hide_ms > 0 and not self._auto_hide_timer.isActive():
            resume_ms = self._remaining_hide_ms if self._remaining_hide_ms > 0 else self._auto_hide_ms
            self._auto_hide_timer.start(resume_ms)
        super().leaveEvent(event)

    def _on_auto_hide(self) -> None:
        self.hide()
        self.dismissed.emit()

    def _on_close_clicked(self) -> None:
        self._auto_hide_timer.stop()
        self.hide()
        self.dismissed.emit()

    def _on_start_clicked(self) -> None:
        self._auto_hide_timer.stop()
        self.hide()
        self.start_focus_requested.emit()

    def _on_snooze_clicked(self) -> None:
        self._auto_hide_timer.stop()
        self.hide()
        self.snooze_requested.emit(15)

    def _on_pause_today_clicked(self) -> None:
        self._auto_hide_timer.stop()
        self.hide()
        self.pause_today_requested.emit()
