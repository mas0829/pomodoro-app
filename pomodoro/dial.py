from __future__ import annotations

"""Tomato dial widget.

A custom-painted widget that renders the tomato itself as the countdown dial:
the tomato's body is progressively "eaten away" from the bottom as time
elapses, leaving a subtle outline with the remaining time centered on top.
"""

from typing import Tuple

from PyQt6.QtCore import Qt, QRectF, QPointF, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PyQt6.QtWidgets import QSizePolicy, QWidget


def _default_font_family():
    """Resolve a reliable UI font with fallback."""
    families = QFontDatabase.families()
    for preferred in (
        "MiSans",
        "HarmonyOS Sans SC",
        "PingFang SC",
        "Segoe UI Variable Display",
        "Segoe UI Variable",
        "Segoe UI",
        "Microsoft YaHei UI",
        "Microsoft YaHei",
        "Helvetica Neue",
        "Arial",
    ):
        if preferred in families:
            return preferred
    return ""


class TomatoDial(QWidget):
    # 点击表盘时发出（用于开始/暂停切换）
    clicked = pyqtSignal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._progress = 0.0      # 0.0 = full, 1.0 = empty
        self._time_text = "25:00"
        self._phase = "focus"     # focus / short_break / long_break / idle
        self._font_family = _default_font_family()
        self.setMinimumSize(220, 220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        # 鼠标跟踪：仅在移入番茄圆形本体时显示手型光标
        self.setMouseTracking(True)

    def _circle_geometry(self) -> Tuple[float, float, float, QRectF]:
        w = self.width()
        h = self.height()
        top_pad = max(22, min(30, int(h * 0.16)))
        bottom_pad = max(8, min(22, int(h * 0.08)))
        side_pad = 32
        available_h = max(60, h - top_pad - bottom_pad)
        available_w = max(60, w - side_pad)
        side = min(available_w, available_h)
        cx = w / 2
        radius = side / 2
        cy = top_pad + (available_h - side) / 2 + radius
        body_rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        return cx, cy, radius, body_rect

    def _is_in_tomato(self, pos: QPointF) -> bool:
        cx, cy, radius, _ = self._circle_geometry()
        dx = pos.x() - cx
        dy = pos.y() - cy
        return (dx * dx + dy * dy) <= (radius * radius)

    def mouseMoveEvent(self, event) -> None:
        if self._is_in_tomato(event.position()):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._is_in_tomato(
            event.position()
        ):
            self.clicked.emit()
            event.accept()
        else:
            super().mousePressEvent(event)

    def set_progress(self, progress):
        self._progress = max(0.0, min(1.0, progress))
        self.update()

    def set_time_text(self, text):
        self._time_text = text
        self.update()

    def set_phase(self, phase):
        self._phase = phase
        self.update()

    def _palette(self):
        from .theme import get_theme
        t = get_theme(self._settings.theme)
        if self._phase in ("short_break", "long_break"):
            body_mid = QColor(t["break_accent"])
            body_light = body_mid.lighter(114)
            body_dark = body_mid.darker(110)
        else:
            body_mid = QColor(t.get("tomato_accent", t["accent"]))
            body_light = QColor(t.get("tomato_light", body_mid.lighter(115).name()))
            body_dark = QColor(t.get("tomato_dark", body_mid.darker(110).name()))
        leaf = QColor(t.get("leaf", "#4a7c2a"))
        stem = QColor(t.get("leaf_stem", "#5a7d2a"))
        return t, body_light, body_mid, body_dark, leaf, stem

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        t, body_light, body_mid, body_dark, leaf_color, stem_color = self._palette()

        cx, cy, radius, body_rect = self._circle_geometry()
        ellipse_path = QPainterPath()
        ellipse_path.addEllipse(body_rect)

        # 1) 空腔（休息态保持中性浅灰底，专注/空闲态使用同色系极浅暖桃柔雾渐变）
        painter.setPen(Qt.PenStyle.NoPen)
        if self._phase in ("short_break", "long_break"):
            painter.setBrush(QColor(t["progress_bg"]))
        else:
            empty_grad = QLinearGradient(cx, body_rect.top(), cx, body_rect.bottom())
            empty_grad.setColorAt(0.0, QColor(t.get("dial_empty_top", t["progress_bg"])))
            empty_grad.setColorAt(1.0, QColor(t.get("dial_empty_bottom", t["progress_bg"])))
            painter.setBrush(empty_grad)
        painter.drawEllipse(body_rect)

        # 2) 番茄剩余本体：暖蜜桃柔和渐变 + 左上角柔和微光（避免纯平暗红带来的压迫感）
        fill_ratio = 1.0 - self._progress
        if fill_ratio > 0.0:
            clip_h = radius * 2 * fill_ratio
            clip_rect = QRectF(
                body_rect.left(),
                body_rect.top(),
                body_rect.width(),
                clip_h,
            )
            painter.save()
            painter.setClipRect(clip_rect)

            body_grad = QLinearGradient(
                body_rect.left() + radius * 0.4,
                body_rect.top(),
                body_rect.right() - radius * 0.2,
                body_rect.bottom(),
            )
            body_grad.setColorAt(0.0, body_light)
            body_grad.setColorAt(0.55, body_mid)
            body_grad.setColorAt(1.0, body_dark)
            painter.setBrush(body_grad)
            painter.drawEllipse(body_rect)

            # 左上角柔雾高光（刻意偏左上，保证中心白色倒计时清晰锐利）
            painter.setClipPath(ellipse_path, Qt.ClipOperation.IntersectClip)
            glow = QRadialGradient(
                cx - radius * 0.34,
                cy - radius * 0.36,
                radius * 0.56,
            )
            glow.setColorAt(0.0, QColor(255, 255, 255, 105))
            glow.setColorAt(0.55, QColor(255, 255, 255, 32))
            glow.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setBrush(glow)
            painter.drawEllipse(body_rect)

            # 吃掉边界加一条极轻柔和的半透明弧线
            if self._progress > 0.0 and self._progress < 1.0:
                boundary_y = body_rect.top() + clip_h
                painter.setPen(QPen(QColor(255, 255, 255, 95), 1.2))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawLine(
                    QPointF(body_rect.left(), boundary_y),
                    QPointF(body_rect.right(), boundary_y),
                )
            painter.restore()

        # 3) 极细低透明柔边轮廓（去掉生硬粗红框）
        rim = QColor(body_dark)
        rim.setAlpha(68)
        painter.setPen(QPen(rim, 1.25))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(body_rect)

        # 4) 叶子与圆角果蒂
        leaf_scale = max(0.76, min(1.0, radius / 75.0))
        self._draw_leaf(painter, cx, cy - radius, leaf_color, stem_color, scale=leaf_scale)

        # 5) 中央剩余时间
        # 数字自适应颜色：剩余番茄还覆盖中点时用白色，过半露出浅暖桃底时切换柔和深暖棕灰
        fill_ratio = 1.0 - self._progress
        if fill_ratio > 0.5:
            text_color = QColor("#ffffff")
        elif self._phase in ("short_break", "long_break"):
            text_color = QColor(t["text"])
        else:
            text_color = QColor(t.get("dial_empty_text", t["text"]))
        painter.setPen(text_color)
        font = QFont(self._font_family if self._font_family else _default_font_family())
        font.setPixelSize(int(radius * 0.56))
        font.setWeight(QFont.Weight.Normal)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 102)
        painter.setFont(font)
        painter.drawText(
            body_rect, Qt.AlignmentFlag.AlignCenter, self._time_text
        )

        painter.end()

    def _draw_leaf(self, painter, cx, top_y, leaf_color, stem_color, scale: float = 1.0):
        """Draw a two-leaf sprig with a rounded stem above the tomato body."""
        leaf = QColor(leaf_color)
        stem = QColor(stem_color)
        painter.setPen(Qt.PenStyle.NoPen)

        # 圆角果蒂
        painter.setBrush(stem)
        stem_w = 4.4 * scale
        stem_h = 16.5 * scale
        stem_top = 14.5 * scale
        painter.drawRoundedRect(
            QRectF(cx - stem_w / 2, top_y - stem_top, stem_w, stem_h),
            2.2 * scale,
            2.2 * scale,
        )

        # 两片叶子
        painter.setBrush(leaf)
        left_leaf = QPolygonF([
            QPointF(cx, top_y - 4.0 * scale),
            QPointF(cx - 20.0 * scale, top_y - 16.0 * scale),
            QPointF(cx - 4.0 * scale, top_y - 22.0 * scale),
        ])
        right_leaf = QPolygonF([
            QPointF(cx, top_y - 4.0 * scale),
            QPointF(cx + 20.0 * scale, top_y - 16.0 * scale),
            QPointF(cx + 4.0 * scale, top_y - 22.0 * scale),
        ])
        painter.drawPolygon(left_leaf)
        painter.drawPolygon(right_leaf)
