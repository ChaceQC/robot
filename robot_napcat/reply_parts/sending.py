from __future__ import annotations

import time
from functools import wraps
from typing import Any, Iterable

import requests

from robot_napcat.message_parts.builder import MessageBuilder
from robot_napcat.reply_parts.planner import MessageIdExtractor, MessageSendPlanner


class NapCatMessageSenderMixin:
    """NapCat 消息发送类接口。"""

    @staticmethod
    def retry(max_retries: int = 3, delay: float = 2.0):
        def decorator(func):
            @wraps(func)
            def wrapper(*args, **kwargs):
                last_exception: Exception | None = None
                for attempt in range(max_retries + 1):
                    try:
                        return func(*args, **kwargs)
                    except Exception as exc:
                        last_exception = exc
                        if attempt < max_retries:
                            time.sleep(delay)
                raise last_exception  # type: ignore[misc]

            return wrapper

        return decorator

    @staticmethod
    def get_msg_id(response: dict[str, Any] | requests.Response) -> str:
        return MessageIdExtractor.get_msg_id(response)

    @property
    def send_planner(self) -> MessageSendPlanner:
        planner = getattr(self, "message_send_planner", None)
        if planner is None:
            planner = MessageSendPlanner(self.message_builder)
            setattr(self, "message_send_planner", planner)
        return planner

    def set_message(self, ord_messages: list[tuple[str, Any] | dict[str, Any]], to_send_msg: list[dict[str, Any]]) -> None:
        to_send_msg.extend(self.build_message(ord_messages))

    def build_message(self, messages: Iterable[tuple[str, Any] | dict[str, Any]]) -> list[dict[str, Any]]:
        return self.send_planner.build_message(messages)

    @staticmethod
    def _is_segment(item: Any, kind: str | None = None) -> bool:
        return MessageBuilder.is_segment(item, kind)

    @classmethod
    def _is_forward_messages(cls, messages: list[dict[str, Any]]) -> bool:
        return MessageBuilder.is_forward_messages(messages)

    def _clean_node_segment(self, segment: dict[str, Any]) -> dict[str, Any] | None:
        return self.message_builder.clean_node_segment(segment)

    def _node_nickname(self, user_id: str) -> str:
        try:
            user_data = self.get_stranger_info(user_id)
        except Exception:
            return user_id
        return str(user_data.get("name") or user_data.get("nickname") or user_id)

    @retry(max_retries=3, delay=2.0)
    def send_group_msg(self, group_id: str, messages: list[tuple[str, Any] | dict[str, Any]]) -> str:
        plan = self.send_planner.group_message(str(group_id), messages)
        return self.get_msg_id(self.request(plan.endpoint, plan.payload, timeout=plan.timeout))

    @retry(max_retries=3, delay=2.0)
    def send_private_msg(self, user_id: str, messages: list[tuple[str, Any] | dict[str, Any]]) -> str:
        plan = self.send_planner.private_message(str(user_id), messages)
        return self.get_msg_id(self.request(plan.endpoint, plan.payload, timeout=plan.timeout))

    def send_message_once(
        self, messages: list[tuple[str, Any] | dict[str, Any]], *,
        group_id: str | None = None, user_id: str | None = None, timeout: float = 10.0,
    ) -> str:
        """供记录投递状态的调用方使用；未取得回执时不自动重发有副作用的消息。"""
        if (group_id is None) == (user_id is None):
            raise ValueError("消息必须且只能指定一个投递目标")
        plan = self.send_planner.group_message(str(group_id), messages) if group_id is not None else self.send_planner.private_message(str(user_id), messages)
        return self.get_msg_id(self.request(plan.endpoint, plan.payload, timeout=min(timeout, plan.timeout)))

    @staticmethod
    def _forward_payload(
        messages: list[dict[str, Any]],
        *,
        group_id: str | None = None,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        return MessageSendPlanner.forward_payload(messages, group_id=group_id, user_id=user_id)

    def send_forward_msg(self, msg_list: list[dict[str, Any]], group_id: str | None = None, user_id: str | None = None) -> bool:
        if not group_id and not user_id:
            return False
        plan = self.send_planner.forward_nodes(msg_list, group_id=group_id, user_id=user_id)
        return self._bool(plan.endpoint, plan.payload, timeout=plan.timeout)
