from __future__ import annotations

from typing import Any, Callable, Iterable

from robot_core.foundation.types import Type
from robot_napcat.message_parts.forward_nodes import ForwardNodeBuilder
from robot_napcat.message_parts.segment_cleaner import MessageSegmentCleaner
from robot_napcat.message_parts.segment_factory import MessageSegmentFactory, MessageSegmentPredicates


class MessageBuilder:
    """NapCat 消息段构造门面。

    具体职责已拆分到：
    - `MessageSegmentFactory`：普通 segment 构造。
    - `MessageSegmentPredicates`：segment 类型判断。
    - `MessageSegmentCleaner`：普通 segment 清洗。
    - `ForwardNodeBuilder`：合并转发 node 构造和清洗。
    """

    def __init__(
        self,
        *,
        self_id: str = "",
        nickname_resolver: Callable[[str], str] | None = None,
    ) -> None:
        self.self_id = str(self_id)
        self.nickname_resolver = nickname_resolver or (lambda user_id: str(user_id))
        self.forward_nodes = ForwardNodeBuilder(
            self_id=self.self_id,
            nickname_resolver=self.nickname_resolver,
            clean_segment=lambda segment: self.clean_segment(segment),
        )
        self.segment_cleaner = MessageSegmentCleaner(clean_node_segment=self.forward_nodes.clean_node_segment)

    @staticmethod
    def segment(kind: str, data: Any) -> dict[str, Any]:
        return MessageSegmentFactory.segment(kind, data)

    @classmethod
    def build(cls, messages: Iterable[tuple[str, Any] | dict[str, Any]]) -> list[dict[str, Any]]:
        """基础构造方法，保留给只需要普通 segment 的调用点。"""

        return MessageSegmentFactory.build(messages)

    def build_message(self, messages: Iterable[tuple[str, Any] | dict[str, Any]]) -> list[dict[str, Any]]:
        """构造 NapCat 消息段；nodes 处理保持旧版 `Reply.set_message()` 语义。"""

        result: list[dict[str, Any]] = []
        for item in messages:
            if isinstance(item, dict):
                segment = self.clean_segment(item)
                if segment is not None:
                    result.append(segment)
                continue

            kind, data = item
            if kind == Type.Msg.node:
                result.extend(self.forward_nodes.build_nodes_like_legacy(data))
                continue

            segment = self.clean_segment(self.segment(kind, data))
            if segment is not None:
                result.append(segment)
        return result

    @staticmethod
    def is_segment(item: Any, kind: str | None = None) -> bool:
        return MessageSegmentPredicates.is_segment(item, kind)

    @classmethod
    def is_at_segment(cls, item: Any) -> bool:
        return MessageSegmentPredicates.is_at_segment(item)

    @classmethod
    def is_forward_messages(cls, messages: list[dict[str, Any]]) -> bool:
        return MessageSegmentPredicates.is_forward_messages(messages)

    def clean_segment(self, segment: Any) -> dict[str, Any] | None:
        return self.segment_cleaner.clean_segment(segment)

    def clean_node_segment(self, segment: dict[str, Any]) -> dict[str, Any] | None:
        return self.forward_nodes.clean_node_segment(segment)

    def _build_nodes_like_legacy(self, message_list: Any) -> list[dict[str, Any]]:
        return self.forward_nodes.build_nodes_like_legacy(message_list)

    def _legacy_node_content(self, content: Any) -> list[dict[str, Any]]:
        return self.forward_nodes.legacy_node_content(content)

    def _node_nickname(self, user_id: str) -> str:
        return self.forward_nodes.node_nickname(user_id)
