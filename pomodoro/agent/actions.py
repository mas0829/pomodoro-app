from __future__ import annotations

"""Pure-Python helpers for AI bubble rich HTML, next-step action parsing, and tool receipts."""

import html
import json
import re
from typing import Any, Dict, List, Optional, Tuple

_ACTIONS_OPEN_RE = re.compile(r"```\s*actions\b", re.IGNORECASE)
_ACTIONS_BLOCK_RE = re.compile(
    r"```\s*actions\s*\n?(.*?)(?:```|$)", re.IGNORECASE | re.DOTALL
)
_ORDERED_LINE_RE = re.compile(r"^(\d+)[\.\)、]\s+(.+)$")
_BULLET_LINE_RE = re.compile(r"^(?:[-*•])\s+(.+)$")
_HEADING_LINE_RE = re.compile(r"^#{1,4}\s+(.+)$")


def strip_streaming_actions(raw_text: str) -> str:
    """Hide any complete or in-progress ```actions block while streaming."""
    if not raw_text:
        return ""
    match = _ACTIONS_OPEN_RE.search(raw_text)
    if match is None:
        return raw_text
    return raw_text[: match.start()].rstrip()


def _clamp_minutes(raw_val: Any, default: int = 15) -> int:
    try:
        val = int(raw_val)
    except (TypeError, ValueError):
        return default
    return max(5, min(60, val))


def _optional_int(raw_val: Any) -> Optional[int]:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    try:
        return int(raw_val)
    except (TypeError, ValueError):
        return None


