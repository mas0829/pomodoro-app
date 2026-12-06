from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pomodoro.agent.actions import parse_reply_and_actions
from pomodoro.agent.tools import ToolExecutor
from pomodoro.core.pomodoro_service import PomodoroService
from pomodoro.core.project_service import ProjectService, detect_link_source
from pomodoro.core.task_service import TaskService
from pomodoro.storage.db import SQLiteManager


class TestProjects(unittest.TestCase):
    def test_detect_link_source(self):
        self.assertEqual(
            detect_link_source("https://app.yinxiang.com/shard/s1/nl/abc"), "yinxiang"
        )
        self.assertEqual(
            detect_link_source("evernote:///view/12345"), "yinxiang"
        )
        self.assertEqual(
            detect_link_source("https://docs.qq.com/doc/DQWXYZ123"), "tencent_doc"
        )
        self.assertEqual(
            detect_link_source("https://github.com/org/repo"), "web"
        )

    def test_project_crud_links_and_real_focus_ledger(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "proj.db")
            projects = ProjectService(db)
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            proj = projects.create_project(
                name="FSOPR 措施筛选",
                color="#0071E3",
                target_date="2026-12-31",
                notes="打通核心规则过滤",
                links=[
                    {"title": "方案笔记", "url": "https://app.yinxiang.com/note/1"},
                    {"title": "", "url": "https://docs.qq.com/sheet/abc"},
                ],
            )
            pid = proj["id"]
            self.assertEqual(len(proj["links"]), 2)
            self.assertEqual(proj["links"][0]["source_type"], "yinxiang")
            self.assertEqual(proj["links"][1]["source_type"], "tencent_doc")
            self.assertEqual(proj["links"][1]["title"], "腾讯文档")

            t1 = tasks.create_task("梳理输入输出", priority=1, project_id=pid)
            t2 = tasks.create_task("实现过滤规则", priority=2, project_id=pid)

            pomo.start_session(task_id=t1["id"], planned_minutes=25)
            pomo.update_remaining(0)
            pomo.complete_session()
            done_t1 = tasks.complete_task(t1["id"])
            self.assertIsNotNone(done_t1["completed_at"])

            pomo.start_session(task_id=t2["id"], planned_minutes=25)
            pomo.update_remaining(15 * 60)
            pomo.abort_session("too_hard", note="边界条件复杂")

            fetched = projects.get_project(pid)
            self.assertIsNotNone(fetched)
            self.assertEqual(fetched["total_tasks"], 2)
            self.assertEqual(fetched["done_tasks"], 1)
            self.assertEqual(fetched["completed_pomodoros"], 1)
            self.assertEqual(fetched["focus_minutes"], 35)
            self.assertEqual(fetched["aborted_count"], 1)

            report = projects.format_progress_report(pid, today_date="2026-12-04")
            self.assertIn("FSOPR 措施筛选", report)
            self.assertIn("已完成 1/2 项（50%）", report)
            self.assertIn("累计专注 35 分钟", report)
            self.assertIn("https://docs.qq.com/sheet/abc", report)
            self.assertIn("梳理输入输出（🍅 1 · ", report)

            projects.update_project(pid, name="FSOPR v2", status="paused")
            projects.replace_links(
                pid, [{"title": "新文档", "url": "https://docs.qq.com/doc/new"}]
            )
            updated = projects.get_project(pid)
            self.assertEqual(updated["name"], "FSOPR v2")
            self.assertEqual(updated["status"], "paused")
            self.assertEqual(len(updated["links"]), 1)

            self.assertTrue(projects.delete_project(pid))
            self.assertIsNone(projects.get_project(pid))
            kept_t1 = tasks.get_task(t1["id"])
            self.assertIsNotNone(kept_t1)
            self.assertIsNone(kept_t1["project_id"])

    def test_legacy_db_migration_adds_project_id_and_preserves_data(self):
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "legacy_proj.db"
            conn = sqlite3.connect(str(db_path))
            conn.executescript(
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
                );
                INSERT INTO tasks (title, task_date, created_at, updated_at)
                VALUES ('历史待办', '2026-12-01', '2026-12-01T09:00:00', '2026-12-01T09:00:00');
                """
            )
            conn.commit()
            conn.close()

            db = SQLiteManager(db_path)
            with db.connection() as c2:
                cols = {r[1] for r in c2.execute("PRAGMA table_info(tasks);").fetchall()}
            self.assertIn("project_id", cols)

            tasks = TaskService(db)
            projects = ProjectService(db)
            p = projects.create_project("归属项目")
            tasks.update_task(1, project_id=p["id"])
            loaded = tasks.get_task(1)
            self.assertEqual(loaded["project_id"], p["id"])
            self.assertEqual(loaded["project_name"], "归属项目")

    def test_task_split_inherits_project_and_filter_pool(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "split_proj.db")
            projects = ProjectService(db)
            tasks = TaskService(db)

            p1 = projects.create_project("项目A")
            p2 = projects.create_project("项目B")

            parent = tasks.create_task("需求拆解", project_id=p1["id"])
            children = tasks.split_task(
                parent["id"], [{"title": "子步1"}, {"title": "子步2"}]
            )
            for c in children:
                self.assertEqual(c["project_id"], p1["id"])
                self.assertEqual(c["project_name"], "项目A")

            tasks.create_task("其他项目任务", project_id=p2["id"])
            pool_p1 = tasks.get_active_todo_pool(project_id=p1["id"])
            self.assertEqual(len(pool_p1), 3)
            self.assertTrue(all(t["project_id"] == p1["id"] for t in pool_p1))

    def test_agent_project_overview_and_split_with_project_id(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "agent_proj.db")
            projects = ProjectService(db)
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            p = projects.create_project(
                "Q4 交付",
                links=[{"title": "周会纪要", "url": "https://docs.qq.com/doc/q4"}],
            )
            executor = ToolExecutor(tasks, pomo, project_service=projects)

            created_raw = executor.execute(
                "create_or_split_tasks",
                {
                    "parent_task_id": None,
                    "project_id": p["id"],
                    "tasks": [{"title": "联调接口", "priority": 1}],
                },
            )
            created_res = json.loads(created_raw)
            self.assertEqual(created_res["created_count"], 1)
            self.assertEqual(created_res["tasks"][0]["project_id"], p["id"])

            overview_raw = executor.execute("get_project_overview", "{}")
            overview = json.loads(overview_raw)
            self.assertEqual(overview["count"], 1)
            self.assertEqual(overview["projects"][0]["name"], "Q4 交付")
            self.assertEqual(overview["projects"][0]["total_tasks"], 1)

            raw_reply = (
                "已为你规划第一步。\n\n"
                "```actions\n"
                '[{"type": "split_and_focus", "label": "写入项目并开始", "project_id": '
                + str(p["id"])
                + ', "subtasks": ["写测试用例"], "minutes": 15}]\n'
                "```"
            )
            _clean, actions = parse_reply_and_actions(raw_reply)
            self.assertEqual(actions[0]["project_id"], p["id"])


if __name__ == "__main__":
    unittest.main()
