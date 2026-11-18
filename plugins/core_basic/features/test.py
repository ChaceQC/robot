from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message):
    if msgs.is_group:
        reply.send_group_msg(
            group_id=msgs.group_id,
            messages=[
                (Type.Msg.at, msgs.user_id),
                (Type.Msg.text, "\n收到了测试消息！"),
            ],
        )
    else:
        reply.send_private_msg(
            user_id=msgs.user_id,
            messages=[(Type.Msg.text, "收到了测试消息！")],
        )


def register(context):
    context.command(context.CmdType.text, handle, "#测试", context.Permission.admin)
