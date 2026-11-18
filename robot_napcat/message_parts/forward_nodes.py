from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_core.foundation.types import Type
from robot_napcat.message_parts.segment_factory import MessageSegmentFactory, MessageSegmentPredicates


class ForwardNodeBuilder:
    """NapCat 合并转发 node 构造与清洗服务。"""

    def __init__(
        self,
        *,
        self_id: str,
        nickname_resolver: Callable[[str], str],
        clean_segment: Callable[[Any], dict[str, Any] | None],
    ) -> None:
        self.self_id = str(self_id)
        self.nickname_resolver = nickname_resolver
        self.clean_segment = clean_segment

    def build_nodes_like_legacy(self, message_list: Any) -> list[dict[str, Any]]:
        """按旧版 `set_message()` 的 at/content 配对方式构造 nodes。"""

        if isinstance(message_list, dict):
            node = self.clean_node_segment(message_list)
            return [node] if node is not None else []
        if not isinstance(message_list, list):
            return []

        nodes: list[dict[str, Any]] = []
        for index in range(0, len(message_list), 2):
            if index + 1 >= len(message_list):
                break
            item = message_list[index]
            if not MessageSegmentPredicates.is_at_segment(item):
                continue

            at_qq = str(item["data"]["qq"])
            content = self.legacy_node_content(message_list[index + 1])
            if content:
                nodes.append(
                    {
                        "type": Type.Msg.node,
                        "data": {
                            "user_id": at_qq,
                            "nickname": self.node_nickname(at_qq),
                            "content": content,
                        },
                    }
                )
        return nodes

    def legacy_node_content(self, content: Any) -> list[dict[str, Any]]:
        if isinstance(content, list):
            content_segments: list[dict[str, Any]] = []
            for item in content:
                if isinstance(item, tuple) and len(item) == 2:
                    kind, data = item
                    segment = self.clean_segment(MessageSegmentFactory.segment(str(kind), data))
                else:
                    segment = self.clean_segment(item)
                if segment is not None:
                    content_segments.append(segment)
            return content_segments
        if isinstance(content, tuple) and len(content) == 2:
            kind, data = content
            segment = self.clean_segment(MessageSegmentFactory.segment(str(kind), data))
        else:
            segment = self.clean_segment(content)
        return [segment] if segment is not None else []

    def clean_node_segment(self, segment: dict[str, Any]) -> dict[str, Any] | None:
        data = segment.get("data") if segment.get("type") == Type.Msg.node else segment
        if not isinstance(data, dict):
            return None

        if data.get("id"):
            return {"type": Type.Msg.node, "data": {"id": str(data["id"])}}

        content = self.legacy_node_content(data.get("content"))
        if not content:
            return None

        user_id = str(data.get("user_id") or data.get("uin") or self.self_id)
        nickname = str(data.get("nickname") or data.get("name") or self.node_nickname(user_id))
        cleaned_data: dict[str, Any] = {
            "user_id": user_id,
            "nickname": nickname,
            "content": content,
        }
        if data.get("time") is not None:
            cleaned_data["time"] = data["time"]
        return {"type": Type.Msg.node, "data": cleaned_data}

    def node_nickname(self, user_id: str) -> str:
        try:
            nickname = self.nickname_resolver(str(user_id))
        except Exception:
            return str(user_id)
        return str(nickname or user_id)
