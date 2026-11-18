from datetime import datetime

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


friend_list = {"last_get_time": 0.0, "friend_list": []}


def handle(msgs: Message):
    if msgs.sub_type != Type.Notice.Notify.profile_like or msgs.profile_like.times <= 0:
        return
    is_ok = reply.send_like(user_id=msgs.operator_id, times=msgs.profile_like.times)
    if not is_ok:
        return
    if friend_list["last_get_time"] + 3600 < datetime.now().timestamp():
        temp_list = reply.get_friend_list()
        friend_list["friend_list"] = [str(i["user_id"]) for i in temp_list]
        friend_list["last_get_time"] = datetime.now().timestamp()


def register(context):
    context.command(
        context.CmdType.notice_notify_profile_like,
        handle,
        None,
        context.Permission.owner,
        display_name="回赞",
        description="收到资料卡点赞后自动回赞。",
    )
