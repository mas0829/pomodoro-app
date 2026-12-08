from __future__ import annotations

"""Modal editor for lightweight projects with 5-color Apple dot & Yinxiang/Tencent-Doc links."""

from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .core.project_service import PROJECT_COLORS, detect_link_source
from .icons import build_calendar_icon

_SOURCE_BADGE = {
    "yinxiang": "🐘 印象笔记",
    "tencent_doc": "📄 腾讯文档",
    "web": "🔗 网页文档",
}


class _LinkRow(QWidget):
    def __init__(
        self,
        title: str = "",
        url: str = "",
        on_remove=None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("transparentContainer")
        self._on_remove = on_remove

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)

        self._badge = QLabel(_SOURCE_BADGE[detect_link_source(url)])
        self._badge.setObjectName("statsPill")
        self._badge.setFixedWidth(92)
        self._badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self._badge)

        self.title_edit = QLineEdit(title)
        self.title_edit.setPlaceholderText("文档名称（可选）")
        self.title_edit.setMinimumWidth(115)
        row.addWidget(self.title_edit, stretch=1)

        self.url_edit = QLineEdit(url)
        self.url_edit.setPlaceholderText("粘贴印象笔记 / 腾讯文档链接…")
        self.url_edit.textChanged.connect(self._on_url_changed)
        row.addWidget(self.url_edit, stretch=2)

        del_btn = QPushButton("×")
        del_btn.setObjectName("rowDeleteBtn")
        del_btn.setToolTip("移除该文档链接")
        del_btn.clicked.connect(self._handle_remove)
        row.addWidget(del_btn)

    def _on_url_changed(self, text: str) -> None:
        src = detect_link_source(text)
        self._badge.setText(_SOURCE_BADGE[src])

    def _handle_remove(self) -> None:
        if self._on_remove is not None:
            self._on_remove(self)

    def payload(self) -> Optional[Dict[str, str]]:
        url = self.url_edit.text().strip()
        if not url:
            return None
        return {"title": self.title_edit.text().strip(), "url": url}


def build_month_grid(year: int, month: int) -> List[date]:
    """Return a 42-day (6x7, Monday-first) calendar grid covering year/month."""
    first_day = date(int(year), int(month), 1)
    start_day = first_day - timedelta(days=first_day.weekday())
    return [start_day + timedelta(days=offset) for offset in range(42)]


def _repolish_widget(widget: QWidget, object_name: str) -> None:
    if widget.objectName() != object_name:
        widget.setObjectName(object_name)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class _DateLineEdit(QLineEdit):
    """Line edit that opens the calendar picker when clicked while empty."""

    empty_clicked = pyqtSignal()

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        if (
            event.button() == Qt.MouseButton.LeftButton
            and not self.text().strip()
        ):
            self.empty_clicked.emit()


