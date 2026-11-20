from __future__ import annotations

import re

from robot_core.persistence.storage import get_storage


def get_baned_titles() -> dict[str, object]:
    return get_storage().feature_map("baned_titles")


def normalize_mode(value: object) -> int:
    try:
        mode = int(value)
    except (TypeError, ValueError):
        return 1
    return mode if mode in {1, 2, 3} else 1


def title_is_allowed(title: str) -> bool:
    for baned_title, raw_mode in get_baned_titles().items():
        mode = normalize_mode(raw_mode)
        if mode == 1 and baned_title in title:
            return False
        if mode == 2 and title == baned_title:
            return False
        if mode == 3:
            try:
                if re.match(baned_title, title):
                    return False
            except re.error:
                continue
    return True


def add_baned_title(title: str, mode: int) -> None:
    get_storage().set_feature_item("baned_titles", title, normalize_mode(mode))


def delete_baned_title(title: str) -> None:
    get_storage().delete_feature_item("baned_titles", title)
