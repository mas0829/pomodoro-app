from __future__ import annotations

"""每日一句与纪念日/深夜护航语录引擎。"""

from datetime import date, datetime
from typing import Dict, List, Optional

from .gift_profile import (
    DAILY_QUOTES,
    LATE_NIGHT_QUOTES,
    SPECIAL_DATE_QUOTES,
)

# 向后兼容的常规语录列表
QUOTES: List[Dict[str, str]] = [
    {"text": text, "source": ""} for text in DAILY_QUOTES
]


def is_late_night(now: Optional[datetime] = None) -> bool:
    """判断当前是否处于深夜护航时段（22:30 ~ 次日 04:59）。"""
    dt = now or datetime.now()
    if dt.hour == 22 and dt.minute >= 30:
        return True
    if dt.hour >= 23 or dt.hour < 5:
        return True
    return False


def should_reset_quote(
    prev_date: Optional[date],
    prev_late_night: Optional[bool],
    now: Optional[datetime] = None,
) -> bool:
    """仅在跨天或进/出深夜（22:30 / 05:00）时重置今日小纸条；同日同态保留手动点击结果。"""
    dt = now or datetime.now()
    return prev_date != dt.date() or prev_late_night != is_late_night(dt)


def get_quote(
    day_index: int,
    now: Optional[datetime] = None,
    offset: int = 0,
) -> Dict[str, str]:
    """按优先级获取语录：特殊纪念日彩蛋 > 深夜护航 > 日常小纸条。

    offset == 0 时返回当天默认语录；点击换一句时递增 offset 即可顺滑切换。
    """
    dt = now or datetime.now()
    mmdd = dt.strftime("%m-%d")
    late = is_late_night(dt)
    special = str(SPECIAL_DATE_QUOTES.get(mmdd, "")).strip()

    if offset == 0 and special:
        return {"text": special, "source": "", "kind": "special"}

    if late and LATE_NIGHT_QUOTES:
        pool = LATE_NIGHT_QUOTES
        kind = "late_night"
    else:
        pool = DAILY_QUOTES
        kind = "daily"

    if not pool:
        return {"text": "", "source": "", "kind": "daily"}

    step = max(0, int(offset))
    if special and step > 0:
        idx = (day_index + step - 1) % len(pool)
    else:
        idx = (day_index + step) % len(pool)

    return {"text": pool[idx], "source": "", "kind": kind}


def format_quote_display(quote: Dict[str, str]) -> str:
    """格式化语录展示文本；无出处时保持纯净单句。"""
    text = str(quote.get("text", "")).strip()
    source = str(quote.get("source", "")).strip()
    if source:
        return f"{text}\n—— {source}"
    return text
