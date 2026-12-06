from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pomodoro.core.monitor_rules import MonitorRuleEngine
from pomodoro.core.pomodoro_service import PomodoroService
from pomodoro.core.task_service import TaskService
from pomodoro.storage.db import SQLiteManager


def _default_cfg():
    return {
        "monitor_enabled": True,
        "dnd_during_pomodoro": True,
        "r1_consecutive_abort_threshold": 2,
        "r1_cooldown_minutes": 120,
        "r2_afternoon_check_time": "15:30",
        "r3_daily_review_time": "21:00",
        "r3_weekly_reasoner_weekday": 6,
    }


class TestMonitorRules(unittest.TestCase):
    def test_r1_consecutive_abort_and_cooldown(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "r1.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)
            monitor = MonitorRuleEngine(tasks, pomo, _default_cfg)

            t = tasks.create_task("硬核文档整理", priority=1)
            now = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)

            pomo.start_session(task_id=t["id"], planned_minutes=25)
            rec1 = pomo.abort_session("interrupted", note="临时电话")
            self.assertIsNone(monitor.on_pomodoro_aborted(rec1, now=now))

            pomo.start_session(task_id=t["id"], planned_minutes=25)
            rec2 = pomo.abort_session("too_hard", note="还是卡住了")
            ev2 = monitor.on_pomodoro_aborted(rec2, now=now + timedelta(minutes=15))
            self.assertIsNotNone(ev2)
            self.assertEqual(ev2["rule_id"], "R1")
            self.assertFalse(ev2["use_reasoner"])

            pomo.start_session(task_id=t["id"], planned_minutes=25)
            rec3 = pomo.abort_session("distraction")
            self.assertIsNone(
                monitor.on_pomodoro_aborted(rec3, now=now + timedelta(minutes=25))
            )

            pomo.start_session(task_id=t["id"], planned_minutes=25)
            rec4 = pomo.abort_session("fatigue")
            ev4 = monitor.on_pomodoro_aborted(rec4, now=now + timedelta(minutes=140))
            self.assertIsNotNone(ev4)
            self.assertEqual(ev4["rule_id"], "R1")

    def test_r2_afternoon_and_r3_sunday_reasoner(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "r2r3.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)
            monitor = MonitorRuleEngine(tasks, pomo, _default_cfg)

            sunday_str = "2026-12-06"
            tasks.create_task("周度总结", task_date=sunday_str, priority=1)

            events_1530 = monitor.check_scheduled(now=datetime(2026, 12, 6, 15, 30))
            self.assertEqual(len(events_1530), 1)
            self.assertEqual(events_1530[0]["rule_id"], "R2")
            self.assertEqual(events_1530[0]["model_mode"], "chat")
            self.assertFalse(events_1530[0]["use_reasoner"])

            self.assertEqual(
                monitor.check_scheduled(now=datetime(2026, 12, 6, 16, 0)), []
            )

            events_2100 = monitor.check_scheduled(now=datetime(2026, 12, 6, 21, 0))
            self.assertEqual(len(events_2100), 1)
            self.assertEqual(events_2100[0]["rule_id"], "R3")
            self.assertEqual(events_2100[0]["model_mode"], "reasoner")
            self.assertTrue(events_2100[0]["use_reasoner"])

    def test_trashed_tasks_do_not_trigger_r2_or_r3(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "trash_mon.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)
            monitor = MonitorRuleEngine(tasks, pomo, _default_cfg)

            today_str = "2026-12-03"
            t = tasks.create_task("删掉的任务", task_date=today_str, priority=1)
            tasks.soft_delete_task(t["id"])

            self.assertEqual(
                monitor.check_scheduled(now=datetime(2026, 12, 3, 15, 30)), []
            )
            self.assertEqual(
                monitor.check_scheduled(now=datetime(2026, 12, 3, 21, 0)), []
            )

    def test_dnd_during_running_pomodoro_and_flush(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "dnd.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)
            monitor = MonitorRuleEngine(tasks, pomo, _default_cfg)

            today_str = "2026-12-03"
            t = tasks.create_task("深度编码", task_date=today_str, priority=1)

            pomo.start_session(task_id=t["id"], planned_minutes=25)
            events_while_running = monitor.check_scheduled(
                now=datetime(2026, 12, 3, 15, 30)
            )
            self.assertEqual(events_while_running, [])
            self.assertEqual(len(monitor.pending_triggers), 1)
            self.assertEqual(monitor.flush_pending(), [])

            pomo.complete_session()
            flushed = monitor.flush_pending()
            self.assertEqual(len(flushed), 1)
            self.assertEqual(flushed[0]["rule_id"], "R2")
            self.assertEqual(monitor.pending_triggers, [])


if __name__ == "__main__":
    unittest.main()
