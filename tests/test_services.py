from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pomodoro.core.pomodoro_service import (
    PomodoroService,
    STATE_IDLE,
    STATE_PAUSED,
    STATE_RUNNING,
    format_effect_digest,
)
from pomodoro.core.project_service import ProjectService
from pomodoro.core.task_service import (
    TaskService,
    extract_time_hhmm,
    format_deadline_countdown,
    format_focus_duration,
    group_tasks_by_project,
    organize_todo_pool,
)
from pomodoro.gift_profile import (
    DAILY_QUOTES,
    LATE_NIGHT_QUOTES,
    SPECIAL_DATE_QUOTES,
    format_app_title,
    format_assistant_title,
    format_greeting_line,
    format_greeting_title,
    format_welcome_eyebrow,
    format_welcome_title,
    get_greeting_period,
)
from pomodoro.quotes import (
    format_quote_display,
    get_quote,
    is_late_night,
    should_reset_quote,
)
from pomodoro.settings import FOCUS_OPTIONS, Settings
from pomodoro.storage.db import SQLiteManager
from pomodoro.theme import DEFAULT_THEME, THEMES, build_qss


class TestServices(unittest.TestCase):
    def test_wal_and_schema_creation(self):
        with tempfile.TemporaryDirectory() as td:
            db_file = Path(td) / "test_focus.db"
            db = SQLiteManager(db_file)
            with db.connection() as conn:
                mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
                tables = {
                    row[0]
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    ).fetchall()
                }
                cols = {
                    row[1]
                    for row in conn.execute("PRAGMA table_info(tasks);").fetchall()
                }
            self.assertEqual(mode.lower(), "wal")
            self.assertTrue({"tasks", "pomodoro_logs", "agent_memory"}.issubset(tables))
            self.assertIn("deleted_at", cols)

    def test_legacy_db_alter_table_adds_deleted_at(self):
        with tempfile.TemporaryDirectory() as td:
            db_file = Path(td) / "old_v10.db"
            conn = sqlite3.connect(str(db_file))
            conn.execute(
                """
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    task_date TEXT NOT NULL,
                    priority INTEGER NOT NULL DEFAULT 2,
                    status TEXT NOT NULL DEFAULT 'todo',
                    estimated_pomodoros INTEGER NOT NULL DEFAULT 1,
                    completed_pomodoros INTEGER NOT NULL DEFAULT 0,
                    postpone_count INTEGER NOT NULL DEFAULT 0,
                    parent_task_id INTEGER NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT NULL
                )
                """
            )
            conn.execute(
                """
                INSERT INTO tasks (title, task_date, created_at, updated_at)
                VALUES ('历史遗留任务', '2026-12-01', '2026-12-01T10:00:00', '2026-12-01T10:00:00')
                """
            )
            conn.commit()
            conn.close()

            db = SQLiteManager(db_file)
            svc = TaskService(db)
            pool = svc.get_active_todo_pool(today_date="2026-12-03")
            self.assertEqual(len(pool), 1)
            self.assertEqual(pool[0]["title"], "历史遗留任务")
            self.assertTrue(pool[0]["is_carried_over"])

    def test_active_todo_pool_and_completed_history(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "pool.db")
            svc = TaskService(db)
            today = "2026-12-03"
            yesterday = "2026-12-02"
            tomorrow = "2026-12-04"
            old_day = "2026-11-20"

            t_carry = svc.create_task("昨天未完", task_date=yesterday, priority=2)
            t_today = svc.create_task("今天待办", task_date=today, priority=1)
            t_future = svc.create_task("明天计划", task_date=tomorrow, priority=1)
            t_done_today = svc.create_task("今天完成", task_date=today, priority=2)
            svc.complete_task(t_done_today["id"])

            # 模拟昨日已完成与较早已完成
            t_done_yest = svc.create_task("昨天完成-Python接口", task_date=yesterday)
            t_done_old = svc.create_task("上月完成-旧项目", task_date=old_day)
            with db.connection() as conn:
                conn.execute(
                    "UPDATE tasks SET status='done', completed_at=? WHERE id=?",
                    (f"{today}T12:00:00", t_done_today["id"]),
                )
                conn.execute(
                    "UPDATE tasks SET status='done', completed_at=? WHERE id=?",
                    (f"{yesterday}T18:00:00", t_done_yest["id"]),
                )
                conn.execute(
                    "UPDATE tasks SET status='done', completed_at=? WHERE id=?",
                    (f"{old_day}T18:00:00", t_done_old["id"]),
                )

            pool = svc.get_active_todo_pool(today_date=today)
            pool_ids = {t["id"]: t for t in pool}
            self.assertIn(t_carry["id"], pool_ids)
            self.assertTrue(pool_ids[t_carry["id"]]["is_carried_over"])
            self.assertIn(t_today["id"], pool_ids)
            self.assertFalse(pool_ids[t_today["id"]]["is_carried_over"])
            self.assertIn(t_done_today["id"], pool_ids)
            self.assertNotIn(t_future["id"], pool_ids)
            self.assertNotIn(t_done_yest["id"], pool_ids)

            hist_7 = svc.get_completed_history(days=7, today_date=today)
            self.assertEqual(
                [h["id"] for h in hist_7], [t_done_today["id"], t_done_yest["id"]]
            )
            hist_30 = svc.get_completed_history(days=30, today_date=today)
            self.assertEqual(len(hist_30), 3)
            hist_kw = svc.get_completed_history(
                days=None, keyword="python", today_date=today
            )
            self.assertEqual([h["id"] for h in hist_kw], [t_done_yest["id"]])

    def test_clear_restore_and_3day_purge_preserves_pomodoro_logs(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "trash.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            now = datetime(2026, 12, 3, 15, 0, 0)
            today = now.date().isoformat()

            t1 = tasks.create_task("未完成项", task_date=today)
            t2 = tasks.create_task("今日已完成项", task_date=today)
            tasks.complete_task(t2["id"])
            with db.connection() as conn:
                conn.execute(
                    "UPDATE tasks SET completed_at=? WHERE id=?",
                    (f"{today}T11:00:00", t2["id"]),
                )

            # 给 t2 跑一个完整番茄钟，确认物理删除后专注统计不丢
            pomo.start_session(task_id=t2["id"], planned_minutes=25)
            pomo.complete_session()

            # 1. 仅清空今日已完成
            cnt1 = tasks.clear_todo_tasks(
                mode="completed_today", today_date=today, now=now
            )
            self.assertEqual(cnt1, 1)
            self.assertEqual(
                [t["id"] for t in tasks.get_active_todo_pool(today_date=today)],
                [t1["id"]],
            )

            # 恢复 t2 后仍为 'done'
            restored = tasks.restore_task(t2["id"], now=now)
            self.assertIsNotNone(restored)
            self.assertEqual(restored["status"], "done")
            self.assertIsNone(restored["deleted_at"])

            # 2. 清空当前全部
            cnt2 = tasks.clear_todo_tasks(
                mode="all_current", today_date=today, now=now
            )
            self.assertEqual(cnt2, 2)
            self.assertEqual(tasks.get_active_todo_pool(today_date=today), [])

            trash_list = tasks.get_trash_tasks(retention_days=3, now=now)
            self.assertEqual(len(trash_list), 2)
            self.assertIn("剩余 3 天", trash_list[0]["remaining_label"])

            # 71 小时后尚未到期，不清理
            self.assertEqual(
                tasks.purge_expired_trash(
                    retention_days=3, now=now + timedelta(hours=71)
                ),
                0,
            )
            # 满 72 小时后自动物理删除
            purged = tasks.purge_expired_trash(
                retention_days=3, now=now + timedelta(hours=72)
            )
            self.assertEqual(purged, 2)
            self.assertEqual(tasks.get_trash_tasks(retention_days=3), [])

            # 历史番茄钟时长依然保留（task_id 被 ON DELETE SET NULL 置空）
            stats = pomo.get_stats(days=7)
            self.assertEqual(stats["period"]["total_completed"], 1)
            self.assertEqual(stats["period"]["total_focus_minutes"], 25)

    def test_task_postpone_and_split(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "tasks.db")
            svc = TaskService(db)

            today = date.today().isoformat()
            tomorrow = (date.today() + timedelta(days=1)).isoformat()
            day_after = (date.today() + timedelta(days=2)).isoformat()

            parent = svc.create_task(
                "写季度复盘报告", task_date=today, priority=1, estimated_pomodoros=3
            )
            svc.postpone_tasks([parent["id"]], tomorrow)
            svc.postpone_tasks([parent["id"]], day_after)

            refreshed = svc.get_task(parent["id"])
            self.assertIsNotNone(refreshed)
            self.assertEqual(refreshed["postpone_count"], 2)
            self.assertEqual(refreshed["task_date"], day_after)

            procrastinated = svc.get_procrastinated_tasks(min_postpone=2)
            self.assertEqual(len(procrastinated), 1)
            self.assertEqual(procrastinated[0]["id"], parent["id"])

            children = svc.split_task(
                parent["id"],
                [
                    {"title": "列出本周3个核心产出", "estimated_pomodoros": 1},
                    {"title": "补全数据截图与结尾", "estimated_pomodoros": 1},
                ],
            )
            self.assertEqual(len(children), 2)
            for c in children:
                self.assertEqual(c["parent_task_id"], parent["id"])
                self.assertEqual(c["task_date"], day_after)
                self.assertEqual(c["priority"], 1)

    def test_pomodoro_state_machine_and_conflict(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "pomo.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            t = tasks.create_task("核心算法调试", priority=1, estimated_pomodoros=2)
            state = pomo.start_session(task_id=t["id"], planned_minutes=25)
            self.assertEqual(state["state"], STATE_RUNNING)

            with self.assertRaises(RuntimeError):
                pomo.start_session(task_id=t["id"], planned_minutes=15)

            self.assertEqual(pomo.pause_session()["state"], STATE_PAUSED)
            self.assertEqual(pomo.resume_session()["state"], STATE_RUNNING)

            pomo.update_remaining(15 * 60)
            log1 = pomo.abort_session("too_hard", note="边界条件没想清")
            self.assertEqual(log1["status"], "aborted")
            self.assertEqual(log1["actual_minutes"], 10)
            self.assertEqual(pomo.get_state()["state"], STATE_IDLE)

            pomo.start_session(task_id=t["id"], planned_minutes=25)
            log2 = pomo.complete_session(note="搞定")
            self.assertEqual(log2["status"], "completed")
            self.assertEqual(pomo.get_state()["state"], STATE_IDLE)

            updated_task = tasks.get_task(t["id"])
            self.assertEqual(updated_task["completed_pomodoros"], 1)

            stats = pomo.get_stats(days=7)
            self.assertEqual(stats["today"]["completed_count"], 1)
            self.assertEqual(stats["today"]["aborted_count"], 1)
            self.assertEqual(stats["today"]["consecutive_aborted"], 0)

    def test_pomodoro_shorten_rescue_actual_minutes_and_completion(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "rescue.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            t = tasks.create_task("降时冲刺测试任务", priority=1)
            # 1. 原定 25 分钟，跑了 4 分钟后降时再冲 5 分钟并完成 -> 真实专注 9 分钟，记为完成
            pomo.start_session(task_id=t["id"], planned_minutes=25)
            pomo.update_remaining(21 * 60)
            res = pomo.shorten_session(5)
            self.assertEqual(res["state"], STATE_RUNNING)
            self.assertEqual(res["remaining_seconds"], 5 * 60)

            log_ok = pomo.complete_session()
            self.assertEqual(log_ok["status"], "completed")
            self.assertEqual(log_ok["actual_minutes"], 9)
            self.assertIn("降时冲刺完成", log_ok["note"])
            self.assertEqual(tasks.get_task(t["id"])["completed_pomodoros"], 1)

            # 2. 原定 25 分钟，跑了 4 分钟 -> 降时冲 5 分钟 -> 又跑了 2 分钟后中断 -> 累计 6 分钟
            pomo.start_session(task_id=t["id"], planned_minutes=25)
            pomo.update_remaining(21 * 60)
            pomo.shorten_session(5)
            pomo.update_remaining(3 * 60)
            log_abort = pomo.abort_session("fatigue", note="实在困了")
            self.assertEqual(log_abort["status"], "aborted")
            self.assertEqual(log_abort["actual_minutes"], 6)

    def test_multithread_wal_read_write_and_legacy_migration(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            legacy_json = td_path / "pomodoro-data.json"
            legacy_json.write_text(
                json.dumps(
                    {
                        "tasks": [
                            {
                                "id": "abc",
                                "title": "旧任务A",
                                "done": False,
                                "created_at": "2026-12-01T10:00:00",
                            },
                            {
                                "id": "def",
                                "title": "旧任务B",
                                "done": True,
                                "created_at": "2026-12-01T11:00:00",
                            },
                        ],
                        "history": [
                            {
                                "id": "h1",
                                "task_id": "abc",
                                "task_title": "旧任务A",
                                "minutes": 25,
                                "finished_at": "2026-12-01T10:30:00",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            db = SQLiteManager(td_path / "concurrent.db")
            mig1 = db.migrate_legacy_json(legacy_json)
            mig2 = db.migrate_legacy_json(legacy_json)
            self.assertEqual(mig1, {"migrated": True, "tasks": 2, "logs": 1})
            self.assertEqual(mig2, {"migrated": False, "tasks": 0, "logs": 0})

            tasks = TaskService(db)
            pomo = PomodoroService(db)
            errors = []

            def writer():
                try:
                    for i in range(50):
                        tasks.create_task(f"并发任务-{i}")
                except Exception as exc:
                    errors.append(exc)

            def reader():
                try:
                    for _ in range(50):
                        pomo.get_stats(days=7)
                        tasks.get_today_summary()
                except Exception as exc:
                    errors.append(exc)

            t1 = threading.Thread(target=writer)
            t2 = threading.Thread(target=reader)
            t1.start()
            t2.start()
            t1.join()
            t2.join()

            self.assertEqual(errors, [])

    def test_settings_secret_isolation(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            settings_path = td_path / "settings.json"
            secrets_path = td_path / "secrets.json"
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("DEEPSEEK_API_KEY", None)
                s = Settings(path=settings_path, secrets_path=secrets_path)
                s.set("theme", "cream_sage")
                s.set_api_key("sk-test-secret-123")

                raw_settings = settings_path.read_text(encoding="utf-8")
                self.assertNotIn("sk-test-secret-123", raw_settings)
                self.assertEqual(s.get_api_key(), "sk-test-secret-123")
                os.environ.pop("DEEPSEEK_API_KEY", None)

    def test_focus_pin_and_position_defaults(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            settings_path = td_path / "settings.json"
            secrets_path = td_path / "secrets.json"
            s = Settings(path=settings_path, secrets_path=secrets_path)
            self.assertTrue(s.focus_always_on_top)
            self.assertIsNone(s.focus_window_pos)
            self.assertIsNone(s.capsule_window_pos)

            s.set("focus_always_on_top", False)
            s.set("focus_window_pos", [120, 80])
            s.set("capsule_window_pos", [1600, 40])

            s2 = Settings(path=settings_path, secrets_path=secrets_path)
            self.assertFalse(s2.focus_always_on_top)
            self.assertEqual(s2.focus_window_pos, [120, 80])
            self.assertEqual(s2.capsule_window_pos, [1600, 40])

    def test_all_themes_render_qss(self):
        self.assertIn("sakura_mist", THEMES)
        self.assertEqual(DEFAULT_THEME, "sakura_mist")
        for theme_vals in THEMES.values():
            for token in ("tomato_light", "tomato_accent", "tomato_dark"):
                self.assertIn(token, theme_vals)
        for key in list(THEMES.keys()) + ["unknown_fallback_theme"]:
            qss = build_qss(key)
            for selector in (
                "#focusCapsule",
                "#hoverIconBtn",
                "#focusControlsOverlay",
                "#toolbarBtn",
                "#segmentedControl",
                "#applePillSelect",
                "#chatComposer",
                "#appleTogglePill",
                "#receiptPill",
                "#actionPrimaryBtn",
                "#actionSecondaryBtn",
                "#actionHeader",
                "#projectCard",
                "#projectProgress",
                "#docLinkBtn",
                "#projectTag",
                "#breakCardTitle",
                "#breakTimeLabel",
                "#breakStrip",
                "#breakProgress",
                "#completedTimeLabel",
                "#expandTaskHintBtn",
                "#collapseChevronBtn",
                "#moreDotsBtn",
                "#todayProgressRibbon",
                "#viewSwitcherBtn",
                "#drawerGrabberBtn",
                "#greetingTitleBtn",
                "#greetingNameBtn",
                "#greetingNameAddBtn",
                "#greetingNameEdit",
                "#greetingSubline",
                "#focusTargetBtn",
                "#groupHeaderLabel",
                "#rowProjectBtn",
                "#companionToggleBtn",
                "#topMenuBtn",
                "#welcomeDialog",
                "#welcomeCard",
                "#welcomeTitle",
                "#welcomeBody",
                "#welcomeFooter",
                "#todoSortBtn",
                "#prioExclaimBtn",
                "#rowPrioBtn",
                "#focusTimeBadge",
                "#groupDeadlineLabel",
                "#groupDeadlineUrgent",
                "#chatEffectBar",
                "#chatHistoryToggleBtn",
                "#actionLinkBtn",
            ):
                self.assertIn(selector, qss)

    def test_focus_options_cap_at_45_and_clamp_legacy(self):
        self.assertEqual(FOCUS_OPTIONS, [5, 15, 25, 45, 60])
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            settings_path = td_path / "settings.json"
            secrets_path = td_path / "secrets.json"

            settings_path.write_text(
                json.dumps({"focus_minutes": 60, "sound_volume": 150}),
                encoding="utf-8",
            )
            s_60 = Settings(path=settings_path, secrets_path=secrets_path)
            self.assertEqual(s_60.focus_minutes, 60)
            self.assertEqual(s_60.sound_volume, 100)

            settings_path.write_text(
                json.dumps({"focus_minutes": 90, "sound_volume": -10}),
                encoding="utf-8",
            )
            s_high = Settings(path=settings_path, secrets_path=secrets_path)
            self.assertEqual(s_high.focus_minutes, 60)
            self.assertEqual(s_high.sound_volume, 0)

            settings_path.write_text(
                json.dumps({"focus_minutes": 10}), encoding="utf-8"
            )
            s_mid = Settings(path=settings_path, secrets_path=secrets_path)
            self.assertIn(s_mid.focus_minutes, FOCUS_OPTIONS)
            self.assertEqual(s_mid.sound_volume, 30)

    def test_gentle_chime_wav_synthesis(self):
        import io
        import struct
        import wave
        from pomodoro.sound import synthesize_break_chime, synthesize_focus_chime

        focus_wav = synthesize_focus_chime()
        break_wav = synthesize_break_chime()
        for wav_bytes in (focus_wav, break_wav):
            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getsampwidth(), 2)
                self.assertEqual(wf.getframerate(), 44100)
                nframes = wf.getnframes()
                self.assertGreater(nframes, 10000)
                pcm = struct.unpack(f"<{nframes}h", wf.readframes(nframes))
                peak = max(abs(x) for x in pcm) / 32767.0
                self.assertGreater(peak, 0.1)
                self.assertLess(peak, 0.70)
        self.assertGreater(len(focus_wav), len(break_wav))

    def test_extract_time_hhmm_and_task_panel_default(self):
        self.assertEqual(extract_time_hhmm("2026-12-05T11:34:56"), ("11:34", "2026-12-05 11:34"))
        self.assertEqual(extract_time_hhmm(None), ("", ""))
        self.assertEqual(extract_time_hhmm("not-a-timestamp"), ("", ""))

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            s = Settings(path=td_path / "s.json", secrets_path=td_path / "sec.json")
            self.assertFalse(s.task_panel_visible)
            s.set("task_panel_visible", True)
            s2 = Settings(path=td_path / "s.json", secrets_path=td_path / "sec.json")
            self.assertTrue(s2.task_panel_visible)

    def test_gift_quotes_special_late_night_and_click_next(self):
        self.assertGreaterEqual(len(DAILY_QUOTES), 60)
        self.assertGreaterEqual(len(LATE_NIGHT_QUOTES), 12)
        self.assertEqual(len(set(DAILY_QUOTES)), len(DAILY_QUOTES))
        self.assertEqual(len(set(LATE_NIGHT_QUOTES)), len(LATE_NIGHT_QUOTES))

        forbidden_terms = ("魔鬼约会学", "牵手丘比特", "男性思维", "女生聊天")
        for text in tuple(DAILY_QUOTES) + tuple(LATE_NIGHT_QUOTES):
            self.assertTrue(text.strip())
            for term in forbidden_terms:
                self.assertNotIn(term, text)

        self.assertFalse(is_late_night(datetime(2026, 6, 15, 22, 29)))
        self.assertTrue(is_late_night(datetime(2026, 6, 15, 22, 30)))
        self.assertTrue(is_late_night(datetime(2026, 6, 16, 1, 30)))
        self.assertTrue(is_late_night(datetime(2026, 6, 16, 4, 59)))
        self.assertFalse(is_late_night(datetime(2026, 6, 16, 5, 0)))

        day_dt = datetime(2026, 6, 15, 14, 0)
        q_day_0 = get_quote(10, now=day_dt, offset=0)
        q_day_1 = get_quote(10, now=day_dt, offset=1)
        self.assertEqual(q_day_0["kind"], "daily")
        self.assertIn(q_day_0["text"], DAILY_QUOTES)
        self.assertIn(q_day_1["text"], DAILY_QUOTES)
        self.assertNotEqual(q_day_0["text"], q_day_1["text"])
        self.assertEqual(format_quote_display(q_day_0), q_day_0["text"])
        self.assertNotIn("——", format_quote_display(q_day_0))

        night_dt = datetime(2026, 6, 15, 23, 15)
        q_night_0 = get_quote(10, now=night_dt, offset=0)
        q_night_1 = get_quote(10, now=night_dt, offset=1)
        self.assertEqual(q_night_0["kind"], "late_night")
        self.assertIn(q_night_0["text"], LATE_NIGHT_QUOTES)
        self.assertIn(q_night_1["text"], LATE_NIGHT_QUOTES)
        self.assertNotEqual(q_night_0["text"], q_night_1["text"])

        with patch.dict(SPECIAL_DATE_QUOTES, {"05-20": "测试纪念日彩蛋"}):
            special_dt = datetime(2026, 5, 20, 10, 0)
            q_spec = get_quote(5, now=special_dt, offset=0)
            q_spec_next = get_quote(5, now=special_dt, offset=1)
            self.assertEqual(q_spec["kind"], "special")
            self.assertEqual(q_spec["text"], "测试纪念日彩蛋")
            self.assertEqual(q_spec_next["kind"], "daily")
            self.assertIn(q_spec_next["text"], DAILY_QUOTES)

    def test_welcome_shown_and_default_theme_persistence(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            s_path = td_path / "s.json"
            sec_path = td_path / "sec.json"
            s = Settings(path=s_path, secrets_path=sec_path)
            self.assertEqual(s.theme, "sakura_mist")
            self.assertFalse(s.welcome_shown)

            s.set("welcome_shown", True)
            s2 = Settings(path=s_path, secrets_path=sec_path)
            self.assertTrue(s2.welcome_shown)

    def test_custom_user_name_persistence_and_branding_formatters(self):
        self.assertEqual(format_app_title("小满"), "小满的番茄钟")
        self.assertEqual(format_assistant_title("小满"), "小满的搭子")
        self.assertEqual(format_welcome_eyebrow("小满"), "小满的番茄钟")
        self.assertEqual(format_welcome_title("小满"), "你好，小满")
        self.assertEqual(format_greeting_title("晚上好", "小满"), "晚上好，小满")
        self.assertEqual(
            format_greeting_line("早上好", "12月05日", "小满"),
            "早上好，小满 · 12月05日",
        )

        self.assertEqual(format_app_title("  小美 "), "小美的番茄钟")
        self.assertEqual(format_assistant_title("  小美 "), "小美的搭子")
        self.assertEqual(format_greeting_title("早上好", "  小美 "), "早上好，小美")
        self.assertEqual(format_welcome_title("  小美 "), "你好，小美")

        for empty_name in ("", "   "):
            self.assertEqual(format_app_title(empty_name), "番茄钟")
            self.assertEqual(format_assistant_title(empty_name), "专注搭子")
            self.assertEqual(format_welcome_eyebrow(empty_name), "番茄钟")
            self.assertEqual(format_welcome_title(empty_name), "你好")
            self.assertEqual(format_greeting_title("下午好", empty_name), "下午好")
            self.assertEqual(
                format_greeting_line("晚上好", "12月05日", empty_name),
                "晚上好 · 12月05日",
            )

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            s_path = td_path / "s.json"
            sec_path = td_path / "sec.json"

            s = Settings(path=s_path, secrets_path=sec_path)
            self.assertEqual(s.user_name, "")

            s.set("user_name", "小满")
            s2 = Settings(path=s_path, secrets_path=sec_path)
            self.assertEqual(s2.user_name, "小满")

            s2.set("user_name", "")
            s3 = Settings(path=s_path, secrets_path=sec_path)
            self.assertEqual(s3.user_name, "")

    def test_greeting_periods_and_quote_boundary_sync(self):
        cases = (
            (datetime(2026, 12, 6, 4, 59), "夜深了"),
            (datetime(2026, 12, 6, 5, 0), "早上好"),
            (datetime(2026, 12, 6, 11, 59), "早上好"),
            (datetime(2026, 12, 6, 12, 0), "下午好"),
            (datetime(2026, 12, 6, 17, 59), "下午好"),
            (datetime(2026, 12, 6, 18, 0), "晚上好"),
            (datetime(2026, 12, 6, 22, 29), "晚上好"),
            (datetime(2026, 12, 6, 22, 30), "夜深了"),
            (datetime(2026, 12, 6, 1, 30), "夜深了"),
        )
        for dt, expected in cases:
            self.assertEqual(get_greeting_period(dt), expected)

        # 同日同态（10:00 -> 14:00）不重置，保留用户手动选出的句子
        self.assertFalse(
            should_reset_quote(date(2026, 12, 6), False, datetime(2026, 12, 6, 14, 0))
        )
        # 同晚深夜（23:10 -> 次日 01:00）不跨天重置仅在跨 date 时触发；同日深夜内不重置
        self.assertFalse(
            should_reset_quote(date(2026, 12, 6), True, datetime(2026, 12, 6, 23, 59))
        )
        # 同日进入深夜 22:30 -> 重置
        self.assertTrue(
            should_reset_quote(date(2026, 12, 6), False, datetime(2026, 12, 6, 22, 30))
        )
        # 跨夜到次日上午（昨晚 23:00 深夜 -> 次日 11:24 白天）-> 重置
        self.assertTrue(
            should_reset_quote(date(2026, 12, 5), True, datetime(2026, 12, 6, 11, 24))
        )
        # 凌晨 05:00 退出深夜 -> 重置
        self.assertTrue(
            should_reset_quote(date(2026, 12, 6), True, datetime(2026, 12, 6, 5, 0))
        )

    def test_group_tasks_by_project_rules(self):
        # 1. 全是零散任务 -> 不输出分组头
        flat_tasks = [
            {"id": 1, "title": "t1", "parent_task_id": None, "project_id": None, "project_name": None},
            {"id": 2, "title": "t2", "parent_task_id": None, "project_id": None, "project_name": None},
        ]
        groups_flat = group_tasks_by_project(flat_tasks)
        self.assertEqual(len(groups_flat), 1)
        self.assertIsNone(groups_flat[0]["header"])
        self.assertEqual([t["id"] for t, _ in groups_flat[0]["items"]], [1, 2])

        # 2. 有项目归属 + 零散任务 + 子任务紧随父任务 -> 输出项目分组及末尾"零散事项"
        mixed_tasks = [
            {"id": 10, "title": "零散1", "parent_task_id": None, "project_id": None, "project_name": None},
            {"id": 20, "title": "项目任务", "parent_task_id": None, "project_id": 7, "project_name": "每日沟通", "project_color": "#5E7D6A"},
            {"id": 21, "title": "子任务", "parent_task_id": 20, "project_id": 7, "project_name": "每日沟通", "project_color": "#5E7D6A"},
        ]
        groups_mixed = group_tasks_by_project(mixed_tasks)
        self.assertEqual([g["header"] for g in groups_mixed], ["每日沟通", "零散事项"])
        self.assertEqual(groups_mixed[0]["project_color"], "#5E7D6A")
        self.assertEqual(
            [(t["id"], is_child) for t, is_child in groups_mixed[0]["items"]],
            [(20, False), (21, True)],
        )
        self.assertEqual([t["id"] for t, _ in groups_mixed[1]["items"]], [10])

        # 3. 开启 filter_project_id 时 -> 不输出多余分组头
        filtered_only = [t for t in mixed_tasks if t.get("project_id") == 7]
        groups_filtered = group_tasks_by_project(filtered_only, filter_project_id=7)
        self.assertEqual(len(groups_filtered), 1)
        self.assertIsNone(groups_filtered[0]["header"])
        self.assertEqual([t["id"] for t, _ in groups_filtered[0]["items"]], [20, 21])

    def test_format_focus_duration_and_deadline_countdown(self):
        self.assertEqual(format_focus_duration(0), "")
        self.assertEqual(format_focus_duration(-5), "")
        self.assertEqual(format_focus_duration(45), "45m")
        self.assertEqual(format_focus_duration(60), "1h")
        self.assertEqual(format_focus_duration(75), "1h 15m")

        ref = date(2026, 12, 7)
        self.assertIsNone(format_deadline_countdown(None, today=ref))
        self.assertIsNone(format_deadline_countdown("bad-date", today=ref))
        self.assertIsNone(format_deadline_countdown("2026-12-20", today=ref))
        self.assertEqual(
            format_deadline_countdown("2026-12-12", today=ref), ("剩 5 天", False)
        )
        self.assertEqual(
            format_deadline_countdown("2026-12-10", today=ref), ("剩 3 天", True)
        )
        self.assertEqual(
            format_deadline_countdown("2026-12-07", today=ref), ("今日截止", True)
        )
        self.assertEqual(
            format_deadline_countdown("2026-12-05", today=ref), ("已超期 2 天", True)
        )

    def test_todo_pool_focus_minutes_and_three_sort_modes(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            db = SQLiteManager(td_path / "app.db")
            ps = ProjectService(db)
            ts = TaskService(db)
            settings_path = td_path / "settings.json"
            sec_path = td_path / "secrets.json"

            settings_path.write_text(
                json.dumps({"todo_sort_mode": "invalid_mode"}), encoding="utf-8"
            )
            s = Settings(path=settings_path, secrets_path=sec_path)
            self.assertEqual(s.todo_sort_mode, "project")
            s.set("todo_sort_mode", "time")
            s2 = Settings(path=settings_path, secrets_path=sec_path)
            self.assertEqual(s2.todo_sort_mode, "time")

            today_str = "2026-12-07"
            yesterday_str = "2026-12-06"
            p_near = ps.create_project(
                "紧急项目", color="#0071E3", target_date="2026-12-09"
            )
            p_far = ps.create_project(
                "常规项目", color="#5E7D6A", target_date="2026-12-30"
            )

            t_low = ts.create_task(
                "低优耗时多", task_date=yesterday_str, priority=3, project_id=p_far["id"]
            )
            t_high = ts.create_task(
                "高优耗时少", task_date=today_str, priority=1, project_id=p_far["id"]
            )
            t_mid_near = ts.create_task(
                "临近截止项目任务",
                task_date=today_str,
                priority=2,
                project_id=p_near["id"],
            )
            t_loose = ts.create_task("零散高优", task_date=today_str, priority=1)

            with db.connection() as conn:
                conn.execute(
                    """
                    INSERT INTO pomodoro_logs (
                        task_id, planned_minutes, actual_minutes, started_at, ended_at, status, abort_reason, note
                    ) VALUES
                        (?, 45, 45, '2026-12-06T10:00:00', '2026-12-06T10:45:00', 'completed', NULL, ''),
                        (?, 25, 15, '2026-12-07T09:00:00', '2026-12-07T09:15:00', 'aborted', 'interrupted', ''),
                        (?, 15, 15, '2026-12-07T11:00:00', '2026-12-07T11:15:00', 'completed', NULL, '')
                    """,
                    (t_low["id"], t_low["id"], t_high["id"]),
                )

            pool = ts.get_active_todo_pool(today_date=today_str)
            by_id = {t["id"]: t for t in pool}
            self.assertEqual(by_id[t_low["id"]]["actual_focus_minutes"], 60)
            self.assertEqual(by_id[t_low["id"]]["today_focus_minutes"], 15)
            self.assertEqual(by_id[t_high["id"]]["actual_focus_minutes"], 15)
            self.assertEqual(by_id[t_mid_near["id"]]["actual_focus_minutes"], 0)
            self.assertEqual(
                by_id[t_mid_near["id"]]["project_target_date"], "2026-12-09"
            )

            ref_today = date(2026, 12, 7)
            grp_proj = organize_todo_pool(pool, sort_mode="project", today=ref_today)
            self.assertEqual(
                [g["header"] for g in grp_proj],
                ["常规项目", "紧急项目", "零散事项"],
            )
            self.assertEqual(grp_proj[1]["project_target_date"], "2026-12-09")

            grp_urg = organize_todo_pool(pool, sort_mode="urgency", today=ref_today)
            self.assertEqual(len(grp_urg), 1)
            self.assertIsNone(grp_urg[0]["header"])
            urg_ids = [t["id"] for t, _ in grp_urg[0]["items"]]
            self.assertEqual(urg_ids[:2], [t_high["id"], t_loose["id"]])
            self.assertEqual(urg_ids[2:], [t_mid_near["id"], t_low["id"]])

            grp_time = organize_todo_pool(pool, sort_mode="time", today=ref_today)
            self.assertEqual(len(grp_time), 1)
            self.assertIsNone(grp_time[0]["header"])
            time_ids = [t["id"] for t, _ in grp_time[0]["items"]]
            self.assertEqual(time_ids[:2], [t_low["id"], t_high["id"]])

    def test_format_effect_digest(self):
        empty_line, empty_tip = format_effect_digest(
            {
                "today": {"completed_count": 0, "focus_minutes": 0},
                "period": {"total_completed": 0, "total_aborted": 0, "total_focus_minutes": 0},
            }
        )
        self.assertIn("近7天 0 番茄", empty_line)
        self.assertIn("完成第一轮番茄", empty_tip)

        line, tip = format_effect_digest(
            {
                "today": {"completed_count": 3, "focus_minutes": 65},
                "period": {
                    "total_completed": 10,
                    "total_aborted": 2,
                    "completion_rate": 0.833,
                    "total_focus_minutes": 210,
                    "abort_reason_breakdown": {"interrupted": 2},
                    "hourly_distribution": [
                        {"hour": 10, "completed": 6, "aborted": 0, "focus_minutes": 150},
                        {"hour": 15, "completed": 4, "aborted": 2, "focus_minutes": 60},
                    ],
                },
            }
        )
        self.assertEqual(line, "近7天 10 番茄 · 完成率 83% · 3h 30m")
        self.assertIn("今日已完成 3 番茄（65 分钟）", tip)
        self.assertIn("外界打断（2 次）", tip)
        self.assertIn("10:00～11:00", tip)


if __name__ == "__main__":
    unittest.main()
