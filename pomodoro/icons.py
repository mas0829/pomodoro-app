from __future__ import annotations

"""High-DPI vector icons (Gemini-style multicolor sparkle & Apple-style thin gear)."""

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


def build_gemini_sparkle_icon(size: int = 16) -> QIcon:
    """绘制高分屏彩色 Gemini 四角星图标。"""
    dpr = 2
    px = max(12, int(size))
    pixmap = QPixmap(px * dpr, px * dpr)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(float(dpr))

    s = float(px)
    c = s / 2.0
    r = s * 0.45
    k = r * 0.16

    path = QPainterPath()
    path.moveTo(c, c - r)
    path.cubicTo(c, c - k, c + k, c, c + r, c)
    path.cubicTo(c + k, c, c, c + k, c, c + r)
    path.cubicTo(c, c + k, c - k, c, c - r, c)
    path.cubicTo(c - k, c, c, c - k, c, c - r)
    path.closeSubpath()

    gradient = QLinearGradient(c - r, c - r, c + r, c + r)
    gradient.setColorAt(0.0, QColor("#4285F4"))
    gradient.setColorAt(0.45, QColor("#9B72CB"))
    gradient.setColorAt(0.80, QColor("#D96570"))
    gradient.setColorAt(1.0, QColor("#F28B82"))

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawPath(path)
    painter.end()

    return QIcon(pixmap)


def build_calendar_icon(color_hex: str, size: int = 16) -> QIcon:
    """绘制适配明暗主题的苹果风细线条日历图标。"""
    dpr = 2
    px = max(12, int(size))
    pixmap = QPixmap(px * dpr, px * dpr)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(float(dpr))

    s = float(px)
    left = s * 0.16
    right = s * 0.84
    top = s * 0.24
    bottom = s * 0.84
    header_y = s * 0.44

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(
        QColor(color_hex),
        1.35,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    painter.drawRoundedRect(
        QRectF(left, top, right - left, bottom - top), 2.4, 2.4
    )
    painter.drawLine(QPointF(left, header_y), QPointF(right, header_y))
    painter.drawLine(QPointF(s * 0.34, s * 0.14), QPointF(s * 0.34, s * 0.30))
    painter.drawLine(QPointF(s * 0.66, s * 0.14), QPointF(s * 0.66, s * 0.30))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color_hex))
    painter.drawEllipse(QPointF(s * 0.37, s * 0.62), 1.0, 1.0)
    painter.drawEllipse(QPointF(s * 0.50, s * 0.62), 1.0, 1.0)
    painter.drawEllipse(QPointF(s * 0.63, s * 0.62), 1.0, 1.0)
    painter.end()

    return QIcon(pixmap)


def build_gear_icon(color_hex: str, size: int = 16) -> QIcon:
    """绘制适配明暗主题的苹果风细线条齿轮图标。"""
    dpr = 2
    px = max(12, int(size))
    pixmap = QPixmap(px * dpr, px * dpr)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(float(dpr))

    s = float(px)
    c = s / 2.0
    r_inner = s * 0.105
    r_body = s * 0.25
    r_tip = s * 0.40

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(
        QColor(color_hex),
        1.45,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    painter.drawEllipse(QPointF(c, c), r_body, r_body)
    painter.drawEllipse(QPointF(c, c), r_inner, r_inner)

    for i in range(8):
        angle = math.radians(i * 45.0)
        cos_a = math.cos(angle)
        sin_a = math.sin(angle)
        p1 = QPointF(c + r_body * cos_a, c + r_body * sin_a)
        p2 = QPointF(c + r_tip * cos_a, c + r_tip * sin_a)
        painter.drawLine(p1, p2)

    painter.end()

    return QIcon(pixmap)
