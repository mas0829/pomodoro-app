from __future__ import annotations

"""Collapsible AI assistant chat panel with streaming bubbles & thinking box."""

from typing import Any, Dict, List, Optional

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .agent.actions import (
    parse_reply_and_actions,
    render_bubble_html,
    strip_streaming_actions,
)
from .gift_profile import RECIPIENT_NAME, format_assistant_title

QUICK_PROMPTS = [
    ("今日重点", "请帮我梳理今天的事项重点，排一个最顺手的推进顺序。"),
    ("本周复盘", "请分析我近 7 天的番茄钟数据，看看主要卡点和打断原因是什么？"),
    ("拆拖延项", "看看我有哪些反复顺延的任务，挑最卡壳的帮我拆成 15 分钟的小步骤。"),
]


class _AssistantBubble(QFrame):
    """Streaming assistant bubble supporting thinking drawer, receipts, and next-step actions."""

    action_clicked = pyqtSignal(dict, object)

    def __init__(self, alert_title: Optional[str] = None, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("alertBubble" if alert_title else "aiBubble")
        self._raw_text = ""
        self._thinking_text = ""
        self._thinking_visible = False
        self._action_buttons: List[QPushButton] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        if alert_title:
            badge = QLabel(f"主动监测 · {alert_title}")
            badge.setStyleSheet("font-weight: 600; font-size: 12px;")
            layout.addWidget(badge)

        self._tool_pill = QLabel()
        self._tool_pill.setObjectName("toolStatusPill")
        self._tool_pill.setVisible(False)
        self._tool_pill.setWordWrap(True)
        layout.addWidget(self._tool_pill)

        self._receipts_layout = QVBoxLayout()
        self._receipts_layout.setContentsMargins(0, 0, 0, 0)
        self._receipts_layout.setSpacing(4)
        layout.addLayout(self._receipts_layout)

        self._thinking_toggle = QPushButton("▸ 展开思考过程")
        self._thinking_toggle.setObjectName("toolbarBtn")
        self._thinking_toggle.setVisible(False)
        self._thinking_toggle.clicked.connect(self._toggle_thinking)
        layout.addWidget(self._thinking_toggle, alignment=Qt.AlignmentFlag.AlignLeft)

        self._thinking_box = QPlainTextEdit()
        self._thinking_box.setObjectName("thinkingBox")
        self._thinking_box.setReadOnly(True)
        self._thinking_box.setMaximumHeight(130)
        self._thinking_box.setVisible(False)
        layout.addWidget(self._thinking_box)

        self._body_label = QLabel("正在思考…")
        self._body_label.setWordWrap(True)
        self._body_label.setTextFormat(Qt.TextFormat.RichText)
        self._body_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        layout.addWidget(self._body_label)

        self._actions_container = QWidget()
        self._actions_container.setObjectName("transparentContainer")
        self._actions_layout = QVBoxLayout(self._actions_container)
        self._actions_layout.setContentsMargins(0, 2, 0, 0)
        self._actions_layout.setSpacing(6)
        self._actions_container.setVisible(False)
        layout.addWidget(self._actions_container)

    def _toggle_thinking(self) -> None:
        self._thinking_visible = not self._thinking_visible
        self._thinking_box.setVisible(self._thinking_visible)
        self._thinking_toggle.setText(
            "▾ 收起思考过程" if self._thinking_visible else "▸ 展开思考过程"
        )

    def set_tool_status(self, status_text: str) -> None:
        self._tool_pill.setText(status_text)
        self._tool_pill.setVisible(bool(status_text))

    def add_receipt(self, text: str) -> None:
        clean = (text or "").strip()
        if not clean:
            return
        pill = QLabel(clean)
        pill.setObjectName("receiptPill")
        pill.setWordWrap(True)
        self._receipts_layout.addWidget(pill)

    def append_thinking(self, delta: str) -> None:
        if not delta:
            return
        self._thinking_text += delta
        self._thinking_toggle.setVisible(True)
        self._thinking_box.setPlainText(self._thinking_text)

    def append_text(self, delta: str) -> None:
        if not delta:
            return
        self._raw_text += delta
        visible_md = strip_streaming_actions(self._raw_text)
        if visible_md.strip():
            self._body_label.setText(render_bubble_html(visible_md))

    def set_final_text(self, text: str) -> None:
        self._raw_text = text
        self.finalize()

    def finalize(self) -> None:
        self._tool_pill.setVisible(False)
        clean_text, actions = parse_reply_and_actions(self._raw_text)
        self._body_label.setText(render_bubble_html(clean_text or "已完成。"))
        self._render_actions(actions)

    def _render_actions(self, actions: List[Dict[str, Any]]) -> None:
        while self._actions_layout.count():
            item = self._actions_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._action_buttons.clear()

        if not actions:
            self._actions_container.setVisible(False)
            return

        hdr = QLabel("建议下一步")
        hdr.setObjectName("actionHeader")
        self._actions_layout.addWidget(hdr)

        for idx, action in enumerate(actions):
            btn = QPushButton(str(action.get("label") or "执行"))
            btn.setObjectName(
                "actionPrimaryBtn" if idx == 0 else "actionSecondaryBtn"
            )
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda checked=False, a=dict(action): self.action_clicked.emit(a, self)
            )
            self._actions_layout.addWidget(btn)
            self._action_buttons.append(btn)

        self._actions_container.setVisible(True)

    def mark_actions_done(self, receipt_text: Optional[str] = None) -> None:
        for btn in self._action_buttons:
            btn.setEnabled(False)
        if receipt_text:
            self.add_receipt(receipt_text)


