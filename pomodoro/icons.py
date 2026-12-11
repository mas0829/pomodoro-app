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


def _render_stroke_icon(color_hex: str, size: int, draw_fn) -> QIcon:
    """Shared high-DPI stroke icon helper using rounded Apple-thin line caps."""
    dpr = 2
    px = max(12, int(size))
    pixmap = QPixmap(px * dpr, px * dpr)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(float(dpr))

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(
        QColor(color_hex),
        1.4,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    draw_fn(painter, float(px), QColor(color_hex))
    painter.end()
    return QIcon(pixmap)


def build_clock_icon(color_hex: str, size: int = 15) -> QIcon:
    """绘制苹果风细线条时钟图标（番茄节奏）。"""
    def _draw(painter: QPainter, s: float, _color: QColor) -> None:
        c = s / 2.0
        r = s * 0.36
        painter.drawEllipse(QPointF(c, c), r, r)
        painter.drawLine(QPointF(c, c - r * 0.56), QPointF(c, c))
        painter.drawLine(QPointF(c, c), QPointF(c + r * 0.45, c + r * 0.16))

    return _render_stroke_icon(color_hex, size, _draw)


def build_bell_icon(color_hex: str, size: int = 15) -> QIcon:
    """绘制苹果风细线条铃铛图标（开番茄提醒）。"""
    def _draw(painter: QPainter, s: float, _color: QColor) -> None:
        c = s / 2.0
        path = QPainterPath()
        path.moveTo(s * 0.25, s * 0.68)
        path.cubicTo(s * 0.27, s * 0.38, s * 0.34, s * 0.22, c, s * 0.22)
        path.cubicTo(s * 0.66, s * 0.22, s * 0.73, s * 0.38, s * 0.75, s * 0.68)
        path.lineTo(s * 0.82, s * 0.73)
        path.lineTo(s * 0.18, s * 0.73)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(c, s * 0.14), QPointF(c, s * 0.21))
        painter.drawArc(
            QRectF(c - s * 0.09, s * 0.72, s * 0.18, s * 0.14),
            0,
            -180 * 16,
        )

    return _render_stroke_icon(color_hex, size, _draw)


def build_palette_icon(color_hex: str, size: int = 15) -> QIcon:
    """绘制苹果风细线条滑块/外观图标（外观与提示）。"""
    def _draw(painter: QPainter, s: float, color: QColor) -> None:
        # Three crisp horizontal sliders look cleaner at 15px than complex palettes
        rows = ((0.30, 0.38), (0.50, 0.66), (0.70, 0.44))
        for ry, kx in rows:
            y = s * ry
            r = s * 0.085
            painter.drawLine(QPointF(s * 0.16, y), QPointF(s * kx - r, y))
            painter.drawLine(QPointF(s * kx + r, y), QPointF(s * 0.84, y))
            painter.setBrush(color)
            painter.drawEllipse(QPointF(s * kx, y), r, r)
            painter.setBrush(Qt.BrushStyle.NoBrush)

    return _render_stroke_icon(color_hex, size, _draw)


def build_pulse_icon(color_hex: str, size: int = 15) -> QIcon:
    """绘制苹果风细线条心电脉冲图标（主动监测）。"""
    def _draw(painter: QPainter, s: float, _color: QColor) -> None:
        path = QPainterPath()
        path.moveTo(s * 0.12, s * 0.54)
        path.lineTo(s * 0.30, s * 0.54)
        path.lineTo(s * 0.41, s * 0.24)
        path.lineTo(s * 0.55, s * 0.76)
        path.lineTo(s * 0.67, s * 0.43)
        path.lineTo(s * 0.74, s * 0.54)
        path.lineTo(s * 0.88, s * 0.54)
        painter.drawPath(path)

    return _render_stroke_icon(color_hex, size, _draw)


def build_info_icon(color_hex: str, size: int = 15) -> QIcon:
    """绘制苹果风细线条信息圆圈图标（关于与更新）。"""
    def _draw(painter: QPainter, s: float, color: QColor) -> None:
        c = s / 2.0
        r = s * 0.36
        painter.drawEllipse(QPointF(c, c), r, r)
        painter.drawLine(QPointF(c, s * 0.46), QPointF(c, s * 0.68))
        painter.setBrush(color)
        painter.drawEllipse(QPointF(c, s * 0.33), 0.75, 0.75)
        painter.setBrush(Qt.BrushStyle.NoBrush)

    return _render_stroke_icon(color_hex, size, _draw)
