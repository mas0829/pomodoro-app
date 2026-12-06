from __future__ import annotations

"""首次打开专属欢迎卡片（苹果极简留白圆角风格）。"""

import html
from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from .gift_profile import (
    RECIPIENT_NAME,
    WELCOME_BUTTON_TEXT,
    WELCOME_FOOTER,
    WELCOME_PARAGRAPHS,
    format_welcome_eyebrow,
    format_welcome_title,
)


class WelcomeDialog(QDialog):
    """写给她的欢迎卡，支持首次打开展示与随时重温。"""

    def __init__(self, user_name: Optional[str] = None, parent=None) -> None:
        super().__init__(parent)
        resolved_name = RECIPIENT_NAME if user_name is None else user_name
        self._eyebrow_text = format_welcome_eyebrow(resolved_name)
        self._title_text = format_welcome_title(resolved_name)
        self.setObjectName("welcomeDialog")
        self.setWindowTitle(self._eyebrow_text)
        self.setModal(True)
        self.setFixedWidth(440)
        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)
        outer.setSpacing(0)

        card = QFrame()
        card.setObjectName("welcomeCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(28, 26, 28, 24)
        card_layout.setSpacing(14)

        eyebrow = QLabel(self._eyebrow_text)
        eyebrow.setObjectName("welcomeEyebrow")
        card_layout.addWidget(eyebrow)

        title = QLabel(self._title_text)
        title.setObjectName("welcomeTitle")
        title.setWordWrap(True)
        card_layout.addWidget(title)

        body_html = "".join(
            f"<p style='line-height: 170%; margin: 0 0 10px 0;'>{html.escape(p)}</p>"
            for p in WELCOME_PARAGRAPHS
        )
        body = QLabel(body_html)
        body.setObjectName("welcomeBody")
        body.setWordWrap(True)
        body.setTextFormat(Qt.TextFormat.RichText)
        card_layout.addWidget(body)

        footer = QLabel(WELCOME_FOOTER)
        footer.setObjectName("welcomeFooter")
        footer.setWordWrap(True)
        card_layout.addWidget(footer)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 6, 0, 0)
        btn_row.addStretch()
        start_btn = QPushButton(WELCOME_BUTTON_TEXT)
        start_btn.setObjectName("primaryButton")
        start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        start_btn.setMinimumHeight(36)
        start_btn.setDefault(True)
        start_btn.clicked.connect(self.accept)
        btn_row.addWidget(start_btn)
        btn_row.addStretch()
        card_layout.addLayout(btn_row)

        outer.addWidget(card)
