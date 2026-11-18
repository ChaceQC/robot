from __future__ import annotations

from typing import Any

import msgspec


class NapCatRawTextElementPayload(msgspec.Struct, kw_only=True, gc=False):
    atUid: Any = None
    content: Any = None


class NapCatRawElementPayload(msgspec.Struct, kw_only=True, gc=False):
    textElement: NapCatRawTextElementPayload | None = None


class NapCatRawPayload(msgspec.Struct, kw_only=True, gc=False):
    elements: list[NapCatRawElementPayload] | None = None


class NapCatEventPayload(msgspec.Struct, kw_only=True, gc=False):
    """NapCat 事件热路径字段。

    `raw` 通常占事件体积的大部分，但普通消息只在解析 At 展示名时才需要其中
    的 elements，因此使用 `msgspec.Raw` 延迟构造该子树。
    """

    self_id: Any = None
    user_id: Any = None
    group_id: Any = None
    group_name: Any = None
    target_id: Any = None
    operator_id: Any = None
    time: Any = None
    message_id: Any = None
    message_seq: Any = None
    real_id: Any = None
    real_seq: Any = None
    post_type: Any = ""
    message_type: Any = None
    notice_type: Any = None
    sub_type: Any = None
    request_type: Any = None
    meta_event_type: Any = None
    sender: Any = None
    message: Any = None
    raw_message: Any = ""
    message_format: Any = None
    font: Any = None
    comment: Any = None
    flag: Any = None
    status: Any = None
    interval: Any = None
    operator_nick: Any = ""
    times: Any = 0
    file: Any = None
    raw_info: Any = None
    raw: NapCatRawPayload | None = None


COMPACT_EVENT_FIELDS = (
    "self_id",
    "user_id",
    "group_id",
    "group_name",
    "target_id",
    "operator_id",
    "time",
    "message_id",
    "message_seq",
    "real_id",
    "real_seq",
    "post_type",
    "message_type",
    "notice_type",
    "sub_type",
    "request_type",
    "meta_event_type",
    "sender",
    "raw_message",
    "message_format",
    "font",
    "comment",
    "flag",
    "status",
    "interval",
    "operator_nick",
    "times",
    "file",
    "raw_info",
)
