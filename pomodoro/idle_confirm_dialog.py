from __future__ import annotations

"""Apple-minimalist dialog asking how to count prolonged away time."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from .core.idle_tracker import format_idle_minutes


class IdleConfirmDialog(QDialog):
    """Lightweight confirmation card when returning after prolonged inactivity."""

    def __init__(
        self,
        idle_seconds: int,
        is_finish: bool = False,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._idle_seconds = max(1, int(idle_seconds))
        self._idle_minutes = format_idle_minutes(self._idle_seconds)
        self._is_finish = bool(is_finish)
        self._choice = "rewind" if self._is_finish else "keep"

        self.setObjectName("welcomeDialog")
        self.setWindowTitle("专注回归确认")
        self.setModal(True)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setFixedWidth(400)
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)

        card = QFrame()
        card.setObjectName("welcomeCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        mins = self._idle_minutes
        if self._is_finish:
            eyebrow_text = "本轮时间已到"
            title_text = f"最后 {mins} 分钟未操作电脑"
            body_text = (
                "如果刚才在看书、手写或用 iPad 专注，可直接记入完成；"
                "如果临时走开了，可以回退这段时间继续专注。"
            )
        else:
            eyebrow_text = "欢迎回来"
            title_text = f"刚才有 {mins} 分钟未操作电脑"
            body_text = (
                "如果你在用纸笔或 iPad 离线专注，选择「算专注」本轮将不再重复打扰。"
            )

        eyebrow = QLabel(eyebrow_text)
        eyebrow.setObjectName("welcomeEyebrow")
        layout.addWidget(eyebrow)

        title = QLabel(title_text)
        title.setObjectName("welcomeTitle")
        title.setWordWrap(True)
        layout.addWidget(title)

        body = QLabel(body_text)
        body.setObjectName("welcomeBody")
        body.setWordWrap(True)
        layout.addWidget(body)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 6, 0, 0)
        btn_row.setSpacing(8)

        if self._is_finish:
            rewind_btn = QPushButton(f"回退 {mins} 分钟继续")
            rewind_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rewind_btn.clicked.connect(lambda: self._finish_with("rewind"))
            btn_row.addWidget(rewind_btn)

            btn_row.addStretch()

            abort_btn = QPushButton("结束本轮")
            abort_btn.setObjectName("toolbarBtn")
            abort_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            abort_btn.setToolTip("不记入本轮番茄，直接回到空闲")
            abort_btn.clicked.connect(lambda: self._finish_with("abort"))
            btn_row.addWidget(abort_btn)

            complete_btn = QPushButton("算完成，记入战果")
            complete_btn.setObjectName("primaryButton")
            complete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            complete_btn.setDefault(True)
            complete_btn.clicked.connect(lambda: self._finish_with("complete"))
            btn_row.addWidget(complete_btn)
        else:
            rewind_btn = QPushButton(f"不算，回退 {mins} 分钟")
            rewind_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            rewind_btn.clicked.connect(lambda: self._finish_with("rewind"))
            btn_row.addWidget(rewind_btn)

            btn_row.addStretch()

            keep_btn = QPushButton("算专注，继续")
            keep_btn.setObjectName("primaryButton")
            keep_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            keep_btn.setDefault(True)
            keep_btn.clicked.connect(lambda: self._finish_with("keep"))
            btn_row.addWidget(keep_btn)

        layout.addLayout(btn_row)
        outer.addWidget(card)

    def _finish_with(self, choice: str) -> None:
        self._choice = choice
        self.accept()

    def choice(self) -> str:
        return self._choice
