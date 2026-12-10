from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pomodoro.core.focus_reminder import (
    StartFocusReminderEngine,
    format_reminder_minutes,
    is_within_active_hours,
    normalize_hhmm,
    normalize_schedule_times,
)
from pomodoro.settings import Settings
from pomodoro.theme import THEMES, build_qss

try:
    from PyQt6.QtCore import QEvent, QPointF, Qt
    from PyQt6.QtGui import QEnterEvent
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication
    from pomodoro.app import TrayController
    from pomodoro.core.pomodoro_service import PomodoroService
    from pomodoro.core.project_service import ProjectService
    from pomodoro.core.task_service import TaskService
    from pomodoro.focus_reminder_card import StartFocusReminderCard
    from pomodoro.settings_dialog import SettingsDialog
    from pomodoro.storage.db import SQLiteManager
    from pomodoro.timer import Phase, TimerEngine
    from pomodoro.ui import MainWindow

    HAS_PYQT6 = True
except ImportError:
    HAS_PYQT6 = False


class TestFocusReminderEngine(unittest.TestCase):
    def _make_cfg(self, **overrides):
        cfg = {
            "focus_reminder_interval_enabled": True,
            "focus_reminder_interval_minutes": 60,
            "focus_reminder_schedule_enabled": False,
            "focus_reminder_schedule_times": ["09:30", "14:00"],
            "focus_reminder_active_hours_enabled": True,
            "focus_reminder_active_start": "09:00",
            "focus_reminder_active_end": "21:00",
        }
        cfg.update(overrides)
        return cfg

    def test_helpers_normalize_and_format(self) -> None:
        self.assertEqual(normalize_hhmm("9:5"), "09:05")
        self.assertEqual(normalize_hhmm("23:59"), "23:59")
        self.assertIsNone(normalize_hhmm("24:00"))
        self.assertIsNone(normalize_hhmm("abc"))

        self.assertEqual(
            normalize_schedule_times(["14:00", "9:30", "14:00", "99:99", "08:00"]),
            ["08:00", "09:30", "14:00"],
        )
        self.assertEqual(format_reminder_minutes(45), "45 分钟")
        self.assertEqual(format_reminder_minutes(60), "1 小时")
        self.assertEqual(format_reminder_minutes(90), "1 小时 30 分钟")

    def test_active_hours_daytime_overnight_and_disabled(self) -> None:
        t0859 = datetime(2026, 12, 10, 8, 59, 0)
        t0900 = datetime(2026, 12, 10, 9, 0, 0)
        t2100 = datetime(2026, 12, 10, 21, 0, 0)
        t2101 = datetime(2026, 12, 10, 21, 1, 0)

        self.assertFalse(is_within_active_hours(t0859, True, "09:00", "21:00"))
        self.assertTrue(is_within_active_hours(t0900, True, "09:00", "21:00"))
        self.assertTrue(is_within_active_hours(t2100, True, "09:00", "21:00"))
        self.assertFalse(is_within_active_hours(t2101, True, "09:00", "21:00"))

        # Disabled -> 24/7
        self.assertTrue(is_within_active_hours(t0859, False, "09:00", "21:00"))

        # Overnight 22:00 -> 06:00
        self.assertTrue(
            is_within_active_hours(datetime(2026, 12, 10, 23, 30), True, "22:00", "06:00")
        )
        self.assertTrue(
            is_within_active_hours(datetime(2026, 12, 10, 5, 30), True, "22:00", "06:00")
        )
        self.assertFalse(
            is_within_active_hours(datetime(2026, 12, 10, 14, 0), True, "22:00", "06:00")
        )

    def test_interval_accumulation_away_pause_sleep_clamp_and_focus_reset(self) -> None:
        cfg = self._make_cfg(focus_reminder_interval_minutes=10)
        fake_idle = [0.0]
        engine = StartFocusReminderEngine(
            lambda: cfg,
            idle_seconds_provider=lambda: fake_idle[0],
            user_away_threshold_seconds=300,
        )

        t = datetime(2026, 12, 10, 10, 0, 0)
        # First poll establishes anchor
        self.assertIsNone(engine.poll(True, now=t))

        # +60s active -> 60s
        t += timedelta(seconds=60)
        self.assertIsNone(engine.poll(True, now=t))
        self.assertEqual(engine.active_idle_seconds, 60.0)

        # User away >= 300s -> does not accumulate
        fake_idle[0] = 350.0
        t += timedelta(seconds=60)
        self.assertIsNone(engine.poll(True, now=t))
        self.assertEqual(engine.active_idle_seconds, 60.0)

        # User returns, large sleep gap of 1000s -> clamped to 120s
        fake_idle[0] = 1.0
        t += timedelta(seconds=1000)
        self.assertIsNone(engine.poll(True, now=t))
        self.assertEqual(engine.active_idle_seconds, 180.0)

        # Focusing resets accumulated idle
        t += timedelta(seconds=30)
        self.assertIsNone(engine.poll(False, now=t))
        self.assertEqual(engine.active_idle_seconds, 0.0)

        # Accumulate full 10m (600s) over 6 polls of 100s
        for _ in range(5):
            t += timedelta(seconds=100)
            self.assertIsNone(engine.poll(True, now=t))
        t += timedelta(seconds=100)
        ev = engine.poll(True, now=t)
        self.assertIsNotNone(ev)
        self.assertEqual(ev["kind"], "interval")
        self.assertIn("10 分钟", ev["headline"])
        self.assertEqual(engine.active_idle_seconds, 0.0)

    def test_schedule_single_fire_busy_skip_away_skip_and_next_day_reset(self) -> None:
        cfg = self._make_cfg(
            focus_reminder_interval_enabled=True,
            focus_reminder_interval_minutes=60,
            focus_reminder_schedule_enabled=True,
            focus_reminder_schedule_times=["09:30", "14:00"],
        )
        fake_idle = [0.0]
        engine = StartFocusReminderEngine(
            lambda: cfg,
            idle_seconds_provider=lambda: fake_idle[0],
        )

        # Pre-accumulate 300s active idle
        engine.poll(True, now=datetime(2026, 12, 10, 9, 24, 0))
        engine.poll(True, now=datetime(2026, 12, 10, 9, 25, 0))
        self.assertEqual(engine.active_idle_seconds, 60.0)

        # Hit 09:30 -> triggers schedule once and resets interval counter
        ev = engine.poll(True, now=datetime(2026, 12, 10, 9, 30, 10))
        self.assertIsNotNone(ev)
        self.assertEqual(ev["kind"], "schedule")
        self.assertEqual(ev["slot"], "09:30")
        self.assertEqual(engine.active_idle_seconds, 0.0)

        # Subsequent poll in same minute 09:30 -> does NOT double fire
        self.assertIsNone(engine.poll(True, now=datetime(2026, 12, 10, 9, 30, 45)))

        # Busy at 14:00 -> skipped and NOT retroactively emitted at 14:01
        self.assertIsNone(engine.poll(False, now=datetime(2026, 12, 10, 14, 0, 15)))
        self.assertIsNone(engine.poll(True, now=datetime(2026, 12, 10, 14, 1, 15)))

        # Next day 09:30 fires again
        ev_next = engine.poll(True, now=datetime(2026, 12, 11, 9, 30, 5))
        self.assertIsNotNone(ev_next)
        self.assertEqual(ev_next["kind"], "schedule")

        # Away at 14:00 next day -> silently skipped even if returning within same minute
        fake_idle[0] = 320.0
        self.assertIsNone(engine.poll(True, now=datetime(2026, 12, 11, 14, 0, 5)))
        fake_idle[0] = 0.0
        self.assertIsNone(engine.poll(True, now=datetime(2026, 12, 11, 14, 0, 35)))

    def test_snooze_and_pause_today(self) -> None:
        cfg = self._make_cfg(focus_reminder_interval_minutes=60)
        engine = StartFocusReminderEngine(
            lambda: cfg,
            idle_seconds_provider=lambda: 0.0,
        )
        t0 = datetime(2026, 12, 10, 10, 0, 0)
        engine.snooze(15, now=t0)

        self.assertIsNone(engine.poll(True, now=t0 + timedelta(minutes=14)))
        ev = engine.poll(True, now=t0 + timedelta(minutes=15))
        self.assertIsNotNone(ev)
        self.assertEqual(ev["kind"], "snooze")

        # Pause today blocks interval until tomorrow
        engine.pause_today(now=t0)
        self.assertTrue(engine.is_paused_today(now=t0))
        self.assertIsNone(engine.poll(True, now=t0 + timedelta(minutes=16)))

        # Next day auto-resumes
        tomorrow = datetime(2026, 12, 11, 10, 0, 0)
        self.assertFalse(engine.is_paused_today(now=tomorrow))
        self.assertIsNone(engine.poll(True, now=tomorrow))


