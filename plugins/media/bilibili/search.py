from __future__ import annotations

from plugins.media.bilibili.api import search_all, search_to_str
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


def _set_node_list(node_list: list) -> list:
    new_list = []
    result_list = []
    for msg in node_list:
        new_list.append((Type.Msg.at, reply.self_id))
        new_list.append(msg)
    reply.set_message(new_list, result_list)
    return result_list


def _set_double_node_list(node_list: list) -> list:
    temp = []
    reply.set_message([(Type.Msg.at, reply.self_id)], temp)
    at_msg = temp[0]
    result_list = []
    for msg in node_list:
        result_list.append(at_msg)
        result_list.append(msg)
    return result_list


def _get_node_msg(node_list: list) -> list:
    context = []
    reply.set_message([(Type.Msg.node, node_list)], context)
    return context


def handle(msg: Message) -> None:
    if not (msg.is_group and msg.message_len == 1 and msg.messages[0]["type"] == Type.Msg.text):
        return
    search_text = " ".join(msg.messages[0]["data"]["text"].split(" ")[1:])
    video, bili_user, bangumi = search_to_str(search_all(search_text))

    video_context = _get_node_msg(_set_node_list(video))
    bili_user_context = _get_node_msg(_set_node_list(bili_user))
    bangumi_context = _get_node_msg(_set_node_list(bangumi))
    f_list = _set_double_node_list([video_context, bili_user_context, bangumi_context])
    reply.send_group_msg(group_id=msg.group_id, messages=[(Type.Msg.node, f_list)])


def register(context):
    context.command(context.CmdType.text, handle, "#B站", context.Permission.users, feature="bilibili_search")
