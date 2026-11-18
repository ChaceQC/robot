from __future__ import annotations

import os
import threading

from openai import OpenAI

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from robot_core.persistence.storage import get_storage


storage = get_storage()
ai_summary_lock = threading.Lock()


def _get_summary(text: str) -> str:
    with ai_summary_lock:
        client = OpenAI(api_key=os.getenv("DS_API_KEY"), base_url="https://api.deepseek.com/beta")
        messages = [
            {
                "role": "system",
                "content": (
                    "简短总结下面的聊天记录，每条消息以换行作为分隔，你收到的消息格式为《[用户名] 消息》，"
                    "对于回复：使用纯文本格式回复总结，不要使用markdown，例如**总结**或**xxx**！但是需要有条理，列举1234等！"
                ),
            },
            {"role": "user", "content": text},
            {"role": "assistant", "content": "```text\n", "prefix": True},
        ]
        response = client.chat.completions.create(
            model="deepseek-v4-flash",
            messages=messages,
            extra_body={"enable_search": True},
            stream=False,
            reasoning_effort="xhigh",
            stop=["```"],
        )
        return response.choices[0].message.content


def _format_history(data: list) -> str:
    return "\n".join(Message(item).formated_all() for item in data)


def _is_permitted(user_id: str) -> bool:
    return user_id in storage.feature_items("ai_summary_users")


def handle(msg: Message) -> None:
    if not msg.is_group:
        return
    reply.send_group_msg(
        msg.group_id,
        messages=[
            (Type.Msg.reply, msg.message_id),
            (Type.Msg.text, "正在总结最近2000条消息，请稍等..."),
        ],
    )
    if not _is_permitted(msg.user_id):
        reply.send_group_msg(
            msg.group_id,
            messages=[
                (Type.Msg.reply, msg.message_id),
                (Type.Msg.text, "抱歉，你暂时无权限使用！"),
            ],
        )
        return

    data = reply.get_group_msg_history(group_id=msg.group_id, count=2000)["messages"]
    summary = _get_summary(_format_history(data))
    reply.send_group_msg(
        msg.group_id,
        messages=[
            (Type.Msg.reply, msg.message_id),
            (Type.Msg.text, summary),
        ],
    )


def register(context):
    context.command(context.CmdType.text, handle, "#群消息总结", context.Permission.users)
