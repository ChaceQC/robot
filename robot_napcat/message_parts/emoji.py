from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any

from robot_core.foundation.paths import BASE_DIR, PLUGIN_DIR


def face_name(face_id: Any) -> str | None:
    """按 repeater/resources/emoji.json 将 QQ 表情 id 映射成名称。"""

    key = "" if face_id is None else str(face_id).strip()
    if not key:
        return None
    return _emoji_names().get(key)


@lru_cache(maxsize=1)
def _emoji_names() -> dict[str, str]:
    raw = _load_emoji_json()
    if not isinstance(raw, dict):
        return {}

    names: dict[str, str] = {}
    for key, value in raw.items():
        clean_key = str(key).strip()
        clean_value = str(value).strip()
        if clean_key and clean_value:
            names[clean_key] = clean_value
    return names


def _load_emoji_json() -> Any:
    for path in (
        BASE_DIR / "emoji.json",
        PLUGIN_DIR / "repeater" / "resources" / "emoji.json",
    ):
        try:
            if path.exists():
                return json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            pass

    try:
        resource = resources.files("plugins.repeater").joinpath("resources", "emoji.json")
        return json.loads(resource.read_text(encoding="utf-8-sig"))
    except (FileNotFoundError, ModuleNotFoundError, OSError, json.JSONDecodeError):
        return {}
