from __future__ import annotations

from robot_napcat.api.utils import reply


def to_user(user_id: str, messages: list[tuple[str, str]]) -> None:
    reply.send_private_msg(user_id=user_id, messages=messages)


def to_group(group_id: str, messages: list[tuple[str, str]]) -> None:
    reply.send_group_msg(group_id=group_id, messages=messages)


def to_users(user_ids: list[str], messages: list[tuple[str, str]]) -> None:
    for user_id in user_ids:
        to_user(user_id, messages)


def to_groups(group_ids: list[str], messages: list[tuple[str, str]]) -> None:
    for group_id in group_ids:
        to_group(group_id, messages)

