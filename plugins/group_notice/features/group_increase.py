from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from plugins.group_notice.services.blacklist import is_blacklisted


def handle(msgs: Message):
    if is_blacklisted(msgs.group_id):
        return
    if msgs.user_id == msgs.self_id:
        return
    in_group_name = reply.get_group_member_info(group_id=msgs.group_id, user_id=msgs.user_id)["member_name"]
    reply.send_group_msg(
        group_id=msgs.group_id,
        messages=[
            (Type.Msg.at, msgs.user_id),
            (Type.Msg.text, f"\n欢迎 {in_group_name}（{msgs.user_id}） 加入本群！"),
        ],
    )


def register(context):
    context.command(
        context.CmdType.notice_group_increase,
        handle,
        None,
        context.Permission.owner,
        display_name="入群欢迎",
        description="新成员入群时发送欢迎消息。",
    )
