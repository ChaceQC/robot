from __future__ import annotations

from typing import Any

from robot_core.persistence.storage import get_storage


storage = get_storage()


def is_blacklisted(group_id: str | None) -> bool:
    if not group_id:
        return False
    return str(group_id) in storage.group_notice_black_groups()


def add_group(group_id: str, reason: str = "") -> None:
    storage.add_group_notice_black_group(str(group_id), reason)


def remove_group(group_id: str) -> None:
    storage.remove_group_notice_black_group(str(group_id))


def list_groups() -> list[dict[str, Any]]:
    return storage.group_notice_blacklist_rows()

