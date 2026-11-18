from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from plugins.group_notice.services.blacklist import is_blacklisted


def handle(msgs: Message):
    if is_blacklisted(msgs.group_id):
        return
    leaved_name = reply.get_stranger_info(msgs.user_id)["name"]
    if msgs.sub_type == Type.Notice.GroupDecrease.kick:
        op_str = ""
        if msgs.operator_id != "0":
            operator_name = reply.get_group_member_info(group_id=msgs.group_id, user_id=msgs.operator_id)["member_name"]
            op_str += f" [{operator_name}（{msgs.operator_id}）] "
        text = f"[{leaved_name}（{msgs.user_id}）] 被{op_str}踢了！"
    else:
        text = f"[{leaved_name}（{msgs.user_id}）] 退群了！"
    reply.send_group_msg(group_id=msgs.group_id, messages=[(Type.Msg.text, text)])


def register(context):
    context.command(
        context.CmdType.notice_group_decrease,
        handle,
        None,
        context.Permission.owner,
        display_name="退群提示",
        description="成员退群或被踢时发送提示。",
    )
