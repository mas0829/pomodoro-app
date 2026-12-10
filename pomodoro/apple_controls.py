from __future__ import annotations

"""Apple-minimalist custom Qt widgets replacing native Windows spinboxes/checkboxes/pickers."""

from typing import Any, Callable, List, Optional, Tuple

from PyQt6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QVariantAnimation,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QPainter, QPalette, QPen
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QListWidget,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


class AppleToggleSwitch(QAbstractButton):
    """Smooth macOS-style sliding capsule toggle switch (40x22px)."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        on_color: str = "#5E7D6A",
        off_color: str = "#D1D1D6",
    ) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(40, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._on_color = QColor(on_color)
        self._off_color = QColor(off_color)
        self._progress = 0.0

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._anim.valueChanged.connect(self._on_anim_step)

    def set_colors(self, on_color: str, off_color: str) -> None:
        self._on_color = QColor(on_color)
        self._off_color = QColor(off_color)
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(40, 22)

    def setChecked(self, checked: bool) -> None:
        target = 1.0 if checked else 0.0
        was_checked = self.isChecked()
        super().setChecked(checked)
        if was_checked == bool(checked) and abs(self._progress - target) < 0.01:
            return
        if not self.isVisible():
            self._anim.stop()
            self._progress = target
            self.update()
        else:
            self._animate_to(target)

    def nextCheckState(self) -> None:
        super().nextCheckState()
        self._animate_to(1.0 if self.isChecked() else 0.0)

    def _animate_to(self, target: float) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._progress)
        self._anim.setEndValue(target)
        self._anim.start()

    def _on_anim_step(self, value: Any) -> None:
        self._progress = float(value)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            painter.setOpacity(0.45)

        t = max(0.0, min(1.0, self._progress))
        r = int(self._off_color.red() + (self._on_color.red() - self._off_color.red()) * t)
        g = int(self._off_color.green() + (self._on_color.green() - self._off_color.green()) * t)
        b = int(self._off_color.blue() + (self._on_color.blue() - self._off_color.blue()) * t)

        track_rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(r, g, b))
        painter.drawRoundedRect(track_rect, 10.5, 10.5)

        knob_d = 18.0
        margin = 2.0
        knob_x = margin + t * (self.width() - knob_d - margin * 2.0)
        knob_rect = QRectF(knob_x, margin, knob_d, knob_d)

        painter.setPen(QPen(QColor(0, 0, 0, 22), 0.75))
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(knob_rect)
        painter.end()


class AppleStepper(QFrame):
    """Minimal pill stepper (- value +) replacing native SpinBox arrows."""

    valueChanged = pyqtSignal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("appleStepper")
        self._min = 0
        self._max = 100
        self._step = 1
        self._value = 0
        self._suffix = ""

        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 2, 3, 2)
        lay.setSpacing(2)

        self._minus_btn = QPushButton("−", self)
        self._minus_btn.setObjectName("appleStepperBtn")
        self._minus_btn.setFixedSize(26, 24)
        self._minus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._minus_btn.clicked.connect(lambda: self._nudge(-self._step))
        lay.addWidget(self._minus_btn)

        self._value_label = QLabel("0", self)
        self._value_label.setObjectName("appleStepperValue")
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._value_label.setMinimumWidth(64)
        lay.addWidget(self._value_label)

        self._plus_btn = QPushButton("+", self)
        self._plus_btn.setObjectName("appleStepperBtn")
        self._plus_btn.setFixedSize(26, 24)
        self._plus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._plus_btn.clicked.connect(lambda: self._nudge(self._step))
        lay.addWidget(self._plus_btn)

        self._refresh_display()

    def setRange(self, minimum: int, maximum: int) -> None:
        self._min = int(minimum)
        self._max = max(self._min, int(maximum))
        self.setValue(self._value)

    def setSingleStep(self, step: int) -> None:
        self._step = max(1, int(step))

    def setSuffix(self, suffix: str) -> None:
        self._suffix = str(suffix or "")
        self._refresh_display()

    def value(self) -> int:
        return self._value

    def setValue(self, val: int) -> None:
        clamped = max(self._min, min(self._max, int(val)))
        changed = clamped != self._value
        self._value = clamped
        self._refresh_display()
        if changed:
            self.valueChanged.emit(self._value)

    def _nudge(self, delta: int) -> None:
        self.setValue(self._value + delta)

    def _refresh_display(self) -> None:
        self._value_label.setText(f"{self._value}{self._suffix}")
        self._minus_btn.setEnabled(self.isEnabled() and self._value > self._min)
        self._plus_btn.setEnabled(self.isEnabled() and self._value < self._max)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        self._refresh_display()


class AppleSegmentedPills(QFrame):
    """Single-row macOS segmented pill bar with exclusive selection."""

    selection_changed = pyqtSignal(object)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("appleSegTrack")
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(3, 3, 3, 3)
        self._layout.setSpacing(2)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._options: List[Tuple[QPushButton, Any]] = []

    def add_option(self, label: str, data: Any) -> QPushButton:
        btn = QPushButton(label, self)
        btn.setObjectName("appleSegBtn")
        btn.setCheckable(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda _c=False, d=data: self.selection_changed.emit(d))
        self._group.addButton(btn)
        self._layout.addWidget(btn)
        self._options.append((btn, data))
        return btn

    def set_current_data(self, data: Any) -> bool:
        for btn, opt_data in self._options:
            if opt_data == data:
                btn.setChecked(True)
                return True
        return False

    def current_data(self) -> Any:
        for btn, opt_data in self._options:
            if btn.isChecked():
                return opt_data
        return None


class AppleFlowLayout(QLayout):
    """Responsive wrapping flow layout for compact time-slot chips."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        margin: int = 0,
        h_spacing: int = 8,
        v_spacing: int = 8,
    ) -> None:
        super().__init__(parent)
        self._items: List[QLayoutItem] = []
        self._h_space = h_spacing
        self._v_space = v_spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def __del__(self) -> None:
        while self._items:
            self.takeAt(0)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> Optional[QLayoutItem]:
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> Optional[QLayoutItem]:
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        left, top, right, bottom = self.getContentsMargins()
        size += QSize(left + right, top + bottom)
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        left, top, right, bottom = self.getContentsMargins()
        effective = rect.adjusted(left, top, -right, -bottom)
        x = effective.x()
        y = effective.y()
        line_height = 0

        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h_space
            if next_x - self._h_space > effective.right() and line_height > 0:
                x = effective.x()
                y = y + line_height + self._v_space
                next_x = x + hint.width() + self._h_space
                line_height = 0

            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))

            x = next_x
            line_height = max(line_height, hint.height())

        return y + line_height - rect.y() + bottom


