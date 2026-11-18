from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from robot_core.foundation.types import Type
from robot_napcat.message import Message


CommandHandler = Callable[[Message], Any]
RegexTrigger = Callable[[str], Any]
MessageTrigger = Callable[[Message], Any]
CommandTrigger = str | RegexTrigger | MessageTrigger | None


@dataclass(slots=True)
class CommandEntry:
    cmd_type: str
    handler: CommandHandler
    trigger: CommandTrigger
    permission: str
    plugin: str = "core"
    feature: str = "default"


class CmdType:
    text = Type.Msg.text
    at = Type.Msg.at
    notice_group_increase = Type.Notice.group_increase
    notice_group_decrease = Type.Notice.group_decrease
    notice_notify_profile_like = Type.Notice.Notify.profile_like
    notice_notify_input_status = Type.Notice.Notify.input_status
    notice_notify_poke = Type.Notice.Notify.poke
    notice_group_recall = Type.Notice.group_recall
    notice_friend_recall = Type.Notice.friend_recall
    request_group = Type.Request.group
    request_friend = Type.Request.friend
    re = "re"
    message = "message"
