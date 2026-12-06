from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pomodoro.agent.actions import (
    format_tool_receipt,
    parse_reply_and_actions,
    render_bubble_html,
    strip_streaming_actions,
)
from pomodoro.agent.engine import AgentEngine
from pomodoro.agent.llm_client import DeepSeekClient, DeepSeekError
from pomodoro.agent.prompts import STATIC_SYSTEM_PROMPT
from pomodoro.agent.tools import MAX_TOOL_OUTPUT_CHARS, TOOLS_SCHEMA, ToolExecutor
from pomodoro.core.pomodoro_service import PomodoroService
from pomodoro.core.task_service import TaskService
from pomodoro.storage.db import SQLiteManager


def _make_chunk(content=None, reasoning=None, tool_calls=None):
    delta = SimpleNamespace(
        content=content,
        reasoning_content=reasoning,
        tool_calls=tool_calls,
    )
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta)])


def _make_tool_delta(index, tc_id=None, name=None, arguments=None):
    return SimpleNamespace(
        index=index,
        id=tc_id,
        function=SimpleNamespace(name=name, arguments=arguments),
    )


class _ScriptedOpenAIClient:
    """Mock OpenAI client returning scripted stream chunks per call."""

    def __init__(self, handler):
        self.calls = []
        self._handler = handler
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return self._handler(len(self.calls) - 1, kwargs)


