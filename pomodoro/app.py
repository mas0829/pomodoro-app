from __future__ import annotations

"""Application bootstrap: SQLite, Services, DeepSeek Agent, Monitor, Tray, UI."""

import ctypes
from datetime import datetime
import sys
import traceback
from pathlib import Path
from typing import Dict, List, Optional

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QAction, QFont, QFontDatabase, QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from .agent.engine import AgentEngine
from .agent.llm_client import DeepSeekClient
from .agent.tools import ToolExecutor
from .core.focus_reminder import StartFocusReminderEngine
from .core.monitor_rules import MonitorRuleEngine
from .core.pomodoro_service import PomodoroService
from .core.project_service import ProjectService
from .core.task_service import TaskService
from .core.updater import ReleaseInfo, is_newer_version, should_auto_prompt
from .focus_reminder_card import StartFocusReminderCard
from .gift_profile import format_app_title
from .settings import Settings
from .settings_dialog import SettingsDialog
from .sound import SoundPlayer
from .storage.db import SQLiteManager
from .theme import build_qss, theme_names
from .timer import Phase, TimerEngine
from .ui import MainWindow
from .update_dialog import UpdateCheckWorker, UpdateDialog, UpdateNoticeCard
from .version import APP_VERSION

PHASE_MESSAGE = {
    Phase.FOCUS: "专注结束，休息一下吧 🍅",
    Phase.SHORT_BREAK: "短休息结束，准备下一轮专注",
    Phase.LONG_BREAK: "长休息结束，开始新一轮专注",
}


def _asset_dir() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / "pomodoro" / "assets"
    return Path(__file__).parent / "assets"


def _icon() -> QIcon:
    asset_dir = _asset_dir()
    for name in ("tomato.ico", "tomato.png"):
        path = asset_dir / name
        if path.exists():
            return QIcon(str(path))
    return QIcon()


def _load_bundled_fonts(app: QApplication) -> List[str]:
    """Load bundled UI font files and set the primary family on QApplication."""
    font_dir = _asset_dir() / "fonts"
    if not font_dir.exists():
        return []
    font_files = sorted(font_dir.glob("*.ttf")) + sorted(font_dir.glob("*.otf"))
    families: List[str] = []
    for font_path in font_files:
        fid = QFontDatabase.addApplicationFont(str(font_path))
        if fid < 0:
            continue
        for fam in QFontDatabase.applicationFontFamilies(fid):
            if fam and fam not in families:
                families.append(fam)
    if families:
        base_font = QFont(families[0])
        base_font.setPixelSize(13)
        app.setFont(base_font)
    return families