class _CalendarPopup(QWidget):
    """Compact Apple-minimalist pop-up Gregorian date picker."""

    date_selected = pyqtSignal(object)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        today = date.today()
        self._view_year = today.year
        self._view_month = today.month
        self._selected_date: Optional[date] = None
        self._grid_dates: List[date] = []
        self._day_buttons: List[QPushButton] = []
        self._month_buttons: List[QPushButton] = []
        self._mode = "days"

        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame(self)
        card.setObjectName("calendarPopupCard")
        card.setFixedWidth(292)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(14, 14, 14, 12)
        card_layout.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)
        hdr.setSpacing(4)

        self._title_btn = QPushButton("2026年12月")
        self._title_btn.setObjectName("calHeaderTitleBtn")
        self._title_btn.setFlat(True)
        self._title_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._title_btn.setToolTip("点击快速切换月份与年份")
        self._title_btn.clicked.connect(self._toggle_mode)
        hdr.addWidget(self._title_btn)
        hdr.addStretch()

        self._prev_btn = QPushButton("‹")
        self._prev_btn.setObjectName("calNavBtn")
        self._prev_btn.setFlat(True)
        self._prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._prev_btn.clicked.connect(self._on_prev_clicked)
        hdr.addWidget(self._prev_btn)

        self._next_btn = QPushButton("›")
        self._next_btn.setObjectName("calNavBtn")
        self._next_btn.setFlat(True)
        self._next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next_btn.clicked.connect(self._on_next_clicked)
        hdr.addWidget(self._next_btn)
        card_layout.addLayout(hdr)

        # Stacked body: Page 0 = Days, Page 1 = Months
        self._stack = QStackedWidget()

        days_page = QWidget()
        days_page.setObjectName("transparentContainer")
        days_vbox = QVBoxLayout(days_page)
        days_vbox.setContentsMargins(0, 0, 0, 0)
        days_vbox.setSpacing(4)

        wk_grid = QGridLayout()
        wk_grid.setContentsMargins(0, 0, 0, 0)
        wk_grid.setSpacing(4)
        for col, name in enumerate(("一", "二", "三", "四", "五", "六", "日")):
            lbl = QLabel(name)
            lbl.setObjectName("calWeekdayLabel")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setFixedSize(34, 20)
            wk_grid.addWidget(lbl, 0, col)
        days_vbox.addLayout(wk_grid)

        day_grid = QGridLayout()
        day_grid.setContentsMargins(0, 0, 0, 0)
        day_grid.setSpacing(4)
        for idx in range(42):
            btn = QPushButton()
            btn.setObjectName("calDayBtn")
            btn.setFixedSize(34, 34)
            btn.setFlat(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda checked=False, i=idx: self._on_day_clicked(i)
            )
            self._day_buttons.append(btn)
            day_grid.addWidget(btn, idx // 7, idx % 7)
        days_vbox.addLayout(day_grid)
        self._stack.addWidget(days_page)

        months_page = QWidget()
        months_page.setObjectName("transparentContainer")
        months_vbox = QVBoxLayout(months_page)
        months_vbox.setContentsMargins(0, 8, 0, 8)
        month_grid = QGridLayout()
        month_grid.setContentsMargins(0, 0, 0, 0)
        month_grid.setSpacing(8)
        for m in range(1, 13):
            m_btn = QPushButton(f"{m}月")
            m_btn.setObjectName("calMonthBtn")
            m_btn.setFlat(True)
            m_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            m_btn.clicked.connect(
                lambda checked=False, month_num=m: self._on_month_picked(month_num)
            )
            self._month_buttons.append(m_btn)
            month_grid.addWidget(m_btn, (m - 1) // 4, (m - 1) % 4)
        months_vbox.addLayout(month_grid)
        months_vbox.addStretch()
        self._stack.addWidget(months_page)

        card_layout.addWidget(self._stack)

        divider = QFrame()
        divider.setObjectName("calDivider")
        card_layout.addWidget(divider)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(6)

        self._today_btn = QPushButton("今天")
        self._today_btn.setObjectName("toolbarBtn")
        self._today_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._today_btn.clicked.connect(self._on_pick_today)
        footer.addWidget(self._today_btn)

        footer.addStretch()

        self._clear_btn = QPushButton("清除日期")
        self._clear_btn.setObjectName("toolbarBtn")
        self._clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._clear_btn.clicked.connect(self._on_clear_date)
        footer.addWidget(self._clear_btn)

        card_layout.addLayout(footer)
        outer.addWidget(card)
        self.adjustSize()

    def open_for(self, anchor: QWidget, selected: Optional[date]) -> None:
        self._selected_date = selected
        ref = selected if selected is not None else date.today()
        self._view_year = ref.year
        self._view_month = ref.month
        self._set_mode("days")
        self._refresh()
        self.adjustSize()

        anchor_pos = anchor.mapToGlobal(QPoint(0, anchor.height() + 4))
        x = anchor_pos.x() + anchor.width() - self.width()
        y = anchor_pos.y()

        screen = QApplication.screenAt(anchor_pos) or QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            if y + self.height() > avail.bottom():
                top_pos = anchor.mapToGlobal(QPoint(0, -self.height() - 4))
                y = max(avail.top() + 4, top_pos.y())
            x = max(avail.left() + 4, min(x, avail.right() - self.width() - 4))

        self.move(x, y)
        self.show()

    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        self._stack.setCurrentIndex(0 if mode == "days" else 1)

    def _toggle_mode(self) -> None:
        self._set_mode("months" if self._mode == "days" else "days")
        self._refresh()

    def _on_prev_clicked(self) -> None:
        if self._mode == "days":
            if self._view_month == 1:
                self._view_year -= 1
                self._view_month = 12
            else:
                self._view_month -= 1
        else:
            self._view_year -= 1
        self._refresh()

    def _on_next_clicked(self) -> None:
        if self._mode == "days":
            if self._view_month == 12:
                self._view_year += 1
                self._view_month = 1
            else:
                self._view_month += 1
        else:
            self._view_year += 1
        self._refresh()

    def _on_day_clicked(self, idx: int) -> None:
        if 0 <= idx < len(self._grid_dates):
            self.date_selected.emit(self._grid_dates[idx])
        self.close()

    def _on_month_picked(self, month_num: int) -> None:
        self._view_month = int(month_num)
        self._set_mode("days")
        self._refresh()

    def _on_pick_today(self) -> None:
        self.date_selected.emit(date.today())
        self.close()

    def _on_clear_date(self) -> None:
        self.date_selected.emit(None)
        self.close()

    def _refresh(self) -> None:
        if self._mode == "days":
            self._title_btn.setText(f"{self._view_year}年{self._view_month}月")
            self._title_btn.setToolTip("点击快速切换月份与年份")
            self._prev_btn.setToolTip("上个月")
            self._next_btn.setToolTip("下个月")
        else:
            self._title_btn.setText(f"{self._view_year}年")
            self._title_btn.setToolTip("点击返回日历")
            self._prev_btn.setToolTip("上一年")
            self._next_btn.setToolTip("下一年")

        self._grid_dates = build_month_grid(self._view_year, self._view_month)
        today = date.today()
        for btn, cell_date in zip(self._day_buttons, self._grid_dates):
            btn.setText(str(cell_date.day))
            if self._selected_date is not None and cell_date == self._selected_date:
                obj = "calDaySelected"
            elif cell_date == today:
                obj = "calDayToday"
            elif cell_date.month != self._view_month:
                obj = "calDayOtherMonth"
            else:
                obj = "calDayBtn"
            _repolish_widget(btn, obj)

        for idx, m_btn in enumerate(self._month_buttons, start=1):
            obj = "calMonthSelected" if idx == self._view_month else "calMonthBtn"
            _repolish_widget(m_btn, obj)


class ProjectDialog(QDialog):
    """Create or edit a project, its Apple color dot, target date, and external doc links."""

    def __init__(
        self, project: Optional[Dict[str, Any]] = None, parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent)
        self._project = project
        self._is_edit = project is not None
        self._link_rows: List[_LinkRow] = []

        self.setWindowTitle("编辑项目" if self._is_edit else "新建项目")
        self.setModal(True)
        self.setMinimumWidth(520)
        self._build_ui()
        self._load_values()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("例如：FSOPR 措施筛选系统")
        form.addRow("项目名称", self.name_edit)

        color_wrap = QWidget()
        color_wrap.setObjectName("transparentContainer")
        color_row = QHBoxLayout(color_wrap)
        color_row.setContentsMargins(0, 0, 0, 0)
        color_row.setSpacing(10)
        self._color_group = QButtonGroup(self)
        self._color_group.setExclusive(True)
        self._color_buttons: List[Tuple[str, QPushButton]] = []
        for idx, (hex_color, label) in enumerate(PROJECT_COLORS):
            btn = QPushButton()
            btn.setObjectName("colorDotBtn")
            btn.setCheckable(True)
            btn.setToolTip(label)
            btn.setFixedSize(26, 26)
            btn.setStyleSheet(
                f"QPushButton#colorDotBtn {{ background-color: {hex_color}; "
                "border-radius: 13px; border: 2px solid transparent; padding: 0px; }"
                "QPushButton#colorDotBtn:checked { border: 2px solid #1D1D1F; }"
            )
            self._color_group.addButton(btn, idx)
            self._color_buttons.append((hex_color, btn))
            color_row.addWidget(btn)
        color_row.addStretch()
        form.addRow("标记色点", color_wrap)

        date_wrap = QWidget()
        date_wrap.setObjectName("transparentContainer")
        date_row = QHBoxLayout(date_wrap)
        date_row.setContentsMargins(0, 0, 0, 0)
        date_row.setSpacing(6)

        self.target_date_edit = _DateLineEdit()
        self.target_date_edit.setPlaceholderText("可选，点击右侧日历或输入 YYYY-MM-DD")
        self.target_date_edit.empty_clicked.connect(self._open_calendar_popup)
        date_row.addWidget(self.target_date_edit, stretch=1)

        self.date_picker_btn = QPushButton()
        self.date_picker_btn.setObjectName("datePickerIconBtn")
        self.date_picker_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.date_picker_btn.setToolTip("打开日历选择目标日期")
        icon_color = self.palette().color(self.palette().ColorRole.Text).name()
        self.date_picker_btn.setIcon(build_calendar_icon(icon_color, 16))
        self.date_picker_btn.clicked.connect(self._open_calendar_popup)
        date_row.addWidget(self.date_picker_btn)

        self._calendar_popup = _CalendarPopup(self)
        self._calendar_popup.date_selected.connect(self._on_calendar_date_selected)

        form.addRow("目标日期", date_wrap)

        self.status_combo = QComboBox()
        self.status_combo.addItem("进行中", "active")
        self.status_combo.addItem("已暂停", "paused")
        self.status_combo.addItem("已归档", "archived")
        if self._is_edit:
            form.addRow("项目状态", self.status_combo)

        self.notes_edit = QLineEdit()
        self.notes_edit.setPlaceholderText("可选备注：一句话写清阶段目标…")
        form.addRow("项目备注", self.notes_edit)
        layout.addLayout(form)

        # Links section
        links_hdr = QHBoxLayout()
        hdr_lbl = QLabel("关联文档（自动识别 印象笔记 / 腾讯文档）")
        hdr_lbl.setObjectName("dateGroupHeader")
        links_hdr.addWidget(hdr_lbl)
        links_hdr.addStretch()

        add_link_btn = QPushButton("+ 添加文档链接")
        add_link_btn.setObjectName("applePillSelect")
        add_link_btn.clicked.connect(lambda: self._add_link_row())
        links_hdr.addWidget(add_link_btn)
        layout.addLayout(links_hdr)

        self._links_container = QWidget()
        self._links_container.setObjectName("transparentContainer")
        self._links_layout = QVBoxLayout(self._links_container)
        self._links_layout.setContentsMargins(0, 0, 0, 0)
        self._links_layout.setSpacing(6)
        layout.addWidget(self._links_container)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("primaryButton")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _add_link_row(self, title: str = "", url: str = "") -> None:
        row_widget = _LinkRow(title=title, url=url, on_remove=self._remove_link_row)
        self._link_rows.append(row_widget)
        self._links_layout.addWidget(row_widget)
        self.adjustSize()

    def _remove_link_row(self, row_widget: _LinkRow) -> None:
        if row_widget in self._link_rows:
            self._link_rows.remove(row_widget)
        self._links_layout.removeWidget(row_widget)
        row_widget.deleteLater()
        self.adjustSize()

    def _load_values(self) -> None:
        if self._project is None:
            self._color_buttons[0][1].setChecked(True)
            self._add_link_row()
            return

        self.name_edit.setText(str(self._project.get("name") or ""))
        target_color = str(self._project.get("color") or PROJECT_COLORS[0][0])
        matched = False
        for hex_color, btn in self._color_buttons:
            if hex_color.lower() == target_color.lower():
                btn.setChecked(True)
                matched = True
                break
        if not matched:
            self._color_buttons[0][1].setChecked(True)

        self.target_date_edit.setText(str(self._project.get("target_date") or ""))
        idx = self.status_combo.findData(self._project.get("status", "active"))
        if idx >= 0:
            self.status_combo.setCurrentIndex(idx)
        self.notes_edit.setText(str(self._project.get("notes") or ""))

        links = self._project.get("links") or []
        if links:
            for lk in links:
                self._add_link_row(
                    title=str(lk.get("title") or ""),
                    url=str(lk.get("url") or ""),
                )
        else:
            self._add_link_row()

    def _open_calendar_popup(self) -> None:
        raw = self.target_date_edit.text().strip()
        selected: Optional[date] = None
        if raw:
            try:
                selected = date.fromisoformat(raw)
            except ValueError:
                selected = None
        self._calendar_popup.open_for(self.date_picker_btn, selected)

    def _on_calendar_date_selected(self, chosen: Optional[date]) -> None:
        self.target_date_edit.setText(chosen.isoformat() if chosen is not None else "")

    def _on_accept(self) -> None:
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, "提示", "请输入项目名称。")
            self.name_edit.setFocus()
            return
        tdate = self.target_date_edit.text().strip()
        if tdate:
            try:
                date.fromisoformat(tdate)
            except ValueError:
                QMessageBox.warning(self, "提示", "目标日期格式须为 YYYY-MM-DD。")
                self.target_date_edit.setFocus()
                return
        self.accept()

    def result_payload(self) -> Dict[str, Any]:
        selected_color = PROJECT_COLORS[0][0]
        for hex_color, btn in self._color_buttons:
            if btn.isChecked():
                selected_color = hex_color
                break

        links: List[Dict[str, str]] = []
        for row_w in self._link_rows:
            item = row_w.payload()
            if item is not None:
                links.append(item)

        payload: Dict[str, Any] = {
            "name": self.name_edit.text().strip(),
            "color": selected_color,
            "target_date": self.target_date_edit.text().strip() or None,
            "notes": self.notes_edit.text().strip(),
            "links": links,
        }
        if self._is_edit:
            payload["status"] = self.status_combo.currentData()
        return payload
