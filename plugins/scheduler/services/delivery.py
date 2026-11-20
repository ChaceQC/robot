from __future__ import annotations

from robot_napcat.reply import Reply


class SchedulerDelivery:
    def __init__(self, reply: Reply) -> None:
        self.reply = reply

    def to_user(self, user_id: str, messages: list[tuple[str, str]]) -> None:
        self.reply.send_private_msg(user_id=user_id, messages=messages)

    def to_group(self, group_id: str, messages: list[tuple[str, str]]) -> None:
        self.reply.send_group_msg(group_id=group_id, messages=messages)

    def to_users(self, user_ids: list[str], messages: list[tuple[str, str]]) -> None:
        for user_id in user_ids:
            self.to_user(user_id, messages)

    def to_groups(self, group_ids: list[str], messages: list[tuple[str, str]]) -> None:
        for group_id in group_ids:
            self.to_group(group_id, messages)

