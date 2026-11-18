from __future__ import annotations

import random
from pathlib import Path

from robot_core.foundation.types import Type
from robot_core.observability import logger
from robot_napcat.api.utils import reply
from robot_napcat.message import Message

from plugins.nowcoder.services.client import NowcoderClient, ProblemDetail
from plugins.nowcoder.services.screenshot import capture_problem_screenshot


log = logger.get_logger("plugin.nowcoder.random_problem")
client = NowcoderClient(logger=log)


def _send_text(msg: Message, text: str) -> None:
    if msg.is_group and msg.group_id:
        reply.send_group_msg(msg.group_id, [(Type.Msg.text, text)])
    elif msg.user_id:
        reply.send_private_msg(msg.user_id, [(Type.Msg.text, text)])


def _node(msg: Message, content: list[tuple[str, str]] | tuple[str, str]) -> dict:
    return {
        "type": Type.Msg.node,
        "data": {
            "user_id": msg.self_id,
            "content": content,
        },
    }


def _send_problem_forward(msg: Message, detail: ProblemDetail, image_path: Path) -> None:
    nodes = [
        _node(msg, (Type.Msg.text, f"{detail.problem_id}-{detail.title}")),
        _node(msg, (Type.Msg.text, detail.url)),
        _node(msg, (Type.Msg.image, str(image_path))),
    ]
    if msg.is_group and msg.group_id:
        sent = reply.send_forward_msg(msg_list=nodes, group_id=msg.group_id)
    elif msg.user_id:
        sent = reply.send_forward_msg(msg_list=nodes, user_id=msg.user_id)
    else:
        raise RuntimeError("无法识别题目发送目标")
    if not sent:
        raise RuntimeError("题目合并转发发送失败")


def _force_refresh_requested(raw_message: str) -> bool:
    argument = raw_message.strip().replace("#随机牛客题目", "", 1).strip().lower()
    return argument in {"刷新", "refresh", "--refresh", "-r"}


def handle(msg: Message) -> None:
    if msg.message_len < 1:
        return

    force_refresh = _force_refresh_requested(msg.raw_message)
    generated_files: list[Path] = []
    try:
        if force_refresh or not client.has_cache():
            _send_text(msg, "正在更新牛客题库缓存，请稍等……")

        problems = client.problem_list(force_refresh=force_refresh)
        if not problems:
            raise RuntimeError("牛客题库缓存为空")

        last_unavailable: Exception | None = None
        candidates = random.sample(problems, k=min(8, len(problems)))
        for problem in candidates:
            try:
                detail = client.fetch_problem_detail(problem)
            except RuntimeError as exc:
                if "不可访问" in str(exc) or "不存在" in str(exc):
                    last_unavailable = exc
                    continue
                raise
            image_path = capture_problem_screenshot(detail.problem_id, logger=log)
            generated_files.append(image_path)
            _send_problem_forward(msg, detail, image_path)
            return

        raise RuntimeError(f"连续抽到不可访问题目：{last_unavailable}")
    except Exception as exc:
        log.exception("随机牛客题目发送失败: %s", exc)
        _send_text(msg, f"随机牛客题目获取失败：{exc}")
    finally:
        for path in generated_files:
            try:
                path.unlink(missing_ok=True)
            except Exception:
                log.debug("临时截图删除失败 path=%s", path, exc_info=True)


def register(context) -> None:
    context.command(
        context.CmdType.text,
        handle,
        "#随机牛客题目",
        context.Permission.users,
        feature="random_nowcoder_problem",
        display_name="随机牛客题目",
        description="随机抽取一道牛客竞赛题，并用合并转发发送题号标题、链接和题面截图。",
    )
