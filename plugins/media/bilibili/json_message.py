from __future__ import annotations

from robot_napcat.message import Message

from plugins.media.bilibili.video import handle as handle_bilibili_video
from plugins.media.shared.video_utils import is_bilibili_json, parse_cq_json_to_dict


def handle(msg: Message) -> None:
    json_data = parse_cq_json_to_dict(msg.raw_message) or {}
    url = json_data.get("meta", {}).get("detail_1", {}).get("qqdocurl", "")
    if not url:
        url = json_data.get("meta", {}).get("news", {}).get("jumpUrl", "")
    msg.messages[0] = {
        "type": "text",
        "data": {
            "text": url,
        },
    }
    handle_bilibili_video(msg)


def register(context):
    context.command(
        context.CmdType.re,
        handle,
        is_bilibili_json,
        context.Permission.users,
        feature="bilibili_json",
        display_name="B 站 JSON 解析",
        description="识别 QQ JSON 卡片中的 B 站链接并解析。",
    )
