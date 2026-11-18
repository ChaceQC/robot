from __future__ import annotations


SLOW_MESSAGE_THRESHOLD_SECONDS = 0.0005
SLOW_COMMAND_THRESHOLD_SECONDS = 0.0002


def format_duration(seconds: float) -> str:
    """格式化耗时：不足 10ms 使用毫秒，否则使用秒。"""

    value = max(0.0, float(seconds))
    if value < 0.01:
        return f"{value * 1000:.3f}ms"
    return f"{value:.3f}s"
