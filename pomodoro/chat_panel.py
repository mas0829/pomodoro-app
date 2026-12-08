from __future__ import annotations

"""Collapsible AI assistant chat panel with streaming bubbles & thinking box."""

import re
from typing import Any, Dict, List, Optional

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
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
    (
        "今日重点",
        "结合我今日待办优先级、截止日与已投入时长，梳理今天最顺手的推进主线（先攻坚哪件、哪件可放一放），正文直呼任务名称不要说编号，并给 1 个直接开钟的主按钮。",
    ),
    (
        "效果诊断",
        "分析我近 7 天番茄钟完成率、专注时段与主要打断原因，用 1 句量化效果 + 最多 2 条核心发现总结，并给出 1 个最值得立刻执行的改进主动作。",
    ),
    (
        "拆一步",
        "查看我当前最卡壳或顺延较多的未完成待办，挑最值得推进的 1 件拆成 2～3 个 15 分钟小步，并给出 1 个一键拆解并开钟的主按钮。",
    ),
]


class _AssistantBubble(QFrame):
    """Streaming assistant bubble supporting thinking drawer, receipts, and next-step actions."""

    action_clicked = pyqtSignal(dict, object)

    def __init__(self, alert_title: Optional[str] = None, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("alertBubble" if alert_title else "aiBubble")
        self._raw_text = ""
        self._clean_text = ""
        self._thinking_text = ""
        self._thinking_visible = False
        self._action_buttons: List[QPushButton] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        if alert_title:
            badge = QLabel(f"主动监测 · {alert_title}")
            badge.setStyleSheet("font-weight: 500; font-size: 12px;")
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
        self._clean_text = clean_text or "已完成。"
        self._body_label.setText(render_bubble_html(self._clean_text))
        self._render_actions(actions)

    def summary_snippet(self, max_len: int = 22) -> str:
        source = self._clean_text or strip_streaming_actions(self._raw_text)
        plain = re.sub(r"[`*#_>•\-]+", " ", source or "")
        plain = re.sub(r"\s+", " ", plain).strip()
        if not plain:
            return "…"
        if len(plain) > max_len:
            return plain[:max_len].rstrip() + "…"
        return plain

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

        for idx, action in enumerate(actions[:2]):
            btn = QPushButton(str(action.get("label") or "执行"))
            if idx == 0:
                btn.setObjectName("actionPrimaryBtn")
            else:
                btn.setObjectName("actionLinkBtn")
                btn.setFlat(True)
            btn.setMinimumWidth(0)
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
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

    send_requested = pyqtSignal(str, bool, str)
    clear_requested = pyqtSignal()
    action_requested = pyqtSignal(dict, object)

    def __init__(
        self, parent=None, assistant_title: Optional[str] = None
    ) -> None:
        super().__init__(parent)
        self._current_ai_bubble: Optional[_AssistantBubble] = None
        self._busy = False
        self._welcome_hint: Optional[QLabel] = None
        self._turns: List[Dict[str, Any]] = []
        self._active_turn: Optional[Dict[str, Any]] = None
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

        self._effect_bar = QLabel("近7天 0 番茄 · 开启一轮专注看看节奏吧")
        self._effect_bar.setObjectName("chatEffectBar")
        self._effect_bar.setWordWrap(False)
        self._effect_bar.setMinimumWidth(0)
        self._effect_bar.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        layout.addWidget(self._effect_bar)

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
            "可以聊聊今日安排，或让我帮你拆解待办、做复盘 ✨"
        )

        # Quick prompt chips
        chips_row = QHBoxLayout()
        chips_row.setSpacing(6)
        self._chip_buttons = []
        for label, prompt in QUICK_PROMPTS:
            btn = QPushButton(label)
            btn.setObjectName("chipButton")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda checked=False, p=prompt, lbl=label: self._emit_prompt(p, lbl)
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

    def update_effect_summary(self, text: str, tooltip: str = "") -> None:
        self._effect_bar.setText(text)
        self._effect_bar.setToolTip(tooltip)

    def _hide_welcome_hint(self) -> None:
        if self._welcome_hint is not None:
            self._welcome_hint.setVisible(False)

    def _collapse_active_turn(self) -> None:
        turn = self._active_turn
        if turn is None:
            return
        self._active_turn = None
        user_row = turn.get("user_row")
        ai_bubble = turn.get("ai_bubble")
        if user_row is None and ai_bubble is None:
            return

        raw_user = str(turn.get("user_label") or "对话").strip()
        short_user = raw_user[:8] + "…" if len(raw_user) > 8 else raw_user
        snippet = ai_bubble.summary_snippet(16) if ai_bubble is not None else ""
        label_prefix = f"{short_user} · {snippet}" if snippet else short_user

        summary_btn = QPushButton()
        summary_btn.setObjectName("chatHistoryToggleBtn")
        summary_btn.setFlat(True)
        summary_btn.setMinimumWidth(0)
        summary_btn.setFixedHeight(26)
        summary_btn.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed
        )
        summary_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        summary_btn.setToolTip(f"{raw_user}\n{snippet}" if snippet else raw_user)
        max_px = max(200, self._scroll.viewport().width() - 24)
        fm = QFontMetrics(summary_btn.font())
        summary_btn.setText(
            fm.elidedText(f"▸ {label_prefix}", Qt.TextElideMode.ElideRight, max_px)
        )

        anchor = user_row if user_row is not None else ai_bubble
        idx = self._feed_layout.indexOf(anchor)
        if idx < 0:
            idx = max(0, self._feed_layout.count() - 1)
        self._feed_layout.insertWidget(idx, summary_btn)

        if user_row is not None:
            user_row.setVisible(False)
        if ai_bubble is not None:
            ai_bubble.setVisible(False)

        turn["summary_btn"] = summary_btn
        turn["summary_label"] = label_prefix
        turn["expanded"] = False
        summary_btn.clicked.connect(
            lambda checked=False, t=turn: self._toggle_collapsed_turn(t)
        )
        self._turns.append(turn)

    def _toggle_collapsed_turn(self, turn: Dict[str, Any]) -> None:
        expanded = not bool(turn.get("expanded"))
        turn["expanded"] = expanded
        btn = turn.get("summary_btn")
        prefix = str(turn.get("summary_label") or "历史记录")
        if btn is not None:
            max_px = max(200, self._scroll.viewport().width() - 24)
            fm = QFontMetrics(btn.font())
            btn.setText(
                fm.elidedText(
                    f"{'▾' if expanded else '▸'} {prefix}",
                    Qt.TextElideMode.ElideRight,
                    max_px,
                )
            )
        user_row = turn.get("user_row")
        if user_row is not None:
            user_row.setVisible(expanded)
        ai_bubble = turn.get("ai_bubble")
        if ai_bubble is not None:
            ai_bubble.setVisible(expanded)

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
        self._welcome_hint = lbl
        self._feed_layout.insertWidget(self._feed_layout.count() - 1, lbl)
        self._scroll_to_bottom()

    def add_user_message(self, text: str) -> None:
        self._collapse_active_turn()
        self._hide_welcome_hint()

        row = QWidget()
        row.setObjectName("transparentContainer")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.addStretch(1)

        bubble = QFrame()
        bubble.setObjectName("userBubble")
        bubble.setMaximumWidth(270)
        b_layout = QVBoxLayout(bubble)
        b_layout.setContentsMargins(12, 7, 12, 7)
        lbl = QLabel(text)
        lbl.setObjectName("userBubbleText")
        lbl.setWordWrap(True)
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        b_layout.addWidget(lbl)

        row_layout.addWidget(bubble)
        self._feed_layout.insertWidget(self._feed_layout.count() - 1, row)
        self._active_turn = {
            "user_label": text,
            "user_row": row,
            "ai_bubble": None,
        }
        self._scroll_to_bottom()

    def start_assistant_message(self, alert_title: Optional[str] = None) -> None:
        self._hide_welcome_hint()
        if self._active_turn is None or self._active_turn.get("ai_bubble") is not None:
            self._collapse_active_turn()
            self._active_turn = {
                "user_label": alert_title or "主动提醒",
                "user_row": None,
                "ai_bubble": None,
            }
        bubble = _AssistantBubble(alert_title=alert_title)
        bubble.action_clicked.connect(self.action_requested.emit)
        self._current_ai_bubble = bubble
        self._active_turn["ai_bubble"] = bubble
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

    def _emit_prompt(self, text: str, display_label: Optional[str] = None) -> None:
        if self._busy:
            return
        self.send_requested.emit(
            text, self.reasoner_check.isChecked(), display_label or text
        )

    def _on_send_clicked(self) -> None:
        text = self.input_edit.text().strip()
        if not text or self._busy:
            return
        self.input_edit.clear()
        self.send_requested.emit(text, self.reasoner_check.isChecked(), text)

    def _on_clear_clicked(self) -> None:
        if self._busy:
            return
        while self._feed_layout.count() > 1:
            item = self._feed_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._current_ai_bubble = None
        self._turns.clear()
        self._active_turn = None
        self._append_system_hint("已清空本轮对话上下文（长期记忆仍保存在本地数据库中）。")
        self.clear_requested.emit()
