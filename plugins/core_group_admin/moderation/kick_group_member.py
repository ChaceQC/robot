from __future__ import annotations

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def _send_result(msgs: Message, qq: str, ok: bool, suffix: str = "") -> None:
    text = f"\n已踢出 {qq}！{suffix}" if ok else f"\n踢出 {qq} 失败！"
    reply.send_group_msg(
        group_id=msgs.group_id,
        messages=[
            (Type.Msg.at, msgs.user_id),
            (Type.Msg.text, text),
        ],
    )


def handle(msgs: Message) -> None:
    if not msgs.is_group or msgs.message_len != 3:
        return

    qq = msgs.messages[1]["data"]["qq"]
    tail = msgs.messages[2]
    if tail["type"] == Type.Msg.text and tail["data"]["text"].strip() == "":
        _send_result(msgs, qq, reply.set_group_kick(group_id=msgs.group_id, user_id=qq))
        return

    reject_add_request = tail["data"]["text"].strip() == "2"
    suffix = "（已拉入黑名单）" if reject_add_request else ""
    ok = reply.set_group_kick(
        group_id=msgs.group_id,
        user_id=qq,
        reject_add_request=reject_add_request,
    )
    _send_result(msgs, qq, ok, suffix)


def register(context):
    context.command(context.CmdType.text, handle, "%踢", context.Permission.admin)
