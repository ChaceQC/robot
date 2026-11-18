from __future__ import annotations

import re
import threading
import time
from datetime import datetime

from robot_core.configuration.vmy import get_vmy_api_token
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from robot_core.persistence.storage import get_storage


storage = get_storage()
save_refused_lock = threading.Lock()


def _supported_groups() -> list[str]:
    return storage.feature_items("auto_apply_group")


def _parse_question_and_answer(text: str) -> tuple[str, str]:
    if not text:
        return "", "0"
    match = re.match(r"问题：(.+)\n答案：(.+)", text)
    return (match.group(1), match.group(2)) if match else ("", "0")


def _digit_sum_string(n: int) -> int:
    return sum(int(digit) for digit in str(n))


def _refusals() -> dict[str, dict]:
    return storage.all_refusals()


def _save_refusal(user_id: str, enabled: bool = True) -> None:
    with save_refused_lock:
        data = _refusals()
        if user_id in data:
            data[user_id]["times"] += 1
            data[user_id]["time"] = datetime.now().timestamp()
        else:
            data[user_id] = {
                "times": 1,
                "time": datetime.now().timestamp(),
            }
        if not enabled:
            data.pop(user_id, None)
        if enabled and user_id in data:
            storage.set_refusal(user_id, int(data[user_id]["times"]), float(data[user_id]["time"]))
        else:
            storage.delete_refusal(user_id)


def _is_black(user_id: str) -> bool:
    data = _refusals()
    yes = (
        user_id in data
        and data[user_id]["times"] >= 3
        and datetime.now().timestamp() - data[user_id]["time"] < 86400
    )
    if not yes and user_id in data and data[user_id]["times"] >= 3:
        _save_refusal(user_id, False)
    return yes


def _notify_refused(group_id: str, user_id: str, text: str) -> None:
    avatar = f"https://apii.52vmy.cn/api/avath/qq?token={get_vmy_api_token()}&qq={user_id}"
    for with_image in (True, True, False):
        try:
            messages = [(Type.Msg.text, text)]
            if with_image:
                messages.insert(0, (Type.Msg.image, avatar))
            reply.send_group_msg(group_id=group_id, messages=messages)
            return
        except Exception:
            time.sleep(1)


def handle(msg: Message) -> None:
    if msg.group_id not in _supported_groups():
        return
    if _is_black(msg.user_id):
        reply.set_group_add_request(flag=msg.flag, approve=False, reason="已被拉入黑名单24小时！")
        return

    question, answer = _parse_question_and_answer(msg.comment)
    expected = _digit_sum_string(reply.get_group_info(group_id=msg.group_id, no_cache=True)["group_mem_count"])
    if answer.isdigit() and int(answer) == expected:
        reply.set_group_add_request(flag=msg.flag, approve=True)
        return

    _save_refusal(msg.user_id)
    if question:
        reply.set_group_add_request(flag=msg.flag, approve=False, reason="答案错误！")
        _notify_refused(
            msg.group_id,
            msg.user_id,
            f"\n已拒绝来自用户 {msg.user_id} 的入群申请！\n入群回答：{answer}",
        )
    else:
        reply.set_group_add_request(flag=msg.flag, approve=False, reason="请通过搜索群号进群！")
        _notify_refused(
            msg.group_id,
            msg.user_id,
            f"\n已拒绝来自用户 {msg.user_id} 的入群申请！\n请通过搜索群号进群！",
        )


def register(context):
    context.command(
        context.CmdType.request_group,
        handle,
        None,
        context.Permission.owner,
        display_name="入群申请审核",
        description="按入群问题答案自动审核，错误多次临时拒绝。",
    )
