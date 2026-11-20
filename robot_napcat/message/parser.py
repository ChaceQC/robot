from __future__ import annotations

import msgspec

from robot_napcat.message.model import Message
from robot_napcat.message.payload import NapCatEventPayload


class RawEventParser:
    """将 NapCat 推送解析成路由和插件共用的消息对象。"""

    def __init__(self) -> None:
        self.decoder = msgspec.json.Decoder(type=NapCatEventPayload)

    def parse(self, raw_json: str) -> Message:
        try:
            event = self.decoder.decode(raw_json)
        except msgspec.DecodeError as exc:
            raise ValueError(f"NapCat event JSON 解析失败: {exc}") from exc
        return Message.from_payload(event, raw_json)