class TrayController:
    """Owns the tray icon, its menu, desktop notifications, and theming."""

    def __init__(self, app, window: MainWindow, engine: TimerEngine, settings: Settings) -> None:
        self._app = app
        self._window = window
        self._engine = engine
        self._settings = settings
        self._sound = SoundPlayer(settings)
        self._reminder_engine = StartFocusReminderEngine(self._settings.as_dict)
        self._reminder_card = StartFocusReminderCard()
        self._reminder_card.start_focus_requested.connect(self._on_reminder_start)
        self._reminder_card.snooze_requested.connect(self._on_reminder_snooze)
        self._reminder_card.pause_today_requested.connect(self._on_reminder_pause_today)
        self._reminder_card.dismissed.connect(self._on_reminder_dismissed)

        self._update_card = UpdateNoticeCard()
        self._update_card.view_update_requested.connect(self.open_update_dialog)
        self._update_card.skip_version_requested.connect(self._on_skip_update_version)
        self._update_worker: Optional[UpdateCheckWorker] = None
        self._update_check_manual = False
        self._pending_update: Optional[ReleaseInfo] = None

        self._tray = QSystemTrayIcon(_icon(), self._window)
        self.sync_branding()

        menu = QMenu()
        menu.aboutToShow.connect(self._sync_reminder_menu_text)
        self._show_action = QAction("显示主窗口", self._window)
        self._show_action.triggered.connect(self._show_window)
        self._pause_action = QAction("暂停 / 继续", self._window)
        self._pause_action.triggered.connect(self._engine.toggle_pause)
        self._reminder_toggle_action = QAction("今日暂停开番茄提醒", self._window)
        self._reminder_toggle_action.triggered.connect(self._toggle_reminder_today)

        self._theme_menu = menu.addMenu("切换皮肤")
        self._theme_actions: Dict[str, QAction] = {}
        for key, name in theme_names():
            action = QAction(name, self._window, checkable=True)
            action.setChecked(key == self._settings.theme)
            action.triggered.connect(lambda checked, k=key: self._switch_theme(k))
            self._theme_actions[key] = action
            self._theme_menu.addAction(action)

        self._settings_action = QAction("偏好与模型设置…", self._window)
        self._settings_action.triggered.connect(self.open_settings)
        self._check_update_action = QAction("检查更新…", self._window)
        self._check_update_action.triggered.connect(self.check_updates_manual)
        self._quit_action = QAction("退出", self._window)
        self._quit_action.triggered.connect(self._quit)

        for action in (
            self._show_action,
            self._pause_action,
            self._reminder_toggle_action,
            self._settings_action,
            self._check_update_action,
            self._quit_action,
        ):
            menu.addAction(action)

        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._on_activated)

        self._engine.phase_changed.connect(self._on_phase_changed)
        self._engine.phase_finished.connect(self._notify)
        self._window.theme_changed.connect(self._sync_theme_from_ui)
        self._window.branding_changed.connect(self.sync_branding)

    def show(self) -> None:
        self._tray.show()

    def _on_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._show_window()

    def _show_window(self) -> None:
        self._window.show_from_tray()

    def _close_to_tray(self, event) -> None:
        if self._tray.isVisible():
            self._window.hide()
            event.ignore()
        else:
            self._window.hide_capsule()
            event.accept()

    def _quit(self) -> None:
        self._reminder_card.dismiss_silently()
        self._update_card.dismiss_silently()
        if self._update_worker is not None and self._update_worker.isRunning():
            self._update_worker.wait(1000)
        self._window.hide_capsule()
        self._tray.hide()
        self._app.quit()

    def schedule_startup_update_check(self) -> None:
        if bool(getattr(self._settings, "auto_check_updates", True)):
            QTimer.singleShot(5000, self.check_updates_auto)

    def check_updates_auto(self) -> None:
        if not bool(getattr(self._settings, "auto_check_updates", True)):
            return
        self._start_update_check(manual=False)

    def check_updates_manual(self) -> None:
        self._start_update_check(manual=True)

    def _start_update_check(self, manual: bool) -> None:
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        self._update_check_manual = bool(manual)
        self._update_worker = UpdateCheckWorker(self._window)
        self._update_worker.result_ready.connect(self._on_update_check_finished)
        self._update_worker.start()

    def _on_update_check_finished(self, info: object, err: str) -> None:
        manual = self._update_check_manual
        self._update_check_manual = False

        if not isinstance(info, ReleaseInfo):
            if manual:
                QMessageBox.information(
                    self._window,
                    "检查更新",
                    err or "暂时无法连接到 GitHub 检查更新，请稍后再试。",
                )
            return

        if not is_newer_version(info.version, APP_VERSION):
            if manual:
                QMessageBox.information(
                    self._window,
                    "检查更新",
                    f"当前已是最新版本（v{APP_VERSION}）。",
                )
            return

        if manual:
            self.open_update_dialog(info)
            return

        if not should_auto_prompt(
            info.version,
            local_version=APP_VERSION,
            skipped_version=str(getattr(self._settings, "skipped_update_version", "")),
            last_prompt_iso=str(getattr(self._settings, "last_update_prompt_at", "")),
        ):
            return

        if self._engine.phase != Phase.IDLE or self._reminder_card.isVisible():
            self._pending_update = info
            return

        self._show_update_notice_card(info)

    def _show_update_notice_card(self, info: ReleaseInfo) -> None:
        self._pending_update = None
        self._settings.set(
            "last_update_prompt_at", datetime.now().isoformat(timespec="seconds")
        )
        self._update_card.show_release(info)

    def _on_skip_update_version(self, version: str) -> None:
        self._pending_update = None
        self._settings.set("skipped_update_version", str(version or "").strip())

    def open_update_dialog(
        self, release: object, dialog_parent: Optional[object] = None
    ) -> None:
        if not isinstance(release, ReleaseInfo):
            return
        self._update_card.dismiss_silently()
        self._pending_update = None
        parent_widget = dialog_parent if dialog_parent is not None else self._window
        dlg = UpdateDialog(
            release,
            self._settings,
            is_focus_busy_getter=lambda: self._engine.phase == Phase.FOCUS,
            on_skip_version=self._on_skip_update_version,
            on_apply_and_quit=self._quit,
            parent=parent_widget,
        )
        dlg.exec()

    def _sync_reminder_menu_text(self) -> None:
        if self._reminder_engine.is_paused_today():
            self._reminder_toggle_action.setText("恢复开番茄提醒")
        else:
            self._reminder_toggle_action.setText("今日暂停开番茄提醒")

    def _toggle_reminder_today(self) -> None:
        if self._reminder_engine.is_paused_today():
            self._reminder_engine.resume_today()
        else:
            self._reminder_card.dismiss_silently()
            self._reminder_engine.set_card_visible(False)
            self._reminder_engine.pause_today()
        self._sync_reminder_menu_text()

    def _on_phase_changed(self, phase: Phase) -> None:
        if phase != Phase.IDLE:
            self._reminder_card.dismiss_silently()
            self._reminder_engine.set_card_visible(False)
            self._reminder_engine.reset_interval()
            self._update_card.dismiss_silently()
        elif self._pending_update is not None and not self._reminder_card.isVisible():
            pending = self._pending_update
            if should_auto_prompt(
                pending.version,
                local_version=APP_VERSION,
                skipped_version=str(getattr(self._settings, "skipped_update_version", "")),
                last_prompt_iso=str(getattr(self._settings, "last_update_prompt_at", "")),
            ):
                self._show_update_notice_card(pending)
            else:
                self._pending_update = None

    def poll_focus_reminder(self) -> None:
        ev = self._reminder_engine.poll(
            is_pomodoro_idle=(self._engine.phase == Phase.IDLE)
        )
        if ev is None:
            return
        task_title, focus_minutes = self._window.get_pending_focus_preview()
        self._reminder_engine.set_card_visible(True)
        self._sound.play(kind="break")
        self._reminder_card.show_reminder(
            headline=str(ev.get("headline") or "来一轮专注吧 🍅"),
            task_title=task_title,
            focus_minutes=focus_minutes,
            preview=False,
        )

    def _on_reminder_start(self) -> None:
        self._reminder_engine.set_card_visible(False)
        self._reminder_engine.reset_interval()
        self._window.start_focus_from_reminder()

    def _on_reminder_snooze(self, minutes: int) -> None:
        self._reminder_engine.set_card_visible(False)
        self._reminder_engine.snooze(minutes=minutes)

    def _on_reminder_pause_today(self) -> None:
        self._reminder_engine.set_card_visible(False)
        self._reminder_engine.pause_today()
        self._sync_reminder_menu_text()

    def _on_reminder_dismissed(self) -> None:
        self._reminder_engine.set_card_visible(False)
        self._reminder_engine.reset_interval()

    def _app_title(self) -> str:
        return format_app_title(str(self._settings.user_name or "").strip())

    def sync_branding(self) -> None:
        self._tray.setToolTip(self._app_title())

    def _notify(self, phase: Phase) -> None:
        message = PHASE_MESSAGE.get(phase, "阶段结束")
        self._sound.play(kind="focus" if phase == Phase.FOCUS else "break")
        if self._tray.isVisible():
            self._tray.showMessage(
                self._app_title(),
                message,
                QSystemTrayIcon.MessageIcon.Information,
                4000,
            )

    def notify_proactive_alert(self, title: str) -> None:
        if self._tray.isVisible() and not self._window.isVisible():
            self._tray.showMessage(
                f"{self._app_title()} · {title}",
                "右侧 AI 助手为你准备了一条新建议，点击打开查看。",
                QSystemTrayIcon.MessageIcon.Information,
                5000,
            )

    def _switch_theme(self, key: str) -> None:
        self._settings.set("theme", key)
        self._apply_theme()
        self._sync_checks(key)
        self._window.refresh_theme_icons()

    def _sync_theme_from_ui(self, key: str) -> None:
        self._apply_theme()
        self._sync_checks(key)

    def _sync_checks(self, active_key: str) -> None:
        for k, action in self._theme_actions.items():
            action.setChecked(k == active_key)

    def open_settings(self) -> None:
        self._reminder_card.dismiss_silently()
        self._reminder_engine.set_card_visible(False)
        self._update_card.dismiss_silently()
        dialog = SettingsDialog(
            self._settings,
            self._window,
            on_preview_sound=lambda vol: self._sound.play(
                kind="focus", volume_override=vol
            ),
            on_preview_reminder_sound=lambda vol: self._sound.play(
                kind="break", volume_override=vol
            ),
            focus_preview_getter=self._window.get_pending_focus_preview,
            on_open_update_dialog=lambda rel, parent_w: self.open_update_dialog(
                rel, dialog_parent=parent_w
            ),
        )
        if dialog.exec():
            self._apply_theme()
            self._sync_checks(self._settings.theme)
            self.sync_branding()
            self._reminder_engine.reset_interval()
            self._window.sync_from_settings()
            self._window.dial.update()

    def _apply_theme(self) -> None:
        self._app.setStyleSheet(build_qss(self._settings.theme))


