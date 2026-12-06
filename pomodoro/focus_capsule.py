from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import QPoint, QRect, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QContextMenuEvent, QKeySequence, QMouseEvent, QShortcut
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QVBoxLayout, QWidget


class FocusCapsuleWindow(QWidget):
    """Compact always-on-top floating pill for unobtrusive focus tracking."""

    restore_requested = pyqtSignal()
    toggle_pause_requested = pyqtSignal()
    toggle_pin_requested = pyqtSignal()
    abort_requested = pyqtSignal()
    skip_break_requested = pyqtSignal()
    position_changed = pyqtSignal(int, int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._is_pinned: bool = False
        self._is_paused: bool = False
        self._phase: str = "focus"
        self._drag_offset: Optional[QPoint] = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(164, 46)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self._card = QFrame(self)
        self._card.setObjectName("focusCapsule")
        card_layout = QHBoxLayout(self._card)
        card_layout.setContentsMargins(14, 6, 14, 6)
        card_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._label = QLabel("🍅 25:00", self._card)
        self._label.setObjectName("focusCapsuleText")
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self._label)
        root.addWidget(self._card)

        self._shortcut_restore = QShortcut(QKeySequence("Ctrl+M"), self)
        self._shortcut_restore.activated.connect(self.restore_requested.emit)
        self._shortcut_pin = QShortcut(QKeySequence("Ctrl+T"), self)
        self._shortcut_pin.activated.connect(self.toggle_pin_requested.emit)

    def update_display(
        self,
        time_text: str,
        paused: bool,
        task_title: str = "",
        phase: str = "focus",
    ) -> None:
        self._is_paused = paused
        self._phase = phase
        if paused:
            prefix = "⏸"
        elif phase == "short_break":
            prefix = "☕"
        elif phase == "long_break":
            prefix = "🌿"
        else:
            prefix = "🍅"
        self._label.setText(f"{prefix} {time_text}")
        if phase == "short_break":
            self.setToolTip("短休息 · 双击恢复小窗 · 右键更多操作")
        elif phase == "long_break":
            self.setToolTip("长休息 · 双击恢复小窗 · 右键更多操作")
        else:
            title = task_title.strip() or "自由专注"
            self.setToolTip(f"{title}\n双击恢复小窗 · 右键更多操作")

    def set_always_on_top(self, enabled: bool) -> None:
        self._is_pinned = bool(enabled)
        current = bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        if current == self._is_pinned:
            return
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self._is_pinned)
        if was_visible:
            self.show()

    def move_safely(self, pos_xy: Optional[List[int]]) -> None:
        screens = QApplication.screens()
        if pos_xy and isinstance(pos_xy, (list, tuple)) and len(pos_xy) == 2:
            try:
                x, y = int(pos_xy[0]), int(pos_xy[1])
                candidate = QRect(x, y, self.width(), self.height())
                for screen in screens:
                    avail = screen.availableGeometry()
                    if avail.intersects(candidate):
                        clamped_x = max(avail.left(), min(x, avail.right() - self.width() + 1))
                        clamped_y = max(avail.top(), min(y, avail.bottom() - self.height() + 1))
                        self.move(clamped_x, clamped_y)
                        return
            except (TypeError, ValueError):
                pass

        primary = QApplication.primaryScreen()
        if primary is not None:
            avail = primary.availableGeometry()
            default_x = max(avail.left(), avail.right() - self.width() - 24)
            default_y = avail.top() + 24
            self.move(default_x, default_y)
        else:
            self.move(24, 24)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._drag_offset is not None:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag_offset is not None:
            self._drag_offset = None
            self.position_changed.emit(self.x(), self.y())
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            self.restore_requested.emit()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        menu = QMenu(self)
        if self._phase in ("short_break", "long_break"):
            pin_act = QAction("置顶显示 (Ctrl+T)", menu)
            pin_act.setCheckable(True)
            pin_act.setChecked(self._is_pinned)
            pin_act.triggered.connect(self.toggle_pin_requested.emit)
            menu.addAction(pin_act)

            restore_act = QAction("恢复小窗 (Ctrl+M)", menu)
            restore_act.triggered.connect(self.restore_requested.emit)
            menu.addAction(restore_act)

            menu.addSeparator()

            skip_act = QAction("跳过休息", menu)
            skip_act.triggered.connect(self.skip_break_requested.emit)
            menu.addAction(skip_act)
            menu.exec(event.globalPos())
            return

        pause_text = "继续专注" if self._is_paused else "暂停"
        pause_act = QAction(pause_text, menu)
        pause_act.triggered.connect(self.toggle_pause_requested.emit)
        menu.addAction(pause_act)

        pin_act = QAction("置顶显示 (Ctrl+T)", menu)
        pin_act.setCheckable(True)
        pin_act.setChecked(self._is_pinned)
        pin_act.triggered.connect(self.toggle_pin_requested.emit)
        menu.addAction(pin_act)

        menu.addSeparator()

        restore_act = QAction("恢复小窗 (Ctrl+M)", menu)
        restore_act.triggered.connect(self.restore_requested.emit)
        menu.addAction(restore_act)

        abort_act = QAction("不继续...", menu)
        abort_act.triggered.connect(self.abort_requested.emit)
        menu.addAction(abort_act)

        menu.exec(event.globalPos())