class TestFocusReminderSettings(unittest.TestCase):
    def test_defaults_clamping_and_empty_slots_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / "settings.json"
            sec_path = Path(td) / "secrets.json"

            s = Settings(path=cfg_path, secrets_path=sec_path)
            self.assertTrue(s.focus_reminder_interval_enabled)
            self.assertEqual(s.focus_reminder_interval_minutes, 60)
            self.assertFalse(s.focus_reminder_schedule_enabled)
            self.assertEqual(s.focus_reminder_schedule_times, ["09:30", "14:00"])
            self.assertTrue(s.focus_reminder_active_hours_enabled)
            self.assertEqual(s.focus_reminder_active_start, "09:00")
            self.assertEqual(s.focus_reminder_active_end, "21:00")

            # Save out-of-range + empty slot list
            s.update_many(
                {
                    "focus_reminder_interval_minutes": 999,
                    "focus_reminder_schedule_times": [],
                    "focus_reminder_active_start": "bad",
                    "focus_reminder_active_end": "22:30",
                }
            )

            s2 = Settings(path=cfg_path, secrets_path=sec_path)
            self.assertEqual(s2.focus_reminder_interval_minutes, 240)
            self.assertEqual(s2.focus_reminder_schedule_times, [])
            self.assertEqual(s2.focus_reminder_active_start, "09:00")
            self.assertEqual(s2.focus_reminder_active_end, "22:30")

    def test_all_themes_contain_reminder_selectors(self) -> None:
        for key in THEMES:
            qss = build_qss(key)
            self.assertIn("QFrame#focusReminderCard", qss)
            self.assertIn("QPushButton#focusReminderPrimaryBtn", qss)
            self.assertIn("QFrame#reminderTimeChip", qss)
            self.assertIn("QFrame#settingsSidebar", qss)
            self.assertIn("QFrame#settingsGroupCard", qss)
            self.assertIn("QFrame#appleStepper", qss)
            self.assertIn("QFrame#appleTimePopup", qss)
            self.assertIn("QFrame#appleSegTrack", qss)


