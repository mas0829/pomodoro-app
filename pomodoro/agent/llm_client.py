from __future__ import annotations

import logging
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


class DeepSeekError(RuntimeError):
    """Normalized exception for DeepSeek API failures."""


def _is_retryable_exception(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    if status_code is not None:
        return status_code == 429 or int(status_code) >= 500
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    retry_tokens = ("timeout", "timed out", "connection", "rate", "502", "503", "504", "429")
    return any(tok in name or tok in msg for tok in retry_tokens)


class DeepSeekClient:
    """OpenAI-compatible DeepSeek client with streaming, retries, and model routing."""

    def __init__(
        self,
        api_key_getter: Callable[[], str],
        base_url: str = "https://api.deepseek.com",
        default_model: str = "deepseek-chat",
        reasoner_model: str = "deepseek-reasoner",
        timeout_seconds: int = 30,
        max_retries: int = 2,
        client_override: Any = None,
    ) -> None:
        self._get_api_key = api_key_getter
        self.base_url = base_url
        self.default_model = default_model
        self.reasoner_model = reasoner_model
        self.timeout_seconds = int(timeout_seconds)
        self.max_retries = int(max_retries)
        self._client_override = client_override

    def _build_sdk_client(self) -> Any:
        if self._client_override is not None:
            return self._client_override
        api_key = (self._get_api_key() or "").strip()
        if not api_key:
            raise DeepSeekError("尚未配置 DeepSeek API Key，请先在设置中填写或配置环境变量 DEEPSEEK_API_KEY。")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise DeepSeekError("未安装 openai 库，请先执行: pip install openai>=1.50") from exc
        return OpenAI(
            api_key=api_key,
            base_url=self.base_url,
            timeout=self.timeout_seconds,
        )

    def stream_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        use_reasoner: bool = False,
        on_thinking: Optional[Callable[[str], None]] = None,
        on_text: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        """Execute a streaming chat completion with retry & tool-call aggregation."""
        model = self.reasoner_model if use_reasoner else self.default_model
        client = self._build_sdk_client()

        kwargs: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": True,
        }
        if tools:
            kwargs["tools"] = tools
        if not use_reasoner:
            kwargs["temperature"] = 0.3

        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                stream = client.chat.completions.create(**kwargs)
                return self._consume_stream(stream, on_thinking=on_thinking, on_text=on_text)
            except DeepSeekError:
                raise
            except Exception as exc:
                last_exc = exc
                if attempt < self.max_retries and _is_retryable_exception(exc):
                    delay = 1.0 * (2 ** attempt)
                    logger.warning("DeepSeek request failed (attempt %d), retrying in %.1fs: %s", attempt + 1, delay, exc)
                    time.sleep(delay)
                    continue
                break

        raise DeepSeekError(f"DeepSeek 请求失败：{last_exc}") from last_exc

    @staticmethod
    def _consume_stream(
        stream: Any,
        on_thinking: Optional[Callable[[str], None]] = None,
        on_text: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        content_parts: List[str] = []
        reasoning_parts: List[str] = []
        tool_calls_map: Dict[int, Dict[str, Any]] = {}

        for chunk in stream:
            choices = getattr(chunk, "choices", None)
            if not choices:
                continue
            delta = getattr(choices[0], "delta", None)
            if delta is None:
                continue

            reasoning_chunk = getattr(delta, "reasoning_content", None)
            if reasoning_chunk:
                reasoning_parts.append(reasoning_chunk)
                if on_thinking is not None:
                    on_thinking(reasoning_chunk)

            text_chunk = getattr(delta, "content", None)
            if text_chunk:
                content_parts.append(text_chunk)
                if on_text is not None:
                    on_text(text_chunk)

            delta_tools = getattr(delta, "tool_calls", None)
            if delta_tools:
                for tc in delta_tools:
                    idx = int(getattr(tc, "index", 0))
                    entry = tool_calls_map.setdefault(
                        idx,
                        {
                            "id": "",
                            "type": "function",
                            "function": {"name": "", "arguments": ""},
                        },
                    )
                    tc_id = getattr(tc, "id", None)
                    if tc_id:
                        entry["id"] = tc_id
                    fn = getattr(tc, "function", None)
                    if fn is not None:
                        fn_name = getattr(fn, "name", None)
                        if fn_name:
                            entry["function"]["name"] += fn_name
                        fn_args = getattr(fn, "arguments", None)
                        if fn_args:
                            entry["function"]["arguments"] += fn_args

        ordered_tools = [tool_calls_map[i] for i in sorted(tool_calls_map.keys())]
        for i, tc in enumerate(ordered_tools):
            if not tc["id"]:
                tc["id"] = f"call_{i}"

        return {
            "role": "assistant",
            "content": "".join(content_parts),
            "reasoning_content": "".join(reasoning_parts),
            "tool_calls": ordered_tools,
        }

    def test_connection(self) -> Tuple[bool, str]:
        """Verify API key and DeepSeek endpoint connectivity."""
        try:
            client = self._build_sdk_client()
            resp = client.chat.completions.create(
                model=self.default_model,
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=1,
                stream=False,
            )
            if resp is not None:
                return True, f"连接成功（{self.default_model} 可用）"
            return False, "连接失败：未收到有效响应"
        except Exception as exc:
            return False, f"连接失败：{exc}"
