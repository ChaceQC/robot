from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from robot_core.foundation.exceptions import CaptExceptions, ErrorType
from robot_core.foundation.types import Type


class DeliveryError(RuntimeError):
    def __init__(self, status: str, message: str) -> None:
        if status not in {"failed", "unknown"}:
            raise ValueError("无效的投递状态")
        self.status = status
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class ReplyTarget:
    user_id: str
    self_id: str
    group_id: str | None
    message_id: str | None
    is_group: bool

    @classmethod
    def from_message(cls, msg: Any) -> ReplyTarget:
        return cls(str(msg.user_id), str(msg.self_id), msg.group_id, msg.message_id, msg.is_group)


class MessageSender:
    def __init__(self, reply: Any) -> None:
        self.reply = reply

    def send_msg(self, msg: ReplyTarget, messages: list, *, timeout: float = 10.0) -> str:
        try:
            send_once = getattr(self.reply, "send_message_once", None)
            if callable(send_once):
                result = send_once(
                    messages, group_id=msg.group_id if msg.is_group else None,
                    user_id=None if msg.is_group else msg.user_id, timeout=timeout,
                )
            elif msg.is_group:
                result = self.reply.send_group_msg(group_id=msg.group_id, messages=messages)
            else:
                result = self.reply.send_private_msg(user_id=msg.user_id, messages=messages)
        except CaptExceptions as exc:
            # NapCat 明确 status=failed 的错误没有传输异常 cause；错误正文可能包含私密信息。
            status = "failed" if exc.ep_code == ErrorType.Connect_Error and exc.__cause__ is None else "unknown"
            raise DeliveryError(status, "发送端拒绝投递" if status == "failed" else "未能确认投递状态") from None
        if result is False:
            raise DeliveryError("failed", "发送端明确拒绝本次投递")
        if isinstance(result, bool) or not isinstance(result, (str, int)) or not str(result).strip():
            raise DeliveryError("unknown", "消息发送未返回有效的消息 ID，投递状态未知")
        return str(result)

    def send_text(self, msg: ReplyTarget, text: str, at_sender: bool = False, *, timeout: float = 10.0) -> str:
        messages = []
        if msg.is_group and at_sender:
            messages.append((Type.Msg.at, msg.user_id))
        messages.append((Type.Msg.text, text))
        return self.send_msg(msg, messages, timeout=timeout)

    def send_nodes(self, msg: ReplyTarget, entries: list[tuple[str, str]], *, timeout: float = 10.0) -> str:
        nodes = [{
            "type": Type.Msg.node,
            "data": {
                "user_id": user_id, "nickname": user_id,
                "content": [{"type": Type.Msg.text, "data": {"text": text}}],
            },
        } for user_id, text in entries]
        # group/private send planner 已支持 nodes，且返回 ID；旧 forward 接口只返回 bool。
        return self.send_msg(msg, nodes, timeout=timeout)

    def send_answer(self, msg: ReplyTarget, text: str, source_name: str = "deepseek", *, timeout: float = 10.0) -> str:
        prefix = f"以下回答来自{source_name}，请自主甄别！\n"
        if len(text) <= 1000:
            return self.send_text(msg, ("\n" if msg.is_group else "") + prefix + text, at_sender=msg.is_group, timeout=timeout)
        entries = [(msg.self_id, prefix)]
        entries.extend((msg.self_id, text[index:index + 1000]) for index in range(0, len(text), 1000))
        return self.send_nodes(msg, entries, timeout=timeout)

    def send_images(
        self, msg: ReplyTarget, text: str, images: list[dict[str, Any]], source_name: str = "",
        *, timeout: float = 10.0,
    ) -> str:
        caption = (f"以下回答来自{source_name}，请自主甄别！\n" if source_name else "") + text
        image_parts = [{"type": Type.Msg.image, "data": {"file": item["image_url"]}} for item in images]
        if len(caption) > 1000:
            content = [{"type": Type.Msg.text, "data": {"text": caption}}, *image_parts]
            return self.send_msg(msg, [{"type": Type.Msg.node, "data": {
                "user_id": msg.self_id, "nickname": msg.self_id, "content": content,
            }}], timeout=timeout)
        messages = []
        if msg.is_group and msg.message_id:
            messages.append((Type.Msg.reply, msg.message_id))
        messages.append((Type.Msg.text, caption))
        messages.extend((Type.Msg.image, item["image_url"]) for item in images)
        return self.send_msg(msg, messages, timeout=timeout)
