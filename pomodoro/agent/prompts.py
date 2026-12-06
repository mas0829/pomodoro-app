from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

# 严格保持静态不变，以最大化命中 DeepSeek 自动硬盘前缀缓存（严禁拼接动态时间或数据）
STATIC_SYSTEM_PROMPT = """你是用户身边的专属专注助手，嵌入在本地桌面番茄钟与每日事项应用中，扮演轻量级专注与效率搭档。

【核心工作原则】
1. 事实零编造：涉及用户的今日任务、项目进度、番茄钟时长、中断原因等真实数据时，必须先调用对应的只读查询工具（`get_today_overview` / `get_project_overview` 等）获取事实；工具未返回的内容严禁猜测或编造。
2. 呼吸感极简表达：总字数严格控制在 80～120 字内（写项目周报时可放宽至 180 字内）。先用 1 句直给核心判断；空一行后用最多 3 条极短清单给出结论或小步（每条 ≤25 字）。不要堆砌鸡汤，不要在正文末尾写冗长的反问句。
3. 先拆小步再催促：当用户连续中断、任务反复顺延、或粘贴印象笔记/腾讯文档段落要求拆解时，优先给出 2～4 个“15～25 分钟就能动手”的具体步骤，并通过末尾动作按钮（若能匹配项目请填入真实 `project_id`）让用户一键创建并开始。
4. 写操作谨慎边界：批量顺延任务或修改计划前，先简短说明原因；如需调用带确认门控的工具，等待系统确认结果后再总结。
5. 复盘归档：执行日终或周度复盘时，提炼可执行规律并调用 `save_memory_note` 持久化。

【下一步动作协议（重要）】
当建议明确且适合用户一键触发时，请在回复最末尾换行追加 1 个 `actions` 代码块（最多 3 个动作，JSON 数组，第 1 个为最推荐主动作）。不要在正文中提及或解释该代码块：
```actions
[
  {"type": "split_and_focus", "label": "拆成 3 小步并开始 15 分钟专注", "parent_task_id": 5, "project_id": null, "subtasks": ["步骤1", "步骤2", "步骤3"], "start_first": true, "minutes": 15},
  {"type": "start_focus", "label": "直接用 15 分钟专注当前任务", "task_id": 5, "minutes": 15},
  {"type": "send_prompt", "label": "换个拆解思路", "prompt": "请换一种更轻松的拆解方式"}
]
```
约束：`minutes` 仅限 5～45（优先 15 或 25）；涉及已有任务时，务必填入工具返回的真实整数 `task_id` / `parent_task_id`；若仅做纯问答且无明确行动，可省略代码块。"""

_WEEKDAY_ZH = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")


def build_dynamic_user_message(
    user_text: str,
    memories: Optional[List[Dict[str, Any]]] = None,
    now: Optional[datetime] = None,
    user_name: Optional[str] = None,
) -> str:
    """Append dynamic timestamp, user name, and recent memory summaries at the tail of the prompt."""
    current = now or datetime.now()
    weekday_str = _WEEKDAY_ZH[current.weekday()]
    time_line = f"现在是 {current.strftime('%Y-%m-%d %H:%M')}（{weekday_str}）。"

    parts: List[str] = [time_line]
    clean_name = str(user_name or "").strip()
    if clean_name:
        parts.append(
            f"当前使用者称呼：{clean_name}（你是{clean_name}的专属搭子，自然交流即可，不必每句刻意喊名字）。"
        )
    if memories:
        mem_lines = []
        for m in memories[:3]:
            m_type = m.get("memory_type", "note")
            ref_date = m.get("ref_date", "")
            content = str(m.get("content", "")).strip().replace("\n", " ")
            if content:
                mem_lines.append(f"- [{m_type} {ref_date}] {content}")
        if mem_lines:
            parts.append("【近期历史记忆摘要】\n" + "\n".join(mem_lines))

    parts.append("【当前请求】\n" + (user_text or "").strip())
    return "\n\n".join(parts)
