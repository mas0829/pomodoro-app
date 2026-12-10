from __future__ import annotations

"""Main window UI — 65% Pomodoro & 3-Tab Task Board + 35% Collapsible AI Dock."""

from datetime import date, datetime, timedelta
import html
import math
from typing import Any, Callable, Dict, List, Optional, Tuple

from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QContextMenuEvent,
    QCursor,
    QDesktopServices,
    QFontMetrics,
    QKeySequence,
    QMouseEvent,
    QMoveEvent,
    QPainter,
    QPalette,
    QResizeEvent,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .abort_dialog import AbortDialog
from .agent.engine import AgentEngine
from .agent.worker import AgentWorker
from .chat_panel import ChatPanel
from .core.pomodoro_service import PomodoroService, format_effect_digest
from .core.project_service import ProjectService
from .core.task_service import (
    TaskService,
    extract_time_hhmm,
    format_deadline_countdown,
    format_focus_duration,
    group_tasks_by_project,
    organize_todo_pool,
)
from .dial import TomatoDial
from .focus_capsule import FocusCapsuleWindow
from .gift_profile import (
    format_app_title,
    format_assistant_title,
    get_greeting_period,
)
from .icons import build_gear_icon, build_gemini_sparkle_icon
from .idle_confirm_dialog import IdleConfirmDialog
from .project_dialog import ProjectDialog
from .quotes import (
    format_quote_display,
    get_quote,
    is_late_night,
    should_reset_quote,
)
from .settings import BREAK_OPTIONS, FOCUS_OPTIONS
from .settings_dialog import SettingsDialog
from .theme import get_theme, theme_names
from .timer import Phase
from .welcome_dialog import WelcomeDialog

PHASE_LABEL = {
    "focus": "专注中",
    "short_break": "短休息",
    "long_break": "长休息",
    "idle": "空闲",
}

_REST_TIPS = (
    "站起来喝口水，远眺窗外 20 秒 🌿",
    "活动一下肩颈，把视线从屏幕移开一会 ☕",
    "深呼吸三次，什么也不想地放空一会儿 ✨",
    "伸个大懒腰，让大脑整理刚刚吸收的信息 🍃",
)


class _QuickAddLineEdit(QLineEdit):
    """Line edit notifying on focus in/out so secondary add controls reveal on demand."""

    focused_in = pyqtSignal()
    focused_out = pyqtSignal()

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        self.focused_in.emit()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.focused_out.emit()


def _greeting_text(now: Optional[datetime] = None) -> str:
    return get_greeting_period(now)


class _ClickableQuoteLabel(QLabel):
    """每日一句标签：支持点击轻柔切换下一张小纸条。"""

    clicked = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _DrawerGrabberButton(QPushButton):
    """iOS 风格居中圆角短横条抽屉把手：宽松点击热区，悬停柔和加深并微宽。"""

    def __init__(self, settings, parent=None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._hovered = False
        self.setObjectName("drawerGrabberBtn")
        self.setFlat(True)
        self.setFixedSize(72, 16)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("点击收起事项，只看番茄钟")

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        t = get_theme(self._settings.theme)
        color = QColor(t["muted"] if self._hovered else t["scrollbar_thumb"])
        w = 44.0 if self._hovered else 36.0
        h = 4.0
        x = (self.width() - w) / 2.0
        y = (self.height() - h) / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(x, y, w, h), 2.0, 2.0)
        painter.end()


class _FocusPulseDot(QWidget):
    """专注进行中的柔和同心呼吸光点，随主题强调色自适应。"""

    def __init__(self, settings, parent=None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._phase = 0.0
        self.setFixedSize(14, 14)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._on_step)

    def set_active(self, active: bool) -> None:
        self.setVisible(active)
        if active:
            self._phase = 0.0
            if not self._timer.isActive():
                self._timer.start()
            self.update()
        else:
            self._timer.stop()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def _on_step(self) -> None:
        self._phase = (self._phase + 0.12) % (2.0 * math.pi)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        base = QColor(get_theme(self._settings.theme)["accent"])
        wave = 0.5 - 0.5 * math.cos(self._phase)
        cx = self.width() / 2.0
        cy = self.height() / 2.0

        halo = QColor(base)
        halo.setAlpha(int(28 + 44 * wave))
        halo_r = 5.0 + 1.5 * wave
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(cx, cy), halo_r, halo_r)

        painter.setBrush(base)
        painter.drawEllipse(QPointF(cx, cy), 3.0, 3.0)
        painter.end()


class _InlineNameEdit(QLineEdit):
    """左上角称呼行内编辑框：回车或失焦保存，Esc 取消。"""

    committed = pyqtSignal()
    cancelled = pyqtSignal()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.committed.emit()


class _GreetingBox(QWidget):
    """左上角问候容器：称呼留空时悬停可轻柔浮现 '+ 称呼'。"""

    hover_changed = pyqtSignal(bool)

    def enterEvent(self, event) -> None:
        self.hover_changed.emit(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.hover_changed.emit(False)
        super().leaveEvent(event)


class _TaskDrawerWidget(QWidget):
    """待办/项目抽屉容器：通知鼠标移入/移出以便空闲时自动收起。"""

    mouse_entered = pyqtSignal()
    mouse_left = pyqtSignal()

    def enterEvent(self, event) -> None:
        self.mouse_entered.emit()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.mouse_left.emit()
        super().leaveEvent(event)


class _TodoRowWidget(QFrame):
    """Minimal inline task row: checkbox, priority mark, title, time badge, hover actions & 2px time bar."""

    toggled = pyqtSignal(int, bool)
    delete_clicked = pyqtSignal(int)
    project_clicked = pyqtSignal(int, object)
    priority_clicked = pyqtSignal(int, object)
    double_clicked = pyqtSignal(int)

    def __init__(
        self,
        task: Dict[str, Any],
        is_child: bool = False,
        is_selected: bool = False,
        is_focusing: bool = False,
        is_dimmed: bool = False,
        focus_ratio: float = 0.0,
        show_project_dot: bool = False,
        theme_key: str = "sakura_mist",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.task_id = int(task["id"])
        is_done = task["status"] == "done"
        prio = int(task.get("priority", 2))
        self._is_done = is_done
        self._priority = prio
        self._is_focusing = bool(is_focusing)
        self._menu_open = False
        self._focus_ratio = max(0.0, min(1.0, float(focus_ratio)))
        self._theme_key = theme_key
        theme_tokens = get_theme(theme_key)

        if is_focusing or is_selected:
            self.setObjectName("todoRowActive")
        else:
            self.setObjectName("todoRow")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 8, 7)
        layout.setSpacing(7)

        if is_child:
            indent = QLabel("↳")
            indent.setStyleSheet("color: #8E8E93; background: transparent;")
            layout.addWidget(indent)

        self.checkbox = QCheckBox()
        self.checkbox.setChecked(is_done)
        self.checkbox.toggled.connect(
            lambda checked: self.toggled.emit(self.task_id, checked)
        )
        layout.addWidget(self.checkbox)

        p_name = str(task.get("project_name") or "").strip()
        p_color = str(task.get("project_color") or "#0071E3")
        if show_project_dot and p_name:
            dot_lbl = QLabel("●")
            dot_lbl.setStyleSheet(
                f"color: {p_color}; font-size: 9px; background: transparent;"
            )
            dot_lbl.setToolTip(f"所属项目：{p_name}")
            layout.addWidget(dot_lbl)

        if not is_done and prio == 1:
            exclaim_btn = QPushButton("!")
            exclaim_btn.setObjectName("prioExclaimBtn")
            exclaim_btn.setFlat(True)
            exclaim_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            exclaim_btn.setToolTip("高优先级（点击调整优先级）")
            exclaim_btn.clicked.connect(
                lambda checked=False, btn=exclaim_btn: self.priority_clicked.emit(
                    self.task_id, btn
                )
            )
            layout.addWidget(exclaim_btn)

        title_lbl = QLabel(task["title"])
        title_lbl.setWordWrap(False)
        self._title_lbl = title_lbl
        if is_done:
            font = title_lbl.font()
            font.setStrikeOut(True)
            title_lbl.setFont(font)
            title_lbl.setStyleSheet("color: #8E8E93; background: transparent;")
        elif is_dimmed:
            title_lbl.setStyleSheet("color: #9A9AA0; background: transparent;")
        elif prio == 3:
            title_lbl.setStyleSheet(
                f"color: {theme_tokens['muted']}; background: transparent;"
            )
            title_lbl.setToolTip("低优先级")
        else:
            title_lbl.setStyleSheet("background: transparent;")
        layout.addWidget(title_lbl, stretch=1)

        if is_focusing:
            focusing_lbl = QLabel("专注中")
            focusing_lbl.setObjectName("focusingTag")
            layout.addWidget(focusing_lbl)

        if task.get("is_carried_over"):
            carry_lbl = QLabel("启动一下")
            carry_lbl.setObjectName("carryTag")
            layout.addWidget(carry_lbl)

        actual_mins = int(task.get("actual_focus_minutes") or 0)
        today_mins = int(task.get("today_focus_minutes") or 0)
        done_pomos = int(task.get("completed_pomodoros") or 0)
        if actual_mins > 0 or done_pomos > 0:
            badge_text = (
                format_focus_duration(actual_mins)
                if actual_mins > 0
                else f"🍅×{done_pomos}"
            )
            time_badge = QLabel(badge_text)
            time_badge.setObjectName("focusTimeBadge")
            if actual_mins > 0:
                time_badge.setToolTip(
                    f"累计专注 {actual_mins} 分钟 · 今日 {today_mins} 分钟 · 已完成 {done_pomos} 个番茄"
                )
            else:
                time_badge.setToolTip(f"已完成 {done_pomos} 个番茄")
            layout.addWidget(time_badge)

        if is_done:
            hhmm, full_ts = extract_time_hhmm(task.get("completed_at"))
            if hhmm:
                time_lbl = QLabel(hhmm)
                time_lbl.setObjectName("completedTimeLabel")
                time_lbl.setToolTip(f"完成于 {full_ts}")
                layout.addWidget(time_lbl)

        prio_labels = {1: "高优 ▾", 2: "中优 ▾", 3: "低优 ▾"}
        self._prio_btn = QPushButton(prio_labels.get(prio, "中优 ▾"))
        self._prio_btn.setObjectName("rowPrioBtn")
        self._prio_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._prio_btn.setToolTip("点击调整优先级")
        self._prio_btn.setVisible(False)
        self._prio_btn.clicked.connect(
            lambda: self.priority_clicked.emit(self.task_id, self._prio_btn)
        )
        layout.addWidget(self._prio_btn)

        self._proj_btn = QPushButton(f"● {p_name} ▾" if p_name else "+ 项目")
        self._proj_btn.setObjectName("rowProjectBtn")
        self._proj_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if p_name:
            self._proj_btn.setStyleSheet(
                f"QPushButton#rowProjectBtn {{ color: {p_color}; }}"
            )
            self._proj_btn.setToolTip("点击切换所属项目或移出")
        else:
            self._proj_btn.setToolTip("点击归入项目")
        self._proj_btn.setVisible(False)
        self._proj_btn.clicked.connect(
            lambda: self.project_clicked.emit(self.task_id, self._proj_btn)
        )
        layout.addWidget(self._proj_btn)

        del_btn = QPushButton("×")
        del_btn.setObjectName("rowDeleteBtn")
        if is_focusing:
            del_btn.setEnabled(False)
            del_btn.setToolTip("专注中不可移除")
        else:
            del_btn.setToolTip("移入回收站（保留 3 天）")
        del_btn.clicked.connect(lambda: self.delete_clicked.emit(self.task_id))
        layout.addWidget(del_btn)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._focus_ratio <= 0.0:
            return
        avail_w = max(0.0, float(self.width()) - 20.0)
        if avail_w <= 4.0:
            return
        bar_w = max(12.0, min(avail_w, avail_w * self._focus_ratio))
        bar_color = QColor(get_theme(self._theme_key)["tomato_accent"])
        if self._is_done:
            bar_color.setAlpha(48)
        elif self._theme_key == "dark":
            bar_color.setAlpha(110)
        else:
            bar_color.setAlpha(82)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bar_color)
        painter.drawRoundedRect(
            QRectF(10.0, float(self.height()) - 3.0, bar_w, 2.0),
            1.0,
            1.0,
        )
        painter.end()

    def set_visual_state(self, is_selected: bool, is_dimmed: bool) -> None:
        """Update row highlight and dimmed title in place without rebuilding the list."""
        target_obj = "todoRowActive" if (self._is_focusing or is_selected) else "todoRow"
        if self.objectName() != target_obj:
            self.setObjectName(target_obj)
            self.style().unpolish(self)
            self.style().polish(self)
        if self._is_done:
            return
        if is_dimmed:
            self._title_lbl.setStyleSheet("color: #9A9AA0; background: transparent;")
        elif self._priority == 3:
            muted = get_theme(self._theme_key)["muted"]
            self._title_lbl.setStyleSheet(f"color: {muted}; background: transparent;")
        else:
            self._title_lbl.setStyleSheet("background: transparent;")

    def mouseDoubleClickEvent(self, event) -> None:
        if (
            not self._is_done
            and event.button() == Qt.MouseButton.LeftButton
        ):
            child = self.childAt(event.position().toPoint())
            if not isinstance(child, (QCheckBox, QPushButton)):
                self.double_clicked.emit(self.task_id)
                event.accept()
                return
        super().mouseDoubleClickEvent(event)

    def set_menu_open(self, opened: bool) -> None:
        self._menu_open = bool(opened)
        if not opened and not self.underMouse():
            self._prio_btn.setVisible(False)
            self._proj_btn.setVisible(False)

    def enterEvent(self, event) -> None:
        if not self._is_done:
            self._prio_btn.setVisible(True)
            self._proj_btn.setVisible(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if not self._menu_open:
            self._prio_btn.setVisible(False)
            self._proj_btn.setVisible(False)
        super().leaveEvent(event)


class _HistoryRowWidget(QWidget):
    """Completed history task row with '放回待办' and '×' actions."""

    restore_todo_clicked = pyqtSignal(int)
    delete_clicked = pyqtSignal(int)

    def __init__(self, task: Dict[str, Any], parent=None) -> None:
        super().__init__(parent)
        self.task_id = int(task["id"])
        self.setObjectName("historyRow")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 8, 6)
        layout.setSpacing(8)

        title_lbl = QLabel(f"✓ {task['title']}")
        title_lbl.setStyleSheet("background: transparent;")
        layout.addWidget(title_lbl, stretch=1)

        done_pomos = int(task.get("completed_pomodoros") or 0)
        if done_pomos > 0:
            pomo_lbl = QLabel(f"🍅×{done_pomos}")
            pomo_lbl.setObjectName("pomoBadge")
            layout.addWidget(pomo_lbl)

        hhmm, full_ts = extract_time_hhmm(task.get("completed_at"))
        if hhmm:
            time_lbl = QLabel(hhmm)
            time_lbl.setObjectName("completedTimeLabel")
            time_lbl.setToolTip(f"完成于 {full_ts}")
            layout.addWidget(time_lbl)

        put_back_btn = QPushButton("放回待办")
        put_back_btn.setObjectName("rowActionBtn")
        put_back_btn.clicked.connect(
            lambda: self.restore_todo_clicked.emit(self.task_id)
        )
        layout.addWidget(put_back_btn)

        del_btn = QPushButton("×")
        del_btn.setObjectName("rowDeleteBtn")
        del_btn.setToolTip("移入回收站（保留 3 天）")
        del_btn.clicked.connect(lambda: self.delete_clicked.emit(self.task_id))
        layout.addWidget(del_btn)


class _TrashRowWidget(QWidget):
    """Trash task row with retention countdown, '恢复', and '彻底删除'."""

    restore_clicked = pyqtSignal(int)
    hard_delete_clicked = pyqtSignal(int)

    def __init__(self, task: Dict[str, Any], parent=None) -> None:
        super().__init__(parent)
        self.task_id = int(task["id"])
        self.setObjectName("trashRow")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 8, 6)
        layout.setSpacing(8)

        orig_label = "已完成" if task["status"] == "done" else "待办"
        title_lbl = QLabel(task["title"])
        title_lbl.setStyleSheet("background: transparent;")
        layout.addWidget(title_lbl, stretch=1)

        state_lbl = QLabel(f"原:{orig_label}")
        state_lbl.setObjectName("statsPill")
        layout.addWidget(state_lbl)

        ttl_lbl = QLabel(str(task.get("remaining_label") or "即将清理"))
        ttl_lbl.setObjectName("carryTag")
        layout.addWidget(ttl_lbl)

        restore_btn = QPushButton("恢复")
        restore_btn.setObjectName("rowActionBtn")
        restore_btn.clicked.connect(lambda: self.restore_clicked.emit(self.task_id))
        layout.addWidget(restore_btn)

        purge_btn = QPushButton("彻底删除")
        purge_btn.setObjectName("rowDeleteBtn")
        purge_btn.clicked.connect(
            lambda: self.hard_delete_clicked.emit(self.task_id)
        )
        layout.addWidget(purge_btn)


_DOC_ICON = {
    "yinxiang": "🐘",
    "tencent_doc": "📄",
    "web": "🔗",
}


