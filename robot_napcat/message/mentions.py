from __future__ import annotations

from typing import Any

from robot_core.foundation.types import Type
from robot_napcat.message.normalizer import MessageValueNormalizer


def mentioned_user_ids(messages: list[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    for item in messages:
        if item.get("type") != Type.Msg.at:
            continue
        data = item.get("data") if isinstance(item.get("data"), dict) else {}
        qq = MessageValueNormalizer.as_str_or_none(data.get("qq"))
        if not qq or qq in {"0", "all", "unknown"} or qq in ids:
            continue
        ids.append(qq)
    return ids
