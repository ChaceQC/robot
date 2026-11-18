from __future__ import annotations

import base64
from typing import Any

import requests

from robot_core.persistence.storage import get_storage


def get_qq_avatar(user_id: str) -> str:
    return f"https://q1.qlogo.cn/g?b=qq&nk={user_id}&s=640"


def download_image_to_base64(url: str) -> str:
    try:
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            return base64.b64encode(response.content).decode("utf-8")
    except Exception:
        pass
    return ""


def build_rank_data(group_id: str, date: str) -> tuple[list[dict[str, Any]], int, int]:
    data = get_storage().get_message_stats(group_id, date)
    if not data:
        raise FileNotFoundError(f"发言统计数据不存在 group={group_id} date={date}")

    total_messages = 0
    user_list: list[dict[str, Any]] = []
    for qq_id, (nickname, message_count) in data.items():
        total_messages += message_count
        user_list.append(
            {
                "qq_id": qq_id,
                "nickname": nickname,
                "message_count": message_count,
                "avatar_url": get_qq_avatar(qq_id),
            }
        )

    user_list.sort(key=lambda item: item["message_count"], reverse=True)
    top_users = user_list[:10]
    for user in top_users:
        user["percentage"] = round((user["message_count"] / total_messages) * 100, 1) if total_messages > 0 else 0
    return top_users, total_messages, len(data)