class _TimePickerPopup(QFrame):
    """Lightweight two-column Apple-style HH:MM popup (hours + 5-min steps)."""

    time_picked = pyqtSignal(str)

    def __init__(
        self,
        initial_hhmm: str = "09:00",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("focusReminderRoot")
        self.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        card = QFrame(self)
        card.setObjectName("appleTimePopup")
        card.setFixedWidth(212)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(2, 0, 2, 0)
        title = QLabel("选择时间", card)
        title.setObjectName("appleTimePopupTitle")
        header.addWidget(title)
        header.addStretch(1)

        self._preview_label = QLabel("09:00", card)
        self._preview_label.setObjectName("appleTimePopupPreview")
        header.addWidget(self._preview_label)
        lay.addLayout(header)

        cols = QHBoxLayout()
        cols.setSpacing(6)

        self._hour_list = QListWidget(card)
        self._hour_list.setObjectName("appleTimeColumn")
        self._hour_list.setFixedHeight(176)
        self._hour_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for h in range(24):
            self._hour_list.addItem(f"{h:02d}")

        colon = QLabel(":", card)
        colon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        colon.setStyleSheet("font-weight: 600; background: transparent;")

        self._min_list = QListWidget(card)
        self._min_list.setObjectName("appleTimeColumn")
        self._min_list.setFixedHeight(176)
        self._min_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        cols.addWidget(self._hour_list, stretch=1)
        cols.addWidget(colon)
        cols.addWidget(self._min_list, stretch=1)
        lay.addLayout(cols)

        confirm_btn = QPushButton("确定", card)
        confirm_btn.setObjectName("appleTimeConfirmBtn")
        confirm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        confirm_btn.clicked.connect(self._confirm)
        lay.addWidget(confirm_btn)

        root.addWidget(card)

        self._hour_list.currentTextChanged.connect(self._sync_preview)
        self._min_list.currentTextChanged.connect(self._sync_preview)
        self._min_list.itemDoubleClicked.connect(lambda _it: self._confirm())

        self.set_initial_time(initial_hhmm)

    def set_initial_time(self, hhmm: str) -> None:
        h_str, m_str = self._split_hhmm(hhmm)
        minute_values = list(range(0, 60, 5))
        cur_m = int(m_str)
        if cur_m not in minute_values:
            minute_values.append(cur_m)
            minute_values.sort()

        self._min_list.blockSignals(True)
        self._min_list.clear()
        for m in minute_values:
            self._min_list.addItem(f"{m:02d}")
        self._min_list.blockSignals(False)

        self._hour_list.blockSignals(True)
        h_idx = int(h_str)
        if 0 <= h_idx < self._hour_list.count():
            self._hour_list.setCurrentRow(h_idx)
            self._hour_list.scrollToItem(self._hour_list.item(h_idx))
        self._hour_list.blockSignals(False)

        self._min_list.blockSignals(True)
        m_idx = minute_values.index(cur_m)
        self._min_list.setCurrentRow(m_idx)
        self._min_list.scrollToItem(self._min_list.item(m_idx))
        self._min_list.blockSignals(False)

        self._sync_preview()

    @staticmethod
    def _split_hhmm(hhmm: str) -> Tuple[str, str]:
        parts = (hhmm or "09:00").strip().split(":")
        try:
            h = max(0, min(23, int(parts[0])))
            m = max(0, min(59, int(parts[1])))
            return f"{h:02d}", f"{m:02d}"
        except (IndexError, ValueError):
            return "09", "00"

    def current_hhmm(self) -> str:
        h_item = self._hour_list.currentItem()
        m_item = self._min_list.currentItem()
        h_txt = h_item.text() if h_item else "09"
        m_txt = m_item.text() if m_item else "00"
        return f"{h_txt}:{m_txt}"

    def _sync_preview(self) -> None:
        self._preview_label.setText(self.current_hhmm())

    def _confirm(self) -> None:
        val = self.current_hhmm()
        self.close()
        self.time_picked.emit(val)


def open_time_picker_popup(
    anchor: QWidget,
    initial_hhmm: str,
    on_selected: Callable[[str], None],
    parent: Optional[QWidget] = None,
) -> _TimePickerPopup:
    """Show the clean Apple time-picker popup anchored to a widget."""
    popup = _TimePickerPopup(initial_hhmm=initial_hhmm, parent=parent or anchor)
    popup.time_picked.connect(on_selected)
    popup.adjustSize()

    global_pos = anchor.mapToGlobal(QPoint(0, anchor.height() + 4))
    screen = QApplication.screenAt(global_pos) or QApplication.primaryScreen()
    if screen is not None:
        avail = screen.availableGeometry()
        x = max(avail.left() + 8, min(global_pos.x(), avail.right() - popup.width() - 8))
        y = global_pos.y()
        if y + popup.height() > avail.bottom() - 8:
            y = max(avail.top() + 8, anchor.mapToGlobal(QPoint(0, -popup.height() - 4)).y())
        popup.move(x, y)
    else:
        popup.move(global_pos)
    popup.show()
    return popup


class AppleTimePickerButton(QPushButton):
    """Compact rounded HH:MM capsule button opening _TimePickerPopup."""

    time_changed = pyqtSignal(str)

    def __init__(
        self,
        initial_hhmm: str = "09:00",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("appleTimeBtn")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._hhmm = "09:00"
        self._active_popup: Optional[_TimePickerPopup] = None
        self.set_time_str(initial_hhmm, emit_signal=False)
        self.clicked.connect(self._open_popup)

    def time_str(self) -> str:
        return self._hhmm

    def set_time_str(self, hhmm: str, emit_signal: bool = False) -> None:
        h_str, m_str = _TimePickerPopup._split_hhmm(hhmm)
        norm = f"{h_str}:{m_str}"
        changed = norm != self._hhmm
        self._hhmm = norm
        self.setText(norm)
        if emit_signal and changed:
            self.time_changed.emit(self._hhmm)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = self.palette().color(QPalette.ColorRole.ButtonText)
        color.setAlphaF(0.68 if self.isEnabled() else 0.35)
        painter.setPen(
            QPen(
                color,
                1.35,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        cx = self.width() - 13.5
        cy = self.height() / 2.0 + 0.5
        painter.drawLine(QPointF(cx - 3.2, cy - 1.6), QPointF(cx, cy + 1.6))
        painter.drawLine(QPointF(cx, cy + 1.6), QPointF(cx + 3.2, cy - 1.6))
        painter.end()

    def _open_popup(self) -> None:
        self._active_popup = open_time_picker_popup(
            self,
            self._hhmm,
            lambda val: self.set_time_str(val, emit_signal=True),
            parent=self,
        )
