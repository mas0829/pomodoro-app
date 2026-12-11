from __future__ import annotations

"""Apple-minimalist update notification card, release notes dialog, and worker threads."""

import html
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Callable, Optional

from PyQt6.QtCore import QEvent, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .core.updater import (
    DownloadCancelledError,
    ReleaseInfo,
    can_replace_current_exe,
    download_release_asset,
    fetch_latest_release,
    is_frozen_executable,
    launch_windows_self_update,
)
from .version import APP_VERSION, GITHUB_RELEASES_PAGE_URL

_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_CODE_RE = re.compile(r"`([^`]+)`")


def _format_inline_md(text: str) -> str:
    escaped = html.escape(text)
    escaped = _BOLD_RE.sub(r"<b>\1</b>", escaped)
    escaped = _CODE_RE.sub(r"<code>\1</code>", escaped)
    return escaped


def render_release_notes_html(notes: str) -> str:
    """Convert concise GitHub Release markdown notes to clean Qt RichText HTML."""
    raw = (notes or "").strip()
    if not raw:
        return "<p style='margin:0;'>本次版本包含体验优化与细节改进。</p>"

    parts = []
    in_list = False
    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if not line:
            if in_list:
                parts.append("</ul>")
                in_list = False
            continue
        if line.startswith("### "):
            if in_list:
                parts.append("</ul>")
                in_list = False
            parts.append(
                f"<p style='margin:8px 0 4px 0; font-weight:600;'>{_format_inline_md(line[4:])}</p>"
            )
        elif line.startswith("## "):
            if in_list:
                parts.append("</ul>")
                in_list = False
            parts.append(
                f"<p style='margin:6px 0 4px 0; font-weight:600; font-size:13px;'>{_format_inline_md(line[3:])}</p>"
            )
        elif line.startswith("- ") or line.startswith("* "):
            if not in_list:
                parts.append("<ul style='margin:4px 0 6px -18px; padding-left:0;'>")
                in_list = True
            parts.append(
                f"<li style='margin:2px 0; line-height:1.45;'>{_format_inline_md(line[2:])}</li>"
            )
        else:
            if in_list:
                parts.append("</ul>")
                in_list = False
            parts.append(
                f"<p style='margin:3px 0; line-height:1.45;'>{_format_inline_md(line)}</p>"
            )
    if in_list:
        parts.append("</ul>")
    return "".join(parts)


