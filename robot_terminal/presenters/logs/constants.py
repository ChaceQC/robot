from __future__ import annotations


LOG_COLUMNS = ["time", "level", "channel", "source", "message"]
LOG_COLUMN_WIDTHS = {
    "time": 19,
    "level": 8,
    "channel": 8,
    "source": 24,
}
LOG_RAW_EVENT_MAX_LEN = 120
LOG_ORDER = ["message", "command", "all"]
