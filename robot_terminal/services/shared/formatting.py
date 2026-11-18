from __future__ import annotations

import time
from typing import Any

from rich.text import Text


def fmt_ts(value: Any) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(value)))
    except Exception:
        return str(value)


def fmt_cell(value: Any, *, max_len: int = 80) -> str:
    if isinstance(value, bytes):
        return f"<blob {len(value)} bytes>"
    if isinstance(value, memoryview):
        return f"<blob {len(value)} bytes>"
    text = "" if value is None else str(value)
    return text if len(text) <= max_len else text[: max_len - 3] + "..."


def text_cell(value: Any, *, max_len: int = 80) -> Text:
    return Text(fmt_cell(value, max_len=max_len), no_wrap=False)
