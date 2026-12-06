from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..core.task_service import TaskService
from .actions import format_tool_receipt, strip_streaming_actions
from .llm_client import DeepSeekClient
from .prompts import STATIC_SYSTEM_PROMPT, build_dynamic_user_message
from .tools import TOOLS_SCHEMA, TOOL_STATUS_LABELS, ToolExecutor


class AgentEngine:
    """ReAct agent loop with prefix-cache-friendly messages and sliding window history."""

    def __init__(
        self,
        llm_client: DeepSeekClient,
        tool_executor: ToolExecutor,
        task_service: TaskService,
        max_steps: int = 6,
        max_history_turns: int = 12,
        user_name_getter: Optional[Callable[[], str]] = None,
    ) -> None:
        self._llm = llm_client
        self._tools = tool_executor
        self._tasks = task_service
        self.max_steps = int(max_steps)
        self.max_history_turns = int(max_history_turns)
        self._user_name_getter = user_name_getter
        # 仅保留干净的 (user_msg, assistant_msg) 文本回合，保证滑动裁剪时不破坏 tool_call 配对
        self._history: List[Tuple[str, str]] = []

    def clear_history(self) -> None:
        self._history.clear()

    def get_history_turns(self) -> List[Tuple[str, str]]:
        return list(self._history)

    def build_messages(
        self,
        user_text: str,
        now: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        # 1. 静态前缀永远放在 messages[0]
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": STATIC_SYSTEM_PROMPT}
        ]
        # 2. 滑动窗口内的历史回合（仅干净文本）
        for u_msg, a_msg in self._history[-self.max_history_turns :]:
            messages.append({"role": "user", "content": u_msg})
            messages.append({"role": "assistant", "content": a_msg})

        # 3. 动态尾巴：最近 3 条长期记忆 + 当前触发时间 + 当前称呼 + 用户请求
        memories = self._tasks.get_recent_memories(limit=3)
        current_name = (
            self._user_name_getter() if self._user_name_getter is not None else None
        )
        dynamic_user_msg = build_dynamic_user_message(
            user_text=user_text,
            memories=memories,
            now=now,
            user_name=current_name,
        )
        messages.append({"role": "user", "content": dynamic_user_msg})
        return messages

    def run_turn(
        self,
        user_text: str,
        use_reasoner: bool = False,
        on_thinking: Optional[Callable[[str], None]] = None,
        on_text: Optional[Callable[[str], None]] = None,
        on_tool_status: Optional[Callable[[str], None]] = None,
        on_tool_done: Optional[Callable[[str], None]] = None,
        now: Optional[datetime] = None,
    ) -> str:
        messages = self.build_messages(user_text=user_text, now=now)
        dynamic_user_content = messages[-1]["content"]

        for _ in range(self.max_steps):
            assistant_msg = self._llm.stream_chat(
                messages=messages,
                tools=TOOLS_SCHEMA,
                use_reasoner=use_reasoner,
                on_thinking=on_thinking,
                on_text=on_text,
            )

            tool_calls = assistant_msg.get("tool_calls") or []
            if not tool_calls:
                final_text = (assistant_msg.get("content") or "").strip()
                clean_history_text = strip_streaming_actions(final_text)
                self._append_history(dynamic_user_content, clean_history_text)
                return final_text

            msg_entry: Dict[str, Any] = {
                "role": "assistant",
                "content": assistant_msg.get("content") or "",
                "tool_calls": tool_calls,
            }
            if use_reasoner and assistant_msg.get("reasoning_content"):
                msg_entry["reasoning_content"] = assistant_msg["reasoning_content"]
            messages.append(msg_entry)

            for tc in tool_calls:
                fn_info = tc.get("function", {})
                fn_name = fn_info.get("name", "")
                raw_args = fn_info.get("arguments", "{}")
                if on_tool_status is not None:
                    label = TOOL_STATUS_LABELS.get(fn_name, f"正在执行 {fn_name}…")
                    on_tool_status(label)
                tool_output = self._tools.execute(fn_name, raw_args)
                if on_tool_done is not None:
                    receipt = format_tool_receipt(fn_name, raw_args, tool_output)
                    if receipt:
                        on_tool_done(receipt)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.get("id", "call_0"),
                        "content": tool_output,
                    }
                )

        stop_msg = "任务步骤过多，已暂停执行，请缩小范围后重试。"
        if on_text is not None:
            on_text(stop_msg)
        self._append_history(dynamic_user_content, stop_msg)
        return stop_msg

    def _append_history(self, user_content: str, assistant_content: str) -> None:
        self._history.append((user_content, assistant_content))
        if len(self._history) > self.max_history_turns:
            self._history = self._history[-self.max_history_turns :]
