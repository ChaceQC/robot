from __future__ import annotations

import os
import threading

import requests

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from robot_core.persistence.storage import SQLiteStorage, get_storage


painting = False
img_lock = threading.Lock()
MODEL = "wan2.6-t2i"


def _send_text(msg: Message, text: str) -> None:
    if msg.is_group:
        reply.send_group_msg(
            group_id=msg.group_id,
            messages=[
                (Type.Msg.at, msg.user_id),
                (Type.Msg.text, "\n"),
                (Type.Msg.text, text),
            ],
        )
    else:
        reply.send_private_msg(user_id=msg.user_id, messages=[(Type.Msg.text, text)])


def _save_counts(storage: SQLiteStorage, counts: dict[str, int]) -> None:
    for user_id, count in counts.items():
        storage.set_counter("to_img", user_id, int(count))


def _request_to_img(prompt: str) -> tuple[bool, str, str | None]:
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {os.getenv('Tongyi_API_KEY')}",
    }
    data = {
        "model": MODEL,
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "text": prompt,
                        }
                    ],
                }
            ]
        },
        "parameters": {
            "negative_prompt": "低分辨率，低画质，肢体畸形，手指畸形，画面过饱和，蜡像感，人脸无细节，过度光滑，画面具有AI感。构图混乱。文字模糊，扭曲。",
            "prompt_extend": len(prompt) < 50,
            "watermark": False,
            "n": 1,
            "size": "1024*1024",
        },
    }
    resp = requests.post(
        url="https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation",
        headers=headers,
        json=data,
        verify=False,
    )
    resp_json = resp.json()
    success = "code" not in resp_json
    if success:
        return True, "生成成功！", resp_json["output"]["choices"][0]["message"]["content"][0]["image"]
    return False, resp_json["message"], None


def _text_to_img(msg: Message, prompt: str) -> tuple[bool, str]:
    storage = get_storage()
    counts = storage.counters("to_img")
    global painting
    with img_lock:
        counts.setdefault(msg.user_id, 0)
        _save_counts(storage, counts)
        if painting:
            return False, "生图排队中，请稍后再试！"
        if msg.user_id != msg.self_id and counts[msg.user_id] >= 10:
            return False, "你的生图次数已用完，请联系管理员！"
        painting = True

    _send_text(msg, "正在生成，请稍后！")
    try:
        success, message, result = _request_to_img(prompt)
        if not success or not result:
            return False, message
        with img_lock:
            counts[msg.user_id] += 1
            _save_counts(storage, counts)
        return True, result
    except Exception:
        return False, "图片生成失败!"
    finally:
        with img_lock:
            painting = False


def handle(msg: Message) -> None:
    prompt = " ".join(msg.messages[0]["data"]["text"].split()[1:])
    success, message = _text_to_img(msg, prompt)
    if success:
        try:
            if msg.is_group:
                reply.send_group_msg(
                    group_id=msg.group_id,
                    messages=[
                        (Type.Msg.at, msg.user_id),
                        (Type.Msg.text, "\n"),
                        (Type.Msg.image, message),
                    ],
                )
            else:
                reply.send_private_msg(user_id=msg.user_id, messages=[(Type.Msg.image, message)])
        except Exception:
            _send_text(msg, "发送失败！")
    else:
        _send_text(msg, message)


def register(context):
    context.command(context.CmdType.text, handle, "#ty ", context.Permission.users)
