from __future__ import annotations

from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from robot_napcat.message import Message


SCHEDULER_MENU = (
    "定时消息菜单：\n\n"
    "使用格式：#定时消息 [操作] [任务类型] [任务id] [执行方式] [执行周] [执行时间] [执行次数] [执行对象] [执行消息]\n\n"
    "参数详细：\n"
    "  操作：\n"
    "    添加 -> 添加任务\n"
    "    删除 -> 删除任务\n"
    "    暂停 -> 暂停任务\n"
    "    恢复 -> 恢复任务\n"
    "    查看任务列表 -> 查看所有可以执行任务\n"
    "    查看任务详细 -> 查看某个任务的详细信息\n"
    "    清空已完成任务 -> 清空任务状态为已完成的任务\n"
    "  任务类型：\n"
    "    1 -> 发送单好友消息\n"
    "    2 -> 发送单群消息\n"
    "    3 -> 发送多好友消息\n"
    "    4 -> 发送多群消息\n"
    "  任务id：\n"
    "    查看任务列表时展示的id\n"
    "    说明：删除、暂停、恢复或查看任务详细时填写\n"
    "  执行方式：\n"
    "    1 -> 间隔x秒执行\n"
    "    2 -> 每日x时执行\n"
    "    3 -> 每周周x，y时执行\n"
    "  执行周：\n"
    "    1-7 -> 周一到周日\n"
    "    说明：仅添加任务时执行方式为3时填写\n"
    "  执行时间：\n"
    "    执行方式为1时 -> 一个正整数\n"
    "    执行方式为2或3时 -> 时:分:秒\n"
    "    说明：时分秒均两位数，冒号为英文冒号\n"
    "  执行次数：\n"
    "    大于0的整数\n"
    "  执行对象：\n"
    "    任务类型为1或2时 -> 仅填写一个QQ号或群号\n"
    "    任务类型为3或4时 -> QQ号或群号之间以英文逗号隔开\n"
    "  执行消息：\n"
    "    支持纯文本、图片、emoji和动画表情\n\n"
    "示例：\n"
    "  1. #定时消息 添加 1 1 3 5 1234567890 这是一条定时消息\n"
    "  2. #定时消息 添加 1 2 01:02:03 5 1234567890 这条是定时消息\n"
    "  3. #定时消息 添加 1 3 1 01:02:03 5 1234567890 这条是定时消息\n"
    "  4. #定时消息 添加 3 1 3 5 1234567890,1234567891,1234567892 这条是定时消息\n"
    "  5. #定时消息 删除 1\n"
    "  6. #定时消息 查看任务列表\n"
    "  7. #定时消息 查看任务详细 1\n"
)


def show_menu(msg: Message) -> None:
    if msg.is_group:
        reply.send_group_msg(
            group_id=msg.group_id,
            messages=[
                (Type.Msg.at, msg.user_id),
                (Type.Msg.text, "\n"),
                (Type.Msg.text, SCHEDULER_MENU),
            ],
        )
    else:
        reply.send_private_msg(user_id=msg.user_id, messages=[(Type.Msg.text, SCHEDULER_MENU)])