def _normalize_action(item: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(item, dict):
        return None
    atype = str(item.get("type") or "").strip()

    if atype == "start_focus":
        minutes = _clamp_minutes(item.get("minutes"), default=15)
        label = str(item.get("label") or "").strip() or f"▶ 开始 {minutes} 分钟专注"
        return {
            "type": "start_focus",
            "label": label,
            "task_id": _optional_int(item.get("task_id")),
            "minutes": minutes,
        }

    if atype == "split_and_focus":
        raw_subtasks = item.get("subtasks")
        if not isinstance(raw_subtasks, list):
            return None
        subtasks = [str(s).strip() for s in raw_subtasks if str(s).strip()][:5]
        if not subtasks:
            return None
        minutes = _clamp_minutes(item.get("minutes"), default=15)
        start_first = bool(item.get("start_first", True))
        label = str(item.get("label") or "").strip() or "✂ 拆成小步并开始专注"
        return {
            "type": "split_and_focus",
            "label": label,
            "parent_task_id": _optional_int(item.get("parent_task_id")),
            "project_id": _optional_int(item.get("project_id")),
            "subtasks": subtasks,
            "start_first": start_first,
            "minutes": minutes,
        }

    if atype == "send_prompt":
        prompt = str(item.get("prompt") or "").strip()
        if not prompt:
            return None
        label = str(item.get("label") or "").strip() or prompt[:16]
        return {
            "type": "send_prompt",
            "label": label,
            "prompt": prompt,
        }

    return None


def parse_reply_and_actions(raw_text: str) -> Tuple[str, List[Dict[str, Any]]]:
    """Split clean body text and up to 3 validated next-step action dicts."""
    text = raw_text or ""
    match = _ACTIONS_BLOCK_RE.search(text)
    if match is None:
        return text.strip(), []

    clean_text = text[: match.start()].rstrip()
    json_payload = match.group(1).strip()
    try:
        parsed = json.loads(json_payload)
    except (json.JSONDecodeError, ValueError):
        return clean_text, []

    if not isinstance(parsed, list):
        return clean_text, []

    actions: List[Dict[str, Any]] = []
    for item in parsed:
        norm = _normalize_action(item)
        if norm is not None:
            actions.append(norm)
        if len(actions) >= 3:
            break
    return clean_text, actions


def _render_inline(text: str) -> str:
    escaped = html.escape(text, quote=False)
    escaped = re.sub(
        r"`([^`]+?)`",
        r'<code style="padding: 1px 4px; border-radius: 4px; '
        r'background-color: rgba(128, 128, 128, 0.14);">\1</code>',
        escaped,
    )
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    return escaped


def render_bubble_html(markdown_text: str) -> str:
    """Render concise Markdown into spacious rich HTML with 165% line height."""
    text = (markdown_text or "").replace("\r\n", "\n").strip()
    if not text:
        return ""

    blocks: List[Tuple[str, Any]] = []
    para_lines: List[str] = []
    list_kind: Optional[str] = None
    list_items: List[str] = []

    def _flush_para() -> None:
        if para_lines:
            blocks.append(("p", "<br>".join(_render_inline(l) for l in para_lines)))
            para_lines.clear()

    def _flush_list() -> None:
        nonlocal list_kind
        if list_kind is not None and list_items:
            blocks.append((list_kind, list(list_items)))
            list_items.clear()
        list_kind = None

    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            _flush_para()
            _flush_list()
            continue

        heading_m = _HEADING_LINE_RE.match(line)
        if heading_m is not None:
            _flush_para()
            _flush_list()
            blocks.append(("h", _render_inline(heading_m.group(1))))
            continue

        bullet_m = _BULLET_LINE_RE.match(line)
        if bullet_m is not None:
            _flush_para()
            if list_kind == "ol":
                _flush_list()
            list_kind = "ul"
            list_items.append(_render_inline(bullet_m.group(1)))
            continue

        ordered_m = _ORDERED_LINE_RE.match(line)
        if ordered_m is not None:
            _flush_para()
            if list_kind == "ul":
                _flush_list()
            list_kind = "ol"
            list_items.append(_render_inline(ordered_m.group(2)))
            continue

        _flush_list()
        para_lines.append(line)

    _flush_para()
    _flush_list()

    rendered: List[str] = []
    last_idx = len(blocks) - 1
    for idx, (btype, payload) in enumerate(blocks):
        mb = "0px" if idx == last_idx else "8px"
        if btype == "p":
            rendered.append(
                f'<p style="margin: 0 0 {mb} 0; line-height: 165%;">{payload}</p>'
            )
        elif btype == "h":
            rendered.append(
                f'<p style="margin: 4px 0 {mb} 0; font-weight: 600; line-height: 155%;">{payload}</p>'
            )
        elif btype in ("ul", "ol"):
            li_html = "".join(
                f'<li style="margin-bottom: 4px; line-height: 165%;">{item}</li>'
                for item in payload
            )
            rendered.append(
                f'<{btype} style="margin: 2px 0 {mb} -20px; padding-left: 0;">{li_html}</{btype}>'
            )

    return "".join(rendered)


def format_tool_receipt(
    fn_name: str, raw_args: str, tool_output: str
) -> Optional[str]:
    """Return a user-facing receipt badge text for successful write tool calls."""
    try:
        out = json.loads(tool_output or "{}")
    except (json.JSONDecodeError, TypeError, ValueError):
        return None

    if not isinstance(out, dict) or "error" in out or out.get("cancelled_by_user"):
        return None
    status = str(out.get("status") or "").lower()
    if status in ("cancelled", "rejected", "skipped", "conflict"):
        return None

    try:
        args = json.loads(raw_args or "{}")
        if not isinstance(args, dict):
            args = {}
    except (json.JSONDecodeError, TypeError, ValueError):
        args = {}

    if fn_name == "create_or_split_tasks":
        created = out.get("tasks") or out.get("created")
        count = int(
            out.get("created_count")
            or (len(created) if isinstance(created, list) else 0)
        )
        if count <= 0:
            return None
        if args.get("parent_task_id") is not None:
            return f"✓ 已拆分为 {count} 个子任务"
        return f"✓ 已创建 {count} 个任务"

    if fn_name == "reschedule_tasks":
        count = int(out.get("updated_count") or 0)
        if count <= 0:
            return None
        target_date = str(out.get("target_date") or "").strip()
        if target_date:
            return f"✓ 已将 {count} 项任务调整至 {target_date}"
        return f"✓ 已调整 {count} 项任务排期"

    if fn_name == "start_pomodoro_for_task":
        if status != "started":
            return None
        mins = int(out.get("minutes") or args.get("minutes") or 25)
        return f"✓ 已启动 {mins} 分钟专注"

    if fn_name == "save_memory_note":
        if not out.get("saved"):
            return None
        return "✓ 已归档复盘笔记"

    return None
