from __future__ import annotations

from typing import Any, Iterable

from robot_core.observability import logger as robot_logger
from robot_terminal.services.shared import fmt_ts, is_alert_log_message, is_raw_event_message


class LogRowPresenter:
    """LogEvent 到 TUI row 的转换模型。"""

    @staticmethod
    def event_to_row(event: robot_logger.LogEvent) -> dict[str, Any]:
        raw_event = event.raw_event or is_raw_event_message(event.message)
        message = f"raw event: {event.message}" if event.raw_event else event.message
        return {
            "time": fmt_ts(event.created),
            "level": event.level,
            "channel": event.channel,
            "source": event.logger_name.removeprefix("robot."),
            "message": message,
            "raw_event": raw_event,
            "alert": is_alert_log_message(message),
            "event_id": event.event_id,
        }

    @staticmethod
    def rows_from_events(events: Iterable[robot_logger.LogEvent]) -> list[dict[str, Any]]:
        return [LogRowPresenter.event_to_row(event) for event in events]

    @staticmethod
    def event_ids(rows: Iterable[dict[str, Any]]) -> list[int]:
        return [int(row["event_id"]) for row in rows]

    @staticmethod
    def can_append_rows(old_ids: list[int], new_ids: list[int]) -> bool:
        if not old_ids:
            return True
        if len(new_ids) < len(old_ids):
            return False
        return new_ids[: len(old_ids)] == old_ids
