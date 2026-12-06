from __future__ import annotations

"""Modal editor for lightweight projects with 5-color Apple dot & Yinxiang/Tencent-Doc links."""

from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .core.project_service import PROJECT_COLORS, detect_link_source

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

        self.target_date_edit = QLineEdit()
        self.target_date_edit.setPlaceholderText("可选，格式 YYYY-MM-DD（如 2026-12-31）")
        form.addRow("目标日期", self.target_date_edit)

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
