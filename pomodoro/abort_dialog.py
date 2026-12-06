from __future__ import annotations

"""Gentle rescue dialog when user clicks '不继续', offering time-reduction sprint."""

from typing import List, Optional, Tuple

from PyQt6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

ABORT_REASON_ITEMS: List[Tuple[str, str]] = [
    ("distraction", "走神 / 分心刷手机"),
    ("interrupted", "临时被他人或事务打断"),
    ("too_hard", "任务太难 / 不知从何下手"),
    ("fatigue", "疲劳 / 精力不足"),
    ("other", "其他原因"),
]


class AbortDialog(QDialog):
    """Offer a low-threshold time-reduction sprint first, with optional abort reason."""

    def __init__(
        self, task_title: str = "", remaining_seconds: int = 0, parent=None
    ) -> None:
        super().__init__(parent)
        self._remaining_seconds = max(0, int(remaining_seconds))
        self._action_choice = "continue"
        self._rescue_minutes = self._compute_rescue_minutes(self._remaining_seconds)
        self._reason_expanded = False

        self.setWindowTitle("先缓一口气")
        self.setModal(True)
        self.setMinimumWidth(380)
        self._build_ui(task_title)

    @staticmethod
    def _compute_rescue_minutes(remaining_seconds: int) -> Optional[int]:
        if remaining_seconds > 10 * 60:
            return 5
        if remaining_seconds > 3 * 60:
            return 3
        return None

    def _build_ui(self, task_title: str) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        rem_min = max(1, (self._remaining_seconds + 59) // 60)
        target_desc = f"「{task_title}」" if task_title else "当前专注"

        lead = QLabel(
            f"{target_desc}还剩约 {rem_min} 分钟。\n"
            "有点吃力完全正常——降低一点难度先把这轮拿下，同样是一次漂亮的完成！"
        )
        lead.setWordWrap(True)
        layout.addWidget(lead)

        # Primary rescue sprint button
        if self._rescue_minutes is not None:
            btn_text = (
                f"只再冲 {self._rescue_minutes} 分钟，拿下这颗番茄"
                if self._rescue_minutes == 5
                else f"只再冲 {self._rescue_minutes} 分钟，收个漂亮尾"
            )
            self._rescue_btn = QPushButton(btn_text)
            self._rescue_btn.setObjectName("primaryButton")
            self._rescue_btn.clicked.connect(self._on_choose_rescue)
            layout.addWidget(self._rescue_btn)

            self._continue_btn = QPushButton("按原时长继续专注")
            self._continue_btn.clicked.connect(self._on_choose_continue)
            layout.addWidget(self._continue_btn)
        else:
            self._continue_btn = QPushButton("只剩最后几分钟了，直接冲完它")
            self._continue_btn.setObjectName("primaryButton")
            self._continue_btn.clicked.connect(self._on_choose_continue)
            layout.addWidget(self._continue_btn)

        # Collapsible secondary section for genuinely stopping
        self._toggle_reason_btn = QPushButton("这次先停下，记一下原因 ▾")
        self._toggle_reason_btn.setObjectName("toolbarBtn")
        self._toggle_reason_btn.clicked.connect(self._toggle_reason_panel)
        layout.addWidget(self._toggle_reason_btn)

        self._reason_panel = QWidget()
        self._reason_panel.setObjectName("transparentContainer")
        r_layout = QVBoxLayout(self._reason_panel)
        r_layout.setContentsMargins(4, 4, 4, 0)
        r_layout.setSpacing(8)

        self._group = QButtonGroup(self)
        self._radios: List[Tuple[str, QRadioButton]] = []
        for idx, (code, label) in enumerate(ABORT_REASON_ITEMS):
            radio = QRadioButton(label)
            if idx == 0:
                radio.setChecked(True)
            self._group.addButton(radio, idx)
            self._radios.append((code, radio))
            r_layout.addWidget(radio)

        self._note_input = QLineEdit()
        self._note_input.setPlaceholderText("可选备注：简短记一句当时的卡点…")
        r_layout.addWidget(self._note_input)

        stop_row = QHBoxLayout()
        stop_row.addStretch()
        self._confirm_stop_btn = QPushButton("确认不继续")
        self._confirm_stop_btn.setObjectName("dangerButton")
        self._confirm_stop_btn.clicked.connect(self._on_choose_abort)
        stop_row.addWidget(self._confirm_stop_btn)
        r_layout.addLayout(stop_row)

        self._reason_panel.setVisible(False)
        layout.addWidget(self._reason_panel)

    def _toggle_reason_panel(self) -> None:
        self._reason_expanded = not self._reason_expanded
        self._reason_panel.setVisible(self._reason_expanded)
        self._toggle_reason_btn.setText(
            "这次先停下，记一下原因 ▴"
            if self._reason_expanded
            else "这次先停下，记一下原因 ▾"
        )
        self.adjustSize()

    def _on_choose_rescue(self) -> None:
        self._action_choice = "shorten"
        self.accept()

    def _on_choose_continue(self) -> None:
        self._action_choice = "continue"
        self.reject()

    def _on_choose_abort(self) -> None:
        self._action_choice = "abort"
        self.accept()

    def action_choice(self) -> str:
        return self._action_choice

    def shorten_minutes(self) -> Optional[int]:
        if self._action_choice == "shorten":
            return self._rescue_minutes
        return None

    def selected_reason(self) -> str:
        for code, radio in self._radios:
            if radio.isChecked():
                return code
        return "other"

    def note_text(self) -> str:
        return self._note_input.text().strip()