class ChatPanel(QWidget):
    """Right-hand DeepSeek AI assistant dock."""

    send_requested = pyqtSignal(str, bool)
    clear_requested = pyqtSignal()
    action_requested = pyqtSignal(dict, object)

    def __init__(
        self, parent=None, assistant_title: Optional[str] = None
    ) -> None:
        super().__init__(parent)
        self._current_ai_bubble: Optional[_AssistantBubble] = None
        self._busy = False
        self._initial_title = (
            assistant_title
            if assistant_title is not None
            else format_assistant_title(RECIPIENT_NAME)
        )
        self._build_ui()

    def set_assistant_title(self, title: str) -> None:
        self._title_label.setText(title)

    def _build_ui(self) -> None:
        self.setMinimumWidth(310)
        self.setObjectName("transparentContainer")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("sidebarContainer")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        # Header
        header = QHBoxLayout()
        header.setSpacing(6)
        self._title_label = QLabel(self._initial_title)
        self._title_label.setObjectName("chatHeaderTitle")
        header.addWidget(self._title_label)
        header.addStretch()

        self.reasoner_check = QPushButton("✦ 深度思考")
        self.reasoner_check.setObjectName("appleTogglePill")
        self.reasoner_check.setCheckable(True)
        self.reasoner_check.setToolTip("开启后使用 deepseek-reasoner 进行深度推演")
        header.addWidget(self.reasoner_check)

        self.clear_btn = QPushButton("清空")
        self.clear_btn.setObjectName("toolbarBtn")
        self.clear_btn.clicked.connect(self._on_clear_clicked)
        header.addWidget(self.clear_btn)
        layout.addLayout(header)

        # Scrollable chat log
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        self._feed_container = QWidget()
        self._feed_container.setObjectName("transparentContainer")
        self._feed_layout = QVBoxLayout(self._feed_container)
        self._feed_layout.setContentsMargins(2, 2, 2, 2)
        self._feed_layout.setSpacing(10)
        self._feed_layout.addStretch()

        self._scroll.setWidget(self._feed_container)
        layout.addWidget(self._scroll, stretch=1)

        # Welcome note
        self._append_system_hint(
            "你好！我可以实时读取你的番茄钟与今日事项数据，帮你拆解卡壳任务、做复盘或启动专注。"
        )

        # Quick prompt chips
        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        self._chip_buttons = []
        for label, prompt in QUICK_PROMPTS:
            btn = QPushButton(label)
            btn.setObjectName("chipButton")
            btn.clicked.connect(
                lambda checked=False, p=prompt: self._emit_prompt(p)
            )
            chips_row.addWidget(btn)
            self._chip_buttons.append(btn)
        layout.addLayout(chips_row)

        # Unified macOS/iMessage-style composer pill
        composer = QFrame()
        composer.setObjectName("chatComposer")
        input_row = QHBoxLayout(composer)
        input_row.setContentsMargins(8, 4, 5, 4)
        input_row.setSpacing(6)
        self.input_edit = QLineEdit()
        self.input_edit.setObjectName("composerInput")
        self.input_edit.setPlaceholderText("问我今天进度、拆任务或做复盘…")
        self.input_edit.returnPressed.connect(self._on_send_clicked)
        input_row.addWidget(self.input_edit, stretch=1)

        self.send_btn = QPushButton("发送")
        self.send_btn.setObjectName("composerSendBtn")
        self.send_btn.clicked.connect(self._on_send_clicked)
        input_row.addWidget(self.send_btn)
        layout.addWidget(composer)

        outer.addWidget(card)

    def _scroll_to_bottom(self) -> None:
        QTimer.singleShot(
            20,
            lambda: self._scroll.verticalScrollBar().setValue(
                self._scroll.verticalScrollBar().maximum()
            ),
        )

    def _append_system_hint(self, text: str) -> None:
        lbl = QLabel(text)
        lbl.setObjectName("chatHint")
        lbl.setWordWrap(True)
        self._feed_layout.insertWidget(self._feed_layout.count() - 1, lbl)
        self._scroll_to_bottom()

    def add_user_message(self, text: str) -> None:
        row = QWidget()
        row.setObjectName("transparentContainer")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.addStretch(1)

        bubble = QFrame()
        bubble.setObjectName("userBubble")
        bubble.setMaximumWidth(270)
        b_layout = QVBoxLayout(bubble)
        b_layout.setContentsMargins(12, 8, 12, 8)
        lbl = QLabel(text)
        lbl.setObjectName("userBubbleText")
        lbl.setWordWrap(True)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        b_layout.addWidget(lbl)

        row_layout.addWidget(bubble)
        self._feed_layout.insertWidget(self._feed_layout.count() - 1, row)
        self._scroll_to_bottom()

    def start_assistant_message(self, alert_title: Optional[str] = None) -> None:
        bubble = _AssistantBubble(alert_title=alert_title)
        bubble.action_clicked.connect(self.action_requested.emit)
        self._current_ai_bubble = bubble
        self._feed_layout.insertWidget(self._feed_layout.count() - 1, bubble)
        self._scroll_to_bottom()

    def add_tool_receipt(self, text: str) -> None:
        if self._current_ai_bubble is not None:
            self._current_ai_bubble.add_receipt(text)
            self._scroll_to_bottom()

    def append_thinking(self, delta: str) -> None:
        if self._current_ai_bubble is not None:
            self._current_ai_bubble.append_thinking(delta)
            self._scroll_to_bottom()

    def append_text(self, delta: str) -> None:
        if self._current_ai_bubble is not None:
            self._current_ai_bubble.append_text(delta)
            self._scroll_to_bottom()

    def set_tool_status(self, status_text: str) -> None:
        if self._current_ai_bubble is not None:
            self._current_ai_bubble.set_tool_status(status_text)
            self._scroll_to_bottom()

    def finish_assistant_message(self) -> None:
        if self._current_ai_bubble is not None:
            self._current_ai_bubble.finalize()
            self._current_ai_bubble = None
            self._scroll_to_bottom()
        self.set_busy(False)

    def show_error_message(self, msg: str) -> None:
        if self._current_ai_bubble is not None:
            self._current_ai_bubble.set_tool_status("")
            self._current_ai_bubble.set_final_text(f"⚠️ {msg}")
            self._current_ai_bubble = None
        else:
            self.start_assistant_message(alert_title="连接提示")
            self._current_ai_bubble.set_final_text(f"⚠️ {msg}")
            self._current_ai_bubble = None
        self.set_busy(False)

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.send_btn.setEnabled(not busy)
        self.input_edit.setEnabled(not busy)
        for btn in self._chip_buttons:
            btn.setEnabled(not busy)
        self.send_btn.setText("思考中…" if busy else "发送")

    def _emit_prompt(self, text: str) -> None:
        if self._busy:
            return
        self.send_requested.emit(text, self.reasoner_check.isChecked())

    def _on_send_clicked(self) -> None:
        text = self.input_edit.text().strip()
        if not text or self._busy:
            return
        self.input_edit.clear()
        self.send_requested.emit(text, self.reasoner_check.isChecked())

    def _on_clear_clicked(self) -> None:
        if self._busy:
            return
        while self._feed_layout.count() > 1:
            item = self._feed_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._current_ai_bubble = None
        self._append_system_hint("已清空本轮对话上下文（长期记忆仍保存在本地数据库中）。")
        self.clear_requested.emit()