def _install_exception_hook(
    log_path: Optional[Path] = None, show_dialog: bool = True
) -> None:
    """Log uncaught exceptions and surface a friendly alert instead of silent crash."""
    target_log = log_path or (Path.home() / ".workbuddy" / "pomodoro-crash.log")
    handling = [False]

    def _handle_exception(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return

        tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        stamp = datetime.now().isoformat(timespec="seconds")
        try:
            target_log.parent.mkdir(parents=True, exist_ok=True)
            with target_log.open("a", encoding="utf-8") as fh:
                fh.write(f"[{stamp}]\n{tb_text}\n")
        except OSError:
            pass

        if sys.__stderr__ is not None:
            try:
                sys.__stderr__.write(tb_text + "\n")
            except Exception:
                pass

        if show_dialog and QApplication.instance() is not None and not handling[0]:
            handling[0] = True
            try:
                QMessageBox.warning(
                    None,
                    "发生意外错误",
                    f"刚才的操作遇到了一点小问题，软件已拦截防止闪退：\n\n{exc_value}\n\n"
                    f"详细日志已保存至：\n{target_log}",
                )
            finally:
                handling[0] = False

    sys.excepthook = _handle_exception


def main() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "ApplePomodoro.Desktop.App.1"
            )
        except Exception:
            pass

    app = QApplication(sys.argv)
    _install_exception_hook()
    _load_bundled_fonts(app)
    app.setQuitOnLastWindowClosed(False)
    app_icon = _icon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    settings = Settings()
    app.setApplicationName(format_app_title(str(settings.user_name or "").strip()))
    db = SQLiteManager()
    db.migrate_legacy_json()

    task_service = TaskService(db)
    task_service.purge_expired_trash(retention_days=3)
    project_service = ProjectService(db)
    pomodoro_service = PomodoroService(db)
    monitor = MonitorRuleEngine(task_service, pomodoro_service, settings.as_dict)
    timer_engine = TimerEngine(settings, pomodoro_service=pomodoro_service)

    llm_client = DeepSeekClient(
        api_key_getter=settings.get_api_key,
        base_url=str(settings.llm_base_url),
        default_model=str(settings.llm_default_model),
        reasoner_model=str(settings.llm_reasoner_model),
        timeout_seconds=int(settings.llm_timeout_seconds),
        max_retries=int(settings.llm_max_retries),
    )

    window = MainWindow(
        timer_engine=timer_engine,
        task_service=task_service,
        pomodoro_service=pomodoro_service,
        settings=settings,
        project_service=project_service,
    )
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)

    tool_executor = ToolExecutor(
        task_service=task_service,
        pomodoro_service=pomodoro_service,
        on_data_changed=window.worker_emit_data_changed,
        on_start_pomodoro=window.worker_emit_start_pomodoro,
        confirm_callback=window.worker_request_confirm,
        project_service=project_service,
    )
    agent_engine = AgentEngine(
        llm_client=llm_client,
        tool_executor=tool_executor,
        task_service=task_service,
        user_name_getter=lambda: str(settings.user_name or "").strip(),
    )
    window.set_agent_engine(agent_engine)

    tray = TrayController(app, window, timer_engine, settings)
    window._on_open_settings_cb = tray.open_settings
    window.set_close_handler(tray._close_to_tray)

    def _handle_monitor_event(ev):
        window.trigger_proactive_event(ev)
        tray.notify_proactive_alert(ev.get("title", "主动提醒"))

    def _on_aborted(record):
        ev = monitor.on_pomodoro_aborted(record)
        if ev is not None:
            _handle_monitor_event(ev)

    def _on_phase_changed(phase: Phase):
        if phase != Phase.FOCUS:
            for ev in monitor.flush_pending():
                _handle_monitor_event(ev)

    last_purge_at = datetime.now()

    def _on_scheduled_tick():
        nonlocal last_purge_at
        now_dt = datetime.now()
        window.sync_time_context(now=now_dt)
        if (now_dt - last_purge_at).total_seconds() >= 3600:
            last_purge_at = now_dt
            if task_service.purge_expired_trash(retention_days=3, now=now_dt) > 0:
                window.refresh_all()
        for ev in monitor.check_scheduled(now=now_dt):
            _handle_monitor_event(ev)

    timer_engine.focus_aborted.connect(_on_aborted)
    timer_engine.phase_changed.connect(_on_phase_changed)

    monitor_timer = QTimer(app)
    monitor_timer.setInterval(60_000)
    monitor_timer.timeout.connect(_on_scheduled_tick)
    monitor_timer.start()

    reminder_timer = QTimer(app)
    reminder_timer.setInterval(15_000)
    reminder_timer.timeout.connect(tray.poll_focus_reminder)
    reminder_timer.start()

    tray._apply_theme()
    tray.show()
    window.show()
    QTimer.singleShot(250, window.maybe_show_welcome_once)
    tray.schedule_startup_update_check()

    sys.exit(app.exec())
