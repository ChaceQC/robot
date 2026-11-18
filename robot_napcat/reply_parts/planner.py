from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

import requests

from robot_core.foundation.exceptions import CaptExceptions, ErrorType
from robot_napcat.api.client import Api
from robot_napcat.message_parts.builder import MessageBuilder


@dataclass(frozen=True, slots=True)
class MessageSendPlan:
    """一次 NapCat 消息发送的不可变计划。

    该对象只表达“发到哪个 endpoint、带什么 payload、用多长 timeout”，
    不执行 API 请求。这样 nodes/forward 的 endpoint 选择可以独立验证。
    """

    endpoint: str
    payload: dict[str, Any]
    timeout: int | float
    target_kind: str
    forward: bool


class MessageIdExtractor:
    """NapCat 发送响应解析器。"""

    @staticmethod
    def get_msg_id(response: dict[str, Any] | requests.Response) -> str:
        if isinstance(response, requests.Response):
            try:
                response = response.json()
            except ValueError as exc:
                raise CaptExceptions.out_ep(ErrorType.Args_Error, "消息解析错误") from exc

        data = response.get("data") if isinstance(response, dict) else None
        if isinstance(data, dict):
            message_id = data.get("message_id") or data.get("msg_id")
        else:
            message_id = None
        if message_id is None:
            raise CaptExceptions.out_ep(ErrorType.None_Data_Error, "消息 id 为空")
        return str(message_id)


class MessageSendPlanner:
    """NapCat 消息发送计划工厂。

    职责边界：
    - 使用 `MessageBuilder` 构造/清洗 message segment。
    - 根据 segment 形态选择普通消息 endpoint 或合并转发 endpoint。
    - 构造 NapCat API payload。
    - 不执行 API 请求，不解析 API 响应。
    """

    NORMAL_TIMEOUT = 180
    FORWARD_TIMEOUT = 600

    def __init__(self, message_builder: MessageBuilder) -> None:
        self.message_builder = message_builder

    def build_message(self, messages: Iterable[tuple[str, Any] | dict[str, Any]]) -> list[dict[str, Any]]:
        return self.message_builder.build_message(messages)

    def group_message(self, group_id: str, messages: Iterable[tuple[str, Any] | dict[str, Any]]) -> MessageSendPlan:
        built = self.build_message(messages)
        if self.message_builder.is_forward_messages(built):
            return self._forward_plan(built, group_id=str(group_id), user_id=None)
        return MessageSendPlan(
            endpoint=Api.send_group_msg,
            payload={"group_id": str(group_id), "message": built},
            timeout=self.NORMAL_TIMEOUT,
            target_kind="group",
            forward=False,
        )

    def private_message(self, user_id: str, messages: Iterable[tuple[str, Any] | dict[str, Any]]) -> MessageSendPlan:
        built = self.build_message(messages)
        if self.message_builder.is_forward_messages(built):
            return self._forward_plan(built, group_id=None, user_id=str(user_id))
        return MessageSendPlan(
            endpoint=Api.send_private_msg,
            payload={"user_id": str(user_id), "message": built},
            timeout=self.NORMAL_TIMEOUT,
            target_kind="private",
            forward=False,
        )

    def forward_nodes(
        self,
        msg_list: Iterable[dict[str, Any]],
        *,
        group_id: str | None = None,
        user_id: str | None = None,
    ) -> MessageSendPlan:
        cleaned = [item for item in (self.message_builder.clean_node_segment(item) for item in msg_list) if item is not None]
        return self._forward_plan(cleaned, group_id=group_id, user_id=user_id)

    def _forward_plan(
        self,
        messages: list[dict[str, Any]],
        *,
        group_id: str | None,
        user_id: str | None,
    ) -> MessageSendPlan:
        if group_id:
            return MessageSendPlan(
                endpoint=Api.send_group_forward_msg,
                payload=self.forward_payload(messages, group_id=str(group_id)),
                timeout=self.FORWARD_TIMEOUT,
                target_kind="group",
                forward=True,
            )
        if user_id:
            return MessageSendPlan(
                endpoint=Api.send_private_forward_msg,
                payload=self.forward_payload(messages, user_id=str(user_id)),
                timeout=self.FORWARD_TIMEOUT,
                target_kind="private",
                forward=True,
            )
        raise ValueError("forward 消息必须指定 group_id 或 user_id")

    @staticmethod
    def forward_payload(
        messages: list[dict[str, Any]],
        *,
        group_id: str | None = None,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "messages": messages,
            "news": [{"text": "点击查看"}],
            "prompt": "[聊天记录]",
            "summary": f"查看{len(messages)}条转发消息",
            "source": "群聊的聊天记录" if group_id else "聊天记录",
        }
        if group_id:
            payload["group_id"] = str(group_id)
        if user_id:
            payload["user_id"] = str(user_id)
        return payload
