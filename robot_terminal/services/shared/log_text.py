from __future__ import annotations

from typing import Any

from rich.text import Text

from robot_terminal.services.shared.formatting import fmt_cell


ALERT_MARKERS = ("【连接告警】",)


def raw_split_text(value: Any, *, max_len: int | None = None) -> Text:
    text = "" if value is None else str(value)
    if max_len is not None:
        text = fmt_cell(text, max_len=max_len)
    marker = "[raw]"
    idx = text.find(marker)
    result = Text(no_wrap=False)
    if idx < 0:
        result.append(text)
        return result
    result.append(text[:idx])
    result.append(text[idx:], style="bright_black")
    return result


def append_raw_split(target: Text, value: Any) -> None:
    text = "" if value is None else str(value)
    marker = "[raw]"
    idx = text.find(marker)
    if idx < 0:
        target.append(text)
        return
    target.append(text[:idx])
    target.append(text[idx:], style="bright_black")


def is_raw_event_message(value: Any) -> bool:
    return str(value).lstrip().lower().startswith("raw event:")


def is_alert_log_message(value: Any) -> bool:
    text = str(value)
    return any(marker in text for marker in ALERT_MARKERS)


def log_cell(value: Any, *, max_len: int | None = 80, raw_event: bool = False, alert: bool = False) -> Text:
    if alert:
        text = fmt_cell(value, max_len=max_len) if max_len is not None else str(value)
        return Text(text, style="red", no_wrap=False)
    if raw_event:
        text = fmt_cell(value, max_len=max_len) if max_len is not None else str(value)
        return Text(text, style="bright_black", no_wrap=False)
    return raw_split_text(value, max_len=max_len)