def format_mb(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0.0 MB"
    return f"{num_bytes / (1024.0 * 1024.0):.1f} MB"


class UpdateCheckWorker(QThread):
    result_ready = pyqtSignal(object, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

    def run(self) -> None:
        info, err = fetch_latest_release()
        self.result_ready.emit(info, err or "")


class UpdateDownloadWorker(QThread):
    progress_changed = pyqtSignal(int, int)
    download_finished = pyqtSignal(str)
    download_failed = pyqtSignal(str, bool)

    def __init__(self, release: ReleaseInfo, parent=None) -> None:
        super().__init__(parent)
        self._release = release
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            final_path = download_release_asset(
                self._release,
                progress_cb=lambda done, total: self.progress_changed.emit(done, total),
                cancel_check=lambda: self._cancelled,
            )
            self.download_finished.emit(str(final_path))
        except DownloadCancelledError as exc:
            self.download_failed.emit(str(exc), True)
        except Exception as exc:
            self.download_failed.emit(f"下载或校验失败：{exc}", False)


class UpdateNoticeCard(QWidget):
    """Non-intrusive bottom-right floating update nudge card (never steals focus)."""

    view_update_requested = pyqtSignal(object)
    skip_version_requested = pyqtSignal(str)
    dismissed = pyqtSignal()

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        auto_hide_ms: int = 30_000,
    ) -> None:
        super().__init__(parent)
        self._auto_hide_ms = max(0, int(auto_hide_ms))
        self._remaining_hide_ms = self._auto_hide_ms
        self._release: Optional[ReleaseInfo] = None

        self.setObjectName("focusReminderRoot")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedWidth(336)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self._card = QFrame(self)
        self._card.setObjectName("focusReminderCard")
        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(16, 14, 14, 14)
        card_layout.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)

        self._title_label = QLabel("发现新版本 ✨", self._card)
        self._title_label.setObjectName("focusReminderTitle")
        self._title_label.setWordWrap(True)
        header.addWidget(self._title_label, stretch=1)

        self._close_btn = QPushButton("×", self._card)
        self._close_btn.setObjectName("focusReminderCloseBtn")
        self._close_btn.setFixedSize(22, 22)
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setToolTip("关闭")
        self._close_btn.clicked.connect(self._on_close_clicked)
        header.addWidget(self._close_btn, alignment=Qt.AlignmentFlag.AlignTop)
        card_layout.addLayout(header)

        self._subtitle_label = QLabel("包含功能更新与体验优化", self._card)
        self._subtitle_label.setObjectName("focusReminderSubtitle")
        self._subtitle_label.setWordWrap(True)
        card_layout.addWidget(self._subtitle_label)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 4, 0, 0)
        actions.setSpacing(8)

        self._view_btn = QPushButton("查看更新", self._card)
        self._view_btn.setObjectName("focusReminderPrimaryBtn")
        self._view_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._view_btn.clicked.connect(self._on_view_clicked)
        actions.addWidget(self._view_btn)

        self._later_btn = QPushButton("稍后", self._card)
        self._later_btn.setObjectName("focusReminderSecondaryBtn")
        self._later_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._later_btn.clicked.connect(self._on_close_clicked)
        actions.addWidget(self._later_btn)

        actions.addStretch(1)

        self._skip_btn = QPushButton("跳过此版", self._card)
        self._skip_btn.setObjectName("focusReminderGhostBtn")
        self._skip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._skip_btn.clicked.connect(self._on_skip_clicked)
        actions.addWidget(self._skip_btn)

        card_layout.addLayout(actions)
        root.addWidget(self._card)

        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self._on_auto_hide)

    def show_release(self, release: ReleaseInfo) -> None:
        self._release = release
        self._title_label.setText(f"发现新版本 v{release.version} ✨")
        size_hint = f"（约 {format_mb(release.asset_size)}）" if release.asset_size > 0 else ""
        title_text = release.title or f"v{release.version}"
        if len(title_text) > 26:
            title_text = title_text[:25] + "…"
        self._subtitle_label.setText(f"{title_text}{size_hint} · 更新保留全部记录")

        self.adjustSize()
        self._position_bottom_right()
        self.show()
        self.raise_()

        self._auto_hide_timer.stop()
        self._remaining_hide_ms = self._auto_hide_ms
        if self._auto_hide_ms > 0:
            self._auto_hide_timer.start(self._auto_hide_ms)

    def dismiss_silently(self) -> None:
        self._auto_hide_timer.stop()
        if self.isVisible():
            self.hide()

    def _position_bottom_right(self) -> None:
        primary = QApplication.primaryScreen()
        if primary is not None:
            avail = primary.availableGeometry()
            x = max(avail.left() + 12, avail.right() - self.width() - 20)
            y = max(avail.top() + 12, avail.bottom() - self.height() - 20)
            self.move(x, y)
        else:
            self.move(24, 24)

    def enterEvent(self, event: QEvent) -> None:
        if self._auto_hide_timer.isActive():
            rem = self._auto_hide_timer.remainingTime()
            if rem > 0:
                floor_ms = 3000 if self._auto_hide_ms >= 3000 else max(80, self._auto_hide_ms // 2)
                self._remaining_hide_ms = max(floor_ms, rem)
            self._auto_hide_timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        if self.isVisible() and self._auto_hide_ms > 0 and not self._auto_hide_timer.isActive():
            resume_ms = self._remaining_hide_ms if self._remaining_hide_ms > 0 else self._auto_hide_ms
            self._auto_hide_timer.start(resume_ms)
        super().leaveEvent(event)

    def _on_auto_hide(self) -> None:
        self.hide()
        self.dismissed.emit()

    def _on_close_clicked(self) -> None:
        self._auto_hide_timer.stop()
        self.hide()
        self.dismissed.emit()

    def _on_view_clicked(self) -> None:
        self._auto_hide_timer.stop()
        self.hide()
        if self._release is not None:
            self.view_update_requested.emit(self._release)

    def _on_skip_clicked(self) -> None:
        self._auto_hide_timer.stop()
        self.hide()
        if self._release is not None:
            self.skip_version_requested.emit(self._release.version)


class UpdateDialog(QDialog):
    """Apple-minimalist update details, progress, and safe self-replace dialog."""

    def __init__(
        self,
        release: ReleaseInfo,
        settings,
        is_focus_busy_getter: Optional[Callable[[], bool]] = None,
        on_skip_version: Optional[Callable[[str], None]] = None,
        on_apply_and_quit: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._release = release
        self._settings = settings
        self._is_focus_busy = is_focus_busy_getter or (lambda: False)
        self._on_skip_version = on_skip_version
        self._on_apply_and_quit = on_apply_and_quit
        self._worker: Optional[UpdateDownloadWorker] = None
        self._downloaded_path: Optional[Path] = None
        self._state = "ready"  # ready | downloading | downloaded_ready | folder_only | error

        self.setObjectName("settingsDialog")
        self.setWindowTitle("发现新版本")
        self.setModal(True)
        self.setMinimumWidth(480)
        self.resize(500, 420)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)

        title_col = QVBoxLayout()
        title_col.setSpacing(3)
        title_lbl = QLabel(self._release.title or f"发现新版本 v{self._release.version}", self)
        title_lbl.setObjectName("settingsPageTitle")
        title_lbl.setWordWrap(True)
        title_col.addWidget(title_lbl)

        ver_row = QHBoxLayout()
        ver_row.setContentsMargins(0, 0, 0, 0)
        ver_row.setSpacing(8)
        ver_badge = QLabel(f"v{APP_VERSION}  →  v{self._release.version}", self)
        ver_badge.setObjectName("updateVersionBadge")
        ver_row.addWidget(ver_badge)

        if self._release.asset_size > 0:
            size_lbl = QLabel(f"安装包约 {format_mb(self._release.asset_size)}", self)
            size_lbl.setObjectName("settingsRowSubtitle")
            ver_row.addWidget(size_lbl)
        ver_row.addStretch(1)
        title_col.addLayout(ver_row)
        header.addLayout(title_col, stretch=1)
        layout.addLayout(header)

        notes_card = QFrame(self)
        notes_card.setObjectName("updateNotesCard")
        notes_lay = QVBoxLayout(notes_card)
        notes_lay.setContentsMargins(14, 12, 14, 12)
        notes_lay.setSpacing(6)

        notes_caption = QLabel("更新内容", notes_card)
        notes_caption.setObjectName("settingsSectionLabel")
        notes_lay.addWidget(notes_caption)

        self._notes_view = QTextBrowser(notes_card)
        self._notes_view.setObjectName("updateNotesView")
        self._notes_view.setOpenExternalLinks(True)
        self._notes_view.setHtml(render_release_notes_html(self._release.notes))
        self._notes_view.setMinimumHeight(170)
        notes_lay.addWidget(self._notes_view, stretch=1)
        layout.addWidget(notes_card, stretch=1)

        # Progress bar section (visible during/after download)
        self._progress_box = QWidget(self)
        self._progress_box.setObjectName("transparentContainer")
        pb_lay = QVBoxLayout(self._progress_box)
        pb_lay.setContentsMargins(0, 2, 0, 0)
        pb_lay.setSpacing(6)

        self._progress_bar = QProgressBar(self._progress_box)
        self._progress_bar.setObjectName("updateProgressBar")
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setFixedHeight(8)
        self._progress_bar.setRange(0, 100)
        pb_lay.addWidget(self._progress_bar)

        self._progress_label = QLabel("准备下载…", self._progress_box)
        self._progress_label.setObjectName("settingsRowSubtitle")
        pb_lay.addWidget(self._progress_label)
        self._progress_box.setVisible(False)
        layout.addWidget(self._progress_box)

        self._status_label = QLabel("", self)
        self._status_label.setObjectName("settingsRowSubtitle")
        self._status_label.setWordWrap(True)
        self._status_label.setVisible(False)
        layout.addWidget(self._status_label)

        hint_lbl = QLabel(
            "所有项目、文稿链接、专注记录与设置保存在本机 .workbuddy 目录，更新不会丢失数据。",
            self,
        )
        hint_lbl.setObjectName("settingsRowSubtitle")
        hint_lbl.setWordWrap(True)
        layout.addWidget(hint_lbl)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 4, 0, 0)
        footer.setSpacing(8)

        self._skip_btn = QPushButton("跳过此版本", self)
        self._skip_btn.setObjectName("toolbarBtn")
        self._skip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._skip_btn.clicked.connect(self._on_skip_clicked)
        footer.addWidget(self._skip_btn)

        self._browser_btn = QPushButton("浏览器下载", self)
        self._browser_btn.setObjectName("toolbarBtn")
        self._browser_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._browser_btn.clicked.connect(self._open_browser_release)
        footer.addWidget(self._browser_btn)

        footer.addStretch(1)

        self._later_btn = QPushButton("稍后再说", self)
        self._later_btn.setObjectName("toolbarBtn")
        self._later_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._later_btn.clicked.connect(self.reject)
        footer.addWidget(self._later_btn)

        primary_text = "立即更新" if is_frozen_executable() else "打开下载页"
        self._primary_btn = QPushButton(primary_text, self)
        self._primary_btn.setObjectName("primaryButton")
        self._primary_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._primary_btn.clicked.connect(self._on_primary_clicked)
        footer.addWidget(self._primary_btn)
        layout.addLayout(footer)

    def _open_browser_release(self) -> None:
        url = self._release.html_url or GITHUB_RELEASES_PAGE_URL
        QDesktopServices.openUrl(QUrl(url))

    def _on_skip_clicked(self) -> None:
        if self._on_skip_version is not None:
            self._on_skip_version(self._release.version)
        elif self._settings is not None:
            self._settings.set("skipped_update_version", self._release.version)
        self.reject()

    def _on_primary_clicked(self) -> None:
        if not is_frozen_executable():
            self._open_browser_release()
            self.accept()
            return
        if self._state in ("ready", "error"):
            self._start_download()
        elif self._state == "downloading":
            if self._worker is not None:
                self._worker.cancel()
                self._primary_btn.setEnabled(False)
                self._progress_label.setText("正在取消下载…")
        elif self._state == "downloaded_ready":
            self._apply_downloaded_update()
        elif self._state == "folder_only":
            self._reveal_downloaded_folder()

    def _start_download(self) -> None:
        self._state = "downloading"
        self._status_label.setVisible(False)
        self._progress_box.setVisible(True)
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_label.setText("正在连接 GitHub 下载新版安装包…")
        self._primary_btn.setText("取消下载")
        self._skip_btn.setEnabled(False)

        self._worker = UpdateDownloadWorker(self._release, self)
        self._worker.progress_changed.connect(self._on_progress_changed)
        self._worker.download_finished.connect(self._on_download_finished)
        self._worker.download_failed.connect(self._on_download_failed)
        self._worker.start()

    def _on_progress_changed(self, done: int, total: int) -> None:
        if total > 0:
            pct = max(0, min(100, int(done * 100 / total)))
            self._progress_bar.setRange(0, 100)
            self._progress_bar.setValue(pct)
            self._progress_label.setText(
                f"已下载 {format_mb(done)} / {format_mb(total)}（{pct}%）"
            )
        else:
            self._progress_bar.setRange(0, 0)
            self._progress_label.setText(f"已下载 {format_mb(done)}…")

    def _on_download_failed(self, err_msg: str, was_cancelled: bool) -> None:
        self._state = "error" if not was_cancelled else "ready"
        self._progress_bar.setRange(0, 100)
        self._primary_btn.setEnabled(True)
        self._skip_btn.setEnabled(True)
        self._primary_btn.setText("重试更新" if not was_cancelled else "立即更新")
        if was_cancelled:
            self._progress_box.setVisible(False)
            self._status_label.setText("已取消下载。")
        else:
            self._progress_label.setText("下载未能完成")
            self._status_label.setText(
                f"{err_msg}。您可以点击「重试更新」，或改用「浏览器下载」。"
            )
        self._status_label.setVisible(True)

    def _on_download_finished(self, path_str: str) -> None:
        self._downloaded_path = Path(path_str)
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(100)
        self._progress_label.setText("下载并校验完成 ✓")
        self._primary_btn.setEnabled(True)
        self._skip_btn.setEnabled(True)

        writable, err = can_replace_current_exe()
        if not writable:
            self._state = "folder_only"
            self._primary_btn.setText("打开安装包目录")
            self._status_label.setText(f"{err}。新版已下载校验通过，请手动替换。")
            self._status_label.setVisible(True)
            return

        if self._is_focus_busy():
            self._state = "downloaded_ready"
            self._primary_btn.setText("立即重启安装")
            self._status_label.setText(
                "安装包已就绪！检测到正在专注中，请在本轮结束后点击「立即重启安装」。"
            )
            self._status_label.setVisible(True)
            return

        self._state = "downloaded_ready"
        self._apply_downloaded_update()

    def _apply_downloaded_update(self) -> None:
        if self._downloaded_path is None or not self._downloaded_path.exists():
            return
        try:
            launch_windows_self_update(self._downloaded_path)
        except Exception as exc:
            self._state = "folder_only"
            self._primary_btn.setText("打开安装包目录")
            self._status_label.setText(f"自动替换启动失败：{exc}，请手动替换。")
            self._status_label.setVisible(True)
            return

        self.accept()
        if self._on_apply_and_quit is not None:
            self._on_apply_and_quit()
        else:
            app = QApplication.instance()
            if app is not None:
                app.quit()

    def _reveal_downloaded_folder(self) -> None:
        if self._downloaded_path is None:
            return
        folder = str(self._downloaded_path.parent)
        if sys.platform == "win32" and self._downloaded_path.exists():
            try:
                subprocess.Popen(["explorer", "/select,", str(self._downloaded_path)])
                return
            except OSError:
                pass
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def closeEvent(self, event) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(1500)
        super().closeEvent(event)

    def reject(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(1500)
        super().reject()
