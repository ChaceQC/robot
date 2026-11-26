from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def handle(msgs: Message):
    if msgs.message_len < 2 or not msgs.is_group:
        return
    user_id = msgs.user_id
    for item in msgs.messages:
        if item["type"] == Type.Msg.at:
            user_id = item["data"]["qq"]
            break
    url = f"https://q1.qlogo.cn/g?b=qq&nk={user_id}&s=640"
    reply.send_group_msg(
        group_id=msgs.group_id,
        messages=[
            (Type.Msg.at, msgs.user_id),
            (Type.Msg.text, "\n"),
            (Type.Msg.image, url),
        ],
    )


def register(context):
    context.command(context.CmdType.text, handle, "#看头像", context.Permission.users)
