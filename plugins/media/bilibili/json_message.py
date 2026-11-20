from __future__ import annotations

from plugins.media.bilibili.video import submit_video
from plugins.media.shared.video_utils import get_bilibili_share_url, is_bilibili_json
from robot_core.plugins.runtime.context import PluginContext
from robot_napcat.message import Message


def register(context: PluginContext) -> None:
    def handle(msg: Message) -> None:
        if msg.message_len == 1:
            submit_video(context, msg, get_bilibili_share_url(msg.raw_message))

    context.command(
        context.CmdType.re,
        handle,
        is_bilibili_json,
        context.Permission.users,
        feature="bilibili_json",
        display_name="B 站 JSON 解析",
        description="识别 QQ JSON 卡片中的 B 站链接并解析。",
    )
