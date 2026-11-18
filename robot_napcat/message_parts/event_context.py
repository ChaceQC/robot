from __future__ import annotations

from typing import Any

from robot_napcat.message_parts.view import MessageView


class BaseEventFormatter:
    @staticmethod
    def join_body(*items: Any) -> str:
        parts = [str(item).strip() for item in items if item is not None and str(item).strip()]
        return "；".join(parts)

    @staticmethod
    def context(msg: MessageView, actor_id: str | None = None) -> str:
        actor = msg.display_person(actor_id or msg.user_id)
        if msg.group_id or msg.group_name:
            return f"群 [{msg.group_display_name}] [{actor}]"
        return f"好友 [{actor}]"

    def event_line(self, msg: MessageView, prefix: str, title: str, body: str = "", actor_id: str | None = None) -> str:
        content = body.strip() or title
        return f"{prefix} 【{title}】 {self.context(msg, actor_id)}：{content}".strip()