@unittest.skipUnless(HAS_PYQT6, "PyQt6 required for reminder card & dialog UI tests")
class TestFocusReminderUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def test_reminder_card_flags_signals_and_hover_auto_hide(self) -> None:
        card = StartFocusReminderCard(auto_hide_ms=150)
        flags = card.windowFlags()
        self.assertTrue(bool(flags & Qt.WindowType.WindowDoesNotAcceptFocus))
        self.assertTrue(bool(flags & Qt.WindowType.WindowStaysOnTopHint))
        self.assertTrue(card.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating))

        started = []
        snoozed = []
        paused_today = []
        dismissed = []
        card.start_focus_requested.connect(lambda: started.append(True))
        card.snooze_requested.connect(lambda m: snoozed.append(m))
        card.pause_today_requested.connect(lambda: paused_today.append(True))
        card.dismissed.connect(lambda: dismissed.append(True))

        card.show_reminder("已经忙了 1 小时，来一轮专注吧 🍅", "修正调查问卷", 15)
        self.assertTrue(card.isVisible())
        self.assertIn("修正调查问卷", card._subtitle_label.text())
        self.assertIn("15 分钟", card._subtitle_label.text())

        # Hover pauses timer past 150ms
        card.enterEvent(QEnterEvent(QPointF(10, 10), QPointF(10, 10), QPointF(10, 10)))
        QTest.qWait(220)
        self.assertTrue(card.isVisible())

        # Leave resumes timer -> auto hides & emits dismissed
        card.leaveEvent(QEvent(QEvent.Type.Leave))
        QTest.qWait(260)
        self.assertFalse(card.isVisible())
        self.assertEqual(len(dismissed), 1)

        # Button actions
        card.show_reminder("测试", "", 25)
        card._start_btn.click()
        self.assertEqual(len(started), 1)

        card.show_reminder("测试", "", 25)
        card._snooze_btn.click()
        self.assertEqual(snoozed, [15])

        card.show_reminder("测试", "", 25)
        card._pause_today_btn.click()
        self.assertEqual(len(paused_today), 1)
        card.close()

    def test_settings_dialog_reminder_tab_loads_and_saves(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = Path(td) / "settings.json"
            sec_path = Path(td) / "secrets.json"
            settings = Settings(path=cfg_path, secrets_path=sec_path)
            settings.set("sound_enabled", False)

            dlg = SettingsDialog(
                settings,
                focus_preview_getter=lambda: ("测试任务", 45),
            )
            dlg.select_page(1)
            self.assertEqual(dlg._pages_stack.currentIndex(), 1)
            self.assertFalse(dlg._rem_custom_row.isVisible())

            # Select custom interval -> expands AppleStepper row
            dlg.rem_interval_pills.set_current_data(-1)
            dlg._on_rem_pill_selected(-1)
            self.assertFalse(dlg._rem_custom_row.isHidden())
            dlg.rem_interval_spin.setValue(75)

            # Toggle schedule ON, remove 14:00, add 16:45
            dlg.rem_schedule_check.setChecked(True)
            dlg._on_remove_schedule_slot("14:00")
            dlg._add_schedule_slot("16:45")

            # Change active hours via AppleTimePickerButton and disable active-hours toggle
            dlg.rem_active_start_btn.set_time_str("08:30")
            dlg.rem_active_end_btn.set_time_str("22:15")
            dlg.rem_active_check.setChecked(False)

            # Update monitor page AppleStepper + AppleTimePickerButton
            dlg.r1_spin.setValue(4)
            dlg.r2_time_btn.set_time_str("16:00")
            dlg.r3_time_btn.set_time_str("21:30")

            dlg._on_preview_reminder()
            self.assertIsNotNone(dlg._preview_card)
            self.assertTrue(dlg._preview_card.isVisible())

            dlg._on_accept()
            self.assertFalse(dlg._preview_card.isVisible())

            reloaded = Settings(path=cfg_path, secrets_path=sec_path)
            self.assertTrue(reloaded.focus_reminder_interval_enabled)
            self.assertEqual(reloaded.focus_reminder_interval_minutes, 75)
            self.assertTrue(reloaded.focus_reminder_schedule_enabled)
            self.assertEqual(reloaded.focus_reminder_schedule_times, ["09:30", "16:45"])
            self.assertFalse(reloaded.focus_reminder_active_hours_enabled)
            self.assertEqual(reloaded.focus_reminder_active_start, "08:30")
            self.assertEqual(reloaded.focus_reminder_active_end, "22:15")
            self.assertEqual(reloaded.r1_consecutive_abort_threshold, 4)
            self.assertEqual(reloaded.r2_afternoon_check_time, "16:00")
            self.assertEqual(reloaded.r3_daily_review_time, "21:30")
            dlg.close()

    def test_main_window_and_tray_reminder_integration(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "test.db"
            cfg_path = Path(td) / "settings.json"
            sec_path = Path(td) / "secrets.json"
            db = SQLiteManager(db_path=db_path)
            tasks = TaskService(db)
            projects = ProjectService(db)
            pomo = PomodoroService(db)
            settings = Settings(path=cfg_path, secrets_path=sec_path)
            settings.set("sound_enabled", False)
            settings.set("focus_reminder_active_hours_enabled", False)
            engine = TimerEngine(settings, pomodoro_service=pomo, idle_seconds_provider=lambda: 0.0)

            task = tasks.create_task("写接口文档")
            win = MainWindow(
                timer_engine=engine,
                task_service=tasks,
                pomodoro_service=pomo,
                settings=settings,
                project_service=projects,
            )
            win._bound_task_id = int(task["id"])
            title, mins = win.get_pending_focus_preview()
            self.assertEqual(title, "写接口文档")
            self.assertEqual(mins, int(settings.focus_minutes))

            tray = TrayController(self._app, win, engine, settings)
            tray._reminder_engine._idle_provider = lambda: 0.0
            tray._reminder_engine.snooze(
                15, now=datetime.now() - timedelta(minutes=16)
            )
            tray.poll_focus_reminder()
            self.assertTrue(tray._reminder_card.isVisible())
            self.assertIn("写接口文档", tray._reminder_card._subtitle_label.text())

            tray._reminder_card._start_btn.click()
            self.assertEqual(engine.phase, Phase.FOCUS)
            self.assertFalse(tray._reminder_card.isVisible())

            tray._toggle_reminder_today()
            self.assertTrue(tray._reminder_engine.is_paused_today())
            self.assertEqual(tray._reminder_toggle_action.text(), "恢复开番茄提醒")

            engine.reset()
            tray._reminder_card.dismiss_silently()
            tray._reminder_card.deleteLater()
            tray._tray.hide()
            tray._tray.deleteLater()
            win.hide_capsule()
            win.close()
            win.deleteLater()
            self._app.processEvents()


if __name__ == "__main__":
    unittest.main()