class TestAgentTools(unittest.TestCase):
    def test_prefix_cache_byte_identical_across_turns(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "cache.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            def handler(idx, kwargs):
                return iter([_make_chunk(content=f"回复-{idx}")])

            mock_sdk = _ScriptedOpenAIClient(handler)
            client = DeepSeekClient(
                api_key_getter=lambda: "sk-dummy", client_override=mock_sdk
            )
            executor = ToolExecutor(tasks, pomo)
            engine = AgentEngine(client, executor, tasks)

            engine.run_turn("今天有什么任务？", now=datetime(2026, 12, 3, 9, 0))
            engine.run_turn("再帮我看看进度", now=datetime(2026, 12, 3, 14, 30))

            self.assertEqual(len(mock_sdk.calls), 2)
            c0, c1 = mock_sdk.calls[0], mock_sdk.calls[1]
            self.assertEqual(c0["messages"][0], c1["messages"][0])
            self.assertEqual(c0["messages"][0]["content"], STATIC_SYSTEM_PROMPT)
            self.assertEqual(c0["tools"], c1["tools"])
            self.assertEqual(len(c0["tools"]), 9)
            self.assertEqual(c0["tools"], TOOLS_SCHEMA)

    def test_trash_excluded_from_agent_and_completed_history_tool(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "history_tool.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            t_active = tasks.create_task("保留任务", priority=1)
            t_trashed = tasks.create_task("回收站任务", priority=1)
            tasks.postpone_tasks([t_trashed["id"]], "2026-12-03")
            tasks.postpone_tasks([t_trashed["id"]], "2026-12-03")
            tasks.soft_delete_task(t_trashed["id"])

            t_done = tasks.create_task("已完成架构升级")
            tasks.complete_task(t_done["id"])

            executor = ToolExecutor(tasks, pomo)

            overview = json.loads(executor.execute("get_today_overview", "{}"))
            overview_ids = {t["id"] for t in overview["tasks"]}
            self.assertIn(t_active["id"], overview_ids)
            self.assertNotIn(t_trashed["id"], overview_ids)

            procrast = json.loads(
                executor.execute("get_procrastinated_tasks", {"min_postpone": 2})
            )
            self.assertEqual(procrast["count"], 0)

            start_res = json.loads(
                executor.execute(
                    "start_pomodoro_for_task",
                    {"task_id": t_trashed["id"], "minutes": 25},
                )
            )
            self.assertIn("error", start_res)

            hist = json.loads(
                executor.execute(
                    "get_completed_history", {"days": 7, "keyword": "架构"}
                )
            )
            self.assertEqual(hist["count"], 1)
            self.assertEqual(hist["tasks"][0]["id"], t_done["id"])

    def test_tool_loop_and_batch_reschedule_confirm(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "tools.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            today = date.today().isoformat()
            tomorrow = (date.today() + timedelta(days=1)).isoformat()
            t1 = tasks.create_task("任务一", task_date=today, priority=1)
            t2 = tasks.create_task("任务二", task_date=today, priority=2)

            pomo.start_session(task_id=t1["id"], planned_minutes=25)
            pomo.complete_session()

            confirm_decisions = [False, True]
            confirm_prompts = []

            def confirm_cb(desc):
                confirm_prompts.append(desc)
                return confirm_decisions.pop(0)

            def handler(idx, kwargs):
                if idx == 0:
                    return iter([
                        _make_chunk(
                            tool_calls=[
                                _make_tool_delta(0, "call_1", "get_today_overview", "{}")
                            ]
                        )
                    ])
                if idx == 1:
                    args = json.dumps(
                        {"task_ids": [t1["id"], t2["id"]], "target_date": tomorrow}
                    )
                    return iter([
                        _make_chunk(
                            tool_calls=[
                                _make_tool_delta(0, "call_2", "reschedule_tasks", args)
                            ]
                        )
                    ])
                if idx == 2:
                    return iter([_make_chunk(content="已取消顺延，保持今日计划。")])
                if idx == 3:
                    args = json.dumps(
                        {"task_ids": [t1["id"], t2["id"]], "target_date": tomorrow}
                    )
                    return iter([
                        _make_chunk(
                            tool_calls=[
                                _make_tool_delta(0, "call_3", "reschedule_tasks", args)
                            ]
                        )
                    ])
                return iter([_make_chunk(content="已将 2 项任务顺延至明天。")])

            mock_sdk = _ScriptedOpenAIClient(handler)
            client = DeepSeekClient(
                api_key_getter=lambda: "sk-dummy", client_override=mock_sdk
            )
            executor = ToolExecutor(tasks, pomo, confirm_callback=confirm_cb)
            engine = AgentEngine(client, executor, tasks)

            ans1 = engine.run_turn("把今天没做完的顺延到明天")
            self.assertIn("取消", ans1)
            self.assertEqual(len(confirm_prompts), 1)
            self.assertEqual(tasks.get_task(t1["id"])["task_date"], today)

            ans2 = engine.run_turn("确认顺延到明天")
            self.assertIn("顺延", ans2)
            self.assertEqual(tasks.get_task(t1["id"])["task_date"], tomorrow)
            self.assertEqual(tasks.get_task(t2["id"])["postpone_count"], 1)

    def test_self_heal_max_steps_and_output_truncation(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "guard.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            for i in range(40):
                tasks.create_task(f"超长任务名称-{i}-" + ("专注细节" * 20))

            executor = ToolExecutor(tasks, pomo)
            raw = executor.execute("get_today_overview", "{}")
            self.assertLessEqual(len(raw), MAX_TOOL_OUTPUT_CHARS)
            parsed = json.loads(raw)
            self.assertTrue(parsed.get("_truncated"))

            err_out = executor.execute("reschedule_tasks", "{invalid_json")
            self.assertIn("error", json.loads(err_out))

            def infinite_tool_handler(idx, kwargs):
                return iter([
                    _make_chunk(
                        tool_calls=[
                            _make_tool_delta(
                                0, f"call_{idx}", "get_today_overview", "{}"
                            )
                        ]
                    )
                ])

            mock_sdk = _ScriptedOpenAIClient(infinite_tool_handler)
            client = DeepSeekClient(
                api_key_getter=lambda: "sk-dummy", client_override=mock_sdk
            )
            engine = AgentEngine(client, executor, tasks, max_steps=6)

            ans = engine.run_turn("一直查下去")
            self.assertIn("步骤过多", ans)
            self.assertEqual(len(mock_sdk.calls), 6)

    def test_start_pomodoro_conflict_and_offline_graceful_error(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "offline.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            t = tasks.create_task("写测试")
            pomo.start_session(task_id=t["id"], planned_minutes=25)

            executor = ToolExecutor(tasks, pomo)
            res = json.loads(
                executor.execute(
                    "start_pomodoro_for_task", {"task_id": t["id"], "minutes": 15}
                )
            )
            self.assertEqual(res["status"], "conflict")

            attempts = {"count": 0}

            def timeout_handler(idx, kwargs):
                attempts["count"] += 1
                raise TimeoutError("Read timed out")

            mock_sdk = _ScriptedOpenAIClient(timeout_handler)
            client = DeepSeekClient(
                api_key_getter=lambda: "sk-dummy",
                max_retries=2,
                client_override=mock_sdk,
            )
            with patch("pomodoro.agent.llm_client.time.sleep", lambda _s: None):
                with self.assertRaises(DeepSeekError):
                    client.stream_chat([{"role": "user", "content": "hi"}])

            self.assertEqual(attempts["count"], 3)

    def test_actions_parsing_html_and_tool_receipts(self):
        # 1. Streaming hides partial or complete ```actions block
        partial = "今天先拆成小步吧。\n\n```actions\n[{\"type\": \"start_focus\""
        self.assertEqual(strip_streaming_actions(partial), "今天先拆成小步吧。")

        # 2. Full parse: validates types, clamps minutes (5..45), limits to 3 actions
        raw_reply = (
            "核心问题不在写代码，而在入口太大。\n\n"
            "- 先明确输入输出\n"
            "- 只跑通最简条件\n\n"
            "```actions\n"
            "[\n"
            '  {"type": "start_focus", "label": "先冲 90 分", "task_id": 5, "minutes": 90},\n'
            '  {"type": "split_and_focus", "label": "拆成 2 步", "parent_task_id": 5, "subtasks": ["步骤A", "步骤B"], "minutes": 3},\n'
            '  {"type": "send_prompt", "label": "换个思路", "prompt": "换一种拆法"},\n'
            '  {"type": "send_prompt", "label": "多余第4个", "prompt": "不应保留"}\n'
            "]\n"
            "```"
        )
        clean, actions = parse_reply_and_actions(raw_reply)
        self.assertNotIn("```actions", clean)
        self.assertEqual(len(actions), 3)
        self.assertEqual(actions[0]["minutes"], 45)
        self.assertEqual(actions[1]["minutes"], 5)
        self.assertEqual(actions[1]["subtasks"], ["步骤A", "步骤B"])
        self.assertEqual(actions[2]["type"], "send_prompt")

        # Tolerates malformed JSON gracefully
        broken = "简要建议。\n```actions\n{not_json\n```"
        b_clean, b_actions = parse_reply_and_actions(broken)
        self.assertEqual(b_clean, "简要建议。")
        self.assertEqual(b_actions, [])

        # 3. Spacious HTML rendering escapes HTML and sets 165% line-height
        html_out = render_bubble_html("先做 **核心模块** <script>alert(1)</script>\n\n1. 第一步\n2. 第二步")
        self.assertIn("line-height: 165%", html_out)
        self.assertIn("<b>核心模块</b>", html_out)
        self.assertIn("&lt;script&gt;", html_out)
        self.assertIn("<ol ", html_out)

        # 4. Tool receipt formatting matches real tools.py return shapes
        self.assertIsNone(
            format_tool_receipt("get_today_overview", "{}", '{"tasks": []}')
        )
        self.assertIsNone(
            format_tool_receipt(
                "reschedule_tasks", "{}", '{"cancelled_by_user": true}'
            )
        )
        self.assertIsNone(
            format_tool_receipt(
                "start_pomodoro_for_task", "{}", '{"status": "conflict"}'
            )
        )
        self.assertEqual(
            format_tool_receipt(
                "create_or_split_tasks",
                '{"parent_task_id": 5}',
                '{"created_count": 3, "tasks": []}',
            ),
            "✓ 已拆分为 3 个子任务",
        )
        self.assertEqual(
            format_tool_receipt(
                "start_pomodoro_for_task",
                '{"task_id": 5, "minutes": 15}',
                '{"status": "started", "task_id": 5, "minutes": 15}',
            ),
            "✓ 已启动 15 分钟专注",
        )
        self.assertEqual(
            format_tool_receipt(
                "save_memory_note", "{}", '{"saved": true, "id": 1}'
            ),
            "✓ 已归档复盘笔记",
        )

    def test_engine_emits_tool_receipt_and_strips_actions_from_history(self):
        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "receipt.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            def handler(idx, kwargs):
                if idx == 0:
                    args = json.dumps(
                        {"parent_task_id": None, "tasks": [{"title": "写单元测试"}]},
                        ensure_ascii=False,
                    )
                    return iter([
                        _make_chunk(
                            tool_calls=[
                                _make_tool_delta(
                                    0, "call_r1", "create_or_split_tasks", args
                                )
                            ]
                        )
                    ])
                return iter([
                    _make_chunk(
                        content=(
                            "已创建任务。\n\n"
                            "```actions\n"
                            '[{"type": "start_focus", "label": "开始 15 分钟", "task_id": 1, "minutes": 15}]\n'
                            "```"
                        )
                    )
                ])

            mock_sdk = _ScriptedOpenAIClient(handler)
            client = DeepSeekClient(
                api_key_getter=lambda: "sk-dummy", client_override=mock_sdk
            )
            executor = ToolExecutor(tasks, pomo)
            engine = AgentEngine(client, executor, tasks)

            receipts = []
            ans = engine.run_turn("帮我建一个测试任务", on_tool_done=receipts.append)
            self.assertIn("```actions", ans)
            self.assertEqual(receipts, ["✓ 已创建 1 个任务"])
            _, saved_assistant_msg = engine.get_history_turns()[-1]
            self.assertNotIn("```actions", saved_assistant_msg)

    def test_dynamic_user_name_preserves_prefix_cache(self):
        self.assertNotIn("FocusAgent", STATIC_SYSTEM_PROMPT)
        self.assertNotIn("小满", STATIC_SYSTEM_PROMPT)

        with tempfile.TemporaryDirectory() as td:
            db = SQLiteManager(Path(td) / "name_cache.db")
            tasks = TaskService(db)
            pomo = PomodoroService(db)

            current_name = {"value": "小满"}

            def handler(idx, kwargs):
                return iter([_make_chunk(content=f"收到-{idx}")])

            mock_sdk = _ScriptedOpenAIClient(handler)
            client = DeepSeekClient(
                api_key_getter=lambda: "sk-dummy", client_override=mock_sdk
            )
            executor = ToolExecutor(tasks, pomo)
            engine = AgentEngine(
                client,
                executor,
                tasks,
                user_name_getter=lambda: current_name["value"],
            )

            t1 = datetime(2026, 6, 15, 10, 0)
            engine.run_turn("今天先做什么", now=t1)

            current_name["value"] = "小美"
            engine.run_turn("下午怎么安排", now=t1)

            current_name["value"] = ""
            engine.run_turn("晚上呢", now=t1)

            self.assertEqual(len(mock_sdk.calls), 3)
            for call in mock_sdk.calls:
                self.assertEqual(call["messages"][0]["content"], STATIC_SYSTEM_PROMPT)

            msg_1 = mock_sdk.calls[0]["messages"][-1]["content"]
            msg_2 = mock_sdk.calls[1]["messages"][-1]["content"]
            msg_3 = mock_sdk.calls[2]["messages"][-1]["content"]

            self.assertIn("当前使用者称呼：小满", msg_1)
            self.assertIn("当前使用者称呼：小美", msg_2)
            self.assertNotIn("当前使用者称呼：", msg_3)


if __name__ == "__main__":
    unittest.main()
