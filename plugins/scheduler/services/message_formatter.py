from __future__ import annotations

import os
from datetime import datetime

import requests

from robot_core.foundation.types import Type


def format_messages(messages: list[dict]) -> list[tuple[str, str]]:
    formatted = []
    for item in messages:
        msg_type = item["type"]
        if msg_type == Type.Msg.text:
            formatted.append((msg_type, item["data"]["text"]))
        elif msg_type == Type.Msg.at:
            formatted.append((msg_type, item["data"]["qq"]))
        elif msg_type == Type.Msg.face:
            formatted.append((msg_type, item["data"]["id"]))
        elif msg_type == Type.Msg.image:
            formatted.append((msg_type, _download_image(item["data"]["url"])))
    return formatted


def _download_image(url: str) -> str:
    response = requests.get(url, stream=True, verify=False)
    response.raise_for_status()
    file_path = os.path.join("files", str(datetime.timestamp(datetime.now())))
    with open(file_path, "wb") as file:
        for chunk in response.iter_content(chunk_size=8192):
            file.write(chunk)
    return os.path.join(os.getcwd(), file_path)

