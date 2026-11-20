from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any


def segment_data(segment: dict[str, Any]) -> dict[str, Any]:
    data = segment.get("data")
    return data if isinstance(data, dict) else {}


@dataclass(frozen=True, slots=True)
class MessageSource:
    self_id: str
    message_type: str
    location_id: str
    message_id: str
    message_time: int | None
    event_digest: str = ""

    @classmethod
    def from_message(cls, msg: Any) -> MessageSource:
        message_id = str(msg.message_id or "")
        digest = ""
        if not message_id:
            # 不把引用解析的内部字段算入来源键；同一事件的重复投递可能没有这些字段。
            segments = [
                {"type": segment.get("type"), "data": {
                    key: value for key, value in segment_data(segment).items()
                    if not key.startswith("_")
                }}
                for segment in msg.messages if isinstance(segment, dict)
            ]
            encoded = json.dumps(
                [str(msg.user_id), msg.time, segments],
                ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            ).encode("utf-8")
            digest = hashlib.sha256(encoded).hexdigest()
        return cls(
            self_id=str(msg.self_id),
            message_type="group" if msg.is_group else "private",
            location_id=str(msg.group_id if msg.is_group else msg.user_id),
            message_id=message_id,
            message_time=msg.time,
            event_digest=digest,
        )

    def record(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def event_key(self) -> str:
        return json.dumps(
            [self.self_id, self.message_type, self.location_id, self.message_id or self.event_digest],
            ensure_ascii=False, separators=(",", ":"),
        )