class _ProjectCardWidget(QFrame):
    """Compact macOS card showing project progress, real focus time, and Yinxiang/Tencent-Doc links."""

    filter_clicked = pyqtSignal(int)
    copy_report_clicked = pyqtSignal(int, object)
    weekly_report_clicked = pyqtSignal(int)
    edit_clicked = pyqtSignal(int)
    delete_clicked = pyqtSignal(int)

    def __init__(self, project: Dict[str, Any], parent=None) -> None:
        super().__init__(parent)
        self.project_id = int(project["id"])
        self.setObjectName("projectCard")
        self._copy_feedback_timer = QTimer(self)
        self._copy_feedback_timer.setSingleShot(True)
        self._copy_feedback_timer.timeout.connect(self._restore_more_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(6)

        # Header
        hdr = QHBoxLayout()
        hdr.setSpacing(8)
        dot = QLabel()
        dot.setFixedSize(10, 10)
        color = str(project.get("color") or "#0071E3")
        dot.setStyleSheet(f"background-color: {color}; border-radius: 5px;")
        hdr.addWidget(dot)

        name_lbl = QLabel(str(project["name"]))
        name_lbl.setStyleSheet("font-size: 14px; font-weight: 500; background: transparent;")
        hdr.addWidget(name_lbl)

        status = project.get("status", "active")
        if status != "active":
            st_lbl = QLabel("已暂停" if status == "paused" else "已归档")
            st_lbl.setObjectName("statsPill")
            hdr.addWidget(st_lbl)

        hdr.addStretch()
        if project.get("target_date"):
            t_lbl = QLabel(f"目标 {project['target_date']}")
            t_lbl.setStyleSheet("font-size: 11px; color: #6E6E73; background: transparent;")
            hdr.addWidget(t_lbl)
        layout.addLayout(hdr)

        if project.get("notes"):
            notes_lbl = QLabel(str(project["notes"]))
            notes_lbl.setWordWrap(True)
            notes_lbl.setStyleSheet("font-size: 12px; color: #6E6E73; background: transparent;")
            layout.addWidget(notes_lbl)

        # Progress bar + compact single-line footer (stats + direct actions + overflow menu)
        total = int(project.get("total_tasks") or 0)
        done = int(project.get("done_tasks") or 0)
        pomos = int(project.get("completed_pomodoros") or 0)
        mins = int(project.get("focus_minutes") or 0)

        pbar = QProgressBar()
        pbar.setObjectName("projectProgress")
        pbar.setTextVisible(False)
        pbar.setRange(0, max(1, total))
        pbar.setValue(done if total > 0 else 0)
        layout.addWidget(pbar)

        # External doc links (Yinxiang / Tencent Docs / Web)
        links = project.get("links") or []
        if links:
            links_row = QHBoxLayout()
            links_row.setContentsMargins(0, 0, 0, 0)
            links_row.setSpacing(6)
            for lk in links[:4]:
                icon = _DOC_ICON.get(lk.get("source_type", "web"), "🔗")
                btn = QPushButton(f"{icon} {lk['title']}")
                btn.setObjectName("docLinkBtn")
                url = str(lk.get("url") or "")
                btn.setToolTip(f"打开文档：{url}")
                btn.clicked.connect(
                    lambda checked=False, u=url: QDesktopServices.openUrl(QUrl(u))
                )
                links_row.addWidget(btn)
            links_row.addStretch()
            layout.addLayout(links_row)

        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(0, 0, 0, 0)
        footer_row.setSpacing(4)

        stats_lbl = QLabel(
            f"完成 {done}/{total} 项 · 🍅 {pomos} 颗 · 专注 {mins} 分钟"
        )
        stats_lbl.setMinimumWidth(0)
        stats_lbl.setStyleSheet("font-size: 12px; color: #6E6E73; background: transparent;")
        footer_row.addWidget(stats_lbl, alignment=Qt.AlignmentFlag.AlignVCenter)
        footer_row.addStretch()

        filter_btn = QPushButton("查看待办")
        filter_btn.setObjectName("projectCardPrimaryBtn")
        filter_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        filter_btn.setToolTip("在「待办」中仅看该项目的事项")
        filter_btn.clicked.connect(lambda: self.filter_clicked.emit(self.project_id))
        footer_row.addWidget(filter_btn)

        edit_btn = QPushButton("编辑")
        edit_btn.setObjectName("projectCardGhostBtn")
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.clicked.connect(lambda: self.edit_clicked.emit(self.project_id))
        footer_row.addWidget(edit_btn)

        self._more_btn = QPushButton("⋯")
        self._more_btn.setObjectName("projectCardGhostBtn")
        self._more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._more_btn.setToolTip("复制战报、AI 写周报、删除项目")
        self._more_btn.clicked.connect(self._open_more_menu)
        footer_row.addWidget(self._more_btn)

        layout.addLayout(footer_row)

    def _open_more_menu(self) -> None:
        menu = QMenu(self)
        act_copy = QAction("复制进展战报", menu)
        act_copy.triggered.connect(
            lambda checked=False: self.copy_report_clicked.emit(self.project_id, self)
        )
        menu.addAction(act_copy)

        act_ai = QAction("AI 写周报", menu)
        act_ai.triggered.connect(
            lambda checked=False: self.weekly_report_clicked.emit(self.project_id)
        )
        menu.addAction(act_ai)

        menu.addSeparator()
        act_del = QAction("删除项目", menu)
        act_del.triggered.connect(
            lambda checked=False: self.delete_clicked.emit(self.project_id)
        )
        menu.addAction(act_del)

        menu.exec(self._more_btn.mapToGlobal(self._more_btn.rect().bottomLeft()))

    def flash_copied(self) -> None:
        self._more_btn.setText("✓ 已复制")
        self._copy_feedback_timer.start(1800)

    def _restore_more_btn(self) -> None:
        self._more_btn.setText("⋯")


class MainWindow(QWidget):
    theme_changed = pyqtSignal(str)
    branding_changed = pyqtSignal()

    def __init__(
        self,
        timer_engine,
        task_service: TaskService,
        pomodoro_service: PomodoroService,
        settings: Any,
        agent_engine: Optional[AgentEngine] = None,
        on_open_settings: Optional[Callable[[], None]] = None,
        project_service: Optional[ProjectService] = None,
    ) -> None:
        super().__init__()
        self._engine = timer_engine
        self._tasks = task_service
        self._projects = project_service or ProjectService(task_service._db)
        self._pomodoro = pomodoro_service
        self._settings = settings
        self._agent_engine = agent_engine
        self._on_open_settings_cb = on_open_settings

        self._on_close = None
        self._bound_task_id: Optional[int] = None
        self._selected_project_id: Optional[int] = None
        self._filter_project_id: Optional[int] = None
        self._active_worker: Optional[AgentWorker] = None
        self._pending_agent_queue: List[Dict[str, Any]] = []
        self._has_unread_alert = False
        self._current_tab = 0
        self._last_main_tab = 0
        self._todo_count = 0
        self._project_count = 0
        self._trash_count = 0
        self._today_done_count = 0
        self._add_menu_open = False
        self._editing_name = False
        self._greeting_hovered = False
        self._mini_mode = "none"
        self._last_phase = Phase.IDLE
        self._in_focus_mode = False
        self._in_capsule_mode = False
        self._focus_hovered = False
        self._focus_overlay_target_visible = False
        self._break_expanded = False
        self._break_temp_top = False
        self._rest_tip_index = 0
        self._saved_normal_geometry = None
        self._saved_was_maximized = False
        self._saved_splitter_sizes = None
        self._saved_focus_top = bool(settings.focus_always_on_top)
        self._focus_drag_offset: Optional[QPoint] = None
        self._encourage_index = 0
        self._encourage_timer = QTimer(self)
        self._encourage_timer.setSingleShot(True)
        self._encourage_timer.timeout.connect(self._hide_encouragement)
        self._pos_save_timer = QTimer(self)
        self._pos_save_timer.setSingleShot(True)
        self._pos_save_timer.setInterval(300)
        self._pos_save_timer.timeout.connect(self._persist_focus_window_pos)
        self._drawer_auto_collapse_timer = QTimer(self)
        self._drawer_auto_collapse_timer.setSingleShot(True)
        self._drawer_auto_collapse_timer.setInterval(600)
        self._drawer_auto_collapse_timer.timeout.connect(
            self._on_drawer_auto_collapse_timeout
        )
        self._capsule = FocusCapsuleWindow()
        now_init = datetime.now()
        self._quote_offset = 0
        self._quote_date = now_init.date()
        self._quote_late_night = is_late_night(now_init)
        self._last_greeting_period = _greeting_text(now_init)
        self._last_sync_date = now_init.date()

        self.setWindowTitle(format_app_title(self._current_user_name()))
        self.resize(int(settings.window_width), int(settings.window_height))
        self.setMinimumSize(900, 640)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        self._sync_window_bg_palette()

        self._build_ui()
        self._connect_signals()
        self.refresh_all()

    def set_agent_engine(self, agent_engine: AgentEngine) -> None:
        self._agent_engine = agent_engine

    def set_close_handler(self, handler) -> None:
        self._on_close = handler

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._on_close is not None:
            self._on_close(event)
        else:
            self.hide_capsule()
            super().closeEvent(event)

    # ------------------------------------------------------------------
    # Thread-safe callbacks injected into ToolExecutor (called in worker thread)
    # ------------------------------------------------------------------
    def worker_emit_data_changed(self) -> None:
        if self._active_worker is not None:
            self._active_worker.data_changed.emit()

    def worker_emit_start_pomodoro(self, task_id: int, minutes: int) -> None:
        if self._active_worker is not None:
            self._active_worker.start_pomodoro_requested.emit(int(task_id), int(minutes))

    def worker_request_confirm(self, description: str) -> bool:
        if self._active_worker is not None:
            return self._active_worker.request_confirm(description)
        return False

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(16, 16, 16, 16)
        root_layout.setSpacing(12)
        self._root_layout = root_layout

        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        self._splitter.setChildrenCollapsible(False)

        # Left Panel (~65%)
        left_card = QFrame()
        left_card.setObjectName("cardPanel")
        self._left_card = left_card
        left_layout = QVBoxLayout(left_card)
        self._left_layout = left_layout
        left_layout.setContentsMargins(24, 20, 24, 18)
        left_layout.setSpacing(12)

        # Top Bar (hidden during focused mini-window mode)
        self.top_bar_widget = QWidget()
        self.top_bar_widget.setObjectName("transparentContainer")
        top_bar = QHBoxLayout(self.top_bar_widget)
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.setSpacing(6)

        greeting_box = _GreetingBox()
        greeting_box.setObjectName("transparentContainer")
        greeting_box.hover_changed.connect(self._on_greeting_hover_changed)
        greeting_col = QVBoxLayout(greeting_box)
        greeting_col.setContentsMargins(0, 0, 0, 0)
        greeting_col.setSpacing(2)

        greeting_line = QHBoxLayout()
        greeting_line.setContentsMargins(0, 0, 0, 0)
        greeting_line.setSpacing(0)

        self.greeting_label = QPushButton(_greeting_text())
        self.greeting_label.setObjectName("greetingTitleBtn")
        self.greeting_label.setFlat(True)
        self.greeting_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.greeting_label.setToolTip("点击查看欢迎寄语")
        self.greeting_label.clicked.connect(self.open_welcome_dialog)
        greeting_line.addWidget(self.greeting_label)

        self.greeting_name_btn = QPushButton()
        self.greeting_name_btn.setObjectName("greetingNameBtn")
        self.greeting_name_btn.setFlat(True)
        self.greeting_name_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.greeting_name_btn.setToolTip("点击直接修改称呼")
        self.greeting_name_btn.clicked.connect(self._begin_inline_name_edit)
        greeting_line.addWidget(self.greeting_name_btn)

        self.greeting_name_edit = _InlineNameEdit()
        self.greeting_name_edit.setObjectName("greetingNameEdit")
        self.greeting_name_edit.setMaxLength(20)
        self.greeting_name_edit.setMaximumWidth(180)
        self.greeting_name_edit.setPlaceholderText("输入称呼，回车确认")
        self.greeting_name_edit.setVisible(False)
        self.greeting_name_edit.returnPressed.connect(self._commit_inline_name_edit)
        self.greeting_name_edit.committed.connect(self._commit_inline_name_edit)
        self.greeting_name_edit.cancelled.connect(self._cancel_inline_name_edit)
        greeting_line.addWidget(self.greeting_name_edit)
        greeting_line.addStretch()

        greeting_col.addLayout(greeting_line)
        self._refresh_greeting_widgets(self._last_greeting_period)

        self.stats_pill = QLabel(
            f"{date.today().strftime('%m月%d日')} · 今日 0 番茄 · 0 分钟"
        )
        self.stats_pill.setObjectName("greetingSubline")
        greeting_col.addWidget(self.stats_pill)

        top_bar.addWidget(greeting_box)
        top_bar.addStretch()

        self.sidebar_toggle_btn = QPushButton("搭子")
        self.sidebar_toggle_btn.setObjectName("companionToggleBtn")
        self.sidebar_toggle_btn.setCheckable(True)
        self.sidebar_toggle_btn.setIcon(build_gemini_sparkle_icon(16))
        self.sidebar_toggle_btn.setIconSize(QSize(16, 16))
        self.sidebar_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sidebar_toggle_btn.setToolTip(
            f"展开或收起{format_assistant_title(self._current_user_name())}"
        )
        top_bar.addWidget(self.sidebar_toggle_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.top_menu_btn = QPushButton()
        self.top_menu_btn.setObjectName("topMenuBtn")
        self.top_menu_btn.setIconSize(QSize(16, 16))
        self.top_menu_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.top_menu_btn.setToolTip("换肤、设置与欢迎卡")
        self.top_menu_btn.clicked.connect(self._on_top_menu_clicked)
        top_bar.addWidget(self.top_menu_btn, alignment=Qt.AlignmentFlag.AlignVCenter)

        left_layout.addWidget(self.top_bar_widget)

        # Centered Focus Banner / Target Picker + 6s Positive Encouragement + Idle-Only Duration Pills
        self.focus_banner_widget = QWidget()
        self.focus_banner_widget.setObjectName("transparentContainer")
        self.focus_banner_widget.setMinimumHeight(18)
        fb_layout = QHBoxLayout(self.focus_banner_widget)
        fb_layout.setContentsMargins(0, 0, 0, 0)
        fb_layout.setSpacing(5)
        fb_layout.addStretch()

        self.focus_pulse_dot = _FocusPulseDot(self._settings)
        self.focus_pulse_dot.setVisible(False)
        fb_layout.addWidget(
            self.focus_pulse_dot, alignment=Qt.AlignmentFlag.AlignVCenter
        )

        self.focus_banner = QLabel("准备专注 ·")
        self.focus_banner.setObjectName("focusBanner")
        self.focus_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.focus_banner.setWordWrap(False)
        fb_layout.addWidget(self.focus_banner)

        self.focus_target_btn = QPushButton("自由专注 ▾")
        self.focus_target_btn.setObjectName("focusTargetBtn")
        self.focus_target_btn.setFlat(True)
        self.focus_target_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.focus_target_btn.setToolTip("点击选择或新建专注事项")
        self.focus_target_btn.clicked.connect(self._on_focus_target_clicked)
        fb_layout.addWidget(self.focus_target_btn)

        fb_layout.addStretch()
        left_layout.addWidget(self.focus_banner_widget)

        self.encourage_label = QLabel()
        self.encourage_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.encourage_label.setWordWrap(True)
        self.encourage_label.setStyleSheet(
            "color: #6E6E73; font-size: 12px; background: transparent; padding: 0px 8px;"
        )
        self.encourage_label.setVisible(False)
        left_layout.addWidget(self.encourage_label)

        self.duration_bar = QWidget()
        self.duration_bar.setObjectName("transparentContainer")
        dur_layout = QHBoxLayout(self.duration_bar)
        dur_layout.setContentsMargins(0, 0, 0, 0)
        dur_layout.setSpacing(8)
        dur_layout.addStretch()

        self.focus_pill_btn = QPushButton()
        self.focus_pill_btn.setObjectName("applePillSelect")
        self.focus_pill_btn.setToolTip("点击切换专注时长（最高 60 分钟）")
        self.focus_pill_btn.clicked.connect(self._open_focus_duration_menu)
        dur_layout.addWidget(self.focus_pill_btn)

        self.break_pill_btn = QPushButton()
        self.break_pill_btn.setObjectName("applePillSelect")
        self.break_pill_btn.setToolTip("点击切换短休息时长")
        self.break_pill_btn.clicked.connect(self._open_break_duration_menu)
        dur_layout.addWidget(self.break_pill_btn)
        dur_layout.addStretch()
        left_layout.addWidget(self.duration_bar)

        # Expanded-Break Slim Top Strip (visible only during break + '处理待办' mode)
        self.break_strip_widget = QFrame()
        self.break_strip_widget.setObjectName("breakStrip")
        bs_layout = QHBoxLayout(self.break_strip_widget)
        bs_layout.setContentsMargins(12, 8, 10, 8)
        bs_layout.setSpacing(10)

        self.break_strip_title = QLabel("☕ 短休息 · 05:00")
        self.break_strip_title.setObjectName("breakStripTitle")
        bs_layout.addWidget(self.break_strip_title)

        self.break_strip_progress = QProgressBar()
        self.break_strip_progress.setObjectName("breakProgress")
        self.break_strip_progress.setTextVisible(False)
        self.break_strip_progress.setRange(0, 1000)
        self.break_strip_progress.setValue(0)
        bs_layout.addWidget(self.break_strip_progress, stretch=1)

        collapse_break_btn = QPushButton("收起休息卡")
        collapse_break_btn.setObjectName("toolbarBtn")
        collapse_break_btn.clicked.connect(self._on_collapse_break_card)
        bs_layout.addWidget(collapse_break_btn)

        strip_skip_btn = QPushButton("跳过休息")
        strip_skip_btn.setObjectName("applePillSelect")
        strip_skip_btn.clicked.connect(self._engine.skip)
        bs_layout.addWidget(strip_skip_btn)

        self.break_strip_widget.setVisible(False)
        left_layout.addWidget(self.break_strip_widget)

        # Compact Soothing Break Rest Card (default break view: 300x214 frameless card)
        self.break_card_widget = QWidget()
        self.break_card_widget.setObjectName("transparentContainer")
        bc_layout = QVBoxLayout(self.break_card_widget)
        bc_layout.setContentsMargins(4, 6, 4, 4)
        bc_layout.setSpacing(8)

        self.break_card_title = QLabel("☕ 短休息")
        self.break_card_title.setObjectName("breakCardTitle")
        self.break_card_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bc_layout.addWidget(self.break_card_title)

        self.break_time_label = QLabel("05:00")
        self.break_time_label.setObjectName("breakTimeLabel")
        self.break_time_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bc_layout.addWidget(self.break_time_label)

        self.break_card_progress = QProgressBar()
        self.break_card_progress.setObjectName("breakProgress")
        self.break_card_progress.setTextVisible(False)
        self.break_card_progress.setRange(0, 1000)
        self.break_card_progress.setValue(0)
        bc_layout.addWidget(self.break_card_progress)

        self.break_tip_label = QLabel(_REST_TIPS[0])
        self.break_tip_label.setObjectName("breakTipLabel")
        self.break_tip_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.break_tip_label.setWordWrap(True)
        bc_layout.addWidget(self.break_tip_label)

        bc_actions = QHBoxLayout()
        bc_actions.setSpacing(10)
        bc_actions.addStretch()

        self.break_card_skip_btn = QPushButton("跳过休息")
        self.break_card_skip_btn.setMinimumWidth(96)
        self.break_card_skip_btn.clicked.connect(self._engine.skip)
        bc_actions.addWidget(self.break_card_skip_btn)

        self.break_expand_btn = QPushButton("处理待办")
        self.break_expand_btn.setObjectName("applePillSelect")
        self.break_expand_btn.setMinimumWidth(96)
        self.break_expand_btn.clicked.connect(self._on_expand_break_workspace)
        bc_actions.addWidget(self.break_expand_btn)

        bc_actions.addStretch()
        bc_layout.addLayout(bc_actions)
        self.break_card_widget.setVisible(False)
        left_layout.addWidget(self.break_card_widget)

        # Dial
        self.dial = TomatoDial(self._settings)
        self.dial.set_time_text(f"{int(self._settings.focus_minutes):02d}:00")
        left_layout.addWidget(self.dial, stretch=2)

        # Dynamic 1-2 Controls
        self.controls_widget = QWidget()
        self.controls_widget.setObjectName("transparentContainer")
        controls = QHBoxLayout(self.controls_widget)
        controls.setContentsMargins(0, 4, 0, 0)
        controls.setSpacing(12)
        controls.addStretch()
        self.start_btn = QPushButton("开始专注")
        self.start_btn.setObjectName("primaryButton")
        self.start_btn.setMinimumWidth(140)

        self.pause_btn = QPushButton("暂停")
        self.pause_btn.setMinimumWidth(92)

        self.abort_btn = QPushButton("不继续")
        self.abort_btn.setObjectName("dangerButton")
        self.abort_btn.setMinimumWidth(92)

        self.skip_break_btn = QPushButton("跳过休息")
        self.skip_break_btn.setMinimumWidth(130)

        for btn in (
            self.start_btn,
            self.skip_break_btn,
        ):
            controls.addWidget(btn)
        controls.addStretch()
        left_layout.addWidget(self.controls_widget)

        # Task Section Container (hidden during focused mini-window mode)
        self.task_section_widget = _TaskDrawerWidget()
        self.task_section_widget.setObjectName("transparentContainer")
        self.task_section_widget.mouse_entered.connect(self._on_drawer_mouse_entered)
        self.task_section_widget.mouse_left.connect(self._on_drawer_mouse_left)
        task_section_layout = QVBoxLayout(self.task_section_widget)
        task_section_layout.setContentsMargins(0, 4, 0, 0)
        task_section_layout.setSpacing(6)

        # iOS-style Centered Drawer Grabber Handle
        grabber_row = QHBoxLayout()
        grabber_row.setContentsMargins(0, 0, 0, 0)
        grabber_row.addStretch()
        self.collapse_task_btn = _DrawerGrabberButton(self._settings)
        self.collapse_task_btn.clicked.connect(self._on_toggle_task_panel)
        grabber_row.addWidget(self.collapse_task_btn)
        grabber_row.addStretch()
        task_section_layout.addLayout(grabber_row)

        # Flat 2-Tab Header (待办 / 项目) + Right '⋯' Overflow + Sub-page iOS Back Bar
        self.main_tab_bar_widget = QWidget()
        self.main_tab_bar_widget.setObjectName("transparentContainer")
        main_nav_layout = QHBoxLayout(self.main_tab_bar_widget)
        main_nav_layout.setContentsMargins(0, 0, 0, 0)
        main_nav_layout.setSpacing(4)

        self.todo_tab_btn = QPushButton("待办")
        self.todo_tab_btn.setObjectName("flatTabBtnActive")
        self.todo_tab_btn.setFlat(True)
        self.todo_tab_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.todo_tab_btn.setToolTip("查看当前待办清单")
        self.todo_tab_btn.clicked.connect(lambda: self._switch_task_tab(0))
        main_nav_layout.addWidget(self.todo_tab_btn)

        self.projects_tab_btn = QPushButton("项目")
        self.projects_tab_btn.setObjectName("flatTabBtn")
        self.projects_tab_btn.setFlat(True)
        self.projects_tab_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.projects_tab_btn.setToolTip("管理项目、目标与关联文档")
        self.projects_tab_btn.clicked.connect(lambda: self._switch_task_tab(1))
        main_nav_layout.addWidget(self.projects_tab_btn)

        main_nav_layout.addStretch()

        self.todo_sort_btn = QPushButton("按项目 ▾")
        self.todo_sort_btn.setObjectName("todoSortBtn")
        self.todo_sort_btn.setFlat(True)
        self.todo_sort_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.todo_sort_btn.setToolTip("切换待办视图与排序方式")
        self.todo_sort_btn.clicked.connect(self._open_todo_sort_menu)
        self._sync_todo_sort_btn()
        main_nav_layout.addWidget(
            self.todo_sort_btn, alignment=Qt.AlignmentFlag.AlignVCenter
        )

        self.projects_tab_actions = QWidget()
        self.projects_tab_actions.setObjectName("transparentContainer")
        pta_layout = QHBoxLayout(self.projects_tab_actions)
        pta_layout.setContentsMargins(0, 0, 0, 0)
        pta_layout.setSpacing(6)

        self.show_archived_projects_btn = QPushButton("显示已归档")
        self.show_archived_projects_btn.setObjectName("appleTogglePill")
        self.show_archived_projects_btn.setCheckable(True)
        self.show_archived_projects_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.show_archived_projects_btn.toggled.connect(
            lambda _c: self._refresh_projects_list()
        )
        pta_layout.addWidget(self.show_archived_projects_btn)

        new_proj_btn = QPushButton("+ 新建项目")
        new_proj_btn.setObjectName("applePillSelect")
        new_proj_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_proj_btn.clicked.connect(self._on_create_project)
        pta_layout.addWidget(new_proj_btn)

        self.projects_tab_actions.setVisible(False)
        main_nav_layout.addWidget(
            self.projects_tab_actions, alignment=Qt.AlignmentFlag.AlignVCenter
        )

        self.more_actions_btn = QPushButton("⋯")
        self.more_actions_btn.setObjectName("moreDotsBtn")
        self.more_actions_btn.setFlat(True)
        self.more_actions_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more_actions_btn.setToolTip("已完成记录、回收站与待办清理")
        self.more_actions_btn.clicked.connect(self._on_more_actions_clicked)
        main_nav_layout.addWidget(
            self.more_actions_btn, alignment=Qt.AlignmentFlag.AlignVCenter
        )
        task_section_layout.addWidget(self.main_tab_bar_widget)

        self.subpage_nav_widget = QWidget()
        self.subpage_nav_widget.setObjectName("transparentContainer")
        sub_nav_layout = QHBoxLayout(self.subpage_nav_widget)
        sub_nav_layout.setContentsMargins(0, 0, 0, 0)
        sub_nav_layout.setSpacing(4)

        self.subpage_back_btn = QPushButton("← 返回")
        self.subpage_back_btn.setObjectName("subpageBackBtn")
        self.subpage_back_btn.setFlat(True)
        self.subpage_back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.subpage_back_btn.clicked.connect(self._on_subpage_back_clicked)
        sub_nav_layout.addWidget(self.subpage_back_btn)

        sub_div_lbl = QLabel("|")
        sub_div_lbl.setObjectName("subpageDivider")
        sub_nav_layout.addWidget(sub_div_lbl)

        self.subpage_title_label = QLabel("已完成记录")
        self.subpage_title_label.setObjectName("subpageTitle")
        sub_nav_layout.addWidget(self.subpage_title_label)

        sub_nav_layout.addStretch()

        self.empty_trash_btn = QPushButton("立即彻底清空")
        self.empty_trash_btn.setObjectName("toolbarBtn")
        self.empty_trash_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.empty_trash_btn.clicked.connect(self._on_empty_trash_clicked)
        self.empty_trash_btn.setVisible(False)
        sub_nav_layout.addWidget(
            self.empty_trash_btn, alignment=Qt.AlignmentFlag.AlignVCenter
        )

        self.subpage_nav_widget.setVisible(False)
        task_section_layout.addWidget(self.subpage_nav_widget)

        self.today_progress_ribbon = QProgressBar()
        self.today_progress_ribbon.setObjectName("todayProgressRibbon")
        self.today_progress_ribbon.setTextVisible(False)
        self.today_progress_ribbon.setRange(0, 1000)
        self.today_progress_ribbon.setValue(0)
        self.today_progress_ribbon.setVisible(False)
        task_section_layout.addWidget(self.today_progress_ribbon)

        # Stacked Pages (0: 待办, 1: 项目, 2: 已完成记录, 3: 回收站 via '⋯')
        self.task_stack = QStackedWidget()

        # Page 0: Active Todo Pool
        todo_page = QWidget()
        todo_page.setObjectName("transparentContainer")
        todo_layout = QVBoxLayout(todo_page)
        todo_layout.setContentsMargins(0, 0, 0, 0)
        todo_layout.setSpacing(8)

        self.project_filter_banner = QFrame()
        self.project_filter_banner.setObjectName("projectFilterBanner")
        pf_layout = QHBoxLayout(self.project_filter_banner)
        pf_layout.setContentsMargins(10, 4, 8, 4)
        self._filter_banner_label = QLabel()
        self._filter_banner_label.setStyleSheet("font-size: 12px; font-weight: 500; background: transparent;")
        pf_layout.addWidget(self._filter_banner_label)
        pf_layout.addStretch()
        clear_filter_btn = QPushButton("显示全部 ×")
        clear_filter_btn.setObjectName("toolbarBtn")
        clear_filter_btn.clicked.connect(lambda: self._set_project_filter(None))
        pf_layout.addWidget(clear_filter_btn)
        self.project_filter_banner.setVisible(False)
        todo_layout.addWidget(self.project_filter_banner)

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.task_input = _QuickAddLineEdit()
        self.task_input.setPlaceholderText("添加待办…")
        self.task_input.focused_in.connect(self._on_add_input_focused_in)
        self.task_input.focused_out.connect(self._on_add_input_focused_out)
        self.task_input.textChanged.connect(self._on_add_input_changed)
        add_row.addWidget(self.task_input, stretch=1)

        self._add_extras_widget = QWidget()
        self._add_extras_widget.setObjectName("transparentContainer")
        extras_layout = QHBoxLayout(self._add_extras_widget)
        extras_layout.setContentsMargins(0, 0, 0, 0)
        extras_layout.setSpacing(6)

        self.project_pill_btn = QPushButton("无项目 ▾")
        self.project_pill_btn.setObjectName("applePillSelect")
        self.project_pill_btn.setToolTip("选择新待办所属项目")
        self.project_pill_btn.clicked.connect(self._open_add_project_menu)
        extras_layout.addWidget(self.project_pill_btn)

        self._selected_priority = 2
        self.priority_pill_btn = QPushButton("中优 ▾")
        self.priority_pill_btn.setObjectName("applePillSelect")
        self.priority_pill_btn.setToolTip("选择新待办优先级")
        self.priority_pill_btn.clicked.connect(self._open_priority_menu)
        extras_layout.addWidget(self.priority_pill_btn)

        self.add_task_btn = QPushButton("添加")
        extras_layout.addWidget(self.add_task_btn)
        self._add_extras_widget.setVisible(False)
        add_row.addWidget(self._add_extras_widget)
        todo_layout.addLayout(add_row)

        self.todo_list = QListWidget()
        self.todo_list.setMinimumHeight(0)
        self.todo_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.todo_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        todo_layout.addWidget(self.todo_list, stretch=1)
        self.task_stack.addWidget(todo_page)

        # Page 1: Lightweight Project Hub
        proj_page = QWidget()
        proj_page.setObjectName("transparentContainer")
        proj_layout = QVBoxLayout(proj_page)
        proj_layout.setContentsMargins(0, 0, 0, 0)
        proj_layout.setSpacing(6)

        self.projects_scroll = QScrollArea()
        self.projects_scroll.setWidgetResizable(True)
        self.projects_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.projects_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.projects_scroll.setMinimumHeight(0)
        self._projects_container = QWidget()
        self._projects_container.setObjectName("transparentContainer")
        self._projects_feed_layout = QVBoxLayout(self._projects_container)
        self._projects_feed_layout.setContentsMargins(0, 2, 4, 8)
        self._projects_feed_layout.setSpacing(8)
        self._projects_feed_layout.addStretch()
        self.projects_scroll.setWidget(self._projects_container)
        proj_layout.addWidget(self.projects_scroll, stretch=1)
        self.task_stack.addWidget(proj_page)

        # Page 2: Completed History
        done_page = QWidget()
        done_page.setObjectName("transparentContainer")
        done_layout = QVBoxLayout(done_page)
        done_layout.setContentsMargins(0, 0, 0, 0)
        done_layout.setSpacing(8)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self.history_range_combo = QComboBox()
        self.history_range_combo.addItem("近 7 天", 7)
        self.history_range_combo.addItem("近 30 天", 30)
        self.history_range_combo.addItem("全部历史", None)
        filter_row.addWidget(self.history_range_combo)

        self.history_search_edit = QLineEdit()
        self.history_search_edit.setPlaceholderText("搜索已完成事项关键词…")
        filter_row.addWidget(self.history_search_edit, stretch=1)
        done_layout.addLayout(filter_row)

        self.history_list = QListWidget()
        self.history_list.setMinimumHeight(0)
        self.history_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        done_layout.addWidget(self.history_list, stretch=1)
        self.task_stack.addWidget(done_page)

        # Page 3: 3-Day Trash (opened via '⋯' menu)
        trash_page = QWidget()
        trash_page.setObjectName("transparentContainer")
        trash_layout = QVBoxLayout(trash_page)
        trash_layout.setContentsMargins(0, 0, 0, 0)
        trash_layout.setSpacing(8)

        trash_notice = QLabel(
            "回收站事项保留 3 天后自动彻底清理（历史番茄专注时长统计不受影响）"
        )
        trash_notice.setObjectName("trashNotice")
        trash_notice.setWordWrap(True)
        trash_layout.addWidget(trash_notice)

        self.trash_list = QListWidget()
        self.trash_list.setMinimumHeight(0)
        self.trash_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        trash_layout.addWidget(self.trash_list, stretch=1)
        self.task_stack.addWidget(trash_page)

        task_section_layout.addWidget(self.task_stack, stretch=1)
        left_layout.addWidget(self.task_section_widget, stretch=2)

        # Daily Quote
        self.quote_label = _ClickableQuoteLabel()
        self.quote_label.setObjectName("quoteLabel")
        self.quote_label.setWordWrap(True)
        self.quote_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.quote_label.setToolTip("点一下换一张小纸条")
        self.quote_label.clicked.connect(self._on_next_quote)
        left_layout.addWidget(self.quote_label)
        self._load_quote()

        # Subtle Expand Hint Bar (visible only when task panel is collapsed in full window)
        self.expand_task_bar = QWidget()
        self.expand_task_bar.setObjectName("transparentContainer")
        etb_layout = QHBoxLayout(self.expand_task_bar)
        etb_layout.setContentsMargins(0, 2, 0, 2)
        etb_layout.addStretch()
        self.expand_task_hint_btn = QPushButton("展开事项 (0) ▾")
        self.expand_task_hint_btn.setObjectName("expandTaskHintBtn")
        self.expand_task_hint_btn.setToolTip("显示待办清单、项目管理与每日一句")
        self.expand_task_hint_btn.clicked.connect(self._on_toggle_task_panel)
        etb_layout.addWidget(self.expand_task_hint_btn)
        etb_layout.addStretch()
        left_layout.addWidget(self.expand_task_bar)

        # Right Panel (~35%)
        self.chat_panel = ChatPanel(
            assistant_title=format_assistant_title(self._current_user_name())
        )
        self.chat_panel.setVisible(bool(self._settings.sidebar_visible))

        self._splitter.addWidget(left_card)
        self._splitter.addWidget(self.chat_panel)
        self._splitter.setStretchFactor(0, 65)
        self._splitter.setStretchFactor(1, 35)
        self._splitter.setSizes([720, 400])

        root_layout.addWidget(self._splitter)

        self._hover_toolbar = QWidget(self._left_card)
        hover_layout = QHBoxLayout(self._hover_toolbar)
        hover_layout.setContentsMargins(0, 0, 0, 0)
        hover_layout.setSpacing(6)

        self._pin_hover_btn = QPushButton("📌", self._hover_toolbar)
        self._pin_hover_btn.setObjectName("hoverIconBtn")
        self._pin_hover_btn.setCheckable(True)
        self._pin_hover_btn.setChecked(self._saved_focus_top)
        self._pin_hover_btn.setToolTip("置顶显示 (Ctrl+T)")
        self._pin_hover_btn.clicked.connect(self._on_pin_button_clicked)

        self._capsule_hover_btn = QPushButton("⤡", self._hover_toolbar)
        self._capsule_hover_btn.setObjectName("hoverIconBtn")
        self._capsule_hover_btn.setToolTip("收起为悬浮胶囊 (Ctrl+M)")
        self._capsule_hover_btn.clicked.connect(self._enter_capsule_mode)

        self._min_hover_btn = QPushButton("—", self._hover_toolbar)
        self._min_hover_btn.setObjectName("hoverIconBtn")
        self._min_hover_btn.setToolTip("最小化")
        self._min_hover_btn.clicked.connect(self.showMinimized)

        hover_layout.addWidget(self._pin_hover_btn)
        hover_layout.addWidget(self._capsule_hover_btn)
        hover_layout.addWidget(self._min_hover_btn)
        self._hover_toolbar.adjustSize()
        self._hover_toolbar.hide()

        self._focus_controls_overlay = QFrame(self._left_card)
        self._focus_controls_overlay.setObjectName("focusControlsOverlay")
        overlay_layout = QHBoxLayout(self._focus_controls_overlay)
        overlay_layout.setContentsMargins(8, 6, 8, 6)
        overlay_layout.setSpacing(8)
        overlay_layout.addWidget(self.pause_btn)
        overlay_layout.addWidget(self.abort_btn)
        self._focus_controls_overlay.adjustSize()
        self._focus_overlay_opacity = QGraphicsOpacityEffect(self._focus_controls_overlay)
        self._focus_overlay_opacity.setOpacity(0.0)
        self._focus_controls_overlay.setGraphicsEffect(self._focus_overlay_opacity)
        self._focus_overlay_anim = QPropertyAnimation(
            self._focus_overlay_opacity, b"opacity", self
        )
        self._focus_overlay_anim.setDuration(160)
        self._focus_overlay_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._focus_overlay_anim.finished.connect(self._on_focus_overlay_anim_finished)
        self._focus_controls_overlay.hide()

        self._refresh_top_menu_icon()
        self._update_sidebar_btn_label()
        self._apply_task_panel_visibility()
        self._switch_task_tab(0)

    def _load_quote(self, now: Optional[datetime] = None) -> None:
        dt = now or datetime.now()
        if should_reset_quote(self._quote_date, self._quote_late_night, dt):
            self._quote_date = dt.date()
            self._quote_late_night = is_late_night(dt)
            self._quote_offset = 0
        epoch = date(2026, 1, 1)
        day_index = (dt.date() - epoch).days
        quote = get_quote(day_index, now=dt, offset=self._quote_offset)
        self.quote_label.setText(format_quote_display(quote))

    def _on_next_quote(self) -> None:
        self._quote_offset += 1
        self._load_quote()

    def _connect_signals(self) -> None:
        self._engine.tick.connect(self._on_tick)
        self._engine.phase_changed.connect(self._on_phase_changed)
        self._engine.pause_changed.connect(self._on_pause_changed)
        self._engine.focus_completed.connect(lambda _rec: self.refresh_all())
        self._engine.focus_aborted.connect(lambda _rec: self.refresh_all())
        self._engine.idle_return_detected.connect(self._on_idle_return_detected)
        self._engine.idle_finish_pending.connect(self._on_idle_finish_pending)

        self.start_btn.clicked.connect(self._on_start)
        self.pause_btn.clicked.connect(self._engine.toggle_pause)
        self.dial.clicked.connect(self._on_dial_clicked)
        self.abort_btn.clicked.connect(self._on_abort_clicked)
        self.skip_break_btn.clicked.connect(self._engine.skip)

        self.task_input.returnPressed.connect(self._on_add_task)
        self.add_task_btn.clicked.connect(self._on_add_task)
        self.todo_list.itemClicked.connect(self._on_todo_item_clicked)
        self.todo_list.itemDoubleClicked.connect(self._on_todo_item_double_clicked)
        self.todo_list.customContextMenuRequested.connect(self._on_task_context_menu)

        self.history_range_combo.currentIndexChanged.connect(
            lambda _i: self._refresh_history_list()
        )
        self.history_search_edit.textChanged.connect(
            lambda _t: self._refresh_history_list()
        )

        self.sidebar_toggle_btn.clicked.connect(self._on_toggle_sidebar)

        self.chat_panel.send_requested.connect(self.send_user_message)
        self.chat_panel.clear_requested.connect(self._on_clear_agent_history)
        self.chat_panel.action_requested.connect(self._on_chat_action_requested)

        self._sync_duration_pills()

        self._capsule.restore_requested.connect(self._exit_capsule_mode)
        self._capsule.toggle_pause_requested.connect(self._engine.toggle_pause)
        self._capsule.toggle_pin_requested.connect(self._on_toggle_pin_action)
        self._capsule.abort_requested.connect(self._on_capsule_abort_requested)
        self._capsule.skip_break_requested.connect(self._engine.skip)
        self._capsule.position_changed.connect(self._on_capsule_position_changed)

        self._shortcut_pin = QShortcut(QKeySequence("Ctrl+T"), self)
        self._shortcut_pin.activated.connect(self._on_pin_shortcut)
        self._shortcut_capsule = QShortcut(QKeySequence("Ctrl+M"), self)
        self._shortcut_capsule.activated.connect(self._on_capsule_shortcut)

    def _exec_checkable_menu(
        self,
        anchor: QPushButton,
        items: List[tuple],
        current_val: Any,
        on_select: Callable[[Any], None],
    ) -> None:
        menu = QMenu(self)
        for label, val in items:
            act = QAction(label, menu)
            act.setCheckable(True)
            act.setChecked(val == current_val)
            act.triggered.connect(lambda checked=False, v=val: on_select(v))
            menu.addAction(act)
        self._add_menu_open = True
        try:
            menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))
        finally:
            self._add_menu_open = False
            QTimer.singleShot(160, self._maybe_collapse_add_extras)

    def _sync_duration_pills(self) -> None:
        f_min = int(self._settings.focus_minutes)
        b_min = int(self._settings.break_minutes)
        self.focus_pill_btn.setText(f"专注 {f_min} 分 ▾")
        self.break_pill_btn.setText(f"休息 {b_min} 分 ▾")

    def _open_focus_duration_menu(self) -> None:
        items = [
            ("60 分钟（1 小时）" if m == 60 else f"{m} 分钟", m)
            for m in FOCUS_OPTIONS
        ]
        self._exec_checkable_menu(
            self.focus_pill_btn,
            items,
            int(self._settings.focus_minutes),
            self._on_select_focus_minutes,
        )

    def _open_break_duration_menu(self) -> None:
        items = [(f"{m} 分钟", m) for m in BREAK_OPTIONS]
        self._exec_checkable_menu(
            self.break_pill_btn,
            items,
            int(self._settings.break_minutes),
            self._on_select_break_minutes,
        )

    def _on_select_focus_minutes(self, minutes: int) -> None:
        self._settings.set("focus_minutes", int(minutes))
        self._sync_duration_pills()
        if self._engine.phase == Phase.IDLE:
            self.dial.set_time_text(f"{int(minutes):02d}:00")

    def _on_select_break_minutes(self, minutes: int) -> None:
        self._settings.set("break_minutes", int(minutes))
        self._sync_duration_pills()

    def _open_priority_menu(self) -> None:
        items = [("高优", 1), ("中优", 2), ("低优", 3)]
        self._exec_checkable_menu(
            self.priority_pill_btn,
            items,
            self._selected_priority,
            self._on_select_priority,
        )

    def _on_select_priority(self, prio: int) -> None:
        self._selected_priority = int(prio)
        labels = {1: "高优 ▾", 2: "中优 ▾", 3: "低优 ▾"}
        self.priority_pill_btn.setText(labels.get(self._selected_priority, "中优 ▾"))

    # ------------------------------------------------------------------
    # Tab Switching & Refresh
    # ------------------------------------------------------------------
    def _open_add_project_menu(self) -> None:
        projects = self._projects.list_projects(include_archived=False)
        items: List[tuple] = [("无项目", None)]
        for p in projects:
            items.append((str(p["name"]), int(p["id"])))
        self._exec_checkable_menu(
            self.project_pill_btn,
            items,
            self._selected_project_id,
            self._on_select_add_project,
        )

    def _on_select_add_project(self, project_id: Optional[int]) -> None:
        self._selected_project_id = project_id
        self._sync_project_pill()

    def _sync_project_pill(self) -> None:
        if self._selected_project_id is None:
            self.project_pill_btn.setText("无项目 ▾")
            self.project_pill_btn.setStyleSheet("")
            if self._filter_project_id is None:
                self.task_input.setPlaceholderText("添加待办…")
            return
        proj = self._projects.get_project(self._selected_project_id)
        if proj is None or proj.get("status") == "archived":
            self._selected_project_id = None
            self.project_pill_btn.setText("无项目 ▾")
            self.project_pill_btn.setStyleSheet("")
            if self._filter_project_id is None:
                self.task_input.setPlaceholderText("添加待办…")
            return
        name = str(proj["name"])
        color = str(proj.get("color") or "#0071E3")
        short_name = name[:7] + "…" if len(name) > 8 else name
        self.project_pill_btn.setText(f"● {short_name} ▾")
        self.project_pill_btn.setStyleSheet(
            f"QPushButton#applePillSelect {{ color: {color}; }}"
        )
        if self._filter_project_id is None:
            self.task_input.setPlaceholderText(f"+ 添加到「{name}」…")

    def _set_project_filter(self, project_id: Optional[int]) -> None:
        self._filter_project_id = project_id
        if project_id is not None:
            self._selected_project_id = project_id
            self._sync_project_pill()
            self._switch_task_tab(0)
        self._refresh_todo_list()

    def _on_add_input_focused_in(self) -> None:
        self._add_extras_widget.setVisible(True)

    def _on_add_input_changed(self, text: str) -> None:
        if text.strip():
            self._add_extras_widget.setVisible(True)

    def _on_add_input_focused_out(self) -> None:
        QTimer.singleShot(160, self._maybe_collapse_add_extras)

    def _maybe_collapse_add_extras(self) -> None:
        if self._add_menu_open or self.task_input.text().strip():
            return
        focus_w = QApplication.focusWidget()
        if focus_w in (
            self.task_input,
            self.project_pill_btn,
            self.priority_pill_btn,
            self.add_task_btn,
        ):
            return
        self._add_extras_widget.setVisible(False)

    def _update_nav_labels(self) -> None:
        todo_label = f"待办 {self._todo_count}" if self._todo_count > 0 else "待办"
        proj_label = f"项目 {self._project_count}" if self._project_count > 0 else "项目"
        self.todo_tab_btn.setText(todo_label)
        self.projects_tab_btn.setText(proj_label)

        todo_obj = "flatTabBtnActive" if self._current_tab == 0 else "flatTabBtn"
        proj_obj = "flatTabBtnActive" if self._current_tab == 1 else "flatTabBtn"
        for btn, target_obj in (
            (self.todo_tab_btn, todo_obj),
            (self.projects_tab_btn, proj_obj),
        ):
            if btn.objectName() != target_obj:
                btn.setObjectName(target_obj)
                btn.style().unpolish(btn)
                btn.style().polish(btn)

        if self._current_tab == 2:
            self.subpage_title_label.setText("已完成记录")
        elif self._current_tab == 3:
            self.subpage_title_label.setText(
                f"回收站 · {self._trash_count}" if self._trash_count > 0 else "回收站"
            )

    def _build_more_actions_menu(self) -> QMenu:
        menu = QMenu(self)
        act_history = QAction("已完成记录", menu)
        act_history.triggered.connect(lambda checked=False: self._switch_task_tab(2))
        menu.addAction(act_history)

        trash_label = (
            f"回收站 ({self._trash_count})" if self._trash_count > 0 else "回收站"
        )
        act_trash = QAction(trash_label, menu)
        act_trash.triggered.connect(lambda checked=False: self._switch_task_tab(3))
        menu.addAction(act_trash)

        if self._current_tab == 0:
            menu.addSeparator()
            act_clear_done = QAction("清空今日已完成（移入回收站）", menu)
            act_clear_done.setEnabled(self._today_done_count > 0)
            act_clear_done.triggered.connect(
                lambda: self._confirm_clear_todo("completed_today")
            )
            act_clear_all = QAction("清空当前全部待办（移入回收站）", menu)
            act_clear_all.setEnabled(
                self._todo_count > 0 or self._today_done_count > 0
            )
            act_clear_all.triggered.connect(
                lambda: self._confirm_clear_todo("all_current")
            )
            menu.addAction(act_clear_done)
            menu.addAction(act_clear_all)
        return menu

    def _on_more_actions_clicked(self) -> None:
        menu = self._build_more_actions_menu()
        anchor = self.more_actions_btn.mapToGlobal(
            self.more_actions_btn.rect().bottomRight()
        )
        menu_w = menu.sizeHint().width()
        menu.exec(QPoint(anchor.x() - menu_w, anchor.y()))

    def _on_subpage_back_clicked(self) -> None:
        target = self._last_main_tab if self._last_main_tab in (0, 1) else 0
        self._switch_task_tab(target)

    def _sync_progress_ribbon_visibility(self) -> None:
        self.today_progress_ribbon.setVisible(
            self._current_tab == 0 and self._today_done_count > 0
        )

    def _sync_todo_sort_btn(self) -> None:
        mode = str(getattr(self._settings, "todo_sort_mode", "project") or "project")
        labels = {
            "project": "按项目 ▾",
            "urgency": "按紧要度 ▾",
            "time": "按耗时 ▾",
        }
        self.todo_sort_btn.setText(labels.get(mode, "按项目 ▾"))

    def _open_todo_sort_menu(self) -> None:
        cur = str(getattr(self._settings, "todo_sort_mode", "project") or "project")
        options = (
            ("按项目分组（默认）", "project"),
            ("按紧要度（高优优先）", "urgency"),
            ("按累计耗时（投入最多优先）", "time"),
        )
        menu = QMenu(self)
        for label, mode in options:
            act = QAction(label, menu)
            act.setCheckable(True)
            act.setChecked(cur == mode)
            act.triggered.connect(
                lambda checked=False, m=mode: self._on_select_todo_sort_mode(m)
            )
            menu.addAction(act)
        anchor = self.todo_sort_btn.mapToGlobal(self.todo_sort_btn.rect().bottomRight())
        menu_w = menu.sizeHint().width()
        menu.exec(QPoint(anchor.x() - menu_w, anchor.y()))

    def _on_select_todo_sort_mode(self, mode: str) -> None:
        if mode not in ("project", "urgency", "time"):
            mode = "project"
        self._settings.set("todo_sort_mode", mode)
        self._sync_todo_sort_btn()
        self._refresh_todo_list()

    def _switch_task_tab(self, index: int) -> None:
        if index in (0, 1):
            self._last_main_tab = index
        self._current_tab = index
        self.task_stack.setCurrentIndex(index)
        is_subpage = index in (2, 3)
        self.main_tab_bar_widget.setVisible(not is_subpage)
        self.subpage_nav_widget.setVisible(is_subpage)
        self.todo_sort_btn.setVisible(index == 0)
        self.projects_tab_actions.setVisible(index == 1)
        self.empty_trash_btn.setVisible(index == 3)
        self._sync_progress_ribbon_visibility()
        self._update_nav_labels()

    def refresh_all(self) -> None:
        self._sync_project_pill()
        self._refresh_todo_list()
        self._refresh_projects_list()
        self._refresh_history_list()
        self._refresh_trash_list()
        self._refresh_stats_pill()
        self._sync_focus_controls()

    def _refresh_stats_pill(self) -> None:
        summary = self._tasks.get_today_summary()
        stats = self._pomodoro.get_stats(days=7)
        today_st = stats["today"]
        today_str = date.today().strftime("%m月%d日")
        self.stats_pill.setText(
            f"{today_str} · 今日 {today_st['completed_count']} 番茄 · {today_st['focus_minutes']} 分钟"
        )
        self.stats_pill.setToolTip(
            f"今日已完成 {today_st['completed_count']} 个番茄（{today_st['focus_minutes']} 分钟），"
            f"事项进度 {summary['done']}/{summary['total']}"
        )
        digest_text, digest_tip = format_effect_digest(stats)
        self.chat_panel.update_effect_summary(digest_text, digest_tip)

    def _resolve_bound_task_title(self) -> str:
        target_id = (
            self._engine.current_task_id
            if self._engine.phase == Phase.FOCUS
            else self._bound_task_id
        )
        if target_id is None:
            return ""
        task = self._tasks.get_task(target_id, include_deleted=True)
        if task is None:
            if self._engine.phase != Phase.FOCUS:
                self._bound_task_id = None
            return ""
        return str(task["title"])

    def _update_break_displays(self, remaining: int, total: int) -> None:
        phase = self._engine.phase
        if phase not in (Phase.SHORT_BREAK, Phase.LONG_BREAK):
            return
        minutes, seconds = divmod(max(0, int(remaining)), 60)
        time_text = f"{minutes:02d}:{seconds:02d}"
        is_long = phase == Phase.LONG_BREAK
        base_title = "🌿 长休息" if is_long else "☕ 短休息"
        self.break_card_title.setText(f"🎉 本轮专注完成 · {base_title}")
        self.break_time_label.setText(time_text)
        self.break_strip_title.setText(f"{base_title} · {time_text}")
        permille = (
            max(0, min(1000, int(((total - remaining) / total) * 1000)))
            if total > 0
            else 0
        )
        self.break_card_progress.setValue(permille)
        self.break_strip_progress.setValue(permille)

    def _cursor_in_task_drawer(self) -> bool:
        if not self.task_section_widget.isVisible():
            return False
        local_pos = self.task_section_widget.mapFromGlobal(QCursor.pos())
        return self.task_section_widget.rect().contains(local_pos)

    def _drawer_has_active_interaction(self) -> bool:
        if self._add_menu_open:
            return True
        if self.task_input.hasFocus() or bool(self.task_input.text().strip()):
            return True
        if self.history_search_edit.hasFocus() or bool(
            self.history_search_edit.text().strip()
        ):
            return True
        if QApplication.activePopupWidget() is not None:
            return True
        if QApplication.activeModalWidget() is not None:
            return True
        return False

    def _on_drawer_mouse_entered(self) -> None:
        self._drawer_auto_collapse_timer.stop()

    def _on_drawer_mouse_left(self) -> None:
        if (
            self._is_mini_mode()
            or self._break_expanded
            or not bool(self._settings.task_panel_visible)
        ):
            return
        self._drawer_auto_collapse_timer.start(600)

    def _on_drawer_auto_collapse_timeout(self) -> None:
        if (
            self._is_mini_mode()
            or self._break_expanded
            or not bool(self._settings.task_panel_visible)
        ):
            return
        if self._cursor_in_task_drawer():
            return
        if self._drawer_has_active_interaction():
            self._drawer_auto_collapse_timer.start(600)
            return
        self._settings.set("task_panel_visible", False)
        self._apply_task_panel_visibility()
        self._sync_focus_controls()

    def _apply_task_panel_visibility(self) -> None:
        if self._is_mini_mode():
            self._drawer_auto_collapse_timer.stop()
            self.task_section_widget.setVisible(False)
            self.quote_label.setVisible(False)
            self.expand_task_bar.setVisible(False)
            self._left_layout.setSpacing(12)
            self.dial.setMinimumSize(220, 220)
            self._left_layout.setStretchFactor(self.dial, 2)
            return
        vis = bool(self._settings.task_panel_visible)
        if not vis:
            self._drawer_auto_collapse_timer.stop()
        self.task_section_widget.setVisible(vis)
        self.quote_label.setVisible(not vis)
        self.expand_task_bar.setVisible(not vis)
        if vis:
            self._left_layout.setSpacing(8)
            self.dial.setMinimumSize(150, 150)
            self._left_layout.setStretchFactor(self.dial, 1)
            self._left_layout.setStretchFactor(self.task_section_widget, 2)
        else:
            self._left_layout.setSpacing(12)
            self.dial.setMinimumSize(220, 220)
            self._left_layout.setStretchFactor(self.dial, 2)
            self._left_layout.setStretchFactor(self.task_section_widget, 2)

    def _on_toggle_task_panel(self) -> None:
        self._drawer_auto_collapse_timer.stop()
        new_vis = not bool(self._settings.task_panel_visible)
        self._settings.set("task_panel_visible", new_vis)
        self._apply_task_panel_visibility()
        self._sync_focus_controls()

    def _on_expand_break_workspace(self) -> None:
        if self._engine.phase not in (Phase.SHORT_BREAK, Phase.LONG_BREAK):
            return
        if not bool(self._settings.task_panel_visible):
            self._settings.set("task_panel_visible", True)
        self._break_expanded = True
        self._sync_focus_controls()
        self.activateWindow()
        self.raise_()

    def _on_collapse_break_card(self) -> None:
        if self._engine.phase not in (Phase.SHORT_BREAK, Phase.LONG_BREAK):
            return
        self._break_expanded = False
        self._sync_focus_controls()

    def _sync_focus_controls(self) -> None:
        phase = self._engine.phase
        paused = self._engine.paused
        title = self._resolve_bound_task_title()
        is_break = phase in (Phase.SHORT_BREAK, Phase.LONG_BREAK)

        self.duration_bar.setVisible(phase == Phase.IDLE)
        self.start_btn.setVisible(phase == Phase.IDLE)
        self.pause_btn.setVisible(phase == Phase.FOCUS)
        self.abort_btn.setVisible(phase == Phase.FOCUS)
        self.abort_btn.setEnabled(phase == Phase.FOCUS)
        self.skip_break_btn.setVisible(False)

        if phase == Phase.FOCUS:
            self.pause_btn.setText("继续" if paused else "暂停")
            target_text = title if title else "自由专注"
            self.focus_target_btn.setVisible(False)
            self.focus_banner.setVisible(True)
            self.focus_banner.setToolTip(target_text)
            if paused:
                self.focus_pulse_dot.set_active(False)
                self.focus_banner.setObjectName("focusBanner")
                self.focus_banner.style().unpolish(self.focus_banner)
                self.focus_banner.style().polish(self.focus_banner)
                fm = QFontMetrics(self.focus_banner.font())
                self.focus_banner.setText(
                    fm.elidedText(
                        f"⏸ 已暂停 · {target_text}",
                        Qt.TextElideMode.ElideRight,
                        252,
                    )
                )
            else:
                self.focus_pulse_dot.set_active(True)
                self.focus_banner.setObjectName("focusBannerActive")
                self.focus_banner.style().unpolish(self.focus_banner)
                self.focus_banner.style().polish(self.focus_banner)
                fm = QFontMetrics(self.focus_banner.font())
                self.focus_banner.setText(
                    fm.elidedText(target_text, Qt.TextElideMode.ElideRight, 236)
                )
        elif is_break:
            self.focus_pulse_dot.set_active(False)
            self.focus_banner.setToolTip("")
            self.focus_banner.setObjectName("focusBanner")
            self.focus_banner.style().unpolish(self.focus_banner)
            self.focus_banner.style().polish(self.focus_banner)
        else:
            self.focus_pulse_dot.set_active(False)
            self.focus_banner.setToolTip("")
            self.focus_target_btn.setVisible(True)
            if title:
                short_title = title[:18] + "…" if len(title) > 19 else title
                self.focus_banner.setText("准备专注 ·")
                self.focus_banner.setVisible(True)
                self.focus_target_btn.setText(f"{short_title} ▾")
            else:
                self.focus_banner.setVisible(False)
                self.focus_target_btn.setText("自由专注 ▾")
            self.focus_banner.setObjectName("focusBanner")
            self.focus_banner.style().unpolish(self.focus_banner)
            self.focus_banner.style().polish(self.focus_banner)

        if phase == Phase.FOCUS:
            self.break_card_widget.setVisible(False)
            self.break_strip_widget.setVisible(False)
            self.focus_banner_widget.setVisible(True)
            self.dial.setVisible(True)
            self.controls_widget.setVisible(False)
            self._enter_focus_mode()
            self._sync_focus_overlay_visibility(animate=True)
        elif is_break:
            self._set_focus_overlay_visible(False, animate=False)
            self.focus_banner_widget.setVisible(False)
            self.encourage_label.setVisible(False)
            self.dial.setVisible(False)
            self.controls_widget.setVisible(False)
            if self._break_expanded:
                self._exit_mini_mode(raise_window=False)
                self._apply_task_panel_visibility()
                self.break_card_widget.setVisible(False)
                self.break_strip_widget.setVisible(True)
            else:
                self.break_strip_widget.setVisible(False)
                self.break_card_widget.setVisible(True)
                self._enter_break_mini_mode()
        else:
            was_mini = self._is_mini_mode()
            self._set_focus_overlay_visible(False, animate=False)
            self.break_card_widget.setVisible(False)
            self.break_strip_widget.setVisible(False)
            self.focus_banner_widget.setVisible(True)
            self.dial.setVisible(True)
            self.controls_widget.setVisible(True)
            self._exit_mini_mode(raise_window=was_mini)
            self._apply_task_panel_visibility()

        if self._in_capsule_mode:
            self._sync_capsule_display()

    def _on_focus_target_clicked(self) -> None:
        if self._engine.phase != Phase.IDLE:
            return
        all_tasks = self._tasks.get_active_todo_pool()
        unfinished = [t for t in all_tasks if t["status"] != "done"]
        groups = group_tasks_by_project(unfinished)

        menu = QMenu(self)
        act_free = QAction("自由专注（不绑定事项）", menu)
        act_free.setCheckable(True)
        act_free.setChecked(self._bound_task_id is None)
        act_free.triggered.connect(lambda: self._bind_task_nullable(None))
        menu.addAction(act_free)

        if unfinished:
            menu.addSeparator()
            for grp in groups:
                for t, is_child in grp["items"]:
                    tid = int(t["id"])
                    t_title = str(t["title"])
                    short_t = t_title[:22] + "…" if len(t_title) > 23 else t_title
                    prefix = "↳ " if is_child else ""
                    p_name = str(t.get("project_name") or "").strip()
                    label = f"{prefix}{short_t}  ·  {p_name}" if p_name else f"{prefix}{short_t}"
                    act = QAction(label, menu)
                    act.setCheckable(True)
                    act.setChecked(self._bound_task_id == tid)
                    act.triggered.connect(lambda checked=False, target=tid: self._bind_task(target))
                    menu.addAction(act)

        menu.addSeparator()
        act_new = QAction("+ 新建一件待办…", menu)
        act_new.triggered.connect(self._quick_create_and_bind_task)
        menu.addAction(act_new)

        menu.exec(
            self.focus_target_btn.mapToGlobal(
                self.focus_target_btn.rect().bottomLeft()
            )
        )

    def _bind_task_nullable(self, task_id: Optional[int]) -> None:
        if self._engine.phase == Phase.FOCUS:
            return
        self._bound_task_id = task_id
        self._sync_focus_controls()
        QTimer.singleShot(0, self._refresh_todo_list)

    def _quick_create_and_bind_task(self) -> None:
        text, ok = QInputDialog.getText(
            self,
            "新建专注事项",
            "写下接下来要专注的一件事：",
        )
        if not ok:
            return
        clean = text.strip()
        if not clean:
            return
        created = self._tasks.create_task(
            title=clean,
            priority=int(self._selected_priority),
            project_id=self._selected_project_id,
        )
        self._bound_task_id = int(created["id"])
        self.refresh_all()

    def _hide_encouragement(self) -> None:
        self.encourage_label.setVisible(False)

    def _show_encouragement(
        self, custom_text: Optional[str] = None, duration_ms: int = 6000
    ) -> None:
        if custom_text:
            text = custom_text
        else:
            is_carried = False
            if self._engine.current_task_id is not None:
                task = self._tasks.get_task(
                    self._engine.current_task_id, include_deleted=True
                )
                if task is not None and task["task_date"] < date.today().isoformat():
                    is_carried = True
            if is_carried:
                text = "跨出一小步就赢了一半，先从最简单的一行开始 ✨"
            else:
                pool = (
                    "不用一步到位，先推进最容易的一小步就算赢 ✨",
                    "完成比完美更重要，允许自己轻松起步 ✨",
                    "允许降难，只要在推进当下这一件事就很棒 ✨",
                )
                text = pool[self._encourage_index % len(pool)]
                self._encourage_index += 1
        self.encourage_label.setText(text)
        self.encourage_label.setVisible(True)
        self._encourage_timer.start(int(duration_ms))

    def _apply_always_on_top(self, enabled: bool) -> None:
        current = bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        if current == enabled:
            return
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, enabled)
        if was_visible:
            self.show()

    def _sync_window_bg_palette(self) -> None:
        bg = QColor(get_theme(self._settings.theme)["window_bg"])
        pal = self.palette()
        pal.setColor(QPalette.ColorRole.Window, bg)
        self.setPalette(pal)

    def paintEvent(self, event) -> None:
        if not self._is_mini_mode() and not self.testAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground
        ):
            painter = QPainter(self)
            painter.fillRect(
                self.rect(), QColor(get_theme(self._settings.theme)["window_bg"])
            )
            painter.end()
        super().paintEvent(event)

    def _apply_focus_window_chrome(self, frameless: bool, on_top: bool) -> None:
        cur_frameless = bool(self.windowFlags() & Qt.WindowType.FramelessWindowHint)
        cur_on_top = bool(self.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        cur_translucent = self.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        if (
            cur_frameless == frameless
            and cur_on_top == on_top
            and cur_translucent == frameless
        ):
            return
        was_visible = self.isVisible()
        if was_visible:
            self.hide()
        if frameless:
            self.setAutoFillBackground(False)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on_top)
            self.setObjectName("transparentContainer")
        else:
            if cur_translucent:
                self.destroy(True, False)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, False)
            self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            self.setAutoFillBackground(True)
            self._sync_window_bg_palette()
            self.setWindowFlag(Qt.WindowType.FramelessWindowHint, False)
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on_top)
            if cur_translucent:
                self.create()
            self.setObjectName("")
        self.style().unpolish(self)
        self.style().polish(self)
        if was_visible:
            self.show()
            if not frameless:
                self.update()

    def _position_hover_toolbar(self) -> None:
        if not hasattr(self, "_hover_toolbar"):
            return
        self._hover_toolbar.adjustSize()
        x = max(8, self._left_card.width() - self._hover_toolbar.width() - 12)
        self._hover_toolbar.move(x, 12)
        self._hover_toolbar.raise_()

    def _position_focus_controls_overlay(self) -> None:
        if not hasattr(self, "_focus_controls_overlay"):
            return
        self._focus_controls_overlay.adjustSize()
        w = self._focus_controls_overlay.width()
        h = self._focus_controls_overlay.height()
        x = max(8, int((self._left_card.width() - w) / 2))
        y = max(8, self._left_card.height() - h - 14)
        self._focus_controls_overlay.move(x, y)
        self._focus_controls_overlay.raise_()

    def _on_focus_overlay_anim_finished(self) -> None:
        if (
            not self._focus_overlay_target_visible
            and hasattr(self, "_focus_controls_overlay")
        ):
            self._focus_controls_overlay.hide()

    def _set_focus_overlay_visible(self, show: bool, animate: bool = True) -> None:
        if not hasattr(self, "_focus_controls_overlay"):
            return
        target = bool(show)
        self._focus_overlay_target_visible = target
        self._focus_overlay_anim.stop()
        if target:
            self._position_focus_controls_overlay()
            self._focus_controls_overlay.show()
            self._focus_controls_overlay.raise_()
            if not animate:
                self._focus_overlay_opacity.setOpacity(1.0)
                return
            cur = float(self._focus_overlay_opacity.opacity())
            self._focus_overlay_anim.setStartValue(cur)
            self._focus_overlay_anim.setEndValue(1.0)
            self._focus_overlay_anim.start()
        else:
            if not animate or not self._focus_controls_overlay.isVisible():
                self._focus_overlay_opacity.setOpacity(0.0)
                self._focus_controls_overlay.hide()
                return
            cur = float(self._focus_overlay_opacity.opacity())
            if cur <= 0.01:
                self._focus_overlay_opacity.setOpacity(0.0)
                self._focus_controls_overlay.hide()
                return
            self._focus_overlay_anim.setStartValue(cur)
            self._focus_overlay_anim.setEndValue(0.0)
            self._focus_overlay_anim.start()

    def _sync_focus_overlay_visibility(self, animate: bool = True) -> None:
        should_show = (
            self._mini_mode == "focus"
            and not self._in_capsule_mode
            and (self._engine.paused or self._focus_hovered)
        )
        self._set_focus_overlay_visible(should_show, animate=animate)

    def _is_mini_mode(self) -> bool:
        return self._mini_mode != "none"

    def _current_mini_pinned(self) -> bool:
        if self._mini_mode == "focus":
            return self._saved_focus_top
        if self._mini_mode == "break":
            return self._break_temp_top
        return False

    def _set_focus_always_on_top(self, enabled: bool, persist: bool = True) -> None:
        self._saved_focus_top = bool(enabled)
        if persist:
            self._settings.set("focus_always_on_top", self._saved_focus_top)
        if self._mini_mode == "focus":
            if hasattr(self, "_pin_hover_btn"):
                self._pin_hover_btn.blockSignals(True)
                self._pin_hover_btn.setChecked(self._saved_focus_top)
                self._pin_hover_btn.blockSignals(False)
            self._apply_always_on_top(self._saved_focus_top)
            self._capsule.set_always_on_top(self._saved_focus_top)

    def _set_break_always_on_top(self, enabled: bool) -> None:
        self._break_temp_top = bool(enabled)
        if self._mini_mode == "break":
            if hasattr(self, "_pin_hover_btn"):
                self._pin_hover_btn.blockSignals(True)
                self._pin_hover_btn.setChecked(self._break_temp_top)
                self._pin_hover_btn.blockSignals(False)
            self._apply_always_on_top(self._break_temp_top)
            self._capsule.set_always_on_top(self._break_temp_top)

    def _on_pin_button_clicked(self, checked: bool) -> None:
        if self._mini_mode == "break":
            self._set_break_always_on_top(checked)
        else:
            self._set_focus_always_on_top(checked, persist=True)

    def _on_toggle_pin_action(self) -> None:
        if self._mini_mode == "break":
            self._set_break_always_on_top(not self._break_temp_top)
        else:
            self._set_focus_always_on_top(not self._saved_focus_top, persist=True)

    def _on_pin_shortcut(self) -> None:
        if self._is_mini_mode():
            self._on_toggle_pin_action()

    def sync_pin_from_settings(self) -> None:
        self._set_focus_always_on_top(
            bool(self._settings.focus_always_on_top), persist=False
        )

    def _current_user_name(self) -> str:
        return str(self._settings.user_name or "").strip()

    def _refresh_greeting_widgets(self, period: Optional[str] = None) -> None:
        active_period = period or _greeting_text()
        name = self._current_user_name()
        if name:
            self.greeting_label.setText(f"{active_period}，")
            self.greeting_name_btn.setText(name)
            if self.greeting_name_btn.objectName() != "greetingNameBtn":
                self.greeting_name_btn.setObjectName("greetingNameBtn")
                self.greeting_name_btn.style().unpolish(self.greeting_name_btn)
                self.greeting_name_btn.style().polish(self.greeting_name_btn)
            self.greeting_name_btn.setToolTip("点击直接修改称呼")
            self.greeting_name_btn.setVisible(not self._editing_name)
        else:
            self.greeting_label.setText(active_period)
            self.greeting_name_btn.setText("+ 称呼")
            if self.greeting_name_btn.objectName() != "greetingNameAddBtn":
                self.greeting_name_btn.setObjectName("greetingNameAddBtn")
                self.greeting_name_btn.style().unpolish(self.greeting_name_btn)
                self.greeting_name_btn.style().polish(self.greeting_name_btn)
            self.greeting_name_btn.setToolTip("点击添加称呼")
            self.greeting_name_btn.setVisible(
                self._greeting_hovered and not self._editing_name
            )

    def _on_greeting_hover_changed(self, hovered: bool) -> None:
        self._greeting_hovered = bool(hovered)
        if not self._editing_name and not self._current_user_name():
            self.greeting_name_btn.setVisible(self._greeting_hovered)

    def _begin_inline_name_edit(self) -> None:
        if self._editing_name:
            return
        self._editing_name = True
        self.greeting_name_btn.setVisible(False)
        self.greeting_name_edit.setText(self._current_user_name())
        self.greeting_name_edit.setVisible(True)
        self.greeting_name_edit.setFocus()
        self.greeting_name_edit.selectAll()

    def _commit_inline_name_edit(self) -> None:
        if not self._editing_name:
            return
        self._editing_name = False
        new_name = self.greeting_name_edit.text().strip()
        self.greeting_name_edit.setVisible(False)
        if new_name != self._current_user_name():
            self._settings.set("user_name", new_name)
        self._sync_branding()
        self.branding_changed.emit()

    def _cancel_inline_name_edit(self) -> None:
        if not self._editing_name:
            return
        self._editing_name = False
        self.greeting_name_edit.setVisible(False)
        self._refresh_greeting_widgets(self._last_greeting_period)

    def _sync_branding(self) -> None:
        name = self._current_user_name()
        period = _greeting_text()
        self._last_greeting_period = period
        self.setWindowTitle(format_app_title(name))
        self._refresh_greeting_widgets(period)
        self.chat_panel.set_assistant_title(format_assistant_title(name))
        self.sidebar_toggle_btn.setToolTip(
            f"展开或收起{format_assistant_title(name)}"
        )

    def sync_time_context(self, now: Optional[datetime] = None) -> None:
        """定时/唤醒同步问候时段、跨天待办统计与每日一句边界（不覆盖同态手动选句）。"""
        if not hasattr(self, "_last_sync_date"):
            return
        dt = now or datetime.now()
        today = dt.date()
        period = _greeting_text(dt)
        if period != self._last_greeting_period:
            self._last_greeting_period = period
            self._refresh_greeting_widgets(period)
        if today != self._last_sync_date:
            self._last_sync_date = today
            self.refresh_all()
        if should_reset_quote(self._quote_date, self._quote_late_night, dt):
            self._load_quote(now=dt)

    def _refresh_top_menu_icon(self) -> None:
        t = get_theme(self._settings.theme)
        self.top_menu_btn.setIcon(build_gear_icon(t["muted"], size=16))

    def refresh_theme_icons(self) -> None:
        self._sync_window_bg_palette()
        self._refresh_top_menu_icon()
        self.collapse_task_btn.update()
        self.dial.update()
        self._refresh_todo_list()
        self.update()

    def sync_from_settings(self) -> None:
        self._sync_branding()
        self.refresh_theme_icons()
        self.sync_pin_from_settings()
        self._sync_duration_pills()
        if self._engine.phase == Phase.IDLE:
            minutes = int(self._settings.focus_minutes)
            self.dial.set_time_text(f"{minutes:02d}:00")

    def _move_safely_to(self, pos_xy: Optional[List[int]]) -> None:
        screens = QApplication.screens()
        if pos_xy and isinstance(pos_xy, (list, tuple)) and len(pos_xy) == 2:
            try:
                x, y = int(pos_xy[0]), int(pos_xy[1])
                candidate = QRect(x, y, self.width(), self.height())
                for screen in screens:
                    avail = screen.availableGeometry()
                    if avail.intersects(candidate):
                        clamped_x = max(
                            avail.left(), min(x, avail.right() - self.width() + 1)
                        )
                        clamped_y = max(
                            avail.top(), min(y, avail.bottom() - self.height() + 1)
                        )
                        self.move(clamped_x, clamped_y)
                        return
            except (TypeError, ValueError):
                pass

        cur_rect = self.frameGeometry()
        for screen in screens:
            avail = screen.availableGeometry()
            if avail.intersects(cur_rect):
                clamped_x = max(
                    avail.left(), min(self.x(), avail.right() - self.width() + 1)
                )
                clamped_y = max(
                    avail.top(), min(self.y(), avail.bottom() - self.height() + 1)
                )
                self.move(clamped_x, clamped_y)
                return

        primary = QApplication.primaryScreen()
        if primary is not None:
            avail = primary.availableGeometry()
            default_x = max(avail.left(), avail.right() - self.width() - 32)
            default_y = avail.top() + 32
            self.move(default_x, default_y)

    def _center_on_screen(self) -> None:
        screen = QApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QApplication.screenAt(QCursor.pos())
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        x = avail.left() + max(0, (avail.width() - self.width()) // 2)
        y = avail.top() + max(0, (avail.height() - self.height()) // 2)
        self.move(x, y)

    def _persist_focus_window_pos(self) -> None:
        if (
            self._mini_mode == "focus"
            and not self._in_capsule_mode
            and self.isVisible()
        ):
            self._settings.set("focus_window_pos", [self.x(), self.y()])

    def _on_capsule_position_changed(self, x: int, y: int) -> None:
        self._settings.set("capsule_window_pos", [int(x), int(y)])

    def _sync_capsule_display(self) -> None:
        if not self._in_capsule_mode:
            return
        minutes, seconds = divmod(max(0, int(self._engine.remaining)), 60)
        time_text = f"{minutes:02d}:{seconds:02d}"
        title = self._resolve_bound_task_title()
        self._capsule.update_display(
            time_text,
            paused=self._engine.paused,
            task_title=title,
            phase=self._engine.phase.value,
        )

    def _enter_capsule_mode(self) -> None:
        if not self._is_mini_mode() or self._in_capsule_mode:
            return
        self._pos_save_timer.stop()
        self._in_capsule_mode = True
        self._focus_hovered = False
        self._hover_toolbar.hide()
        self._set_focus_overlay_visible(False, animate=False)
        self.hide()
        self._capsule.set_always_on_top(self._current_mini_pinned())
        self._capsule.move_safely(self._settings.capsule_window_pos)
        self._sync_capsule_display()
        self._capsule.show()
        self._capsule.raise_()

    def _exit_capsule_mode(self, show_main: bool = True) -> None:
        if not self._in_capsule_mode:
            return
        self._in_capsule_mode = False
        self._capsule.hide()
        if show_main:
            self.showNormal()
            self._apply_always_on_top(self._current_mini_pinned())
            self.activateWindow()
            self.raise_()

    def _on_capsule_shortcut(self) -> None:
        if not self._is_mini_mode():
            return
        if self._in_capsule_mode:
            self._exit_capsule_mode(show_main=True)
        else:
            self._enter_capsule_mode()

    def _on_capsule_abort_requested(self) -> None:
        self._exit_capsule_mode(show_main=True)
        self._on_abort_clicked()

    def show_from_tray(self) -> None:
        self.sync_time_context()
        if self._is_mini_mode() and self._in_capsule_mode:
            self._exit_capsule_mode(show_main=True)
            return
        self.showNormal()
        self.activateWindow()
        self.raise_()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.sync_time_context()
        if not self._is_mini_mode():
            self.update()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.sync_time_context()

    def hide_capsule(self) -> None:
        self._pos_save_timer.stop()
        self._in_capsule_mode = False
        self._capsule.hide()
        self._capsule.close()

    def enterEvent(self, event) -> None:
        if self._is_mini_mode() and not self._in_capsule_mode:
            self._focus_hovered = True
            self._position_hover_toolbar()
            self._hover_toolbar.show()
            if self._mini_mode == "focus":
                self._sync_focus_overlay_visibility(animate=True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._focus_hovered = False
        if hasattr(self, "_hover_toolbar"):
            self._hover_toolbar.hide()
        if self._mini_mode == "focus":
            self._sync_focus_overlay_visibility(animate=True)
        super().leaveEvent(event)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._position_hover_toolbar()
        self._position_focus_controls_overlay()

    def moveEvent(self, event: QMoveEvent) -> None:
        super().moveEvent(event)
        if (
            self._mini_mode == "focus"
            and not self._in_capsule_mode
            and self.isVisible()
        ):
            self._pos_save_timer.start()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if (
            self._is_mini_mode()
            and not self._in_capsule_mode
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self._focus_drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (
            self._is_mini_mode()
            and not self._in_capsule_mode
            and (event.buttons() & Qt.MouseButton.LeftButton)
            and self._focus_drag_offset is not None
        ):
            self.move(event.globalPosition().toPoint() - self._focus_drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._focus_drag_offset is not None
        ):
            self._focus_drag_offset = None
            if self._mini_mode == "focus" and not self._in_capsule_mode:
                self._pos_save_timer.start()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        if not self._is_mini_mode():
            super().contextMenuEvent(event)
            return
        menu = QMenu(self)
        pin_act = QAction("置顶显示 (Ctrl+T)", menu)
        pin_act.setCheckable(True)
        pin_act.setChecked(self._current_mini_pinned())
        pin_act.triggered.connect(self._on_toggle_pin_action)
        menu.addAction(pin_act)

        cap_act = QAction("收起为悬浮胶囊 (Ctrl+M)", menu)
        cap_act.triggered.connect(self._enter_capsule_mode)
        menu.addAction(cap_act)

        min_act = QAction("最小化", menu)
        min_act.triggered.connect(self.showMinimized)
        menu.addAction(min_act)

        menu.addSeparator()

        if self._mini_mode == "break":
            expand_act = QAction("展开处理待办", menu)
            expand_act.triggered.connect(self._on_expand_break_workspace)
            menu.addAction(expand_act)

            skip_act = QAction("跳过休息", menu)
            skip_act.triggered.connect(self._engine.skip)
            menu.addAction(skip_act)
        else:
            pause_text = "继续专注" if self._engine.paused else "暂停"
            pause_act = QAction(pause_text, menu)
            pause_act.triggered.connect(self._engine.toggle_pause)
            menu.addAction(pause_act)

            abort_act = QAction("不继续...", menu)
            abort_act.triggered.connect(self._on_abort_clicked)
            menu.addAction(abort_act)

        menu.exec(event.globalPos())

    def _snapshot_normal_window_if_needed(self) -> None:
        if self._mini_mode != "none":
            return
        self._saved_was_maximized = self.isMaximized()
        if self._saved_was_maximized:
            self._saved_normal_geometry = self.normalGeometry()
            self.showNormal()
        else:
            self._saved_normal_geometry = self.geometry()
        self._saved_splitter_sizes = self._splitter.sizes()

    def _enter_focus_mode(self) -> None:
        if self._mini_mode == "focus":
            return
        prev_mode = self._mini_mode
        self._snapshot_normal_window_if_needed()
        self._mini_mode = "focus"
        self._in_focus_mode = True
        self._focus_hovered = False
        self._focus_drag_offset = None

        self.top_bar_widget.setVisible(False)
        self.duration_bar.setVisible(False)
        self.task_section_widget.setVisible(False)
        self.quote_label.setVisible(False)
        self.expand_task_bar.setVisible(False)
        self.chat_panel.setVisible(False)
        self.dial.setMinimumSize(220, 220)

        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self.setMinimumSize(300, 316)
        self.resize(326, 340)

        self._saved_focus_top = bool(self._settings.focus_always_on_top)
        self._pin_hover_btn.blockSignals(True)
        self._pin_hover_btn.setChecked(self._saved_focus_top)
        self._pin_hover_btn.blockSignals(False)
        self._apply_focus_window_chrome(frameless=True, on_top=self._saved_focus_top)
        if prev_mode == "none":
            self._move_safely_to(self._settings.focus_window_pos)
        else:
            self._move_safely_to(None)
        self._position_hover_toolbar()
        self._hover_toolbar.hide()
        self._position_focus_controls_overlay()
        self._set_focus_overlay_visible(self._engine.paused, animate=False)

    def _enter_break_mini_mode(self) -> None:
        if self._mini_mode == "break":
            return
        self._snapshot_normal_window_if_needed()
        self._mini_mode = "break"
        self._in_focus_mode = False
        self._focus_hovered = False
        self._focus_drag_offset = None
        self._set_focus_overlay_visible(False, animate=False)
        self._encourage_timer.stop()
        self._hide_encouragement()

        if self._in_capsule_mode:
            self._in_capsule_mode = False
            self._capsule.hide()
            self.showNormal()

        self.top_bar_widget.setVisible(False)
        self.duration_bar.setVisible(False)
        self.task_section_widget.setVisible(False)
        self.quote_label.setVisible(False)
        self.expand_task_bar.setVisible(False)
        self.chat_panel.setVisible(False)

        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self.setMinimumSize(316, 216)
        self.resize(340, 236)

        self._pin_hover_btn.blockSignals(True)
        self._pin_hover_btn.setChecked(self._break_temp_top)
        self._pin_hover_btn.blockSignals(False)
        self._apply_focus_window_chrome(frameless=True, on_top=self._break_temp_top)
        self._center_on_screen()
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._position_hover_toolbar()
        self._hover_toolbar.hide()

    def _exit_mini_mode(self, raise_window: bool = False) -> None:
        if self._mini_mode == "none":
            return
        self._pos_save_timer.stop()
        self._focus_drag_offset = None
        was_in_capsule = self._in_capsule_mode
        if was_in_capsule:
            self._in_capsule_mode = False
            self._capsule.hide()

        self._mini_mode = "none"
        self._last_phase = Phase.IDLE
        self._in_focus_mode = False
        self._focus_hovered = False
        self._hover_toolbar.hide()
        self._set_focus_overlay_visible(False, animate=False)
        self._encourage_timer.stop()
        self._hide_encouragement()

        self._root_layout.setContentsMargins(16, 16, 16, 16)
        self.top_bar_widget.setVisible(True)
        self._apply_task_panel_visibility()

        sidebar_vis = bool(self._settings.sidebar_visible)
        self.chat_panel.setVisible(sidebar_vis)

        self._apply_focus_window_chrome(frameless=False, on_top=False)
        self.setMinimumSize(900, 640)
        if self._saved_was_maximized:
            self.showMaximized()
        else:
            if self._saved_normal_geometry is not None:
                self.setGeometry(self._saved_normal_geometry)
            if was_in_capsule or self.isMinimized():
                self.showNormal()

        if sidebar_vis and self._saved_splitter_sizes and len(self._saved_splitter_sizes) == 2:
            self._splitter.setSizes(self._saved_splitter_sizes)

        if raise_window:
            self.activateWindow()
            self.raise_()

    def _refresh_todo_list(self) -> None:
        all_tasks = self._tasks.get_active_todo_pool()
        active_unfinished = sum(1 for t in all_tasks if t["status"] != "done")
        self._todo_count = active_unfinished
        self._update_nav_labels()
        self.expand_task_hint_btn.setText(f"展开事项 ({active_unfinished}) ▾")

        summary = self._tasks.get_today_summary()
        s_total = int(summary["total"])
        s_done = int(summary["done"])
        self._today_done_count = s_done
        self.today_progress_ribbon.setValue(
            int((s_done / s_total) * 1000) if s_total > 0 else 0
        )
        self._sync_progress_ribbon_visibility()

        if self._filter_project_id is not None:
            proj = self._projects.get_project(self._filter_project_id)
            if proj is None:
                self._filter_project_id = None
                self.project_filter_banner.setVisible(False)
                self._sync_project_pill()
                visible_tasks = all_tasks
            else:
                self._filter_banner_label.setText(f"当前仅看项目：{proj['name']}")
                self.project_filter_banner.setVisible(True)
                self.task_input.setPlaceholderText(f"+ 添加一件到「{proj['name']}」…")
                visible_tasks = [
                    t for t in all_tasks if t.get("project_id") == self._filter_project_id
                ]
        else:
            self.project_filter_banner.setVisible(False)
            self._sync_project_pill()
            visible_tasks = all_tasks

        if self._bound_task_id is not None:
            valid_ids = {t["id"] for t in all_tasks if t["status"] != "done"}
            if self._bound_task_id not in valid_ids:
                self._bound_task_id = None

        is_focus_phase = self._engine.phase == Phase.FOCUS
        sort_mode = str(
            getattr(self._settings, "todo_sort_mode", "project") or "project"
        )
        groups = organize_todo_pool(
            visible_tasks,
            sort_mode=sort_mode,
            filter_project_id=self._filter_project_id,
        )
        max_focus_mins = max(
            (
                int(t.get("actual_focus_minutes") or 0)
                for grp in groups
                for t, _ in grp["items"]
            ),
            default=0,
        )
        show_project_dot = (
            sort_mode != "project" and self._filter_project_id is None
        )
        cur_theme = str(getattr(self._settings, "theme", "sakura_mist") or "sakura_mist")

        self.todo_list.clear()
        total_items = sum(len(g["items"]) for g in groups)
        if total_items == 0:
            empty_msg = (
                "该项目暂无今日待办，在上方输入一条添加 ✨"
                if self._filter_project_id is not None
                else "暂无待办，在上方输入一条开始吧 ✨"
            )
            empty_item = QListWidgetItem(empty_msg)
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.todo_list.addItem(empty_item)
            return

        for grp in groups:
            header_text = grp["header"]
            if header_text:
                header_item = QListWidgetItem()
                header_item.setFlags(Qt.ItemFlag.NoItemFlags)
                header_row = QWidget()
                header_row.setObjectName("transparentContainer")
                hr_layout = QHBoxLayout(header_row)
                hr_layout.setContentsMargins(0, 0, 4, 0)
                hr_layout.setSpacing(6)

                header_lbl = QLabel()
                header_lbl.setObjectName("groupHeaderLabel")
                header_lbl.setTextFormat(Qt.TextFormat.RichText)
                escaped_h = html.escape(str(header_text))
                p_color = grp.get("project_color")
                if p_color:
                    header_lbl.setText(
                        f"<span style='color:{p_color};'>●</span> {escaped_h}"
                    )
                else:
                    header_lbl.setText(escaped_h)
                hr_layout.addWidget(header_lbl)
                hr_layout.addStretch()

                countdown = format_deadline_countdown(grp.get("project_target_date"))
                if countdown is not None:
                    cd_text, is_urgent = countdown
                    cd_lbl = QLabel(cd_text)
                    cd_lbl.setObjectName(
                        "groupDeadlineUrgent" if is_urgent else "groupDeadlineLabel"
                    )
                    cd_lbl.setToolTip(
                        f"项目目标日期：{grp.get('project_target_date')}"
                    )
                    hr_layout.addWidget(cd_lbl)

                header_item.setSizeHint(QSize(0, 26))
                self.todo_list.addItem(header_item)
                self.todo_list.setItemWidget(header_item, header_row)

            for task, is_child in grp["items"]:
                tid = int(task["id"])
                is_selected = (
                    self._bound_task_id == tid and task["status"] != "done"
                )
                is_focusing = is_focus_phase and self._engine.current_task_id == tid
                is_dimmed = (
                    (is_focus_phase and not is_focusing)
                    or (
                        not is_focus_phase
                        and self._bound_task_id is not None
                        and not is_selected
                    )
                ) and task["status"] != "done"

                actual_mins = int(task.get("actual_focus_minutes") or 0)
                ratio = (
                    actual_mins / max_focus_mins
                    if (max_focus_mins > 0 and actual_mins > 0)
                    else 0.0
                )

                item = QListWidgetItem()
                item.setData(Qt.ItemDataRole.UserRole, tid)
                row_widget = _TodoRowWidget(
                    task,
                    is_child=is_child,
                    is_selected=is_selected,
                    is_focusing=is_focusing,
                    is_dimmed=is_dimmed,
                    focus_ratio=ratio,
                    show_project_dot=show_project_dot,
                    theme_key=cur_theme,
                )
                row_widget.toggled.connect(self._on_todo_row_toggled)
                row_widget.delete_clicked.connect(self._on_soft_delete_task)
                row_widget.project_clicked.connect(self._on_row_project_clicked)
                row_widget.priority_clicked.connect(self._on_row_priority_clicked)
                row_widget.double_clicked.connect(self._on_todo_row_double_clicked)
                item.setSizeHint(QSize(0, max(42, row_widget.sizeHint().height())))
                self.todo_list.addItem(item)
                self.todo_list.setItemWidget(item, row_widget)

    def _on_row_priority_clicked(self, task_id: int, anchor_btn: QPushButton) -> None:
        task = self._tasks.get_task(task_id, include_deleted=False)
        if task is None or task["status"] == "done":
            return
        row_widget = anchor_btn.parent()
        if hasattr(row_widget, "set_menu_open"):
            row_widget.set_menu_open(True)
        try:
            menu = self._build_priority_menu(task, parent_menu=self)
            menu.exec(anchor_btn.mapToGlobal(anchor_btn.rect().bottomLeft()))
        finally:
            if hasattr(row_widget, "set_menu_open"):
                try:
                    row_widget.set_menu_open(False)
                except RuntimeError:
                    pass

    def _build_priority_menu(
        self, task: Dict[str, Any], parent_menu: QWidget, title: Optional[str] = None
    ) -> QMenu:
        menu = QMenu(title, parent_menu) if title else QMenu(parent_menu)
        task_id = int(task["id"])
        cur_prio = int(task.get("priority", 2))
        for label, prio in (("高优 (!)", 1), ("中优", 2), ("低优", 3)):
            act = QAction(label, menu)
            act.setCheckable(True)
            act.setChecked(cur_prio == prio)
            act.triggered.connect(
                lambda checked=False, tid=task_id, p=prio: self._set_task_priority(
                    tid, p
                )
            )
            menu.addAction(act)
        return menu

    def _set_task_priority(self, task_id: int, priority: int) -> None:
        self._tasks.update_task(task_id, priority=int(priority))
        QTimer.singleShot(0, self.refresh_all)

    def _on_row_project_clicked(self, task_id: int, anchor_btn: QPushButton) -> None:
        task = self._tasks.get_task(task_id, include_deleted=False)
        if task is None or task["status"] == "done":
            return
        row_widget = anchor_btn.parent()
        if hasattr(row_widget, "set_menu_open"):
            row_widget.set_menu_open(True)
        try:
            menu = self._build_assign_project_menu(task, parent_menu=self)
            menu.exec(anchor_btn.mapToGlobal(anchor_btn.rect().bottomLeft()))
        finally:
            if hasattr(row_widget, "set_menu_open"):
                try:
                    row_widget.set_menu_open(False)
                except RuntimeError:
                    pass

    def _build_assign_project_menu(
        self, task: Dict[str, Any], parent_menu: QWidget, title: Optional[str] = None
    ) -> QMenu:
        menu = QMenu(title, parent_menu) if title else QMenu(parent_menu)
        task_id = int(task["id"])
        cur_pid = task.get("project_id")
        projects = self._projects.list_projects(include_archived=False)

        act_none = QAction("零散事项（无项目）", menu)
        act_none.setCheckable(True)
        act_none.setChecked(cur_pid is None)
        act_none.triggered.connect(
            lambda checked=False, tid=task_id: self._assign_task_project(tid, None)
        )
        menu.addAction(act_none)

        if projects:
            menu.addSeparator()
            for p in projects:
                pid = int(p["id"])
                act = QAction(f"● {p['name']}", menu)
                act.setCheckable(True)
                act.setChecked(cur_pid == pid)
                act.triggered.connect(
                    lambda checked=False, tid=task_id, target_pid=pid: self._assign_task_project(
                        tid, target_pid
                    )
                )
                menu.addAction(act)

        menu.addSeparator()
        act_new = QAction("+ 新建项目并归入…", menu)
        act_new.triggered.connect(
            lambda checked=False, tid=task_id: QTimer.singleShot(
                0, lambda t=tid: self._create_project_and_assign(t)
            )
        )
        menu.addAction(act_new)
        return menu

    def _assign_task_project(self, task_id: int, project_id: Optional[int]) -> None:
        self._tasks.update_task(task_id, project_id=project_id)
        QTimer.singleShot(0, self.refresh_all)

    def _create_project_and_assign(self, task_id: int) -> None:
        dlg = ProjectDialog(parent=self)
        if dlg.exec():
            data = dlg.result_payload()
            created = self._projects.create_project(
                name=data["name"],
                color=data["color"],
                target_date=data["target_date"],
                notes=data["notes"],
                links=data["links"],
            )
            self._tasks.update_task(task_id, project_id=int(created["id"]))
            QTimer.singleShot(0, self.refresh_all)

    def _refresh_projects_list(self) -> None:
        active_projects = self._projects.list_projects(include_archived=False)
        self._project_count = len(active_projects)
        self._update_nav_labels()

        show_archived = self.show_archived_projects_btn.isChecked()
        projects = (
            self._projects.list_projects(include_archived=True)
            if show_archived
            else active_projects
        )

        while self._projects_feed_layout.count() > 1:
            item = self._projects_feed_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

        if not projects:
            empty_lbl = QLabel(
                "还没有项目，点击上方「+ 新建项目」挂载印象笔记或腾讯文档链接 ✨"
            )
            empty_lbl.setObjectName("chatHint")
            empty_lbl.setWordWrap(True)
            empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._projects_feed_layout.insertWidget(0, empty_lbl)
            return

        for proj in projects:
            card = _ProjectCardWidget(proj)
            card.filter_clicked.connect(self._set_project_filter)
            card.copy_report_clicked.connect(self._on_copy_project_report)
            card.weekly_report_clicked.connect(self._on_ai_project_weekly_report)
            card.edit_clicked.connect(self._on_edit_project)
            card.delete_clicked.connect(self._on_delete_project)
            self._projects_feed_layout.insertWidget(
                self._projects_feed_layout.count() - 1, card
            )

    def _on_create_project(self) -> None:
        dlg = ProjectDialog(parent=self)
        if dlg.exec():
            data = dlg.result_payload()
            created = self._projects.create_project(
                name=data["name"],
                color=data["color"],
                target_date=data["target_date"],
                notes=data["notes"],
                links=data["links"],
            )
            self._selected_project_id = int(created["id"])
            self.refresh_all()

    def _on_edit_project(self, project_id: int) -> None:
        proj = self._projects.get_project(project_id)
        if proj is None:
            return
        dlg = ProjectDialog(project=proj, parent=self)
        if dlg.exec():
            data = dlg.result_payload()
            self._projects.update_project(
                project_id,
                name=data["name"],
                color=data["color"],
                target_date=data["target_date"],
                notes=data["notes"],
                status=data.get("status", proj["status"]),
            )
            self._projects.replace_links(project_id, data["links"])
            self.refresh_all()

    def _on_delete_project(self, project_id: int) -> None:
        proj = self._projects.get_project(project_id)
        if proj is None:
            return
        reply = QMessageBox.question(
            self,
            "删除项目",
            f"确定删除项目「{proj['name']}」吗？\n其关联文档链接将被移除，已有任务与番茄专注时长统计均会保留。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            if self._selected_project_id == project_id:
                self._selected_project_id = None
            if self._filter_project_id == project_id:
                self._filter_project_id = None
            self._projects.delete_project(project_id)
            self.refresh_all()

    def _on_copy_project_report(self, project_id: int, target: Any) -> None:
        report = self._projects.format_progress_report(project_id)
        QApplication.clipboard().setText(report)
        if hasattr(target, "flash_copied"):
            target.flash_copied()
        elif hasattr(target, "setText"):
            target.setText("✓ 已复制")
            QTimer.singleShot(
                1800,
                lambda b=target: b.setText("复制战报") if b is not None else None,
            )

    def _on_ai_project_weekly_report(self, project_id: int) -> None:
        proj = self._projects.get_project(project_id)
        if proj is None:
            return
        if not self.chat_panel.isVisible():
            self._on_toggle_sidebar()
        prompt = (
            f"请调用 get_project_overview 查看项目「{proj['name']}」（project_id={project_id}）"
            "的真实进度与累计耗时，帮我提炼一份可直接粘贴进腾讯文档/印象笔记的精简进展汇报（亮点、卡点、下步）。"
        )
        self.send_user_message(
            prompt,
            self.chat_panel.reasoner_check.isChecked(),
            display_text=f"项目周报 · {proj['name']}",
        )

    def _refresh_history_list(self) -> None:
        days = self.history_range_combo.currentData()
        keyword = self.history_search_edit.text().strip()
        records = self._tasks.get_completed_history(days=days, keyword=keyword)

        self.history_list.clear()
        if not records:
            empty_item = QListWidgetItem("该范围内暂无已完成事项")
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.history_list.addItem(empty_item)
            return

        grouped: Dict[str, List[Dict[str, Any]]] = {}
        date_order: List[str] = []
        for rec in records:
            d_str = str(rec.get("completed_date") or rec["task_date"])
            if d_str not in grouped:
                grouped[d_str] = []
                date_order.append(d_str)
            grouped[d_str].append(rec)

        for d_str in date_order:
            group_items = grouped[d_str]
            hdr_item = QListWidgetItem()
            hdr_item.setFlags(Qt.ItemFlag.NoItemFlags)
            hdr_lbl = QLabel(f"{d_str} · 完成 {len(group_items)} 项")
            hdr_lbl.setObjectName("dateGroupHeader")
            hdr_item.setSizeHint(QSize(0, 28))
            self.history_list.addItem(hdr_item)
            self.history_list.setItemWidget(hdr_item, hdr_lbl)

            for task in group_items:
                item = QListWidgetItem()
                item.setData(Qt.ItemDataRole.UserRole, task["id"])
                row_widget = _HistoryRowWidget(task)
                row_widget.restore_todo_clicked.connect(self._on_put_back_to_todo)
                row_widget.delete_clicked.connect(self._on_soft_delete_task)
                item.setSizeHint(QSize(0, max(38, row_widget.sizeHint().height())))
                self.history_list.addItem(item)
                self.history_list.setItemWidget(item, row_widget)

    def _refresh_trash_list(self) -> None:
        trash_items = self._tasks.get_trash_tasks(retention_days=3)
        self._trash_count = len(trash_items)
        self._update_nav_labels()
        self.empty_trash_btn.setEnabled(self._trash_count > 0)

        self.trash_list.clear()
        if not trash_items:
            empty_item = QListWidgetItem("回收站空空如也")
            empty_item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.trash_list.addItem(empty_item)
            return

        for task in trash_items:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, task["id"])
            row_widget = _TrashRowWidget(task)
            row_widget.restore_clicked.connect(self._on_restore_from_trash)
            row_widget.hard_delete_clicked.connect(self._on_hard_delete_single)
            item.setSizeHint(QSize(0, max(40, row_widget.sizeHint().height())))
            self.trash_list.addItem(item)
            self.trash_list.setItemWidget(item, row_widget)

    # ------------------------------------------------------------------
    # Pomodoro Controls
    # ------------------------------------------------------------------
    def _on_tick(self, remaining: int) -> None:
        if self._engine.phase == Phase.IDLE:
            return
        minutes, seconds = divmod(remaining, 60)
        self.dial.set_time_text(f"{minutes:02d}:{seconds:02d}")
        total = self._engine.current_phase_total_seconds()
        if total > 0:
            self.dial.set_progress((total - remaining) / total)
        if self._engine.phase in (Phase.SHORT_BREAK, Phase.LONG_BREAK):
            self._update_break_displays(remaining, total)
        if self._in_capsule_mode:
            self._sync_capsule_display()

    def _on_phase_changed(self, phase: Phase) -> None:
        prev_phase = self._last_phase
        self._last_phase = phase
        self.dial.set_phase(phase.value)
        if phase == Phase.IDLE:
            self._break_expanded = False
            self._break_temp_top = False
            minutes = int(self._settings.focus_minutes)
            self.dial.set_time_text(f"{minutes:02d}:00")
            self.dial.set_progress(0.0)
        elif phase in (Phase.SHORT_BREAK, Phase.LONG_BREAK):
            self._break_expanded = False
            self._break_temp_top = True
            self.break_tip_label.setText(
                _REST_TIPS[self._rest_tip_index % len(_REST_TIPS)]
            )
            self._rest_tip_index += 1
            total = self._engine.current_phase_total_seconds()
            self._update_break_displays(total, total)
        else:
            self._break_expanded = False
            total = self._engine.current_phase_total_seconds()
            minutes, seconds = divmod(total, 60)
            self.dial.set_time_text(f"{minutes:02d}:{seconds:02d}")
            self.dial.set_progress(0.0)
        self._sync_focus_controls()
        if phase == Phase.IDLE and prev_phase in (
            Phase.SHORT_BREAK,
            Phase.LONG_BREAK,
        ):
            self._show_encouragement("休息结束，准备开始下一轮 ✨", duration_ms=6000)
        QTimer.singleShot(0, self.refresh_all)

    def _on_pause_changed(self, _paused: bool) -> None:
        self._sync_focus_controls()

    def _on_start(self) -> None:
        if self._engine.phase != Phase.IDLE:
            return
        if self._engine.start_focus(task_id=self._bound_task_id):
            self._show_encouragement()
            self.refresh_all()

    def get_pending_focus_preview(self) -> Tuple[str, int]:
        """Return (task_title, focus_minutes) for reminder card subtitle preview."""
        minutes = int(self._settings.focus_minutes)
        if self._bound_task_id is not None:
            task = self._tasks.get_task(self._bound_task_id, include_deleted=False)
            if task is not None and task.get("status") != "done":
                title = str(task.get("title") or "").strip()
                if title:
                    return title, minutes
        return "自由专注", minutes

    def start_focus_from_reminder(self) -> bool:
        """Start focus from a reminder nudge and reveal the focus window if hidden."""
        if self._engine.phase != Phase.IDLE:
            return False
        self._on_start()
        if self._engine.phase != Phase.FOCUS:
            return False
        if not self.isVisible() or self.isMinimized():
            self.showNormal()
        self.activateWindow()
        self.raise_()
        return True

    def _on_dial_clicked(self) -> None:
        if self._engine.phase == Phase.IDLE:
            self._on_start()
        else:
            self._engine.toggle_pause()

    def _on_abort_clicked(self) -> None:
        if self._engine.phase != Phase.FOCUS:
            return
        was_running = not self._engine.paused
        if was_running:
            self._engine.toggle_pause()

        task_title = ""
        if self._engine.current_task_id is not None:
            t = self._tasks.get_task(
                self._engine.current_task_id, include_deleted=True
            )
            if t is not None:
                task_title = t["title"]

        dlg = AbortDialog(
            task_title=task_title,
            remaining_seconds=self._engine.remaining,
            parent=self,
        )
        dlg.exec()
        choice = dlg.action_choice()
        if choice == "shorten":
            mins = dlg.shorten_minutes()
            if mins is not None and self._engine.shorten_focus(mins):
                self.dial.set_progress(0.0)
                self._show_encouragement(
                    f"降难也是智慧，拿下最后 {mins} 分钟就是完整胜利 ✨"
                )
                self._sync_focus_controls()
        elif choice == "abort":
            self._engine.abort_focus(dlg.selected_reason(), note=dlg.note_text())
            self.refresh_all()
        else:
            if (
                was_running
                and self._engine.phase == Phase.FOCUS
                and self._engine.paused
            ):
                self._engine.toggle_pause()

    def _on_idle_return_detected(self, idle_seconds: int) -> None:
        if self._engine.phase != Phase.FOCUS:
            return
        if self._in_capsule_mode:
            self._exit_capsule_mode()
        dlg = IdleConfirmDialog(
            idle_seconds=idle_seconds, is_finish=False, parent=self
        )
        dlg.exec()
        if dlg.choice() == "rewind":
            self._engine.resolve_idle_rewind(idle_seconds)
            mins = max(1, int(round(idle_seconds / 60.0)))
            self._show_encouragement(f"已回退 {mins} 分钟，继续稳稳推进 ✨")
        else:
            self._engine.resolve_idle_keep_focus()
        self._sync_focus_controls()

    def _on_idle_finish_pending(self, idle_seconds: int) -> None:
        if self._engine.phase != Phase.FOCUS:
            return
        if self._in_capsule_mode:
            self._exit_capsule_mode()
        dlg = IdleConfirmDialog(
            idle_seconds=idle_seconds, is_finish=True, parent=self
        )
        dlg.exec()
        choice = dlg.choice()
        if choice == "complete":
            self._engine.resolve_idle_complete_finish()
        elif choice == "abort":
            self._engine.resolve_idle_abort_finish()
        else:
            self._engine.resolve_idle_rewind(idle_seconds)
            mins = max(1, int(round(idle_seconds / 60.0)))
            self._show_encouragement(f"已回退 {mins} 分钟，继续完成这一轮 ✨")
        self.refresh_all()

    # ------------------------------------------------------------------
    # Task Actions
    # ------------------------------------------------------------------
    def _on_add_task(self) -> None:
        title = self.task_input.text().strip()
        if not title:
            return
        prio = int(self._selected_priority)
        created = self._tasks.create_task(
            title=title,
            priority=prio,
            project_id=self._selected_project_id,
        )
        self.task_input.clear()
        if not self.task_input.hasFocus():
            self._add_extras_widget.setVisible(False)
        if self._bound_task_id is None:
            self._bound_task_id = created["id"]
        self.refresh_all()

    def _on_todo_row_toggled(self, task_id: int, checked: bool) -> None:
        new_status = "done" if checked else "todo"
        self._tasks.update_task(task_id, status=new_status)
        if checked:
            if self._bound_task_id == task_id:
                self._bound_task_id = None
            summary = self._tasks.get_today_summary()
            done_cnt = int(summary["done"])
            total_cnt = int(summary["total"])
            if total_cnt > 0 and done_cnt >= total_cnt:
                msg = f"🎉 今日 {done_cnt}/{total_cnt} 全部拿下，干得漂亮！"
            else:
                msg = f"✓ 又拿下一件！今日进度 {done_cnt}/{total_cnt} ✨"
            self._show_encouragement(msg, duration_ms=3500)
        QTimer.singleShot(0, self.refresh_all)

    def _sync_todo_row_selection_styles(self) -> None:
        is_focus_phase = self._engine.phase == Phase.FOCUS
        for i in range(self.todo_list.count()):
            item = self.todo_list.item(i)
            row_widget = self.todo_list.itemWidget(item)
            if not isinstance(row_widget, _TodoRowWidget):
                continue
            tid = row_widget.task_id
            is_selected = self._bound_task_id == tid and not row_widget._is_done
            is_focusing = is_focus_phase and self._engine.current_task_id == tid
            is_dimmed = (
                (is_focus_phase and not is_focusing)
                or (
                    not is_focus_phase
                    and self._bound_task_id is not None
                    and not is_selected
                )
            ) and not row_widget._is_done
            row_widget.set_visual_state(is_selected=is_selected, is_dimmed=is_dimmed)

    def _on_todo_item_clicked(self, item: Optional[QListWidgetItem]) -> None:
        if item is None or self._engine.phase == Phase.FOCUS:
            return
        raw_id = item.data(Qt.ItemDataRole.UserRole)
        if raw_id is None:
            return
        task_id = int(raw_id)
        task = self._tasks.get_task(task_id, include_deleted=False)
        if task is None or task["status"] == "done":
            return
        self._bound_task_id = None if self._bound_task_id == task_id else task_id
        self._sync_focus_controls()
        self._sync_todo_row_selection_styles()

    def _on_todo_item_double_clicked(self, item: Optional[QListWidgetItem]) -> None:
        if item is None:
            return
        raw_id = item.data(Qt.ItemDataRole.UserRole)
        if raw_id is None:
            return
        self._on_todo_row_double_clicked(int(raw_id))

    def _on_todo_row_double_clicked(self, task_id: int) -> None:
        if self._engine.phase == Phase.FOCUS:
            return
        task = self._tasks.get_task(task_id, include_deleted=False)
        if task is None or task["status"] == "done":
            return
        self._bound_task_id = int(task_id)
        if self._engine.phase == Phase.IDLE:
            self._drawer_auto_collapse_timer.stop()
            self._on_start()
        else:
            self._sync_focus_controls()
            self._sync_todo_row_selection_styles()

    def _on_task_context_menu(self, pos) -> None:
        item = self.todo_list.itemAt(pos)
        if item is None:
            return
        raw_id = item.data(Qt.ItemDataRole.UserRole)
        if raw_id is None:
            return
        task_id = int(raw_id)
        task = self._tasks.get_task(task_id, include_deleted=False)
        if task is None:
            return

        is_focusing_this = (
            self._engine.phase == Phase.FOCUS
            and self._engine.current_task_id == task_id
        )
        menu = QMenu(self)

        if self._engine.phase == Phase.IDLE and task["status"] != "done":
            act_bind = QAction("设为当前目标", self)
            act_bind.triggered.connect(lambda: self._bind_task(task_id))
            menu.addAction(act_bind)

        if task["status"] != "done":
            prio_submenu = self._build_priority_menu(
                task, parent_menu=menu, title="优先级"
            )
            menu.addMenu(prio_submenu)

            proj_submenu = self._build_assign_project_menu(
                task, parent_menu=menu, title="归入项目"
            )
            menu.addMenu(proj_submenu)

            act_postpone = QAction("顺延到明天", menu)
            act_postpone.triggered.connect(lambda: self._postpone_single_task(task_id))
            menu.addAction(act_postpone)

        if not is_focusing_this:
            act_delete = QAction("移入回收站", self)
            act_delete.triggered.connect(lambda: self._on_soft_delete_task(task_id))
            menu.addAction(act_delete)

        if menu.actions():
            menu.exec(self.todo_list.mapToGlobal(pos))

    def _bind_task(self, task_id: int) -> None:
        if self._engine.phase == Phase.FOCUS:
            return
        self._bound_task_id = task_id
        self._sync_focus_controls()
        QTimer.singleShot(0, self._refresh_todo_list)

    def _postpone_single_task(self, task_id: int) -> None:
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self._tasks.postpone_tasks([task_id], tomorrow)
        if self._bound_task_id == task_id:
            self._bound_task_id = None
        QTimer.singleShot(0, self.refresh_all)

    def _on_soft_delete_task(self, task_id: int) -> None:
        self._tasks.soft_delete_task(task_id)
        if self._bound_task_id == task_id:
            self._bound_task_id = None
        QTimer.singleShot(0, self.refresh_all)

    def _on_put_back_to_todo(self, task_id: int) -> None:
        self._tasks.update_task(
            task_id, status="todo", task_date=date.today().isoformat()
        )
        QTimer.singleShot(0, self.refresh_all)

    def _on_restore_from_trash(self, task_id: int) -> None:
        self._tasks.restore_task(task_id)
        QTimer.singleShot(0, self.refresh_all)

    def _on_hard_delete_single(self, task_id: int) -> None:
        reply = QMessageBox.question(
            self,
            "彻底删除确认",
            "彻底删除后该事项无法恢复（历史番茄时长统计仍会保留），确认删除吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._tasks.hard_delete_task(task_id)
            QTimer.singleShot(0, self.refresh_all)

    def _confirm_clear_todo(self, mode: str) -> None:
        desc = (
            "确定清空「今日已完成」事项吗？"
            if mode == "completed_today"
            else "确定清空「当前待办列表中的全部事项」吗？"
        )
        reply = QMessageBox.question(
            self,
            "清空确认",
            f"{desc}\n被清空的事项将移入回收站保留 3 天，期间随时可恢复，满 3 天后自动彻底清理（历史番茄统计不受影响）。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            count = self._tasks.clear_todo_tasks(mode=mode)
            if mode == "all_current":
                self._bound_task_id = None
            if count > 0:
                QTimer.singleShot(0, self.refresh_all)

    def _on_empty_trash_clicked(self) -> None:
        reply = QMessageBox.question(
            self,
            "立即彻底清空回收站",
            "确定立即彻底删除回收站中的全部事项吗？此操作不可恢复（历史番茄统计仍会保留）。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._tasks.empty_trash()
            QTimer.singleShot(0, self.refresh_all)

    # ------------------------------------------------------------------
    # Theme, Settings, Sidebar
    # ------------------------------------------------------------------
    def _on_select_theme(self, key: str) -> None:
        self._settings.set("theme", key)
        self.theme_changed.emit(key)
        self.refresh_theme_icons()

    def _on_top_menu_clicked(self) -> None:
        menu = QMenu(self)
        theme_menu = menu.addMenu("切换皮肤")
        cur_theme = self._settings.theme
        if cur_theme == "light":
            cur_theme = "apple_white"
        for key, label in theme_names():
            act = QAction(label, theme_menu)
            act.setCheckable(True)
            act.setChecked(key == cur_theme)
            act.triggered.connect(lambda checked=False, k=key: self._on_select_theme(k))
            theme_menu.addAction(act)

        act_settings = QAction("偏好与称呼设置…", menu)
        act_settings.triggered.connect(self._on_open_settings)
        menu.addAction(act_settings)

        menu.addSeparator()
        act_welcome = QAction("查看欢迎卡", menu)
        act_welcome.triggered.connect(self.open_welcome_dialog)
        menu.addAction(act_welcome)

        menu.exec(self.top_menu_btn.mapToGlobal(self.top_menu_btn.rect().bottomLeft()))

    def open_welcome_dialog(self) -> None:
        dlg = WelcomeDialog(user_name=self._current_user_name(), parent=self)
        dlg.exec()
        if not bool(self._settings.welcome_shown):
            self._settings.set("welcome_shown", True)

    def maybe_show_welcome_once(self) -> None:
        if not bool(self._settings.welcome_shown):
            self.open_welcome_dialog()

    def _on_open_settings(self) -> None:
        if self._on_open_settings_cb is not None:
            self._on_open_settings_cb()
            return
        dlg = SettingsDialog(self._settings, parent=self)
        if dlg.exec():
            self.theme_changed.emit(self._settings.theme)
            self.sync_from_settings()
            self.dial.update()

    def _on_toggle_sidebar(self) -> None:
        new_vis = not self.chat_panel.isVisible()
        self.chat_panel.setVisible(new_vis)
        self._settings.set("sidebar_visible", new_vis)
        if new_vis:
            self._has_unread_alert = False
        self._update_sidebar_btn_label()

    def _update_sidebar_btn_label(self) -> None:
        vis = self.chat_panel.isVisible()
        self.sidebar_toggle_btn.blockSignals(True)
        self.sidebar_toggle_btn.setChecked(vis)
        self.sidebar_toggle_btn.blockSignals(False)
        if not vis and self._has_unread_alert:
            self.sidebar_toggle_btn.setText("搭子 •")
        else:
            self.sidebar_toggle_btn.setText("搭子")

    # ------------------------------------------------------------------
    # Agent & Proactive Monitor Wiring
    # ------------------------------------------------------------------
    def send_user_message(
        self, text: str, use_reasoner: bool, display_text: Optional[str] = None
    ) -> None:
        if not self._ensure_api_key_ready():
            return
        shown = (display_text or text).strip() or text
        self.chat_panel.add_user_message(shown)
        self._dispatch_agent_task(
            prompt=text, use_reasoner=use_reasoner, alert_title=None
        )

    def trigger_proactive_event(self, event: Dict[str, Any]) -> None:
        if not self._settings.get_api_key():
            return
        if not self.chat_panel.isVisible():
            self._has_unread_alert = True
            self._update_sidebar_btn_label()
        self._dispatch_agent_task(
            prompt=event["prompt"],
            use_reasoner=bool(event.get("use_reasoner", False)),
            alert_title=event.get("title", "主动提醒"),
        )

    def _ensure_api_key_ready(self) -> bool:
        if self._agent_engine is None:
            self.chat_panel.show_error_message("智能体引擎尚未初始化。")
            return False
        if not self._settings.get_api_key():
            self.chat_panel.show_error_message(
                "尚未配置 DeepSeek API Key，请点击右上角「设置 → DeepSeek 模型」填写后即可开始对话（离线不影响番茄钟与事项管理）。"
            )
            return False
        return True

    def _dispatch_agent_task(
        self, prompt: str, use_reasoner: bool, alert_title: Optional[str]
    ) -> None:
        if self._active_worker is not None and self._active_worker.isRunning():
            self._pending_agent_queue.append(
                {
                    "prompt": prompt,
                    "use_reasoner": use_reasoner,
                    "alert_title": alert_title,
                }
            )
            return

        self.chat_panel.set_busy(True)
        self.chat_panel.start_assistant_message(alert_title=alert_title)

        worker = AgentWorker(
            self._agent_engine, prompt, use_reasoner=use_reasoner, parent=self
        )
        self._active_worker = worker

        worker.thinking_delta.connect(self.chat_panel.append_thinking)
        worker.text_delta.connect(self.chat_panel.append_text)
        worker.tool_status.connect(self.chat_panel.set_tool_status)
        worker.tool_receipt.connect(self.chat_panel.add_tool_receipt)
        worker.data_changed.connect(self.refresh_all)
        worker.start_pomodoro_requested.connect(self._on_agent_start_pomodoro)
        worker.confirm_requested.connect(self._on_agent_confirm_requested)
        worker.finished_ok.connect(self._on_worker_finished)
        worker.error_occurred.connect(self._on_worker_error)
        worker.start()

    def _on_agent_start_pomodoro(self, task_id: int, minutes: int) -> None:
        if self._engine.phase != Phase.IDLE:
            return
        self._bound_task_id = task_id
        if self._engine.start_focus(task_id=task_id, minutes=minutes):
            self._show_encouragement()
            self.refresh_all()

    def _on_agent_confirm_requested(self, confirm_id: str, description: str) -> None:
        reply = QMessageBox.question(
            self,
            "确认任务调整",
            description,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        accepted = reply == QMessageBox.StandardButton.Yes
        if self._active_worker is not None:
            self._active_worker.resolve_confirm(confirm_id, accepted)

    def _on_worker_finished(self) -> None:
        self.chat_panel.finish_assistant_message()
        self.refresh_all()
        self._drain_agent_queue()

    def _on_worker_error(self, msg: str) -> None:
        self.chat_panel.show_error_message(msg)
        self._drain_agent_queue()

    def _drain_agent_queue(self) -> None:
        self._active_worker = None
        if self._pending_agent_queue:
            nxt = self._pending_agent_queue.pop(0)
            QTimer.singleShot(
                100,
                lambda item=nxt: self._dispatch_agent_task(
                    prompt=item["prompt"],
                    use_reasoner=item["use_reasoner"],
                    alert_title=item["alert_title"],
                ),
            )

    def _on_clear_agent_history(self) -> None:
        if self._agent_engine is not None:
            self._agent_engine.clear_history()

    def _on_chat_action_requested(
        self, action: Dict[str, Any], bubble: Any
    ) -> None:
        atype = str(action.get("type") or "")

        if atype == "start_focus":
            if self._engine.phase != Phase.IDLE:
                bubble.add_receipt("⚠ 当前已有计时在进行中，请先结束当前阶段")
                return
            minutes = max(5, min(60, int(action.get("minutes") or 15)))
            task_id = self._bound_task_id
            raw_tid = action.get("task_id")
            if raw_tid is not None:
                found = self._tasks.get_task(int(raw_tid), include_deleted=False)
                if found is not None and found["status"] != "done":
                    task_id = int(found["id"])
            self._bound_task_id = task_id
            if self._engine.start_focus(task_id=task_id, minutes=minutes):
                self._show_encouragement()
                self.refresh_all()
                bubble.mark_actions_done(f"✓ 已启动 {minutes} 分钟专注")
            return

        if atype == "split_and_focus":
            subtasks = [
                str(s).strip()
                for s in (action.get("subtasks") or [])
                if str(s).strip()
            ]
            if not subtasks:
                return
            parent_id: Optional[int] = None
            raw_pid = action.get("parent_task_id")
            if raw_pid is not None:
                pt = self._tasks.get_task(int(raw_pid), include_deleted=False)
                if pt is not None:
                    parent_id = int(pt["id"])

            project_id: Optional[int] = None
            raw_proj = action.get("project_id")
            if raw_proj is not None:
                pj = self._projects.get_project(int(raw_proj))
                if pj is not None:
                    project_id = int(pj["id"])
            elif self._selected_project_id is not None and parent_id is None:
                project_id = self._selected_project_id

            if parent_id is not None:
                created = self._tasks.split_task(
                    parent_id,
                    [
                        {
                            "title": s,
                            "estimated_pomodoros": 1,
                            **(
                                {"project_id": project_id}
                                if project_id is not None
                                else {}
                            ),
                        }
                        for s in subtasks
                    ],
                )
            else:
                created = [
                    self._tasks.create_task(
                        title=s,
                        estimated_pomodoros=1,
                        project_id=project_id,
                    )
                    for s in subtasks
                ]
            created_ids = [int(c["id"]) for c in created]
            minutes = max(5, min(60, int(action.get("minutes") or 15)))
            start_first = bool(action.get("start_first", True))
            if start_first and created_ids and self._engine.phase == Phase.IDLE:
                self._bound_task_id = created_ids[0]
                if self._engine.start_focus(task_id=created_ids[0], minutes=minutes):
                    self._show_encouragement()
                    self.refresh_all()
                    bubble.mark_actions_done(
                        f"✓ 已创建 {len(created_ids)} 个小步并启动 {minutes} 分钟专注"
                    )
                    return
            self.refresh_all()
            bubble.mark_actions_done(f"✓ 已创建 {len(created_ids)} 个小步到待办清单")
            return

        if atype == "send_prompt":
            prompt = str(action.get("prompt") or "").strip()
            if prompt:
                bubble.mark_actions_done()
                label = str(action.get("label") or "").strip() or prompt
                self.send_user_message(
                    prompt,
                    self.chat_panel.reasoner_check.isChecked(),
                    display_text=label,
                )
